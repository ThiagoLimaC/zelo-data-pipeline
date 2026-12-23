"""Adaptador da porta `ContadorDeRejeitados` sobre o Snowflake: `COUNT` por partição, sem escrever dado.

`atualizar` sincroniza os metadados das tabelas externas inteiras (exige ser o dono delas), porque elas não se
atualizam sozinhas e a partição nunca medida não apareceria. A contagem não atualiza nada.
"""

from __future__ import annotations

import calendar
from datetime import date, datetime
from typing import Any

from zelo_pipeline.adapters.checks_soda import (
    COLUNA_PARTICAO,
    ESQUEMA_EXTERNAS,
    ESQUEMA_QUARENTENA,
    RELACAO_MEDICOES,
    identificador,
    prefixo_da_source,
    relacao_bruta,
    relacao_quarentena,
    relacao_rejeitados,
)
from zelo_pipeline.domain import contrato
from zelo_pipeline.domain.qualidade import regras_do_contrato
from zelo_pipeline.ports.contador_de_rejeitados import (
    ContadorDeRejeitados,
    LoteGravado,
    Medicao,
    RejeitadosDaRegra,
)


class ContadorSnowflake(ContadorDeRejeitados):
    """Conta na quarentena os rejeitados e, nas tabelas externas, o total, por uma conexão do conector."""

    def __init__(self, conexao: Any, odcs: dict[str, Any], banco: str) -> None:
        self._conexao = conexao
        self._odcs = odcs
        self._banco = banco
        self._prefixo = prefixo_da_source(odcs)

    def _executar(self, sql: str) -> list[tuple]:
        cursor = self._conexao.cursor()
        try:
            cursor.execute(sql)
            return list(cursor.fetchall())
        finally:
            cursor.close()

    def _externas(self, tabela: str) -> list[str]:
        """Nomes qualificados das externas da tabela: a bruta e, na tabela pessoal, os rejeitados."""
        relacoes = [relacao_bruta(tabela, self._prefixo)]
        if contrato.colunas_pessoais(self._odcs, tabela):
            relacoes.append(relacao_rejeitados(tabela, self._prefixo))
        return [f"{self._banco}.{ESQUEMA_EXTERNAS}.{r}" for r in relacoes]

    def _arquivos(self, externa: str) -> str:
        """Cláusula FROM dos metadados de arquivo da externa, que listam também o arquivo sem linhas."""
        return f"FROM TABLE({self._banco}.INFORMATION_SCHEMA.EXTERNAL_TABLE_FILES(TABLE_NAME => '{externa}'))"

    def atualizar(self, tabela: str) -> None:
        """Atualiza os metadados das externas inteiras: arquivo novo entra e arquivo apagado sai."""
        for externa in self._externas(tabela):
            self._executar(f"ALTER EXTERNAL TABLE {externa} REFRESH")

    def particoes(self, tabela: str, mes: date) -> list[date]:
        """Lista as datas do mês com arquivo na bruta ou nos rejeitados, mesmo sem linhas."""
        primeiro = mes.replace(day=1)
        ultimo = mes.replace(day=calendar.monthrange(mes.year, mes.month)[1])
        datas: set[date] = set()
        for externa in self._externas(tabela):
            # A data sai do caminho do arquivo, com a mesma expressão da coluna de partição no Terraform.
            linhas = self._executar(
                "SELECT DISTINCT TO_DATE(SPLIT_PART(SPLIT_PART(file_name, 'data=', 2), '/', 1)) "
                f"AS {COLUNA_PARTICAO} {self._arquivos(externa)} "
                f"WHERE {COLUNA_PARTICAO} BETWEEN '{primeiro.isoformat()}' AND '{ultimo.isoformat()}'"
            )
            datas.update(linha[0] for linha in linhas)
        return sorted(datas)

    def medicao(self, tabela: str, data_processamento: date) -> Medicao | None:
        """Lê em `MEDICOES` o que a qualidade registrou da partição, ou None sem medição."""
        linhas = self._executar(
            f"SELECT regras, total, medida_em FROM {self._banco}.{ESQUEMA_QUARENTENA}.{RELACAO_MEDICOES} "
            f"WHERE source = '{identificador(contrato.source(self._odcs))}' AND tabela = '{identificador(tabela)}' "
            f"AND {COLUNA_PARTICAO} = '{data_processamento.isoformat()}'"
        )
        if not linhas:
            return None
        texto, total, medida_em = linhas[0]
        pares = (item.rsplit(":", 1) for item in texto.split(","))
        return Medicao(frozenset((nome, int(versao)) for nome, versao in pares), int(total), medida_em)

    def _total(self, tabela: str, data_processamento: date) -> int:
        filtro = f"WHERE {COLUNA_PARTICAO} = '{data_processamento.isoformat()}'"
        return sum(int(self._executar(f"SELECT COUNT(*) FROM {e} {filtro}")[0][0]) for e in self._externas(tabela))

    def _gravado_em(self, externa: str, data_processamento: date) -> datetime | None:
        """Instante, em UTC, do arquivo mais novo da partição nos metadados da externa."""
        sql = (
            "SELECT CONVERT_TIMEZONE('UTC', MAX(last_modified))::TIMESTAMP_NTZ "
            f"{self._arquivos(externa)} "
            f"WHERE CONTAINS(file_name, 'data={data_processamento.isoformat()}/')"
        )
        return self._executar(sql)[0][0]

    def lote(self, tabela: str, data_processamento: date) -> LoteGravado:
        """Conta o que a partição tem agora e lê quando o arquivo mais novo dela foi gravado."""
        instantes = [self._gravado_em(e, data_processamento) for e in self._externas(tabela)]
        gravado_em = max((i for i in instantes if i is not None), default=None)
        return LoteGravado(self._total(tabela, data_processamento), gravado_em)

    def contar(self, tabela: str, data_processamento: date) -> list[RejeitadosDaRegra]:
        """Conta por regra da tabela. O total soma a bruta e, na tabela pessoal, os rejeitados.

        Raises:
            ValueError: se a quarentena guarda regra que o contrato não tem (a partição precisa ser refeita).
        """
        regras = [r.nome for r in regras_do_contrato(self._odcs) if r.tabela == tabela]
        filtro = f"WHERE {COLUNA_PARTICAO} = '{data_processamento.isoformat()}'"
        quarentena = f"{self._banco}.{ESQUEMA_QUARENTENA}.{relacao_quarentena(tabela, self._prefixo)}"
        por_regra = dict(self._executar(f"SELECT regra, COUNT(*) FROM {quarentena} {filtro} GROUP BY regra"))
        if desconhecidas := sorted(set(por_regra) - set(regras)):
            raise ValueError(f"quarentena da tabela {tabela} com regra fora do contrato: {', '.join(desconhecidas)}")
        total = self._total(tabela, data_processamento)
        return [RejeitadosDaRegra(r, int(por_regra.get(r, 0)), total) for r in regras]

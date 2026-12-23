"""Adaptador da porta `Quarentena` sobre o Snowflake (ADR 0012, ti-35).

Reexecutar a data substitui a partição da quarentena: apaga o que ela tinha para a tabela e a data
e insere de novo, numa só transação, junto com a medição da partição em `MEDICOES`.
Assim a quarentena acompanha a partição regravada (regra 1), inclusive quando um registro deixou de violar a
regra. O papel `_QUALIDADE` tem `DELETE` por isso.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from zelo_pipeline.adapters.checks_soda import (
    COLUNA_PARTICAO,
    ESQUEMA_EXTERNAS,
    ESQUEMA_QUARENTENA,
    REGRA_DOS_REJEITADOS,
    RELACAO_MEDICOES,
    RegraSql,
    identificador,
    prefixo_da_source,
    regras_sql,
    relacao_bruta,
    relacao_quarentena,
    relacao_rejeitados,
)
from zelo_pipeline.domain import contrato, mascaramento
from zelo_pipeline.ports.quarentena import Quarentena

log = logging.getLogger("quarentena_snowflake")


def _data(data: date) -> str:
    return f"'{data.isoformat()}'"


def colunas_quarentena(odcs: dict[str, Any], tabela: str) -> list[str]:
    """Lista as colunas da quarentena sem as de controle: as publicadas e, na tabela pessoal, o `cpf_hmac`."""
    publicadas = [identificador(c) for c in mascaramento.colunas_publicadas(odcs, tabela)]
    return publicadas + ["cpf_hmac"] if contrato.colunas_pessoais(odcs, tabela) else publicadas


def tem_rejeitados(odcs: dict[str, Any], tabela: str) -> bool:
    """Diz se a tabela tem `rejeitados/`: só a que traz coluna pessoal pode ter CPF malformado."""
    return bool(contrato.colunas_pessoais(odcs, tabela))


def sql_atualizar(banco: str, relacao: str, data: date) -> str:
    """Pede à tabela externa que enxergue os arquivos da partição (exige ser a dona dela)."""
    return f"ALTER EXTERNAL TABLE {banco}.{ESQUEMA_EXTERNAS}.{relacao} REFRESH 'data={data.isoformat()}/'"


def _inserir(
    odcs: dict[str, Any],
    banco: str,
    tabela: str,
    origem: str,
    regra: RegraSql,
    data: date,
    filtro: str,
    com_hmac: bool,
) -> str:
    """Monta o INSERT de uma regra: lê da tabela externa `origem` e leva os registros de `filtro`."""
    colunas = colunas_quarentena(odcs, tabela)
    # Só os rejeitados trazem o HMAC; os reprovados do Soda entram com ele nulo (a bruta não o tem).
    selecao = [c if com_hmac or c != "cpf_hmac" else "NULL" for c in colunas]
    destino = f"{banco}.{ESQUEMA_QUARENTENA}.{relacao_quarentena(tabela, prefixo_da_source(odcs))}"
    externa = f"{banco}.{ESQUEMA_EXTERNAS}.{origem}"
    return (
        f"INSERT INTO {destino} ({', '.join(colunas)}, {COLUNA_PARTICAO}, regra, versao_regra) "
        f"SELECT DISTINCT {', '.join(selecao)}, {COLUNA_PARTICAO}, '{regra.nome}', {regra.versao} "
        f"FROM {externa} b WHERE {COLUNA_PARTICAO} = {_data(data)} AND {filtro}"
    )


def sql_apagar(banco: str, tabela: str, data: date, prefixo: str) -> str:
    """Apaga da quarentena os registros da tabela na partição, para a carga a refazer."""
    relacao = relacao_quarentena(tabela, prefixo)
    return f"DELETE FROM {banco}.{ESQUEMA_QUARENTENA}.{relacao} WHERE {COLUNA_PARTICAO} = {_data(data)}"


def _filtro_da_medicao(source: str, tabela: str, data: date) -> str:
    return (
        f"source = '{identificador(source)}' AND tabela = '{identificador(tabela)}' "
        f"AND {COLUNA_PARTICAO} = {_data(data)}"
    )


def sql_apagar_medicao(banco: str, source: str, tabela: str, data: date) -> str:
    """Apaga a medição anterior da partição, para a nova a substituir."""
    filtro = _filtro_da_medicao(source, tabela, data)
    return f"DELETE FROM {banco}.{ESQUEMA_QUARENTENA}.{RELACAO_MEDICOES} WHERE {filtro}"


def sql_medir(odcs: dict[str, Any], banco: str, tabela: str, data: date, medidas: list[RegraSql]) -> str:
    """Registra as regras avaliadas com a versão, o total medido (bruta mais rejeitados) e o instante em UTC."""
    prefixo = prefixo_da_source(odcs)
    relacoes = [relacao_bruta(tabela, prefixo)]
    if tem_rejeitados(odcs, tabela):
        relacoes.append(relacao_rejeitados(tabela, prefixo))
    total = " + ".join(
        f"(SELECT COUNT(*) FROM {banco}.{ESQUEMA_EXTERNAS}.{r} WHERE {COLUNA_PARTICAO} = {_data(data)})"
        for r in relacoes
    )
    regras = ",".join(f"{identificador(r.nome)}:{int(r.versao)}" for r in medidas)
    return (
        f"INSERT INTO {banco}.{ESQUEMA_QUARENTENA}.{RELACAO_MEDICOES} "
        f"(source, tabela, {COLUNA_PARTICAO}, regras, total, medida_em) "
        f"SELECT '{identificador(contrato.source(odcs))}', '{identificador(tabela)}', {_data(data)}, "
        f"'{regras}', {total}, SYSDATE()"
    )


class QuarentenaSnowflake(Quarentena):
    """Carrega a quarentena por `INSERT ... SELECT` sobre as tabelas externas, por uma conexão do conector."""

    def __init__(self, conexao: Any, odcs: dict[str, Any], banco: str) -> None:
        self._conexao = conexao
        self._odcs = odcs
        self._banco = banco
        self._prefixo = prefixo_da_source(odcs)

    def _executar(self, sql: str) -> int:
        cursor = self._conexao.cursor()
        try:
            cursor.execute(sql)
            return int(cursor.rowcount or 0)
        finally:
            cursor.close()

    def atualizar_particao(self, tabela: str, data_processamento: date) -> None:
        """Atualiza a tabela externa da bruta e, se a tabela tem rejeitados, a deles."""
        self._executar(sql_atualizar(self._banco, relacao_bruta(tabela, self._prefixo), data_processamento))
        if tem_rejeitados(self._odcs, tabela):
            relacao = relacao_rejeitados(tabela, self._prefixo)
            self._executar(sql_atualizar(self._banco, relacao, data_processamento))

    def _regras(self, tabela: str, data: date) -> dict[str, RegraSql]:
        relacao = f"{self._banco}.{ESQUEMA_EXTERNAS}.{relacao_bruta(tabela, self._prefixo)}"
        return {r.nome: r for r in regras_sql(self._odcs, tabela, relacao, data)}

    def substituir_particao(
        self, tabela: str, data_processamento: date, reprovadas: list[str], medidas: list[str]
    ) -> dict[str, int]:
        """Refaz a partição e a medição numa transação. Regra desconhecida aborta antes de apagar."""
        conhecidas = self._regras(tabela, data_processamento)
        citadas = dict.fromkeys([*reprovadas, *medidas])
        if desconhecidas := [r for r in citadas if r not in conhecidas or r == REGRA_DOS_REJEITADOS]:
            raise ValueError(f"regras que a bruta não mede na tabela {tabela}: {', '.join(desconhecidas)}")
        if nao_medidas := [r for r in reprovadas if r not in medidas]:
            raise ValueError(f"regras reprovadas sem medição na tabela {tabela}: {', '.join(nao_medidas)}")
        entraram: dict[str, int] = {}
        self._executar("BEGIN")
        try:
            self._executar(sql_apagar(self._banco, tabela, data_processamento, self._prefixo))
            for nome in reprovadas:
                regra = conhecidas[nome]
                externa = relacao_bruta(tabela, self._prefixo)
                sql = _inserir(
                    self._odcs, self._banco, tabela, externa, regra, data_processamento, regra.expressao, False
                )
                entraram[nome] = self._executar(sql)
            if tem_rejeitados(self._odcs, tabela):
                regra = conhecidas[REGRA_DOS_REJEITADOS]
                externa = relacao_rejeitados(tabela, self._prefixo)
                sql = _inserir(self._odcs, self._banco, tabela, externa, regra, data_processamento, "TRUE", True)
                entraram["rejeitados"] = self._executar(sql)
            else:
                entraram["rejeitados"] = 0
            source = contrato.source(self._odcs)
            # O CPF malformado não é do medidor: os rejeitados o medem por inteiro aqui.
            avaliadas = medidas + ([REGRA_DOS_REJEITADOS] if tem_rejeitados(self._odcs, tabela) else [])
            self._executar(sql_apagar_medicao(self._banco, source, tabela, data_processamento))
            regras_avaliadas = [conhecidas[nome] for nome in avaliadas]
            self._executar(sql_medir(self._odcs, self._banco, tabela, data_processamento, regras_avaliadas))
            self._executar("COMMIT")
        except Exception:
            self._executar("ROLLBACK")
            raise
        log.info("quarentena tabela=%s data=%s entraram=%s", tabela, data_processamento, entraram)
        return entraram

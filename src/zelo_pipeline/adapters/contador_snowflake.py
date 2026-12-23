"""Adaptador da porta `ContadorDeRejeitados` sobre o Snowflake: `COUNT` por partição, só leitura.

Não atualiza a tabela externa: conta o que a tarefa de qualidade da partição já fez enxergar.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from zelo_pipeline.adapters.checks_soda import (
    COLUNA_PARTICAO,
    ESQUEMA_EXTERNAS,
    ESQUEMA_QUARENTENA,
    prefixo_da_source,
    relacao_bruta,
    relacao_quarentena,
    relacao_rejeitados,
)
from zelo_pipeline.domain import contrato
from zelo_pipeline.domain.qualidade import regras_do_contrato
from zelo_pipeline.ports.contador_de_rejeitados import ContadorDeRejeitados, RejeitadosDaRegra


class ContadorSnowflake(ContadorDeRejeitados):
    """Conta na quarentena os rejeitados e, nas tabelas externas, o total, por uma conexão do conector."""

    def __init__(self, conexao: Any, odcs: dict[str, Any], banco: str) -> None:
        self._conexao = conexao
        self._odcs = odcs
        self._banco = banco
        self._prefixo = prefixo_da_source(odcs)

    def _consultar(self, selecao: str, esquema: str, relacao: str, data: date, sufixo: str = "") -> list[tuple]:
        cursor = self._conexao.cursor()
        try:
            cursor.execute(
                f"SELECT {selecao} FROM {self._banco}.{esquema}.{relacao} "
                f"WHERE {COLUNA_PARTICAO} = '{data.isoformat()}'{sufixo}"
            )
            return list(cursor.fetchall())
        finally:
            cursor.close()

    def contar(self, tabela: str, data_processamento: date) -> list[RejeitadosDaRegra]:
        """Conta por regra da tabela. O total soma a bruta e, na tabela pessoal, os rejeitados.

        Raises:
            ValueError: se a quarentena guarda regra que o contrato não tem (a partição precisa ser refeita).
        """
        regras = [r.nome for r in regras_do_contrato(self._odcs) if r.tabela == tabela]
        por_regra = dict(
            self._consultar(
                "regra, COUNT(*)",
                ESQUEMA_QUARENTENA,
                relacao_quarentena(tabela, self._prefixo),
                data_processamento,
                " GROUP BY regra",
            )
        )
        if desconhecidas := sorted(set(por_regra) - set(regras)):
            raise ValueError(f"quarentena da tabela {tabela} com regra fora do contrato: {', '.join(desconhecidas)}")
        relacoes = [relacao_bruta(tabela, self._prefixo)]
        if contrato.colunas_pessoais(self._odcs, tabela):
            relacoes.append(relacao_rejeitados(tabela, self._prefixo))
        total = sum(int(self._consultar("COUNT(*)", ESQUEMA_EXTERNAS, r, data_processamento)[0][0]) for r in relacoes)
        return [RejeitadosDaRegra(r, int(por_regra.get(r, 0)), total) for r in regras]

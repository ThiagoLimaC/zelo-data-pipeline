"""Adaptador da porta `ControleDeSources` sobre o Snowflake, na tabela `CONTROLE.SOURCES`.

Gravar substitui a linha (source, mês) com `DELETE` e `INSERT` numa transação, então reexecutar não duplica
(regra 1). Não cria a tabela, que é do Terraform.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from zelo_pipeline.adapters.checks_soda import identificador
from zelo_pipeline.ports.controle import ControleDeSources, EstadoDaSource

ESQUEMA_CONTROLE = "CONTROLE"
RELACAO_SOURCES = "SOURCES"


def _filtro(source: str, mes_referencia: date) -> str:
    return f"WHERE source = '{identificador(source)}' AND mes_referencia = '{mes_referencia.isoformat()}'"


class ControleSnowflake(ControleDeSources):
    """Lê e grava o estado das sources por uma conexão do conector."""

    def __init__(self, conexao: Any, banco: str) -> None:
        self._conexao = conexao
        self._tabela = f"{banco}.{ESQUEMA_CONTROLE}.{RELACAO_SOURCES}"

    def _executar(self, sql: str) -> list[tuple]:
        cursor = self._conexao.cursor()
        try:
            cursor.execute(sql)
            return list(cursor.fetchall())
        finally:
            cursor.close()

    def data_esperada(self, source: str, mes_referencia: date) -> date | None:
        """Lê o dia esperado gravado para a source no mês, ou None sem linha."""
        linhas = self._executar(f"SELECT data_esperada FROM {self._tabela} {_filtro(source, mes_referencia)}")
        return linhas[0][0] if linhas else None

    def gravar(self, estado: EstadoDaSource) -> None:
        """Substitui a linha da source no mês, com o instante da gravação em UTC."""
        apagar = f"DELETE FROM {self._tabela} {_filtro(estado.source, estado.mes_referencia)}"
        inserir = (
            f"INSERT INTO {self._tabela} "
            "(source, mes_referencia, estado, data_esperada, dias_faltantes, atualizado_em) "
            f"SELECT '{identificador(estado.source)}', '{estado.mes_referencia.isoformat()}', "
            f"'{estado.estado.value}', '{estado.data_esperada.isoformat()}', {int(estado.dias_faltantes)}, SYSDATE()"
        )
        self._executar("BEGIN")
        try:
            self._executar(apagar)
            self._executar(inserir)
            self._executar("COMMIT")
        except Exception:
            self._executar("ROLLBACK")
            raise

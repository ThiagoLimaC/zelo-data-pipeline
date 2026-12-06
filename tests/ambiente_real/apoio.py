"""Funções de apoio dos testes em ambiente real: executar um comando no Snowflake e ler um valor."""

from __future__ import annotations

from contextlib import closing
from typing import Any


def executar(conexao: Any, sql: str, **opcoes: Any) -> list[tuple[Any, ...]]:
    """Executa um comando e devolve as linhas (vazio se o comando não devolve)."""
    with closing(conexao.cursor()) as cursor:
        cursor.execute(sql, **opcoes)
        return cursor.fetchall() if cursor.description else []


def escalar(conexao: Any, sql: str) -> Any:
    """Executa uma consulta de uma linha e uma coluna e devolve o valor."""
    return executar(conexao, sql)[0][0]


def tentar(conexao: Any, sql: str, **opcoes: Any) -> str | None:
    """Executa o comando e devolve o texto do erro, ou nulo se ele passou. Só para forçar falha de propósito."""
    try:
        executar(conexao, sql, **opcoes)
    except Exception as erro:
        return str(erro).splitlines()[0]
    return None

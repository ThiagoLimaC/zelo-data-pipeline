"""Porta de gravação: o que a borda exige de quem guarda a partição de uma tabela (ADR 0006)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

import polars as pl


class GravadorDeParticao(ABC):
    """Grava o lote de uma tabela na partição da data de processamento (regra 1: a data é parâmetro)."""

    @abstractmethod
    def gravar(self, tabela: str, data_processamento: date, lote: pl.DataFrame) -> None:
        """Grava `lote` na partição de `tabela`; gravar de novo a mesma data deixa o mesmo conteúdo."""

    @abstractmethod
    def limpar_particao(self, tabela: str, data_processamento: date) -> None:
        """Apaga o que a partição de `tabela` na data guarda; sem nada lá, não faz nada."""

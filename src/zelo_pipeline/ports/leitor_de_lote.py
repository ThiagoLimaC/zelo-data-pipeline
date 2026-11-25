"""Porta de leitura: o que a borda exige de quem entrega um lote de uma source."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

import polars as pl


class LeitorDeLote(ABC):
    """Devolve o lote de uma tabela para a data de processamento (regra 1: a data é parâmetro)."""

    @abstractmethod
    def ler(self, tabela: str, data: date) -> pl.DataFrame:
        """Lê o lote de `tabela` na data de processamento."""

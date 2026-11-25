"""Adaptador em memória da porta `GravadorDeParticao`, para os testes da tarefa."""

from __future__ import annotations

from datetime import date

import polars as pl

from zelo_pipeline.ports.gravador_de_particao import GravadorDeParticao


class GravadorEmMemoria(GravadorDeParticao):
    """Guarda a última partição gravada de cada (tabela, data), como a chave fixa do adaptador real."""

    def __init__(self) -> None:
        self.particoes: dict[tuple[str, date], pl.DataFrame] = {}

    def gravar(self, tabela: str, data_processamento: date, lote: pl.DataFrame) -> None:
        """Substitui a partição da tabela na data."""
        self.particoes[(tabela, data_processamento)] = lote

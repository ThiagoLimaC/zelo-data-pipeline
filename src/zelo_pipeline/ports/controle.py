"""Porta "controle de sources": o estado de cada source integrada por mês de referência."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from enum import Enum


class Estado(Enum):
    """Se a source entregou o dia esperado do mês."""

    RECEBIDA = "recebida"
    ATRASADA = "atrasada"


@dataclass(frozen=True)
class EstadoDaSource:
    """A linha de uma source num mês. `mes_referencia` é o primeiro dia do mês."""

    source: str
    mes_referencia: date
    estado: Estado
    data_esperada: date
    dias_faltantes: int


class ControleDeSources(ABC):
    """Guarda uma linha por source e mês de referência."""

    @abstractmethod
    def data_esperada(self, source: str, mes_referencia: date) -> date | None:
        """Devolve o dia esperado já gravado para a source no mês, ou None sem linha."""

    @abstractmethod
    def gravar(self, estado: EstadoDaSource) -> None:
        """Substitui a linha da source no mês."""

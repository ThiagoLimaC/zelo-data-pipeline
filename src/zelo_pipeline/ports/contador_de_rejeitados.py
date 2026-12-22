"""Porta "contar os rejeitados": o que o fechamento exige de quem guarda a quarentena e a bruta."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class RejeitadosDaRegra:
    """Rejeitados de uma regra numa partição e o total medido (bruta mais rejeitados)."""

    regra: str
    rejeitados: int
    total: int


class ContadorDeRejeitados(ABC):
    """Conta, por regra, o que a quarentena guarda de uma tabela na partição."""

    @abstractmethod
    def contar(self, tabela: str, data_processamento: date) -> list[RejeitadosDaRegra]:
        """Devolve uma contagem por regra da tabela, inclusive a que não rejeitou nada. Só lê."""

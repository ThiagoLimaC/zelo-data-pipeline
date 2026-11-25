"""Porta da tabela de mapeamento: liga o CPF ao identificador substituto do titular."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable


class MapaDeIdentificadores(ABC):
    """Resolve o identificador substituto aleatório de cada CPF (security design, seção 4.1)."""

    @abstractmethod
    def resolver(self, cpfs: Iterable[str]) -> dict[str, str]:
        """Devolve o substituto de cada CPF, criando um aleatório para o que ainda não tem."""

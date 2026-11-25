"""Porta "medir a qualidade": o que a tarefa exige de quem mede o dado vivo (ADR 0012)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class ResultadoCheck:
    """Resultado de uma regra na partição: o nome da regra e se ela achou registro reprovado."""

    regra: str
    reprovada: bool


class MedidorDeQualidade(ABC):
    """Mede as regras de qualidade de uma tabela na partição da data de processamento."""

    @abstractmethod
    def medir(self, tabela: str, data_processamento: date) -> list[ResultadoCheck]:
        """Devolve um resultado por regra da tabela. Só mede: a quarentena é de outra porta."""

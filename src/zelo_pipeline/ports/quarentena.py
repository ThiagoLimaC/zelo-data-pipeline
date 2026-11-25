"""Porta da quarentena: o que a tarefa exige de quem guarda os registros reprovados (ADR 0012)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date


class Quarentena(ABC):
    """Leva os registros reprovados da partição para a quarentena, e refaz a partição a cada execução."""

    @abstractmethod
    def atualizar_particao(self, tabela: str, data_processamento: date) -> None:
        """Faz a leitura enxergar os arquivos novos da partição, na bruta e nos rejeitados."""

    @abstractmethod
    def substituir_particao(self, tabela: str, data_processamento: date, regras: list[str]) -> dict[str, int]:
        """Refaz a partição da quarentena de uma vez: os reprovados das `regras` e os rejeitados.

        Devolve, por regra, quantos registros entraram, mais a chave `rejeitados`. Falha sem deixar
        a partição pela metade.
        """

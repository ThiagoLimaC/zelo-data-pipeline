"""Porta "contar os rejeitados": o que o fechamento exige de quem guarda a quarentena e a bruta."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class RejeitadosDaRegra:
    """Rejeitados de uma regra numa partição e o total medido (bruta mais rejeitados)."""

    regra: str
    rejeitados: int
    total: int


@dataclass(frozen=True)
class Medicao:
    """O que a qualidade registrou de uma partição: as regras avaliadas, o total de registros e o instante.

    `regras` são pares (nome, versão). `medida_em` é UTC sem fuso, como `LoteGravado.gravado_em`.
    """

    regras: frozenset[tuple[str, int]]
    total: int
    medida_em: datetime


@dataclass(frozen=True)
class LoteGravado:
    """O que a partição guarda agora: o total de registros e o instante da última gravação (nulo sem arquivo)."""

    total: int
    gravado_em: datetime | None


class ContadorDeRejeitados(ABC):
    """Conta, por regra, o que a quarentena guarda de uma tabela na partição, e diz o que foi medido."""

    @abstractmethod
    def atualizar(self, tabela: str) -> None:
        """Faz a leitura enxergar todas as partições gravadas, inclusive a que nunca passou pela qualidade."""

    @abstractmethod
    def particoes(self, tabela: str, mes: date) -> list[date]:
        """Lista, em ordem, as datas do mês de `mes` que têm lote gravado da tabela."""

    @abstractmethod
    def medicao(self, tabela: str, data_processamento: date) -> Medicao | None:
        """Devolve a medição da partição, ou None se a qualidade nunca a registrou."""

    @abstractmethod
    def lote(self, tabela: str, data_processamento: date) -> LoteGravado:
        """Devolve o que a partição guarda agora, para conferir se a medição ainda vale."""

    @abstractmethod
    def contar(self, tabela: str, data_processamento: date) -> list[RejeitadosDaRegra]:
        """Devolve uma contagem por regra da tabela, inclusive a que não rejeitou nada. Só lê."""

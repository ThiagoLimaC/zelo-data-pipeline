"""Portas do mês fechado (ADR 0011): a origem no Snowflake, a eliminação do HMAC e o cofre no S3."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class Periodo:
    """Mês de referência, de `inicio` (inclusive) até `fim` (exclusivo)."""

    mes: str
    inicio: date
    fim: date


@dataclass(frozen=True)
class ArquivoDescarregado:
    """Um arquivo do unload, com a contagem de linhas que o `DETAILED_OUTPUT` devolveu."""

    nome: str
    linhas: int

    def __post_init__(self) -> None:
        """Recusa contagem negativa."""
        if self.linhas < 0:
            raise ValueError("linhas do arquivo não pode ser negativo")


@dataclass(frozen=True)
class Retencao:
    """Retenção de um objeto, como o S3 a devolve."""

    modo: str
    ate: datetime


class OrigemDoMesFechado(ABC):
    """Lê as tabelas do mês e as copia em Parquet para o prefixo do cofre."""

    @abstractmethod
    def niveis(self) -> list[str]:
        """Lista os níveis copiados: o mart, o par do `int` e a quarentena de cada tabela."""

    @abstractmethod
    def dias_cobertos(self, periodo: Periodo) -> int:
        """Conta os dias do mês que têm partição no mart."""

    @abstractmethod
    def contar(self, nivel: str, periodo: Periodo) -> int:
        """Conta as linhas do nível no mês."""

    @abstractmethod
    def soma_de_hash(self, nivel: str, periodo: Periodo) -> int:
        """Soma o hash de 64 bits de cada linha do nível no mês, sobre a mesma relação que `descarregar` lê."""

    @abstractmethod
    def dias_com_particao(self, periodo: Periodo) -> list[date]:
        """Lista, em ordem, os dias do mês com partição no mart, no par ou na quarentena: os que a reexecução refaz."""

    @abstractmethod
    def descarregar(self, nivel: str, prefixo: str, periodo: Periodo) -> list[ArquivoDescarregado]:
        """Copia o nível do mês para o prefixo e devolve os arquivos, com a contagem de cada um."""


class EliminadorDeHmac(ABC):
    """Zera o HMAC da quarentena do mês antes da cópia, com o papel que só ele tem."""

    @abstractmethod
    def restantes(self, periodo: Periodo) -> int:
        """Conta os registros da quarentena do mês que ainda têm HMAC."""

    @abstractmethod
    def eliminar(self, periodo: Periodo) -> int:
        """Elimina o HMAC dos registros do mês e devolve quantos registros mudaram."""


class CofreDoMesFechado(ABC):
    """Guarda a cópia com trava por objeto: confere, trava, lê a retenção e limpa o que falhou."""

    @abstractmethod
    def existe(self, prefixo: str) -> bool:
        """Diz se o prefixo tem algum objeto, versão antiga ou marca de exclusão, e não só a versão atual."""

    @abstractmethod
    def listar(self, prefixo: str) -> list[str]:
        """Lista as chaves do prefixo (versão atual de cada objeto)."""

    @abstractmethod
    def apagar_prefixo(self, prefixo: str) -> None:
        """Apaga todas as versões e marcas de exclusão do prefixo. Vale só para o que nunca foi travado."""

    @abstractmethod
    def travar(self, chave: str, ate: datetime) -> None:
        """Aplica a retenção em modo governança até `ate` (com fuso) ao objeto."""

    @abstractmethod
    def retencao(self, chave: str) -> Retencao | None:
        """Lê a retenção do objeto, ou devolve nulo se ele não tem."""

    @abstractmethod
    def gravar(self, chave: str, conteudo: dict[str, object], ate: datetime) -> None:
        """Grava o JSON em `chave` já travado até `ate`, na mesma chamada: não há janela com o arquivo solto."""

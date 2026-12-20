"""Validação de borda pelo contrato ODCS: esquema Pandera sobre Polars (ADR 0013).

Aborta o lote listando todas as violações, sem valor (regras 12 e 17). Não lê source, não mascara.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandera.polars as pa
import polars as pl
import yaml
from pandera.errors import SchemaErrors

CAMINHO_PADRAO = Path(__file__).resolve().parents[3] / "contracts" / "zelo_sintetico.odcs.yaml"

# `logicalType` do ODCS para o tipo do Polars. Tipo fora da tabela aborta o carregamento.
_TIPOS = {
    "string": pl.String,
    "integer": pl.Int64,
    "number": pl.Float64,
    "date": pl.Date,
    "timestamp": pl.Datetime,
}

# Nome da verificação do Pandera para o nome que o projeto usa no aborto e no log.
_VERIFICACOES = {
    "column_in_dataframe": "coluna_ausente",
    "not_nullable": "nulo_em_coluna_obrigatoria",
}


@dataclass(frozen=True)
class Violacao:
    """Uma violação de contrato: a coluna, o que falhou e quantas linhas (1 se for da coluna)."""

    coluna: str
    verificacao: str
    ocorrencias: int


class ContratoViolado(Exception):
    """O lote quebra o contrato e deve ser abortado. Guarda todas as violações, sem valores."""

    def __init__(self, tabela: str, violacoes: list[Violacao]) -> None:
        self.tabela = tabela
        self.violacoes = violacoes
        detalhe = "; ".join(f"{v.coluna}: {v.verificacao} ({v.ocorrencias})" for v in violacoes)
        super().__init__(f"contrato violado na tabela {tabela}: {detalhe}")


def carregar_contrato(caminho: Path) -> dict[str, Any]:
    """Lê o contrato ODCS em YAML."""
    with caminho.open(encoding="utf-8") as arquivo:
        return yaml.safe_load(arquivo)


def _tabela(odcs: dict[str, Any], nome: str) -> dict[str, Any]:
    for tabela in odcs["schema"]:
        if tabela["name"] == nome:
            return tabela
    raise ValueError(f"tabela {nome} não existe no contrato")


def _propriedade(coluna: dict[str, Any], nome: str) -> Any:
    for item in coluna.get("customProperties", []):
        if item["property"] == nome:
            return item["value"]
    return None


def colunas(odcs: dict[str, Any], tabela: str) -> list[str]:
    """Lista as colunas que o contrato declara na tabela, na ordem do contrato."""
    return [c["name"] for c in _tabela(odcs, tabela)["properties"]]


def colunas_pessoais(odcs: dict[str, Any], tabela: str) -> list[str]:
    """Lista as colunas que o contrato declara como dado pessoal (dono do fato, LLD)."""
    return [c["name"] for c in _tabela(odcs, tabela)["properties"] if _propriedade(c, "dado_pessoal")]


def colunas_chave(odcs: dict[str, Any], tabela: str) -> list[str]:
    """Lista as colunas da chave primária, na ordem de `primaryKeyPosition`."""
    chave = [c for c in _tabela(odcs, tabela)["properties"] if c.get("primaryKey")]
    return [c["name"] for c in sorted(chave, key=lambda c: c.get("primaryKeyPosition", 1))]


def colunas_da_source(odcs: dict[str, Any], tabela: str) -> list[str]:
    """Lista as colunas que a source entrega, ou seja, as do contrato menos as que a extração acrescenta."""
    return [c["name"] for c in _tabela(odcs, tabela)["properties"] if not _propriedade(c, "acrescentada_pela_extracao")]


def chave_da_source(odcs: dict[str, Any], tabela: str) -> list[str]:
    """Lista as colunas da chave primária que a source entrega, sem as que a extração acrescenta."""
    entregues = colunas_da_source(odcs, tabela)
    return [c for c in colunas_chave(odcs, tabela) if c in entregues]


def tipos_polars(odcs: dict[str, Any], tabela: str) -> dict[str, type[pl.DataType]]:
    """Devolve o tipo do Polars que o contrato declara para cada coluna da tabela."""
    return {c["name"]: _TIPOS[c["logicalType"]] for c in _tabela(odcs, tabela)["properties"]}


def dominio(odcs: dict[str, Any], tabela: str, coluna: str) -> list[str] | None:
    """Devolve o domínio fechado de valores da coluna, ou None se ela não declara um."""
    for c in _tabela(odcs, tabela)["properties"]:
        if c["name"] == coluna:
            return _propriedade(c, "dominio")
    raise ValueError(f"coluna {coluna} não existe na tabela {tabela}")


def esquema_pandera(odcs: dict[str, Any], tabela: str) -> pa.DataFrameSchema:
    """Gera o esquema Pandera da tabela. `required` do ODCS vale como não nulo."""
    colunas = {
        c["name"]: pa.Column(
            _TIPOS[c["logicalType"]],
            nullable=not c["required"],
            required=c["required"],
        )
        for c in _tabela(odcs, tabela)["properties"]
    }
    return pa.DataFrameSchema(colunas)


def converter_colunas_nulas(lote: pl.DataFrame, odcs: dict[str, Any], tabela: str) -> pl.DataFrame:
    """Converte no tipo do contrato a coluna declarada que chega 100% nula, sem tipo (`Null`).

    A concatenação de lotes e as sources sem tipo no esquema entregam `Null` quando nenhum valor da coluna existe, e
    isso não é mudança de tipo (o ADBC devolve o tipo do Postgres, mesmo com a coluna toda nula). Só o `Null` é
    relaxado: outra divergência de tipo segue abortando em `validar_lote`, e a coluna obrigatória convertida aborta
    pelo nulo, não pelo tipo.
    """
    tipos = tipos_polars(odcs, tabela)
    nulas = [pl.col(nome).cast(tipos[nome]) for nome in lote.columns if nome in tipos and lote.schema[nome] == pl.Null]
    return lote.with_columns(nulas)


def _preparar(lote: pl.DataFrame, odcs: dict[str, Any], tabela: str) -> pl.DataFrame:
    """Descarta a coluna não declarada, converte a coluna só de nulos e completa a opcional que faltou."""
    lote = converter_colunas_nulas(lote, odcs, tabela)
    declaradas = _tabela(odcs, tabela)["properties"]
    for c in declaradas:
        if not c["required"] and c["name"] not in lote.columns:
            lote = lote.with_columns(pl.lit(None, dtype=_TIPOS[c["logicalType"]]).alias(c["name"]))
    # Inteiro onde o contrato diz `number` é alargamento sem perda de sentido, não mudança de tipo.
    alargar = [
        pl.col(c["name"]).cast(pl.Float64)
        for c in declaradas
        if c["logicalType"] == "number" and c["name"] in lote.columns and lote.schema[c["name"]].is_integer()
    ]
    return lote.with_columns(alargar).select([c["name"] for c in declaradas if c["name"] in lote.columns])


def _violacoes(erros: SchemaErrors) -> list[Violacao]:
    """Resume os casos de falha do Pandera em violações, sem expor valor do lote.

    `failure_case` traz o valor da linha, então só é lido quando a verificação é de coluna
    ausente, caso em que ele é o nome da coluna.
    """
    contagem: dict[tuple[str, str], int] = {}
    for coluna, verificacao, caso in erros.failure_cases.select("column", "check", "failure_case").iter_rows():
        nome = _VERIFICACOES.get(verificacao) or (
            "tipo_diferente_do_contrato" if verificacao.startswith("dtype(") else verificacao
        )
        chave = (caso if verificacao == "column_in_dataframe" else coluna, nome)
        contagem[chave] = contagem.get(chave, 0) + 1
    return [Violacao(c, v, n) for (c, v), n in sorted(contagem.items())]


def validar_lote(lote: pl.DataFrame, odcs: dict[str, Any], tabela: str) -> pl.DataFrame:
    """Valida o lote contra o contrato e devolve só as colunas declaradas.

    Raises:
        ContratoViolado: se faltar coluna obrigatória, houver tipo diferente ou nulo em
            coluna obrigatória. Lista todas as violações do lote.
    """
    preparado = _preparar(lote, odcs, tabela)
    violacoes: list[Violacao] = []
    try:
        esquema_pandera(odcs, tabela).validate(preparado, lazy=True)
    except SchemaErrors as erros:
        violacoes = _violacoes(erros)
    if violacoes:
        # Levantado fora do `except` para o SchemaErrors, que guarda os casos de falha, não ficar em __context__.
        raise ContratoViolado(tabela, violacoes)
    return preparado

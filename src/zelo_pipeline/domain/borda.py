"""Borda de entrada da source 1: banco, estado, contrato e mascaramento, nesta ordem (regras 6 e 12).

Pura, com log só de contagens. Converte o estado em UF antes do contrato; cidade e CEP saem como não declaradas.
"""

from __future__ import annotations

import logging
import unicodedata
from typing import Any

import polars as pl

from zelo_pipeline.domain.contrato import colunas, validar_lote
from zelo_pipeline.domain.mascaramento import mascarar
from zelo_pipeline.ports.mapa_de_identificadores import MapaDeIdentificadores

log = logging.getLogger("borda")

# Sigla para o nome oficial da unidade da federação (IBGE).
NOME_POR_UF = {
    "AC": "Acre",
    "AL": "Alagoas",
    "AP": "Amapá",
    "AM": "Amazonas",
    "BA": "Bahia",
    "CE": "Ceará",
    "DF": "Distrito Federal",
    "ES": "Espírito Santo",
    "GO": "Goiás",
    "MA": "Maranhão",
    "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul",
    "MG": "Minas Gerais",
    "PA": "Pará",
    "PB": "Paraíba",
    "PR": "Paraná",
    "PE": "Pernambuco",
    "PI": "Piauí",
    "RJ": "Rio de Janeiro",
    "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul",
    "RO": "Rondônia",
    "RR": "Roraima",
    "SC": "Santa Catarina",
    "SP": "São Paulo",
    "SE": "Sergipe",
    "TO": "Tocantins",
}


def _chave(texto: pl.Expr) -> pl.Expr:
    """Reduz o texto à forma de comparação: sem acento, sem espaço nas pontas e em minúsculas."""
    return texto.str.normalize("NFD").str.replace_all(r"\p{M}", "").str.strip_chars().str.to_lowercase()


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn").strip().lower()


_UF_POR_CHAVE = {chave: uf for uf, nome in NOME_POR_UF.items() for chave in (uf.lower(), _sem_acento(nome))}


def converter_para_uf(estado: pl.Expr) -> pl.Expr:
    """Converte o estado, por sigla ou por nome, em UF. Valor nulo ou desconhecido dá nulo."""
    return _chave(estado.cast(pl.String)).replace_strict(_UF_POR_CHAVE, default=None, return_dtype=pl.String)


def _com_estado(lote: pl.DataFrame, odcs: dict[str, Any], tabela: str) -> pl.DataFrame:
    """Põe em `estado` a UF convertida do estado da source, se o contrato declara a coluna na tabela."""
    if "estado" not in colunas(odcs, tabela):
        return lote
    origem = converter_para_uf(pl.col("estado")) if "estado" in lote.columns else pl.lit(None, dtype=pl.String)
    com_estado = lote.with_columns(origem.alias("estado"))
    log.info("borda da tabela %s: %d registros, %d sem estado", tabela, lote.height, com_estado["estado"].null_count())
    return com_estado


def aplicar_borda(
    lote: pl.DataFrame,
    odcs: dict[str, Any],
    tabela: str,
    banco: str,
    mapa: MapaDeIdentificadores,
    chave_hmac: bytes,
) -> pl.DataFrame:
    """Passa o lote da source 1 pela borda: banco, estado, contrato e mascaramento, nesta ordem.

    Raises:
        ContratoViolado: se o lote quebra o contrato (lista todas as violações, sem valores).
    """
    com_banco = lote.with_columns(pl.lit(banco, dtype=pl.String).alias("banco"))
    com_estado = _com_estado(com_banco, odcs, tabela)
    validado = validar_lote(com_estado, odcs, tabela)
    return mascarar(validado, odcs, tabela, mapa, chave_hmac)

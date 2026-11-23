"""Mascaramento do CPF na borda (regra 6): identificador substituto aleatório pela porta do mapa.

O CPF malformado sai do registro e deixa só o HMAC, para a quarentena. Sem E/S; log só com contagens.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from typing import Any

import polars as pl

from zelo_pipeline.domain.contrato import colunas, colunas_pessoais
from zelo_pipeline.ports.mapa_de_identificadores import MapaDeIdentificadores

log = logging.getLogger("mascaramento")

MOTIVO_AUSENTE = "ausente"
MOTIVO_MALFORMADO = "malformado"


def cpf_valido(valor: str) -> bool:
    """Confere 11 dígitos sem pontuação e os dois dígitos verificadores."""
    if len(valor) != 11 or not valor.isascii() or not valor.isdigit() or len(set(valor)) == 1:
        return False
    for tamanho in (9, 10):
        soma = sum(int(d) * peso for d, peso in zip(valor, range(tamanho + 1, 1, -1)))
        if (soma * 10 % 11) % 10 != int(valor[tamanho]):
            return False
    return True


def _hmac(chave: bytes, valor: str) -> str:
    return hmac.new(chave, valor.encode(), hashlib.sha256).hexdigest()


def _traduzir(coluna: pl.Expr, mapa: dict[str, str]) -> pl.Expr:
    """Troca cada valor pelo do mapa e deixa nulo o que não está nele."""
    if not mapa:
        return pl.lit(None, dtype=pl.String)
    return coluna.replace_strict(mapa, default=None, return_dtype=pl.String)


def _motivo(cpf: pl.Expr, malformados: list[str]) -> pl.Expr:
    """Diz por que o CPF não gerou substituto: ausente, malformado, ou nulo se está certo."""
    return (
        pl.when(cpf.is_null() | (cpf == ""))
        .then(pl.lit(MOTIVO_AUSENTE))
        .when(cpf.is_in(malformados))
        .then(pl.lit(MOTIVO_MALFORMADO))
        .otherwise(pl.lit(None, dtype=pl.String))
    )


def colunas_publicadas(odcs: dict[str, Any], tabela: str) -> list[str]:
    """Lista as colunas da tabela depois do mascaramento, sem `cpf_hmac` (só a quarentena o guarda)."""
    pessoais = colunas_pessoais(odcs, tabela)
    declaradas = [c for c in colunas(odcs, tabela) if c not in pessoais]
    return declaradas + ["id_substituto", "cpf_motivo"] if pessoais else declaradas


def mascarar(
    lote: pl.DataFrame, odcs: dict[str, Any], tabela: str, mapa: MapaDeIdentificadores, chave_hmac: bytes
) -> pl.DataFrame:
    """Substitui o CPF por `id_substituto` e acrescenta `cpf_motivo` e `cpf_hmac`.

    A coluna do CPF sai do resultado. `cpf_motivo` é nulo no registro bom, e `cpf_hmac` só
    vem preenchido no CPF malformado, nunca como identificador nem para junção.
    """
    pessoais = colunas_pessoais(odcs, tabela)
    if not pessoais:
        return lote
    if not chave_hmac:
        raise ValueError("a chave do HMAC não pode ser vazia")
    if len(pessoais) > 1:
        raise NotImplementedError("o mascaramento trata uma coluna pessoal por tabela")
    cpf = pl.col(pessoais[0])
    distintos = lote[pessoais[0]].drop_nulls().unique(maintain_order=True).to_list()
    validos = [v for v in distintos if cpf_valido(v)]
    malformados = [v for v in distintos if v and not cpf_valido(v)]
    substitutos = mapa.resolver(validos)
    if not set(validos) <= set(substitutos):
        # Sem isto o registro sairia "bom" e sem titular; só a contagem vai na mensagem.
        raise ValueError(f"o mapa não devolveu substituto para {len(set(validos) - set(substitutos))} CPF(s)")
    evidencias = {v: _hmac(chave_hmac, v) for v in malformados}
    motivo = _motivo(cpf, malformados)
    mascarado = lote.with_columns(
        _traduzir(cpf, substitutos).alias("id_substituto"),
        motivo.alias("cpf_motivo"),
        _traduzir(cpf, evidencias).alias("cpf_hmac"),
    ).drop(pessoais[0])
    log.info(
        "mascaramento da tabela %s: %d registros, %d ausentes, %d malformados",
        tabela,
        lote.height,
        mascarado["cpf_motivo"].eq(MOTIVO_AUSENTE).sum(),
        mascarado["cpf_motivo"].eq(MOTIVO_MALFORMADO).sum(),
    )
    return mascarado

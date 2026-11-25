"""Regras de qualidade, quarentena e limite de rejeitados (regra 12, seção 2.3 das guidelines).

O incremental publica os bons; só o fechamento mensal aborta. Não valida contrato nem mascara.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import polars as pl

from zelo_pipeline.domain.contrato import colunas_chave, colunas_pessoais, dominio

log = logging.getLogger("qualidade")


class Modo(Enum):
    """Efeito do nível de erro: a carga incremental publica, o fechamento mensal aborta."""

    INCREMENTAL = "incremental"
    FECHAMENTO_MENSAL = "fechamento_mensal"


@dataclass(frozen=True)
class Limite:
    """Quanto de rejeição se tolera: contagem, proporção ou as duas. Padrão zero.

    Com as duas, só há excesso quando as duas são excedidas (a proporção sozinha abortaria
    um lote pequeno por causa de um registro ruim).
    """

    contagem: int | None = None
    proporcao: float | None = None

    def __post_init__(self) -> None:
        if self.contagem is None and self.proporcao is None:
            object.__setattr__(self, "contagem", 0)
        if (self.contagem or 0) < 0 or not 0 <= (self.proporcao or 0) <= 1:
            raise ValueError("limite fora do domínio: contagem >= 0 e proporção entre 0 e 1")

    @property
    def tolera_algo(self) -> bool:
        """Diz se o limite aceita algum rejeitado, caso em que a regra exige justificativa."""
        return bool(self.contagem) or bool(self.proporcao)

    def excedido(self, rejeitados: int, total: int) -> bool:
        """Diz se os rejeitados passam do limite declarado."""
        passou_contagem = self.contagem is None or rejeitados > self.contagem
        passou_proporcao = self.proporcao is None or (total > 0 and rejeitados / total > self.proporcao)
        return passou_contagem and passou_proporcao


@dataclass(frozen=True)
class Regra:
    """Regra de qualidade de uma tabela. `violacao` é verdadeira no registro que a viola."""

    nome: str
    versao: int
    tabela: str
    violacao: pl.Expr
    limite_aviso: Limite = field(default_factory=Limite)
    limite_erro: Limite = field(default_factory=Limite)
    justificativa: str | None = None

    def __post_init__(self) -> None:
        tolera = self.limite_aviso.tolera_algo or self.limite_erro.tolera_algo
        for campo in ("contagem", "proporcao"):
            aviso, erro = getattr(self.limite_aviso, campo), getattr(self.limite_erro, campo)
            if aviso is not None and erro is not None and aviso > erro:
                raise ValueError(f"regra {self.nome}: o limite de aviso não pode ser mais frouxo que o de erro")
        if tolera and not self.justificativa:
            raise ValueError(f"regra {self.nome}: tolerância maior que zero exige justificativa")


@dataclass(frozen=True)
class ResultadoRegra:
    """O que uma regra achou no lote e se passou dos limites de aviso e de erro."""

    regra: str
    versao: int
    rejeitados: int
    total: int
    aviso: bool
    erro: bool


@dataclass(frozen=True)
class Resultado:
    """Saída da avaliação: registros bons, quarentena (uma linha por regra violada) e o resultado por regra."""

    bons: pl.DataFrame
    quarentena: pl.DataFrame
    por_regra: list[ResultadoRegra]
    duplicatas_exatas: int


class LimiteExcedido(Exception):
    """O fechamento mensal passou do limite de rejeitados no nível de erro e não fecha."""


def regras_padrao(odcs: dict[str, Any]) -> list[Regra]:
    """Monta as regras de cada tabela: domínio, chave, CPF (do mascaramento) e faixa de valor."""
    regras = [
        Regra("saldo_devedor_nao_negativo", 1, "contratos", pl.col("saldo_devedor") < 0),
        Regra("valor_devido_nao_negativo", 1, "parcelas", pl.col("valor_devido") < 0),
    ]
    for tabela in odcs["schema"]:
        nome = tabela["name"]
        for coluna in tabela["properties"]:
            valores = dominio(odcs, nome, coluna["name"])
            if valores is not None:
                regras.append(
                    Regra(f"{coluna['name']}_no_dominio", 1, nome, ~pl.col(coluna["name"]).is_in(valores))
                )
        regras.append(
            Regra("chave_duplicada_conflitante", 1, nome, pl.struct(colunas_chave(odcs, nome)).is_duplicated())
        )
        if colunas_pessoais(odcs, nome):
            regras.append(Regra("cpf_presente", 1, nome, pl.col("cpf_motivo") == "ausente"))
            regras.append(Regra("cpf_formato_valido", 1, nome, pl.col("cpf_motivo") == "malformado"))
    return regras


def _avaliar_regra(lote: pl.DataFrame, regra: Regra) -> tuple[pl.Series, ResultadoRegra]:
    violados = lote.select(regra.violacao.fill_null(False).alias("v"))["v"]
    rejeitados, total = int(violados.sum()), lote.height
    resultado = ResultadoRegra(
        regra.nome,
        regra.versao,
        rejeitados,
        total,
        regra.limite_aviso.excedido(rejeitados, total),
        regra.limite_erro.excedido(rejeitados, total),
    )
    return violados, resultado


def _registrar(tabela: str, regra: Regra, r: ResultadoRegra) -> None:
    nivel = logging.ERROR if r.erro else logging.WARNING if r.aviso else logging.INFO
    log.log(
        nivel,
        "qualidade tabela=%s regra=%s versao=%d rejeitados=%d total=%d limite_aviso=%s limite_erro=%s",
        tabela,
        r.regra,
        r.versao,
        r.rejeitados,
        r.total,
        regra.limite_aviso,
        regra.limite_erro,
    )


def avaliar(
    lote: pl.DataFrame, tabela: str, regras: list[Regra], modo: Modo, pessoais: tuple[str, ...]
) -> Resultado:
    """Aplica as regras da tabela ao lote mascarado e decide pelo limite de rejeitados.

    Raises:
        LimiteExcedido: só no fechamento mensal, se uma regra passar do limite de erro.
        ValueError: se o lote ainda tem coluna pessoal em claro (pulou o mascaramento).
        `pessoais` lista as colunas pessoais do contrato e é obrigatório, para não falhar aberto.
    """
    if presentes := [c for c in pessoais if c in lote.columns]:
        raise ValueError(f"lote não mascarado: {len(presentes)} coluna(s) pessoal(is) em claro")
    deduplicado = lote.unique(maintain_order=True)
    duplicatas = lote.height - deduplicado.height
    log.info("qualidade tabela=%s duplicatas_exatas=%d", tabela, duplicatas)

    aplicaveis = [r for r in regras if r.tabela == tabela]
    quarentena = deduplicado.clear().with_columns(
        pl.lit(None, dtype=pl.String).alias("regra"), pl.lit(None, dtype=pl.Int64).alias("versao_regra")
    )
    rejeitado = pl.Series([False] * deduplicado.height, dtype=pl.Boolean)
    resultados = []
    for regra in aplicaveis:
        violados, resultado = _avaliar_regra(deduplicado, regra)
        _registrar(tabela, regra, resultado)
        resultados.append(resultado)
        rejeitado = rejeitado | violados
        achados = deduplicado.filter(violados).with_columns(
            pl.lit(regra.nome).alias("regra"), pl.lit(regra.versao, dtype=pl.Int64).alias("versao_regra")
        )
        quarentena = pl.concat([quarentena, achados])

    estourou = [r for r in resultados if r.erro]
    if modo is Modo.FECHAMENTO_MENSAL and estourou:
        detalhe = "; ".join(f"{r.regra} (rejeitados={r.rejeitados}, total={r.total})" for r in estourou)
        raise LimiteExcedido(f"fechamento mensal aborta na tabela {tabela}: {detalhe}")
    # O HMAC é evidência só da quarentena (regra 6): não segue para os registros bons.
    bons = deduplicado.filter(~rejeitado).drop("cpf_hmac", strict=False)
    return Resultado(bons, quarentena, resultados, duplicatas)

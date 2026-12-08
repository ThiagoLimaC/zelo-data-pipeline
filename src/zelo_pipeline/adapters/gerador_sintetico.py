"""Gerador de dado sintético de semente fixa, com defeitos plantados (guidelines, seção 4.5).

Adaptador em memória da porta `LeitorDeLote`: mesma semente e data, mesmo lote (regra 1).
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from enum import Enum
from typing import Any

import polars as pl

from zelo_pipeline.ports.leitor_de_lote import LeitorDeLote

# Primeiro dia de origem de contrato do universo sintético; cada dia de origem traz de 1 a
# `contratos_por_dia_max` contratos novos, e o lote de um dia acumula os dos dias anteriores.
INICIO = date(2026, 1, 1)
PARCELAS_POR_CONTRATO = 3
STATUS = ("ativo", "em_atraso", "quitado", "renegociado", "baixado")


class Defeito(Enum):
    """Defeito plantado no lote, com a violação que ele provoca."""

    CPF_MALFORMADO = "cpf_malformado"  # qualidade: o CPF sai do registro, que vai à quarentena
    VALOR_DEVIDO_NEGATIVO = "valor_devido_negativo"  # qualidade
    DUPLICATA_EXATA = "duplicata_exata"  # deduplicada e registrada em log
    VALOR_TIPO_ERRADO = "valor_tipo_errado"  # contrato: `valor_principal` chega como texto
    COLUNA_OBRIGATORIA_AUSENTE = "coluna_obrigatoria_ausente"  # contrato: `parcelas` sem `data_vencimento`


# O lote que o fluxo publica: só defeito de qualidade. Defeito de contrato aborta o lote
# e entra só quando se quer provar o aborto.
DEFEITOS_DE_QUALIDADE = frozenset({Defeito.CPF_MALFORMADO, Defeito.VALOR_DEVIDO_NEGATIVO, Defeito.DUPLICATA_EXATA})


def _cpf(rng: random.Random) -> str:
    """Gera um CPF fictício com dígitos verificadores válidos."""
    digitos = [rng.randint(0, 9) for _ in range(9)]
    for tamanho in (9, 10):
        soma = sum(d * peso for d, peso in zip(digitos, range(tamanho + 1, 1, -1)))
        digitos.append((soma * 10 % 11) % 10)
    return "".join(map(str, digitos))


def _parcelas(id_contrato: str, origem: date, principal: float, data: date) -> list[dict[str, Any]]:
    """Gera as parcelas de um contrato, vencendo de 30 em 30 dias a partir da origem."""
    linhas = []
    for n in range(1, PARCELAS_POR_CONTRATO + 1):
        vencimento = origem + timedelta(days=30 * n)
        linhas.append(
            {
                "id_parcela": f"{id_contrato}-P{n}",
                "id_contrato": id_contrato,
                "situacao": "aberta" if vencimento >= data else "em_atraso",
                "data_vencimento": vencimento,
                "valor_devido": round(principal / PARCELAS_POR_CONTRATO, 2),
            }
        )
    return linhas


class GeradorSintetico(LeitorDeLote):
    """Adaptador em memória da porta `LeitorDeLote`, com semente fixa."""

    def __init__(
        self,
        semente: int,
        defeitos: frozenset[Defeito] = DEFEITOS_DE_QUALIDADE,
        dias_de_origem: int = 30,
        contratos_por_dia_max: int = 5,
    ) -> None:
        self._semente = semente
        self._defeitos = defeitos
        self._dias_de_origem = dias_de_origem
        self._contratos_por_dia_max = contratos_por_dia_max

    def ler(self, tabela: str, data: date) -> pl.DataFrame:
        """Devolve o lote de `tabela` na data: os contratos com origem até ela, e suas parcelas."""
        contratos, parcelas = self._base(data)
        contratos, parcelas = self._plantar(contratos, parcelas, data)
        if tabela == "contratos":
            return contratos
        if tabela == "parcelas":
            return parcelas
        raise ValueError(f"tabela {tabela} não existe no gerador")

    def _base(self, data: date) -> tuple[pl.DataFrame, pl.DataFrame]:
        """Gera os registros bons. Só a semente decide, para o contrato ser o mesmo todo dia."""
        rng = random.Random(self._semente)
        contratos, parcelas = [], []
        sequencia = 0
        for dia in range(self._dias_de_origem):
            origem = INICIO + timedelta(days=dia)
            for _ in range(rng.randint(1, self._contratos_por_dia_max)):
                principal = float(rng.randrange(1_000, 20_000, 100))
                id_contrato = f"C{sequencia:04d}"
                sequencia += 1
                contratos.append(
                    {
                        "id_contrato": id_contrato,
                        "cpf_cliente": _cpf(rng),
                        "status": rng.choice(STATUS),
                        "data_origem": origem,
                        "valor_principal": principal,
                        "saldo_devedor": round(rng.uniform(0, principal), 2),
                    }
                )
                parcelas.extend(_parcelas(id_contrato, origem, principal, data))
        esquema_c = {"valor_principal": pl.Float64, "saldo_devedor": pl.Float64, "data_origem": pl.Date}
        esquema_p = {"valor_devido": pl.Float64, "data_vencimento": pl.Date}
        return (
            pl.DataFrame(contratos, schema_overrides=esquema_c).filter(pl.col("data_origem") <= data),
            pl.DataFrame(parcelas, schema_overrides=esquema_p).filter(
                pl.col("id_contrato").is_in([c["id_contrato"] for c in contratos if c["data_origem"] <= data])
            ),
        )

    def _plantar(
        self, contratos: pl.DataFrame, parcelas: pl.DataFrame, data: date
    ) -> tuple[pl.DataFrame, pl.DataFrame]:
        """Planta os defeitos pedidos. Os alvos saem de um sorteio da semente e da data.

        Defeito de CPF e de valor negativo só entra em lote com mais de um registro: num lote de um
        registro, ele tiraria o único registro bom e zeraria a bruta do dia.
        """
        rng = random.Random(f"{self._semente}:{data.isoformat()}")
        if Defeito.CPF_MALFORMADO in self._defeitos and contratos.height > 1:
            alvo = rng.randrange(contratos.height)
            contratos = contratos.with_columns(
                pl.when(pl.int_range(pl.len()) == alvo)
                .then(pl.lit("11111111111"))
                .otherwise(pl.col("cpf_cliente"))
                .alias("cpf_cliente")
            )
        if Defeito.VALOR_DEVIDO_NEGATIVO in self._defeitos and parcelas.height > 1:
            alvo = rng.randrange(parcelas.height)
            parcelas = parcelas.with_columns(
                pl.when(pl.int_range(pl.len()) == alvo)
                .then(-pl.col("valor_devido"))
                .otherwise(pl.col("valor_devido"))
                .alias("valor_devido")
            )
        if Defeito.DUPLICATA_EXATA in self._defeitos and contratos.height:
            contratos = pl.concat([contratos, contratos[rng.randrange(contratos.height)]])
        if Defeito.VALOR_TIPO_ERRADO in self._defeitos:
            contratos = contratos.with_columns(pl.col("valor_principal").cast(pl.String))
        if Defeito.COLUNA_OBRIGATORIA_AUSENTE in self._defeitos:
            parcelas = parcelas.drop("data_vencimento")
        return contratos, parcelas

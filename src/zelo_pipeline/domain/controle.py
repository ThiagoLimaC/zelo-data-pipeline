"""Estado de uma source integrada no mês: dia esperado, `recebida` ou `atrasada` e dias faltantes.

Lógica pura: recebe as medições do mês e o lote do dia esperado. Não lê nem grava (ADR 0019).
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from datetime import date

from zelo_pipeline.domain.qualidade import Regra, medicao_vale
from zelo_pipeline.ports.contador_de_rejeitados import LoteGravado, Medicao
from zelo_pipeline.ports.controle import Estado, EstadoDaSource


def dia_esperado(data: date, gravada: date | None) -> date:
    """Escolhe o maior entre a data informada e a já gravada no mês, para o estado não andar para trás."""
    return data if gravada is None else max(data, gravada)


def dias_ate(esperado: date) -> list[date]:
    """Lista os dias do mês, do primeiro até o dia esperado."""
    return [esperado.replace(day=dia) for dia in range(1, esperado.day + 1)]


def _coberto(medicoes: Mapping[str, Medicao | None], tabelas: Collection[str], obrigatorias: Collection[str]) -> bool:
    # O total entra na conta: o lote vazio é medido, e sem isso o dia sumiria dos faltantes no dia seguinte.
    return all((m := medicoes[t]) is not None and (t not in obrigatorias or m.total > 0) for t in tabelas)


def avaliar_estado(
    source: str,
    esperado: date,
    regras: Mapping[str, Sequence[Regra]],
    obrigatorias: Collection[str],
    lotes: Mapping[str, LoteGravado],
    medicoes: Mapping[date, Mapping[str, Medicao | None]],
) -> EstadoDaSource:
    """Decide o estado da source no mês do dia esperado.

    O dia esperado exige medição que vale para o lote atual. Nos anteriores basta a medição existir.

    Args:
        source: nome da source, que vai na linha.
        esperado: o dia esperado, que define o mês.
        regras: regras de cada tabela do contrato.
        obrigatorias: tabelas que não podem vir vazias.
        lotes: o que a partição do dia esperado guarda agora, por tabela.
        medicoes: por dia de `dias_ate(esperado)`, a medição de cada tabela.
    """
    recebida = all(
        medicao_vale(da_tabela, medicoes[esperado][tabela], lotes[tabela])
        and (tabela not in obrigatorias or lotes[tabela].total > 0)
        for tabela, da_tabela in regras.items()
    )
    anteriores = dias_ate(esperado)[:-1]
    faltantes = sum(not _coberto(medicoes[dia], regras, obrigatorias) for dia in anteriores) + (not recebida)
    estado = Estado.RECEBIDA if recebida else Estado.ATRASADA
    return EstadoDaSource(source, esperado.replace(day=1), estado, esperado, faltantes)

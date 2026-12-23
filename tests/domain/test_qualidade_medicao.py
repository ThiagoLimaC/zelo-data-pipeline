"""Testes de quando a medição de uma partição ainda vale para o lote que ela guarda."""

from datetime import datetime

import polars as pl
import pytest

from zelo_pipeline.domain.qualidade import Regra, medicao_vale
from zelo_pipeline.ports.contador_de_rejeitados import LoteGravado, Medicao

REGRAS = [Regra("saldo_nao_negativo", 2, "contratos", pl.col("saldo") < 0)]
ANTES = datetime(2026, 2, 1, 8, 0)
MEDIDA_EM = datetime(2026, 2, 1, 9, 0)
DEPOIS = datetime(2026, 2, 1, 9, 0, 1)
MEDICAO = Medicao(frozenset({("saldo_nao_negativo", 2)}), 10, MEDIDA_EM)


@pytest.mark.parametrize("gravado_em", [ANTES, MEDIDA_EM, None])
def test_vale_a_medicao_que_nao_e_anterior_a_gravacao_do_lote(gravado_em):
    assert medicao_vale(REGRAS, MEDICAO, LoteGravado(10, gravado_em))


def test_medicao_ausente_nao_vale():
    assert not medicao_vale(REGRAS, None, LoteGravado(10, ANTES))


def test_lote_regravado_depois_da_medicao_nao_vale():
    assert not medicao_vale(REGRAS, MEDICAO, LoteGravado(10, DEPOIS))


@pytest.mark.parametrize("total", [9, 11])
def test_total_diferente_do_medido_nao_vale(total):
    assert not medicao_vale(REGRAS, MEDICAO, LoteGravado(total, ANTES))


def test_medicao_de_total_zero_vale_para_o_lote_vazio_gravado_antes_dela():
    vazia = Medicao(MEDICAO.regras, 0, MEDIDA_EM)
    assert medicao_vale(REGRAS, vazia, LoteGravado(0, ANTES))


def test_medicao_de_lote_vazio_nao_vale_quando_o_lote_chega_depois():
    vazia = Medicao(MEDICAO.regras, 0, MEDIDA_EM)
    assert not medicao_vale(REGRAS, vazia, LoteGravado(3, DEPOIS))


@pytest.mark.parametrize(
    "avaliadas",
    [frozenset(), frozenset({("outra", 2)}), frozenset({("saldo_nao_negativo", 1)})],
    ids=["nenhuma", "sem_a_regra", "versao_anterior"],
)
def test_medicao_sem_a_regra_na_versao_atual_nao_vale(avaliadas):
    assert not medicao_vale(REGRAS, Medicao(avaliadas, 10, MEDIDA_EM), LoteGravado(10, ANTES))

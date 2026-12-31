"""Testes da regra do estado de uma source no mês: medições e lote montados à mão."""

from datetime import date, datetime

import pytest

from zelo_pipeline.domain.controle import avaliar_estado, dia_esperado, dias_ate
from zelo_pipeline.domain.qualidade import Regra
from zelo_pipeline.ports.contador_de_rejeitados import LoteGravado, Medicao
from zelo_pipeline.ports.controle import Estado, EstadoDaSource

GRAVADO_EM = datetime(2026, 6, 1, 8, 0)
MEDIDA_EM = datetime(2026, 6, 1, 9, 0)
REGRAS = {
    "contratos": [Regra("saldo_nao_negativo", 1, "contratos", None)],
    "pagamentos": [Regra("valor_positivo", 1, "pagamentos", None)],
}
OBRIGATORIAS = frozenset({"contratos"})


def medicao(total=100, regra="saldo_nao_negativo", versao=1, medida_em=MEDIDA_EM):
    return Medicao(frozenset({(regra, versao)}), total, medida_em)


def dia_coberto(total_contratos=100, total_pagamentos=100):
    return {"contratos": medicao(total_contratos), "pagamentos": medicao(total_pagamentos, "valor_positivo")}


SEM_MEDICAO = {"contratos": None, "pagamentos": None}


def avaliar(esperado, medidos, total_contratos=100, total_pagamentos=100, gravado_em=GRAVADO_EM):
    """Monta o mês até `esperado`, com os dias fora de `medidos` sem medição, e o lote do dia esperado."""
    medicoes = {dia: medidos.get(dia, SEM_MEDICAO) for dia in dias_ate(esperado)}
    lotes = {
        "contratos": LoteGravado(total_contratos, gravado_em),
        "pagamentos": LoteGravado(total_pagamentos, gravado_em),
    }
    return avaliar_estado("source1", esperado, REGRAS, OBRIGATORIAS, lotes, medicoes)


class DiaEsperadoTest:
    def test_sem_data_gravada_vale_a_informada(self):
        assert dia_esperado(date(2026, 5, 27), None) == date(2026, 5, 27)

    def test_data_nova_avanca_o_dia_esperado(self):
        assert dia_esperado(date(2026, 5, 31), date(2026, 5, 30)) == date(2026, 5, 31)

    def test_reexecutar_um_dia_antigo_nao_volta_o_dia_esperado(self):
        assert dia_esperado(date(2026, 5, 27), date(2026, 5, 31)) == date(2026, 5, 31)


def test_dias_ate_vai_do_primeiro_do_mes_ao_dia_esperado():
    assert dias_ate(date(2026, 5, 3)) == [date(2026, 5, 1), date(2026, 5, 2), date(2026, 5, 3)]


class AvaliarEstadoTest:
    def test_cinco_dias_medidos_em_maio_deixam_a_source_recebida_com_26_faltantes(self):
        medidos = {date(2026, 5, d): dia_coberto() for d in (27, 28, 29, 30, 31)}
        assert avaliar(date(2026, 5, 31), medidos) == EstadoDaSource(
            "source1", date(2026, 5, 1), Estado.RECEBIDA, date(2026, 5, 31), 26
        )

    def test_dia_esperado_sem_medicao_atrasa_e_conta_como_faltante(self):
        estado = avaliar(date(2026, 5, 2), {date(2026, 5, 1): dia_coberto()})
        assert (estado.estado, estado.dias_faltantes) == (Estado.ATRASADA, 1)

    def test_uma_tabela_sem_medicao_atrasa_a_source(self):
        parcial = {"contratos": medicao(), "pagamentos": None}
        assert avaliar(date(2026, 5, 1), {date(2026, 5, 1): parcial}).estado is Estado.ATRASADA

    def test_contratos_vazio_atrasa_mesmo_medido(self):
        medidos = {date(2026, 5, 1): dia_coberto(total_contratos=0)}
        estado = avaliar(date(2026, 5, 1), medidos, total_contratos=0)
        assert (estado.estado, estado.dias_faltantes) == (Estado.ATRASADA, 1)

    def test_pagamentos_vazio_nao_atrasa(self):
        medidos = {date(2026, 5, 1): dia_coberto(total_pagamentos=0)}
        estado = avaliar(date(2026, 5, 1), medidos, total_pagamentos=0)
        assert (estado.estado, estado.dias_faltantes) == (Estado.RECEBIDA, 0)

    def test_dia_anterior_com_contratos_vazio_continua_faltante(self):
        medidos = {date(2026, 5, 1): dia_coberto(total_contratos=0), date(2026, 5, 2): dia_coberto()}
        estado = avaliar(date(2026, 5, 2), medidos)
        assert (estado.estado, estado.dias_faltantes) == (Estado.RECEBIDA, 1)

    def test_dia_anterior_com_pagamentos_vazio_conta_como_coberto(self):
        medidos = {date(2026, 5, 1): dia_coberto(total_pagamentos=0), date(2026, 5, 2): dia_coberto()}
        assert avaliar(date(2026, 5, 2), medidos).dias_faltantes == 0

    def test_dia_anterior_com_regra_de_versao_antiga_conta_como_coberto(self):
        antiga = {"contratos": medicao(versao=0), "pagamentos": medicao(regra="valor_positivo")}
        medidos = {date(2026, 5, 1): antiga, date(2026, 5, 2): dia_coberto()}
        assert avaliar(date(2026, 5, 2), medidos).dias_faltantes == 0

    @pytest.mark.parametrize(
        "lote",
        [{"total_contratos": 101}, {"gravado_em": datetime(2026, 6, 1, 10, 0)}],
        ids=["total_diferente", "regravado_depois_da_medicao"],
    )
    def test_medicao_vencida_no_dia_esperado_atrasa(self, lote):
        estado = avaliar(date(2026, 5, 1), {date(2026, 5, 1): dia_coberto()}, **lote)
        assert (estado.estado, estado.dias_faltantes) == (Estado.ATRASADA, 1)

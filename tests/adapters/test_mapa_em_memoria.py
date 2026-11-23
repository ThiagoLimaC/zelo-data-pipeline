"""Testes do adaptador em memória do mapa de identificadores."""

import itertools

import pytest

from zelo_pipeline.adapters.mapa_em_memoria import MapaEmMemoria

CPF_A = "52998224725"
CPF_B = "11144477735"


class MapaEmMemoriaTest:
    def test_mesmo_cpf_volta_o_mesmo_substituto(self):
        mapa = MapaEmMemoria()
        primeiro = mapa.resolver([CPF_A, CPF_B])
        assert mapa.resolver([CPF_A]) == {CPF_A: primeiro[CPF_A]}
        assert primeiro[CPF_A] != primeiro[CPF_B]

    def test_substituto_e_aleatorio_e_sem_relacao_com_o_cpf(self):
        um, outro = MapaEmMemoria(), MapaEmMemoria()
        substituto = um.resolver([CPF_A])[CPF_A]
        assert substituto != outro.resolver([CPF_A])[CPF_A]
        assert CPF_A not in substituto

    def test_gerador_de_identificador_e_injetavel(self):
        contador = itertools.count(1)
        mapa = MapaEmMemoria(gerar_id=lambda: f"id{next(contador)}")
        assert mapa.resolver([CPF_A, CPF_B]) == {CPF_A: "id1", CPF_B: "id2"}

    def test_mapa_nao_expoe_o_cpf_no_repr_nem_no_identificador(self):
        mapa = MapaEmMemoria()
        substituto = mapa.resolver([CPF_A])[CPF_A]
        assert CPF_A not in repr(substituto)
        assert CPF_A not in substituto

    def test_identificador_repetido_do_gerador_e_recusado_sem_o_cpf(self):
        mapa = MapaEmMemoria(gerar_id=lambda: "igual")
        with pytest.raises(ValueError, match="repetido") as erro:
            mapa.resolver([CPF_A, CPF_B])
        assert CPF_A not in str(erro.value)

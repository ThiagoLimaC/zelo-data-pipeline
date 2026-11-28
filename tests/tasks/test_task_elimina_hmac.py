"""Testes da tarefa que elimina o HMAC: eliminador em memória, sem Snowflake nem credencial."""

from datetime import date

import pytest
import task_elimina_hmac

from zelo_pipeline.domain import contrato
from zelo_pipeline.domain.mes_fechado import HmacNaoEliminado, MesNaoTerminado
from zelo_pipeline.ports.mes_fechado import EliminadorDeHmac


class EliminadorFalso(EliminadorDeHmac):
    def __init__(self, restantes=0):
        self.periodos = []
        self._restantes = restantes

    def restantes(self, periodo):
        return self._restantes

    def eliminar(self, periodo):
        self.periodos.append(periodo)
        return 4


HOJE = date(2026, 11, 24)


def test_elimina_o_hmac_do_mes_da_data():
    eliminador = EliminadorFalso()
    assert task_elimina_hmac.executar(date(2026, 1, 31), eliminador, HOJE) == 4
    assert eliminador.periodos[0].mes == "2026-01"


def test_sobra_de_hmac_depois_da_eliminacao_aborta():
    with pytest.raises(HmacNaoEliminado, match="2"):
        task_elimina_hmac.executar(date(2026, 1, 31), EliminadorFalso(restantes=2), HOJE)


def test_mes_que_nao_terminou_aborta_antes_de_eliminar():
    eliminador = EliminadorFalso()
    with pytest.raises(MesNaoTerminado):
        task_elimina_hmac.executar(date(2026, 11, 20), eliminador, HOJE)
    assert eliminador.periodos == []


def test_main_monta_a_borda_e_fecha_a_conexao(monkeypatch):
    fechada = []

    class Conexao:
        def close(self):
            fechada.append(True)

    eliminador = EliminadorFalso()
    monkeypatch.setattr(task_elimina_hmac, "montar_borda", lambda ambiente, odcs: (eliminador, Conexao()))
    assert task_elimina_hmac.main(["--data", "2026-01-31"]) == 0
    assert eliminador.periodos and fechada == [True]


def test_variavel_ausente_aborta_so_com_o_nome():
    odcs = contrato.carregar_contrato(contrato.CAMINHO_PADRAO)
    ambiente = {"SNOWFLAKE_ACCOUNT": "conta-secreta"}
    with pytest.raises(ValueError) as erro:
        task_elimina_hmac.montar_borda(ambiente, odcs)
    assert "SNOWFLAKE_USER" in str(erro.value) and "conta-secreta" not in str(erro.value)

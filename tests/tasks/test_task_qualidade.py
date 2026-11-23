"""Testes da tarefa de qualidade: medidor e quarentena em memória, sem Snowflake nem credencial."""

import logging
from datetime import date

import pytest

import task_qualidade
from log_sem_dado_pessoal import achar_dado_pessoal
from zelo_pipeline.domain import contrato
from zelo_pipeline.ports.medidor_de_qualidade import MedidorDeQualidade, ResultadoCheck
from zelo_pipeline.ports.quarentena import Quarentena

DATA = date(2026, 1, 20)


class MedidorFalso(MedidorDeQualidade):
    def __init__(self, reprovadas):
        self._reprovadas = reprovadas

    def medir(self, tabela, data_processamento):
        return [ResultadoCheck(nome, nome in self._reprovadas.get(tabela, [])) for nome in ("r1", "r2")]


class QuarentenaFalsa(Quarentena):
    def __init__(self):
        self.chamadas = []

    def atualizar_particao(self, tabela, data_processamento):
        self.chamadas.append(("atualizar", tabela))

    def substituir_particao(self, tabela, data_processamento, regras):
        self.chamadas.append(("substituir", tabela, tuple(regras)))
        return {**{r: 2 for r in regras}, "rejeitados": 1 if tabela == "contratos" else 0}


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO)


def test_substitui_a_particao_so_com_as_regras_reprovadas(odcs):
    quarentena = QuarentenaFalsa()
    resumo = task_qualidade.executar(DATA, odcs, MedidorFalso({"contratos": ["r2"]}), quarentena)
    assert resumo == {"contratos": {"r2": 2, "rejeitados": 1}, "parcelas": {"rejeitados": 0}}
    assert quarentena.chamadas == [
        ("atualizar", "contratos"),
        ("substituir", "contratos", ("r2",)),
        ("atualizar", "parcelas"),
        ("substituir", "parcelas", ()),
    ]


def test_sem_regra_reprovada_ainda_substitui_a_particao(odcs):
    # Reexecutar depois de a partição ser corrigida precisa limpar o que ficou na quarentena.
    quarentena = QuarentenaFalsa()
    task_qualidade.executar(DATA, odcs, MedidorFalso({}), quarentena)
    assert ("substituir", "contratos", ()) in quarentena.chamadas


def test_log_so_traz_contagens(odcs, caplog):
    with caplog.at_level(logging.DEBUG):
        task_qualidade.executar(DATA, odcs, MedidorFalso({"contratos": ["r1"]}), QuarentenaFalsa())
    assert "regras_reprovadas=1 na_quarentena=3" in caplog.text
    assert achar_dado_pessoal(caplog.text) == []


def test_variavel_ausente_aborta_so_com_os_nomes(odcs):
    ambiente = {"SNOWFLAKE_ACCOUNT": "CANARIO_PESSOAL_NOME"}
    with pytest.raises(ValueError) as erro:
        task_qualidade.montar_bordas(ambiente, odcs)
    assert "SNOWFLAKE_USER" in str(erro.value)
    assert "CANARIO_PESSOAL_NOME" not in str(erro.value)

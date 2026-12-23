"""Testes da tarefa de qualidade: medidor, quarentena e contador em memória, sem Snowflake nem credencial."""

import logging
from datetime import date

import pytest
import task_qualidade
from log_sem_dado_pessoal import CANARIOS, achar_dado_pessoal

from zelo_pipeline.domain import contrato
from zelo_pipeline.domain.qualidade import regras_do_contrato
from zelo_pipeline.ports.contador_de_rejeitados import ContadorDeRejeitados, RejeitadosDaRegra
from zelo_pipeline.ports.medidor_de_qualidade import MedidorDeQualidade, ResultadoCheck
from zelo_pipeline.ports.quarentena import Quarentena

DATA = date(2026, 1, 20)
CANARIO_NOME = CANARIOS[0]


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

    def substituir_particao(self, tabela, data_processamento, reprovadas, medidas):
        self.chamadas.append(("substituir", tabela, tuple(reprovadas), tuple(medidas)))
        return {**{r: 2 for r in reprovadas}, "rejeitados": 1 if tabela == "contratos" else 0}


class ContadorFalso(ContadorDeRejeitados):
    """Conta `rejeitados` de 10 em toda regra da tabela, a partir do contrato dado."""

    def __init__(self, odcs, rejeitados=0):
        self._regras = regras_do_contrato(odcs)
        self._rejeitados = rejeitados

    def atualizar(self, tabela):
        raise AssertionError("o incremental não atualiza as externas inteiras")

    def particoes(self, tabela, mes):
        raise AssertionError("o incremental não lista partições")

    def medicao(self, tabela, data_processamento):
        raise AssertionError("o incremental não lê medições")

    def lote(self, tabela, data_processamento):
        raise AssertionError("o incremental não confere o lote")

    def contar(self, tabela, data_processamento):
        return [RejeitadosDaRegra(r.nome, self._rejeitados, 10) for r in self._regras if r.tabela == tabela]


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO)


def test_substitui_a_particao_so_com_as_regras_reprovadas_e_registra_as_medidas(odcs):
    quarentena = QuarentenaFalsa()
    medidor = MedidorFalso({"contratos": ["r2"]})
    resumo = task_qualidade.executar(DATA, odcs, medidor, quarentena, ContadorFalso(odcs))
    assert resumo == {"contratos": {"r2": 2, "rejeitados": 1}, "parcelas": {"rejeitados": 0}}
    assert quarentena.chamadas == [
        ("atualizar", "contratos"),
        ("substituir", "contratos", ("r2",), ("r1", "r2")),
        ("atualizar", "parcelas"),
        ("substituir", "parcelas", (), ("r1", "r2")),
    ]


def test_sem_regra_reprovada_ainda_substitui_a_particao(odcs):
    # Reexecutar depois de a partição ser corrigida precisa limpar o que ficou na quarentena.
    quarentena = QuarentenaFalsa()
    task_qualidade.executar(DATA, odcs, MedidorFalso({}), quarentena, ContadorFalso(odcs))
    assert ("substituir", "contratos", (), ("r1", "r2")) in quarentena.chamadas


def test_acima_do_limite_o_incremental_so_loga_como_erro_e_segue(odcs, caplog):
    with caplog.at_level(logging.INFO):
        resumo = task_qualidade.executar(
            DATA, odcs, MedidorFalso({}), QuarentenaFalsa(), ContadorFalso(odcs, rejeitados=3)
        )
    assert set(resumo) == {"contratos", "parcelas"}
    do_limite = [r for r in caplog.records if r.name == "qualidade"]
    assert len(do_limite) == len(regras_do_contrato(odcs))
    assert {r.levelno for r in do_limite} == {logging.ERROR}
    assert "rejeitados=3 total=10" in caplog.text


def test_log_so_traz_contagens(odcs, caplog):
    with caplog.at_level(logging.DEBUG):
        task_qualidade.executar(DATA, odcs, MedidorFalso({"contratos": ["r1"]}), QuarentenaFalsa(), ContadorFalso(odcs))
    assert "regras_reprovadas=1 na_quarentena=3" in caplog.text
    assert achar_dado_pessoal(caplog.text) == []


def test_variavel_ausente_aborta_so_com_os_nomes(odcs):
    ambiente = {"SNOWFLAKE_ACCOUNT": CANARIO_NOME}
    with pytest.raises(ValueError) as erro:
        task_qualidade.montar_bordas(ambiente, odcs)
    assert "SNOWFLAKE_USER" in str(erro.value)
    assert CANARIO_NOME not in str(erro.value)


class MainTest:
    """Liga bordas falsas e confere qual contrato a tarefa carrega e que a conexão fecha."""

    @pytest.fixture
    def montagem(self, monkeypatch):
        montagem = {"fechou": False}

        class Conexao:
            def close(self):
                montagem["fechou"] = True

        def montar_bordas(ambiente, odcs):
            montagem["source"] = contrato.source(odcs)
            return MedidorFalso({}), QuarentenaFalsa(), ContadorFalso(odcs), Conexao()

        monkeypatch.setattr(task_qualidade, "montar_bordas", montar_bordas)
        return montagem

    @pytest.mark.parametrize(
        ("argumentos", "source"),
        [([], "zelo_sintetico"), (["--contrato", "source1"], "source1")],
    )
    def test_carrega_o_contrato_pedido_e_o_sintetico_por_padrao(self, montagem, argumentos, source):
        assert task_qualidade.main(["--data", "2026-01-20", *argumentos]) == 0
        assert montagem == {"fechou": True, "source": source}

    @pytest.mark.parametrize("nome", ["../contracts/source1", "source1/../source1", "Source1", ""])
    def test_nome_de_source_fora_do_padrao_nao_abre_arquivo_nem_conexao(self, montagem, nome):
        with pytest.raises(SystemExit) as erro:
            task_qualidade.main(["--data", "2026-01-20", "--contrato", nome])
        assert erro.value.code == 2
        assert montagem == {"fechou": False}

"""Testes da tarefa do estado das sources: contador e controle em memória, sem Snowflake nem credencial."""

import logging
from datetime import date, datetime

import pytest
import task_estado_sources as tarefa
from log_sem_dado_pessoal import CANARIOS

from zelo_pipeline.domain import contrato
from zelo_pipeline.domain.qualidade import regras_do_contrato
from zelo_pipeline.ports.contador_de_rejeitados import ContadorDeRejeitados, LoteGravado, Medicao
from zelo_pipeline.ports.controle import ControleDeSources, Estado, EstadoDaSource

MAIO = date(2026, 5, 1)
DIA_30 = date(2026, 5, 30)
DIA_31 = date(2026, 5, 31)
CANARIO_NOME = CANARIOS[0]


class ContadorFalso(ContadorDeRejeitados):
    """Dias medidos, com 100 registros por tabela, menos as tabelas em `vazias`."""

    def __init__(self, odcs, medidos, vazias=()):
        self._regras = regras_do_contrato(odcs)
        self._medidos = set(medidos)
        self._vazias = set(vazias)
        self.atualizadas: list[str] = []

    def _total(self, tabela):
        return 0 if tabela in self._vazias else 100

    def atualizar(self, tabela):
        self.atualizadas.append(tabela)

    def particoes(self, tabela, mes):
        raise NotImplementedError

    def medicao(self, tabela, data_processamento):
        if data_processamento not in self._medidos:
            return None
        avaliadas = frozenset((r.nome, r.versao) for r in self._regras if r.tabela == tabela)
        return Medicao(avaliadas, self._total(tabela), datetime(2026, 6, 1, 9, 0))

    def lote(self, tabela, data_processamento):
        assert tabela in self.atualizadas, "leu o lote antes de atualizar as externas"
        return LoteGravado(self._total(tabela), datetime(2026, 6, 1, 8, 0))

    def contar(self, tabela, data_processamento):
        raise NotImplementedError


class ControleEmMemoria(ControleDeSources):
    def __init__(self):
        self.linhas: dict[tuple[str, date], EstadoDaSource] = {}

    def data_esperada(self, source, mes_referencia):
        linha = self.linhas.get((source, mes_referencia))
        return linha.data_esperada if linha else None

    def gravar(self, estado):
        self.linhas[(estado.source, estado.mes_referencia)] = estado


@pytest.fixture(scope="module")
def source1() -> dict:
    return contrato.carregar_contrato(contrato.caminho_do_contrato("source1"))


class ExecutarTest:
    def test_grava_a_linha_da_source_no_mes(self, source1):
        controle = ControleEmMemoria()
        tarefa.executar(DIA_31, [(source1, ContadorFalso(source1, [DIA_30, DIA_31]))], controle)
        assert controle.linhas == {("source1", MAIO): EstadoDaSource("source1", MAIO, Estado.RECEBIDA, DIA_31, 29)}

    def test_reexecutar_um_dia_antigo_mantem_o_dia_esperado_e_o_estado(self, source1):
        controle = ControleEmMemoria()
        contratos = [(source1, ContadorFalso(source1, [DIA_30, DIA_31]))]
        tarefa.executar(DIA_31, contratos, controle)
        depois_do_31 = dict(controle.linhas)
        tarefa.executar(DIA_30, contratos, controle)
        assert controle.linhas == depois_do_31

    def test_source_atrasada_nao_impede_a_gravacao_da_seguinte(self, source1):
        outra = {**source1, "name": "source9"}
        contratos = [
            (source1, ContadorFalso(source1, [DIA_31], vazias=("contratos",))),
            (outra, ContadorFalso(outra, [DIA_31])),
        ]
        controle = ControleEmMemoria()
        tarefa.executar(DIA_31, contratos, controle)
        assert {fonte: linha.estado for (fonte, _), linha in controle.linhas.items()} == {
            "source1": Estado.ATRASADA,
            "source9": Estado.RECEBIDA,
        }

    def test_mes_novo_comeca_outra_linha_sem_herdar_o_dia_esperado(self, source1):
        primeiro_de_junho = date(2026, 6, 1)
        contratos = [(source1, ContadorFalso(source1, [DIA_31, primeiro_de_junho]))]
        controle = ControleEmMemoria()
        tarefa.executar(DIA_31, contratos, controle)
        maio = controle.linhas[("source1", MAIO)]
        tarefa.executar(primeiro_de_junho, contratos, controle)
        assert controle.linhas == {
            ("source1", MAIO): maio,
            ("source1", primeiro_de_junho): EstadoDaSource(
                "source1", primeiro_de_junho, Estado.RECEBIDA, primeiro_de_junho, 0
            ),
        }


class MainTest:
    """Liga as bordas em memória e confere o código de saída, a conexão e o que vai ao log."""

    @pytest.fixture
    def montagem(self, monkeypatch):
        montagem = {"fechou": False, "medidos": [DIA_31], "vazias": (), "controle": ControleEmMemoria()}

        class Conexao:
            def close(self):
                montagem["fechou"] = True

        def montar_bordas(ambiente, contratos):
            bordas = [(c, ContadorFalso(c, montagem["medidos"], montagem["vazias"])) for c in contratos]
            return bordas, montagem["controle"], Conexao()

        monkeypatch.setattr(tarefa, "montar_bordas", montar_bordas)
        return montagem

    def test_source_recebida_sai_com_zero_e_sem_linha_de_erro(self, montagem, caplog):
        with caplog.at_level(logging.INFO):
            assert tarefa.main(["--data", "2026-05-31"], {}) == 0
        assert montagem["fechou"]
        assert not [r for r in caplog.records if r.levelno >= logging.ERROR]

    def test_lote_sem_contratos_grava_atrasada_e_depois_sai_com_um(self, montagem, caplog):
        montagem["vazias"] = ("contratos",)
        with caplog.at_level(logging.INFO):
            assert tarefa.main(["--data", "2026-05-31"], {}) == 1
        assert montagem["controle"].linhas[("source1", MAIO)].estado is Estado.ATRASADA
        erros = [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR]
        assert erros == ["evento=source_atrasada source=source1 data=2026-05-31 data_esperada=2026-05-31"]
        assert montagem["fechou"]

    def test_reprocesso_de_dia_antigo_loga_tambem_o_dia_que_esta_atrasado(self, montagem, caplog):
        montagem["controle"].gravar(EstadoDaSource("source1", MAIO, Estado.ATRASADA, DIA_31, 30))
        montagem["medidos"] = [DIA_30]
        with caplog.at_level(logging.INFO):
            assert tarefa.main(["--data", "2026-05-30"], {}) == 1
        erros = [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR]
        assert erros == ["evento=source_atrasada source=source1 data=2026-05-30 data_esperada=2026-05-31"]

    def test_falha_no_meio_da_execucao_fecha_a_conexao(self, montagem, monkeypatch):
        def gravar(estado):
            raise RuntimeError("falha simulada")

        monkeypatch.setattr(montagem["controle"], "gravar", gravar)
        assert tarefa.main(["--data", "2026-05-31"], {}) == 1
        assert montagem["fechou"]

    def test_erro_inesperado_leva_so_o_tipo_ao_log(self, monkeypatch, caplog):
        def montar_bordas(ambiente, contratos):
            raise RuntimeError(CANARIO_NOME)

        monkeypatch.setattr(tarefa, "montar_bordas", montar_bordas)
        with caplog.at_level(logging.DEBUG):
            assert tarefa.main(["--data", "2026-05-31"], {}) == 1
        assert "evento=estado_sources_falhou data=2026-05-31 erro=RuntimeError" in caplog.text
        assert CANARIO_NOME not in caplog.text

    def test_sem_nenhum_contrato_integrado_a_tarefa_falha(self, montagem, monkeypatch):
        monkeypatch.setattr(tarefa.contrato, "contratos_integrados", list)
        assert tarefa.main(["--data", "2026-05-31"], {}) == 1
        assert montagem["controle"].linhas == {}

    @pytest.mark.parametrize("argumentos", [[], ["--data", "31/05/2026"]])
    def test_data_ausente_ou_invalida_e_erro_de_uso(self, argumentos):
        with pytest.raises(SystemExit) as erro:
            tarefa.main(argumentos, {})
        assert erro.value.code == 2

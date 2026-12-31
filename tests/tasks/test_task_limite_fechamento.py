"""Testes da tarefa do limite no fechamento: contador em memória, sem Snowflake nem credencial."""

import logging
from datetime import date, datetime

import pytest
import task_limite_fechamento as tarefa
from log_sem_dado_pessoal import CANARIOS, achar_dado_pessoal

from zelo_pipeline.domain import contrato
from zelo_pipeline.domain.qualidade import FechamentoImpedido, LimiteExcedido, regras_do_contrato
from zelo_pipeline.ports.contador_de_rejeitados import (
    ContadorDeRejeitados,
    LoteGravado,
    Medicao,
    RejeitadosDaRegra,
)

MES = date(2026, 1, 1)
DIA_10 = date(2026, 1, 10)
DIA_31 = date(2026, 1, 31)
CANARIO_NOME = CANARIOS[0]
GRAVADO_EM = datetime(2026, 2, 1, 8, 0)
MEDIDA_EM = datetime(2026, 2, 1, 9, 0)


def carregar(nome: str) -> dict:
    return contrato.carregar_contrato(contrato.caminho_do_contrato(nome))


@pytest.fixture(scope="module")
def source1() -> dict:
    """Carga em `foto`."""
    return carregar("source1")


@pytest.fixture(scope="module")
def sintetico() -> dict:
    """Carga em `delta`, que é o padrão."""
    return carregar("zelo_sintetico")


class ContadorFalso(ContadorDeRejeitados):
    """Lotes de cada tabela, com os rejeitados plantados por (tabela, data, regra) e o que ficou sem medição."""

    def __init__(self, odcs, lotes=(DIA_10, DIA_31), rejeitados=None, sem_medicao=(), gravado_em=None):
        self._regras = regras_do_contrato(odcs)
        self._lotes = list(lotes)
        self._rejeitados = rejeitados or {}
        self._sem_medicao = set(sem_medicao)
        self._gravado_em = gravado_em or {}
        self.atualizadas: list[str] = []
        self.contados: list[tuple[str, date]] = []

    def _nomes(self, tabela):
        return [r.nome for r in self._regras if r.tabela == tabela]

    def atualizar(self, tabela):
        self.atualizadas.append(tabela)

    def particoes(self, tabela, mes):
        assert tabela in self.atualizadas, "listou antes de atualizar as externas"
        return self._lotes

    def medicao(self, tabela, data_processamento):
        if (tabela, data_processamento) in self._sem_medicao:
            return None
        avaliadas = frozenset((r.nome, r.versao) for r in self._regras if r.tabela == tabela)
        return Medicao(avaliadas, 100, MEDIDA_EM)

    def lote(self, tabela, data_processamento):
        return LoteGravado(100, self._gravado_em.get((tabela, data_processamento), GRAVADO_EM))

    def contar(self, tabela, data_processamento):
        self.contados.append((tabela, data_processamento))
        return [
            RejeitadosDaRegra(nome, self._rejeitados.get((tabela, data_processamento, nome), 0), 100)
            for nome in self._nomes(tabela)
        ]


class ExecutarTest:
    def test_mes_limpo_fecha_com_o_resultado_de_cada_regra(self, source1):
        resultados = tarefa.executar(MES, [(source1, ContadorFalso(source1))])
        assert len(resultados) == len(regras_do_contrato(source1))
        assert not any(r.erro for r in resultados)

    def test_foto_conta_so_o_ultimo_lote_e_fecha_com_o_erro_ja_corrigido(self, source1):
        sujo = {("contratos", DIA_10, "saldo_devedor_nao_negativo"): 1}
        contador = ContadorFalso(source1, rejeitados=sujo)
        tarefa.executar(MES, [(source1, contador)])
        assert {lote for _, lote in contador.contados} == {DIA_31}

    def test_delta_soma_os_lotes_e_aborta_com_o_erro_do_meio_do_mes(self, sintetico):
        sujo = {("contratos", DIA_10, "saldo_devedor_nao_negativo"): 1}
        with pytest.raises(LimiteExcedido, match=r"saldo_devedor_nao_negativo \(rejeitados=1, total=200\)"):
            tarefa.executar(MES, [(sintetico, ContadorFalso(sintetico, rejeitados=sujo))])

    def test_o_aborto_lista_todas_as_regras_estouradas_de_todas_as_sources(self, source1, sintetico):
        contadores = [
            (source1, ContadorFalso(source1, rejeitados={("parcelas", DIA_31, "valor_devido_nao_negativo"): 2})),
            (sintetico, ContadorFalso(sintetico, rejeitados={("contratos", DIA_31, "saldo_devedor_nao_negativo"): 1})),
        ]
        with pytest.raises(LimiteExcedido) as erro:
            tarefa.executar(MES, contadores)
        assert "source1.parcelas.valor_devido_nao_negativo" in str(erro.value)
        assert "zelo_sintetico.contratos.saldo_devedor_nao_negativo" in str(erro.value)

    def test_lote_de_referencia_sem_medicao_impede_o_fechamento(self, source1):
        contador = ContadorFalso(source1, sem_medicao={("pagamentos", DIA_31)})
        with pytest.raises(FechamentoImpedido, match=r"source1\.pagamentos: lote 2026-01-31 sem medição"):
            tarefa.executar(MES, [(source1, contador)])

    def test_lote_fora_da_referencia_sem_medicao_nao_impede_a_foto(self, source1):
        contador = ContadorFalso(source1, sem_medicao={("pagamentos", DIA_10)})
        resultados = tarefa.executar(MES, [(source1, contador)])
        assert not any(r.erro for r in resultados)

    def test_delta_exige_a_medicao_de_todos_os_lotes(self, sintetico):
        contador = ContadorFalso(sintetico, sem_medicao={("parcelas", DIA_10)})
        with pytest.raises(FechamentoImpedido, match="zelo_sintetico.parcelas: lote 2026-01-10"):
            tarefa.executar(MES, [(sintetico, contador)])

    def test_lote_regravado_depois_da_medicao_impede_o_fechamento(self, source1):
        contador = ContadorFalso(source1, gravado_em={("parcelas", DIA_31): datetime(2026, 2, 1, 10, 0)})
        with pytest.raises(FechamentoImpedido, match="source1.parcelas: lote 2026-01-31 sem medição"):
            tarefa.executar(MES, [(source1, contador)])

    def test_foto_sem_o_ultimo_lote_impede_e_lista_cada_tabela_de_cada_source(self, source1, sintetico):
        contadores = [
            (source1, ContadorFalso(source1, lotes=[DIA_10])),
            (sintetico, ContadorFalso(sintetico, lotes=[])),
        ]
        with pytest.raises(FechamentoImpedido) as erro:
            tarefa.executar(MES, contadores)
        mensagem = str(erro.value)
        for tabela in ("source1.contratos", "source1.parcelas", "source1.pagamentos"):
            assert f"{tabela}: o último lote do mês 2026-01 (2026-01-31) não existe" in mensagem
        assert "zelo_sintetico.contratos: nenhum lote no mês 2026-01" in mensagem

    def test_contagem_impossivel_impede_com_a_tabela_e_o_lote(self, source1):
        # Mais rejeitado que registro: o lote mudou depois de medido.
        sujo = {("contratos", DIA_31, "cpf_presente"): 101}
        with pytest.raises(FechamentoImpedido, match=r"source1\.contratos: lote 2026-01-31: contagem fora"):
            tarefa.executar(MES, [(source1, ContadorFalso(source1, rejeitados=sujo))])

    def test_medicao_vencida_numa_tabela_e_estouro_em_outra_saem_no_mesmo_aborto(self, source1):
        contador = ContadorFalso(
            source1,
            gravado_em={("pagamentos", DIA_31): datetime(2026, 2, 1, 10, 0)},
            rejeitados={("contratos", DIA_31, "cpf_presente"): 2},
        )
        with pytest.raises(FechamentoImpedido) as erro:
            tarefa.executar(MES, [(source1, contador)])
        mensagem = str(erro.value)
        assert "source1.pagamentos: lote 2026-01-31 sem medição" in mensagem
        assert "source1.contratos.cpf_presente (rejeitados=2, total=100)" in mensagem

    def test_lote_ausente_numa_source_nao_esconde_o_estouro_da_outra(self, source1, sintetico):
        sujo = {("contratos", DIA_31, "saldo_devedor_nao_negativo"): 1}
        contadores = [
            (source1, ContadorFalso(source1, lotes=[DIA_10])),
            (sintetico, ContadorFalso(sintetico, rejeitados=sujo)),
        ]
        with pytest.raises(FechamentoImpedido) as erro:
            tarefa.executar(MES, contadores)
        mensagem = str(erro.value)
        assert "source1.contratos: o último lote do mês 2026-01 (2026-01-31) não existe" in mensagem
        assert "zelo_sintetico.contratos.saldo_devedor_nao_negativo (rejeitados=1, total=200)" in mensagem

    def test_delta_cita_o_estouro_do_lote_contado_como_contagem_parcial(self, sintetico):
        contador = ContadorFalso(
            sintetico,
            sem_medicao={("contratos", DIA_31)},
            rejeitados={("contratos", DIA_10, "saldo_devedor_nao_negativo"): 1},
        )
        with pytest.raises(FechamentoImpedido) as erro:
            tarefa.executar(MES, [(sintetico, contador)])
        assert "saldo_devedor_nao_negativo (rejeitados=1, total=100, contagem parcial)" in str(erro.value)

    def test_delta_segue_contando_os_lotes_depois_de_um_sem_medicao(self, sintetico):
        contador = ContadorFalso(
            sintetico,
            sem_medicao={("contratos", DIA_10)},
            rejeitados={("contratos", DIA_31, "saldo_devedor_nao_negativo"): 1},
        )
        with pytest.raises(FechamentoImpedido) as erro:
            tarefa.executar(MES, [(sintetico, contador)])
        assert "saldo_devedor_nao_negativo (rejeitados=1, total=100, contagem parcial)" in str(erro.value)

    def test_delta_segue_contando_os_lotes_depois_de_uma_contagem_impossivel(self, sintetico):
        sujo = {
            ("contratos", DIA_10, "saldo_devedor_nao_negativo"): 101,
            ("contratos", DIA_31, "saldo_devedor_nao_negativo"): 1,
        }
        with pytest.raises(FechamentoImpedido) as erro:
            tarefa.executar(MES, [(sintetico, ContadorFalso(sintetico, rejeitados=sujo))])
        mensagem = str(erro.value)
        assert "zelo_sintetico.contratos: lote 2026-01-10: contagem fora" in mensagem
        assert "saldo_devedor_nao_negativo (rejeitados=1, total=100, contagem parcial)" in mensagem

    def test_reexecutar_o_mesmo_mes_da_o_mesmo_resultado(self, source1):
        contador = ContadorFalso(source1)
        assert tarefa.executar(MES, [(source1, contador)]) == tarefa.executar(MES, [(source1, contador)])


class LerMesTest:
    def test_aaaa_mm_vira_o_primeiro_dia(self):
        assert tarefa.ler_mes("2026-01") == MES

    @pytest.mark.parametrize("texto", ["2026-1", "2026-13", "2026-01-31", "202601", ""])
    def test_formato_invalido_falha(self, texto):
        with pytest.raises(ValueError):
            tarefa.ler_mes(texto)


class MainTest:
    """Liga contadores em memória e confere o código de saída, o fechamento da conexão e o que vai ao log."""

    @pytest.fixture
    def montagem(self, monkeypatch):
        montagem = {"fechou": False, "rejeitados": {}, "sem_medicao": set()}

        class Conexao:
            def close(self):
                montagem["fechou"] = True

        def montar_bordas(ambiente, contratos):
            montagem["sources"] = [contrato.source(c) for c in contratos]
            falhas = {"rejeitados": montagem["rejeitados"], "sem_medicao": montagem["sem_medicao"]}
            bordas = [(c, ContadorFalso(c, **falhas)) for c in contratos]
            return bordas, Conexao()

        monkeypatch.setattr(tarefa, "montar_bordas", montar_bordas)
        return montagem

    def test_mes_limpo_sai_com_zero_conta_so_as_sources_integradas_e_fecha_a_conexao(self, montagem):
        # O contrato sintético não declara `entrega_esperada`.
        assert tarefa.main(["--mes", "2026-01"], {}) == 0
        assert montagem["sources"] == ["source1"] and montagem["fechou"]

    def test_sem_source_integrada_o_mes_nao_passa_como_limpo(self, montagem, monkeypatch, caplog):
        monkeypatch.setattr(tarefa.contrato, "contratos_integrados", lambda: [])
        with caplog.at_level(logging.DEBUG):
            assert tarefa.main(["--mes", "2026-01"], {}) == 1
        assert "nenhum contrato integrado" in caplog.text
        assert "sources" not in montagem

    def test_limite_estourado_sai_com_um_e_loga_as_regras_sem_dado(self, montagem, caplog):
        montagem["rejeitados"] = {("contratos", DIA_31, "cpf_presente"): 1}
        with caplog.at_level(logging.DEBUG):
            assert tarefa.main(["--mes", "2026-01"], {}) == 1
        assert "source1.contratos.cpf_presente (rejeitados=1, total=100)" in caplog.text
        assert achar_dado_pessoal(caplog.text) == []
        assert montagem["fechou"]

    def test_impedimento_e_estouro_saem_com_um_e_o_log_leva_o_mes_e_as_duas_falhas(self, montagem, caplog):
        montagem["sem_medicao"] = {("pagamentos", DIA_31)}
        montagem["rejeitados"] = {("contratos", DIA_31, "cpf_presente"): 1}
        with caplog.at_level(logging.DEBUG):
            assert tarefa.main(["--mes", "2026-01"], {}) == 1
        assert "fechamento abortado mes=2026-01: " in caplog.text
        assert "source1.pagamentos: lote 2026-01-31 sem medição" in caplog.text
        assert "source1.contratos.cpf_presente (rejeitados=1, total=100)" in caplog.text
        assert achar_dado_pessoal(caplog.text) == []
        assert montagem["fechou"]

    def test_erro_inesperado_so_leva_o_tipo_ao_log(self, monkeypatch, caplog):
        def montar_bordas(ambiente, contratos):
            raise RuntimeError(CANARIO_NOME)

        monkeypatch.setattr(tarefa, "montar_bordas", montar_bordas)
        with caplog.at_level(logging.DEBUG):
            assert tarefa.main(["--mes", "2026-01"], {}) == 1
        assert "fechamento falhou: RuntimeError" in caplog.text
        assert CANARIO_NOME not in caplog.text

    def test_variavel_ausente_sai_com_um_so_com_os_nomes(self, caplog):
        with caplog.at_level(logging.DEBUG):
            assert tarefa.main(["--mes", "2026-01"], {"SNOWFLAKE_ROLE": CANARIO_NOME}) == 1
        assert "SNOWFLAKE_ACCOUNT" in caplog.text and CANARIO_NOME not in caplog.text

    @pytest.mark.parametrize(
        "argumentos",
        [[], ["--mes", "2026-13"], ["--mes", "2026-01", "--contratos", "source1"]],
    )
    def test_argumento_ausente_ou_invalido_e_erro_de_uso(self, argumentos):
        with pytest.raises(SystemExit) as erro:
            tarefa.main(argumentos, {})
        assert erro.value.code == 2

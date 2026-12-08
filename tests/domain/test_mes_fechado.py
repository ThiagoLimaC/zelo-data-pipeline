"""Testes da regra do mês fechado: período, prefixo, conferência de contagem, de retenção e de reprodução, metadados."""

from datetime import UTC, date, datetime

import pytest

from zelo_pipeline.domain import mes_fechado as mf
from zelo_pipeline.domain.mes_fechado import Assinatura
from zelo_pipeline.ports.mes_fechado import ArquivoDescarregado, Retencao

AGORA = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)


class PeriodoTest:
    def test_mes_de_uma_data_no_meio(self):
        periodo = mf.periodo_do_mes(date(2026, 3, 17))
        assert (periodo.mes, periodo.inicio, periodo.fim) == ("2026-03", date(2026, 3, 1), date(2026, 4, 1))

    def test_dezembro_vira_o_janeiro_seguinte(self):
        assert mf.periodo_do_mes(date(2026, 12, 31)).fim == date(2027, 1, 1)

    def test_o_mesmo_mes_para_qualquer_dia_dele(self):
        assert mf.periodo_do_mes(date(2026, 2, 1)) == mf.periodo_do_mes(date(2026, 2, 28))


def test_prefixo_tem_nivel_mes_e_versao():
    assert mf.prefixo("mart_n0_contratos", "2026-03") == "mart_n0_contratos/mes=2026-03/v1/"


def test_prefixo_recusa_nivel_fora_do_formato():
    with pytest.raises(ValueError, match="nível"):
        mf.prefixo("../outro", "2026-03")


class ContagemTest:
    def test_soma_das_linhas_dos_arquivos_igual_a_da_tabela(self):
        arquivos = [ArquivoDescarregado("a.parquet", 7), ArquivoDescarregado("b.parquet", 5)]
        assert mf.conferir_contagem("par", arquivos, 12) == 12

    def test_diferenca_aborta_e_diz_so_as_contagens(self):
        arquivos = [ArquivoDescarregado("a.parquet", 7)]
        with pytest.raises(mf.ContagemDivergente) as erro:
            mf.conferir_contagem("par", arquivos, 12)
        assert "par" in str(erro.value) and "7" in str(erro.value) and "12" in str(erro.value)

    def test_sem_arquivo_e_sem_linha_confere(self):
        assert mf.conferir_contagem("quarentena_parcelas", [], 0) == 0

    def test_arquivo_a_mais_com_a_tabela_vazia_aborta(self):
        with pytest.raises(mf.ContagemDivergente):
            mf.conferir_contagem("par", [ArquivoDescarregado("a.parquet", 1)], 0)

    def test_linhas_negativas_sao_recusadas(self):
        with pytest.raises(ValueError):
            ArquivoDescarregado("a.parquet", -1)


def test_hmac_restante_aborta_a_copia():
    mf.exigir_hmac_eliminado(0)
    with pytest.raises(mf.HmacNaoEliminado, match="3"):
        mf.exigir_hmac_eliminado(3)


class MesTerminadoTest:
    def test_ultimo_dia_de_mes_passado_passa(self):
        mf.exigir_mes_terminado(date(2026, 1, 31), date(2026, 2, 5))

    def test_ultimo_dia_no_proprio_dia_ainda_aborta(self):
        with pytest.raises(mf.MesNaoTerminado, match="só termina"):
            mf.exigir_mes_terminado(date(2026, 2, 28), date(2026, 2, 28))

    def test_dia_seguinte_ao_ultimo_passa(self):
        mf.exigir_mes_terminado(date(2026, 2, 28), date(2026, 3, 1))

    def test_dia_no_meio_do_mes_aborta(self):
        with pytest.raises(mf.MesNaoTerminado, match="último dia"):
            mf.exigir_mes_terminado(date(2026, 1, 20), date(2026, 2, 5))

    def test_ultimo_dia_que_ainda_nao_chegou_aborta(self):
        with pytest.raises(mf.MesNaoTerminado, match="só termina"):
            mf.exigir_mes_terminado(date(2026, 12, 31), date(2026, 11, 24))

    def test_ano_bissexto_tem_29_dias(self):
        assert mf.dias_do_mes(mf.periodo_do_mes(date(2028, 2, 10))) == 29


class RetencaoTest:
    def test_cinco_anos_a_partir_de_agora(self):
        assert mf.retencao_ate(AGORA) == datetime(2031, 11, 24, 12, 0, tzinfo=UTC)

    def test_trunca_ao_segundo_para_bater_com_o_que_o_s3_devolve(self):
        quebrado = datetime(2026, 11, 24, 12, 0, 0, 987654, tzinfo=UTC)
        assert mf.retencao_ate(quebrado) == datetime(2031, 11, 24, 12, 0, tzinfo=UTC)

    def test_29_de_fevereiro_cai_no_28(self):
        assert mf.retencao_ate(datetime(2028, 2, 29, tzinfo=UTC)) == datetime(2033, 2, 28, tzinfo=UTC)

    def test_em_dias_soma_os_dias_e_ignora_os_anos(self):
        assert mf.retencao_ate(AGORA, dias=7) == datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
        assert mf.retencao_ate(AGORA, anos=5, dias=7) == mf.retencao_ate(AGORA, dias=7)

    def test_em_dias_trunca_ao_segundo(self):
        assert mf.retencao_ate(AGORA, dias=1).microsecond == 0

    @pytest.mark.parametrize("dias", [0, -1])
    def test_dias_nao_positivo_aborta(self, dias):
        with pytest.raises(ValueError):
            mf.retencao_ate(AGORA, dias=dias)

    def test_governanca_com_prazo_suficiente_confere(self):
        mf.conferir_retencao("chave", Retencao("GOVERNANCE", mf.retencao_ate(AGORA)), mf.retencao_ate(AGORA))

    def test_sem_retencao_aborta(self):
        with pytest.raises(mf.RetencaoNaoConferida, match="chave"):
            mf.conferir_retencao("chave", None, mf.retencao_ate(AGORA))

    def test_modo_diferente_de_governanca_aborta(self):
        ate = mf.retencao_ate(AGORA)
        with pytest.raises(mf.RetencaoNaoConferida):
            mf.conferir_retencao("chave", Retencao("COMPLIANCE", ate), ate)

    def test_prazo_menor_que_o_pedido_aborta(self):
        ate = mf.retencao_ate(AGORA)
        curto = Retencao("GOVERNANCE", datetime(2027, 1, 1, tzinfo=UTC))
        with pytest.raises(mf.RetencaoNaoConferida):
            mf.conferir_retencao("chave", curto, ate)


class MetadadosTest:
    def test_traz_so_os_campos_da_adr_sem_dado_pessoal(self):
        periodo = mf.periodo_do_mes(date(2026, 3, 17))
        dados = mf.metadados(
            periodo, {"par": 12}, "abc123", "tarefas:v1", AGORA, mf.retencao_ate(AGORA), 3, somas_de_hash={"par": "7"}
        )
        assert dados == {
            "mes_de_referencia": "2026-03",
            "versao": "v1",
            "motivo": "publicação inicial",
            "commit": "abc123",
            "imagem": "tarefas:v1",
            "linhas_por_nivel": {"par": 12},
            "somas_de_hash": {"par": "7"},
            "dias_cobertos": 3,
            "dias_do_mes": 31,
            "publicado_em": "2026-11-24T12:00:00+00:00",
            "retencao_ate": "2031-11-24T12:00:00+00:00",
            "retencao_conferida": True,
        }

    def test_somas_de_hash_por_nivel_entram_no_registro(self):
        periodo = mf.periodo_do_mes(date(2026, 3, 17))
        somas = {"par": "123456789012345678901234567890", "quarentena_parcelas": "0"}
        dados = mf.metadados(
            periodo, {"par": 12}, "abc123", "tarefas:v1", AGORA, mf.retencao_ate(AGORA), 3, somas_de_hash=somas
        )
        assert dados["somas_de_hash"] == somas
        assert dados["linhas_por_nivel"] == {"par": 12}

    def test_sem_somas_de_hash_a_chamada_e_recusada(self):
        periodo = mf.periodo_do_mes(date(2026, 3, 17))
        with pytest.raises(TypeError, match="somas_de_hash"):
            mf.metadados(periodo, {"par": 12}, "abc123", "tarefas:v1", AGORA, mf.retencao_ate(AGORA), 3)


class ReproducaoTest:
    def test_mesma_contagem_e_mesma_soma_devolve_a_assinatura_da_reexecucao(self):
        antes = Assinatura(linhas=12, soma_de_hash=987654321)
        assert mf.conferir_reproducao("par", antes, Assinatura(12, 987654321)) == Assinatura(12, 987654321)

    def test_mes_vazio_nos_dois_lados_confere(self):
        vazia = Assinatura(linhas=0, soma_de_hash=0)
        assert mf.conferir_reproducao("quarentena_parcelas", vazia, Assinatura(0, 0)) == vazia

    def test_linha_a_mais_aborta_e_diz_o_nivel_e_so_os_numeros(self):
        with pytest.raises(mf.ReproducaoDivergente) as erro:
            mf.conferir_reproducao("par", Assinatura(12, 500), Assinatura(13, 500))
        assert str(erro.value) == "nível par: contagem 12 antes e 13 depois"

    def test_linha_a_menos_aborta(self):
        with pytest.raises(mf.ReproducaoDivergente) as erro:
            mf.conferir_reproducao("par", Assinatura(13, 500), Assinatura(12, 500))
        assert str(erro.value) == "nível par: contagem 13 antes e 12 depois"

    def test_mesma_contagem_com_soma_diferente_aborta(self):
        with pytest.raises(mf.ReproducaoDivergente) as erro:
            mf.conferir_reproducao("mart_n0_contratos", Assinatura(6, 100), Assinatura(6, 101))
        assert str(erro.value) == "nível mart_n0_contratos: soma de hash 100 antes e 101 depois"

    def test_contagem_e_soma_diferentes_dizem_as_duas(self):
        with pytest.raises(mf.ReproducaoDivergente) as erro:
            mf.conferir_reproducao("par", Assinatura(1, 2), Assinatura(3, 4))
        assert "contagem 1 antes e 3 depois" in str(erro.value)
        assert "soma de hash 2 antes e 4 depois" in str(erro.value)

    def test_soma_de_um_registro_a_menos_e_um_a_mais_nao_se_cancela_com_a_contagem(self):
        with pytest.raises(mf.ReproducaoDivergente):
            mf.conferir_reproducao("par", Assinatura(2, 10), Assinatura(2, 7))

    def test_contagem_negativa_e_recusada(self):
        with pytest.raises(ValueError):
            Assinatura(linhas=-1, soma_de_hash=0)

    def test_soma_negativa_e_recusada(self):
        with pytest.raises(ValueError):
            Assinatura(linhas=1, soma_de_hash=-1)

    def test_no_sintetico_nenhuma_coluna_fica_fora_do_criterio_de_igual(self):
        assert mf.COLUNAS_FORA_DO_IGUAL == ()


class SomaEmTextoTest:
    def test_soma_acima_de_2_elevado_a_53_vai_e_volta_sem_perder_precisao(self):
        soma = 18446744073709551615
        assert mf.soma_em_texto(soma) == "18446744073709551615"
        assert mf.soma_do_texto("18446744073709551615") == soma

    def test_zero_vai_e_volta(self):
        assert mf.soma_do_texto(mf.soma_em_texto(0)) == 0

    @pytest.mark.parametrize("texto", ["", "-1", "1.5", "abc", " 7", "1e3", "٣"])
    def test_texto_que_nao_e_decimal_sem_sinal_aborta_sem_o_valor(self, texto):
        with pytest.raises(ValueError) as erro:
            mf.soma_do_texto(texto)
        assert texto not in str(erro.value) or texto == ""

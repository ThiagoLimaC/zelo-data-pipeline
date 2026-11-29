"""Testes da regra do mês fechado: período, prefixo, conferência de contagem e de retenção, metadados."""

from datetime import UTC, date, datetime

import pytest

from zelo_pipeline.domain import mes_fechado as mf
from zelo_pipeline.domain.mes_fechado import ArquivoDescarregado, Retencao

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
        dados = mf.metadados(periodo, {"par": 12}, "abc123", "tarefas:v1", AGORA, mf.retencao_ate(AGORA), 3)
        assert dados == {
            "mes_de_referencia": "2026-03",
            "versao": "v1",
            "motivo": "publicação inicial",
            "commit": "abc123",
            "imagem": "tarefas:v1",
            "linhas_por_nivel": {"par": 12},
            "dias_cobertos": 3,
            "dias_do_mes": 31,
            "publicado_em": "2026-11-24T12:00:00+00:00",
            "retencao_ate": "2031-11-24T12:00:00+00:00",
            "retencao_conferida": True,
        }

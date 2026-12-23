"""Testes das regras de qualidade, da quarentena e do limite de rejeitados (regra 12, seção 2.3)."""

import logging
from datetime import date

import polars as pl
import pytest

from zelo_pipeline.domain import contrato, qualidade
from zelo_pipeline.domain.qualidade import Limite, Modo, Regra

PESSOAIS = ("cpf_cliente",)


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO)


@pytest.fixture(scope="module")
def regras(odcs) -> list[Regra]:
    return qualidade.regras_do_contrato(odcs)


def contratos(*linhas: dict) -> pl.DataFrame:
    """Lote de contratos já mascarado; cada linha sobrescreve o registro bom."""
    base = {
        "id_contrato": "c1",
        "id_substituto": "s1",
        "status": "ativo",
        "data_origem": date(2026, 1, 5),
        "valor_principal": 1000.0,
        "saldo_devedor": 800.0,
        "cpf_motivo": None,
        "cpf_hmac": None,
    }
    esquema = {"cpf_motivo": pl.String, "cpf_hmac": pl.String, "id_substituto": pl.String}
    return pl.DataFrame([{**base, **linha} for linha in linhas], schema_overrides=esquema)


def parcelas(*linhas: dict) -> pl.DataFrame:
    base = {
        "id_parcela": "p1",
        "id_contrato": "c1",
        "situacao": "aberta",
        "data_vencimento": date(2026, 3, 1),
        "valor_devido": 100.0,
    }
    return pl.DataFrame([{**base, **linha} for linha in linhas])


def regras_da_quarentena(resultado: qualidade.Resultado) -> list[str]:
    return sorted(resultado.quarentena["regra"].to_list())


class RegrasDeQualidadeTest:
    def test_registros_bons_passam_sem_quarentena(self, regras):
        lote = contratos({"id_contrato": "c1"}, {"id_contrato": "c2", "id_substituto": "s2"})
        resultado = qualidade.avaliar(lote, "contratos", regras, Modo.INCREMENTAL, PESSOAIS)
        assert resultado.bons.height == 2
        assert resultado.quarentena.height == 0

    def test_valor_fora_da_faixa_vai_para_a_quarentena_e_o_lote_segue(self, regras):
        lote = contratos({"id_contrato": "c1"}, {"id_contrato": "c2", "saldo_devedor": -1.0})
        resultado = qualidade.avaliar(lote, "contratos", regras, Modo.INCREMENTAL, PESSOAIS)
        assert resultado.bons["id_contrato"].to_list() == ["c1"]
        assert regras_da_quarentena(resultado) == ["saldo_devedor_nao_negativo"]
        assert resultado.quarentena["versao_regra"].to_list() == [1]

    def test_registro_com_duas_violacoes_gera_duas_linhas_e_nenhum_bom(self, regras):
        lote = contratos({"saldo_devedor": -1.0, "status": "inexistente"})
        resultado = qualidade.avaliar(lote, "contratos", regras, Modo.INCREMENTAL, PESSOAIS)
        assert resultado.bons.height == 0
        assert regras_da_quarentena(resultado) == ["saldo_devedor_nao_negativo", "status_no_dominio"]

    def test_cpf_malformado_e_ausente_viram_regra_de_qualidade(self, regras):
        lote = contratos(
            {"id_contrato": "c1", "id_substituto": None, "cpf_motivo": "malformado", "cpf_hmac": "h"},
            {"id_contrato": "c2", "id_substituto": None, "cpf_motivo": "ausente"},
        )
        resultado = qualidade.avaliar(lote, "contratos", regras, Modo.INCREMENTAL, PESSOAIS)
        assert regras_da_quarentena(resultado) == ["cpf_formato_valido", "cpf_presente"]

    def test_quarentena_guarda_o_registro_mascarado_com_a_regra_e_a_versao(self, regras):
        lote = contratos({"id_substituto": None, "cpf_motivo": "malformado", "cpf_hmac": "h"})
        resultado = qualidade.avaliar(lote, "contratos", regras, Modo.INCREMENTAL, PESSOAIS)
        assert "cpf_cliente" not in resultado.quarentena.columns
        assert {"regra", "versao_regra", "cpf_hmac"} <= set(resultado.quarentena.columns)

    def test_regra_de_parcelas_nao_se_aplica_a_contratos(self, regras):
        lote = parcelas({"valor_devido": -5.0})
        resultado = qualidade.avaliar(lote, "parcelas", regras, Modo.INCREMENTAL, PESSOAIS)
        assert regras_da_quarentena(resultado) == ["valor_devido_nao_negativo"]

    def test_lote_vazio_nao_e_erro(self, regras):
        resultado = qualidade.avaliar(contratos({}).clear(), "contratos", regras, Modo.FECHAMENTO_MENSAL, PESSOAIS)
        assert resultado.bons.height == 0


class DuplicataTest:
    def test_duplicata_exata_e_deduplicada_e_contada_no_log(self, regras, caplog):
        lote = contratos({"id_contrato": "c1"}, {"id_contrato": "c1"}, {"id_contrato": "c2"})
        with caplog.at_level(logging.INFO, logger="qualidade"):
            resultado = qualidade.avaliar(lote, "contratos", regras, Modo.INCREMENTAL, PESSOAIS)
        assert resultado.bons["id_contrato"].to_list() == ["c1", "c2"]
        assert resultado.quarentena.height == 0
        assert resultado.duplicatas_exatas == 1
        assert "duplicatas_exatas=1" in caplog.text

    def test_duplicata_conflitante_manda_todas_as_versoes_da_chave_para_a_quarentena(self, regras):
        lote = contratos({"id_contrato": "c1"}, {"id_contrato": "c1", "saldo_devedor": 5.0}, {"id_contrato": "c2"})
        resultado = qualidade.avaliar(lote, "contratos", regras, Modo.INCREMENTAL, PESSOAIS)
        assert resultado.bons["id_contrato"].to_list() == ["c2"]
        assert regras_da_quarentena(resultado) == ["chave_duplicada_conflitante"] * 2


class LimiteTest:
    @pytest.mark.parametrize(
        ("limite", "rejeitados", "total", "excedido"),
        [
            (Limite(contagem=0), 0, 10, False),
            (Limite(contagem=0), 1, 10, True),
            (Limite(contagem=2), 2, 10, False),
            (Limite(contagem=2), 3, 10, True),
            (Limite(proporcao=0.1), 1, 10, False),
            (Limite(proporcao=0.1), 2, 10, True),
            (Limite(contagem=1, proporcao=0.1), 2, 100, False),  # só a contagem estoura
            (Limite(contagem=1, proporcao=0.1), 2, 10, True),  # as duas estouram
            (Limite(proporcao=0.1), 0, 0, False),
        ],
    )
    def test_so_excede_quando_todos_os_limites_declarados_estouram(self, limite, rejeitados, total, excedido):
        assert limite.excedido(rejeitados, total) is excedido

    @pytest.mark.parametrize("args", [{"contagem": -1}, {"proporcao": 1.5}, {"proporcao": -0.1}])
    def test_limite_fora_do_dominio_e_recusado(self, args):
        with pytest.raises(ValueError, match="domínio"):
            Limite(**args)

    def test_aviso_mais_frouxo_que_o_erro_e_recusado(self):
        with pytest.raises(ValueError, match="mais frouxo"):
            Regra(
                "r",
                1,
                "contratos",
                pl.lit(False),
                limite_aviso=Limite(contagem=5),
                limite_erro=Limite(contagem=1),
                justificativa="teste",
            )

    def test_tolerancia_maior_que_zero_exige_justificativa(self):
        with pytest.raises(ValueError, match="justificativa"):
            Regra("r", 1, "contratos", pl.lit(False), limite_erro=Limite(contagem=3))

    def test_tolerancia_com_justificativa_e_aceita(self):
        regra = Regra("r", 1, "contratos", pl.lit(False), limite_erro=Limite(contagem=3), justificativa="observado")
        assert regra.limite_erro.contagem == 3


def regra_com_erro(limite: Limite) -> list[Regra]:
    return [
        Regra(
            "saldo_negativo",
            1,
            "contratos",
            pl.col("saldo_devedor") < 0,
            limite_aviso=Limite(contagem=0),
            limite_erro=limite,
            justificativa="teste" if limite.contagem else None,
        )
    ]


class DecisaoDoLimiteTest:
    lote = contratos({"id_contrato": "c1", "saldo_devedor": -1.0}, {"id_contrato": "c2"}, {"id_contrato": "c3"})

    def test_incremental_acima_do_limite_de_erro_publica_os_bons_e_nao_aborta(self):
        resultado = qualidade.avaliar(
            self.lote, "contratos", regra_com_erro(Limite(contagem=0)), Modo.INCREMENTAL, PESSOAIS
        )
        assert resultado.bons.height == 2
        assert resultado.quarentena.height == 1
        assert [r.erro for r in resultado.por_regra] == [True]

    def test_fechamento_mensal_acima_do_limite_de_erro_aborta_listando_a_regra(self):
        with pytest.raises(qualidade.LimiteExcedido, match="saldo_negativo") as erro:
            qualidade.avaliar(
                self.lote, "contratos", regra_com_erro(Limite(contagem=0)), Modo.FECHAMENTO_MENSAL, PESSOAIS
            )
        assert "rejeitados=1" in str(erro.value)

    def test_fechamento_mensal_dentro_do_limite_fecha(self):
        resultado = qualidade.avaliar(
            self.lote, "contratos", regra_com_erro(Limite(contagem=1)), Modo.FECHAMENTO_MENSAL, PESSOAIS
        )
        assert resultado.por_regra[0].erro is False
        assert resultado.bons.height == 2

    def test_aviso_acima_do_limite_alerta_e_o_lote_segue_nos_dois_modos(self):
        for modo in Modo:
            resultado = qualidade.avaliar(self.lote, "contratos", regra_com_erro(Limite(contagem=1)), modo, PESSOAIS)
            assert resultado.por_regra[0].aviso is True
            assert resultado.por_regra[0].erro is False

    def test_registra_no_log_o_numero_de_rejeitados_e_o_limite_aplicado(self, caplog):
        with caplog.at_level(logging.INFO, logger="qualidade"):
            qualidade.avaliar(self.lote, "contratos", regra_com_erro(Limite(contagem=1)), Modo.INCREMENTAL, PESSOAIS)
        assert "rejeitados=1" in caplog.text
        assert "limite_erro=" in caplog.text

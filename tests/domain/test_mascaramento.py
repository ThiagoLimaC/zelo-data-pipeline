"""Testes do mascaramento do CPF na borda (regra 6 e security design, seções 4.1 e 4.4)."""

import logging
from datetime import date

import polars as pl
import pytest
from log_sem_dado_pessoal import achar_dado_pessoal

from zelo_pipeline.adapters.mapa_em_memoria import MapaEmMemoria
from zelo_pipeline.domain import contrato, mascaramento

CPF_A = "52998224725"
CPF_B = "11144477735"
CHAVE = b"chave-de-teste"


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO)


def lote(cpfs: list[str | None]) -> pl.DataFrame:
    n = len(cpfs)
    return pl.DataFrame(
        {
            "id_contrato": [f"c{i}" for i in range(n)],
            "cpf_cliente": cpfs,
            "status": ["ativo"] * n,
            "data_origem": [date(2026, 1, 5)] * n,
            "valor_principal": [100.0] * n,
            "saldo_devedor": [50.0] * n,
        }
    )


def mascarar(odcs, cpfs, mapa=None, tabela="contratos") -> pl.DataFrame:
    mapa = mapa or MapaEmMemoria()
    return mascaramento.mascarar(lote(cpfs), odcs, tabela, mapa, CHAVE)


class CpfValidoTest:
    @pytest.mark.parametrize("valor", [CPF_A, CPF_B])
    def test_aceita_cpf_com_digito_verificador_certo(self, valor):
        assert mascaramento.cpf_valido(valor)

    @pytest.mark.parametrize(
        "valor",
        ["", "123", "5299822472", "529982247251", "52998224726", "11111111111", "5299822472a", "529.982.247-25"],
    )
    def test_recusa_o_resto(self, valor):
        assert not mascaramento.cpf_valido(valor)


class MascararTest:
    def test_chave_de_hmac_vazia_e_recusada(self, odcs):
        with pytest.raises(ValueError, match="chave do HMAC"):
            mascaramento.mascarar(lote([CPF_A]), odcs, "contratos", MapaEmMemoria(), b"")

    def test_porta_que_nao_devolve_substituto_aborta_sem_o_valor(self, odcs):
        class MapaDefeituoso:
            def resolver(self, cpfs):
                return {}

        with pytest.raises(ValueError, match="1 CPF") as erro:
            mascaramento.mascarar(lote([CPF_A]), odcs, "contratos", MapaDefeituoso(), CHAVE)
        assert CPF_A not in str(erro.value)

    def test_troca_o_cpf_pelo_substituto_e_tira_a_coluna_pessoal(self, odcs):
        mascarado = mascarar(odcs, [CPF_A, CPF_B])
        assert "cpf_cliente" not in mascarado.columns
        assert mascarado["id_substituto"].null_count() == 0
        assert mascarado["id_substituto"][0] != mascarado["id_substituto"][1]
        assert mascarado["cpf_motivo"].to_list() == [None, None]
        assert mascarado["cpf_hmac"].to_list() == [None, None]

    def test_mesmo_titular_tem_o_mesmo_substituto_no_lote_e_entre_lotes(self, odcs):
        mapa = MapaEmMemoria()
        um = mascarar(odcs, [CPF_A, CPF_A], mapa)
        outro = mascarar(odcs, [CPF_B, CPF_A], mapa)
        assert um["id_substituto"][0] == um["id_substituto"][1] == outro["id_substituto"][1]

    def test_demais_colunas_e_a_ordem_das_linhas_ficam_intactas(self, odcs):
        mascarado = mascarar(odcs, [CPF_A, CPF_B])
        assert mascarado["id_contrato"].to_list() == ["c0", "c1"]
        assert mascarado["valor_principal"].to_list() == [100.0, 100.0]

    def test_cpf_malformado_vai_omitido_com_o_hmac_como_evidencia(self, odcs):
        mascarado = mascarar(odcs, ["11111111111", CPF_A])
        linha = mascarado.row(0, named=True)
        assert linha["id_substituto"] is None
        assert linha["cpf_motivo"] == "malformado"
        assert linha["cpf_hmac"] is not None
        assert mascarado["cpf_motivo"][1] is None

    def test_o_valor_malformado_nao_fica_em_nenhuma_celula(self, odcs):
        mascarado = mascarar(odcs, ["11111111111"])
        celulas = [str(c) for linha in mascarado.rows() for c in linha]
        assert not any("11111111111" in c for c in celulas)

    def test_hmac_repete_para_o_mesmo_valor_ruim_e_muda_com_a_chave(self, odcs):
        um = mascarar(odcs, ["123", "123", "456"])["cpf_hmac"].to_list()
        assert um[0] == um[1] != um[2]
        outra = mascaramento.mascarar(lote(["123"]), odcs, "contratos", MapaEmMemoria(), b"outra")
        assert outra["cpf_hmac"][0] != um[0]

    @pytest.mark.parametrize("ausente", [None, ""])
    def test_cpf_ausente_nao_gera_substituto_nem_hmac(self, odcs, ausente):
        linha = mascarar(odcs, [ausente]).row(0, named=True)
        assert linha["id_substituto"] is None
        assert linha["cpf_motivo"] == "ausente"
        assert linha["cpf_hmac"] is None

    def test_tabela_sem_coluna_pessoal_passa_intacta(self, odcs):
        parcelas = pl.DataFrame({"id_parcela": ["p1"], "valor_devido": [10.0]})
        resultado = mascaramento.mascarar(parcelas, odcs, "parcelas", MapaEmMemoria(), CHAVE)
        assert resultado.equals(parcelas)


class ColunasPublicadasTest:
    def test_pessoal_vira_substituto_e_motivo_sem_o_hmac(self, odcs):
        assert mascaramento.colunas_publicadas(odcs, "contratos") == [
            "id_contrato",
            "status",
            "data_origem",
            "valor_principal",
            "saldo_devedor",
            "id_substituto",
            "cpf_motivo",
        ]

    def test_tabela_sem_coluna_pessoal_fica_como_o_contrato(self, odcs):
        assert mascaramento.colunas_publicadas(odcs, "parcelas") == contrato.colunas(odcs, "parcelas")

    def test_confere_com_o_que_o_mascarar_devolve_sem_o_hmac(self, odcs):
        mascarado = mascarar(odcs, [CPF_A])
        assert [c for c in mascarado.columns if c != "cpf_hmac"] == mascaramento.colunas_publicadas(odcs, "contratos")


class CanarioDoMascaramentoTest:
    def test_mascarar_nao_loga_o_cpf_valido_nem_o_malformado_nem_o_hmac(self, odcs, caplog):
        with caplog.at_level(logging.DEBUG):
            mascarado = mascarar(odcs, [CPF_A, "CANARIO_PESSOAL_DOCUMENTO", CPF_A, None])
        assert CPF_A not in caplog.text and "CANARIO_PESSOAL_DOCUMENTO" not in caplog.text
        assert mascaramento._hmac(CHAVE, "CANARIO_PESSOAL_DOCUMENTO") not in caplog.text
        assert achar_dado_pessoal(caplog.text) == []
        assert mascarado.height == 4

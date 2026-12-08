"""Testes das propriedades do gerador sintético, sozinho: sem contrato, mascaramento nem qualidade."""

from datetime import date, timedelta

import pytest

from zelo_pipeline.adapters.gerador_sintetico import (
    DEFEITOS_DE_QUALIDADE,
    INICIO,
    Defeito,
    GeradorSintetico,
)

CPF_DO_DEFEITO = "11111111111"
SEMENTES = range(40)
DIAS = [INICIO + timedelta(days=n) for n in range(35)]


def _sem_defeito(semente: int) -> GeradorSintetico:
    return GeradorSintetico(semente, defeitos=frozenset())


class ContratosPorDiaTest:
    @pytest.mark.parametrize("semente", SEMENTES)
    def test_cada_dia_de_origem_tem_de_um_a_cinco_contratos(self, semente):
        contratos = _sem_defeito(semente).ler("contratos", INICIO + timedelta(days=29))
        por_dia = contratos.group_by("data_origem").len()["len"].to_list()
        assert len(por_dia) == 30
        assert all(1 <= n <= 5 for n in por_dia)

    def test_os_ids_sao_sequenciais_na_ordem_de_origem(self):
        ids = _sem_defeito(7).ler("contratos", INICIO + timedelta(days=29))["id_contrato"].to_list()
        assert ids == [f"C{i:04d}" for i in range(len(ids))]

    def test_depois_do_ultimo_dia_de_origem_o_lote_para_de_crescer(self):
        gerador = _sem_defeito(7)
        no_ultimo = gerador.ler("contratos", INICIO + timedelta(days=29))
        depois = gerador.ler("contratos", INICIO + timedelta(days=60))
        assert depois["id_contrato"].to_list() == no_ultimo["id_contrato"].to_list()

    def test_o_tamanho_do_universo_vem_dos_parametros(self):
        gerador = GeradorSintetico(7, defeitos=frozenset(), dias_de_origem=3, contratos_por_dia_max=1)
        assert gerador.ler("contratos", INICIO + timedelta(days=10))["id_contrato"].to_list() == [
            "C0000",
            "C0001",
            "C0002",
        ]


class LoteAcumuladoTest:
    @pytest.mark.parametrize("semente", SEMENTES)
    def test_o_lote_de_um_dia_contem_o_do_dia_anterior_e_nunca_diminui(self, semente):
        gerador = _sem_defeito(semente)
        anterior: list[str] = []
        for dia in DIAS:
            ids = gerador.ler("contratos", dia)["id_contrato"].to_list()
            assert ids[: len(anterior)] == anterior, f"semente {semente}, dia {dia}"
            anterior = ids

    def test_as_parcelas_so_pertencem_a_contratos_do_lote(self):
        gerador = _sem_defeito(7)
        data = INICIO + timedelta(days=9)
        ids = set(gerador.ler("contratos", data)["id_contrato"].to_list())
        assert set(gerador.ler("parcelas", data)["id_contrato"].to_list()) == ids


class DeterminismoTest:
    @pytest.mark.parametrize("tabela", ["contratos", "parcelas"])
    def test_mesma_semente_e_data_dao_o_mesmo_lote(self, tabela):
        data = date(2026, 1, 20)
        assert GeradorSintetico(7).ler(tabela, data).equals(GeradorSintetico(7).ler(tabela, data))

    def test_sementes_diferentes_dao_lotes_diferentes(self):
        data = date(2026, 1, 20)
        assert not GeradorSintetico(7).ler("contratos", data).equals(GeradorSintetico(8).ler("contratos", data))

    def test_o_dado_bom_de_um_contrato_nao_muda_de_um_dia_para_o_outro(self):
        gerador = _sem_defeito(7)
        antes = gerador.ler("contratos", date(2026, 1, 10))
        depois = gerador.ler("contratos", date(2026, 1, 20))
        assert depois.head(antes.height).equals(antes)


class DefeitosEmLoteDeUmRegistroTest:
    def _semente_com_um_contrato_no_dia_1(self) -> int:
        for semente in range(200):
            if _sem_defeito(semente).ler("contratos", INICIO).height == 1:
                return semente
        raise AssertionError("nenhuma semente de 0 a 199 dá um só contrato no dia 1")

    def test_lote_de_um_registro_nao_leva_cpf_malformado(self):
        semente = self._semente_com_um_contrato_no_dia_1()
        contratos = GeradorSintetico(semente, defeitos=frozenset({Defeito.CPF_MALFORMADO})).ler("contratos", INICIO)
        assert contratos.height == 1
        assert contratos["cpf_cliente"].to_list() != [CPF_DO_DEFEITO]

    @pytest.mark.parametrize("semente", SEMENTES)
    def test_o_dia_1_nunca_zera_a_bruta_de_contratos(self, semente):
        contratos = GeradorSintetico(semente, defeitos=DEFEITOS_DE_QUALIDADE).ler("contratos", INICIO)
        bons = contratos.filter(contratos["cpf_cliente"] != CPF_DO_DEFEITO)
        assert bons.height >= 1

    def test_lote_com_mais_de_um_registro_leva_exatamente_um_cpf_malformado(self):
        gerador = GeradorSintetico(7, defeitos=frozenset({Defeito.CPF_MALFORMADO}))
        contratos = gerador.ler("contratos", INICIO + timedelta(days=19))
        assert contratos.height > 1
        assert contratos["cpf_cliente"].to_list().count(CPF_DO_DEFEITO) == 1

    def test_lote_com_mais_de_uma_parcela_leva_exatamente_um_valor_negativo(self):
        gerador = GeradorSintetico(7, defeitos=frozenset({Defeito.VALOR_DEVIDO_NEGATIVO}))
        parcelas = gerador.ler("parcelas", INICIO + timedelta(days=19))
        assert parcelas.height > 1
        assert (parcelas["valor_devido"] < 0).sum() == 1

    def test_lote_de_exatamente_dois_registros_ja_leva_o_cpf_malformado(self):
        for semente in range(200):
            gerador = GeradorSintetico(semente, defeitos=frozenset({Defeito.CPF_MALFORMADO}))
            contratos = gerador.ler("contratos", INICIO)
            if contratos.height == 2:
                assert contratos["cpf_cliente"].to_list().count(CPF_DO_DEFEITO) == 1
                return
        raise AssertionError("nenhuma semente de 0 a 199 dá dois contratos no dia 1")

    def test_lote_de_uma_parcela_nao_leva_valor_negativo(self, monkeypatch):
        monkeypatch.setattr("zelo_pipeline.adapters.gerador_sintetico.PARCELAS_POR_CONTRATO", 1)
        gerador = GeradorSintetico(
            7, defeitos=frozenset({Defeito.VALOR_DEVIDO_NEGATIVO}), dias_de_origem=1, contratos_por_dia_max=1
        )
        parcelas = gerador.ler("parcelas", INICIO)
        assert parcelas.height == 1
        assert (parcelas["valor_devido"] < 0).sum() == 0

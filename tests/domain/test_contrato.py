"""Testes da validação de borda pelo contrato ODCS (regra 12: contrato aborta o lote)."""

from datetime import date

import polars as pl
import pytest

from zelo_pipeline.domain import contrato

SEGREDO = "VALOR_QUE_NAO_PODE_VAZAR"


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO)


def lote_contratos(**sobrescritas: list) -> pl.DataFrame:
    colunas = {
        "id_contrato": ["c1", "c2"],
        "cpf_cliente": ["52998224725", None],
        "status": ["ativo", "quitado"],
        "data_origem": [date(2026, 1, 5), date(2026, 2, 7)],
        "valor_principal": [1000.0, 2500.5],
        "saldo_devedor": [800.0, 0.0],
    }
    colunas.update(sobrescritas)
    return pl.DataFrame(colunas)


def violacoes_de(odcs: dict, lote: pl.DataFrame, tabela: str = "contratos") -> list[tuple[str, str]]:
    with pytest.raises(contrato.ContratoViolado) as erro:
        contrato.validar_lote(lote, odcs, tabela)
    return sorted((v.coluna, v.verificacao) for v in erro.value.violacoes)


class CarregarContratoTest:
    def test_le_o_par_de_tabelas(self, odcs):
        assert [t["name"] for t in odcs["schema"]] == ["contratos", "parcelas"]

    def test_acha_a_coluna_pessoal_pela_propriedade_do_contrato(self, odcs):
        assert contrato.colunas_pessoais(odcs, "contratos") == ["cpf_cliente"]
        assert contrato.colunas_pessoais(odcs, "parcelas") == []

    def test_devolve_o_dominio_da_coluna(self, odcs):
        assert "em_atraso" in contrato.dominio(odcs, "contratos", "status")
        assert contrato.dominio(odcs, "contratos", "id_contrato") is None

    def test_devolve_a_chave_primaria_na_ordem_declarada(self, odcs):
        assert contrato.colunas_chave(odcs, "contratos") == ["id_contrato"]
        assert contrato.colunas_chave(odcs, "parcelas") == ["id_parcela"]

    def test_tabela_fora_do_contrato_e_erro(self, odcs):
        with pytest.raises(ValueError, match="tabela_inexistente"):
            contrato.colunas_pessoais(odcs, "tabela_inexistente")


class ValidarLoteTest:
    def test_lote_valido_passa_com_as_colunas_do_contrato(self, odcs):
        lote = contrato.validar_lote(lote_contratos(), odcs, "contratos")
        assert lote.columns == [
            "id_contrato",
            "cpf_cliente",
            "status",
            "data_origem",
            "valor_principal",
            "saldo_devedor",
        ]
        assert lote.height == 2

    def test_coluna_nao_declarada_e_descartada_sem_abortar(self, odcs):
        lote = lote_contratos(telefone=["1", "2"])
        resultado = contrato.validar_lote(lote, odcs, "contratos")
        assert "telefone" not in resultado.columns

    def test_coluna_opcional_ausente_entra_nula_com_o_tipo_do_contrato(self, odcs):
        lote = lote_contratos().drop("cpf_cliente")
        resultado = contrato.validar_lote(lote, odcs, "contratos")
        assert resultado["cpf_cliente"].to_list() == [None, None]
        assert resultado.schema["cpf_cliente"] == pl.String

    def test_coluna_obrigatoria_ausente_aborta(self, odcs):
        lote = lote_contratos().drop("saldo_devedor")
        assert violacoes_de(odcs, lote) == [("saldo_devedor", "coluna_ausente")]

    def test_tipo_errado_aborta(self, odcs):
        lote = lote_contratos(valor_principal=[SEGREDO, "2"])
        assert violacoes_de(odcs, lote) == [("valor_principal", "tipo_diferente_do_contrato")]

    def test_inteiro_onde_o_contrato_diz_number_e_alargado_para_decimal(self, odcs):
        lote = lote_contratos(valor_principal=[1000, 2500])
        resultado = contrato.validar_lote(lote, odcs, "contratos")
        assert resultado.schema["valor_principal"] == pl.Float64

    def test_nulo_em_coluna_obrigatoria_aborta(self, odcs):
        lote = lote_contratos(status=["ativo", None])
        assert violacoes_de(odcs, lote) == [("status", "nulo_em_coluna_obrigatoria")]

    def test_lista_todas_as_violacoes_e_nao_so_a_primeira(self, odcs):
        lote = lote_contratos(valor_principal=["a", "b"], status=[None, "ativo"]).drop("data_origem")
        assert violacoes_de(odcs, lote) == [
            ("data_origem", "coluna_ausente"),
            ("status", "nulo_em_coluna_obrigatoria"),
            ("valor_principal", "tipo_diferente_do_contrato"),
        ]

    def test_mensagem_do_aborto_nao_carrega_o_valor_do_lote(self, odcs):
        lote = lote_contratos(valor_principal=[SEGREDO, SEGREDO])
        with pytest.raises(contrato.ContratoViolado) as erro:
            contrato.validar_lote(lote, odcs, "contratos")
        assert SEGREDO not in str(erro.value)
        assert "valor_principal" in str(erro.value)

    def test_lote_de_parcelas_segue_o_mesmo_caminho(self, odcs):
        parcelas = pl.DataFrame(
            {
                "id_parcela": ["p1"],
                "id_contrato": ["c1"],
                "situacao": ["aberta"],
                "data_vencimento": [date(2026, 3, 1)],
                "valor_devido": [-10.0],
            }
        )
        # valor negativo é defeito de qualidade, não de contrato: o lote passa.
        assert contrato.validar_lote(parcelas, odcs, "parcelas").height == 1

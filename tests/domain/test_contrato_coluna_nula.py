"""Testes da regra de coluna 100% nula: vira o tipo do contrato, e qualquer outra divergência de tipo aborta."""

from datetime import date, datetime

import polars as pl
import pytest

from zelo_pipeline.domain import contrato

CAMINHO = contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml")


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(CAMINHO)


def lote_contratos(**sobrescritas: pl.Series | list) -> pl.DataFrame:
    colunas = {
        "banco": ["credito", "credito"],
        "id_contrato": ["c1", "c2"],
        "status": ["ativo", "quitado"],
        "produto": ["pessoal", "veiculo"],
        "quantidade_parcelas": [3, 3],
        "data_origem": [date(2026, 1, 5), date(2026, 2, 7)],
        "saldo_devedor": [800.0, 0.0],
        "receita_juros_mes": [10.0, 0.0],
    }
    colunas.update(sobrescritas)
    return pl.DataFrame(colunas)


def so_nulos(nome: str, linhas: int = 2) -> pl.Series:
    """Série sem tipo e sem valor, como a de uma coluna que chega 100% nula do driver."""
    return pl.Series(nome, [None] * linhas)


class ColunaNulaTest:
    def test_a_coluna_nula_sem_tipo_e_do_tipo_null_antes_da_regra(self):
        assert so_nulos("id_parceiro").dtype == pl.Null

    @pytest.mark.parametrize(
        ("coluna", "tipo"),
        [
            ("id_parceiro", pl.String),
            ("condicoes_renegociadas", pl.String),
            ("estado", pl.String),
            ("valor_atualizado", pl.Float64),
            ("updated_at", pl.Datetime),
        ],
    )
    def test_coluna_opcional_100_por_cento_nula_passa_e_vira_o_tipo_do_contrato(self, odcs, coluna, tipo):
        lote = lote_contratos(**{coluna: so_nulos(coluna)})
        resultado = contrato.validar_lote(lote, odcs, "contratos")
        assert resultado.schema[coluna] == tipo
        assert resultado[coluna].to_list() == [None, None]

    def test_cpf_100_por_cento_nulo_passa_como_texto(self, odcs):
        resultado = contrato.validar_lote(lote_contratos(cpf_cliente=so_nulos("cpf_cliente")), odcs, "contratos")
        assert resultado.schema["cpf_cliente"] == pl.String

    def test_coluna_obrigatoria_100_por_cento_nula_aborta_por_nulo_e_nao_por_tipo(self, odcs):
        lote = lote_contratos(produto=so_nulos("produto"))
        with pytest.raises(contrato.ContratoViolado) as erro:
            contrato.validar_lote(lote, odcs, "contratos")
        assert [(v.coluna, v.verificacao, v.ocorrencias) for v in erro.value.violacoes] == [
            ("produto", "nulo_em_coluna_obrigatoria", 2)
        ]

    def test_data_obrigatoria_100_por_cento_nula_aborta_por_nulo(self, odcs):
        lote = lote_contratos(data_origem=so_nulos("data_origem"))
        with pytest.raises(contrato.ContratoViolado) as erro:
            contrato.validar_lote(lote, odcs, "contratos")
        assert [(v.coluna, v.verificacao) for v in erro.value.violacoes] == [
            ("data_origem", "nulo_em_coluna_obrigatoria")
        ]

    def test_outra_divergencia_de_tipo_segue_abortando_ao_lado_da_coluna_nula(self, odcs):
        lote = lote_contratos(id_parceiro=so_nulos("id_parceiro"), quantidade_parcelas=["3", "3"])
        with pytest.raises(contrato.ContratoViolado) as erro:
            contrato.validar_lote(lote, odcs, "contratos")
        assert [(v.coluna, v.verificacao) for v in erro.value.violacoes] == [
            ("quantidade_parcelas", "tipo_diferente_do_contrato")
        ]

    def test_coluna_que_ja_tem_valor_nao_e_tocada_pela_regra(self, odcs):
        lote = lote_contratos(updated_at=[datetime(2026, 1, 5, 3), None])
        resultado = contrato.validar_lote(lote, odcs, "contratos")
        assert resultado.schema["updated_at"] == pl.Datetime
        assert resultado["updated_at"].to_list() == [datetime(2026, 1, 5, 3), None]


class LoteVazioTest:
    def test_lote_vazio_com_tipos_do_contrato_passa_e_continua_vazio(self, odcs):
        resultado = contrato.validar_lote(lote_contratos().clear(), odcs, "contratos")
        assert resultado.height == 0
        assert resultado.columns == contrato.colunas(odcs, "contratos")

    def test_lote_vazio_com_todas_as_colunas_sem_tipo_passa_e_ganha_os_tipos_do_contrato(self, odcs):
        vazio = pl.DataFrame({nome: pl.Series(nome, [], dtype=pl.Null) for nome in contrato.colunas(odcs, "parcelas")})
        resultado = contrato.validar_lote(vazio, odcs, "parcelas")
        assert resultado.height == 0
        assert resultado.schema["valor_devido"] == pl.Float64
        assert resultado.schema["data_vencimento"] == pl.Date


class ColunasDaSourceTest:
    @pytest.mark.parametrize(
        ("tabela", "esperado"),
        [
            (
                "contratos",
                [
                    "id_contrato",
                    "cpf_cliente",
                    "status",
                    "produto",
                    "id_parceiro",
                    "condicoes_renegociadas",
                    "quantidade_parcelas",
                    "data_origem",
                    "estado",
                    "saldo_devedor",
                    "valor_atualizado",
                    "receita_juros_mes",
                    "updated_at",
                ],
            ),
            (
                "parcelas",
                ["id_parcela", "id_contrato", "situacao", "data_vencimento", "valor_devido", "updated_at"],
            ),
            (
                "pagamentos",
                ["id_pagamento", "id_parcela", "valor_pago", "data_pagamento", "situacao", "updated_at"],
            ),
        ],
    )
    def test_as_colunas_lidas_da_source_sao_as_do_contrato_sem_o_banco_que_a_extracao_acrescenta(
        self, odcs, tabela, esperado
    ):
        assert contrato.colunas_da_source(odcs, tabela) == esperado

    def test_a_chave_lida_da_source_e_a_do_contrato_sem_o_banco(self, odcs):
        assert contrato.chave_da_source(odcs, "contratos") == ["id_contrato"]
        assert contrato.chave_da_source(odcs, "pagamentos") == ["id_pagamento"]

    def test_tipos_do_contrato_dao_o_tipo_do_polars_de_cada_coluna(self, odcs):
        tipos = contrato.tipos_polars(odcs, "parcelas")
        assert tipos["id_parcela"] == pl.String
        assert tipos["valor_devido"] == pl.Float64
        assert tipos["data_vencimento"] == pl.Date
        assert tipos["updated_at"] == pl.Datetime

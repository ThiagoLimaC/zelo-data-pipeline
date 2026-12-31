"""Testes do contrato ODCS da source 1: forma, chave, dado pessoal e aborto por violação (regra 12)."""

from datetime import date, datetime

import polars as pl
import pytest

from zelo_pipeline.domain import contrato

CAMINHO = contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml")
SEGREDO = "VALOR_QUE_NAO_PODE_VAZAR"

# Tabela de colunas da seção 4.1 do contrato por source, escrita à mão: (coluna, obrigatória).
ESPERADO = {
    "contratos": [
        ("banco", True),
        ("id_contrato", True),
        ("cpf_cliente", False),
        ("status", True),
        ("produto", True),
        ("id_parceiro", False),
        ("condicoes_renegociadas", False),
        ("quantidade_parcelas", True),
        ("data_origem", True),
        ("estado", False),
        ("saldo_devedor", True),
        ("valor_atualizado", False),
        ("receita_juros_mes", True),
        ("updated_at", False),
    ],
    "parcelas": [
        ("banco", True),
        ("id_parcela", True),
        ("id_contrato", True),
        ("situacao", True),
        ("data_vencimento", True),
        ("valor_devido", True),
        ("updated_at", False),
    ],
    "pagamentos": [
        ("banco", True),
        ("id_pagamento", True),
        ("id_parcela", True),
        ("valor_pago", True),
        ("data_pagamento", True),
        ("situacao", True),
        ("updated_at", False),
    ],
}
FAMILIA_CONTATO = {"telefone", "email", "endereco", "cidade", "cep", "renda_mensal"}


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(CAMINHO)


def lote_contratos(**sobrescritas: list) -> pl.DataFrame:
    colunas = {
        "banco": ["credito", "credito"],
        "id_contrato": ["c1", "c2"],
        "cpf_cliente": ["52998224725", None],
        "status": ["ativo", "quitado"],
        "produto": ["pessoal", "veiculo"],
        "quantidade_parcelas": [3, 3],
        "data_origem": [date(2026, 1, 5), date(2026, 2, 7)],
        "saldo_devedor": [800.0, 0.0],
        "receita_juros_mes": [10.0, 0.0],
    }
    colunas.update(sobrescritas)
    return pl.DataFrame(colunas)


def violacoes_de(odcs: dict, lote: pl.DataFrame, tabela: str = "contratos") -> list[tuple[str, str]]:
    with pytest.raises(contrato.ContratoViolado) as erro:
        contrato.validar_lote(lote, odcs, tabela)
    return sorted((v.coluna, v.verificacao) for v in erro.value.violacoes)


class ContratoSource1Test:
    def test_declara_as_tres_tabelas_na_versao_1_0_0(self, odcs):
        assert [t["name"] for t in odcs["schema"]] == ["contratos", "parcelas", "pagamentos"]
        assert odcs["version"] == "1.0.0"

    @pytest.mark.parametrize("tabela", ESPERADO)
    def test_colunas_e_obrigatoriedade_batem_com_a_tabela_do_contrato_por_source(self, odcs, tabela):
        declarado = [
            (c["name"], c["required"]) for c in next(t for t in odcs["schema"] if t["name"] == tabela)["properties"]
        ]
        assert declarado == ESPERADO[tabela]

    @pytest.mark.parametrize(
        ("tabela", "chave"),
        [
            ("contratos", ["banco", "id_contrato"]),
            ("parcelas", ["banco", "id_parcela"]),
            ("pagamentos", ["banco", "id_pagamento"]),
        ],
    )
    def test_a_chave_leva_o_banco_na_posicao_1(self, odcs, tabela, chave):
        assert contrato.colunas_chave(odcs, tabela) == chave

    def test_so_o_cpf_e_dado_pessoal_e_so_nos_contratos(self, odcs):
        assert contrato.colunas_pessoais(odcs, "contratos") == ["cpf_cliente"]
        assert contrato.colunas_pessoais(odcs, "parcelas") == []
        assert contrato.colunas_pessoais(odcs, "pagamentos") == []

    @pytest.mark.parametrize("tabela", ESPERADO)
    def test_nenhuma_coluna_da_familia_contato_endereco_cidade_cep_renda_e_declarada(self, odcs, tabela):
        assert not FAMILIA_CONTATO & set(contrato.colunas(odcs, tabela))

    def test_banco_diz_que_a_extracao_a_acrescenta(self, odcs):
        banco = odcs["schema"][0]["properties"][0]
        assert banco["customProperties"] == [{"property": "acrescentada_pela_extracao", "value": True}]

    @pytest.mark.parametrize(
        ("tabela", "coluna", "valores"),
        [
            ("contratos", "status", ["ativo", "em_atraso", "quitado", "renegociado", "baixado"]),
            ("parcelas", "situacao", ["aberta", "vencida", "paga", "renegociada"]),
            ("pagamentos", "situacao", ["confirmado", "estornado"]),
        ],
    )
    def test_dominio_e_metadado_das_colunas_de_dominio_fechado(self, odcs, tabela, coluna, valores):
        assert contrato.dominio(odcs, tabela, coluna) == valores


class IntegracaoTest:
    def test_so_a_source1_declara_entrega_esperada(self):
        assert [contrato.source(c) for c in contrato.contratos_integrados()] == ["source1"]

    def test_so_os_contratos_nao_podem_vir_vazios(self, odcs):
        assert contrato.tabelas_sem_lote_vazio(odcs) == {"contratos"}

    def test_valor_desconhecido_de_lote_vazio_e_recusado(self):
        errado = {"schema": [{"name": "contratos", "customProperties": [{"property": "lote_vazio", "value": "nao"}]}]}
        with pytest.raises(ValueError, match="lote_vazio só aceita atrasada: tabelas contratos"):
            contrato.tabelas_sem_lote_vazio(errado)


class ValidarLoteSource1Test:
    def test_lote_bom_valida(self, odcs):
        assert contrato.validar_lote(lote_contratos(), odcs, "contratos").height == 2

    def test_colunas_opcionais_ausentes_entram_nulas_e_o_lote_vem_na_ordem_do_contrato(self, odcs):
        resultado = contrato.validar_lote(lote_contratos(), odcs, "contratos")
        assert resultado.columns == contrato.colunas(odcs, "contratos")
        assert resultado["estado"].to_list() == [None, None]
        assert resultado.schema["updated_at"] == pl.Datetime

    def test_updated_at_como_datetime_valida(self, odcs):
        lote = lote_contratos(updated_at=[datetime(2026, 1, 5, 3), None])
        assert contrato.validar_lote(lote, odcs, "contratos").height == 2

    def test_lote_bom_de_parcelas_e_de_pagamentos_valida(self, odcs):
        parcelas = pl.DataFrame(
            {
                "banco": ["credito"],
                "id_parcela": ["p1"],
                "id_contrato": ["c1"],
                "situacao": ["aberta"],
                "data_vencimento": [date(2026, 3, 1)],
                "valor_devido": [10.0],
            }
        )
        pagamentos = pl.DataFrame(
            {
                "banco": ["pagamentos"],
                "id_pagamento": ["g1"],
                "id_parcela": ["p1"],
                "valor_pago": [10.0],
                "data_pagamento": [date(2026, 3, 2)],
                "situacao": ["confirmado"],
            }
        )
        assert contrato.validar_lote(parcelas, odcs, "parcelas").height == 1
        assert contrato.validar_lote(pagamentos, odcs, "pagamentos").height == 1

    def test_coluna_obrigatoria_ausente_aborta(self, odcs):
        assert violacoes_de(odcs, lote_contratos().drop("saldo_devedor")) == [("saldo_devedor", "coluna_ausente")]

    def test_o_banco_e_obrigatorio_no_lote_que_chega_ao_contrato(self, odcs):
        assert violacoes_de(odcs, lote_contratos().drop("banco")) == [("banco", "coluna_ausente")]

    def test_tipo_trocado_aborta(self, odcs):
        lote = lote_contratos(saldo_devedor=[SEGREDO, "0"])
        assert violacoes_de(odcs, lote) == [("saldo_devedor", "tipo_diferente_do_contrato")]

    def test_chave_nula_aborta(self, odcs):
        lote = lote_contratos(id_contrato=["c1", None])
        assert violacoes_de(odcs, lote) == [("id_contrato", "nulo_em_coluna_obrigatoria")]

    def test_lista_todas_as_violacoes_do_lote_e_nao_so_a_primeira(self, odcs):
        lote = lote_contratos(receita_juros_mes=["a", "b"], status=[None, "ativo"]).drop("produto")
        assert violacoes_de(odcs, lote) == [
            ("produto", "coluna_ausente"),
            ("receita_juros_mes", "tipo_diferente_do_contrato"),
            ("status", "nulo_em_coluna_obrigatoria"),
        ]

    def test_aborto_nao_carrega_o_valor_do_lote(self, odcs):
        with pytest.raises(contrato.ContratoViolado) as erro:
            contrato.validar_lote(lote_contratos(saldo_devedor=[SEGREDO, SEGREDO]), odcs, "contratos")
        assert SEGREDO not in str(erro.value)
        assert "saldo_devedor" in str(erro.value)

    def test_status_fora_do_dominio_nao_e_violacao_de_contrato(self, odcs):
        lote = lote_contratos(status=["cancelado", "ativo"])
        assert contrato.validar_lote(lote, odcs, "contratos").height == 2

    def test_valor_fora_da_faixa_nao_e_violacao_de_contrato(self, odcs):
        lote = lote_contratos(saldo_devedor=[-5.0, 0.0])
        assert contrato.validar_lote(lote, odcs, "contratos").height == 2

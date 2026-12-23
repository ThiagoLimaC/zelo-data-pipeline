"""Testes da leitura de `quality`, do tipo de carga e da source no contrato ODCS."""

from copy import deepcopy

import pytest

from zelo_pipeline.domain import contrato

SOURCE1 = contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml")


def odcs_com(quality: list[dict] | None = None, coluna: str | None = "saldo_devedor", **raiz) -> dict:
    """Contrato mínimo de uma tabela; `quality` fica na coluna, ou no esquema se `coluna` for None."""
    propriedade = {"name": "saldo_devedor", "logicalType": "number", "required": True}
    tabela = {"name": "contratos", "properties": [propriedade]}
    if quality is not None and coluna is not None:
        propriedade["quality"] = quality
    if quality is not None and coluna is None:
        tabela["quality"] = quality
    return {"name": "exemplo", "schema": [tabela], **raiz}


def regra(**campos) -> dict:
    return {"name": "saldo_devedor_nao_negativo", "metric": "invalidValues", "mustBe": 0, **campos}


class SourceETipoDeCargaTest:
    def test_source_e_o_nome_do_contrato(self):
        assert contrato.source(contrato.carregar_contrato(SOURCE1)) == "source1"
        assert contrato.source(contrato.carregar_contrato(contrato.CAMINHO_PADRAO)) == "zelo_sintetico"

    def test_tipo_de_carga_declarado_no_contrato_e_lido(self):
        assert contrato.tipo_de_carga(contrato.carregar_contrato(SOURCE1)) == "foto"

    def test_tipo_de_carga_sem_declaracao_e_delta(self):
        assert contrato.tipo_de_carga(contrato.carregar_contrato(contrato.CAMINHO_PADRAO)) == "delta"

    def test_tipo_de_carga_declarado_como_delta(self):
        odcs = odcs_com(customProperties=[{"property": "tipo_de_carga", "value": "delta"}])
        assert contrato.tipo_de_carga(odcs) == "delta"


class RegrasDeclaradasTest:
    def test_regra_da_coluna_traz_tabela_coluna_metrica_e_argumentos(self):
        odcs = odcs_com([regra(arguments={"minimum": 0})])
        (lida,) = contrato.regras_declaradas(odcs, "contratos")
        assert (lida.nome, lida.tabela, lida.coluna, lida.metrica) == (
            "saldo_devedor_nao_negativo",
            "contratos",
            "saldo_devedor",
            "invalidValues",
        )
        assert lida.argumentos == {"minimum": 0}
        assert lida.operadores == {"mustBe": 0}

    def test_regra_do_esquema_nao_tem_coluna(self):
        odcs = odcs_com([{"name": "faixa", "metric": "rowCount", "mustBeBetween": [1, 9]}], coluna=None)
        (lida,) = contrato.regras_declaradas(odcs, "contratos")
        assert lida.coluna is None
        assert lida.operadores == {"mustBeBetween": [1, 9]}

    def test_regra_sem_propriedades_de_execucao_tem_versao_um_e_limite_zero(self):
        (lida,) = contrato.regras_declaradas(odcs_com([regra()]), "contratos")
        assert (lida.versao, lida.limite_aviso, lida.limite_erro, lida.justificativa) == (1, {}, {}, None)

    def test_versao_limites_e_justificativa_vem_das_propriedades_da_regra(self):
        propriedades = [
            {"property": "versao", "value": 3},
            {"property": "limite_aviso", "value": {"contagem": 1}},
            {"property": "limite_erro", "value": {"contagem": 5, "proporcao": 0.01}},
            {"property": "justificativa", "value": "observado em homologação"},
        ]
        (lida,) = contrato.regras_declaradas(odcs_com([regra(customProperties=propriedades)]), "contratos")
        assert lida.versao == 3
        assert lida.limite_aviso == {"contagem": 1}
        assert lida.limite_erro == {"contagem": 5, "proporcao": 0.01}
        assert lida.justificativa == "observado em homologação"

    def test_tabela_sem_regra_declarada_devolve_lista_vazia(self):
        assert contrato.regras_declaradas(odcs_com(), "contratos") == []

    def test_regras_das_outras_tabelas_nao_entram(self):
        odcs = odcs_com([regra()])
        odcs["schema"].append({"name": "parcelas", "properties": []})
        assert contrato.regras_declaradas(odcs, "parcelas") == []

    @pytest.mark.parametrize(
        ("campos", "trecho"),
        [
            ({"type": "sql"}, "type"),
            ({"name": None}, "name"),
            ({"metric": None}, "metric"),
        ],
    )
    def test_regra_malformada_aborta_o_carregamento(self, campos, trecho):
        with pytest.raises(ValueError, match=trecho):
            contrato.regras_declaradas(odcs_com([{**regra(), **campos}]), "contratos")

    def test_leitura_nao_altera_o_contrato(self):
        odcs = odcs_com([regra(arguments={"minimum": 0})])
        antes = deepcopy(odcs)
        contrato.regras_declaradas(odcs, "contratos")
        assert odcs == antes

    def test_source1_declara_as_regras_de_valor_da_decisao_de_design(self):
        odcs = contrato.carregar_contrato(SOURCE1)
        declaradas = {
            t["name"]: sorted((r.nome, r.coluna, r.argumentos) for r in contrato.regras_declaradas(odcs, t["name"]))
            for t in odcs["schema"]
        }
        assert declaradas == {
            "contratos": [
                ("quantidade_parcelas_positiva", "quantidade_parcelas", {"exclusiveMinimum": 0}),
                ("saldo_devedor_nao_negativo", "saldo_devedor", {"minimum": 0}),
            ],
            "parcelas": [("valor_devido_nao_negativo", "valor_devido", {"minimum": 0})],
            "pagamentos": [("valor_pago_positivo", "valor_pago", {"exclusiveMinimum": 0})],
        }

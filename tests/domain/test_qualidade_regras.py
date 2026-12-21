"""Testes das regras que o contrato ODCS declara e das implícitas pela estrutura (regra 12, seção 2.3)."""

import polars as pl
import pytest

from zelo_pipeline.domain import contrato, qualidade
from zelo_pipeline.domain.qualidade import Limite, Modo

SOURCE1 = contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml")
PESSOAIS = ("cpf_cliente",)

# Registro bom de cada tabela da source 1, já mascarado: só as colunas que as regras leem.
BASE = {
    "contratos": {
        "banco": "credito",
        "id_contrato": "C-100",
        "id_substituto": "s1",
        "status": "ativo",
        "quantidade_parcelas": 12,
        "saldo_devedor": 800.0,
        "cpf_motivo": None,
        "cpf_hmac": None,
    },
    "parcelas": {
        "banco": "credito",
        "id_parcela": "P-1",
        "id_contrato": "C-100",
        "situacao": "aberta",
        "valor_devido": 100.0,
    },
    "pagamentos": {
        "banco": "pagamentos",
        "id_pagamento": "Q-555",
        "id_parcela": "P-1",
        "situacao": "confirmado",
        "valor_pago": 100.0,
    },
}
ESQUEMA = {"id_substituto": pl.String, "cpf_motivo": pl.String, "cpf_hmac": pl.String}


def lote(tabela: str, *linhas: dict) -> pl.DataFrame:
    return pl.DataFrame([{**BASE[tabela], **linha} for linha in linhas], schema_overrides=ESQUEMA)


def avaliar(odcs, tabela: str, *linhas: dict) -> qualidade.Resultado:
    pessoais = tuple(contrato.colunas_pessoais(odcs, tabela))
    return qualidade.avaliar(
        lote(tabela, *linhas), tabela, qualidade.regras_do_contrato(odcs), Modo.INCREMENTAL, pessoais
    )


def rejeitadas(resultado: qualidade.Resultado) -> list[str]:
    return sorted(resultado.quarentena["regra"].to_list())


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(SOURCE1)


def odcs_com(regras: list[dict], logical_type: str = "number") -> dict:
    """Contrato de uma tabela e uma coluna `valor`, com as regras declaradas nela."""
    coluna = {"name": "valor", "logicalType": logical_type, "required": True, "quality": regras}
    chave = {"name": "id", "logicalType": "string", "required": True, "primaryKey": True}
    return {"name": "exemplo", "schema": [{"name": "t", "properties": [chave, coluna]}]}


def invalida(nome: str, **argumentos) -> dict:
    return {"name": nome, "metric": "invalidValues", "mustBe": 0, "arguments": argumentos}


class RegrasDaSource1Test:
    def test_regras_de_cada_tabela_seguem_a_decisao_de_design(self, odcs):
        por_tabela: dict[str, list[str]] = {}
        for r in qualidade.regras_do_contrato(odcs):
            por_tabela.setdefault(r.tabela, []).append(r.nome)
        assert por_tabela == {
            "contratos": [
                "quantidade_parcelas_positiva",
                "saldo_devedor_nao_negativo",
                "status_no_dominio",
                "chave_duplicada_conflitante",
                "cpf_presente",
                "cpf_formato_valido",
            ],
            "parcelas": ["valor_devido_nao_negativo", "situacao_no_dominio", "chave_duplicada_conflitante"],
            "pagamentos": ["valor_pago_positivo", "situacao_no_dominio", "chave_duplicada_conflitante"],
        }

    def test_toda_regra_da_source1_nasce_na_versao_um_com_limite_zero(self, odcs):
        for r in qualidade.regras_do_contrato(odcs):
            assert (r.contrato, r.versao, r.limite_aviso, r.limite_erro) == ("source1", 1, Limite(0), Limite(0))

    @pytest.mark.parametrize(
        ("tabela", "violacao", "regra"),
        [
            ("contratos", {"saldo_devedor": -0.01}, "saldo_devedor_nao_negativo"),
            ("contratos", {"quantidade_parcelas": 0}, "quantidade_parcelas_positiva"),
            ("contratos", {"quantidade_parcelas": -3}, "quantidade_parcelas_positiva"),
            ("contratos", {"status": "cancelado"}, "status_no_dominio"),
            ("contratos", {"id_substituto": None, "cpf_motivo": "ausente"}, "cpf_presente"),
            (
                "contratos",
                {"id_substituto": None, "cpf_motivo": "malformado", "cpf_hmac": "h"},
                "cpf_formato_valido",
            ),
            ("parcelas", {"valor_devido": -1.0}, "valor_devido_nao_negativo"),
            ("parcelas", {"situacao": "atrasada"}, "situacao_no_dominio"),
            ("pagamentos", {"valor_pago": 0.0}, "valor_pago_positivo"),
            ("pagamentos", {"valor_pago": -5.0}, "valor_pago_positivo"),
            ("pagamentos", {"situacao": "pendente"}, "situacao_no_dominio"),
        ],
    )
    def test_registro_que_viola_a_regra_vai_para_a_quarentena_com_o_nome_dela(self, odcs, tabela, violacao, regra):
        resultado = avaliar(odcs, tabela, {}, {**violacao, **_outra_chave(tabela)})
        assert rejeitadas(resultado) == [regra]
        assert resultado.bons.height == 1

    @pytest.mark.parametrize(
        ("tabela", "fronteira"),
        [
            ("contratos", {"saldo_devedor": 0.0}),
            ("contratos", {"quantidade_parcelas": 1}),
            ("contratos", {"status": "baixado"}),
            ("parcelas", {"valor_devido": 0.0}),
            ("parcelas", {"situacao": "renegociada"}),
            ("pagamentos", {"valor_pago": 0.01}),
            ("pagamentos", {"situacao": "estornado"}),
        ],
    )
    def test_valor_na_fronteira_valida_nao_vai_para_a_quarentena(self, odcs, tabela, fronteira):
        resultado = avaliar(odcs, tabela, fronteira)
        assert resultado.quarentena.height == 0
        assert resultado.bons.height == 1

    @pytest.mark.parametrize(
        ("tabela", "coluna_de_valor"),
        [("contratos", "saldo_devedor"), ("parcelas", "valor_devido"), ("pagamentos", "valor_pago")],
    )
    def test_chave_repetida_com_conteudo_diferente_manda_as_duas_versoes_para_a_quarentena(
        self, odcs, tabela, coluna_de_valor
    ):
        resultado = avaliar(odcs, tabela, {}, {coluna_de_valor: 7.0})
        assert rejeitadas(resultado) == ["chave_duplicada_conflitante"] * 2
        assert resultado.bons.height == 0

    def test_chave_repetida_so_no_banco_diferente_nao_conflita(self, odcs):
        resultado = avaliar(odcs, "contratos", {}, {"banco": "outro"})
        assert resultado.quarentena.height == 0

    def test_duplicata_exata_nao_conflita(self, odcs):
        resultado = avaliar(odcs, "pagamentos", {}, {})
        assert resultado.quarentena.height == 0
        assert resultado.duplicatas_exatas == 1


def _outra_chave(tabela: str) -> dict:
    """Dá ao registro ruim uma chave própria, para ele não conflitar com o bom."""
    return {
        "contratos": {"id_contrato": "C-200"},
        "parcelas": {"id_parcela": "P-2"},
        "pagamentos": {"id_pagamento": "Q-556"},
    }[tabela]


class MetricasDeValorTest:
    @pytest.mark.parametrize(
        ("argumentos", "valor", "reprovado"),
        [
            ({"minimum": 0}, -1, True),
            ({"minimum": 0}, 0, False),
            ({"exclusiveMinimum": 0}, 0, True),
            ({"exclusiveMinimum": 0}, 1, False),
            ({"maximum": 10}, 11, True),
            ({"maximum": 10}, 10, False),
            ({"exclusiveMaximum": 10}, 10, True),
            ({"exclusiveMaximum": 10}, 9, False),
            ({"validValues": [1, 2]}, 3, True),
            ({"validValues": [1, 2]}, 2, False),
            ({"minimum": 0, "maximum": 10}, 11, True),
            ({"minimum": 0, "maximum": 10}, -1, True),
            ({"minimum": 0, "maximum": 10}, 5, False),
        ],
    )
    def test_argumento_da_metrica_define_o_valor_reprovado(self, argumentos, valor, reprovado):
        (regra,) = [r for r in qualidade.regras_do_contrato(odcs_com([invalida("r", **argumentos)])) if r.nome == "r"]
        violou = pl.DataFrame({"valor": [valor]}).select(regra.violacao.fill_null(False).alias("v"))["v"]
        assert violou.to_list() == [reprovado]

    @pytest.mark.parametrize(
        ("texto", "reprovado"), [("AB12", False), ("ab12", True), ("AB123", True), ("xAB12", True)]
    )
    def test_padrao_vale_para_o_valor_inteiro_e_nao_para_um_trecho(self, texto, reprovado):
        odcs = odcs_com([invalida("r", pattern="[A-Z]{2}[0-9]{2}")], "string")
        (regra,) = [r for r in qualidade.regras_do_contrato(odcs) if r.nome == "r"]
        violou = pl.DataFrame({"valor": [texto]}).select(regra.violacao.alias("v"))["v"]
        assert violou.to_list() == [reprovado]

    def test_valor_nulo_nao_viola_a_regra_de_valor(self):
        odcs = odcs_com([invalida("r", minimum=0)])
        resultado = qualidade.avaliar(
            pl.DataFrame({"id": ["a"], "valor": [None]}, schema={"id": pl.String, "valor": pl.Float64}),
            "t",
            qualidade.regras_do_contrato(odcs),
            Modo.INCREMENTAL,
            (),
        )
        assert resultado.quarentena.height == 0

    def test_regra_declarada_leva_metrica_coluna_e_argumentos_para_a_traducao_em_sql(self):
        (regra,) = [r for r in qualidade.regras_do_contrato(odcs_com([invalida("r", minimum=0)])) if r.nome == "r"]
        assert (regra.metrica, regra.coluna, regra.argumentos, regra.contrato) == (
            "invalidValues",
            "valor",
            {"minimum": 0},
            "exemplo",
        )

    def test_versao_limite_e_justificativa_declarados_chegam_a_regra(self):
        declarada = invalida("r", minimum=0) | {
            "customProperties": [
                {"property": "versao", "value": 2},
                {"property": "limite_aviso", "value": {"contagem": 1}},
                {"property": "limite_erro", "value": {"contagem": 3}},
                {"property": "justificativa", "value": "observado"},
            ]
        }
        (regra,) = [r for r in qualidade.regras_do_contrato(odcs_com([declarada])) if r.nome == "r"]
        assert (regra.versao, regra.limite_aviso, regra.limite_erro, regra.justificativa) == (
            2,
            Limite(contagem=1),
            Limite(contagem=3),
            "observado",
        )

    @pytest.mark.parametrize(
        ("propriedade", "valor"),
        [
            ("limite_erro", {"contagem": "5"}),
            ("limite_erro", {"contagem": True}),
            ("limite_erro", {"proporcao": "0.1"}),
            ("limite_erro", {"contagem": 1, "outro": 2}),
            ("versao", "1"),
            ("versao", 0),
        ],
    )
    def test_limite_ou_versao_de_tipo_errado_aborta_o_carregamento(self, propriedade, valor):
        declarada = invalida("r", minimum=0) | {"customProperties": [{"property": propriedade, "value": valor}]}
        with pytest.raises(ValueError):
            qualidade.regras_do_contrato(odcs_com([declarada]))

    def test_valor_nulo_nao_viola_a_regra_de_dominio_declarada(self):
        odcs = odcs_com([invalida("r", validValues=[1, 2])])
        (regra,) = [r for r in qualidade.regras_do_contrato(odcs) if r.nome == "r"]
        violou = pl.DataFrame({"valor": [None]}, schema={"valor": pl.Int64}).select(
            regra.violacao.fill_null(False).alias("v")
        )["v"]
        assert violou.to_list() == [False]

    def test_tolerancia_declarada_sem_justificativa_aborta_o_carregamento(self):
        declarada = invalida("r", minimum=0) | {
            "customProperties": [{"property": "limite_erro", "value": {"contagem": 3}}]
        }
        with pytest.raises(ValueError, match="justificativa"):
            qualidade.regras_do_contrato(odcs_com([declarada]))


class ContratoInvalidoAbortaOCarregamentoTest:
    @pytest.mark.parametrize(
        ("declarada", "trecho"),
        [
            ({"name": "r", "metric": "nullValues", "mustBe": 0}, "métrica"),
            ({"name": "r", "metric": "missingValues", "mustBe": 0}, "métrica"),
            (invalida("r", validValues=[1], regex="x"), "argumento"),
            (invalida("r"), "argumento"),
            ({"name": "r", "metric": "invalidValues", "mustBe": 5, "arguments": {"minimum": 0}}, "mustBe"),
            ({"name": "r", "metric": "invalidValues", "arguments": {"minimum": 0}, "mustBeLessThan": 5}, "mustBe"),
            (invalida("r", minimum="zero"), "número"),
            (invalida("r", validValues="a"), "lista"),
            (invalida("r", validValues=[]), "lista"),
            (invalida("r", validValues=["a", 1]), "número"),
            (invalida("r", pattern=5), "texto"),
            ({"name": "r", "metric": "duplicateValues", "mustBe": 0}, "properties"),
            ({"name": "r", "metric": "rowCount", "mustBe": 5}, "mustBeBetween"),
        ],
    )
    def test_regra_declarada_sem_traducao_ou_mal_formada_aborta(self, declarada, trecho):
        with pytest.raises(ValueError, match=trecho):
            qualidade.regras_do_contrato(odcs_com([declarada]))

    def test_nome_de_regra_repetido_na_tabela_aborta(self):
        odcs = odcs_com([invalida("r", minimum=0), invalida("r", maximum=9)])
        with pytest.raises(ValueError, match="repetid"):
            qualidade.regras_do_contrato(odcs)

    def test_regra_declarada_com_o_nome_de_uma_implicita_aborta(self):
        odcs = odcs_com([invalida("chave_duplicada_conflitante", minimum=0)])
        with pytest.raises(ValueError, match="repetid"):
            qualidade.regras_do_contrato(odcs)

    def test_regra_de_coluna_que_o_contrato_nao_declara_aborta(self):
        odcs = odcs_com([])
        odcs["schema"][0]["quality"] = [
            {"name": "x", "metric": "duplicateValues", "mustBe": 0, "arguments": {"properties": ["nao_existe"]}}
        ]
        with pytest.raises(ValueError, match="nao_existe"):
            qualidade.regras_do_contrato(odcs)


class ChaveDeclaradaTest:
    def test_duplicate_values_do_esquema_vira_a_regra_de_chave_no_lugar_da_implicita(self):
        odcs = odcs_com([])
        odcs["schema"][0]["quality"] = [
            {
                "name": "id_e_valor_unicos",
                "metric": "duplicateValues",
                "mustBe": 0,
                "arguments": {"properties": ["id", "valor"]},
            }
        ]
        regras = [r for r in qualidade.regras_do_contrato(odcs) if r.tabela == "t"]
        assert [r.nome for r in regras] == ["id_e_valor_unicos"]
        assert (regras[0].metrica, regras[0].argumentos) == ("duplicateValues", {"properties": ["id", "valor"]})

    def test_sem_declaracao_a_chave_primaria_gera_a_regra_implicita(self):
        (regra,) = qualidade.regras_do_contrato(odcs_com([]))
        assert (regra.nome, regra.metrica, regra.argumentos) == (
            "chave_duplicada_conflitante",
            "duplicateValues",
            {"properties": ["id"]},
        )

    def test_row_count_nao_vira_regra_de_registro_e_sai_como_aviso_de_lote(self):
        odcs = odcs_com([])
        odcs["schema"][0]["quality"] = [{"name": "faixa_do_lote", "metric": "rowCount", "mustBeBetween": [10, 500]}]
        assert [r.nome for r in qualidade.regras_do_contrato(odcs)] == ["chave_duplicada_conflitante"]
        assert qualidade.avisos_de_lote(odcs) == [
            qualidade.AvisoDeLote("exemplo", "t", "faixa_do_lote", minimo=10, maximo=500)
        ]

    def test_source1_nao_declara_faixa_de_linhas(self):
        assert qualidade.avisos_de_lote(contrato.carregar_contrato(SOURCE1)) == []

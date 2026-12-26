"""Testes do conversor ODCS para Soda e do medidor: sem Snowflake, sem rede e sem credencial."""

import logging
from copy import deepcopy
from datetime import date
from types import SimpleNamespace

import pytest
import yaml
from soda_core.common.yaml import ContractYamlSource, DataSourceYamlSource
from soda_core.contracts.contract_verification import ContractVerificationSession

from zelo_pipeline.adapters import checks_soda
from zelo_pipeline.adapters.medidor_soda import MedicaoFalhou, MedidorSoda, fonte_snowflake_yaml
from zelo_pipeline.domain import contrato
from zelo_pipeline.domain.qualidade import Regra, regras_do_contrato
from zelo_pipeline.ports.medidor_de_qualidade import ResultadoCheck

DATA = date(2026, 1, 20)
CAMINHO_SOURCE1 = contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml")
CHAVE_PEM_FALSA = "CANARIO_PESSOAL_DOCUMENTO-chave-falsa"


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO)


@pytest.fixture(scope="module")
def odcs_source1() -> dict:
    return contrato.carregar_contrato(CAMINHO_SOURCE1)


@pytest.mark.parametrize("caminho", [contrato.CAMINHO_PADRAO, CAMINHO_SOURCE1], ids=["sintetico", "source1"])
def test_toda_regra_do_contrato_tem_traducao_para_o_snowflake(caminho):
    # Uma regra nova em `regras_do_contrato` sem tradução aborta aqui, antes de medir ou quarentenar.
    odcs = contrato.carregar_contrato(caminho)
    for tabela in (t["name"] for t in odcs["schema"]):
        traduzidas = checks_soda.regras_sql(odcs, tabela, "BANCO.BRUTA.CONTRATOS", DATA)
        esperadas = [r.nome for r in regras_do_contrato(odcs) if r.tabela == tabela]
        assert [r.nome for r in traduzidas] == esperadas


def test_expressoes_das_regras_do_contrato(odcs):
    contratos = {r.nome: r.expressao for r in checks_soda.regras_sql(odcs, "contratos", "B.T.BRUTA", DATA)}
    assert list(contratos) == [
        "saldo_devedor_nao_negativo",
        "status_no_dominio",
        "chave_duplicada_conflitante",
        "cpf_presente",
        "cpf_formato_valido",
    ]
    assert contratos["saldo_devedor_nao_negativo"] == "saldo_devedor < 0"
    assert contratos["status_no_dominio"] == (
        "status NOT IN ('ativo', 'em_atraso', 'quitado', 'renegociado', 'baixado')"
    )
    assert contratos["cpf_presente"] == "cpf_motivo = 'ausente'"
    assert contratos["cpf_formato_valido"] == "cpf_motivo = 'malformado'"
    assert contratos["chave_duplicada_conflitante"].startswith("(id_contrato) IN (SELECT id_contrato FROM B.T.BRUTA")
    assert "data_particao = '2026-01-20'" in contratos["chave_duplicada_conflitante"]


def test_duplicata_exata_nao_conta_como_conflito(odcs):
    # A chave só conflita se o conteúdo difere: dois HASH iguais contam como um.
    expressao = {r.nome: r.expressao for r in checks_soda.regras_sql(odcs, "parcelas", "B.T.BRUTA", DATA)}
    assert (
        "HAVING COUNT(DISTINCT HASH(id_parcela, id_contrato, situacao, data_vencimento, valor_devido)) > 1"
        in (expressao["chave_duplicada_conflitante"])
    )


def test_dominio_com_aspas_e_escapado(odcs):
    sujo = {**odcs, "schema": [dict(odcs["schema"][0])]}
    sujo["schema"][0]["properties"] = [
        {
            **p,
            "customProperties": [{"property": "dominio", "value": ["a'b"]}] if p["name"] == "status" else [],
        }
        for p in odcs["schema"][0]["properties"]
    ]
    (regra,) = [r for r in regras_do_contrato(sujo) if r.nome == "status_no_dominio"]
    assert checks_soda._expressao(sujo, regra, "B.T.R", DATA) == "status NOT IN ('a''b')"


@pytest.mark.parametrize("nome", ["contratos; DROP TABLE x", "Contratos", "1tabela", ""])
def test_identificador_fora_do_padrao_do_contrato_aborta(nome):
    with pytest.raises(ValueError, match="identificador"):
        checks_soda.relacao_bruta(nome)


def test_regra_de_metrica_sem_traducao_aborta(odcs):
    with pytest.raises(ValueError, match="sem tradução"):
        checks_soda._expressao(odcs, Regra("regra_nova", 1, "contratos", None, metrica="nullValues"), "B.T.R", DATA)


def test_a_traducao_segue_a_metrica_e_nao_o_nome_da_regra(odcs):
    # Defesa em profundidade: o domínio já barra a métrica desconhecida, então só este caminho a alcança.
    # O nome `saldo_devedor_nao_negativo` não pesa: a regra sem métrica não tem tradução.
    with pytest.raises(ValueError, match="sem tradução"):
        checks_soda._expressao(odcs, Regra("saldo_devedor_nao_negativo", 1, "contratos", None), "B.T.R", DATA)


def test_soda_nao_mede_a_regra_dos_rejeitados(odcs):
    regras = checks_soda.regras_sql(odcs, "contratos", "B.T.R", DATA)
    nomes = [r.nome for r in checks_soda.regras_medidas(regras)]
    assert checks_soda.REGRA_DOS_REJEITADOS in [r.nome for r in regras]
    assert checks_soda.REGRA_DOS_REJEITADOS not in nomes


@pytest.mark.parametrize("tabela", ["contratos", "parcelas"])
def test_o_soda_aceita_o_contrato_gerado(odcs, tabela):
    # Só valida o YAML contra o analisador do Soda (ti-12); não conecta ao Snowflake.
    relacao = checks_soda.relacao(tabela)
    regras = checks_soda.regras_sql(odcs, tabela, f"ZELO_HOMOLOGACAO.BRUTA.{relacao}", DATA)
    texto = checks_soda.contrato_soda(odcs, tabela, regras, f"zelo/ZELO_HOMOLOGACAO/BRUTA/{relacao}", DATA)
    fonte = fonte_snowflake_yaml(
        "conta", "usuario", CHAVE_PEM_FALSA, "senha", "ZELO_HOMOLOGACAO", "ZELO_HOMOLOGACAO_XS", "PAPEL"
    )
    sessao = ContractVerificationSession.execute(
        contract_yaml_sources=[ContractYamlSource.from_str(texto)],
        data_source_yaml_sources=[DataSourceYamlSource.from_str(fonte)],
        only_validate_without_execute=True,
    )
    assert sessao.is_ok, sessao.get_errors_str()
    nomes = [c["failed_rows"]["name"] for c in yaml.safe_load(texto)["checks"]]
    assert len(nomes) == len(set(nomes))


def _sessao_falsa(*resultados: tuple[str, bool], erros: list[str] | None = None) -> SimpleNamespace:
    checks = [
        SimpleNamespace(
            check=SimpleNamespace(qualifier=nome, name=nome),
            is_failed=reprovada,
            is_warned=False,
            is_passed=not reprovada,
        )
        for nome, reprovada in resultados
    ]
    return SimpleNamespace(
        has_errors=bool(erros),
        get_errors=lambda: erros or [],
        contract_verification_results=[SimpleNamespace(check_results=checks)],
    )


def test_medidor_traduz_o_resultado_do_soda_por_regra(odcs):
    chamadas = []

    def executar(**kwargs):
        chamadas.append(kwargs)
        return _sessao_falsa(("saldo_devedor_nao_negativo", True), ("cpf_presente", False))

    medidor = MedidorSoda(odcs, "name: zelo\n", "ZELO_HOMOLOGACAO", executar)
    assert medidor.medir("contratos", DATA) == [
        ResultadoCheck("saldo_devedor_nao_negativo", True),
        ResultadoCheck("cpf_presente", False),
    ]
    assert len(chamadas[0]["contract_yaml_sources"]) == 1


def test_medidor_mede_a_tabela_externa_da_source1(odcs_source1):
    contratos = []

    def executar(**kwargs):
        contratos.append(yaml.safe_load(kwargs["contract_yaml_sources"][0].yaml_str))
        return _sessao_falsa()

    MedidorSoda(odcs_source1, "name: zelo\n", "ZELO_HOMOLOGACAO", executar).medir("contratos", DATA)
    assert contratos[0]["dataset"] == "zelo/ZELO_HOMOLOGACAO/BRUTA/SOURCE1_CONTRATOS"
    chave = next(c["failed_rows"] for c in contratos[0]["checks"] if "chave" in c["failed_rows"]["name"])
    assert "FROM ZELO_HOMOLOGACAO.BRUTA.SOURCE1_CONTRATOS WHERE" in chave["expression"]


def test_erro_do_soda_aborta_sem_vazar_a_mensagem(odcs):
    medidor = MedidorSoda(odcs, "name: zelo\n", "ZELO_HOMOLOGACAO", lambda **_: _sessao_falsa(erros=[CHAVE_PEM_FALSA]))
    with pytest.raises(MedicaoFalhou) as erro:
        medidor.medir("contratos", DATA)
    assert CHAVE_PEM_FALSA not in str(erro.value)


def test_check_nao_avaliado_aborta_em_vez_de_passar(odcs):
    nao_avaliado = SimpleNamespace(
        check=SimpleNamespace(qualifier="r", name="r"), is_failed=False, is_warned=False, is_passed=False
    )
    sessao = SimpleNamespace(
        has_errors=False,
        get_errors=lambda: [],
        contract_verification_results=[SimpleNamespace(check_results=[nao_avaliado])],
    )
    with pytest.raises(MedicaoFalhou, match="não avaliou"):
        MedidorSoda(odcs, "name: zelo\n", "ZELO_HOMOLOGACAO", lambda **_: sessao).medir("contratos", DATA)


def odcs_com(regras: list[dict], logical_type: str = "number", coluna: str = "valor") -> dict:
    """Contrato de uma tabela `t` com chave `id` e uma coluna, com as regras declaradas nela."""
    chave = {"name": "id", "logicalType": "string", "required": True, "primaryKey": True}
    valor = {"name": coluna, "logicalType": logical_type, "required": True, "quality": regras}
    return {"name": "exemplo", "schema": [{"name": "t", "properties": [chave, valor]}]}


def sql_da_regra(odcs: dict, nome: str = "r") -> str:
    return {r.nome: r.expressao for r in checks_soda.regras_sql(odcs, "t", "B.T.R", DATA)}[nome]


def invalida(**argumentos) -> dict:
    return {"name": "r", "metric": "invalidValues", "mustBe": 0, "arguments": argumentos}


class MetricaInvalidValuesTest:
    @pytest.mark.parametrize(
        ("argumentos", "esperado"),
        [
            ({"minimum": 0}, "valor < 0"),
            ({"exclusiveMinimum": 0}, "valor <= 0"),
            ({"maximum": 9.5}, "valor > 9.5"),
            ({"exclusiveMaximum": 10}, "valor >= 10"),
            ({"validValues": [1, 2.5]}, "valor NOT IN (1, 2.5)"),
            ({"minimum": 0, "maximum": 10}, "(valor < 0) OR (valor > 10)"),
        ],
    )
    def test_argumento_numerico_vira_a_comparacao_do_snowflake(self, argumentos, esperado):
        assert sql_da_regra(odcs_com([invalida(**argumentos)])) == esperado

    def test_valores_validos_de_texto_sao_escapados(self):
        odcs = odcs_com([invalida(validValues=["a'b", "c\\d"])], "string")
        assert sql_da_regra(odcs) == "valor NOT IN ('a''b', 'c\\\\d')"

    def test_padrao_vira_regexp_like_negado_com_o_literal_escapado(self):
        odcs = odcs_com([invalida(pattern="[A-Z]{2}\\d+'")], "string")
        assert sql_da_regra(odcs) == "NOT REGEXP_LIKE(valor, '[A-Z]{2}\\\\d+''')"

    def test_limite_numerico_que_nao_e_finito_aborta_a_traducao(self):
        odcs = odcs_com([invalida(minimum=float("inf"))])
        with pytest.raises(ValueError, match="valor fora do formato"):
            checks_soda.regras_sql(odcs, "t", "B.T.R", DATA)

    def test_dominio_vazio_aborta_a_traducao(self):
        odcs = odcs_com([])
        odcs["schema"][0]["properties"][1]["customProperties"] = [{"property": "dominio", "value": []}]
        with pytest.raises(ValueError, match="vazio"):
            checks_soda.regras_sql(odcs, "t", "B.T.R", DATA)

    def test_nome_de_coluna_fora_do_padrao_do_contrato_nao_entra_no_sql(self):
        odcs = odcs_com([invalida(minimum=0)], coluna="valor; DROP TABLE x")
        with pytest.raises(ValueError, match="identificador"):
            checks_soda.regras_sql(odcs, "t", "B.T.R", DATA)


class MetricaDuplicateValuesTest:
    def test_chave_declarada_no_esquema_gera_o_sql_sobre_as_colunas_declaradas(self):
        odcs = odcs_com([])
        odcs["schema"][0]["quality"] = [
            {
                "name": "id_e_valor",
                "metric": "duplicateValues",
                "mustBe": 0,
                "arguments": {"properties": ["id", "valor"]},
            }
        ]
        sql = sql_da_regra(odcs, "id_e_valor")
        assert sql.startswith("(id, valor) IN (SELECT id, valor FROM B.T.R WHERE data_particao = '2026-01-20' ")
        assert sql.endswith("GROUP BY id, valor HAVING COUNT(DISTINCT HASH(id, valor)) > 1)")

    def test_chave_primaria_da_source1_inclui_o_banco(self, odcs_source1):
        regras = {r.nome: r.expressao for r in checks_soda.regras_sql(odcs_source1, "pagamentos", "B.T.R", DATA)}
        sql = regras["chave_duplicada_conflitante"]
        assert sql.startswith("(banco, id_pagamento) IN (SELECT banco, id_pagamento FROM B.T.R WHERE ")
        assert "HASH(banco, id_pagamento, id_parcela, valor_pago, data_pagamento, situacao, updated_at)" in sql


class RegrasDaSource1Test:
    def test_expressoes_das_regras_de_valor_e_de_dominio(self, odcs_source1):
        def sql(tabela: str) -> dict[str, str]:
            return {r.nome: r.expressao for r in checks_soda.regras_sql(odcs_source1, tabela, "B.T.R", DATA)}

        assert sql("contratos")["saldo_devedor_nao_negativo"] == "saldo_devedor < 0"
        assert sql("contratos")["quantidade_parcelas_positiva"] == "quantidade_parcelas <= 0"
        assert sql("contratos")["status_no_dominio"] == (
            "status NOT IN ('ativo', 'em_atraso', 'quitado', 'renegociado', 'baixado')"
        )
        assert sql("parcelas")["valor_devido_nao_negativo"] == "valor_devido < 0"
        assert sql("parcelas")["situacao_no_dominio"] == "situacao NOT IN ('aberta', 'vencida', 'paga', 'renegociada')"
        assert sql("pagamentos")["valor_pago_positivo"] == "valor_pago <= 0"
        assert sql("pagamentos")["situacao_no_dominio"] == "situacao NOT IN ('confirmado', 'estornado')"
        assert sql("contratos")["cpf_presente"] == "cpf_motivo = 'ausente'"

    def test_o_soda_nao_mede_so_o_cpf_malformado_da_source1(self, odcs_source1):
        regras = checks_soda.regras_sql(odcs_source1, "contratos", "B.T.R", DATA)
        medidas = [r.nome for r in checks_soda.regras_medidas(regras)]
        assert "cpf_formato_valido" not in medidas
        assert len(medidas) == len(regras) - 1

    @pytest.mark.parametrize("tabela", ["contratos", "parcelas", "pagamentos"])
    def test_o_soda_aceita_o_contrato_gerado_da_source1(self, odcs_source1, tabela):
        prefixo = checks_soda.prefixo_da_source(odcs_source1)
        relacao = checks_soda.relacao(tabela, prefixo)
        regras = checks_soda.regras_sql(odcs_source1, tabela, f"ZELO_HOMOLOGACAO.BRUTA.{relacao}", DATA)
        texto = checks_soda.contrato_soda(odcs_source1, tabela, regras, f"zelo/ZELO_HOMOLOGACAO/BRUTA/{relacao}", DATA)
        sessao = _validar_no_soda(texto)
        assert sessao.is_ok, sessao.get_errors_str()
        nomes = [c["failed_rows"]["name"] for c in yaml.safe_load(texto)["checks"]]
        assert len(nomes) == len(set(nomes))


class PrefixoDaSourceTest:
    def test_source1_leva_o_prefixo_no_nome_da_bruta_dos_rejeitados_e_da_quarentena(self, odcs_source1):
        prefixo = checks_soda.prefixo_da_source(odcs_source1)
        assert prefixo == "SOURCE1_"
        assert checks_soda.relacao_bruta("contratos", prefixo) == "BRUTA_SOURCE1_CONTRATOS"
        assert checks_soda.relacao_rejeitados("pagamentos", prefixo) == "REJEITADOS_SOURCE1_PAGAMENTOS"
        assert checks_soda.relacao_quarentena("parcelas", prefixo) == "SOURCE1_PARCELAS"

    def test_sintetico_fica_sem_prefixo_e_com_os_nomes_da_etapa_zero(self, odcs):
        prefixo = checks_soda.prefixo_da_source(odcs)
        assert prefixo == ""
        assert checks_soda.relacao_bruta("contratos", prefixo) == "BRUTA_CONTRATOS"
        assert checks_soda.relacao_rejeitados("contratos", prefixo) == "REJEITADOS_CONTRATOS"
        assert checks_soda.relacao_quarentena("contratos", prefixo) == "CONTRATOS"

    def test_sem_prefixo_informado_os_nomes_sao_os_da_etapa_zero(self):
        assert checks_soda.relacao_bruta("parcelas") == "BRUTA_PARCELAS"
        assert checks_soda.relacao_quarentena("parcelas") == "PARCELAS"

    def test_source_com_sublinhado_no_nome_gera_relacao_valida(self):
        prefixo = checks_soda.prefixo_da_source({"name": "source_3", "schema": []})
        assert checks_soda.relacao_bruta("contratos", prefixo) == "BRUTA_SOURCE_3_CONTRATOS"

    def test_source_nova_fora_do_mapa_usa_o_proprio_nome_como_prefixo(self):
        assert checks_soda.prefixo_da_source({"name": "source3", "schema": []}) == "SOURCE3_"

    @pytest.mark.parametrize("nome", ["Source 1", "source;1", "", "1source"])
    def test_nome_de_source_fora_do_padrao_aborta(self, nome):
        with pytest.raises(ValueError, match="identificador"):
            checks_soda.prefixo_da_source({"name": nome, "schema": []})

    @pytest.mark.parametrize("prefixo", ["source1_", "SOURCE1", "1_", "A B_", "X; DROP_"])
    def test_prefixo_fora_do_padrao_aborta(self, prefixo):
        with pytest.raises(ValueError, match="prefixo"):
            checks_soda.relacao_bruta("contratos", prefixo)


class NomeQualificadoTest:
    @pytest.mark.parametrize(
        ("esquema", "esperado"),
        [
            (checks_soda.ESQUEMA_BRUTA, "ZELO_HOMOLOGACAO.BRUTA.SOURCE1_CONTRATOS"),
            (checks_soda.ESQUEMA_REJEITADOS, "ZELO_HOMOLOGACAO.REJEITADOS.SOURCE1_CONTRATOS"),
            (checks_soda.ESQUEMA_QUARENTENA, "ZELO_HOMOLOGACAO.QUARENTENA.SOURCE1_CONTRATOS"),
        ],
    )
    def test_o_esquema_diz_a_camada_e_o_nome_e_o_mesmo(self, esquema, esperado):
        assert checks_soda.qualificada("ZELO_HOMOLOGACAO", esquema, "contratos", "SOURCE1_") == esperado

    def test_tabela_fora_do_padrao_do_contrato_nao_entra_no_nome(self):
        with pytest.raises(ValueError, match="identificador"):
            checks_soda.qualificada("B", checks_soda.ESQUEMA_BRUTA, "contratos; DROP TABLE x")

    def test_prefixo_fora_do_padrao_nao_entra_no_nome(self):
        with pytest.raises(ValueError, match="prefixo"):
            checks_soda.qualificada("B", checks_soda.ESQUEMA_BRUTA, "contratos", "X; DROP_")


def _validar_no_soda(texto: str):
    fonte = fonte_snowflake_yaml(
        "conta", "usuario", CHAVE_PEM_FALSA, "senha", "ZELO_HOMOLOGACAO", "ZELO_HOMOLOGACAO_XS", "PAPEL"
    )
    return ContractVerificationSession.execute(
        contract_yaml_sources=[ContractYamlSource.from_str(texto)],
        data_source_yaml_sources=[DataSourceYamlSource.from_str(fonte)],
        only_validate_without_execute=True,
    )


class FaixaDeLinhasTest:
    @staticmethod
    def contrato_com_faixa() -> dict:
        odcs = deepcopy(contrato.carregar_contrato(contrato.CAMINHO_PADRAO))
        odcs["schema"][0]["quality"] = [{"name": "faixa_do_lote", "metric": "rowCount", "mustBeBetween": [10, 500]}]
        return odcs

    def test_row_count_vira_check_de_aviso_com_a_faixa_do_contrato(self):
        odcs = self.contrato_com_faixa()
        regras = checks_soda.regras_sql(odcs, "contratos", "B.T.R", DATA)
        checks = yaml.safe_load(checks_soda.contrato_soda(odcs, "contratos", regras, "zelo/B/T/R", DATA))["checks"]
        assert checks[-1] == {
            "row_count": {
                "name": "faixa_do_lote",
                "qualifier": "faixa_do_lote",
                "threshold": {"must_be_between": {"greater_than": 10, "less_than": 500}, "level": "warn"},
            }
        }
        assert all("failed_rows" in c for c in checks[:-1])

    def test_faixa_de_uma_tabela_nao_vai_para_o_contrato_de_outra(self):
        odcs = self.contrato_com_faixa()
        regras = checks_soda.regras_sql(odcs, "parcelas", "B.T.R", DATA)
        checks = yaml.safe_load(checks_soda.contrato_soda(odcs, "parcelas", regras, "zelo/B/T/R", DATA))["checks"]
        assert all("failed_rows" in c for c in checks)

    def test_o_soda_aceita_o_contrato_com_a_faixa_de_aviso(self):
        odcs = self.contrato_com_faixa()
        relacao = checks_soda.relacao("contratos")
        regras = checks_soda.regras_sql(odcs, "contratos", f"ZELO_HOMOLOGACAO.BRUTA.{relacao}", DATA)
        texto = checks_soda.contrato_soda(odcs, "contratos", regras, f"zelo/ZELO_HOMOLOGACAO/BRUTA/{relacao}", DATA)
        sessao = _validar_no_soda(texto)
        assert sessao.is_ok, sessao.get_errors_str()

    def test_faixa_fora_do_limite_avisa_no_log_e_nao_entra_no_resultado_da_quarentena(self, caplog):
        odcs = self.contrato_com_faixa()
        faixa = SimpleNamespace(
            check=SimpleNamespace(qualifier="faixa_do_lote", name="faixa_do_lote"),
            is_failed=False,
            is_warned=True,
            is_passed=False,
        )
        regra = SimpleNamespace(
            check=SimpleNamespace(qualifier="saldo_devedor_nao_negativo", name="x"),
            is_failed=False,
            is_warned=False,
            is_passed=True,
        )
        sessao = SimpleNamespace(
            has_errors=False,
            get_errors=lambda: [],
            contract_verification_results=[SimpleNamespace(check_results=[regra, faixa])],
        )
        medidor = MedidorSoda(odcs, "name: zelo\n", "ZELO_HOMOLOGACAO", lambda **_: sessao)
        with caplog.at_level(logging.WARNING, logger="medidor_soda"):
            resultado = medidor.medir("contratos", DATA)
        assert resultado == [ResultadoCheck("saldo_devedor_nao_negativo", False)]
        assert "faixa_de_linhas=faixa_do_lote" in caplog.text

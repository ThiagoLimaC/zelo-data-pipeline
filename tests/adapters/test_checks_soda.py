"""Testes do conversor ODCS para Soda e do medidor: sem Snowflake, sem rede e sem credencial."""

from datetime import date
from types import SimpleNamespace

import pytest
import yaml
from soda_core.common.yaml import ContractYamlSource, DataSourceYamlSource
from soda_core.contracts.contract_verification import ContractVerificationSession

from zelo_pipeline.adapters import checks_soda
from zelo_pipeline.adapters.medidor_soda import MedicaoFalhou, MedidorSoda, fonte_snowflake_yaml
from zelo_pipeline.domain import contrato
from zelo_pipeline.domain.qualidade import Regra, regras_padrao
from zelo_pipeline.ports.medidor_de_qualidade import ResultadoCheck

DATA = date(2026, 1, 20)
CHAVE_PEM_FALSA = "CANARIO_PESSOAL_DOCUMENTO-chave-falsa"


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO)


def test_toda_regra_do_contrato_tem_traducao_para_o_snowflake(odcs):
    # Uma regra nova em `regras_padrao` sem tradução aborta aqui, antes de medir ou quarentenar.
    for tabela in (t["name"] for t in odcs["schema"]):
        traduzidas = checks_soda.regras_sql(odcs, tabela, "BANCO.TRATADA.BRUTA", DATA)
        esperadas = [r.nome for r in regras_padrao(odcs) if r.tabela == tabela]
        assert [r.nome for r in traduzidas] == esperadas


def test_expressoes_das_regras_do_contrato(odcs):
    contratos = {r.nome: r.expressao for r in checks_soda.regras_sql(odcs, "contratos", "B.T.BRUTA", DATA)}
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
    regra = Regra("status_no_dominio", 1, "contratos", None)  # a expressão do Polars não entra na tradução
    assert checks_soda._expressao(sujo, regra, "B.T.R", DATA) == "status NOT IN ('a''b')"


@pytest.mark.parametrize("nome", ["contratos; DROP TABLE x", "Contratos", "1tabela", ""])
def test_identificador_fora_do_padrao_do_contrato_aborta(nome):
    with pytest.raises(ValueError, match="identificador"):
        checks_soda.relacao_bruta(nome)


def test_regra_sem_traducao_aborta(odcs):
    with pytest.raises(ValueError, match="sem tradução"):
        checks_soda._expressao(odcs, Regra("regra_nova", 1, "contratos", None), "B.T.R", DATA)


def test_soda_nao_mede_a_regra_dos_rejeitados(odcs):
    regras = checks_soda.regras_sql(odcs, "contratos", "B.T.R", DATA)
    nomes = [r.nome for r in checks_soda.regras_medidas(regras)]
    assert checks_soda.REGRA_DOS_REJEITADOS in [r.nome for r in regras]
    assert checks_soda.REGRA_DOS_REJEITADOS not in nomes


@pytest.mark.parametrize("tabela", ["contratos", "parcelas"])
def test_o_soda_aceita_o_contrato_gerado(odcs, tabela):
    # Só valida o YAML contra o analisador do Soda (ti-12); não conecta ao Snowflake.
    relacao = checks_soda.relacao_bruta(tabela)
    regras = checks_soda.regras_sql(odcs, tabela, f"ZELO_HOMOLOGACAO.TRATADA.{relacao}", DATA)
    texto = checks_soda.contrato_soda(odcs, tabela, regras, f"zelo/ZELO_HOMOLOGACAO/TRATADA/{relacao}", DATA)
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

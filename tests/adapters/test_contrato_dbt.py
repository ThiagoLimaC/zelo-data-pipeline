"""Testes do conversor ODCS para o dbt e do projeto dbt: offline, sem Snowflake e sem credencial.

O `dbt parse` não abre conexão. As variáveis de conexão levam valores falsos só para o perfil carregar.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from zelo_pipeline.adapters import contrato_dbt
from zelo_pipeline.domain import contrato

RAIZ_DBT = contrato_dbt.RAIZ / "dbt"


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO)


@pytest.fixture(scope="module")
def odcs_mart() -> dict:
    return contrato.carregar_contrato(contrato_dbt.CAMINHO_MART)


@pytest.fixture(scope="module")
def documento(odcs, odcs_mart) -> dict:
    return yaml.safe_load(contrato_dbt.gerar(odcs, odcs_mart))


def _modelos(documento: dict) -> dict[str, dict]:
    return {m["name"]: m for m in documento["models"]}


def _colunas(modelo: dict) -> list[str]:
    return [c["name"] for c in modelo["columns"]]


def test_schema_versionado_e_o_gerado_do_contrato(odcs, odcs_mart):
    # Mudar o ODCS sem regerar o YAML do dbt quebra aqui, e não no Snowflake.
    esperado = contrato_dbt.gerar(odcs, odcs_mart)
    assert contrato_dbt.CAMINHO_SAIDA.read_text(encoding="utf-8") == esperado


def test_fontes_da_source1_apontam_para_as_relacoes_com_o_prefixo():
    odcs = contrato.carregar_contrato(contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml"))
    bruta, quarentena = contrato_dbt.fontes(odcs)
    assert (bruta["schema"], quarentena["schema"]) == ("BRUTA", "QUARENTENA")
    assert [t["identifier"] for t in bruta["tables"]] == [
        "SOURCE1_CONTRATOS",
        "SOURCE1_PARCELAS",
        "SOURCE1_PAGAMENTOS",
    ]
    assert [t["identifier"] for t in quarentena["tables"]] == [
        "CHAVES_SOURCE1_CONTRATOS",
        "CHAVES_SOURCE1_PARCELAS",
        "CHAVES_SOURCE1_PAGAMENTOS",
    ]


def test_fontes_do_sintetico_apontam_para_as_relacoes_sem_prefixo(odcs):
    bruta, quarentena = contrato_dbt.fontes(odcs)
    assert [t["identifier"] for t in bruta["tables"]] == ["CONTRATOS", "PARCELAS"]
    assert [t["identifier"] for t in quarentena["tables"]] == ["CHAVES_CONTRATOS", "CHAVES_PARCELAS"]


def test_todo_modelo_e_toda_coluna_tem_descricao_e_tipo(documento):
    for modelo in documento["models"]:
        assert modelo["description"], modelo["name"]
        assert modelo["config"]["contract"]["enforced"] is True
        for coluna in modelo["columns"]:
            assert coluna["description"], (modelo["name"], coluna["name"])
            assert coluna["data_type"], (modelo["name"], coluna["name"])
    for fonte in documento["sources"]:
        for tabela in fonte["tables"]:
            assert tabela["description"]
            assert all(c["description"] for c in tabela["columns"])


def test_tipos_vem_do_logical_type_do_contrato(documento):
    stg = {c["name"]: c["data_type"] for c in _modelos(documento)["stg_contratos"]["columns"]}
    assert stg["valor_principal"] == "number(18,2)"
    assert stg["data_origem"] == "date"
    assert stg["status"] == "varchar"
    mart = {c["name"]: c["data_type"] for c in _modelos(documento)["mart_n0_contratos"]["columns"]}
    assert mart["contratos"] == "number(38,0)"
    assert mart["provisorio"] == "boolean"


def test_stg_segue_as_colunas_publicadas_pelo_mascaramento(documento):
    colunas = _colunas(_modelos(documento)["stg_contratos"])
    assert colunas == [
        "id_contrato", "status", "data_origem", "valor_principal", "saldo_devedor",
        "id_substituto", "cpf_motivo", "data_particao",
    ]  # fmt: skip
    assert "cpf_cliente" not in colunas and "cpf_hmac" not in colunas


def test_int_e_mart_nao_levam_dado_pessoal(documento):
    modelos = _modelos(documento)
    for nome in ("int_contrato_parcelas", "mart_n0_contratos"):
        colunas = _colunas(modelos[nome])
        assert not {"cpf_cliente", "cpf_hmac", "cpf_motivo", "id_substituto"} & set(colunas), nome


def test_obrigatoria_vira_constraint_em_tabela_e_teste_em_visao(documento):
    modelos = _modelos(documento)
    saldo_int = next(c for c in modelos["int_contrato_parcelas"]["columns"] if c["name"] == "saldo_devedor")
    assert saldo_int["constraints"] == [{"type": "not_null"}]
    saldo_stg = next(c for c in modelos["stg_contratos"]["columns"] if c["name"] == "saldo_devedor")
    assert saldo_stg["data_tests"] == ["not_null"] and "constraints" not in saldo_stg


def test_dominio_vira_teste_so_depois_da_quarentena(documento):
    modelos = _modelos(documento)
    status_stg = next(c for c in modelos["stg_contratos"]["columns"] if c["name"] == "status")
    assert all(not isinstance(t, dict) for t in status_stg["data_tests"])
    status_int = next(c for c in modelos["int_contrato_parcelas"]["columns"] if c["name"] == "status")
    teste = next(t for t in status_int["data_tests"] if isinstance(t, dict))
    assert teste["accepted_values"]["arguments"]["values"] == [
        "ativo",
        "em_atraso",
        "quitado",
        "renegociado",
        "baixado",
    ]


def test_chave_unica_do_int_e_do_mart(documento):
    modelos = _modelos(documento)
    chave_int = modelos["int_contrato_parcelas"]["data_tests"][0]["chave_unica"]["arguments"]["colunas"]
    assert chave_int == ["data_particao", "id_parcela"]
    chave_mart = modelos["mart_n0_contratos"]["data_tests"][0]["chave_unica"]["arguments"]["colunas"]
    assert chave_mart == ["data_particao", "mes_origem", "status"]


def test_o_sql_do_int_publica_as_colunas_do_contrato(odcs):
    sql = (RAIZ_DBT / "models" / "intermediate" / "int_contrato_parcelas.sql").read_text(encoding="utf-8")
    # Frágil por desenho: supõe o SELECT final depois do último `select` sozinho na linha.
    final = sql.split("\nselect\n")[-1].split("\nfrom parcelas")[0]
    publicadas = [linha.strip().rstrip(",").split(".")[-1] for linha in final.strip().splitlines()]
    assert publicadas == [c for _, c in contrato_dbt.colunas_int(odcs)]


def test_o_sql_do_mart_publica_as_colunas_do_contrato(odcs_mart):
    sql = (RAIZ_DBT / "models" / "marts" / "mart_n0_contratos.sql").read_text(encoding="utf-8")
    final = sql.split("\nselect\n")[-1].split("\nfrom por_contrato")[0]
    publicadas = [re.search(r" as (\w+),?$", linha.strip()).group(1) for linha in final.strip().splitlines()]
    assert publicadas == contrato.colunas(odcs_mart, contrato_dbt.MODELO_MART)


def test_tabela_fora_do_contrato_aborta(odcs):
    with pytest.raises(ValueError, match="não existe"):
        contrato_dbt.modelo_stg(odcs, "inexistente")


VARIAVEIS_DE_CONEXAO = (
    "SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_ROLE", "SNOWFLAKE_WAREHOUSE",
    "SNOWFLAKE_DATABASE", "DBT_ENV_SECRET_CHAVE_PEM", "DBT_ENV_SECRET_CHAVE_PASSPHRASE",
)  # fmt: skip


def _dbt_parse(destino: Path, variaveis: str | None) -> subprocess.CompletedProcess:
    """Roda `dbt parse` com valores falsos de conexão: o parse não abre conexão."""
    bin_dbt = Path(sys.executable).parent
    ambiente = {"PATH": str(bin_dbt), "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    ambiente.update({nome: "falso" for nome in VARIAVEIS_DE_CONEXAO})
    comando = [
        str(bin_dbt / "dbt"), "parse", "--project-dir", str(RAIZ_DBT), "--profiles-dir", str(RAIZ_DBT),
        "--target-path", str(destino / "target"), "--log-path", str(destino / "logs"),
    ]  # fmt: skip
    if variaveis:
        comando += ["--vars", variaveis]
    return subprocess.run(comando, env=ambiente, capture_output=True, text=True, check=False)


@pytest.fixture(scope="module")
def manifesto(tmp_path_factory) -> dict:
    destino = tmp_path_factory.mktemp("dbt")
    resultado = _dbt_parse(destino, "{data_processamento: 2026-01-20}")
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    return json.loads((destino / "target" / "manifest.json").read_text(encoding="utf-8"))


def test_dbt_parse_acha_os_modelos_com_contrato_valido(manifesto):
    modelos = {n["name"]: n for n in manifesto["nodes"].values() if n["resource_type"] == "model"}
    assert sorted(modelos) == ["int_contrato_parcelas", "mart_n0_contratos", "stg_contratos", "stg_parcelas"]


def test_teste_de_orfas_so_avisa(manifesto):
    # Mede o que a junção interna deixa de fora; não deve abortar a carga incremental (guidelines, seção 2.3).
    teste = next(n for n in manifesto["nodes"].values() if n["name"] == "orfas_int_contrato_parcelas")
    assert teste["resource_type"] == "test"
    assert teste["config"]["severity"].lower() == "warn"


def test_cada_camada_vai_para_o_proprio_esquema(manifesto):
    esquemas = {n["name"]: n["schema"] for n in manifesto["nodes"].values() if n["resource_type"] == "model"}
    assert esquemas == {
        "stg_contratos": "STAGING",
        "stg_parcelas": "STAGING",
        "int_contrato_parcelas": "INT",
        "mart_n0_contratos": "MART_N0",
    }


def test_dbt_le_a_bruta_e_a_quarentena_e_nao_os_rejeitados(manifesto):
    # Os rejeitados guardam o HMAC, e o papel do dbt não os alcança.
    esquemas = {s["schema"] for s in manifesto["sources"].values()}
    assert esquemas == {"BRUTA", "QUARENTENA"}


def test_esquema_padrao_do_perfil_e_o_do_staging():
    perfil = yaml.safe_load((RAIZ_DBT / "profiles.yml").read_text(encoding="utf-8"))
    assert perfil["zelo"]["outputs"]["padrao"]["schema"] == "STAGING"


def test_int_e_mart_sobrescrevem_a_particao(manifesto):
    # delete+insert por `unique_key` é o que mantém a reexecução idempotente (ADR 0009, regra 1).
    for nome in ("int_contrato_parcelas", "mart_n0_contratos"):
        config = next(n["config"] for n in manifesto["nodes"].values() if n["name"] == nome)
        assert config["materialized"] == "incremental"
        assert config["incremental_strategy"] == "delete+insert"
        assert config["unique_key"] == "data_particao"
        assert config["on_schema_change"] == "fail"


def test_dbt_sem_data_de_processamento_aborta(tmp_path):
    # Sem valor padrão: a data é parâmetro e nunca vem do relógio (regra 1).
    resultado = _dbt_parse(tmp_path, None)
    assert resultado.returncode != 0
    assert "data_processamento" in resultado.stdout + resultado.stderr


def test_dbt_data_fora_do_formato_aborta(tmp_path):
    resultado = _dbt_parse(tmp_path, "{data_processamento: '2026-01-20; drop table x'}")
    assert resultado.returncode != 0
    assert "AAAA-MM-DD" in resultado.stdout + resultado.stderr

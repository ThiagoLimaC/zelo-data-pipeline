"""Testes do conversor ODCS para o dbt e do projeto dbt: offline, sem Snowflake e sem credencial.

O `dbt parse` não abre conexão. As variáveis de conexão levam valores falsos só para o perfil carregar.
"""

import json
import re
import shutil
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


@pytest.fixture(scope="module")
def odcs_source1() -> dict:
    return contrato.carregar_contrato(contrato_dbt.CAMINHO_SOURCE1)


@pytest.fixture(scope="module")
def documento_source1(odcs_source1) -> dict:
    return yaml.safe_load(contrato_dbt.gerar_source1(odcs_source1))


def _modelos(documento: dict) -> dict[str, dict]:
    return {m["name"]: m for m in documento["models"]}


def _colunas(modelo: dict) -> list[str]:
    return [c["name"] for c in modelo["columns"]]


def test_schema_versionado_e_o_gerado_do_contrato(odcs, odcs_mart):
    # Mudar o ODCS sem regerar o YAML do dbt quebra aqui, e não no Snowflake.
    esperado = contrato_dbt.gerar(odcs, odcs_mart)
    assert contrato_dbt.CAMINHO_SAIDA.read_text(encoding="utf-8") == esperado


def test_yaml_da_source1_versionado_e_o_gerado_do_contrato(odcs_source1):
    esperado = contrato_dbt.gerar_source1(odcs_source1)
    assert contrato_dbt.CAMINHO_SAIDA_SOURCE1.read_text(encoding="utf-8") == esperado


@pytest.mark.parametrize("saida", ["CAMINHO_SAIDA", "CAMINHO_SAIDA_SOURCE1"])
def test_verificar_reprova_qualquer_um_dos_dois_yaml_desatualizado(saida, tmp_path, monkeypatch, capsys):
    velho = tmp_path / "velho.yml"
    velho.write_text("version: 2\n", encoding="utf-8")
    monkeypatch.setattr(contrato_dbt, saida, velho)
    assert contrato_dbt.main(["--verificar"]) == 1
    assert str(velho) in capsys.readouterr().err


def test_gravar_cria_os_dois_yaml_e_verificar_passa_com_eles_em_dia(tmp_path, monkeypatch):
    # Começa sem arquivo nenhum: a falta de um deles também reprova o `--verificar`.
    sintetico, source1 = tmp_path / "schema.yml", tmp_path / "source1.yml"
    monkeypatch.setattr(contrato_dbt, "CAMINHO_SAIDA", sintetico)
    monkeypatch.setattr(contrato_dbt, "CAMINHO_SAIDA_SOURCE1", source1)
    assert contrato_dbt.main(["--verificar"]) == 1
    assert contrato_dbt.main([]) == 0
    assert sintetico.exists() and source1.exists()
    assert contrato_dbt.main(["--verificar"]) == 0


def test_fontes_da_source1_apontam_para_as_relacoes_com_o_prefixo(odcs_source1):
    bruta, quarentena = contrato_dbt.fontes(odcs_source1)
    assert (bruta["name"], quarentena["name"]) == ("bruta_source1", "quarentena_source1")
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
    assert (bruta["name"], quarentena["name"]) == ("bruta", "quarentena")
    assert [t["identifier"] for t in bruta["tables"]] == ["CONTRATOS", "PARCELAS"]
    assert [t["identifier"] for t in quarentena["tables"]] == ["CHAVES_CONTRATOS", "CHAVES_PARCELAS"]


@pytest.mark.parametrize("yaml_gerado", ["documento", "documento_source1"])
def test_todo_modelo_e_toda_coluna_tem_descricao_e_tipo(yaml_gerado, request):
    documento = request.getfixturevalue(yaml_gerado)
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


# Lidas de `contracts/source1.odcs.yaml` à mão: sem `cpf_cliente`, com o que o mascaramento e a partição acrescentam.
COLUNAS_STG_SOURCE1 = {
    "stg_source1_contratos": [
        "banco", "id_contrato", "status", "produto", "id_parceiro", "condicoes_renegociadas", "quantidade_parcelas",
        "data_origem", "estado", "saldo_devedor", "valor_atualizado", "receita_juros_mes", "updated_at",
        "id_substituto", "cpf_motivo", "data_particao",
    ],
    "stg_source1_parcelas": [
        "banco", "id_parcela", "id_contrato", "situacao", "data_vencimento", "valor_devido", "updated_at",
        "data_particao",
    ],
    "stg_source1_pagamentos": [
        "banco", "id_pagamento", "id_parcela", "valor_pago", "data_pagamento", "situacao", "updated_at",
        "data_particao",
    ],
}  # fmt: skip


def test_source1_gera_um_stg_por_tabela_sem_o_cpf(documento_source1):
    assert {n: _colunas(m) for n, m in _modelos(documento_source1).items()} == COLUNAS_STG_SOURCE1


def test_tipos_inteiro_e_momento_da_source1(documento_source1):
    colunas = _modelos(documento_source1)["stg_source1_contratos"]["columns"]
    tipos = {c["name"]: c["data_type"] for c in colunas}
    assert (tipos["quantidade_parcelas"], tipos["updated_at"]) == ("number(38,0)", "timestamp_ntz")


@pytest.mark.parametrize("tabela", ["contratos", "parcelas", "pagamentos"])
def test_o_sql_do_stg_da_source1_publica_nomes_e_tipos_do_contrato(documento_source1, tabela):
    modelo = f"stg_source1_{tabela}"
    sql = (RAIZ_DBT / "models" / "staging" / "source1" / f"{modelo}.sql").read_text(encoding="utf-8")
    selecao = sql.split("\nselect\n")[-1].split("\nfrom ")[0]
    publicadas = [re.fullmatch(r"(\w+)::(.+?) as (\w+),?", linha.strip()).groups() for linha in selecao.splitlines()]
    contratadas = [(c["name"], c["data_type"], c["name"]) for c in _modelos(documento_source1)[modelo]["columns"]]
    assert [(origem, tipo.replace(" ", ""), nome) for origem, tipo, nome in publicadas] == contratadas
    assert f"from {{{{ source('bruta_source1', '{tabela}') }}}}" in sql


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
    sql = (RAIZ_DBT / "models" / "intermediate" / "sintetico" / "int_contrato_parcelas.sql").read_text(encoding="utf-8")
    # Frágil por desenho: supõe o SELECT final depois do último `select` sozinho na linha.
    final = sql.split("\nselect\n")[-1].split("\nfrom parcelas")[0]
    publicadas = [linha.strip().rstrip(",").split(".")[-1] for linha in final.strip().splitlines()]
    assert publicadas == [c for _, c in contrato_dbt.colunas_int(odcs)]


def test_o_sql_do_mart_publica_as_colunas_do_contrato(odcs_mart):
    sql = (RAIZ_DBT / "models" / "marts" / "sintetico" / "mart_n0_contratos.sql").read_text(encoding="utf-8")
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


def _dbt(
    comando: list[str], destino: Path, variaveis: str | None, projeto: Path = RAIZ_DBT
) -> subprocess.CompletedProcess:
    """Roda um comando offline do dbt com valores falsos de conexão: `parse` e `ls` não abrem conexão."""
    bin_dbt = Path(sys.executable).parent
    ambiente = {"PATH": str(bin_dbt), "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"}
    ambiente.update({nome: "falso" for nome in VARIAVEIS_DE_CONEXAO})
    completo = [
        str(bin_dbt / "dbt"), *comando, "--project-dir", str(projeto), "--profiles-dir", str(projeto),
        "--target-path", str(destino / "target"), "--log-path", str(destino / "logs"),
    ]  # fmt: skip
    if variaveis:
        completo += ["--vars", variaveis]
    return subprocess.run(completo, env=ambiente, capture_output=True, text=True, check=False)


DATA = "{data_processamento: 2026-01-20}"


def _ler_manifesto(destino: Path, projeto: Path = RAIZ_DBT) -> dict:
    resultado = _dbt(["parse"], destino, DATA, projeto)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    return json.loads((destino / "target" / "manifest.json").read_text(encoding="utf-8"))


def _copiar_projeto(destino: Path, modelos: list[str]) -> Path:
    """Copia o projeto dbt e acrescenta modelos vazios, para exercitar um caminho que o projeto não tem."""
    projeto = destino / "dbt"
    shutil.copytree(RAIZ_DBT, projeto, ignore=shutil.ignore_patterns("target", "logs"))
    for modelo in modelos:
        arquivo = projeto / "models" / f"{modelo}.sql"
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text("select 1 as x\n", encoding="utf-8")
    return projeto


@pytest.fixture(scope="module")
def manifesto(tmp_path_factory) -> dict:
    return _ler_manifesto(tmp_path_factory.mktemp("dbt"))


# Estratégia e chave de sobrescrita de cada tabela do `int` da source 1: o que mantém a reexecução idempotente.
SOBRESCRITA_INT_SOURCE1 = {
    "int_fato_saldo_diario": ("delete+insert", "data_referencia"),
    "int_hist_contrato": ("insert_overwrite", None),
    "int_hist_parcela": ("insert_overwrite", None),
    "int_fato_parcela": ("insert_overwrite", None),
    "int_fato_pagamento": ("delete+insert", "mes_pagamento"),
}

SEVERIDADE_SOURCE1 = {
    "par_contrato_parcelas": "error",
    "receita_sem_queda_no_mes": "error",
    "id_contrato_unico_entre_bancos": "error",
    "pagamento_sem_parcela": "warn",
    "soma_n0_igual_n1": "error",
    "duplicatas_exatas_source1": "warn",
}


DIMENSOES = ("dim_produto", "dim_parceiro", "dim_safra", "dim_mes_referencia")

# Esquema e nome de tabela de cada mart, do LLD do modelo dimensional dos marts.
RELACOES_MARTS_SOURCE1 = {
    **{nome: ("MART_N0", nome) for nome in DIMENSOES},
    **{f"n1_{nome}": ("MART_N1", nome) for nome in DIMENSOES},
    "dim_cliente": ("MART_N1", "dim_cliente"),
    "n1_contrato_mes": ("MART_N1", "contrato_mes"),
    "n0_mes_safra_produto_parceiro": ("MART_N0", "mes_safra_produto_parceiro"),
    "n0_carteira_publicada": ("MART_N0", "carteira_publicada"),
}

MARTS_SOURCE1_COM_REGRA = (
    *DIMENSOES, "dim_cliente", "n1_contrato_mes", "n0_mes_safra_produto_parceiro", "n0_carteira_publicada",
)  # fmt: skip


def test_dbt_parse_acha_os_modelos_com_contrato_valido(manifesto):
    modelos = {n["name"]: n for n in manifesto["nodes"].values() if n["resource_type"] == "model"}
    assert sorted(modelos) == sorted([
        "int_contrato_parcelas", "int_fato_pagamento", "int_fato_parcela", "int_fato_saldo_diario",
        "int_hist_contrato", "int_hist_parcela", "mart_n0_contratos", "stg_contratos", "stg_parcelas",
        "stg_source1_contratos", "stg_source1_pagamentos", "stg_source1_parcelas", *RELACOES_MARTS_SOURCE1,
    ])  # fmt: skip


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
        "stg_source1_contratos": "STAGING",
        "stg_source1_parcelas": "STAGING",
        "stg_source1_pagamentos": "STAGING",
        **{nome: "INT" for nome in SOBRESCRITA_INT_SOURCE1},
        **{nome: esquema for nome, (esquema, _) in RELACOES_MARTS_SOURCE1.items()},
    }


def test_a_tabela_nao_repete_o_nome_da_camada(manifesto):
    nomes = {n["name"]: n["alias"] for n in manifesto["nodes"].values() if n["resource_type"] == "model"}
    assert nomes == {
        "stg_contratos": "contratos",
        "stg_parcelas": "parcelas",
        "int_contrato_parcelas": "contrato_parcelas",
        "mart_n0_contratos": "contratos",
        "stg_source1_contratos": "source1_contratos",
        "stg_source1_parcelas": "source1_parcelas",
        "stg_source1_pagamentos": "source1_pagamentos",
        "int_fato_saldo_diario": "fato_saldo_diario",
        "int_hist_contrato": "hist_contrato",
        "int_hist_parcela": "hist_parcela",
        "int_fato_parcela": "fato_parcela",
        "int_fato_pagamento": "fato_pagamento",
        **{nome: tabela for nome, (_, tabela) in RELACOES_MARTS_SOURCE1.items()},
    }


def test_alias_dos_marts_tira_n1_e_n0_e_mantem_dim(tmp_path):
    projeto = _copiar_projeto(
        tmp_path, ["marts/source1/n1/n1_exemplo", "marts/source1/n0_exemplo", "marts/source1/dim_exemplo"]
    )
    nos = _ler_manifesto(tmp_path, projeto)["nodes"].values()
    relacoes = {n["name"]: (n["schema"], n["alias"]) for n in nos if n["name"].endswith("_exemplo")}
    assert relacoes == {
        "n1_exemplo": ("MART_N1", "exemplo"),
        "n0_exemplo": ("MART_N0", "exemplo"),
        "dim_exemplo": ("MART_N0", "dim_exemplo"),
    }


def test_teste_com_nome_de_camada_mantem_o_nome(tmp_path):
    projeto = _copiar_projeto(tmp_path, [])
    (projeto / "tests" / "int_exemplo.sql").write_text("select 1 as x where false\n", encoding="utf-8")
    nos = _ler_manifesto(tmp_path, projeto)["nodes"].values()
    assert next(n["alias"] for n in nos if n["name"] == "int_exemplo") == "int_exemplo"


def test_prefixo_que_nao_casa_com_o_esquema_aborta(tmp_path):
    projeto = _copiar_projeto(tmp_path, ["staging/int_fora_de_lugar"])
    resultado = _dbt(["parse"], tmp_path, DATA, projeto)
    assert resultado.returncode != 0
    assert "int_fora_de_lugar tem prefixo de INT e está em STAGING" in resultado.stdout + resultado.stderr


def _selecionados(tag: str, destino: Path) -> set[str]:
    resultado = _dbt(["ls", "--quiet", "--output", "name", "--select", f"tag:{tag}"], destino, DATA)
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    return set(resultado.stdout.split())


def test_a_tag_sintetico_leva_os_modelos_e_o_teste_de_orfas_e_nada_da_source1(tmp_path):
    nomes = _selecionados("sintetico", tmp_path)
    assert {"stg_contratos", "stg_parcelas", "int_contrato_parcelas", "mart_n0_contratos"} <= nomes
    assert "orfas_int_contrato_parcelas" in nomes
    assert not [n for n in nomes if "source1" in n]


def test_a_tag_source1_leva_so_o_que_e_da_source1(tmp_path):
    nomes = _selecionados("source1", tmp_path)
    assert {"stg_source1_contratos", "stg_source1_parcelas", "stg_source1_pagamentos"} <= nomes
    # Os testes de dado não têm tag própria: entram pela seleção indireta dos modelos que leem.
    assert {*SOBRESCRITA_INT_SOURCE1, *SEVERIDADE_SOURCE1, *RELACOES_MARTS_SOURCE1} <= nomes
    assert not nomes & _selecionados("sintetico", tmp_path)


def test_dbt_le_a_bruta_a_quarentena_e_o_controle_e_nao_os_rejeitados(manifesto):
    # Os rejeitados guardam o HMAC, e o papel do dbt não os alcança.
    esquemas = {s["schema"] for s in manifesto["sources"].values()}
    assert esquemas == {"BRUTA", "QUARENTENA", "CONTROLE"}


def test_a_carteira_publicada_tem_contrato_imposto(manifesto):
    assert _nos_por_nome(manifesto)["n0_carteira_publicada"]["config"]["contract"]["enforced"] is True


def test_toda_coluna_da_carteira_publicada_tem_descricao(manifesto):
    colunas = _nos_por_nome(manifesto)["n0_carteira_publicada"]["columns"]
    assert [nome for nome, coluna in colunas.items() if not coluna["description"]] == []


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
    resultado = _dbt(["parse"], tmp_path, None)
    assert resultado.returncode != 0
    assert "data_processamento" in resultado.stdout + resultado.stderr


def test_dbt_data_fora_do_formato_aborta(tmp_path):
    resultado = _dbt(["parse"], tmp_path, "{data_processamento: '2026-01-20; drop table x'}")
    assert resultado.returncode != 0
    assert "AAAA-MM-DD" in resultado.stdout + resultado.stderr


def _nos_por_nome(manifesto: dict) -> dict[str, dict]:
    return {n["name"]: n for n in manifesto["nodes"].values()}


@pytest.mark.parametrize(("nome", "sobrescrita"), SOBRESCRITA_INT_SOURCE1.items())
def test_int_da_source1_tem_contrato_e_a_estrategia_de_cada_tabela(manifesto, nome, sobrescrita):
    config = _nos_por_nome(manifesto)[nome]["config"]
    obtido = (config["incremental_strategy"], config.get("unique_key"))
    assert (config["materialized"], *obtido) == ("incremental", *sobrescrita)
    assert (config["on_schema_change"], config["contract"]["enforced"]) == ("fail", True)


@pytest.mark.parametrize("nome", ["int_hist_contrato", "int_hist_parcela", "int_fato_parcela"])
def test_insert_overwrite_materializa_a_consulta_antes_e_insere_todas_as_colunas(manifesto, nome):
    # O `insert_overwrite` do Snowflake troca a tabela inteira e só insere as colunas listadas.
    no = _nos_por_nome(manifesto)[nome]
    assert no["config"]["tmp_relation_type"] == "table"
    assert sorted(no["config"]["overwrite_columns"]) == sorted(no["columns"])


@pytest.mark.parametrize("nome", SOBRESCRITA_INT_SOURCE1)
def test_int_da_source1_nao_leva_dado_pessoal_nem_o_identificador_substituto(manifesto, nome):
    colunas = set(_nos_por_nome(manifesto)[nome]["columns"])
    assert not {"cpf_cliente", "cpf_hmac", "cpf_motivo", "id_substituto"} & colunas


@pytest.mark.parametrize(("teste", "severidade"), SEVERIDADE_SOURCE1.items())
def test_severidade_dos_testes_de_dado_da_source1(manifesto, teste, severidade):
    no = _nos_por_nome(manifesto)[teste]
    assert (no["resource_type"], no["config"]["severity"].lower()) == ("test", severidade)


def _argumentos_por_modelo(manifesto: dict, teste: str, argumento: str) -> dict[str, list[str]]:
    return {
        no["attached_node"].split(".")[-1]: no["test_metadata"]["kwargs"][argumento]
        for no in manifesto["nodes"].values()
        if no.get("test_metadata", {}).get("name") == teste
        and no["original_file_path"].startswith("models/intermediate/source1")
    }


def test_cada_int_da_source1_tem_teste_de_chave_unica_no_grao(manifesto):
    # Grãos lidos do LLD do modelo dimensional do `int`.
    assert _argumentos_por_modelo(manifesto, "chave_unica", "colunas") == {
        "int_fato_saldo_diario": ["banco", "id_contrato", "data_referencia"],
        "int_hist_contrato": ["banco", "id_contrato", "valid_from"],
        "int_hist_parcela": ["banco", "id_parcela", "valid_from"],
        "int_fato_parcela": ["banco", "id_parcela"],
        "int_fato_pagamento": ["banco", "id_pagamento"],
    }


def test_cada_historico_da_source1_tem_teste_de_intervalos_sem_sobreposicao(manifesto):
    assert _argumentos_por_modelo(manifesto, "intervalos_sem_sobreposicao", "chave") == {
        "int_hist_contrato": ["banco", "id_contrato"],
        "int_hist_parcela": ["banco", "id_parcela"],
    }


def test_todo_int_e_todo_mart_com_regra_da_source1_tem_teste_unitario(manifesto):
    testados = {t["model"] for t in manifesto["unit_tests"].values()}
    assert testados == {*SOBRESCRITA_INT_SOURCE1, *MARTS_SOURCE1_COM_REGRA}


@pytest.mark.parametrize("nome", [n for n in SOBRESCRITA_INT_SOURCE1 if n != "int_fato_saldo_diario"])
def test_quem_le_os_dias_processados_e_construido_depois_do_saldo_diario(manifesto, nome):
    # O corte e os dias do histórico saem do saldo diário: sem a dependência, o `build` pode ler o de ontem.
    assert "model.zelo.int_fato_saldo_diario" in _nos_por_nome(manifesto)[nome]["depends_on"]["nodes"]


@pytest.mark.parametrize("nome", RELACOES_MARTS_SOURCE1)
def test_mart_da_source1_tem_contrato_imposto_e_descricao_em_toda_coluna(manifesto, nome):
    no = _nos_por_nome(manifesto)[nome]
    assert no["config"]["contract"]["enforced"] is True
    assert no["description"]
    assert [c["name"] for c in no["columns"].values() if not (c["description"] and c["data_type"])] == []


@pytest.mark.parametrize("nome", RELACOES_MARTS_SOURCE1)
def test_mart_da_source1_nao_leva_identificador_direto(manifesto, nome):
    # O contrato imposto faz das colunas declaradas as colunas da tabela.
    colunas = set(_nos_por_nome(manifesto)[nome]["columns"])
    assert not {"cpf", "cpf_cliente", "cpf_hmac", "cpf_motivo", "id_substituto"} & colunas


def test_o_cliente_so_existe_no_esquema_do_n1(manifesto):
    com_cliente = {
        n["schema"]
        for n in _nos_por_nome(manifesto).values()
        if {"id_cliente", "chave_cliente"} & set(n.get("columns", {})) and n["schema"].startswith("MART_")
    }
    assert com_cliente == {"MART_N1"}


def _visoes(manifesto: dict) -> set[str]:
    return {n for n in RELACOES_MARTS_SOURCE1 if _nos_por_nome(manifesto)[n]["config"]["materialized"] == "view"}


def test_sao_visoes_as_dimensoes_do_n1_e_a_carteira_publicada(manifesto):
    # A carteira publicada é visão para o estado da source sair na leitura, sem o dbt rodar.
    assert _visoes(manifesto) == {*(f"n1_{nome}" for nome in DIMENSOES), "n0_carteira_publicada"}


@pytest.mark.parametrize("nome", DIMENSOES)
def test_a_visao_do_n1_tem_as_colunas_da_dimensao(manifesto, nome):
    nos = _nos_por_nome(manifesto)
    assert list(nos[f"n1_{nome}"]["columns"]) == list(nos[nome]["columns"])


@pytest.mark.parametrize(
    ("nome", "chave"),
    [
        ("dim_produto", "chave_produto"),
        ("dim_parceiro", "chave_parceiro"),
        ("dim_cliente", "chave_cliente"),
        ("n1_contrato_mes", ["chave_mes", "versao_publicacao"]),
        ("n0_mes_safra_produto_parceiro", ["chave_mes", "versao_publicacao"]),
    ],
)
def test_mart_incremental_sobrescreve_pela_chave(manifesto, nome, chave):
    config = _nos_por_nome(manifesto)[nome]["config"]
    assert (config["materialized"], config["incremental_strategy"]) == ("incremental", "delete+insert")
    assert (config["unique_key"], config["on_schema_change"]) == (chave, "fail")


def test_os_marts_tem_teste_de_chave_unica_no_grao_do_lld(manifesto):
    graos = {
        no["attached_node"].split(".")[-1]: no["test_metadata"]["kwargs"]["colunas"]
        for no in manifesto["nodes"].values()
        if no.get("test_metadata", {}).get("name") == "chave_unica"
        and no["original_file_path"].startswith("models/marts/source1")
    }
    assert graos == {
        "n1_contrato_mes": ["banco", "id_contrato", "chave_mes", "versao_publicacao"],
        "n0_mes_safra_produto_parceiro": [
            "chave_mes", "chave_safra", "chave_produto", "chave_parceiro", "versao_publicacao",
        ],
        "n0_carteira_publicada": [
            "chave_mes", "chave_safra", "chave_produto", "chave_parceiro", "versao_publicacao",
        ],
    }  # fmt: skip


def _ancestrais(manifesto: dict, no: str) -> set[str]:
    pais = set(manifesto["parent_map"].get(no, []))
    return pais.union(*(_ancestrais(manifesto, pai) for pai in pais))


@pytest.mark.parametrize(
    ("teste", "mart"),
    [
        ("par_contrato_parcelas", "n1_contrato_mes"),
        ("par_contrato_parcelas", "n0_mes_safra_produto_parceiro"),
    ],
)
def test_o_build_so_constroi_o_mart_depois_do_teste(manifesto, teste, mart):
    # O `dbt build` segura um nó até o teste cujos pais são todos ancestrais dele.
    no = next(n for n in manifesto["nodes"].values() if n["name"].startswith(teste))
    assert set(no["depends_on"]["nodes"]) <= _ancestrais(manifesto, f"model.zelo.{mart}")


def test_o_n0_so_e_construido_depois_de_todos_os_testes_do_n1(manifesto):
    n1, n0 = "model.zelo.n1_contrato_mes", "model.zelo.n0_mes_safra_produto_parceiro"
    testes = [set(n["depends_on"]["nodes"]) for n in manifesto["nodes"].values() if n["resource_type"] == "test"]
    lidos = set().union(*(pais for pais in testes if n1 in pais and n0 not in pais))
    assert lidos and lidos <= _ancestrais(manifesto, n0)

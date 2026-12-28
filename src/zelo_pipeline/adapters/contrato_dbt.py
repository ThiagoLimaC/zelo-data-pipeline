"""Conversor do contrato ODCS para os YAML do dbt (fontes e modelos com `contract: enforced`).

Gera `schema.yml` (sintético) e `source1.yml` (só o `stg`: o resto da source 1 tem colunas fora da borda).
`python -m zelo_pipeline.adapters.contrato_dbt` grava os dois, e `--verificar` só compara com o versionado.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import yaml

from zelo_pipeline.adapters import checks_soda
from zelo_pipeline.domain import contrato, mascaramento

RAIZ = Path(__file__).resolve().parents[3]
CAMINHO_MART = RAIZ / "contracts" / "mart_n0_contratos.odcs.yaml"
CAMINHO_SAIDA = RAIZ / "dbt" / "models" / "schema.yml"
CAMINHO_SOURCE1 = RAIZ / "contracts" / "source1.odcs.yaml"
CAMINHO_SAIDA_SOURCE1 = RAIZ / "dbt" / "models" / "source1.yml"

CABECALHO = (
    "# Gerado por zelo_pipeline.adapters.contrato_dbt a partir de contracts/*.odcs.yaml.\n"
    "# Não edite à mão: mude o contrato e rode `python -m zelo_pipeline.adapters.contrato_dbt`.\n"
)

# `logicalType` do ODCS para o tipo do Snowflake que o `contract` do dbt compara. `number` é o
# valor em reais com duas casas: a bruta o guarda como FLOAT, e o `stg` o converte.
TIPOS_DBT = {
    "string": "varchar",
    "date": "date",
    "number": "number(18,2)",
    "integer": "number(38,0)",
    "boolean": "boolean",
    "timestamp": "timestamp_ntz",
}

TABELA_CONTRATOS = "contratos"
TABELA_PARCELAS = "parcelas"
MODELO_INT = "int_contrato_parcelas"
MODELO_MART = "mart_n0_contratos"
FONTE_BRUTA = "bruta"
FONTE_QUARENTENA = "quarentena"
PREFIXO_CHAVES = "CHAVES_"

# Colunas que o mascaramento e a partição acrescentam e que o ODCS da borda não declara.
_EXTRAS = {
    "id_substituto": (
        "varchar",
        "Identificador substituto aleatório do titular. Nulo quando o CPF não gerou substituto.",
    ),
    "cpf_motivo": (
        "varchar",
        "Motivo de o CPF não ter gerado substituto: ausente ou malformado. Nulo se o CPF está certo.",
    ),
    "data_particao": ("date", "Data de processamento da partição bruta de que a linha nasce."),
}


def _tabela(odcs: dict[str, Any], nome: str) -> dict[str, Any]:
    for tabela in odcs["schema"]:
        if tabela["name"] == nome:
            return tabela
    raise ValueError(f"tabela {nome} não existe no contrato")


def _propriedades(odcs: dict[str, Any], nome: str) -> dict[str, dict[str, Any]]:
    return {p["name"]: p for p in _tabela(odcs, nome)["properties"]}


def _coluna(nome: str, tipo: str, descricao: str, obrigatoria: bool, tabela_fisica: bool) -> dict[str, Any]:
    """Monta uma coluna do modelo. `not_null` vira constraint em tabela e teste em visão."""
    coluna: dict[str, Any] = {"name": nome, "data_type": tipo, "description": descricao}
    if obrigatoria and tabela_fisica:
        coluna["constraints"] = [{"type": "not_null"}]
    elif obrigatoria:
        coluna["data_tests"] = ["not_null"]
    return coluna


def _coluna_do_contrato(odcs: dict[str, Any], tabela: str, nome: str, tabela_fisica: bool) -> dict[str, Any]:
    if nome in _EXTRAS:
        tipo, descricao = _EXTRAS[nome]
        return _coluna(nome, tipo, descricao, nome == "data_particao", tabela_fisica)
    p = _propriedades(odcs, tabela)[nome]
    coluna = _coluna(nome, TIPOS_DBT[p["logicalType"]], p["description"], p["required"], tabela_fisica)
    dominio = contrato.dominio(odcs, tabela, nome)
    if dominio and tabela_fisica:
        # Só onde a quarentena já tirou o registro fora do domínio: na `stg` o teste falharia por desenho.
        coluna.setdefault("data_tests", []).append({"accepted_values": {"arguments": {"values": dominio}}})
    return coluna


def _chave_unica(colunas: list[str]) -> dict[str, Any]:
    return {"chave_unica": {"arguments": {"colunas": colunas}}}


def relacao_chaves(tabela: str, prefixo: str = "") -> str:
    """Devolve o nome da visão da quarentena com só a chave e a partição, sem esquema."""
    return f"{PREFIXO_CHAVES}{checks_soda.relacao(tabela, prefixo)}"


def _nome_no_dbt(odcs: dict[str, Any], antes: str, depois: str = "") -> str:
    """Põe a source no meio do nome; o sintético, sem prefixo nas relações, fica sem ela."""
    da_source = checks_soda.prefixo_da_source(odcs).rstrip("_").lower()
    return "_".join(parte for parte in (antes, da_source, depois) if parte)


def fontes(odcs: dict[str, Any]) -> list[dict[str, Any]]:
    """Declara a bruta (tabelas externas) e a quarentena como fontes do dbt."""
    nomes = [t["name"] for t in odcs["schema"]]
    prefixo = checks_soda.prefixo_da_source(odcs)
    bruta = {
        "name": _nome_no_dbt(odcs, FONTE_BRUTA),
        "schema": checks_soda.ESQUEMA_BRUTA,
        "description": "Tabelas externas sobre a camada bruta no S3, já mascarada.",
        "tables": [
            {
                "name": t,
                "identifier": checks_soda.relacao(t, prefixo),
                "description": f"Tabela externa sobre a bruta de {t}, com todas as partições.",
                "columns": [
                    {"name": c, "description": _coluna_do_contrato(odcs, t, c, False)["description"]}
                    for c in [*mascaramento.colunas_publicadas(odcs, t), "data_particao"]
                ],
            }
            for t in nomes
        ],
    }
    quarentena = {
        "name": _nome_no_dbt(odcs, FONTE_QUARENTENA),
        "schema": checks_soda.ESQUEMA_QUARENTENA,
        "description": (
            "Chaves dos registros rejeitados pela qualidade, em visões da quarentena sem o HMAC. O dbt só lê."
        ),
        "tables": [
            {
                "name": t,
                "identifier": relacao_chaves(t, prefixo),
                "description": f"Chave dos registros de {t} rejeitados, sem as outras colunas da quarentena.",
                "columns": [
                    {"name": c, "description": _coluna_do_contrato(odcs, t, c, False)["description"]}
                    for c in [*contrato.colunas_chave(odcs, t), "data_particao"]
                ],
            }
            for t in nomes
        ],
    }
    return [bruta, quarentena]


def modelo_stg(odcs: dict[str, Any], tabela: str) -> dict[str, Any]:
    """Gera o modelo `stg_[<source>_]<tabela>`: visão 1:1 sobre a bruta, só com tipos e nomes."""
    colunas = [*mascaramento.colunas_publicadas(odcs, tabela), "data_particao"]
    return {
        "name": _nome_no_dbt(odcs, "stg", tabela),
        "description": f"Visão 1:1 sobre a tabela externa da bruta de {tabela}, só com tipos e nomes.",
        "config": {"contract": {"enforced": True}},
        "columns": [_coluna_do_contrato(odcs, tabela, c, False) for c in colunas],
    }


def colunas_int(odcs: dict[str, Any]) -> list[tuple[str, str]]:
    """Lista (tabela, coluna) do `int`: a partição, as parcelas e os contratos sem dado pessoal nem a chave repetida."""
    pessoais = contrato.colunas_pessoais(odcs, TABELA_CONTRATOS)
    do_contrato = [
        c
        for c in contrato.colunas(odcs, TABELA_CONTRATOS)
        if c not in pessoais and c not in contrato.colunas_chave(odcs, TABELA_CONTRATOS)
    ]
    return [
        ("", "data_particao"),
        *[(TABELA_PARCELAS, c) for c in contrato.colunas(odcs, TABELA_PARCELAS)],
        *[(TABELA_CONTRATOS, c) for c in do_contrato],
    ]


def modelo_int(odcs: dict[str, Any]) -> dict[str, Any]:
    """Gera `int_contrato_parcelas`: o par contratos + parcelas numa só consulta (ti-25 e ti-26)."""
    chave = ["data_particao", *contrato.colunas_chave(odcs, TABELA_PARCELAS)]
    return {
        "name": MODELO_INT,
        "description": (
            "Parcelas dos contratos publicados, com os dados do contrato, lidas numa só consulta. "
            "Fica de fora o registro que a quarentena rejeitou, e o dado pessoal não entra."
        ),
        "config": {"contract": {"enforced": True}},
        "data_tests": [_chave_unica(chave)],
        "columns": [_coluna_do_contrato(odcs, tabela or TABELA_PARCELAS, c, True) for tabela, c in colunas_int(odcs)],
    }


def modelo_mart(odcs_mart: dict[str, Any]) -> dict[str, Any]:
    """Gera o mart sintético a partir do segundo contrato ODCS."""
    tabela = _tabela(odcs_mart, MODELO_MART)
    return {
        "name": MODELO_MART,
        "description": " ".join(tabela["description"].split()),
        "config": {"contract": {"enforced": True}},
        "data_tests": [_chave_unica(contrato.colunas_chave(odcs_mart, MODELO_MART))],
        "columns": [
            _coluna_do_contrato(odcs_mart, MODELO_MART, c, True) for c in contrato.colunas(odcs_mart, MODELO_MART)
        ],
    }


def _texto(odcs: dict[str, Any], modelos: list[dict[str, Any]]) -> str:
    documento = {"version": 2, "sources": fontes(odcs), "models": modelos}
    return CABECALHO + yaml.safe_dump(documento, sort_keys=False, allow_unicode=True, width=110)


def _modelos_stg(odcs: dict[str, Any]) -> list[dict[str, Any]]:
    return [modelo_stg(odcs, t["name"]) for t in odcs["schema"]]


def gerar(odcs_borda: dict[str, Any], odcs_mart: dict[str, Any]) -> str:
    """Gera o texto de `schema.yml`, o do sintético, com cabeçalho."""
    return _texto(odcs_borda, [*_modelos_stg(odcs_borda), modelo_int(odcs_borda), modelo_mart(odcs_mart)])


def gerar_source1(odcs: dict[str, Any]) -> str:
    """Gera o texto de `source1.yml`: as fontes e os `stg` da source 1, com cabeçalho."""
    return _texto(odcs, _modelos_stg(odcs))


def main(argv: list[str]) -> int:
    """Grava os YAML, ou com `--verificar` só confere se os versionados são iguais aos gerados."""
    saidas = {
        CAMINHO_SAIDA: gerar(
            contrato.carregar_contrato(contrato.CAMINHO_PADRAO), contrato.carregar_contrato(CAMINHO_MART)
        ),
        CAMINHO_SAIDA_SOURCE1: gerar_source1(contrato.carregar_contrato(CAMINHO_SOURCE1)),
    }
    if "--verificar" in argv:
        diferentes = [c for c, texto in saidas.items() if not c.exists() or c.read_text(encoding="utf-8") != texto]
        for caminho in diferentes:
            print(f"{caminho} difere do gerado a partir do contrato", file=sys.stderr)
        return 1 if diferentes else 0
    for caminho, texto in saidas.items():
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(texto, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

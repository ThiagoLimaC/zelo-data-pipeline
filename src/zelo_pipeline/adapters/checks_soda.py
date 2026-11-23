"""Conversor do contrato ODCS para os checks do Soda Core v4 e para o SQL da quarentena (ti-12).

Parte das regras de `qualidade.regras_padrao`, a única lista de regras, e traduz cada uma para
uma expressão do Snowflake. A mesma expressão alimenta o check `failed_rows` do Soda e o
`INSERT` da quarentena, então medir e quarentenar não divergem. Sem E/S.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

import yaml

from zelo_pipeline.domain import contrato, mascaramento
from zelo_pipeline.domain.qualidade import Regra, regras_padrao

COLUNA_PARTICAO = "data_particao"
ESQUEMA_EXTERNAS = "TRATADA"
ESQUEMA_QUARENTENA = "QUARENTENA"

# Regra que o Soda não mede: o CPF malformado nunca chega à bruta, vai direto para `rejeitados/`.
REGRA_DOS_REJEITADOS = "cpf_formato_valido"

_IDENTIFICADOR = re.compile(r"^[a-z_][a-z0-9_]*$")
_SUFIXO_NAO_NEGATIVO = "_nao_negativo"
_SUFIXO_DOMINIO = "_no_dominio"


@dataclass(frozen=True)
class RegraSql:
    """Regra traduzida: `expressao` é verdadeira na linha reprovada, lida da relação da bruta."""

    nome: str
    versao: int
    tabela: str
    expressao: str


def relacao_bruta(tabela: str) -> str:
    """Devolve o nome da tabela externa sobre a camada bruta, sem esquema."""
    return f"BRUTA_{identificador(tabela).upper()}"


def relacao_rejeitados(tabela: str) -> str:
    """Devolve o nome da tabela externa sobre `rejeitados/`, sem esquema."""
    return f"REJEITADOS_{identificador(tabela).upper()}"


def relacao_quarentena(tabela: str) -> str:
    """Devolve o nome da tabela da quarentena, sem esquema."""
    return identificador(tabela).upper()


def identificador(nome: str) -> str:
    """Devolve o nome se ele tem o formato do contrato, ou levanta ValueError."""
    # Nome de tabela e coluna entra em SQL por texto: só o formato do contrato passa.
    if not _IDENTIFICADOR.match(nome):
        raise ValueError(f"identificador fora do padrão do contrato: {nome!r}")
    return nome


def _literal(valor: str) -> str:
    # No Snowflake a barra invertida também escapa dentro do literal.
    return "'" + valor.replace("\\", "\\\\").replace("'", "''") + "'"


def _expressao(odcs: dict[str, Any], regra: Regra, relacao: str, data: date) -> str:
    """Traduz o nome da regra para a expressão do Snowflake. Regra sem tradução aborta."""
    nome, tabela = regra.nome, regra.tabela
    if nome.endswith(_SUFIXO_NAO_NEGATIVO):
        coluna = nome.removesuffix(_SUFIXO_NAO_NEGATIVO)
        if coluna in contrato.colunas(odcs, tabela):
            return f"{identificador(coluna)} < 0"
    if nome.endswith(_SUFIXO_DOMINIO):
        coluna = nome.removesuffix(_SUFIXO_DOMINIO)
        valores = contrato.dominio(odcs, tabela, coluna)
        if valores:
            return f"{identificador(coluna)} NOT IN ({', '.join(_literal(v) for v in valores)})"
    if nome == "chave_duplicada_conflitante":
        return _chave_conflitante(odcs, tabela, relacao, data)
    if nome == "cpf_presente":
        return f"cpf_motivo = {_literal(mascaramento.MOTIVO_AUSENTE)}"
    if nome == REGRA_DOS_REJEITADOS:
        return f"cpf_motivo = {_literal(mascaramento.MOTIVO_MALFORMADO)}"
    raise ValueError(f"regra {nome} sem tradução para o Snowflake")


def _chave_conflitante(odcs: dict[str, Any], tabela: str, relacao: str, data: date) -> str:
    """Chave que aparece com conteúdo diferente: a duplicata exata não conta (ela se deduplica)."""
    chave = ", ".join(identificador(c) for c in contrato.colunas_chave(odcs, tabela))
    todas = ", ".join(identificador(c) for c in mascaramento.colunas_publicadas(odcs, tabela))
    return (
        f"({chave}) IN (SELECT {chave} FROM {relacao} WHERE {COLUNA_PARTICAO} = {_literal(data.isoformat())} "
        f"GROUP BY {chave} HAVING COUNT(DISTINCT HASH({todas})) > 1)"
    )


def regras_sql(odcs: dict[str, Any], tabela: str, relacao: str, data: date) -> list[RegraSql]:
    """Traduz as regras da tabela, na ordem de `regras_padrao`, para a relação e a data dadas."""
    return [
        RegraSql(r.nome, r.versao, tabela, _expressao(odcs, r, relacao, data))
        for r in regras_padrao(odcs)
        if r.tabela == tabela
    ]


def regras_medidas(regras: list[RegraSql]) -> list[RegraSql]:
    """Separa as regras que o Soda mede na bruta, sem a que só vale para os rejeitados."""
    return [r for r in regras if r.nome != REGRA_DOS_REJEITADOS]


def contrato_soda(odcs: dict[str, Any], tabela: str, regras: list[RegraSql], dataset: str, data: date) -> str:
    """Gera o contrato YAML do Soda para uma tabela: um `failed_rows` por regra, na partição da data."""
    corpo = {
        "dataset": dataset,
        "filter": f"{COLUNA_PARTICAO} = {_literal(data.isoformat())}",
        # O Soda exige o bloco `columns`; os tipos ficam com o contrato do dbt e a validação de borda.
        "columns": [{"name": c} for c in mascaramento.colunas_publicadas(odcs, tabela)],
        "checks": [
            {"failed_rows": {"name": r.nome, "qualifier": r.nome, "expression": r.expressao}}
            for r in regras_medidas(regras)
        ],
    }
    return yaml.safe_dump(corpo, sort_keys=False, allow_unicode=True)

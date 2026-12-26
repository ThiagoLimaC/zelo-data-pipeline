"""Conversor do contrato ODCS para os checks do Soda Core v4 e para o SQL da quarentena (ti-12).

Parte das regras de `qualidade.regras_do_contrato`, a única lista de regras, e traduz cada uma pela métrica
(não pelo nome) para uma expressão do Snowflake. A mesma expressão alimenta o check `failed_rows` do Soda e o
`INSERT` da quarentena, então medir e quarentenar não divergem. A faixa de linhas (`rowCount`) vira check de
aviso. O esquema diz a camada, e o nome leva o prefixo da source, menos o do sintético. Sem E/S.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

import yaml

from zelo_pipeline.domain import contrato, mascaramento
from zelo_pipeline.domain.qualidade import (
    METRICA_CHAVE_DUPLICADA,
    METRICA_CPF_AUSENTE,
    METRICA_CPF_MALFORMADO,
    METRICA_VALOR_INVALIDO,
    Regra,
    avisos_de_lote,
    regras_do_contrato,
)

COLUNA_PARTICAO = "data_particao"
ESQUEMA_BRUTA = "BRUTA"
ESQUEMA_REJEITADOS = "REJEITADOS"
ESQUEMA_EXTERNAS = "TRATADA"
ESQUEMA_QUARENTENA = "QUARENTENA"
# Uma linha por source, tabela e partição que a qualidade mediu, gravada com a quarentena.
RELACAO_MEDICOES = "MEDICOES"

# Regra que o Soda não mede: o CPF malformado nunca chega à bruta, vai direto para `rejeitados/`.
REGRA_DOS_REJEITADOS = "cpf_formato_valido"

# Prefixo de cada source nos nomes das relações; o sintético da etapa 0 não tem. A source fora do mapa usa o nome.
PREFIXO_POR_SOURCE = {"zelo_sintetico": ""}

_IDENTIFICADOR = re.compile(r"^[a-z_][a-z0-9_]*$")
_PREFIXO = re.compile(r"^([A-Z][A-Z0-9_]*_)?$")


@dataclass(frozen=True)
class RegraSql:
    """Regra traduzida: `expressao` é verdadeira na linha reprovada, lida da relação da bruta."""

    nome: str
    versao: int
    tabela: str
    expressao: str


def prefixo_da_source(odcs: dict[str, Any]) -> str:
    """Devolve o prefixo dos nomes das relações da source (`SOURCE1_`), ou vazio para o sintético."""
    nome = contrato.source(odcs)
    if nome in PREFIXO_POR_SOURCE:
        return PREFIXO_POR_SOURCE[nome]
    return f"{identificador(nome).upper()}_"


def _prefixado(base: str, tabela: str, prefixo: str) -> str:
    if not _PREFIXO.match(prefixo):
        raise ValueError(f"prefixo fora do padrão: {prefixo!r}")
    return f"{base}{prefixo}{identificador(tabela).upper()}"


def relacao(tabela: str, prefixo: str = "") -> str:
    """Devolve o nome da relação sem esquema, o mesmo em todas as camadas."""
    return _prefixado("", tabela, prefixo)


def qualificada(banco: str, esquema: str, tabela: str, prefixo: str = "") -> str:
    """Devolve `banco.esquema.nome` da relação; o esquema é o que diz a camada."""
    return f"{banco}.{esquema}.{relacao(tabela, prefixo)}"


def relacao_bruta(tabela: str, prefixo: str = "") -> str:
    """Devolve o nome da tabela externa sobre a camada bruta, sem esquema."""
    return _prefixado("BRUTA_", tabela, prefixo)


def relacao_rejeitados(tabela: str, prefixo: str = "") -> str:
    """Devolve o nome da tabela externa sobre `rejeitados/`, sem esquema."""
    return _prefixado("REJEITADOS_", tabela, prefixo)


def relacao_quarentena(tabela: str, prefixo: str = "") -> str:
    """Devolve o nome da tabela da quarentena, sem esquema."""
    return _prefixado("", tabela, prefixo)


def identificador(nome: str) -> str:
    """Devolve o nome se ele tem o formato do contrato, ou levanta ValueError."""
    # Nome de tabela e coluna entra em SQL por texto: só o formato do contrato passa.
    if not _IDENTIFICADOR.match(nome):
        raise ValueError(f"identificador fora do padrão do contrato: {nome!r}")
    return nome


def _literal(valor: str) -> str:
    # No Snowflake a barra invertida também escapa dentro do literal.
    return "'" + valor.replace("\\", "\\\\").replace("'", "''") + "'"


def _valor_sql(valor: Any) -> str:
    """Escreve um valor do contrato como literal do Snowflake: texto escapado ou número finito."""
    if isinstance(valor, str):
        return _literal(valor)
    if isinstance(valor, bool) or not isinstance(valor, int | float) or not math.isfinite(valor):
        raise ValueError("valor fora do formato do contrato: só texto ou número finito")
    return repr(valor)


def _valor_invalido(regra: Regra) -> str:
    """Traduz `invalidValues`: um termo por argumento declarado, ligados por OR."""
    coluna = identificador(regra.coluna or "")
    args = regra.argumentos
    termos = []
    if "validValues" in args:
        if not args["validValues"]:
            raise ValueError(f"regra {regra.nome}: validValues vazio")
        termos.append(f"{coluna} NOT IN ({', '.join(_valor_sql(v) for v in args['validValues'])})")
    if "pattern" in args:
        termos.append(f"NOT REGEXP_LIKE({coluna}, {_literal(args['pattern'])})")
    for argumento, operador in (
        ("minimum", "<"),
        ("exclusiveMinimum", "<="),
        ("maximum", ">"),
        ("exclusiveMaximum", ">="),
    ):
        if argumento in args:
            termos.append(f"{coluna} {operador} {_valor_sql(args[argumento])}")
    if not termos:
        raise ValueError(f"regra {regra.nome} sem tradução para o Snowflake")
    return termos[0] if len(termos) == 1 else " OR ".join(f"({t})" for t in termos)


def _expressao(odcs: dict[str, Any], regra: Regra, relacao: str, data: date) -> str:
    """Traduz a métrica da regra para a expressão do Snowflake. Métrica sem tradução aborta."""
    if regra.metrica == METRICA_VALOR_INVALIDO:
        return _valor_invalido(regra)
    if regra.metrica == METRICA_CHAVE_DUPLICADA:
        return _chave_conflitante(odcs, regra.tabela, regra.argumentos["properties"], relacao, data)
    if regra.metrica == METRICA_CPF_AUSENTE:
        return f"cpf_motivo = {_literal(mascaramento.MOTIVO_AUSENTE)}"
    if regra.metrica == METRICA_CPF_MALFORMADO:
        return f"cpf_motivo = {_literal(mascaramento.MOTIVO_MALFORMADO)}"
    raise ValueError(f"regra {regra.nome} sem tradução para o Snowflake")


def _chave_conflitante(odcs: dict[str, Any], tabela: str, colunas: list[str], relacao: str, data: date) -> str:
    """Chave que aparece com conteúdo diferente: a duplicata exata não conta (ela se deduplica)."""
    chave = ", ".join(identificador(c) for c in colunas)
    todas = ", ".join(identificador(c) for c in mascaramento.colunas_publicadas(odcs, tabela))
    return (
        f"({chave}) IN (SELECT {chave} FROM {relacao} WHERE {COLUNA_PARTICAO} = {_literal(data.isoformat())} "
        f"GROUP BY {chave} HAVING COUNT(DISTINCT HASH({todas})) > 1)"
    )


def regras_sql(odcs: dict[str, Any], tabela: str, relacao: str, data: date) -> list[RegraSql]:
    """Traduz as regras da tabela, na ordem de `regras_do_contrato`, para a relação e a data dadas."""
    return [
        RegraSql(r.nome, r.versao, tabela, _expressao(odcs, r, relacao, data))
        for r in regras_do_contrato(odcs)
        if r.tabela == tabela
    ]


def regras_medidas(regras: list[RegraSql]) -> list[RegraSql]:
    """Separa as regras que o Soda mede na bruta, sem a que só vale para os rejeitados."""
    return [r for r in regras if r.nome != REGRA_DOS_REJEITADOS]


def contrato_soda(odcs: dict[str, Any], tabela: str, regras: list[RegraSql], dataset: str, data: date) -> str:
    """Gera o contrato YAML do Soda para uma tabela: um `failed_rows` por regra e um `row_count` de aviso por faixa.

    Tudo vale para a partição da data. A faixa de linhas só avisa (`level: warn`): sem quarentena nem aborto.
    """
    faixas = [
        {
            "row_count": {
                "name": a.nome,
                "qualifier": a.nome,
                "threshold": {
                    "must_be_between": {"greater_than": a.minimo, "less_than": a.maximo},
                    "level": "warn",
                },
            }
        }
        for a in avisos_de_lote(odcs)
        if a.tabela == tabela
    ]
    corpo = {
        "dataset": dataset,
        "filter": f"{COLUNA_PARTICAO} = {_literal(data.isoformat())}",
        # O Soda exige o bloco `columns`; os tipos ficam com o contrato do dbt e a validação de borda.
        "columns": [{"name": c} for c in mascaramento.colunas_publicadas(odcs, tabela)],
        "checks": [
            {"failed_rows": {"name": r.nome, "qualifier": r.nome, "expression": r.expressao}}
            for r in regras_medidas(regras)
        ]
        + faixas,
    }
    return yaml.safe_dump(corpo, sort_keys=False, allow_unicode=True)

"""Adaptadores do Snowflake para o mês fechado (ADR 0011, ti-33): cópia, soma de hash e eliminação do HMAC.

Cada classe usa a sua conexão e o seu papel: `_MES_FECHADO` copia, `_ELIMINA_HMAC` zera o HMAC.
O mês é filtrado por `data_particao`, que as três origens têm. O `_MES_FECHADO` lê a quarentena só pelas
visões `MES_FECHADO_<TABELA>`, que não têm a coluna do HMAC: o privilégio, e não a ordem da DAG, o protege.
"""

from __future__ import annotations

import logging
import re
from datetime import date
from typing import Any

from zelo_pipeline.adapters import checks_soda
from zelo_pipeline.adapters.checks_soda import (
    COLUNA_PARTICAO,
    ESQUEMA_QUARENTENA,
    identificador,
    prefixo_da_source,
    qualificada,
)
from zelo_pipeline.domain import contrato
from zelo_pipeline.domain.mes_fechado import COLUNAS_FORA_DO_IGUAL
from zelo_pipeline.ports.mes_fechado import ArquivoDescarregado, EliminadorDeHmac, OrigemDoMesFechado, Periodo

log = logging.getLogger("mes_fechado_snowflake")

STAGE = "MES_FECHADO.STAGE_COPIA"
MART = ("mart_n0_contratos", "MART_N0.MART_N0_CONTRATOS")
PAR = ("int_contrato_parcelas", "INT.INT_CONTRATO_PARCELAS")
COLUNA_HMAC = "cpf_hmac"

# Os 16 primeiros caracteres hexadecimais do SHA2 (64 bits), lidos como inteiro sem sinal.
_HASH_DE_64_BITS = "TO_NUMBER(SUBSTR(SHA2(TO_JSON({objeto}), 256), 1, 16), 'XXXXXXXXXXXXXXXX', 38, 0)"
_COLUNA = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def relacao_mes_fechado(tabela: str) -> str:
    """Devolve o nome da visão da quarentena sem o HMAC que o mês fechado lê, sem esquema."""
    return f"MES_FECHADO_{checks_soda.relacao(tabela)}"


_PREFIXO = re.compile(r"^[a-z0-9_=/-]+/$")


def _filtro(periodo: Periodo) -> str:
    return f"{COLUNA_PARTICAO} >= '{periodo.inicio.isoformat()}' AND {COLUNA_PARTICAO} < '{periodo.fim.isoformat()}'"


def sql_soma_de_hash(relacao: str, periodo: Periodo, fora_do_igual: tuple[str, ...] = COLUNAS_FORA_DO_IGUAL) -> str:
    """Monta o SQL da soma de hash: o SHA2 de cada linha serializada, 64 bits somados em `NUMBER`.

    A soma não depende da ordem das linhas. A linha vira um objeto com todas as colunas da relação,
    menos as fora do critério de igual, cujos nomes vão em maiúsculas porque o Snowflake guarda assim o
    identificador sem aspas e `OBJECT_DELETE` distingue a caixa. A serialização estável de `OBJECT_CONSTRUCT(*)`
    e a conversão hexadecimal são hipóteses que o teste 6 do roteiro de consistência confirma.
    """
    if not all(_COLUNA.fullmatch(c) for c in fora_do_igual):
        raise ValueError("coluna fora do critério de igual fora do formato")
    objeto = "OBJECT_CONSTRUCT(*)"
    if fora_do_igual:
        objeto = f"OBJECT_DELETE({objeto}, {', '.join(repr(c.upper()) for c in fora_do_igual)})"
    return f"SELECT COALESCE(SUM({_HASH_DE_64_BITS.format(objeto=objeto)}), 0) FROM {relacao} WHERE {_filtro(periodo)}"


def _executar(conexao: Any, sql: str) -> tuple[list[Any], int]:
    """Executa um comando e devolve as linhas do resultado e a contagem de linhas afetadas."""
    cursor = conexao.cursor()
    try:
        cursor.execute(sql)
        linhas = cursor.fetchall() if cursor.description else []
        return linhas, int(cursor.rowcount or 0)
    finally:
        cursor.close()


class OrigemSnowflake(OrigemDoMesFechado):
    """Copia o mart, o par e a quarentena do mês para o stage externo do bucket do mês fechado."""

    def __init__(self, conexao: Any, odcs: dict[str, Any], banco: str) -> None:
        self._conexao = conexao
        self._banco = banco
        # nível -> relação. A quarentena é lida pela visão sem o HMAC (módulo snowflake do Terraform).
        self._origens: dict[str, str] = {
            MART[0]: f"{banco}.{MART[1]}",
            PAR[0]: f"{banco}.{PAR[1]}",
        }
        for tabela in (t["name"] for t in odcs["schema"]):
            nome = relacao_mes_fechado(tabela)
            self._origens[f"quarentena_{identificador(tabela)}"] = f"{banco}.{ESQUEMA_QUARENTENA}.{nome}"

    def niveis(self) -> list[str]:
        """Lista os níveis na ordem da cópia."""
        return list(self._origens)

    def dias_cobertos(self, periodo: Periodo) -> int:
        """Conta as `data_particao` distintas do mart no mês."""
        sql = f"SELECT COUNT(DISTINCT {COLUNA_PARTICAO}) FROM {self._origens[MART[0]]} WHERE {_filtro(periodo)}"
        return int(_executar(self._conexao, sql)[0][0][0])

    def contar(self, nivel: str, periodo: Periodo) -> int:
        """Conta as linhas do nível no mês."""
        relacao = self._origens[nivel]
        linhas, _ = _executar(self._conexao, f"SELECT COUNT(*) FROM {relacao} WHERE {_filtro(periodo)}")
        return int(linhas[0][0])

    def soma_de_hash(self, nivel: str, periodo: Periodo) -> int:
        """Soma o hash de 64 bits das linhas do nível no mês, pela mesma relação que o `COPY INTO` lê."""
        linhas, _ = _executar(self._conexao, sql_soma_de_hash(self._origens[nivel], periodo))
        try:
            soma = int(linhas[0][0] or 0)
        except (TypeError, ValueError):
            # Sem o valor na mensagem: o resultado vem de uma linha do dado, que pode ser pessoal.
            raise ValueError(f"nível {nivel}: a soma de hash não veio como número") from None
        log.info("soma de hash nivel=%s soma=%d", nivel, soma)
        return soma

    def dias_com_particao(self, periodo: Periodo) -> list[date]:
        """Lista, em ordem, os dias do mês com `data_particao` no mart, no par ou na quarentena.

        A união cobre o dia em que tudo foi rejeitado (sem linha no mart, com linha na quarentena). Lê só
        relações que o papel já alcança: a `stg` traz campo pessoal e não entra.
        """
        consultas = [f"SELECT {COLUNA_PARTICAO} FROM {r} WHERE {_filtro(periodo)}" for r in self._origens.values()]
        sql = f"SELECT DISTINCT {COLUNA_PARTICAO} FROM ({' UNION ALL '.join(consultas)}) ORDER BY {COLUNA_PARTICAO}"
        linhas, _ = _executar(self._conexao, sql)
        return [linha[0] for linha in linhas]

    def descarregar(self, nivel: str, prefixo: str, periodo: Periodo) -> list[ArquivoDescarregado]:
        """Copia o nível do mês para o prefixo com `COPY INTO <location>` e devolve os arquivos."""
        if not _PREFIXO.match(prefixo):
            raise ValueError("prefixo fora do formato")
        relacao = self._origens[nivel]
        # Sem PARTITION BY (as colunas de partição ficam em logs internos que saem da região, ADR 0017).
        sql = (
            f"COPY INTO @{self._banco}.{STAGE}/{prefixo} "
            f"FROM (SELECT * FROM {relacao} WHERE {_filtro(periodo)}) "
            "FILE_FORMAT = (TYPE = PARQUET) HEADER = TRUE INCLUDE_QUERY_ID = TRUE DETAILED_OUTPUT = TRUE"
        )
        linhas, _ = _executar(self._conexao, sql)
        # DETAILED_OUTPUT: FILE_NAME, FILE_SIZE, ROW_COUNT. Sem linha, o unload não gerou arquivo.
        arquivos = [ArquivoDescarregado(str(nome), int(contagem)) for nome, _tamanho, contagem in linhas]
        log.info("copia nivel=%s arquivos=%d linhas=%d", nivel, len(arquivos), sum(a.linhas for a in arquivos))
        return arquivos


class EliminadorSnowflake(EliminadorDeHmac):
    """Zera o `cpf_hmac` da quarentena do mês. O UPDATE do Snowflake é por tabela, então o limite é este código."""

    def __init__(self, conexao: Any, odcs: dict[str, Any], banco: str) -> None:
        self._conexao = conexao
        prefixo = prefixo_da_source(odcs)
        self._relacoes = [
            qualificada(banco, ESQUEMA_QUARENTENA, t["name"], prefixo)
            for t in odcs["schema"]
            if contrato.colunas_pessoais(odcs, t["name"])
        ]

    def restantes(self, periodo: Periodo) -> int:
        """Conta os registros do mês que ainda têm HMAC."""
        total = 0
        for relacao in self._relacoes:
            sql = f"SELECT COUNT(*) FROM {relacao} WHERE {COLUNA_HMAC} IS NOT NULL AND {_filtro(periodo)}"
            total += int(_executar(self._conexao, sql)[0][0][0])
        return total

    def eliminar(self, periodo: Periodo) -> int:
        """Zera o HMAC dos registros do mês que ainda o têm, numa transação, e devolve quantos mudaram."""
        mudaram = 0
        _executar(self._conexao, "BEGIN")
        try:
            for relacao in self._relacoes:
                sql = (
                    f"UPDATE {relacao} SET {COLUNA_HMAC} = NULL WHERE {COLUNA_HMAC} IS NOT NULL AND {_filtro(periodo)}"
                )
                mudaram += _executar(self._conexao, sql)[1]
            _executar(self._conexao, "COMMIT")
        except Exception:
            _executar(self._conexao, "ROLLBACK")
            raise
        log.info("hmac eliminado mes=%s registros=%d", periodo.mes, mudaram)
        return mudaram

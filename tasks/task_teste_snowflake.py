"""Tarefa de teste da T9: conecta ao Snowflake com o par de chaves do dbt e lê a versão.

A data de processamento entra por --data (AAAA-MM-DD), nunca do relógio, para que
reexecutar dê o mesmo resultado (guidelines, regra 1). A consulta é só
SELECT CURRENT_VERSION(): não lê dado de negócio e não escreve nada (ti-25 e
ti-26 foram rodados pelo desenvolvedor, fora desta tarefa).

Variáveis de ambiente (o ECS injeta as duas últimas pelo bloco `secrets`, a partir
do segredo <ambiente>-dbt-chave, com `arn:chave-json::`):
  SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_WAREHOUSE, SNOWFLAKE_ROLE,
  DBT_CHAVE_PEM (PKCS#8 cifrada) e DBT_CHAVE_PASSPHRASE.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Callable, Mapping
from datetime import date
from typing import Any, Protocol

from cryptography.hazmat.primitives import serialization

log = logging.getLogger("task_teste_snowflake")

VARIAVEIS = (
    "SNOWFLAKE_ACCOUNT",
    "SNOWFLAKE_USER",
    "SNOWFLAKE_WAREHOUSE",
    "SNOWFLAKE_ROLE",
    "DBT_CHAVE_PEM",
    "DBT_CHAVE_PASSPHRASE",
)


class Cursor(Protocol):
    """O que a consulta usa do cursor do conector."""

    def execute(self, sql: str) -> object:
        """Executa a consulta."""
        ...

    def fetchone(self) -> tuple[str, ...]:
        """Devolve a próxima linha do resultado."""
        ...

    def close(self) -> None:
        """Fecha o recurso."""
        ...


class Conexao(Protocol):
    """O que a tarefa usa da conexão: só o suficiente para os testes trocarem o conector."""

    def cursor(self) -> Cursor:
        """Abre um cursor."""
        ...

    def close(self) -> None:
        """Fecha o recurso."""
        ...


def ler_data(texto: str) -> date:
    """Converte AAAA-MM-DD na data de processamento, ou levanta ValueError."""
    return date.fromisoformat(texto)


def chave_privada_der(pem: str, passphrase: str) -> bytes:
    """Decifra a chave PKCS#8 e a devolve em DER, o formato que o conector pede."""
    chave = serialization.load_pem_private_key(pem.encode(), password=passphrase.encode())
    return chave.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )


def parametros_conexao(ambiente: Mapping[str, str]) -> dict[str, Any]:
    """Monta os parâmetros do conector. Lógica pura: nada de rede nem de arquivo."""
    faltando = [nome for nome in VARIAVEIS if not ambiente.get(nome)]
    if faltando:
        # Só os nomes das variáveis, nunca os valores.
        raise ValueError(f"Variáveis ausentes: {', '.join(faltando)}")
    return {
        "account": ambiente["SNOWFLAKE_ACCOUNT"],
        "user": ambiente["SNOWFLAKE_USER"],
        "warehouse": ambiente["SNOWFLAKE_WAREHOUSE"],
        "role": ambiente["SNOWFLAKE_ROLE"],
        "private_key": chave_privada_der(ambiente["DBT_CHAVE_PEM"], ambiente["DBT_CHAVE_PASSPHRASE"]),
    }


def consultar_versao(conexao: Conexao) -> str:
    """Lê a versão do Snowflake. Borda de leitura, separada da regra."""
    cursor = conexao.cursor()
    try:
        cursor.execute("SELECT CURRENT_VERSION()")
        return cursor.fetchone()[0]
    finally:
        cursor.close()


def executar(data_processamento: date, ambiente: Mapping[str, str], conectar: Callable[..., Conexao]) -> str:
    """Conecta, lê a versão e registra a data. `conectar` entra por parâmetro, para o teste."""
    conexao = conectar(**parametros_conexao(ambiente))
    try:
        versao = consultar_versao(conexao)
    finally:
        conexao.close()
    log.info("Snowflake respondeu, data de processamento %s, versão %s", data_processamento, versao)
    return versao


def main(argv: list[str] | None = None) -> int:
    """Roda o teste contra o Snowflake e devolve o código de saída."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("--data", required=True, type=ler_data, help="data de processamento, AAAA-MM-DD")
    args = analisador.parse_args(argv)

    import snowflake.connector

    executar(args.data, os.environ, snowflake.connector.connect)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Tarefa do fechamento da T5: elimina o HMAC da quarentena do mês, antes da cópia (security design, seção 4.4).

Liga porta e adaptador (ADR 0019) e não decide regra. Roda com o papel `_ELIMINA_HMAC`, o único com
`UPDATE` na quarentena. O mês é o de --data, que é parâmetro (guidelines, regra 1); reexecutar não
muda nada, porque o que já está nulo não casa com o filtro.

Variáveis de ambiente (o ECS injeta as duas últimas pelo bloco `secrets`):
  SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_WAREHOUSE, SNOWFLAKE_ROLE, SNOWFLAKE_DATABASE,
  ELIMINA_HMAC_CHAVE_PEM (PKCS#8 cifrada) e ELIMINA_HMAC_CHAVE_PASSPHRASE.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import Any

from cryptography.hazmat.primitives import serialization

from zelo_pipeline.adapters.mes_fechado_snowflake import EliminadorSnowflake
from zelo_pipeline.domain import contrato, mes_fechado
from zelo_pipeline.ports.mes_fechado import EliminadorDeHmac

VARIAVEIS = (
    "SNOWFLAKE_ACCOUNT",
    "SNOWFLAKE_USER",
    "SNOWFLAKE_WAREHOUSE",
    "SNOWFLAKE_ROLE",
    "SNOWFLAKE_DATABASE",
    "ELIMINA_HMAC_CHAVE_PEM",
    "ELIMINA_HMAC_CHAVE_PASSPHRASE",
)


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


def executar(data_processamento: date, eliminador: EliminadorDeHmac, hoje: date) -> int:
    """Elimina o HMAC da quarentena do mês de `data_processamento` e devolve quantos registros mudaram.

    Raises:
        MesNaoTerminado: se o mês não acabou. A eliminação é do mês inteiro e irreversível,
            então a guarda vem antes dela.
        HmacNaoEliminado: se sobrar HMAC no mês depois da eliminação.
    """
    mes_fechado.exigir_mes_terminado(data_processamento, hoje)
    periodo = mes_fechado.periodo_do_mes(data_processamento)
    mudaram = eliminador.eliminar(periodo)
    # A cópia lê a quarentena por visão sem o HMAC, então a conferência é daqui, que tem o `SELECT`.
    mes_fechado.exigir_hmac_eliminado(eliminador.restantes(periodo))
    return mudaram


def montar_borda(ambiente: Mapping[str, str], odcs: dict[str, Any]) -> tuple[EliminadorDeHmac, Any]:
    """Cria o eliminador sobre o Snowflake e devolve também a conexão, para fechar no fim.

    Só os nomes das variáveis ausentes vão na mensagem, nunca os valores.
    """
    if faltando := [nome for nome in VARIAVEIS if not ambiente.get(nome)]:
        raise ValueError(f"Variáveis ausentes: {', '.join(faltando)}")

    import snowflake.connector

    conexao = snowflake.connector.connect(
        account=ambiente["SNOWFLAKE_ACCOUNT"],
        user=ambiente["SNOWFLAKE_USER"],
        warehouse=ambiente["SNOWFLAKE_WAREHOUSE"],
        role=ambiente["SNOWFLAKE_ROLE"],
        database=ambiente["SNOWFLAKE_DATABASE"],
        private_key=chave_privada_der(ambiente["ELIMINA_HMAC_CHAVE_PEM"], ambiente["ELIMINA_HMAC_CHAVE_PASSPHRASE"]),
    )
    return EliminadorSnowflake(conexao, odcs, ambiente["SNOWFLAKE_DATABASE"]), conexao


def main(argv: list[str] | None = None) -> int:
    """Lê a data, monta a borda a partir do ambiente e executa a tarefa."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("--data", required=True, type=ler_data, help="data de processamento, AAAA-MM-DD")
    args = analisador.parse_args(argv)

    odcs = contrato.carregar_contrato(contrato.CAMINHO_PADRAO)
    eliminador, conexao = montar_borda(os.environ, odcs)
    try:
        executar(args.data, eliminador, datetime.now(UTC).date())
    finally:
        conexao.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

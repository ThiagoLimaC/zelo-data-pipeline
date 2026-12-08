"""Tarefa de qualidade da T5: mede a bruta com o Soda e leva os reprovados e os rejeitados à quarentena.

Liga portas e adaptadores (ADR 0019) e não decide regra. A carga incremental publica os bons e o
dado fica provisório: aqui nada aborta por limite de rejeitados, que é só do fechamento mensal
(guidelines, seção 2.3). A data de processamento entra por --data.

Variáveis de ambiente (o ECS injeta as duas últimas pelo bloco `secrets`):
  SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_WAREHOUSE, SNOWFLAKE_ROLE, SNOWFLAKE_DATABASE,
  QUALIDADE_CHAVE_PEM (PKCS#8 cifrada) e QUALIDADE_CHAVE_PASSPHRASE.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Mapping
from datetime import date
from typing import Any

from cryptography.hazmat.primitives import serialization

from zelo_pipeline.adapters.medidor_soda import MedidorSoda, fonte_snowflake_yaml
from zelo_pipeline.adapters.quarentena_snowflake import QuarentenaSnowflake
from zelo_pipeline.domain import contrato
from zelo_pipeline.ports.medidor_de_qualidade import MedidorDeQualidade
from zelo_pipeline.ports.quarentena import Quarentena

log = logging.getLogger("task_qualidade")

VARIAVEIS = (
    "SNOWFLAKE_ACCOUNT",
    "SNOWFLAKE_USER",
    "SNOWFLAKE_WAREHOUSE",
    "SNOWFLAKE_ROLE",
    "SNOWFLAKE_DATABASE",
    "QUALIDADE_CHAVE_PEM",
    "QUALIDADE_CHAVE_PASSPHRASE",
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


def executar(
    data_processamento: date,
    odcs: dict[str, Any],
    medidor: MedidorDeQualidade,
    quarentena: Quarentena,
) -> dict[str, dict[str, int]]:
    """Mede cada tabela do contrato e devolve, por tabela, os registros que entraram na quarentena.

    O resultado tem uma chave por regra reprovada e a chave `rejeitados` para o CPF malformado.
    Reexecutar a data refaz a partição da quarentena, sem repetir nem deixar resto (regra 1).
    """
    resumo: dict[str, dict[str, int]] = {}
    for tabela in (t["name"] for t in odcs["schema"]):
        quarentena.atualizar_particao(tabela, data_processamento)
        reprovadas = [r.regra for r in medidor.medir(tabela, data_processamento) if r.reprovada]
        entraram = quarentena.substituir_particao(tabela, data_processamento, reprovadas)
        log.info(
            "qualidade tabela=%s data=%s regras_reprovadas=%d na_quarentena=%d",
            tabela,
            data_processamento,
            len(reprovadas),
            sum(entraram.values()),
        )
        resumo[tabela] = entraram
    return resumo


def montar_bordas(ambiente: Mapping[str, str], odcs: dict[str, Any]) -> tuple[MedidorDeQualidade, Quarentena, Any]:
    """Cria o medidor e a quarentena do Snowflake e devolve também a conexão, para fechar no fim.

    Só os nomes das variáveis ausentes vão na mensagem, nunca os valores.
    """
    if faltando := [nome for nome in VARIAVEIS if not ambiente.get(nome)]:
        raise ValueError(f"Variáveis ausentes: {', '.join(faltando)}")

    import snowflake.connector

    banco = ambiente["SNOWFLAKE_DATABASE"]
    conexao = snowflake.connector.connect(
        account=ambiente["SNOWFLAKE_ACCOUNT"],
        user=ambiente["SNOWFLAKE_USER"],
        warehouse=ambiente["SNOWFLAKE_WAREHOUSE"],
        role=ambiente["SNOWFLAKE_ROLE"],
        database=banco,
        private_key=chave_privada_der(ambiente["QUALIDADE_CHAVE_PEM"], ambiente["QUALIDADE_CHAVE_PASSPHRASE"]),
    )
    fonte = fonte_snowflake_yaml(
        ambiente["SNOWFLAKE_ACCOUNT"],
        ambiente["SNOWFLAKE_USER"],
        ambiente["QUALIDADE_CHAVE_PEM"],
        ambiente["QUALIDADE_CHAVE_PASSPHRASE"],
        banco,
        ambiente["SNOWFLAKE_WAREHOUSE"],
        ambiente["SNOWFLAKE_ROLE"],
    )
    return MedidorSoda(odcs, fonte, banco), QuarentenaSnowflake(conexao, odcs, banco), conexao


def main(argv: list[str] | None = None) -> int:
    """Lê a data, monta as bordas a partir do ambiente e executa a tarefa."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("--data", required=True, type=ler_data, help="data de processamento, AAAA-MM-DD")
    args = analisador.parse_args(argv)

    odcs = contrato.carregar_contrato(contrato.CAMINHO_PADRAO)
    medidor, quarentena, conexao = montar_bordas(os.environ, odcs)
    try:
        executar(args.data, odcs, medidor, quarentena)
    finally:
        conexao.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

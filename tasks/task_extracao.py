"""Tarefa de extração da T5: lê o lote, valida o contrato, mascara o CPF e grava a camada bruta.

Liga portas e adaptadores (ADR 0019) e não decide regra; a qualidade é do Soda, sobre a bruta.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Mapping
from datetime import date
from typing import Any

import polars as pl

from zelo_pipeline.adapters.extrator_dlt import GravadorDlt
from zelo_pipeline.adapters.gerador_sintetico import GeradorSintetico
from zelo_pipeline.adapters.mapa_s3 import MapaS3
from zelo_pipeline.domain import contrato, mascaramento
from zelo_pipeline.ports.gravador_de_particao import GravadorDeParticao
from zelo_pipeline.ports.leitor_de_lote import LeitorDeLote
from zelo_pipeline.ports.mapa_de_identificadores import MapaDeIdentificadores

log = logging.getLogger("task_extracao")

# O ECS injeta HMAC_CHAVE pelo bloco `secrets` (segredo hmac-chave, texto puro, sem quebra de
# linha final). O CPF malformado vai só para `rejeitados/`, com o HMAC: a bruta nunca os recebe.
VARIAVEIS = ("BUCKET_BRUTA", "BUCKET_REJEITADOS", "BUCKET_MAPA", "HMAC_CHAVE", "AWS_DEFAULT_REGION")
SEMENTE_PADRAO = 7
# O dlt sempre antepõe uma pasta de dataset; o nome neutro evita repetir o do bucket.
DATASET_DLT = "dlt"


def ler_data(texto: str) -> date:
    """Converte AAAA-MM-DD na data de processamento, ou levanta ValueError."""
    return date.fromisoformat(texto)


def separar(mascarado: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Divide o lote mascarado em (bruta, rejeitados). Lógica pura.

    O CPF malformado sai da bruta e vai, com o HMAC, para os rejeitados. O resto segue para a
    bruta sem o HMAC, e com `cpf_motivo` para o Soda reconhecer o CPF ausente.
    """
    if "cpf_motivo" not in mascarado.columns:
        return mascarado, mascarado.clear()
    malformado = pl.col("cpf_motivo") == mascaramento.MOTIVO_MALFORMADO
    bruta = mascarado.filter(~malformado.fill_null(False)).drop("cpf_hmac", strict=False)
    return bruta, mascarado.filter(malformado.fill_null(False))


def executar(
    data_processamento: date,
    leitor: LeitorDeLote,
    odcs: dict[str, Any],
    mapa: MapaDeIdentificadores,
    chave_hmac: bytes,
    bruta: GravadorDeParticao,
    rejeitados: GravadorDeParticao,
) -> dict[str, tuple[int, int]]:
    """Extrai as tabelas do contrato e devolve, por tabela, (registros na bruta, nos rejeitados).

    Valida e mascara todas as tabelas antes de gravar qualquer uma, para a violação de contrato
    abortar o lote inteiro sem deixar um lado do par gravado. A partição da bruta é escrita mesmo
    vazia, porque o fechamento precisa do lote da data sem movimento.
    """
    tabelas = [t["name"] for t in odcs["schema"]]
    # Contrato de todas as tabelas antes de mascarar: lote abortado não deixa CPF novo no mapa.
    validados = {t: contrato.validar_lote(leitor.ler(t, data_processamento), odcs, t) for t in tabelas}
    preparadas = {t: separar(mascaramento.mascarar(validados[t], odcs, t, mapa, chave_hmac)) for t in tabelas}

    for tabela, (para_bruta, para_rejeitados) in preparadas.items():
        if not validados[tabela].height:
            log.warning("source sem linhas tabela=%s data=%s", tabela, data_processamento)
        bruta.gravar(tabela, data_processamento, para_bruta)
        if para_rejeitados.height:
            rejeitados.gravar(tabela, data_processamento, para_rejeitados)
        log.info(
            "extração tabela=%s data=%s bruta=%d rejeitados=%d",
            tabela,
            data_processamento,
            para_bruta.height,
            para_rejeitados.height,
        )
    return {t: (b.height, r.height) for t, (b, r) in preparadas.items()}


def montar_bordas(
    ambiente: Mapping[str, str], dataset: str = DATASET_DLT
) -> tuple[MapaDeIdentificadores, GravadorDeParticao, GravadorDeParticao]:
    """Cria os adaptadores de nuvem a partir do ambiente. Só os nomes das variáveis vão na mensagem.

    `dataset` é a pasta que o dlt cria antes da tabela, na bruta e nos rejeitados.
    """
    faltando = [nome for nome in VARIAVEIS if not ambiente.get(nome)]
    if faltando:
        raise ValueError(f"Variáveis ausentes: {', '.join(faltando)}")

    import boto3
    from botocore.config import Config

    # Uma só camada de retry, a do cliente, com espera exponencial e jitter (regra 13): 3 tentativas totais.
    cliente = boto3.client("s3", config=Config(retries={"mode": "standard", "total_max_attempts": 3}))
    return (
        MapaS3(cliente, ambiente["BUCKET_MAPA"]),
        GravadorDlt(f"s3://{ambiente['BUCKET_BRUTA']}", dataset=dataset),
        GravadorDlt(f"s3://{ambiente['BUCKET_REJEITADOS']}", dataset=dataset),
    )


def main(argv: list[str] | None = None) -> int:
    """Lê os argumentos, monta as bordas a partir do ambiente e executa a extração."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("--data", required=True, type=ler_data, help="data de processamento, AAAA-MM-DD")
    analisador.add_argument("--semente", type=int, default=SEMENTE_PADRAO, help="semente do gerador sintético")
    args = analisador.parse_args(argv)

    mapa, bruta, rejeitados = montar_bordas(os.environ)
    executar(
        args.data,
        GeradorSintetico(args.semente),
        contrato.carregar_contrato(contrato.CAMINHO_PADRAO),
        mapa,
        os.environ["HMAC_CHAVE"].encode(),
        bruta,
        rejeitados,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

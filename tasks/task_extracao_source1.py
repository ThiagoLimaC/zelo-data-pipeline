"""Tarefa de extração da source 1: lê a réplica Postgres, passa o lote pela borda e grava a bruta e os rejeitados.

Liga o leitor ADBC, a borda e o gravador dlt e não decide regra: a violação de contrato em qualquer das três tabelas
aborta o lote antes de gravar. A data de processamento entra por --data. Falha devolve código diferente de zero.
"""

from __future__ import annotations

import argparse
import logging
import os
import resource
import sys
from collections.abc import Mapping
from datetime import date
from typing import Any

import polars as pl
from task_extracao import VARIAVEIS, ler_data, montar_bordas, separar

from zelo_pipeline.adapters.gerador_source1 import BANCO_DA_TABELA
from zelo_pipeline.adapters.leitor_source1_adbc import ErroDeLeitura, LeitorSource1Adbc, uri_do_banco
from zelo_pipeline.adapters.semeador_postgres import ErroDeSemeio, nome_do_leitor
from zelo_pipeline.domain import borda, contrato
from zelo_pipeline.ports.gravador_de_particao import GravadorDeParticao
from zelo_pipeline.ports.leitor_de_lote import LeitorDeLote
from zelo_pipeline.ports.mapa_de_identificadores import MapaDeIdentificadores

log = logging.getLogger("task_extracao_source1")

# Variáveis de ambiente (o ECS injeta HMAC_CHAVE e SOURCE1_LEITOR_SENHA pelo bloco `secrets`): BUCKET_BRUTA,
# BUCKET_REJEITADOS, BUCKET_MAPA, HMAC_CHAVE, AWS_DEFAULT_REGION, SOURCE1_HOST, SOURCE1_AMBIENTE (`prod` ou
# `homologacao`, que dá o nome do leitor) e SOURCE1_LEITOR_SENHA; opcionais: SOURCE1_PORTA (5432) e SOURCE1_SSLMODE
# (require). Nenhum valor de campo, de senha ou de chave vai ao log.

VARIAVEIS_SOURCE1 = ("SOURCE1_HOST", "SOURCE1_AMBIENTE", "SOURCE1_LEITOR_SENHA")
# A pasta que o dlt cria antes da tabela: a camada fica em `source1/<tabela>/data=AAAA-MM-DD/lote.parquet`.
DATASET = "source1"
CONTRATO = contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml")


class ErroDeConfiguracao(RuntimeError):
    """Variável de ambiente ausente ou inválida; a mensagem só traz nomes de variável, nunca valores."""


def conferir_ambiente(ambiente: Mapping[str, str]) -> None:
    """Confere as variáveis da tarefa antes de abrir qualquer conexão."""
    if faltando := [nome for nome in (*VARIAVEIS, *VARIAVEIS_SOURCE1) if not ambiente.get(nome)]:
        raise ErroDeConfiguracao(f"Variáveis ausentes: {', '.join(faltando)}")
    if not ambiente.get("SOURCE1_PORTA", "5432").isdigit():
        raise ErroDeConfiguracao("SOURCE1_PORTA inválida")


def uris_da_source(ambiente: Mapping[str, str]) -> dict[str, str]:
    """Monta o URI de cada banco da source 1 com o leitor do ambiente. Os URIs levam a senha: só em memória."""
    usuario = nome_do_leitor(ambiente["SOURCE1_AMBIENTE"])
    return {
        banco: uri_do_banco(
            ambiente["SOURCE1_HOST"],
            int(ambiente.get("SOURCE1_PORTA", "5432")),
            banco,
            usuario,
            ambiente["SOURCE1_LEITOR_SENHA"],
            ambiente.get("SOURCE1_SSLMODE", "require"),
        )
        for banco in sorted(set(BANCO_DA_TABELA.values()))
    }


def ler_lotes(leitor: LeitorDeLote, odcs: dict[str, Any], data: date) -> dict[str, pl.DataFrame]:
    """Lê o lote de cada tabela do contrato, na ordem dele."""
    return {t["name"]: leitor.ler(t["name"], data) for t in odcs["schema"]}


def executar(
    data: date,
    lotes: Mapping[str, pl.DataFrame],
    odcs: dict[str, Any],
    mapa: MapaDeIdentificadores,
    chave_hmac: bytes,
    bruta: GravadorDeParticao,
    rejeitados: GravadorDeParticao,
) -> dict[str, tuple[int, int]]:
    """Passa os lotes pela borda e devolve, por tabela, (registros na bruta, nos rejeitados).

    Valida e mascara todas as tabelas antes de gravar qualquer uma, para a violação de contrato abortar o lote
    inteiro sem deixar uma tabela do par gravada. A partição da bruta é escrita mesmo vazia: a data sem movimento
    precisa ter lote para o fechamento, e a releitura sem registro substitui o anterior. A dos rejeitados só é
    escrita quando há registro, por isso a das tabelas com dado pessoal é limpa antes: sem isso, o CPF corrigido
    na source seguiria contando no limite pelo arquivo da execução anterior.
    """
    # As tabelas sem dado pessoal vão primeiro: a violação de contrato nelas aborta antes de o mapa receber um CPF.
    ordem = sorted(lotes, key=lambda tabela: bool(contrato.colunas_pessoais(odcs, tabela)))
    preparadas = {
        tabela: separar(borda.aplicar_borda(lotes[tabela], odcs, tabela, BANCO_DA_TABELA[tabela], mapa, chave_hmac))
        for tabela in ordem
    }

    for tabela in lotes:
        para_bruta, para_rejeitados = preparadas[tabela]
        if contrato.colunas_pessoais(odcs, tabela):
            rejeitados.limpar_particao(tabela, data)
        if not lotes[tabela].height:
            log.warning("source sem linhas tabela=%s data=%s", tabela, data)
        bruta.gravar(tabela, data, para_bruta)
        if para_rejeitados.height:
            rejeitados.gravar(tabela, data, para_rejeitados)
        log.info(
            "extração tabela=%s data=%s bruta=%d rejeitados=%d", tabela, data, para_bruta.height, para_rejeitados.height
        )
    return {tabela: (b.height, r.height) for tabela, (b, r) in preparadas.items()}


def pico_de_memoria_mb() -> int:
    """Devolve o pico de memória residente do processo, em MB (no Linux o `ru_maxrss` vem em KB)."""
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024


def main(argv: list[str] | None = None, ambiente: Mapping[str, str] | None = None) -> int:
    """Lê a data, extrai a source 1 e devolve 0 no sucesso e 1 na falha."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("--data", required=True, type=ler_data, help="data de processamento, AAAA-MM-DD")
    args = analisador.parse_args(argv)
    ambiente = os.environ if ambiente is None else ambiente

    try:
        conferir_ambiente(ambiente)
        odcs = contrato.carregar_contrato(CONTRATO)
        mapa, bruta, rejeitados = montar_bordas(ambiente, dataset=DATASET)
        # O leitor fecha antes da borda e da gravação: a transação não fica aberta enquanto o mapa e o S3 respondem.
        with LeitorSource1Adbc(uris_da_source(ambiente), odcs) as leitor:
            lotes = ler_lotes(leitor, odcs, args.data)
        executar(args.data, lotes, odcs, mapa, ambiente["HMAC_CHAVE"].encode(), bruta, rejeitados)
    except (ErroDeConfiguracao, ErroDeSemeio, ErroDeLeitura, contrato.ContratoViolado) as erro:
        # Só estes erros têm mensagem controlada (nomes de variável, de tabela e de coluna, contagens).
        log.error("extração falhou: %s", erro)
        return 1
    except Exception as erro:
        # A mensagem do driver ou do Polars pode trazer valor de linha; só o tipo do erro vai ao log.
        log.error("extração falhou: %s", type(erro).__name__)
        return 1
    finally:
        log.info("pico de memória do processo: %d MB", pico_de_memoria_mb())
    return 0


if __name__ == "__main__":
    sys.exit(main())

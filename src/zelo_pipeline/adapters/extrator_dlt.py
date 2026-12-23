"""Adaptador da porta `GravadorDeParticao` com o dlt: grava o lote em Parquet, no S3 ou em pasta local.

O dlt só vê linha já mascarada (ADR 0006) e só grava a partição; contrato e mascaramento são do domínio.
A chave fica fixa por tabela e data, então gravar de novo a mesma data cai na mesma chave. Num bucket
versionado isso cria uma versão nova, e a anterior fica retida.
"""

from __future__ import annotations

import contextlib
import logging
import tempfile
from datetime import date

import dlt
import fsspec
import polars as pl
import s3fs
from dlt.destinations import filesystem

from zelo_pipeline.ports.gravador_de_particao import GravadorDeParticao

log = logging.getLogger("extrator_dlt")

# O dlt acrescenta a pasta do dataset antes da tabela e grava ali os arquivos de controle (`_dlt_*`
# e `init`). Eles não ficam sob o prefixo de nenhuma tabela.
LAYOUT = "{table_name}/data={data}/lote.{ext}"

# O botocore é a única camada de retry da escrita no S3 (regra 13): modo `standard`, com espera exponencial e
# jitter. `total_max_attempts` conta as tentativas totais, e vale mais que `AWS_MAX_ATTEMPTS` e `AWS_RETRY_MODE`.
TENTATIVAS_TOTAIS_BOTOCORE = 3


def _config_de_retry_do_botocore() -> dict[str, dict[str, object]]:
    """Devolve `config_kwargs` novo a cada chamada: o dlt mescla as credenciais no dicionário recebido."""
    return {"retries": {"mode": "standard", "total_max_attempts": TENTATIVAS_TOTAIS_BOTOCORE}}


def _deixar_so_o_botocore_repetir() -> None:
    """Zera as outras duas camadas de retry da escrita no S3, a do `s3fs` e a do job de carga do dlt.

    Sem isso, cada operação soma 5 (botocore legado) x 5 (`s3fs`) x 5 (job do dlt) chamadas, e `AccessDenied`
    é repetido pelo job. O `s3fs` só aceita `retries` como atributo de classe, e o limite do job é configuração
    global do dlt. As duas mudanças valem para o processo inteiro e são idempotentes.
    """
    s3fs.S3FileSystem.retries = 1
    # Com 1, o job levanta no primeiro retry em vez de repetir (o 0 significaria ilimitado).
    dlt.config["load.raise_on_max_retries"] = 1


class GravadorDlt(GravadorDeParticao):
    """Grava Parquet em `<bucket_url>/<dataset>/<tabela>/data=AAAA-MM-DD/lote.parquet`."""

    def __init__(self, bucket_url: str, dataset: str, pasta_de_estado: str | None = None) -> None:
        self._bucket_url = bucket_url
        self._dataset = dataset
        # O estado local do dlt (pacotes de carga) é temporário e não guarda dado do lote além da carga.
        self._pasta_de_estado = pasta_de_estado or tempfile.mkdtemp(prefix="dlt-")

    def gravar(self, tabela: str, data_processamento: date, lote: pl.DataFrame) -> None:
        """Grava o lote na partição da data, em um único arquivo Parquet.

        Repetir é do botocore, e só ele (ver `_deixar_so_o_botocore_repetir`, que muda o processo todo).
        """
        data = data_processamento.isoformat()
        destino = filesystem(
            bucket_url=self._bucket_url,
            layout=LAYOUT,
            extra_placeholders={"data": data},
            kwargs={"config_kwargs": _config_de_retry_do_botocore()},
        )
        _deixar_so_o_botocore_repetir()
        # Um pipeline por dataset, tabela e data: o estado do dlt não mistura partições.
        pipeline = dlt.pipeline(
            pipeline_name=f"{self._dataset}_{tabela}_{data}",
            pipelines_dir=self._pasta_de_estado,
            destination=destino,
            dataset_name=self._dataset,
        )
        # `append` com a chave fixa: não depende de apagar o que já existe (inviável sob Object Lock).
        pipeline.run(lote, table_name=tabela, write_disposition="append", loader_file_format="parquet")
        log.info(
            "partição gravada: dataset=%s tabela=%s data=%s registros=%d", self._dataset, tabela, data, lote.height
        )

    def limpar_particao(self, tabela: str, data_processamento: date) -> None:
        """Apaga o arquivo da partição. A chave é fixa, então é um só, e não é preciso listar o bucket."""
        sistema, raiz = fsspec.core.url_to_fs(self._bucket_url, config_kwargs=_config_de_retry_do_botocore())
        _deixar_so_o_botocore_repetir()
        chave = LAYOUT.format(table_name=tabela, data=data_processamento.isoformat(), ext="parquet")
        # No S3, apagar chave que não existe não é erro; na pasta local é.
        with contextlib.suppress(FileNotFoundError):
            sistema.rm_file(f"{raiz}/{self._dataset}/{chave}")
        log.info("partição limpa: dataset=%s tabela=%s data=%s", self._dataset, tabela, data_processamento)

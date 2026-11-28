"""Adaptador da porta `GravadorDeParticao` com o dlt: grava o lote em Parquet, no S3 ou em pasta local.

O dlt só vê linha já mascarada (ADR 0006) e só grava a partição; contrato e mascaramento são do domínio.
A chave fica fixa por tabela e data, então gravar de novo a mesma data cai na mesma chave. Num bucket
versionado isso cria uma versão nova, e a anterior fica retida.
"""

from __future__ import annotations

import logging
import tempfile
from datetime import date

import dlt
import polars as pl
from dlt.destinations import filesystem

from zelo_pipeline.ports.gravador_de_particao import GravadorDeParticao

log = logging.getLogger("extrator_dlt")

# O dlt acrescenta a pasta do dataset antes da tabela e grava ali os arquivos de controle (`_dlt_*`
# e `init`). Eles não ficam sob o prefixo de nenhuma tabela.
LAYOUT = "{table_name}/data={data}/lote.{ext}"


class GravadorDlt(GravadorDeParticao):
    """Grava Parquet em `<bucket_url>/<dataset>/<tabela>/data=AAAA-MM-DD/lote.parquet`."""

    def __init__(self, bucket_url: str, dataset: str, pasta_de_estado: str | None = None) -> None:
        self._bucket_url = bucket_url
        self._dataset = dataset
        # O estado local do dlt (pacotes de carga) é temporário e não guarda dado do lote além da carga.
        self._pasta_de_estado = pasta_de_estado or tempfile.mkdtemp(prefix="dlt-")

    def gravar(self, tabela: str, data_processamento: date, lote: pl.DataFrame) -> None:
        """Grava o lote na partição da data, em um único arquivo Parquet."""
        data = data_processamento.isoformat()
        destino = filesystem(
            bucket_url=self._bucket_url,
            layout=LAYOUT,
            extra_placeholders={"data": data},
        )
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

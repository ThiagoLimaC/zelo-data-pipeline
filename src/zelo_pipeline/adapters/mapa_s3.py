"""Adaptador S3 da porta `MapaDeIdentificadores`: o mapa é um Parquet num bucket próprio (security design, seção 4.1).

O bucket não tem Object Lock, porque eliminar um titular é reescrever o arquivo sem a linha. O mapa
inteiro é lido e regravado a cada chamada que cria um substituto, o que cabe no volume da v1. A
gravação é condicional (ETag lido, ou objeto ausente), então uma extração concorrente não perde
entradas: quem perde a corrida relê e refaz. Nada do que entra aqui vai para log ou exceção.
"""

from __future__ import annotations

import io
import logging
import secrets
from collections.abc import Callable, Iterable
from typing import Any

import polars as pl
from botocore.exceptions import ClientError

from zelo_pipeline.ports.mapa_de_identificadores import MapaDeIdentificadores

log = logging.getLogger("mapa_s3")

CHAVE_PADRAO = "mapa.parquet"
_ESQUEMA = {"cpf": pl.String, "id_substituto": pl.String}
TENTATIVAS = 5
_CONFLITO = {"PreconditionFailed", "ConditionalRequestConflict"}


class MapaS3(MapaDeIdentificadores):
    """Guarda o mapa CPF para identificador substituto em `s3://<bucket>/<chave>`.

    `cliente` é um cliente `boto3` de S3. A repetição de chamada é a do próprio cliente (uma só
    camada, regra 13), e ler e gravar o objeto inteiro é idempotente.
    """

    def __init__(
        self,
        cliente: Any,
        bucket: str,
        chave: str = CHAVE_PADRAO,
        gerar_id: Callable[[], str] | None = None,
    ) -> None:
        self._cliente = cliente
        self._bucket = bucket
        self._chave = chave
        self._gerar_id = gerar_id or (lambda: secrets.token_hex(16))

    def _ler(self) -> tuple[dict[str, str], str | None]:
        """Devolve o mapa e o ETag lido (None se o objeto ainda não existe)."""
        try:
            resposta = self._cliente.get_object(Bucket=self._bucket, Key=self._chave)
        except ClientError as erro:
            if erro.response.get("Error", {}).get("Code") == "NoSuchKey":
                return {}, None
            raise
        tabela = pl.read_parquet(io.BytesIO(resposta["Body"].read()))
        return dict(zip(tabela["cpf"], tabela["id_substituto"])), resposta["ETag"]

    def _gravar(self, mapa: dict[str, str], etag: str | None) -> None:
        tabela = pl.DataFrame({"cpf": list(mapa), "id_substituto": list(mapa.values())}, schema=_ESQUEMA)
        corpo = io.BytesIO()
        tabela.write_parquet(corpo)
        condicao = {"IfMatch": etag} if etag else {"IfNoneMatch": "*"}
        self._cliente.put_object(Bucket=self._bucket, Key=self._chave, Body=corpo.getvalue(), **condicao)

    def resolver(self, cpfs: Iterable[str]) -> dict[str, str]:
        """Devolve o substituto de cada CPF, gerando um aleatório para o que ainda não tem."""
        cpfs = list(cpfs)
        for _ in range(TENTATIVAS):
            mapa, etag = self._ler()
            novos = self._acrescentar(mapa, cpfs)
            try:
                if novos:
                    self._gravar(mapa, etag)
            except ClientError as erro:
                if erro.response.get("Error", {}).get("Code") in _CONFLITO:
                    continue  # outra extração gravou entre a leitura e a escrita: relê e refaz
                raise
            log.info("mapa de identificadores: %d consultados, %d criados", len(cpfs), novos)
            return {cpf: mapa[cpf] for cpf in cpfs}
        raise RuntimeError(f"o mapa de identificadores seguiu em conflito após {TENTATIVAS} tentativas")

    def _acrescentar(self, mapa: dict[str, str], cpfs: list[str]) -> int:
        usados = set(mapa.values())
        novos = 0
        for cpf in cpfs:
            if cpf not in mapa:
                novo = self._gerar_id()
                if novo in usados:
                    # Dois titulares com o mesmo substituto virariam um só; nunca o valor na mensagem.
                    raise ValueError("o gerador devolveu um identificador substituto repetido")
                mapa[cpf] = novo
                usados.add(novo)
                novos += 1
        return novos

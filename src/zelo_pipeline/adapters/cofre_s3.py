"""Adaptador S3 do cofre do mês fechado (ADR 0011): lista, trava por objeto, lê a retenção e limpa o que falhou.

O bucket tem versionamento e Object Lock, sem retenção padrão: o pipeline trava cada objeto depois da
conferência de contagem. A identidade do pipeline não tem o contorno do modo governança
(`s3:BypassGovernanceRetention`), então um objeto travado não se apaga por aqui.

As operações que reaplicam sem efeito colateral (trava, leitura da retenção, gravação do mesmo JSON)
tentam de novo em erro transitório, com espera exponencial, jitter e teto (guidelines, regra 13).
"""

from __future__ import annotations

import json
import logging
import random
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any, TypeVar

from botocore.exceptions import ClientError, ReadTimeoutError
from botocore.exceptions import ConnectionError as ErroDeConexao

from zelo_pipeline.domain.mes_fechado import MODO_DE_RETENCAO, Retencao
from zelo_pipeline.ports.mes_fechado import CofreDoMesFechado

log = logging.getLogger("cofre_s3")

# Códigos do S3 para "o objeto não tem retenção" (get_object_retention).
_SEM_RETENCAO = {"NoSuchObjectLockConfiguration", "NoSuchKey"}

# Erros do S3 que passam sozinhos: limite de taxa, tempo esgotado e indisponibilidade.
_TRANSITORIOS = {"SlowDown", "RequestTimeout", "InternalError", "ServiceUnavailable", "Throttling"}
TENTATIVAS = 5
ESPERA_BASE = 1.0
ESPERA_TETO = 30.0

T = TypeVar("T")


def _transitorio(erro: Exception) -> bool:
    # Só conexão caída e leitura que estourou o tempo: credencial ausente e parâmetro inválido (também BotoCoreError)
    # são permanentes e repeti-los só atrasaria o aborto.
    if isinstance(erro, ClientError):
        resposta = erro.response
        status = resposta.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
        return resposta.get("Error", {}).get("Code") in _TRANSITORIOS or status >= 500
    return isinstance(erro, ErroDeConexao | ReadTimeoutError)


class CofreS3(CofreDoMesFechado):
    """Guarda a cópia num bucket com Object Lock. O cliente `boto3` entra por parâmetro, para o teste."""

    def __init__(
        self,
        cliente: Any,
        bucket: str,
        dormir: Callable[[float], None] = time.sleep,
        sorteio: Callable[[], float] = random.random,
    ) -> None:
        self._cliente = cliente
        self._bucket = bucket
        self._dormir = dormir
        self._sorteio = sorteio

    def _tentar(self, operacao: Callable[[], T]) -> T:
        """Repete a operação idempotente em erro transitório: espera exponencial com jitter completo e teto."""
        for tentativa in range(1, TENTATIVAS + 1):
            try:
                return operacao()
            except Exception as erro:
                if tentativa == TENTATIVAS or not _transitorio(erro):
                    raise
                espera = self._sorteio() * min(ESPERA_TETO, ESPERA_BASE * 2**tentativa)
                log.warning(
                    "erro transitorio do s3 tentativa=%d espera=%.1fs tipo=%s", tentativa, espera, type(erro).__name__
                )
                self._dormir(espera)
        raise AssertionError("inalcançável")  # pragma: no cover

    def existe(self, prefixo: str) -> bool:
        """Olha as versões e as marcas de exclusão: um `DeleteObject` esconde o objeto travado da listagem comum."""
        resposta = self._cliente.list_object_versions(Bucket=self._bucket, Prefix=prefixo, MaxKeys=1)
        return bool(resposta.get("Versions") or resposta.get("DeleteMarkers"))

    def listar(self, prefixo: str) -> list[str]:
        """Lista as chaves da versão atual de cada objeto do prefixo."""
        chaves: list[str] = []
        for pagina in self._cliente.get_paginator("list_objects_v2").paginate(Bucket=self._bucket, Prefix=prefixo):
            chaves.extend(o["Key"] for o in pagina.get("Contents", []))
        return chaves

    def apagar_prefixo(self, prefixo: str) -> None:
        """Apaga cada versão e cada marca de exclusão. Num objeto travado o S3 recusa e o erro sobe."""
        paginas = self._cliente.get_paginator("list_object_versions").paginate(Bucket=self._bucket, Prefix=prefixo)
        for pagina in paginas:
            for item in [*pagina.get("Versions", []), *pagina.get("DeleteMarkers", [])]:
                self._cliente.delete_object(Bucket=self._bucket, Key=item["Key"], VersionId=item["VersionId"])
        log.info("prefixo apagado prefixo=%s", prefixo)

    def travar(self, chave: str, ate: datetime) -> None:
        """Aplica a retenção em governança até `ate`."""
        self._tentar(
            lambda: self._cliente.put_object_retention(
                Bucket=self._bucket,
                Key=chave,
                Retention={"Mode": MODO_DE_RETENCAO, "RetainUntilDate": ate},
            )
        )

    def retencao(self, chave: str) -> Retencao | None:
        """Lê a retenção do objeto; sem retenção, devolve nulo."""
        try:
            resposta = self._tentar(lambda: self._cliente.get_object_retention(Bucket=self._bucket, Key=chave))
        except ClientError as erro:
            if erro.response.get("Error", {}).get("Code") in _SEM_RETENCAO:
                return None
            raise
        dados = resposta.get("Retention")
        if not dados:
            return None
        return Retencao(modo=dados["Mode"], ate=dados["RetainUntilDate"])

    def gravar(self, chave: str, conteudo: dict[str, object], ate: datetime) -> None:
        """Grava o conteúdo como JSON em `chave`, com a retenção no próprio `PutObject`.

        Repetir a gravação depois de um erro transitório pode deixar duas versões iguais, ambas travadas.
        """
        corpo = json.dumps(conteudo, ensure_ascii=False, sort_keys=True, indent=2).encode()
        self._tentar(
            lambda: self._cliente.put_object(
                Bucket=self._bucket,
                Key=chave,
                Body=corpo,
                ContentType="application/json",
                ObjectLockMode=MODO_DE_RETENCAO,
                ObjectLockRetainUntilDate=ate,
            )
        )

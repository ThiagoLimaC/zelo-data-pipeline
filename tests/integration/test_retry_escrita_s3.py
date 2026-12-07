"""Conta as chamadas HTTP da escrita do dlt no S3 sob erro persistente, com o dlt real e um servidor local.

O servidor da biblioteca padrão, em 127.0.0.1, responde sempre o mesmo erro em XML e conta cada requisição.
Nada sai da máquina. A espera de retry do botocore é a real, e por isso o teste leva alguns segundos.
"""

import threading
from collections import Counter
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import dlt
import polars as pl
import pytest
import s3fs

from zelo_pipeline.adapters.extrator_dlt import GravadorDlt

pytestmark = pytest.mark.retry_dlt

TENTATIVAS_TOTAIS = 3
LIMITE_PADRAO_DO_DLT = 5

CORPO = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    "<Error><Code>{codigo}</Code><Message>erro sintetico</Message><RequestId>1</RequestId></Error>"
)


class ServidorDeErro(ThreadingHTTPServer):
    """Responde sempre o mesmo erro do S3 e conta as requisições por método e caminho."""

    daemon_threads = True

    def __init__(self, status: int, codigo: str) -> None:
        super().__init__(("127.0.0.1", 0), _Manipulador)
        self.status = status
        self.corpo = CORPO.format(codigo=codigo).encode()
        self.chamadas: Counter[tuple[str, str]] = Counter()
        self._trava = threading.Lock()

    def registrar(self, metodo: str, caminho: str) -> None:
        with self._trava:
            self.chamadas[(metodo, caminho.split("?")[0])] += 1


class _Manipulador(BaseHTTPRequestHandler):
    def _responder(self) -> None:
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho:
            self.rfile.read(tamanho)
        self.server.registrar(self.command, self.path)
        self.send_response(self.server.status)
        self.send_header("Content-Type", "application/xml")
        self.send_header("Content-Length", str(len(self.server.corpo)))
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(self.server.corpo)

    do_GET = do_PUT = do_POST = do_HEAD = do_DELETE = _responder

    def log_message(self, *args) -> None:
        """Cala o log de acesso do servidor de teste."""


@pytest.fixture
def servidor():
    criados = []

    def abrir(status: int, codigo: str) -> ServidorDeErro:
        srv = ServidorDeErro(status, codigo)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        criados.append(srv)
        return srv

    yield abrir
    for srv in criados:
        srv.shutdown()
        srv.server_close()


@pytest.fixture
def estado_do_processo():
    """Devolve ao que era o que o adaptador muda no processo: o `retries` do s3fs e o limite do dlt."""
    retries = s3fs.S3FileSystem.retries
    # Sem valor gravado, vale o padrão do dlt (5).
    limite = dlt.config.get("load.raise_on_max_retries") or LIMITE_PADRAO_DO_DLT
    yield
    s3fs.S3FileSystem.retries = retries
    dlt.config["load.raise_on_max_retries"] = limite


@pytest.fixture
def gravador_no_servidor(monkeypatch, tmp_path, estado_do_processo):
    def montar(srv: ServidorDeErro) -> GravadorDlt:
        for nome, valor in {
            "ENDPOINT_URL": f"http://127.0.0.1:{srv.server_port}",
            "AWS_ACCESS_KEY_ID": "chave-ficticia",
            "AWS_SECRET_ACCESS_KEY": "segredo-ficticio",
            "REGION_NAME": "us-east-1",
        }.items():
            monkeypatch.setenv(f"DESTINATION__FILESYSTEM__CREDENTIALS__{nome}", valor)
        # Sem telemetria do dlt (nada sai da máquina) e sem variável do ambiente do desenvolvedor mudando o retry.
        monkeypatch.setenv("RUNTIME__DLTHUB_TELEMETRY", "false")
        monkeypatch.delenv("AWS_MAX_ATTEMPTS", raising=False)
        monkeypatch.delenv("AWS_RETRY_MODE", raising=False)
        return GravadorDlt("s3://bucket-ficticio", dataset="dlt", pasta_de_estado=str(tmp_path / "estado"))

    return montar


def gravar_e_falhar(gravador: GravadorDlt) -> None:
    with pytest.raises(Exception):
        gravador.gravar("contratos", date(2026, 1, 20), pl.DataFrame({"id": [1, 2]}))


class RetryEscritaS3Test:
    def test_erro_transitorio_persistente_gasta_so_as_tentativas_do_botocore_por_operacao(
        self, servidor, gravador_no_servidor
    ):
        srv = servidor(503, "SlowDown")
        gravar_e_falhar(gravador_no_servidor(srv))
        assert srv.chamadas, "o dlt não chegou ao servidor"
        assert max(srv.chamadas.values()) == TENTATIVAS_TOTAIS, dict(srv.chamadas)

    def test_acesso_negado_nao_e_repetido(self, servidor, gravador_no_servidor):
        srv = servidor(403, "AccessDenied")
        gravar_e_falhar(gravador_no_servidor(srv))
        assert srv.chamadas, "o dlt não chegou ao servidor"
        assert set(srv.chamadas.values()) == {1}, dict(srv.chamadas)

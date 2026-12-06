"""Base dos testes em ambiente real do roteiro de consistência: pulo pelo gate local, conexões e registro.

Só rodam com `ZELO_AMBIENTE_REAL=1` (o `pytest` do gate local e o CI os pulam) e imprimem o que observaram no fim,
na seção "Observações para o diário". A IA nunca executa estes testes, e nenhum valor de variável vai ao repositório.

Trava de ambiente: sem `ZELO_AMBIENTE=homologacao` a execução é recusada, antes de tocar o S3 ou o Snowflake.

Variáveis de ambiente:
- `ZELO_AMBIENTE`: tem de valer `homologacao`.
- `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_DATABASE`: a conta e o banco da homologação.
- `SNOWFLAKE_ROLE`: papel com `CREATE SCHEMA` no banco (cria e apaga o esquema temporário dos testes de Snowflake).
- `DBT_CHAVE_PEM`, `DBT_CHAVE_PASSPHRASE`: a chave do usuário que conecta; o teste do dbt (8) também lê as variáveis
  do `dbt/profiles.yml`.
- `ZELO_DIA_DBT`: dia já extraído que o teste do dbt roda (padrão 2026-11-03).
- `ZELO_PAPEL_CHAMADOR` (opcional): papel sem `INSERT` nas tabelas de teste, com `USAGE` no banco e no warehouse, para o
  teste 9 dos direitos de quem chama; sem ele o teste é pulado. O teste desliga os papéis secundários da sessão dele.
- `ZELO_MES`, `ZELO_MES_FALHA`: o mês que fechou com sucesso (2026-02) e o mês do caso de falha (2026-09).
- `ZELO_PAPEL_MES_FECHADO`, `BUCKET_MES_FECHADO`, `AWS_DEFAULT_REGION` e as credenciais da AWS: a reexecução real.

Os testes da reexecução real só leem: o mês que fecha vem de `ops/fechar-mes-sintetico.sh`, e o caso de falha
reextrai um dia com outra semente antes do fechamento. Reexecutar o fechamento sobrescreve a viva, então um
fechamento que falhe por outro motivo que a reprodução não se repete às cegas.
"""

from __future__ import annotations

import logging
import os
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from ambiente_real.apoio import VARIAVEL_DE_AMBIENTE, executar, exigir_homologacao
from task_teste_snowflake import chave_privada_der

VARIAVEL_DE_SAIDA = "ZELO_AMBIENTE_REAL"
PASTA = Path(__file__).parent
OBSERVACOES: list[str] = []


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Marca os testes desta pasta e os pula, a não ser que a variável de saída esteja ligada."""
    ligado = os.environ.get(VARIAVEL_DE_SAIDA) == "1"
    pular = pytest.mark.skip(reason=f"ambiente real: rode com {VARIAVEL_DE_SAIDA}=1 (variáveis no conftest)")
    for item in items:
        if PASTA in item.path.parents:
            item.add_marker(pytest.mark.ambiente_real)
            if not ligado:
                item.add_marker(pular)


def pytest_terminal_summary(terminalreporter: Any) -> None:
    """Imprime o que os testes observaram, para o desenvolvedor colar no diário."""
    if OBSERVACOES:
        terminalreporter.section("Observações para o diário")
        for linha in OBSERVACOES:
            terminalreporter.write_line(linha)


@pytest.fixture
def registrar(request: pytest.FixtureRequest) -> Callable[[str], None]:
    """Devolve a função que guarda uma observação, prefixada pelo nome do teste."""

    def guardar(texto: str) -> None:
        OBSERVACOES.append(f"{request.node.name}: {texto}")

    return guardar


def _exigir(nomes: tuple[str, ...]) -> None:
    if faltando := [n for n in nomes if not os.environ.get(n)]:
        # Só os nomes, nunca os valores.
        pytest.fail(f"Variáveis ausentes: {', '.join(faltando)}")


def _conectar(papel: str | None = None) -> Any:
    import snowflake.connector

    _exigir(("SNOWFLAKE_DATABASE",))
    parametros = {
        "account": os.environ["SNOWFLAKE_ACCOUNT"],
        "user": os.environ["SNOWFLAKE_USER"],
        "warehouse": os.environ["SNOWFLAKE_WAREHOUSE"],
        "role": papel or os.environ["SNOWFLAKE_ROLE"],
        "database": os.environ["SNOWFLAKE_DATABASE"],
        "private_key": chave_privada_der(os.environ["DBT_CHAVE_PEM"], os.environ["DBT_CHAVE_PASSPHRASE"]),
    }
    return snowflake.connector.connect(**parametros)


@pytest.fixture(scope="session", autouse=True)
def _trava_de_ambiente() -> None:
    """Recusa a execução fora da homologação, antes de qualquer fixture abrir conexão.

    Nível de sessão, para rodar antes dos fixtures de sessão que conectam. Um teste pulado não chega aqui.
    """
    try:
        exigir_homologacao(os.environ.get(VARIAVEL_DE_AMBIENTE))
    except RuntimeError as erro:
        pytest.exit(str(erro), returncode=2)


@pytest.fixture(scope="session")
def abrir_sessao() -> Iterator[Callable[..., Any]]:
    """Devolve a função que abre uma sessão nova (autocommit); todas fecham no fim da execução."""
    _exigir(
        (
            "SNOWFLAKE_ACCOUNT",
            "SNOWFLAKE_USER",
            "SNOWFLAKE_WAREHOUSE",
            "SNOWFLAKE_ROLE",
            "DBT_CHAVE_PEM",
            "DBT_CHAVE_PASSPHRASE",
        )
    )
    abertas: list[Any] = []

    def abrir(papel: str | None = None) -> Any:
        conexao = _conectar(papel)
        abertas.append(conexao)
        return conexao

    yield abrir
    for conexao in abertas:
        try:
            conexao.close()
        except Exception:
            pass


@pytest.fixture(scope="session")
def esquema(abrir_sessao: Callable[..., Any]) -> Iterator[str]:
    """Cria um esquema temporário com nome único e o apaga no fim; devolve o nome qualificado pelo banco."""
    banco = os.environ.get("SNOWFLAKE_DATABASE", "")
    nome = f"ZELO_TESTE_{uuid.uuid4().hex[:8].upper()}"
    qualificado = f"{banco}.{nome}"
    conexao = abrir_sessao()
    executar(conexao, f"CREATE SCHEMA {qualificado}")
    yield qualificado
    executar(conexao, f"DROP SCHEMA IF EXISTS {qualificado} CASCADE")


@pytest.fixture(autouse=True)
def _silenciar_log_de_cliente_aws() -> Iterator[None]:
    """Limita o log das bibliotecas de cliente a WARNING durante o teste.

    No nível DEBUG o botocore registra assinaturas, identificadores de requisição e a chave de acesso. Os números
    hexadecimais longos passam, por acaso, na conferência de CPF do guarda de log, e o teste falha sem dado pessoal.
    """
    nomes = ("botocore", "boto3", "urllib3", "snowflake")
    anteriores = {nome: logging.getLogger(nome).level for nome in nomes}
    for nome in nomes:
        logging.getLogger(nome).setLevel(logging.WARNING)
    yield
    for nome, nivel in anteriores.items():
        logging.getLogger(nome).setLevel(nivel)


@pytest.fixture
def sufixo() -> str:
    """Devolve um sufixo único por teste, para os objetos de um teste não colidirem com os de outro."""
    return uuid.uuid4().hex[:6].upper()


@pytest.fixture
def leitor(abrir_sessao: Callable[..., Any]) -> Any:
    """Abre a sessão do leitor, separada da do escritor."""
    return abrir_sessao()


@pytest.fixture
def escritor(abrir_sessao: Callable[..., Any]) -> Any:
    """Abre a sessão do escritor, separada da do leitor."""
    return abrir_sessao()

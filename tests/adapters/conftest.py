"""Fixtures do Postgres real em contêiner, compartilhadas pelos testes do semeador e do leitor da source 1.

Sem Docker o teste pula; com CI=true a falta de Docker reprova, para a CI não deixar de provar o que só o servidor real
prova. O mestre não é superusuário nem tem REPLICATION, como o do RDS: com o superusuário do contêiner, o semeio
passaria mesmo tentando alterar atributo que o mestre real não pode alterar.
"""

import os

import psycopg
import pytest

IMAGEM = "postgres:18"  # mesma major do RDS for PostgreSQL 18
MESTRE = "mestre_teste"
SENHA_MESTRE = "SENHA_CANARIO_MESTRE"


@pytest.fixture(scope="session")
def superusuario():
    """Sobe um Postgres só com o banco `postgres`, como o RDS recém-criado; pula sem Docker, e reprova se CI=true."""
    try:
        import docker
        from testcontainers.community.postgres import PostgresContainer

        docker.from_env().ping()
    except Exception as erro:
        if os.environ.get("CI") == "true":
            pytest.fail(f"CI=true exige Docker para o teste postgres_real: {type(erro).__name__}")
        pytest.skip("Docker inacessível")
    with PostgresContainer(IMAGEM, dbname="postgres", driver=None) as container:
        yield {
            "host": container.get_container_host_ip(),
            "port": int(container.get_exposed_port(5432)),
            "user": container.username,
            "password": container.password,
        }


@pytest.fixture(scope="session")
def servidor(superusuario):
    """Credenciais de um mestre sem SUPERUSER nem REPLICATION, como o do RDS; o defeito só aparece com ele."""
    base = {chave: superusuario[chave] for chave in ("host", "port")}
    with psycopg.connect(dbname="postgres", autocommit=True, **superusuario) as conexao:
        conexao.execute(f"CREATE ROLE {MESTRE} LOGIN CREATEROLE CREATEDB PASSWORD '{SENHA_MESTRE}'")
        limitado = conexao.execute(
            "SELECT NOT rolsuper AND NOT rolreplication FROM pg_roles WHERE rolname = %s", (MESTRE,)
        ).fetchone()
    assert limitado == (True,)
    return {**base, "user": MESTRE, "password": SENHA_MESTRE}

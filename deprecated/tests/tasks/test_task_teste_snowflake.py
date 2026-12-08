"""Testes de unidade da tarefa de teste: sem rede e sem credencial (chave gerada na hora)."""

from datetime import date

import pytest
import task_teste_snowflake
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

SENHA = "frase-de-teste"


@pytest.fixture(scope="module")
def pem_cifrado() -> str:
    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return chave.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.BestAvailableEncryption(SENHA.encode()),
    ).decode()


@pytest.fixture
def ambiente(pem_cifrado: str) -> dict[str, str]:
    return {
        "SNOWFLAKE_ACCOUNT": "org-conta",
        "SNOWFLAKE_USER": "ZELO_HOMOLOGACAO_DBT",
        "SNOWFLAKE_WAREHOUSE": "ZELO_HOMOLOGACAO_XS",
        "SNOWFLAKE_ROLE": "ZELO_HOMOLOGACAO_DBT",
        "DBT_CHAVE_PEM": pem_cifrado,
        "DBT_CHAVE_PASSPHRASE": SENHA,
    }


class Cursor:
    def __init__(self) -> None:
        self.consultas = []
        self.fechado = False

    def execute(self, sql: str) -> None:
        self.consultas.append(sql)

    def fetchone(self) -> tuple[str, ...]:
        return ("9.99.0",)

    def close(self) -> None:
        self.fechado = True


class Conexao:
    def __init__(self) -> None:
        self.cursor_ = Cursor()
        self.fechada = False

    def cursor(self) -> Cursor:
        return self.cursor_

    def close(self) -> None:
        self.fechada = True


def test_ler_data_aceita_iso() -> None:
    assert task_teste_snowflake.ler_data("2026-11-17") == date(2026, 11, 17)


def test_ler_data_rejeita_formato_errado() -> None:
    with pytest.raises(ValueError):
        task_teste_snowflake.ler_data("17/11/2026")


def test_parametros_decifram_a_chave_em_der(ambiente: dict[str, str]) -> None:
    parametros = task_teste_snowflake.parametros_conexao(ambiente)
    assert isinstance(parametros["private_key"], bytes)
    assert parametros["user"] == "ZELO_HOMOLOGACAO_DBT"


def test_variavel_ausente_cita_so_o_nome(ambiente: dict[str, str]) -> None:
    del ambiente["DBT_CHAVE_PEM"]
    with pytest.raises(ValueError) as erro:
        task_teste_snowflake.parametros_conexao(ambiente)
    assert "DBT_CHAVE_PEM" in str(erro.value)
    assert SENHA not in str(erro.value)


def test_executar_so_le_a_versao_e_fecha(ambiente: dict[str, str]) -> None:
    conexao = Conexao()
    versao = task_teste_snowflake.executar(date(2026, 11, 17), ambiente, lambda **_: conexao)
    assert versao == "9.99.0"
    assert conexao.cursor_.consultas == ["SELECT CURRENT_VERSION()"]
    assert conexao.cursor_.fechado and conexao.fechada


def test_log_traz_a_data_e_nao_a_chave(ambiente: dict[str, str], caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO", logger="task_teste_snowflake")
    task_teste_snowflake.executar(date(2026, 11, 17), ambiente, lambda **_: Conexao())
    assert "2026-11-17" in caplog.text
    assert SENHA not in caplog.text and "BEGIN" not in caplog.text

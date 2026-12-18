"""Testes do semeador da source 1 contra um Postgres real em contêiner (testcontainers).

Sem Docker o teste pula; com CI=true a falta de Docker reprova, para a CI não deixar de provar o DDL, o COPY e o GRANT.
"""

import logging
import os
from datetime import date
from decimal import Decimal

import polars as pl
import psycopg
import pytest
from log_sem_dado_pessoal import CANARIOS

from zelo_pipeline.adapters import gerador_source1, semeador_postgres

pytestmark = pytest.mark.postgres_real

IMAGEM = "postgres:18"  # mesma major do RDS for PostgreSQL 18
SEMENTE = 7
DATA = date(2026, 5, 20)
SENHA_PROD = "SENHA_CANARIO_LEITOR_PROD"
SENHA_HOMOLOGACAO = "SENHA_CANARIO_LEITOR_HOMOLOGACAO"
LEITORES = {"leitor_prod": SENHA_PROD, "leitor_homologacao": SENHA_HOMOLOGACAO}
BANCOS = ("credito", "pagamentos")
CANARIO_NOME, CANARIO_DOCUMENTO = CANARIOS


@pytest.fixture(scope="session")
def servidor():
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
        dados = {
            "host": container.get_container_host_ip(),
            "port": int(container.get_exposed_port(5432)),
            "user": container.username,
            "password": container.password,
        }
        yield dados


@pytest.fixture
def administrativa(servidor):
    """Conexão ao `postgres` com os dois bancos da source 1 apagados, como num RDS recém-criado."""
    with psycopg.connect(dbname="postgres", autocommit=True, **servidor) as conexao:
        for banco in BANCOS:
            conexao.execute(f"DROP DATABASE IF EXISTS {banco} WITH (FORCE)")
        yield conexao


@pytest.fixture
def conexoes(servidor):
    """Conexões do mestre aos dois bancos (criados se faltarem), com as tabelas apagadas a cada teste."""
    with psycopg.connect(dbname="postgres", autocommit=True, **servidor) as administrativa:
        semeador_postgres.garantir_bancos(administrativa, BANCOS)
    abertas = {banco: psycopg.connect(dbname=banco, **servidor) for banco in BANCOS}
    for conexao in abertas.values():
        conexao.execute("DROP TABLE IF EXISTS contratos, parcelas, pagamentos")
        conexao.commit()
    yield abertas
    for conexao in abertas.values():
        conexao.close()


def _bancos_do_servidor(conexao):
    return {linha[0] for linha in conexao.execute("SELECT datname FROM pg_database").fetchall()}


def test_garantir_bancos_cria_os_que_faltam(administrativa):
    assert not set(BANCOS) & _bancos_do_servidor(administrativa)
    assert semeador_postgres.garantir_bancos(administrativa, BANCOS) == list(BANCOS)
    assert set(BANCOS) <= _bancos_do_servidor(administrativa)


def test_garantir_bancos_reexecutado_nao_cria_nem_altera_nada(administrativa, servidor):
    semeador_postgres.garantir_bancos(administrativa, BANCOS)
    with psycopg.connect(dbname="credito", autocommit=True, **servidor) as banco:
        banco.execute("CREATE TABLE marca (id integer)")
    assert semeador_postgres.garantir_bancos(administrativa, BANCOS) == []
    with psycopg.connect(dbname="credito", **servidor) as banco:
        assert banco.execute("SELECT to_regclass('marca')").fetchone()[0] == "marca"


def test_garantir_bancos_cria_so_o_que_falta(administrativa):
    administrativa.execute("CREATE DATABASE credito")
    assert semeador_postgres.garantir_bancos(administrativa, BANCOS) == ["pagamentos"]


def test_garantir_bancos_recusa_transacao_aberta(administrativa):
    administrativa.autocommit = False
    administrativa.execute("SELECT 1")
    with pytest.raises(semeador_postgres.ErroDeSemeio):
        semeador_postgres.garantir_bancos(administrativa, BANCOS)
    administrativa.rollback()


@pytest.fixture(scope="module")
def estado():
    return gerador_source1.estado_em(SEMENTE, DATA)


def _normalizar(valor):
    return float(valor) if isinstance(valor, Decimal) else valor


def _ler_tabela(conexao, tabela):
    colunas = ", ".join(semeador_postgres.colunas_da_tabela(tabela))
    chave = semeador_postgres.CHAVE_PRIMARIA[tabela]
    linhas = conexao.execute(f"SELECT {colunas} FROM {tabela} ORDER BY {chave}").fetchall()
    # Sem fechar a transação de leitura, o semeio seguinte viraria savepoint e seguraria o ALTER ROLE do outro banco.
    conexao.commit()
    return [tuple(_normalizar(v) for v in linha) for linha in linhas]


def _do_gerador(estado, banco, tabela):
    df = estado[(banco, tabela)].sort(semeador_postgres.CHAVE_PRIMARIA[tabela])
    return [tuple(linha) for linha in df.iter_rows()]


def _banco_inteiro(conexoes):
    return {
        tabela: _ler_tabela(conexoes[banco], tabela)
        for banco, tabelas in semeador_postgres.TABELAS_DO_BANCO.items()
        for tabela in tabelas
    }


# Esperado escrito à mão a partir do dicionário: (coluna, tipo, precisão, escala, nulável).
_T, _D, _I, _TS = "text", "date", "integer", "timestamp without time zone"
_N14 = ("numeric", 14, 2)
ESQUEMA_ESPERADO = {
    "contratos": [
        ("id_contrato", _T, None, None, False),
        ("cpf_cliente", _T, None, None, True),
        ("status", _T, None, None, False),
        ("produto", _T, None, None, False),
        ("id_parceiro", _T, None, None, True),
        ("condicoes_renegociadas", _T, None, None, True),
        ("data_origem", _D, None, None, False),
        ("valor_principal", *_N14, False),
        ("quantidade_parcelas", _I, 32, 0, False),
        ("taxa_juros_mensal", "numeric", 7, 2, False),
        ("saldo_devedor", *_N14, False),
        ("valor_atualizado", *_N14, True),
        ("receita_juros_mes", *_N14, False),
        ("updated_at", _TS, None, None, True),
        ("telefone", _T, None, None, True),
        ("email", _T, None, None, True),
        ("endereco", _T, None, None, True),
        ("cidade", _T, None, None, True),
        ("cep", _T, None, None, True),
        ("estado", _T, None, None, True),
        ("renda_mensal", *_N14, True),
    ],
    "parcelas": [
        ("id_parcela", _T, None, None, False),
        ("id_contrato", _T, None, None, False),
        ("numero_parcela", _I, 32, 0, False),
        ("situacao", _T, None, None, False),
        ("data_vencimento", _D, None, None, False),
        ("valor_devido", *_N14, False),
        ("updated_at", _TS, None, None, True),
    ],
    "pagamentos": [
        ("id_pagamento", _T, None, None, False),
        ("id_parcela", _T, None, None, False),
        ("valor_pago", *_N14, False),
        ("data_pagamento", _D, None, None, False),
        ("situacao", _T, None, None, False),
        ("meio_pagamento", _T, None, None, False),
        ("updated_at", _TS, None, None, True),
    ],
}


def test_ddl_cria_o_esquema_do_dicionario(conexoes, estado):
    semeador_postgres.semear(conexoes, estado, LEITORES)
    for banco, tabelas in semeador_postgres.TABELAS_DO_BANCO.items():
        for tabela in tabelas:
            colunas = conexoes[banco].execute(
                "SELECT column_name, data_type, numeric_precision, numeric_scale, is_nullable "
                "FROM information_schema.columns WHERE table_schema = 'public' AND table_name = %s "
                "ORDER BY ordinal_position",
                (tabela,),
            )
            obtido = [(nome, tipo, prec, escala, nulo == "YES") for nome, tipo, prec, escala, nulo in colunas]
            assert obtido == ESQUEMA_ESPERADO[tabela]
            chave = (
                conexoes[banco]
                .execute(
                    "SELECT a.attname FROM pg_index i "
                    "JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey) "
                    "WHERE i.indrelid = %s::regclass AND i.indisprimary",
                    (tabela,),
                )
                .fetchall()
            )
            assert chave == [(semeador_postgres.CHAVE_PRIMARIA[tabela],)]
            checks = (
                conexoes[banco]
                .execute(
                    "SELECT count(*) FROM pg_constraint WHERE conrelid = %s::regclass AND contype = 'c'", (tabela,)
                )
                .fetchone()
            )
            assert checks == (0,), "faixa e domínio não viram CHECK"


def test_carga_bate_com_o_gerador_inclusive_os_defeitos_plantados(conexoes, estado):
    carregadas = semeador_postgres.semear(conexoes, estado, LEITORES)
    for (banco, tabela), df in estado.items():
        assert df.height > 0
        assert carregadas[banco][tabela] == df.height
        assert _ler_tabela(conexoes[banco], tabela) == _do_gerador(estado, banco, tabela)
    # O banco aceita o que o dicionário proíbe como regra de negócio: o defeito chega até a quarentena.
    assert conexoes["credito"].execute("SELECT count(*) FROM contratos WHERE cpf_cliente IS NULL").fetchone() == (2,)
    assert conexoes["credito"].execute("SELECT count(*) FROM contratos WHERE status = 'cancelado'").fetchone() == (2,)
    assert conexoes["credito"].execute("SELECT count(*) FROM parcelas WHERE valor_devido < 0").fetchone() == (2,)


def test_reexecutar_da_o_mesmo_banco_e_outra_data_da_outro(conexoes, estado):
    semeador_postgres.semear(conexoes, estado, LEITORES)
    primeiro = _banco_inteiro(conexoes)
    semeador_postgres.semear(conexoes, estado, LEITORES)
    assert _banco_inteiro(conexoes) == primeiro

    outro = gerador_source1.estado_em(SEMENTE, date(2026, 6, 25))
    semeador_postgres.semear(conexoes, outro, LEITORES)
    assert _banco_inteiro(conexoes) != primeiro
    for (banco, tabela), df in outro.items():
        assert _ler_tabela(conexoes[banco], tabela) == _do_gerador(outro, banco, tabela)


def test_leitor_le_e_nao_escreve(conexoes, estado, servidor):
    semeador_postgres.semear(conexoes, estado, LEITORES)
    conexoes["credito"].execute("DROP TABLE IF EXISTS fora_do_dicionario")
    conexoes["credito"].execute("CREATE TABLE fora_do_dicionario (x integer)")
    conexoes["credito"].commit()
    for leitor, senha in LEITORES.items():
        with psycopg.connect(dbname="credito", **{**servidor, "user": leitor, "password": senha}) as conexao:
            for tabela in ("contratos", "parcelas"):
                contagem = conexao.execute(f"SELECT count(*) FROM {tabela}").fetchone()
                assert contagem == (estado[("credito", tabela)].height,)
            for comando in (
                "INSERT INTO contratos (id_contrato) VALUES ('X')",
                "UPDATE contratos SET status = 'ativo'",
                "DELETE FROM parcelas",
                "TRUNCATE contratos",
                "CREATE TABLE intruso (x integer)",
                "SELECT * FROM fora_do_dicionario",
            ):
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    conexao.execute(comando)
                conexao.rollback()
        with psycopg.connect(dbname="pagamentos", **{**servidor, "user": leitor, "password": senha}) as conexao:
            contagem = conexao.execute("SELECT count(*) FROM pagamentos").fetchone()
            assert contagem == (estado[("pagamentos", "pagamentos")].height,)


def test_reexecutar_tira_o_acesso_que_nao_e_do_dicionario(conexoes, estado, servidor):
    semeador_postgres.semear(conexoes, estado, LEITORES)
    conexoes["credito"].execute("DROP TABLE IF EXISTS fora_do_dicionario")
    conexoes["credito"].execute("CREATE TABLE fora_do_dicionario (x integer)")
    conexoes["credito"].execute("GRANT SELECT ON fora_do_dicionario TO leitor_prod")
    conexoes["credito"].commit()
    semeador_postgres.semear(conexoes, estado, LEITORES)
    with psycopg.connect(dbname="credito", **{**servidor, "user": "leitor_prod", "password": SENHA_PROD}) as leitor:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            leitor.execute("SELECT * FROM fora_do_dicionario")


def test_leitor_nasce_sem_privilegio_de_administracao_e_com_senha_so_em_hash(conexoes, estado):
    semeador_postgres.semear(conexoes, estado, LEITORES)
    for leitor, senha in LEITORES.items():
        super_, createdb, createrole, replicacao, hash_ = (
            conexoes["credito"]
            .execute(
                "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolpassword "
                "FROM pg_authid WHERE rolname = %s",
                (leitor,),
            )
            .fetchone()
        )
        assert (super_, createdb, createrole, replicacao) == (False, False, False, False)
        assert hash_.startswith("SCRAM-SHA-256$") and senha not in hash_
    conexoes["credito"].commit()


def test_conexao_com_transacao_aberta_e_recusada(conexoes, estado):
    conexoes["credito"].execute("SELECT 1")
    with pytest.raises(semeador_postgres.ErroDeSemeio, match="sem transação aberta"):
        semeador_postgres.semear_banco(conexoes["credito"], "credito", estado, LEITORES)
    conexoes["credito"].rollback()
    assert conexoes["credito"].execute("SELECT to_regclass('contratos')").fetchone() == (None,)


def test_reexecutar_renova_a_senha_do_leitor(conexoes, estado, servidor):
    semeador_postgres.semear(conexoes, estado, LEITORES)
    novas = {**LEITORES, "leitor_prod": "SENHA_CANARIO_NOVA"}
    semeador_postgres.semear(conexoes, estado, novas)
    with psycopg.connect(dbname="credito", **{**servidor, "user": "leitor_prod", "password": "SENHA_CANARIO_NOVA"}):
        pass
    with pytest.raises(psycopg.OperationalError):
        psycopg.connect(dbname="credito", **{**servidor, "user": "leitor_prod", "password": SENHA_PROD})


def test_dado_pessoal_e_senha_nao_aparecem_em_log(conexoes, estado, caplog):
    contratos = estado[("credito", "contratos")].with_columns(
        cpf_cliente=pl.lit(CANARIO_DOCUMENTO),
        email=pl.lit(f"{CANARIO_NOME}@exemplo.test"),
        endereco=pl.lit(CANARIO_NOME),
        cep=pl.lit(CANARIO_DOCUMENTO),
    )
    com_canario = {**estado, ("credito", "contratos"): contratos}
    with caplog.at_level(logging.DEBUG):
        semeador_postgres.semear(conexoes, com_canario, LEITORES)
    guardado = conexoes["credito"].execute("SELECT DISTINCT cpf_cliente FROM contratos").fetchall()
    assert guardado == [(CANARIO_DOCUMENTO,)], "o canário foi gravado, então o log teve a chance de vazar"
    texto = caplog.text
    assert caplog.records
    for segredo in (CANARIO_DOCUMENTO, CANARIO_NOME, SENHA_PROD, SENHA_HOMOLOGACAO):
        assert segredo not in texto


def test_exige_os_dois_leitores(conexoes, estado):
    with pytest.raises(ValueError, match="leitor_prod"):
        semeador_postgres.semear(conexoes, estado, {"leitor_prod": SENHA_PROD})


def test_colunas_do_lote_fora_do_esquema_abortam_sem_valor_na_mensagem(conexoes, estado):
    contratos = estado[("credito", "contratos")].with_columns(extra=pl.lit(CANARIO_DOCUMENTO))
    with pytest.raises(ValueError) as erro:
        semeador_postgres.semear(conexoes, {**estado, ("credito", "contratos"): contratos}, LEITORES)
    assert CANARIO_DOCUMENTO not in str(erro.value)
    conexoes["credito"].rollback()
    assert conexoes["credito"].execute("SELECT to_regclass('contratos')").fetchone() == (None,)

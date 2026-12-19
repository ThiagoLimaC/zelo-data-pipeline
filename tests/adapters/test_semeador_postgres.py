"""Testes do semeador da source 1 contra um Postgres real em contêiner (testcontainers).

Sem Docker o teste pula; com CI=true a falta de Docker reprova, para a CI não deixar de provar o DDL, o COPY e o GRANT.
O mestre dos testes não é superusuário nem tem REPLICATION, como o do RDS: com o superusuário do contêiner, o semeio
passaria mesmo tentando alterar atributo que o mestre real não pode alterar.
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
AMBIENTE = "prod"
LEITOR = "leitor_prod"
SENHA_LEITOR = "SENHA_CANARIO_LEITOR"
SENHA_NOVA = "SENHA_CANARIO_NOVA"
BANCOS = ("credito", "pagamentos")
MESTRE = "mestre_teste"
SENHA_MESTRE = "SENHA_CANARIO_MESTRE"
CANARIO_NOME, CANARIO_DOCUMENTO = CANARIOS
ATRIBUTOS_DO_LEITOR = "rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolcanlogin"
SEM_PRIVILEGIO = (False, False, False, False, True)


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


@pytest.fixture(autouse=True)
def reiniciar(superusuario):
    """Apaga os bancos e os leitores antes de cada teste: o papel é do cluster, e o resultado não depende da ordem."""
    with psycopg.connect(dbname="postgres", autocommit=True, **superusuario) as conexao:
        for banco in BANCOS:
            conexao.execute(f"DROP DATABASE IF EXISTS {banco} WITH (FORCE)")
        for ambiente in semeador_postgres.AMBIENTES:
            conexao.execute(f"DROP ROLE IF EXISTS {semeador_postgres.nome_do_leitor(ambiente)}")


@pytest.fixture
def administrativa(servidor):
    """Conexão do mestre ao `postgres`, com os bancos da source 1 ausentes, como num RDS recém-criado."""
    with psycopg.connect(dbname="postgres", autocommit=True, **servidor) as conexao:
        yield conexao


@pytest.fixture
def conexoes(servidor):
    """Conexões do mestre aos dois bancos, criados na hora."""
    with psycopg.connect(dbname="postgres", autocommit=True, **servidor) as administrativa:
        semeador_postgres.garantir_bancos(administrativa, BANCOS)
    abertas = {banco: psycopg.connect(dbname=banco, **servidor) for banco in BANCOS}
    yield abertas
    for conexao in abertas.values():
        conexao.close()


def _semear(conexoes, estado, ambiente=AMBIENTE, senha=SENHA_LEITOR):
    return semeador_postgres.semear(conexoes, estado, ambiente, senha)


def _como(servidor, usuario, senha, banco="credito"):
    return psycopg.connect(dbname=banco, **{**servidor, "user": usuario, "password": senha})


def _atributos(conexao, leitor):
    linha = conexao.execute(f"SELECT {ATRIBUTOS_DO_LEITOR} FROM pg_roles WHERE rolname = %s", (leitor,)).fetchone()
    conexao.rollback()
    return linha


def _hash_da_senha(superusuario, leitor):
    """O hash está em `pg_authid`, que só o superusuário lê."""
    with psycopg.connect(dbname="postgres", **superusuario) as conexao:
        return conexao.execute("SELECT rolpassword FROM pg_authid WHERE rolname = %s", (leitor,)).fetchone()[0]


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
    # Sem fechar a transação de leitura, o semeio seguinte viraria savepoint e seguraria o papel do outro banco.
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
    _semear(conexoes, estado)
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
    carregadas = _semear(conexoes, estado)
    for (banco, tabela), df in estado.items():
        assert df.height > 0
        assert carregadas[banco][tabela] == df.height
        assert _ler_tabela(conexoes[banco], tabela) == _do_gerador(estado, banco, tabela)
    # O banco aceita o que o dicionário proíbe como regra de negócio: o defeito chega até a quarentena.
    assert conexoes["credito"].execute("SELECT count(*) FROM contratos WHERE cpf_cliente IS NULL").fetchone() == (2,)
    assert conexoes["credito"].execute("SELECT count(*) FROM contratos WHERE status = 'cancelado'").fetchone() == (2,)
    assert conexoes["credito"].execute("SELECT count(*) FROM parcelas WHERE valor_devido < 0").fetchone() == (2,)


def test_reexecutar_da_o_mesmo_banco_e_outra_data_da_outro(conexoes, estado):
    _semear(conexoes, estado)
    primeiro = _banco_inteiro(conexoes)
    _semear(conexoes, estado)
    assert _banco_inteiro(conexoes) == primeiro

    outro = gerador_source1.estado_em(SEMENTE, date(2026, 6, 25))
    _semear(conexoes, outro)
    assert _banco_inteiro(conexoes) != primeiro
    for (banco, tabela), df in outro.items():
        assert _ler_tabela(conexoes[banco], tabela) == _do_gerador(outro, banco, tabela)


@pytest.mark.parametrize("ambiente", semeador_postgres.AMBIENTES)
def test_leitor_le_e_nao_escreve(conexoes, estado, servidor, ambiente):
    leitor = semeador_postgres.nome_do_leitor(ambiente)
    _semear(conexoes, estado, ambiente)
    conexoes["credito"].execute("CREATE TABLE fora_do_dicionario (x integer)")
    conexoes["credito"].commit()
    with _como(servidor, leitor, SENHA_LEITOR) as conexao:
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
    with _como(servidor, leitor, SENHA_LEITOR, "pagamentos") as conexao:
        contagem = conexao.execute("SELECT count(*) FROM pagamentos").fetchone()
        assert contagem == (estado[("pagamentos", "pagamentos")].height,)


def test_reexecutar_tira_o_acesso_que_nao_e_do_dicionario(conexoes, estado, servidor):
    _semear(conexoes, estado)
    conexoes["credito"].execute("CREATE TABLE fora_do_dicionario (x integer)")
    conexoes["credito"].execute(f"GRANT SELECT ON fora_do_dicionario TO {LEITOR}")
    conexoes["credito"].commit()
    _semear(conexoes, estado)
    with _como(servidor, LEITOR, SENHA_LEITOR) as leitor:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            leitor.execute("SELECT * FROM fora_do_dicionario")


@pytest.mark.parametrize("ambiente", semeador_postgres.AMBIENTES)
def test_leitor_nasce_e_segue_sem_privilegio_com_senha_so_em_hash(conexoes, estado, superusuario, ambiente):
    leitor = semeador_postgres.nome_do_leitor(ambiente)
    for _ in range(2):
        _semear(conexoes, estado, ambiente)
        assert _atributos(conexoes["credito"], leitor) == SEM_PRIVILEGIO
        assert _atributos(conexoes["pagamentos"], leitor) == SEM_PRIVILEGIO
        hash_ = _hash_da_senha(superusuario, leitor)
        assert hash_.startswith("SCRAM-SHA-256$")


def test_semear_um_ambiente_nao_cria_o_leitor_do_outro(conexoes, estado, administrativa):
    _semear(conexoes, estado, "prod")
    papeis = {linha[0] for linha in administrativa.execute("SELECT rolname FROM pg_roles").fetchall()}
    assert "leitor_prod" in papeis and "leitor_homologacao" not in papeis


def test_conexao_com_transacao_aberta_e_recusada(conexoes, estado):
    conexoes["credito"].execute("SELECT 1")
    with pytest.raises(semeador_postgres.ErroDeSemeio, match="sem transação aberta"):
        semeador_postgres.semear_banco(conexoes["credito"], "credito", estado, LEITOR, SENHA_LEITOR)
    conexoes["credito"].rollback()
    assert conexoes["credito"].execute("SELECT to_regclass('contratos')").fetchone() == (None,)


def test_reexecutar_com_o_mestre_sem_superusuario_renova_a_senha_e_mantem_os_atributos(conexoes, estado, servidor):
    _semear(conexoes, estado)
    _semear(conexoes, estado, senha=SENHA_NOVA)
    assert _atributos(conexoes["credito"], LEITOR) == SEM_PRIVILEGIO
    with _como(servidor, LEITOR, SENHA_NOVA):
        pass
    with pytest.raises(psycopg.OperationalError):
        _como(servidor, LEITOR, SENHA_LEITOR)


@pytest.mark.parametrize("atributo", ["SUPERUSER", "CREATEDB", "CREATEROLE", "REPLICATION", "NOLOGIN"], ids=str.lower)
def test_papel_promovido_depois_do_semeio_aborta_sem_trocar_a_senha_nem_perder_a_carga(
    conexoes, estado, superusuario, atributo
):
    _semear(conexoes, estado)
    carga = _banco_inteiro(conexoes)
    antes = _hash_da_senha(superusuario, LEITOR)
    with psycopg.connect(dbname="postgres", autocommit=True, **superusuario) as conexao:
        conexao.execute(f"ALTER ROLE {LEITOR} {atributo}")
    outro = gerador_source1.estado_em(SEMENTE, date(2026, 6, 25))
    with pytest.raises(semeador_postgres.ErroDeSemeio) as erro:
        _semear(conexoes, outro, senha=SENHA_NOVA)
    assert LEITOR in str(erro.value)
    assert SENHA_NOVA not in str(erro.value) and SENHA_LEITOR not in str(erro.value)
    assert _hash_da_senha(superusuario, LEITOR) == antes
    assert _banco_inteiro(conexoes) == carga


def test_papel_existente_fora_do_semeio_com_atributo_a_mais_aborta_sem_deixar_tabela(conexoes, estado, superusuario):
    with psycopg.connect(dbname="postgres", autocommit=True, **superusuario) as conexao:
        conexao.execute(f"CREATE ROLE {LEITOR} LOGIN CREATEDB PASSWORD '{SENHA_LEITOR}'")
    with pytest.raises(semeador_postgres.ErroDeSemeio, match=LEITOR):
        _semear(conexoes, estado, senha=SENHA_NOVA)
    for conexao in conexoes.values():
        assert conexao.execute("SELECT to_regclass('contratos'), to_regclass('pagamentos')").fetchone() == (None, None)


def test_dado_pessoal_e_senha_nao_aparecem_em_log(conexoes, estado, caplog):
    contratos = estado[("credito", "contratos")].with_columns(
        cpf_cliente=pl.lit(CANARIO_DOCUMENTO),
        email=pl.lit(f"{CANARIO_NOME}@exemplo.test"),
        endereco=pl.lit(CANARIO_NOME),
        cep=pl.lit(CANARIO_DOCUMENTO),
    )
    com_canario = {**estado, ("credito", "contratos"): contratos}
    with caplog.at_level(logging.DEBUG):
        _semear(conexoes, com_canario)
        _semear(conexoes, com_canario, senha=SENHA_NOVA)
    guardado = conexoes["credito"].execute("SELECT DISTINCT cpf_cliente FROM contratos").fetchall()
    assert guardado == [(CANARIO_DOCUMENTO,)], "o canário foi gravado, então o log teve a chance de vazar"
    texto = caplog.text
    assert caplog.records
    for segredo in (CANARIO_DOCUMENTO, CANARIO_NOME, SENHA_LEITOR, SENHA_NOVA):
        assert segredo not in texto


@pytest.mark.parametrize("ambiente", ["", "staging", "PROD", "leitor_prod"])
def test_ambiente_invalido_aborta_antes_de_tocar_o_banco(conexoes, estado, ambiente):
    with pytest.raises(semeador_postgres.ErroDeSemeio) as erro:
        _semear(conexoes, estado, ambiente)
    assert ambiente not in str(erro.value) if ambiente else True
    for conexao in conexoes.values():
        assert conexao.info.transaction_status == psycopg.pq.TransactionStatus.IDLE
        assert conexao.execute("SELECT to_regclass('contratos'), to_regclass('pagamentos')").fetchone() == (None, None)


def test_nome_do_leitor_deriva_do_ambiente():
    assert [semeador_postgres.nome_do_leitor(a) for a in semeador_postgres.AMBIENTES] == [
        "leitor_prod",
        "leitor_homologacao",
    ]


def test_colunas_do_lote_fora_do_esquema_abortam_sem_valor_na_mensagem(conexoes, estado):
    contratos = estado[("credito", "contratos")].with_columns(extra=pl.lit(CANARIO_DOCUMENTO))
    with pytest.raises(ValueError) as erro:
        _semear(conexoes, {**estado, ("credito", "contratos"): contratos})
    assert CANARIO_DOCUMENTO not in str(erro.value)
    conexoes["credito"].rollback()
    assert conexoes["credito"].execute("SELECT to_regclass('contratos')").fetchone() == (None,)

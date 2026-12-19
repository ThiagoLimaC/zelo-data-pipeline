"""Semeador da source 1: cria o esquema dos dois bancos, carrega o estado do gerador e libera a leitura ao leitor.

Não decide regra de negócio: recebe o estado pronto (`estado_em`) e o grava. Reexecutar com o mesmo estado dá o mesmo
banco (`TRUNCATE` mais carga, regra 1). O esquema segue o dicionário da source (`NOT NULL` pela nulabilidade, chave
primária por tabela) e não leva `CHECK`: a faixa e o domínio são qualidade, e vão para a quarentena (regra 12).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping

import polars as pl
from psycopg import Connection, sql
from psycopg.pq import TransactionStatus

from zelo_pipeline.adapters.gerador_source1 import BANCO_CREDITO, BANCO_PAGAMENTOS

log = logging.getLogger("semeador_postgres")


class ErroDeSemeio(ValueError):
    """Erro de uso do semeador, com mensagem controlada: só nomes de variável, de tabela e de leitor."""


AMBIENTES = ("prod", "homologacao")
# rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolcanlogin: o leitor só entra e lê.
ATRIBUTOS_DO_LEITOR = (False, False, False, False, True)


def nome_do_leitor(ambiente: str) -> str:
    """Valida o ambiente e devolve o papel de leitura dele; o valor inválido nunca vai na mensagem."""
    if ambiente not in AMBIENTES:
        raise ErroDeSemeio(f"o ambiente deve ser um destes: {', '.join(AMBIENTES)}")
    return f"leitor_{ambiente}"


# Coluna, tipo SQL e se aceita nulo, na ordem em que o gerador entrega. A nulabilidade é a do dicionário; as colunas
# que a source tem e o dicionário não lista (cidade e estado) são nuláveis.
_COLUNAS = {
    "contratos": (
        ("id_contrato", "text", False),
        ("cpf_cliente", "text", True),
        ("status", "text", False),
        ("produto", "text", False),
        ("id_parceiro", "text", True),
        ("condicoes_renegociadas", "text", True),
        ("data_origem", "date", False),
        ("valor_principal", "numeric(14,2)", False),
        ("quantidade_parcelas", "integer", False),
        ("taxa_juros_mensal", "numeric(7,2)", False),
        ("saldo_devedor", "numeric(14,2)", False),
        ("valor_atualizado", "numeric(14,2)", True),
        ("receita_juros_mes", "numeric(14,2)", False),
        ("updated_at", "timestamp", True),
        ("telefone", "text", True),
        ("email", "text", True),
        ("endereco", "text", True),
        ("cidade", "text", True),
        ("cep", "text", True),
        ("estado", "text", True),
        ("renda_mensal", "numeric(14,2)", True),
    ),
    "parcelas": (
        ("id_parcela", "text", False),
        ("id_contrato", "text", False),
        ("numero_parcela", "integer", False),
        ("situacao", "text", False),
        ("data_vencimento", "date", False),
        ("valor_devido", "numeric(14,2)", False),
        ("updated_at", "timestamp", True),
    ),
    "pagamentos": (
        ("id_pagamento", "text", False),
        ("id_parcela", "text", False),
        ("valor_pago", "numeric(14,2)", False),
        ("data_pagamento", "date", False),
        ("situacao", "text", False),
        ("meio_pagamento", "text", False),
        ("updated_at", "timestamp", True),
    ),
}
CHAVE_PRIMARIA = {"contratos": "id_contrato", "parcelas": "id_parcela", "pagamentos": "id_pagamento"}
TABELAS_DO_BANCO = {BANCO_CREDITO: ("contratos", "parcelas"), BANCO_PAGAMENTOS: ("pagamentos",)}


def colunas_da_tabela(tabela: str) -> tuple[str, ...]:
    """Devolve os nomes das colunas da tabela, na ordem do esquema."""
    return tuple(nome for nome, _, _ in _COLUNAS[tabela])


def _criar_tabela(conexao: Connection, tabela: str) -> None:
    definicoes = [
        sql.SQL("{} {}{}").format(sql.Identifier(nome), sql.SQL(tipo), sql.SQL("" if nulo else " NOT NULL"))
        for nome, tipo, nulo in _COLUNAS[tabela]
    ]
    chave = sql.SQL("PRIMARY KEY ({})").format(sql.Identifier(CHAVE_PRIMARIA[tabela]))
    conexao.execute(
        sql.SQL("CREATE TABLE IF NOT EXISTS {} ({})").format(
            sql.Identifier(tabela), sql.SQL(", ").join([*definicoes, chave])
        )
    )


def _carregar(conexao: Connection, tabela: str, dados: pl.DataFrame) -> int:
    """Carrega o lote por COPY e devolve o número de linhas; só a contagem vai ao log."""
    colunas = colunas_da_tabela(tabela)
    if tuple(dados.columns) != colunas:
        raise ErroDeSemeio(f"as colunas de {tabela} não batem com o esquema")
    comando = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(tabela), sql.SQL(", ").join(map(sql.Identifier, colunas))
    )
    with conexao.cursor() as cursor, cursor.copy(comando) as copia:
        for linha in dados.iter_rows():
            copia.write_row(linha)
    return dados.height


def _liberar_leitura(conexao: Connection, tabelas: tuple[str, ...], leitor: str, senha: str) -> None:
    """Cria o leitor, ou renova só a senha dele se já existe, e dá `SELECT` só nas tabelas do dicionário.

    O mestre do RDS não é superusuário e não tem REPLICATION, então não pode reaplicar atributos num papel que já
    existe. Por isso o papel existente só é conferido (sem privilégio, com login) e recebe a senha nova.
    """
    banco = conexao.execute("SELECT current_database()").fetchone()[0]
    atributos = conexao.execute(
        "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolcanlogin FROM pg_roles WHERE rolname = %s",
        (leitor,),
    ).fetchone()
    # O hash SCRAM sai do cliente: a senha em claro nunca chega ao servidor, nem ao log de comando dele.
    hash_da_senha = conexao.pgconn.encrypt_password(senha.encode(), leitor.encode(), b"scram-sha-256").decode()
    if atributos is None:
        conexao.execute(
            sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD {}").format(
                sql.Identifier(leitor), sql.Literal(hash_da_senha)
            )
        )
    elif tuple(atributos) != ATRIBUTOS_DO_LEITOR:
        raise ErroDeSemeio(f"o papel {leitor} existe com atributos diferentes de só login e leitura")
    else:
        conexao.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(leitor), sql.Literal(hash_da_senha)))
    conexao.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(banco), sql.Identifier(leitor)))
    conexao.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(leitor)))
    conexao.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {}").format(sql.Identifier(leitor)))
    for tabela in tabelas:
        conexao.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(sql.Identifier(tabela), sql.Identifier(leitor)))


def garantir_bancos(conexao: Connection, bancos: tuple[str, ...]) -> list[str]:
    """Cria os bancos que faltam no servidor e devolve os criados; reexecutar não cria de novo.

    O RDS da réplica nasce só com o banco `postgres`, e `CREATE DATABASE` não roda em transação.

    Args:
        conexao: conexão do usuário mestre ao banco `postgres`, sem transação aberta.
        bancos: nomes fixos do código, nunca entrada de usuário.
    """
    if conexao.info.transaction_status != TransactionStatus.IDLE:
        raise ErroDeSemeio("a conexão do semeio precisa estar sem transação aberta")
    conexao.autocommit = True
    criados = []
    for banco in bancos:
        if conexao.execute("SELECT 1 FROM pg_database WHERE datname = %s", (banco,)).fetchone() is None:
            conexao.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(banco)))
            criados.append(banco)
    log.info("bancos criados: %s", criados)
    return criados


def semear_banco(
    conexao: Connection, banco: str, estado: Mapping[tuple[str, str], pl.DataFrame], leitor: str, senha_leitor: str
) -> dict[str, int]:
    """Recria o conteúdo de um banco numa transação e devolve as linhas carregadas por tabela.

    Args:
        conexao: conexão do usuário mestre ao banco.
        banco: `credito` ou `pagamentos`.
        estado: saída de `estado_em`, por (banco, tabela).
        leitor: papel de leitura do ambiente (`nome_do_leitor`).
        senha_leitor: senha do leitor; nunca vai ao log.
    """
    if conexao.info.transaction_status != TransactionStatus.IDLE:
        # Com transação aberta, `transaction()` viraria savepoint e nada seria confirmado.
        raise ErroDeSemeio("a conexão do semeio precisa estar sem transação aberta")
    tabelas = TABELAS_DO_BANCO[banco]
    carregadas: dict[str, int] = {}
    with conexao.transaction():
        for tabela in tabelas:
            _criar_tabela(conexao, tabela)
        conexao.execute(sql.SQL("TRUNCATE {}").format(sql.SQL(", ").join(map(sql.Identifier, tabelas))))
        for tabela in tabelas:
            carregadas[tabela] = _carregar(conexao, tabela, estado[(banco, tabela)])
        _liberar_leitura(conexao, tabelas, leitor, senha_leitor)
    log.info("banco semeado: %s %s", banco, carregadas)
    return carregadas


def semear(
    conexoes: Mapping[str, Connection],
    estado: Mapping[tuple[str, str], pl.DataFrame],
    ambiente: str,
    senha_leitor: str,
) -> dict[str, dict[str, int]]:
    """Semeia cada banco com a conexão dele e devolve as linhas carregadas por banco e tabela.

    Cria só o leitor do ambiente (`prod` ou `homologacao`), ou renova a senha dele se já existe.
    """
    leitor = nome_do_leitor(ambiente)
    return {banco: semear_banco(conexao, banco, estado, leitor, senha_leitor) for banco, conexao in conexoes.items()}

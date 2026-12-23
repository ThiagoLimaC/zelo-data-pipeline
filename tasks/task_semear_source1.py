"""Tarefa de semeio da source 1: grava o estado do gerador na réplica Postgres dos dois bancos.

Liga o gerador ao semeador e não decide regra. A data de referência entra por --data, então reexecutar com a mesma
data e a mesma opção dá o mesmo banco (`TRUNCATE` mais carga). Com --sem-defeitos grava o estado sem os defeitos
de qualidade plantados. Falha devolve código diferente de zero, sem valor de campo no log.

Variáveis de ambiente (o ECS injeta as senhas pelo bloco `secrets`):
  SOURCE1_HOST, SOURCE1_MESTRE_USUARIO, SOURCE1_MESTRE_SENHA, SOURCE1_AMBIENTE (`prod` ou `homologacao`) e
  SOURCE1_LEITOR_SENHA; opcionais: SOURCE1_PORTA (5432) e SOURCE1_SSLMODE (require). Cria só o leitor do ambiente,
  ou renova a senha dele se o papel já existe.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Mapping
from datetime import date

import psycopg
from psycopg import Connection

from zelo_pipeline.adapters import gerador_source1, semeador_postgres

log = logging.getLogger("task_semear_source1")

VARIAVEIS = (
    "SOURCE1_HOST",
    "SOURCE1_MESTRE_USUARIO",
    "SOURCE1_MESTRE_SENHA",
    "SOURCE1_AMBIENTE",
    "SOURCE1_LEITOR_SENHA",
)
SEMENTE_PADRAO = 42
BANCO_ADMINISTRATIVO = "postgres"


def ler_data(texto: str) -> date:
    """Converte AAAA-MM-DD na data de referência, ou levanta ValueError."""
    return date.fromisoformat(texto)


def ler_leitor(ambiente: Mapping[str, str]) -> tuple[str, str]:
    """Devolve o ambiente e a senha do leitor dele, antes de abrir conexão.

    Só os nomes das variáveis ausentes vão na mensagem, nunca os valores; o ambiente inválido é recusado por
    `nome_do_leitor`, a dona da regra.
    """
    if faltando := [nome for nome in VARIAVEIS if not ambiente.get(nome)]:
        raise semeador_postgres.ErroDeSemeio(f"Variáveis ausentes: {', '.join(faltando)}")
    semeador_postgres.nome_do_leitor(ambiente["SOURCE1_AMBIENTE"])
    return ambiente["SOURCE1_AMBIENTE"], ambiente["SOURCE1_LEITOR_SENHA"]


def _porta(ambiente: Mapping[str, str]) -> int:
    texto = ambiente.get("SOURCE1_PORTA", "5432")
    if not texto.isdigit():
        raise semeador_postgres.ErroDeSemeio("SOURCE1_PORTA inválida")
    return int(texto)


def conectar(ambiente: Mapping[str, str], banco: str) -> Connection:
    """Abre a conexão do usuário mestre ao banco da source 1."""
    return psycopg.connect(
        host=ambiente["SOURCE1_HOST"],
        port=_porta(ambiente),
        dbname=banco,
        user=ambiente["SOURCE1_MESTRE_USUARIO"],
        password=ambiente["SOURCE1_MESTRE_SENHA"],
        sslmode=ambiente.get("SOURCE1_SSLMODE", "require"),
        connect_timeout=10,
    )


def criar_bancos(ambiente: Mapping[str, str]) -> None:
    """Cria os bancos da source 1 que faltam, conectando no `postgres`, o único banco de um RDS recém-criado."""
    conexao = conectar(ambiente, BANCO_ADMINISTRATIVO)
    try:
        semeador_postgres.garantir_bancos(conexao, tuple(semeador_postgres.TABELAS_DO_BANCO))
    finally:
        conexao.close()


def executar(
    data: date,
    semente: int,
    conexoes: Mapping[str, Connection],
    nome_do_ambiente: str,
    senha_leitor: str,
    com_defeitos: bool = True,
) -> dict[str, dict[str, int]]:
    """Gera o estado da data e o grava nos bancos; devolve as linhas carregadas por banco e tabela."""
    log.info("semeio data=%s modo=%s", data.isoformat(), "com defeitos" if com_defeitos else "sem defeitos")
    estado = gerador_source1.estado_em(semente, data, com_defeitos=com_defeitos)
    return semeador_postgres.semear(conexoes, estado, nome_do_ambiente, senha_leitor)


def main(argv: list[str] | None = None, ambiente: Mapping[str, str] | None = None) -> int:
    """Lê a data, monta as conexões a partir do ambiente e semeia; devolve 0 no sucesso e 1 na falha."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("--data", required=True, type=ler_data, help="data de referência, AAAA-MM-DD")
    analisador.add_argument("--semente", type=int, default=SEMENTE_PADRAO, help="semente do gerador")
    analisador.add_argument("--sem-defeitos", action="store_true", help="grava o estado sem os defeitos plantados")
    args = analisador.parse_args(argv)
    ambiente = os.environ if ambiente is None else ambiente

    conexoes: dict[str, Connection] = {}
    try:
        nome_do_ambiente, senha_leitor = ler_leitor(ambiente)
        criar_bancos(ambiente)
        for banco in semeador_postgres.TABELAS_DO_BANCO:
            conexoes[banco] = conectar(ambiente, banco)
        executar(args.data, args.semente, conexoes, nome_do_ambiente, senha_leitor, not args.sem_defeitos)
    except semeador_postgres.ErroDeSemeio as erro:
        # Só este erro tem mensagem controlada (nomes de variável, de tabela e de leitor); o resto loga só o tipo.
        log.error("semeio falhou: %s", erro)
        return 1
    except Exception as erro:
        # A mensagem do driver pode trazer valor de linha; só o tipo do erro vai ao log.
        log.error("semeio falhou: %s", type(erro).__name__)
        return 1
    finally:
        for conexao in conexoes.values():
            conexao.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

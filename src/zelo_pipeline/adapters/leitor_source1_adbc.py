"""Leitor da réplica Postgres da source 1 pelo ADBC: lê a janela de cada tabela em Arrow e entrega Polars.

Uma conexão por banco em REPEATABLE READ, sem commit: as tabelas do mesmo banco saem da mesma foto. Não valida o
contrato nem mascara: isso é da borda.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from datetime import date
from typing import Any
from urllib.parse import quote

import adbc_driver_postgresql.dbapi as adbc
import polars as pl
import pyarrow as pa

from zelo_pipeline.adapters.gerador_source1 import BANCO_DA_TABELA
from zelo_pipeline.domain import contrato
from zelo_pipeline.ports.leitor_de_lote import LeitorDeLote

log = logging.getLogger("leitor_source1_adbc")

# O libpq separa as opções por espaço, então o espaço do valor leva a barra invertida (e o URI, o `%5C`).
_ISOLAMENTO_NA_URI = "options=-c%20default_transaction_isolation%3Drepeatable%5C%20read"
_ISOLAMENTO = "repeatable read"
_IDENTIFICADOR = re.compile(r"^[a-z_][a-z0-9_]*$")


class ErroDeLeitura(RuntimeError):
    """Falha ao ler a réplica, com mensagem controlada: só o nome da tabela e o tipo da exceção do driver."""


def uri_do_banco(host: str, porta: int, banco: str, usuario: str, senha: str, sslmode: str | None = None) -> str:
    """Monta o URI de um banco da réplica com o isolamento REPEATABLE READ fixado na conexão.

    `sslmode` entra no URI quando informado; sem ele vale o padrão do libpq. O URI leva a senha: quem o recebe o
    guarda só em memória e nunca o loga.
    """
    credencial = f"{quote(usuario, safe='')}:{quote(senha, safe='')}"
    parametros = _ISOLAMENTO_NA_URI if sslmode is None else f"{_ISOLAMENTO_NA_URI}&sslmode={quote(sslmode, safe='')}"
    return f"postgresql://{credencial}@{host}:{porta}/{quote(banco, safe='')}?{parametros}"


def inicio_da_janela_de_pagamentos(data: date) -> date:
    """Devolve o primeiro dia do mês anterior ao da data: a janela de pagamentos cobre o mês anterior e o corrente."""
    return date(data.year - 1, 12, 1) if data.month == 1 else date(data.year, data.month - 1, 1)


def _identificador(nome: str) -> str:
    """Entre aspas o nome de tabela ou coluna do contrato; nome fora do padrão do projeto aborta."""
    if not _IDENTIFICADOR.fullmatch(nome):
        raise ValueError("nome de tabela ou de coluna fora do padrão do contrato")
    return f'"{nome}"'


def consulta_da_tabela(odcs: dict[str, Any], tabela: str, data: date) -> tuple[str, list[date]]:
    """Monta o SQL da janela da tabela na data de processamento e os parâmetros dele.

    Lê só as colunas que o contrato declara, ordenadas pela chave em ordem de byte, para a mesma entrada dar o mesmo
    lote. Linha com nulo na coluna da janela entra, para o contrato abortar o lote em vez de ela sumir em silêncio.
    """
    colunas = ", ".join(_identificador(c) for c in contrato.colunas_da_source(odcs, tabela))
    chave = ", ".join(f'{_identificador(c)} COLLATE "C"' for c in contrato.chave_da_source(odcs, tabela))
    nome = _identificador(tabela)
    janelas: dict[str, tuple[str, list[date]]] = {
        "contratos": ("", []),
        "parcelas": (""" WHERE "situacao" IS NULL OR "situacao" <> 'paga'""", []),
        "pagamentos": (
            """ WHERE "data_pagamento" IS NULL OR ("data_pagamento" >= $1 AND "data_pagamento" <= $2)""",
            [inicio_da_janela_de_pagamentos(data), data],
        ),
    }
    filtro, parametros = janelas[tabela]
    return f"SELECT {colunas} FROM {nome}{filtro} ORDER BY {chave}", parametros


def _para_polars(dados: pa.Table, tipos: Mapping[str, pl.DataType]) -> pl.DataFrame:
    """Converte a tabela Arrow em Polars nos tipos do contrato, sem tocar na coluna de tipo divergente.

    O NUMERIC do Postgres chega como extensão opaca de texto, que o Polars não converte: a coluna é desembrulhada e
    vira o tipo do contrato (`number`). O inteiro de 16 ou 32 bits se alarga para o do contrato. A coluna de outro
    tipo fica como veio, e a validação de borda a recusa.
    """
    colunas, conversoes = {}, {}
    for campo, coluna in zip(dados.schema, dados.columns, strict=True):
        tipo_do_contrato = tipos.get(campo.name)
        if isinstance(campo.type, pa.BaseExtensionType):
            coluna = pa.chunked_array([parte.storage for parte in coluna.chunks], type=campo.type.storage_type)
            if tipo_do_contrato == pl.Float64:
                conversoes[campo.name] = pl.Float64
        elif pa.types.is_integer(campo.type) and tipo_do_contrato == pl.Int64:
            conversoes[campo.name] = pl.Int64
        colunas[campo.name] = coluna
    return pl.from_arrow(pa.table(colunas)).cast(conversoes)


class LeitorSource1Adbc(LeitorDeLote):
    """Lê as tabelas da source 1 da réplica; use como gerenciador de contexto para fechar as conexões.

    Cada banco abre uma conexão na primeira leitura e a mantém em transação até `fechar`, que faz `rollback`: as
    tabelas do mesmo banco (contratos e parcelas) saem do mesmo instante, e uma segunda leitura da mesma tabela
    devolve o mesmo lote. Não há retry: repetir a leitura depois de uma queda tiraria outra foto do banco.
    """

    def __init__(self, uris: Mapping[str, str], odcs: dict[str, Any]) -> None:
        """Recebe o URI de cada banco (`uri_do_banco`) e o contrato; guarda os URIs só em memória."""
        self._uris = dict(uris)
        self._odcs = odcs
        self._conexoes: dict[str, Any] = {}

    def __enter__(self) -> LeitorSource1Adbc:
        return self

    def __exit__(self, *_: object) -> None:
        self.fechar()

    def ler(self, tabela: str, data: date) -> pl.DataFrame:
        """Lê a janela da tabela na data de processamento, nos tipos do contrato e ordenada pela chave.

        Raises:
            ValueError: se a tabela não é da source 1.
            ErroDeLeitura: se a conexão ou a leitura falha; a mensagem só traz o tipo da exceção do driver.
        """
        if tabela not in BANCO_DA_TABELA:
            raise ValueError(f"tabela {tabela} não é da source 1")
        consulta, parametros = consulta_da_tabela(self._odcs, tabela, data)
        try:
            conexao = self._conexao(BANCO_DA_TABELA[tabela])
            with conexao.cursor() as cursor:
                cursor.execute(consulta, parameters=parametros or None)
                dados = cursor.fetch_arrow_table()
            lote = _para_polars(dados, contrato.tipos_polars(self._odcs, tabela))
        except ErroDeLeitura:
            raise
        except Exception as erro:
            # A mensagem do driver pode trazer valor de linha ou endereço do banco: só o tipo vai ao log e à exceção.
            # A exceção nova é levantada fora do `except`, para a original não ficar em `__context__`.
            tipo_do_erro = type(erro).__name__
        else:
            log.info("leitura da tabela %s na data %s: %d registros", tabela, data, lote.height)
            return lote
        log.error("falha ao ler a tabela %s: %s", tabela, tipo_do_erro)
        raise ErroDeLeitura(f"falha ao ler a tabela {tabela}: {tipo_do_erro}")

    def fechar(self) -> None:
        """Desfaz a transação de cada banco e fecha as conexões; pode ser chamado mais de uma vez."""
        while self._conexoes:
            banco, conexao = self._conexoes.popitem()
            try:
                conexao.rollback()
            except Exception as erro:
                log.warning("rollback do banco %s falhou: %s", banco, type(erro).__name__)
            try:
                conexao.close()
            except Exception as erro:
                log.warning("fechamento do banco %s falhou: %s", banco, type(erro).__name__)

    def _conexao(self, banco: str) -> Any:
        """Devolve a conexão do banco, aberta na primeira leitura, depois de conferir o isolamento."""
        if banco not in self._conexoes:
            conexao = adbc.connect(self._uris[banco])
            try:
                with conexao.cursor() as cursor:
                    cursor.execute("SELECT current_setting('transaction_isolation')")
                    isolamento = cursor.fetch_arrow_table().column(0)[0].as_py()
                if isolamento != _ISOLAMENTO:
                    raise ErroDeLeitura(f"o banco {banco} não leu com o isolamento {_ISOLAMENTO}")
            except BaseException:
                conexao.close()
                raise
            self._conexoes[banco] = conexao
        return self._conexoes[banco]

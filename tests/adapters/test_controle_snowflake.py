"""Testes do adaptador do controle de sources: cursor falso que guarda o SQL, sem Snowflake."""

from datetime import date

import pytest

from zelo_pipeline.adapters.controle_snowflake import ControleSnowflake
from zelo_pipeline.ports.controle import Estado, EstadoDaSource

BANCO = "ZELO_HOMOLOGACAO"
MAIO = date(2026, 5, 1)
ESTADO = EstadoDaSource("source1", MAIO, Estado.RECEBIDA, date(2026, 5, 31), 26)
FILTRO = "WHERE source = 'source1' AND mes_referencia = '2026-05-01'"


class CursorFalso:
    def __init__(self, conexao):
        self._conexao = conexao

    def execute(self, sql):
        self._conexao.comandos.append(sql)
        if self._conexao.falha_em and sql.startswith(self._conexao.falha_em):
            raise RuntimeError("falha simulada")

    def fetchall(self):
        return self._conexao.linhas

    def close(self):
        pass


class ConexaoFalsa:
    def __init__(self, linhas=(), falha_em=None):
        self.comandos: list[str] = []
        self.linhas = list(linhas)
        self.falha_em = falha_em

    def cursor(self):
        return CursorFalso(self)


@pytest.mark.parametrize(("linhas", "esperada"), [([], None), ([(date(2026, 5, 31),)], date(2026, 5, 31))])
def test_data_esperada_le_a_linha_da_source_no_mes(linhas, esperada):
    conexao = ConexaoFalsa(linhas)
    assert ControleSnowflake(conexao, BANCO).data_esperada("source1", MAIO) == esperada
    assert conexao.comandos == [f"SELECT data_esperada FROM {BANCO}.CONTROLE.SOURCES {FILTRO}"]


def test_gravar_substitui_a_linha_numa_transacao():
    conexao = ConexaoFalsa()
    ControleSnowflake(conexao, BANCO).gravar(ESTADO)
    assert conexao.comandos == [
        "BEGIN",
        f"DELETE FROM {BANCO}.CONTROLE.SOURCES {FILTRO}",
        f"INSERT INTO {BANCO}.CONTROLE.SOURCES "
        "(source, mes_referencia, estado, data_esperada, dias_faltantes, atualizado_em) "
        "SELECT 'source1', '2026-05-01', 'recebida', '2026-05-31', 26, SYSDATE()",
        "COMMIT",
    ]


def test_falha_no_insert_desfaz_o_delete():
    conexao = ConexaoFalsa(falha_em="INSERT")
    with pytest.raises(RuntimeError):
        ControleSnowflake(conexao, BANCO).gravar(ESTADO)
    assert conexao.comandos[-1] == "ROLLBACK" and "COMMIT" not in conexao.comandos


def test_nome_de_source_fora_do_padrao_nao_vira_sql():
    conexao = ConexaoFalsa()
    with pytest.raises(ValueError):
        ControleSnowflake(conexao, BANCO).data_esperada("x' OR '1'='1", MAIO)
    assert conexao.comandos == []

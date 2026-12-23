"""Testes da quarentena com uma source de prefixo: os comandos usam as relações `SOURCE1_` da source 1."""

from datetime import date

import pytest

from zelo_pipeline.adapters.quarentena_snowflake import QuarentenaSnowflake
from zelo_pipeline.domain import contrato

DATA = date(2026, 1, 31)
BANCO = "ZELO_HOMOLOGACAO"
REPROVADA = ["saldo_devedor_nao_negativo"]
CHAVE = ["chave_duplicada_conflitante"]


class CursorFalso:
    def __init__(self, comandos):
        self._comandos = comandos
        self.rowcount = 1

    def execute(self, sql):
        self._comandos.append(sql)

    def close(self):
        pass


class ConexaoFalsa:
    def __init__(self):
        self.comandos: list[str] = []

    def cursor(self):
        return CursorFalso(self.comandos)


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml"))


def test_atualizar_pede_o_refresh_das_externas_da_source1(odcs):
    conexao = ConexaoFalsa()
    QuarentenaSnowflake(conexao, odcs, BANCO).atualizar_particao("contratos", DATA)
    assert conexao.comandos == [
        "ALTER EXTERNAL TABLE ZELO_HOMOLOGACAO.TRATADA.BRUTA_SOURCE1_CONTRATOS REFRESH 'data=2026-01-31/'",
        "ALTER EXTERNAL TABLE ZELO_HOMOLOGACAO.TRATADA.REJEITADOS_SOURCE1_CONTRATOS REFRESH 'data=2026-01-31/'",
    ]


def test_substituir_apaga_e_grava_na_quarentena_da_source1(odcs):
    conexao = ConexaoFalsa()
    QuarentenaSnowflake(conexao, odcs, BANCO).substituir_particao("contratos", DATA, REPROVADA, REPROVADA)
    _, apaga, reprovados, rejeitados, _, mede, _ = conexao.comandos
    assert apaga == "DELETE FROM ZELO_HOMOLOGACAO.QUARENTENA.SOURCE1_CONTRATOS WHERE data_particao = '2026-01-31'"
    assert reprovados.startswith("INSERT INTO ZELO_HOMOLOGACAO.QUARENTENA.SOURCE1_CONTRATOS (banco, id_contrato, ")
    assert "FROM ZELO_HOMOLOGACAO.TRATADA.BRUTA_SOURCE1_CONTRATOS b" in reprovados
    assert "FROM ZELO_HOMOLOGACAO.TRATADA.REJEITADOS_SOURCE1_CONTRATOS b" in rejeitados
    assert "SELECT 'source1', 'contratos', '2026-01-31', " in mede
    assert "FROM ZELO_HOMOLOGACAO.TRATADA.BRUTA_SOURCE1_CONTRATOS WHERE" in mede


def test_chave_conflitante_compara_dentro_da_bruta_da_source1(odcs):
    conexao = ConexaoFalsa()
    QuarentenaSnowflake(conexao, odcs, BANCO).substituir_particao("parcelas", DATA, CHAVE, CHAVE)
    insercao = conexao.comandos[2]
    assert "(banco, id_parcela) IN (SELECT banco, id_parcela FROM " in insercao
    assert "SELECT banco, id_parcela FROM ZELO_HOMOLOGACAO.TRATADA.BRUTA_SOURCE1_PARCELAS WHERE" in insercao

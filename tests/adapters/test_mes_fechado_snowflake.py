"""Testes dos adaptadores do mês fechado: cursor falso que guarda o SQL, sem Snowflake nem credencial."""

from datetime import date

import pytest

from zelo_pipeline.adapters.mes_fechado_snowflake import EliminadorSnowflake, OrigemSnowflake
from zelo_pipeline.domain import contrato, mes_fechado

BANCO = "ZELO_HOMOLOGACAO"
PERIODO = mes_fechado.periodo_do_mes(date(2026, 1, 20))
FILTRO = "data_particao >= '2026-01-01' AND data_particao < '2026-02-01'"


class CursorFalso:
    def __init__(self, conexao):
        self._conexao = conexao
        self.description = None
        self.rowcount = 0

    def execute(self, sql):
        self._conexao.comandos.append(sql)
        if self._conexao.falha_em and sql.startswith(self._conexao.falha_em):
            raise RuntimeError("falha simulada")
        self.rowcount = self._conexao.afetadas
        self.description = [("x",)] if sql.startswith(("SELECT", "COPY", "UPDATE")) else None
        self._linhas = self._conexao.respostas.pop(0) if self.description and self._conexao.respostas else []

    def fetchall(self):
        return self._linhas

    def close(self):
        pass


class ConexaoFalsa:
    def __init__(self, respostas=None, afetadas=0, falha_em=None):
        self.comandos: list[str] = []
        self.respostas = list(respostas or [])
        self.afetadas = afetadas
        self.falha_em = falha_em

    def cursor(self):
        return CursorFalso(self)


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO)


def test_niveis_sao_mart_par_e_uma_quarentena_por_tabela(odcs):
    assert OrigemSnowflake(ConexaoFalsa(), odcs, BANCO).niveis() == [
        "mart_n0_contratos",
        "int_contrato_parcelas",
        "quarentena_contratos",
        "quarentena_parcelas",
    ]


def test_descarregar_copia_o_mes_em_parquet_com_contagem_por_arquivo(odcs):
    conexao = ConexaoFalsa(
        respostas=[[("data_q_0_0_0.snappy.parquet", 900, 7), ("data_q_0_0_1.snappy.parquet", 500, 5)]]
    )
    origem = OrigemSnowflake(conexao, odcs, BANCO)
    arquivos = origem.descarregar("int_contrato_parcelas", "int_contrato_parcelas/mes=2026-01/v1/", PERIODO)
    assert [(a.nome, a.linhas) for a in arquivos] == [
        ("data_q_0_0_0.snappy.parquet", 7),
        ("data_q_0_0_1.snappy.parquet", 5),
    ]
    assert conexao.comandos == [
        f"COPY INTO @{BANCO}.TRATADA.STG_MES_FECHADO/int_contrato_parcelas/mes=2026-01/v1/ "
        f"FROM (SELECT * FROM {BANCO}.INT.INT_CONTRATO_PARCELAS WHERE {FILTRO}) "
        "FILE_FORMAT = (TYPE = PARQUET) HEADER = TRUE INCLUDE_QUERY_ID = TRUE DETAILED_OUTPUT = TRUE"
    ]


def test_quarentena_e_lida_pela_visao_sem_o_hmac(odcs):
    conexao = ConexaoFalsa(respostas=[[], []])
    origem = OrigemSnowflake(conexao, odcs, BANCO)
    origem.descarregar("quarentena_contratos", "quarentena_contratos/mes=2026-01/v1/", PERIODO)
    origem.descarregar("quarentena_parcelas", "quarentena_parcelas/mes=2026-01/v1/", PERIODO)
    assert f"FROM {BANCO}.QUARENTENA.MES_FECHADO_CONTRATOS WHERE" in conexao.comandos[0]
    assert f"FROM {BANCO}.QUARENTENA.MES_FECHADO_PARCELAS WHERE" in conexao.comandos[1]
    assert not any("cpf_hmac" in c or "QUARENTENA.CONTRATOS " in c for c in conexao.comandos)


def test_unload_sem_arquivo_devolve_lista_vazia(odcs):
    assert (
        OrigemSnowflake(ConexaoFalsa(respostas=[[]]), odcs, BANCO).descarregar(
            "mart_n0_contratos", "m/mes=2026-01/v1/", PERIODO
        )
        == []
    )


def test_prefixo_fora_do_formato_nao_chega_ao_sql(odcs):
    conexao = ConexaoFalsa()
    with pytest.raises(ValueError):
        OrigemSnowflake(conexao, odcs, BANCO).descarregar("mart_n0_contratos", "x'; DROP TABLE t; --/", PERIODO)
    assert conexao.comandos == []


def test_dias_cobertos_conta_as_particoes_distintas_do_mart(odcs):
    conexao = ConexaoFalsa(respostas=[[(5,)]])
    assert OrigemSnowflake(conexao, odcs, BANCO).dias_cobertos(PERIODO) == 5
    assert conexao.comandos == [
        f"SELECT COUNT(DISTINCT data_particao) FROM {BANCO}.MART_N0.MART_N0_CONTRATOS WHERE {FILTRO}"
    ]


def test_contar_filtra_o_mes(odcs):
    conexao = ConexaoFalsa(respostas=[[(12,)]])
    assert OrigemSnowflake(conexao, odcs, BANCO).contar("mart_n0_contratos", PERIODO) == 12
    assert conexao.comandos == [f"SELECT COUNT(*) FROM {BANCO}.MART_N0.MART_N0_CONTRATOS WHERE {FILTRO}"]


def test_restantes_olha_so_a_tabela_pessoal(odcs):
    conexao = ConexaoFalsa(respostas=[[(3,)]])
    assert EliminadorSnowflake(conexao, odcs, BANCO).restantes(PERIODO) == 3
    assert conexao.comandos == [
        f"SELECT COUNT(*) FROM {BANCO}.QUARENTENA.CONTRATOS WHERE cpf_hmac IS NOT NULL AND {FILTRO}"
    ]


def test_eliminar_zera_o_hmac_do_mes_numa_transacao(odcs):
    conexao = ConexaoFalsa(afetadas=4)
    assert EliminadorSnowflake(conexao, odcs, BANCO).eliminar(PERIODO) == 4
    assert conexao.comandos == [
        "BEGIN",
        f"UPDATE {BANCO}.QUARENTENA.CONTRATOS SET cpf_hmac = NULL WHERE cpf_hmac IS NOT NULL AND {FILTRO}",
        "COMMIT",
    ]


def test_falha_no_update_desfaz_a_transacao(odcs):
    conexao = ConexaoFalsa(falha_em="UPDATE")
    with pytest.raises(RuntimeError):
        EliminadorSnowflake(conexao, odcs, BANCO).eliminar(PERIODO)
    assert conexao.comandos[-1] == "ROLLBACK"

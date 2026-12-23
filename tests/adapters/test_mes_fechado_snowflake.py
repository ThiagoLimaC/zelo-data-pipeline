"""Testes dos adaptadores do mês fechado: cursor falso que guarda o SQL, sem Snowflake nem credencial."""

import logging
from datetime import date
from decimal import Decimal

import pytest

from zelo_pipeline.adapters.mes_fechado_snowflake import EliminadorSnowflake, OrigemSnowflake, sql_soma_de_hash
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


def test_eliminacao_da_source1_alcanca_a_quarentena_com_o_prefixo():
    odcs = contrato.carregar_contrato(contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml"))
    conexao = ConexaoFalsa(respostas=[[(0,)]])
    eliminador = EliminadorSnowflake(conexao, odcs, BANCO)

    eliminador.restantes(PERIODO)
    eliminador.eliminar(PERIODO)

    assert conexao.comandos == [
        f"SELECT COUNT(*) FROM {BANCO}.QUARENTENA.SOURCE1_CONTRATOS WHERE cpf_hmac IS NOT NULL AND {FILTRO}",
        "BEGIN",
        f"UPDATE {BANCO}.QUARENTENA.SOURCE1_CONTRATOS SET cpf_hmac = NULL WHERE cpf_hmac IS NOT NULL AND {FILTRO}",
        "COMMIT",
    ]


HASH_DA_LINHA = "TO_NUMBER(SUBSTR(SHA2(TO_JSON(OBJECT_CONSTRUCT(*)), 256), 1, 16), 'XXXXXXXXXXXXXXXX', 38, 0)"


class SomaDeHashTest:
    def test_sql_soma_o_hash_de_64_bits_de_cada_linha_do_mes(self):
        assert sql_soma_de_hash("BD.MART_N0.T", PERIODO) == (
            f"SELECT COALESCE(SUM({HASH_DA_LINHA}), 0) FROM BD.MART_N0.T WHERE {FILTRO}"
        )

    def test_sql_tira_as_colunas_fora_do_criterio_de_igual_do_objeto_hasheado(self):
        sql = sql_soma_de_hash("BD.MART_N0.T", PERIODO, fora_do_igual=("updated_at", "outra"))
        assert "SHA2(TO_JSON(OBJECT_DELETE(OBJECT_CONSTRUCT(*), 'UPDATED_AT', 'OUTRA')), 256)" in sql

    def test_sql_recusa_coluna_fora_do_formato(self):
        with pytest.raises(ValueError, match="coluna"):
            sql_soma_de_hash("BD.MART_N0.T", PERIODO, fora_do_igual=("x'); DROP TABLE t; --",))

    def test_sql_recusa_coluna_com_quebra_de_linha_no_fim(self):
        with pytest.raises(ValueError, match="coluna"):
            sql_soma_de_hash("BD.MART_N0.T", PERIODO, fora_do_igual=("updated_at\n",))

    def test_soma_de_hash_do_mart_le_a_mesma_relacao_do_copy_into(self, odcs):
        conexao = ConexaoFalsa(respostas=[[(123456789012345678901234,)]])
        origem = OrigemSnowflake(conexao, odcs, BANCO)
        assert origem.soma_de_hash("mart_n0_contratos", PERIODO) == 123456789012345678901234
        assert conexao.comandos == [sql_soma_de_hash(f"{BANCO}.MART_N0.MART_N0_CONTRATOS", PERIODO)]

    def test_soma_de_hash_da_quarentena_le_a_visao_sem_o_hmac(self, odcs):
        conexao = ConexaoFalsa(respostas=[[(0,)], [(0,)]])
        origem = OrigemSnowflake(conexao, odcs, BANCO)
        origem.soma_de_hash("quarentena_contratos", PERIODO)
        origem.soma_de_hash("quarentena_parcelas", PERIODO)
        assert f"FROM {BANCO}.QUARENTENA.MES_FECHADO_CONTRATOS WHERE" in conexao.comandos[0]
        assert f"FROM {BANCO}.QUARENTENA.MES_FECHADO_PARCELAS WHERE" in conexao.comandos[1]
        assert not any("cpf_hmac" in c or "QUARENTENA.CONTRATOS " in c for c in conexao.comandos)

    def test_soma_vem_como_inteiro_mesmo_quando_o_conector_devolve_decimal(self, odcs):
        conexao = ConexaoFalsa(respostas=[[(Decimal("18446744073709551615"),)]])
        assert OrigemSnowflake(conexao, odcs, BANCO).soma_de_hash("int_contrato_parcelas", PERIODO) == (
            18446744073709551615
        )

    def test_nivel_desconhecido_nao_chega_ao_sql(self, odcs):
        conexao = ConexaoFalsa()
        with pytest.raises(KeyError):
            OrigemSnowflake(conexao, odcs, BANCO).soma_de_hash("nivel_que_nao_existe", PERIODO)
        assert conexao.comandos == []

    def test_resultado_que_nao_e_numero_aborta_sem_o_valor_na_mensagem(self, odcs, caplog):
        conexao = ConexaoFalsa(respostas=[[("CANARIO_PESSOAL_DOCUMENTO",)]])
        with caplog.at_level(logging.DEBUG), pytest.raises(ValueError) as erro:
            OrigemSnowflake(conexao, odcs, BANCO).soma_de_hash("quarentena_contratos", PERIODO)
        assert "CANARIO_PESSOAL" not in str(erro.value)
        assert "CANARIO_PESSOAL" not in caplog.text
        assert "quarentena_contratos" in str(erro.value)

    def test_soma_nula_do_snowflake_vira_zero(self, odcs):
        conexao = ConexaoFalsa(respostas=[[(None,)]])
        assert OrigemSnowflake(conexao, odcs, BANCO).soma_de_hash("quarentena_parcelas", PERIODO) == 0

    def test_log_da_soma_traz_so_nivel_e_numero(self, odcs, caplog):
        conexao = ConexaoFalsa(respostas=[[(42,)]])
        with caplog.at_level(logging.INFO):
            OrigemSnowflake(conexao, odcs, BANCO).soma_de_hash("mart_n0_contratos", PERIODO)
        assert "nivel=mart_n0_contratos" in caplog.text and "soma=42" in caplog.text


class DiasComParticaoTest:
    def test_une_os_dias_do_mart_do_par_e_da_quarentena_sem_olhar_a_stg(self, odcs):
        conexao = ConexaoFalsa(respostas=[[(date(2026, 1, 3),), (date(2026, 1, 20),)]])
        assert OrigemSnowflake(conexao, odcs, BANCO).dias_com_particao(PERIODO) == [date(2026, 1, 3), date(2026, 1, 20)]
        (sql,) = conexao.comandos
        for relacao in (
            f"{BANCO}.MART_N0.MART_N0_CONTRATOS",
            f"{BANCO}.INT.INT_CONTRATO_PARCELAS",
            f"{BANCO}.QUARENTENA.MES_FECHADO_CONTRATOS",
            f"{BANCO}.QUARENTENA.MES_FECHADO_PARCELAS",
        ):
            assert f"SELECT data_particao FROM {relacao} WHERE {FILTRO}" in sql
        assert sql.startswith("SELECT DISTINCT data_particao FROM (") and sql.endswith(") ORDER BY data_particao")
        assert "STG" not in sql and "cpf_hmac" not in sql and "QUARENTENA.CONTRATOS " not in sql

    def test_mes_sem_particao_devolve_lista_vazia(self, odcs):
        assert OrigemSnowflake(ConexaoFalsa(respostas=[[]]), odcs, BANCO).dias_com_particao(PERIODO) == []

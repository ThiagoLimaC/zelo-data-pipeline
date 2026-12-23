"""Testes do adaptador da quarentena: cursor falso que guarda o SQL, sem Snowflake nem credencial."""

import logging
from datetime import date

import pytest
from log_sem_dado_pessoal import achar_dado_pessoal

from zelo_pipeline.adapters import quarentena_snowflake as q
from zelo_pipeline.adapters.quarentena_snowflake import QuarentenaSnowflake
from zelo_pipeline.domain import contrato

DATA = date(2026, 1, 20)
BANCO = "ZELO_HOMOLOGACAO"
REPROVADA = ["saldo_devedor_nao_negativo"]


class CursorFalso:
    def __init__(self, conexao):
        self._conexao = conexao

    def execute(self, sql):
        self._conexao.comandos.append(sql)
        if self._conexao.falha_em and sql.startswith(self._conexao.falha_em):
            raise RuntimeError("falha simulada")
        self.rowcount = self._conexao.linhas

    def close(self):
        pass


class ConexaoFalsa:
    def __init__(self, linhas=3, falha_em=None):
        self.comandos: list[str] = []
        self.linhas = linhas
        self.falha_em = falha_em

    def cursor(self):
        return CursorFalso(self)


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO)


def test_colunas_da_quarentena_levam_o_hmac_so_na_tabela_pessoal(odcs):
    assert q.colunas_quarentena(odcs, "contratos")[-3:] == ["id_substituto", "cpf_motivo", "cpf_hmac"]
    assert "cpf_hmac" not in q.colunas_quarentena(odcs, "parcelas")


def test_atualizar_pede_o_refresh_da_particao_na_bruta_e_nos_rejeitados(odcs):
    conexao = ConexaoFalsa()
    QuarentenaSnowflake(conexao, odcs, BANCO).atualizar_particao("contratos", DATA)
    assert conexao.comandos == [
        "ALTER EXTERNAL TABLE ZELO_HOMOLOGACAO.TRATADA.BRUTA_CONTRATOS REFRESH 'data=2026-01-20/'",
        "ALTER EXTERNAL TABLE ZELO_HOMOLOGACAO.TRATADA.REJEITADOS_CONTRATOS REFRESH 'data=2026-01-20/'",
    ]


def test_tabela_sem_coluna_pessoal_nao_tem_rejeitados(odcs):
    conexao = ConexaoFalsa()
    quarentena = QuarentenaSnowflake(conexao, odcs, BANCO)
    quarentena.atualizar_particao("parcelas", DATA)
    assert conexao.comandos == [
        "ALTER EXTERNAL TABLE ZELO_HOMOLOGACAO.TRATADA.BRUTA_PARCELAS REFRESH 'data=2026-01-20/'"
    ]
    conexao.comandos.clear()
    assert quarentena.substituir_particao("parcelas", DATA, [], []) == {"rejeitados": 0}
    assert not [c for c in conexao.comandos if "REJEITADOS" in c]


def test_substituir_apaga_a_particao_e_insere_na_mesma_transacao(odcs):
    conexao = ConexaoFalsa(linhas=2)
    entraram = QuarentenaSnowflake(conexao, odcs, BANCO).substituir_particao("contratos", DATA, REPROVADA, REPROVADA)
    assert entraram == {"saldo_devedor_nao_negativo": 2, "rejeitados": 2}
    comandos = conexao.comandos
    assert comandos[0] == "BEGIN"
    assert comandos[1] == "DELETE FROM ZELO_HOMOLOGACAO.QUARENTENA.CONTRATOS WHERE data_particao = '2026-01-20'"
    assert comandos[-1] == "COMMIT"
    assert len(comandos) == 7


def test_reprovados_entram_sem_hmac(odcs):
    conexao = ConexaoFalsa()
    QuarentenaSnowflake(conexao, odcs, BANCO).substituir_particao("contratos", DATA, REPROVADA, REPROVADA)
    sql = conexao.comandos[2]
    assert sql.startswith("INSERT INTO ZELO_HOMOLOGACAO.QUARENTENA.CONTRATOS (")
    assert "NULL, data_particao, 'saldo_devedor_nao_negativo', 1 FROM ZELO_HOMOLOGACAO.TRATADA.BRUTA_CONTRATOS b" in sql
    assert sql.endswith("AND saldo_devedor < 0")


def test_rejeitados_trazem_o_hmac_da_tabela_externa(odcs):
    conexao = ConexaoFalsa()
    QuarentenaSnowflake(conexao, odcs, BANCO).substituir_particao("contratos", DATA, [], [])
    sql = conexao.comandos[2]
    assert (
        "cpf_hmac, data_particao, 'cpf_formato_valido', 1 FROM ZELO_HOMOLOGACAO.TRATADA.REJEITADOS_CONTRATOS b" in sql
    )
    assert "NULL" not in sql


@pytest.mark.parametrize("regra", ["cpf_formato_valido", "regra_que_nao_existe"])
def test_regra_que_a_bruta_nao_mede_aborta_sem_apagar(odcs, regra):
    conexao = ConexaoFalsa()
    with pytest.raises(ValueError, match="não mede"):
        QuarentenaSnowflake(conexao, odcs, BANCO).substituir_particao("contratos", DATA, [regra], [regra])
    assert conexao.comandos == []


def test_falha_no_insert_desfaz_a_transacao(odcs):
    conexao = ConexaoFalsa(falha_em="INSERT")
    with pytest.raises(RuntimeError):
        QuarentenaSnowflake(conexao, odcs, BANCO).substituir_particao(
            "contratos", DATA, ["cpf_presente"], ["cpf_presente"]
        )
    assert conexao.comandos[-1] == "ROLLBACK"
    assert "COMMIT" not in conexao.comandos


def test_log_so_traz_contagens(odcs, caplog):
    with caplog.at_level(logging.DEBUG):
        QuarentenaSnowflake(ConexaoFalsa(), odcs, BANCO).substituir_particao(
            "contratos", DATA, ["cpf_presente"], ["cpf_presente"]
        )
    assert "'cpf_presente': 3" in caplog.text
    assert achar_dado_pessoal(caplog.text) == []


def test_a_medicao_entra_na_mesma_transacao_com_as_regras_o_total_e_o_instante(odcs):
    conexao = ConexaoFalsa()
    medidas = ["saldo_devedor_nao_negativo", "cpf_presente"]
    QuarentenaSnowflake(conexao, odcs, BANCO).substituir_particao("contratos", DATA, [], medidas)
    *_, apaga, mede, fim = conexao.comandos
    assert fim == "COMMIT"
    assert apaga == (
        "DELETE FROM ZELO_HOMOLOGACAO.QUARENTENA.MEDICOES "
        "WHERE source = 'zelo_sintetico' AND tabela = 'contratos' AND data_particao = '2026-01-20'"
    )
    assert mede == (
        "INSERT INTO ZELO_HOMOLOGACAO.QUARENTENA.MEDICOES (source, tabela, data_particao, regras, total, medida_em) "
        "SELECT 'zelo_sintetico', 'contratos', '2026-01-20', "
        "'saldo_devedor_nao_negativo:1,cpf_presente:1,cpf_formato_valido:1', "
        "(SELECT COUNT(*) FROM ZELO_HOMOLOGACAO.TRATADA.BRUTA_CONTRATOS WHERE data_particao = '2026-01-20') + "
        "(SELECT COUNT(*) FROM ZELO_HOMOLOGACAO.TRATADA.REJEITADOS_CONTRATOS WHERE data_particao = '2026-01-20'), "
        "SYSDATE()"
    )


def test_tabela_sem_coluna_pessoal_mede_so_a_bruta(odcs):
    conexao = ConexaoFalsa()
    medidas = ["situacao_no_dominio"]
    QuarentenaSnowflake(conexao, odcs, BANCO).substituir_particao("parcelas", DATA, [], medidas)
    mede = conexao.comandos[-2]
    assert "'situacao_no_dominio:1', (SELECT COUNT(*) FROM ZELO_HOMOLOGACAO.TRATADA.BRUTA_PARCELAS " in mede
    assert "REJEITADOS" not in mede and "cpf_formato_valido" not in mede


def test_reprovada_fora_das_medidas_aborta_sem_apagar(odcs):
    conexao = ConexaoFalsa()
    with pytest.raises(ValueError, match="sem medição"):
        QuarentenaSnowflake(conexao, odcs, BANCO).substituir_particao("contratos", DATA, REPROVADA, [])
    assert conexao.comandos == []


def test_falha_ao_registrar_a_medicao_desfaz_a_quarentena(odcs):
    conexao = ConexaoFalsa(falha_em=f"INSERT INTO {BANCO}.QUARENTENA.MEDICOES")
    with pytest.raises(RuntimeError):
        QuarentenaSnowflake(conexao, odcs, BANCO).substituir_particao("contratos", DATA, REPROVADA, REPROVADA)
    assert conexao.comandos[-1] == "ROLLBACK"
    assert "COMMIT" not in conexao.comandos

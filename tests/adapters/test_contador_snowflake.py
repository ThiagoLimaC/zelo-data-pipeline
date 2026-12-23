"""Testes do contador de rejeitados: cursor falso com as linhas de cada consulta, sem Snowflake."""

from datetime import date, datetime

import pytest

from zelo_pipeline.adapters.contador_snowflake import ContadorSnowflake
from zelo_pipeline.domain import contrato
from zelo_pipeline.ports.contador_de_rejeitados import LoteGravado, Medicao, RejeitadosDaRegra

DATA = date(2026, 1, 31)
BANCO = "ZELO_HOMOLOGACAO"
FILTRO = "WHERE data_particao = '2026-01-31'"


class CursorFalso:
    def __init__(self, conexao):
        self._conexao = conexao
        self._linhas: list[tuple] = []

    def execute(self, sql):
        self._conexao.comandos.append(sql)
        self._linhas = self._conexao.respostas[sql]

    def fetchall(self):
        return self._linhas

    def close(self):
        self._conexao.fechados += 1


class ConexaoFalsa:
    """Responde só às consultas previstas: SQL diferente do esperado quebra o teste."""

    def __init__(self, respostas):
        self.respostas = respostas
        self.comandos: list[str] = []
        self.fechados = 0

    def cursor(self):
        return CursorFalso(self)


def _odcs(arquivo: str) -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO.with_name(arquivo))


def _respostas(quarentena: str, bruta: str, por_regra: list[tuple], total: int, rejeitados: str | None = None, n=0):
    respostas = {
        f"SELECT regra, COUNT(*) FROM {BANCO}.QUARENTENA.{quarentena} {FILTRO} GROUP BY regra": por_regra,
        f"SELECT COUNT(*) FROM {BANCO}.TRATADA.{bruta} {FILTRO}": [(total,)],
    }
    if rejeitados:
        respostas[f"SELECT COUNT(*) FROM {BANCO}.TRATADA.{rejeitados} {FILTRO}"] = [(n,)]
    return respostas


def test_conta_cada_regra_da_tabela_sobre_a_bruta_mais_os_rejeitados():
    conexao = ConexaoFalsa(
        _respostas(
            "SOURCE1_CONTRATOS",
            "BRUTA_SOURCE1_CONTRATOS",
            [("saldo_devedor_nao_negativo", 3), ("cpf_formato_valido", 2)],
            98,
            "REJEITADOS_SOURCE1_CONTRATOS",
            2,
        )
    )

    contagens = ContadorSnowflake(conexao, _odcs("source1.odcs.yaml"), BANCO).contar("contratos", DATA)

    assert contagens == [
        RejeitadosDaRegra("quantidade_parcelas_positiva", 0, 100),
        RejeitadosDaRegra("saldo_devedor_nao_negativo", 3, 100),
        RejeitadosDaRegra("status_no_dominio", 0, 100),
        RejeitadosDaRegra("chave_duplicada_conflitante", 0, 100),
        RejeitadosDaRegra("cpf_presente", 0, 100),
        RejeitadosDaRegra("cpf_formato_valido", 2, 100),
    ]
    assert conexao.fechados == len(conexao.comandos) == 3


def test_tabela_sem_coluna_pessoal_conta_so_a_bruta():
    conexao = ConexaoFalsa(_respostas("SOURCE1_PARCELAS", "BRUTA_SOURCE1_PARCELAS", [("situacao_no_dominio", 1)], 7))

    contagens = ContadorSnowflake(conexao, _odcs("source1.odcs.yaml"), BANCO).contar("parcelas", DATA)

    assert RejeitadosDaRegra("situacao_no_dominio", 1, 7) in contagens
    assert {c.total for c in contagens} == {7}


def test_sintetico_conta_nas_relacoes_sem_prefixo():
    conexao = ConexaoFalsa(_respostas("PARCELAS", "BRUTA_PARCELAS", [], 5))

    contagens = ContadorSnowflake(conexao, _odcs("zelo_sintetico.odcs.yaml"), BANCO).contar("parcelas", DATA)

    assert {(c.rejeitados, c.total) for c in contagens} == {(0, 5)}


def test_regra_da_quarentena_que_o_contrato_nao_tem_aborta():
    conexao = ConexaoFalsa(_respostas("SOURCE1_PARCELAS", "BRUTA_SOURCE1_PARCELAS", [("regra_antiga", 1)], 7))

    with pytest.raises(ValueError, match="regra_antiga"):
        ContadorSnowflake(conexao, _odcs("source1.odcs.yaml"), BANCO).contar("parcelas", DATA)


def test_atualizar_pede_o_refresh_das_externas_inteiras():
    bruta = f"ALTER EXTERNAL TABLE {BANCO}.TRATADA.BRUTA_SOURCE1_CONTRATOS REFRESH"
    rejeitados = f"ALTER EXTERNAL TABLE {BANCO}.TRATADA.REJEITADOS_SOURCE1_CONTRATOS REFRESH"
    conexao = ConexaoFalsa({bruta: [], rejeitados: []})

    ContadorSnowflake(conexao, _odcs("source1.odcs.yaml"), BANCO).atualizar("contratos")

    assert conexao.comandos == [bruta, rejeitados]
    assert conexao.fechados == 2


def _sql_das_datas(relacao: str, primeiro: str = "2026-02-01", ultimo: str = "2026-02-28") -> str:
    return (
        "SELECT DISTINCT TO_DATE(SPLIT_PART(SPLIT_PART(file_name, 'data=', 2), '/', 1)) AS data_particao "
        f"FROM TABLE({BANCO}.INFORMATION_SCHEMA.EXTERNAL_TABLE_FILES(TABLE_NAME => '{BANCO}.TRATADA.{relacao}')) "
        f"WHERE data_particao BETWEEN '{primeiro}' AND '{ultimo}'"
    )


def test_particoes_juntam_a_bruta_e_os_rejeitados_sem_repetir():
    # O lote do dia 15 foi todo rejeitado: sem os rejeitados ele sumiria da conta de uma carga em delta.
    conexao = ConexaoFalsa(
        {
            _sql_das_datas("BRUTA_SOURCE1_CONTRATOS"): [(date(2026, 2, 28),)],
            _sql_das_datas("REJEITADOS_SOURCE1_CONTRATOS"): [(date(2026, 2, 28),), (date(2026, 2, 15),)],
        }
    )

    datas = ContadorSnowflake(conexao, _odcs("source1.odcs.yaml"), BANCO).particoes("contratos", date(2026, 2, 10))

    assert datas == [date(2026, 2, 15), date(2026, 2, 28)]


SQL_DA_MEDICAO = (
    f"SELECT regras, total, medida_em FROM {BANCO}.QUARENTENA.MEDICOES "
    "WHERE source = 'source1' AND tabela = 'parcelas' AND data_particao = '2026-01-31'"
)
MEDIDA_EM = datetime(2026, 2, 1, 9, 0)


def test_medicao_le_as_regras_com_a_versao_o_total_e_o_instante():
    conexao = ConexaoFalsa({SQL_DA_MEDICAO: [("a:1,b:2", 7, MEDIDA_EM)]})

    medicao = ContadorSnowflake(conexao, _odcs("source1.odcs.yaml"), BANCO).medicao("parcelas", DATA)

    assert medicao == Medicao(frozenset({("a", 1), ("b", 2)}), 7, MEDIDA_EM)


def test_particao_sem_medicao_devolve_none():
    conexao = ConexaoFalsa({SQL_DA_MEDICAO: []})

    assert ContadorSnowflake(conexao, _odcs("source1.odcs.yaml"), BANCO).medicao("parcelas", DATA) is None


def _sql_da_gravacao(relacao: str) -> str:
    return (
        "SELECT CONVERT_TIMEZONE('UTC', MAX(last_modified))::TIMESTAMP_NTZ "
        f"FROM TABLE({BANCO}.INFORMATION_SCHEMA.EXTERNAL_TABLE_FILES(TABLE_NAME => '{BANCO}.TRATADA.{relacao}')) "
        "WHERE CONTAINS(file_name, 'data=2026-01-31/')"
    )


@pytest.mark.parametrize(
    ("da_bruta", "dos_rejeitados", "esperado"),
    [
        (datetime(2026, 1, 31, 8), datetime(2026, 1, 31, 9), datetime(2026, 1, 31, 9)),
        (datetime(2026, 1, 31, 8), None, datetime(2026, 1, 31, 8)),
        (None, None, None),
    ],
)
def test_lote_traz_o_total_e_o_arquivo_mais_novo_entre_a_bruta_e_os_rejeitados(da_bruta, dos_rejeitados, esperado):
    conexao = ConexaoFalsa(
        {
            _sql_da_gravacao("BRUTA_SOURCE1_CONTRATOS"): [(da_bruta,)],
            _sql_da_gravacao("REJEITADOS_SOURCE1_CONTRATOS"): [(dos_rejeitados,)],
            f"SELECT COUNT(*) FROM {BANCO}.TRATADA.BRUTA_SOURCE1_CONTRATOS {FILTRO}": [(8,)],
            f"SELECT COUNT(*) FROM {BANCO}.TRATADA.REJEITADOS_SOURCE1_CONTRATOS {FILTRO}": [(2,)],
        }
    )

    lote = ContadorSnowflake(conexao, _odcs("source1.odcs.yaml"), BANCO).lote("contratos", DATA)

    assert lote == LoteGravado(10, esperado)


def test_particoes_de_mes_de_31_dias_vao_ate_o_dia_31():
    sql = _sql_das_datas("BRUTA_SOURCE1_PARCELAS", "2026-01-01", "2026-01-31")
    conexao = ConexaoFalsa({sql: [(DATA,)]})

    datas = ContadorSnowflake(conexao, _odcs("source1.odcs.yaml"), BANCO).particoes("parcelas", date(2026, 1, 1))

    assert datas == [DATA]


def test_particao_de_arquivo_sem_linhas_e_listada_e_conta_zero():
    # O arquivo vazio está nos metadados e não devolve linha na externa: a data tem de sair dos arquivos.
    externa = f"{BANCO}.TRATADA.BRUTA_SOURCE1_PARCELAS"
    conexao = ConexaoFalsa(
        {
            _sql_das_datas("BRUTA_SOURCE1_PARCELAS", "2026-01-01", "2026-01-31"): [(DATA,)],
            _sql_da_gravacao("BRUTA_SOURCE1_PARCELAS"): [(MEDIDA_EM,)],
            f"SELECT COUNT(*) FROM {externa} {FILTRO}": [(0,)],
        }
    )
    contador = ContadorSnowflake(conexao, _odcs("source1.odcs.yaml"), BANCO)

    assert contador.particoes("parcelas", date(2026, 1, 1)) == [DATA]
    assert contador.lote("parcelas", DATA) == LoteGravado(0, MEDIDA_EM)

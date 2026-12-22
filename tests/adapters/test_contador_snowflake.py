"""Testes do contador de rejeitados: cursor falso com as linhas de cada consulta, sem Snowflake."""

from datetime import date

import pytest

from zelo_pipeline.adapters.contador_snowflake import ContadorSnowflake
from zelo_pipeline.domain import contrato
from zelo_pipeline.ports.contador_de_rejeitados import RejeitadosDaRegra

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

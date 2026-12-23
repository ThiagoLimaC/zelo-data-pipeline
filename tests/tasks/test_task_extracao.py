"""Testes da tarefa de extração: portas em memória, sem rede e sem credencial."""

import itertools
import logging
from datetime import date

import polars as pl
import pytest
import task_extracao
from adapters.test_gravador_em_memoria import GravadorEmMemoria
from adapters.test_mapa_em_memoria import MapaEmMemoria
from log_sem_dado_pessoal import achar_dado_pessoal

from zelo_pipeline.adapters.gerador_sintetico import Defeito, GeradorSintetico
from zelo_pipeline.domain import contrato, mascaramento
from zelo_pipeline.ports.leitor_de_lote import LeitorDeLote

DATA = date(2026, 1, 20)
CHAVE = b"chave-de-teste"
CPF_A = "52998224725"
CPF_A_PONTUADO = "529.982.247-25"
CPF_MALFORMADO_CANARIO = "CANARIO_PESSOAL_DOCUMENTO"


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO)


class LeitorFixo(LeitorDeLote):
    def __init__(self, lotes: dict[str, pl.DataFrame]):
        self._lotes = lotes

    def ler(self, tabela, data):
        return self._lotes[tabela]


def lote_contratos(cpfs):
    n = len(cpfs)
    return pl.DataFrame(
        {
            "id_contrato": [f"c{i}" for i in range(n)],
            "cpf_cliente": cpfs,
            "status": ["ativo"] * n,
            "data_origem": [date(2026, 1, 5)] * n,
            "valor_principal": [100.0] * n,
            "saldo_devedor": [50.0] * n,
        }
    )


def lote_parcelas(n=1):
    return pl.DataFrame(
        {
            "id_parcela": [f"p{i}" for i in range(n)],
            "id_contrato": ["c0"] * n,
            "situacao": ["aberta"] * n,
            "data_vencimento": [date(2026, 2, 5)] * n,
            "valor_devido": [10.0] * n,
        }
    )


def rodar(odcs, leitor, mapa=None):
    bruta, rejeitados = GravadorEmMemoria(), GravadorEmMemoria()
    resultado = task_extracao.executar(DATA, leitor, odcs, mapa or MapaEmMemoria(), CHAVE, bruta, rejeitados)
    return bruta, rejeitados, resultado


def avisos(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


def tudo_em_texto(gravador: GravadorEmMemoria) -> str:
    return " ".join(str(c) for lote in gravador.particoes.values() for linha in lote.rows() for c in linha)


class SepararTest:
    def test_malformado_vai_para_rejeitados_e_sem_hmac_na_bruta(self, odcs):
        lote = lote_contratos([CPF_A, "11111111111", None])
        mascarado = mascaramento.mascarar(lote, odcs, "contratos", MapaEmMemoria(), CHAVE)
        bruta, rejeitados = task_extracao.separar(mascarado)
        assert rejeitados["id_contrato"].to_list() == ["c1"]
        assert rejeitados["cpf_hmac"].null_count() == 0
        assert bruta["id_contrato"].to_list() == ["c0", "c2"]
        assert "cpf_hmac" not in bruta.columns
        assert bruta["cpf_motivo"].to_list() == [None, mascaramento.MOTIVO_AUSENTE]

    def test_tabela_sem_cpf_vai_inteira_para_a_bruta(self):
        bruta, rejeitados = task_extracao.separar(lote_parcelas(2))
        assert bruta.height == 2 and rejeitados.height == 0


class ExecutarTest:
    def test_fluxo_sintetico_grava_a_bruta_e_os_rejeitados_por_tabela(self, odcs):
        gerador = GeradorSintetico(semente=7)
        bruta, rejeitados, resultado = rodar(odcs, gerador)
        # O lote lido traz a duplicata exata: a deduplicação é do `int`, não da extração.
        lido = gerador.ler("contratos", DATA).height
        assert resultado["contratos"] == (lido - 1, 1)
        assert set(bruta.particoes) == {("contratos", DATA), ("parcelas", DATA)}
        assert set(rejeitados.particoes) == {("contratos", DATA)}
        assert resultado["parcelas"][1] == 0

    def test_a_bruta_nunca_leva_hmac_nem_cpf_em_claro(self, odcs):
        bruta, _, _ = rodar(odcs, GeradorSintetico(semente=7))
        for lote in bruta.particoes.values():
            assert "cpf_hmac" not in lote.columns and "cpf_cliente" not in lote.columns

    def test_reexecutar_com_a_mesma_data_da_o_mesmo_resultado(self, odcs):
        def uma_vez():
            mapa = MapaEmMemoria(gerar_id=iter(map(str, itertools.count())).__next__)
            return rodar(odcs, GeradorSintetico(semente=7), mapa)

        (b1, r1, _), (b2, r2, _) = uma_vez(), uma_vez()
        assert all(b1.particoes[k].equals(b2.particoes[k]) for k in b1.particoes)
        assert all(r1.particoes[k].equals(r2.particoes[k]) for k in r1.particoes)

    def test_violacao_de_contrato_aborta_sem_gravar_nenhum_dos_dois_lados(self, odcs):
        leitor = GeradorSintetico(semente=7, defeitos=frozenset({Defeito.COLUNA_OBRIGATORIA_AUSENTE}))
        bruta, rejeitados = GravadorEmMemoria(), GravadorEmMemoria()
        with pytest.raises(contrato.ContratoViolado):
            task_extracao.executar(DATA, leitor, odcs, MapaEmMemoria(), CHAVE, bruta, rejeitados)
        assert bruta.particoes == {} and rejeitados.particoes == {}

    def test_rejeitados_sem_registro_nao_sao_gravados(self, odcs):
        bruta, rejeitados, resultado = rodar(
            odcs, LeitorFixo({"contratos": lote_contratos([CPF_A]), "parcelas": lote_parcelas()})
        )
        assert ("contratos", DATA) in bruta.particoes and rejeitados.particoes == {}
        assert resultado["contratos"] == (1, 0)

    @pytest.mark.parametrize("tabela", ["contratos", "parcelas"])
    def test_tabela_sem_registro_grava_a_particao_vazia_com_as_colunas_publicadas_e_avisa(self, odcs, caplog, tabela):
        lotes = {"contratos": lote_contratos([CPF_A]), "parcelas": lote_parcelas()}
        lotes[tabela] = lotes[tabela].clear()
        with caplog.at_level(logging.INFO):
            bruta, rejeitados, resultado = rodar(odcs, LeitorFixo(lotes))
        assert bruta.particoes[(tabela, DATA)].height == 0
        assert bruta.particoes[(tabela, DATA)].columns == mascaramento.colunas_publicadas(odcs, tabela)
        assert resultado[tabela] == (0, 0) and rejeitados.particoes == {}
        assert avisos(caplog) == [f"source sem linhas tabela={tabela} data=2026-01-20"]

    def test_lote_todo_rejeitado_grava_a_bruta_vazia_e_nao_avisa(self, odcs, caplog):
        leitor = LeitorFixo({"contratos": lote_contratos([CPF_MALFORMADO_CANARIO]), "parcelas": lote_parcelas()})
        with caplog.at_level(logging.INFO):
            bruta, rejeitados, resultado = rodar(odcs, leitor)
        assert bruta.particoes[("contratos", DATA)].height == 0 and ("contratos", DATA) in rejeitados.particoes
        assert resultado["contratos"] == (0, 1)
        assert avisos(caplog) == []

    def test_reextrair_com_linhas_substitui_a_particao_vazia_e_o_inverso(self, odcs):
        bruta, rejeitados = GravadorEmMemoria(), GravadorEmMemoria()
        cheio = {"contratos": lote_contratos([CPF_A]), "parcelas": lote_parcelas()}
        vazio = {**cheio, "contratos": cheio["contratos"].clear()}

        def extrair(lotes):
            task_extracao.executar(DATA, LeitorFixo(lotes), odcs, MapaEmMemoria(), CHAVE, bruta, rejeitados)
            return bruta.particoes[("contratos", DATA)].height

        assert [extrair(vazio), extrair(cheio), extrair(vazio)] == [0, 1, 0]


class CanarioTest:
    """Teste com canário (guidelines, seção 4.6): o CPF não vai para log, exceção, bruta nem rejeitados."""

    def _cpfs_em_texto(self, texto: str) -> bool:
        return any(c in texto for c in (CPF_A, CPF_A_PONTUADO, CPF_MALFORMADO_CANARIO))

    def test_log_da_extracao_nao_carrega_o_cpf(self, odcs, caplog):
        leitor = LeitorFixo({"contratos": lote_contratos([CPF_A, CPF_MALFORMADO_CANARIO]), "parcelas": lote_parcelas()})
        with caplog.at_level(logging.DEBUG):
            bruta, rejeitados, _ = rodar(odcs, leitor)
        assert not self._cpfs_em_texto(caplog.text)
        assert achar_dado_pessoal(caplog.text) == []
        assert mascaramento._hmac(CHAVE, CPF_MALFORMADO_CANARIO) not in caplog.text

    def test_cpf_nao_chega_a_bruta_e_o_malformado_so_vira_hmac_nos_rejeitados(self, odcs):
        leitor = LeitorFixo({"contratos": lote_contratos([CPF_A, CPF_MALFORMADO_CANARIO]), "parcelas": lote_parcelas()})
        bruta, rejeitados, _ = rodar(odcs, leitor)
        assert not self._cpfs_em_texto(tudo_em_texto(bruta))
        assert not self._cpfs_em_texto(tudo_em_texto(rejeitados))
        assert mascaramento._hmac(CHAVE, CPF_MALFORMADO_CANARIO) not in tudo_em_texto(bruta)
        assert mascaramento._hmac(CHAVE, CPF_MALFORMADO_CANARIO) in tudo_em_texto(rejeitados)

    def test_mensagem_do_aborto_de_contrato_nao_carrega_o_cpf(self, odcs):
        quebrado = lote_contratos([CPF_A]).with_columns(pl.col("cpf_cliente").cast(pl.Int64))
        with pytest.raises(contrato.ContratoViolado) as erro:
            rodar(odcs, LeitorFixo({"contratos": quebrado, "parcelas": lote_parcelas()}))
        assert not self._cpfs_em_texto(str(erro.value))


class MontarBordasTest:
    def test_variavel_ausente_aborta_com_so_os_nomes(self):
        with pytest.raises(ValueError, match="BUCKET_MAPA") as erro:
            task_extracao.montar_bordas({"BUCKET_BRUTA": "b", "HMAC_CHAVE": "segredo-de-teste"})
        assert "segredo-de-teste" not in str(erro.value)

    def test_o_cliente_do_mapa_repete_so_pelo_botocore_com_tres_tentativas_totais(self, monkeypatch):
        import boto3

        configs = []
        monkeypatch.setattr(boto3, "client", lambda _servico, config: configs.append(config))
        ambiente = {nome: "valor-ficticio" for nome in task_extracao.VARIAVEIS}
        task_extracao.montar_bordas(ambiente)
        assert [c.retries for c in configs] == [{"mode": "standard", "total_max_attempts": 3}]

    def test_ler_data_aceita_iso_e_recusa_o_resto(self):
        assert task_extracao.ler_data("2026-01-20") == DATA
        with pytest.raises(ValueError):
            task_extracao.ler_data("20/01/2026")

"""Testes do adaptador do dlt sobre uma pasta local (o dlt grava igual no S3, sem rede aqui)."""

import logging
from datetime import date

import polars as pl
import pytest
from adapters.test_mapa_em_memoria import MapaEmMemoria
from fsspec.implementations.local import LocalFileSystem
from log_sem_dado_pessoal import achar_dado_pessoal

from zelo_pipeline.adapters.extrator_dlt import GravadorDlt
from zelo_pipeline.adapters.gerador_source1 import BANCO_DA_TABELA, GeradorSource1
from zelo_pipeline.domain import borda, contrato, mascaramento
from zelo_pipeline.ports.gravador_de_particao import GravadorDeParticao

DATA = date(2026, 1, 20)
# Data em que o gerador da source 1 entrega linha nas três tabelas.
DATA_COM_LINHAS = date(2026, 5, 20)
CANARIO = "CANARIO_PESSOAL_NOME"
TABELAS = ("contratos", "parcelas", "pagamentos")
ODCS = contrato.carregar_contrato(contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml"))


@pytest.fixture
def gravador(tmp_path):
    return GravadorDlt(f"file://{tmp_path}/bucket", dataset="dlt", pasta_de_estado=str(tmp_path / "estado"))


def parquets(tmp_path):
    return sorted(p.relative_to(tmp_path / "bucket") for p in (tmp_path / "bucket").rglob("*.parquet"))


def lote(valores=(1, 2)):
    return pl.DataFrame({"id": list(valores), "texto": ["a", None]})


class GravadorDltTest:
    def test_e_um_adaptador_da_porta(self, gravador):
        assert isinstance(gravador, GravadorDeParticao)

    def test_grava_na_chave_fixa_da_tabela_e_da_data(self, gravador, tmp_path):
        gravador.gravar("contratos", DATA, lote())
        assert [str(p) for p in parquets(tmp_path)] == ["dlt/contratos/data=2026-01-20/lote.parquet"]

    def test_o_parquet_tem_so_as_colunas_do_lote_e_o_mesmo_tipo(self, gravador, tmp_path):
        entrada = lote()
        gravador.gravar("contratos", DATA, entrada)
        lido = pl.read_parquet(tmp_path / "bucket/dlt/contratos/data=2026-01-20/lote.parquet")
        assert lido.equals(entrada)

    def test_regravar_a_data_cai_na_mesma_chave_e_o_mesmo_conteudo(self, gravador, tmp_path):
        gravador.gravar("contratos", DATA, lote())
        gravador.gravar("contratos", DATA, lote())
        assert len(parquets(tmp_path)) == 1
        lido = pl.read_parquet(tmp_path / "bucket/dlt/contratos/data=2026-01-20/lote.parquet")
        assert lido.equals(lote())

    def test_datas_e_tabelas_diferentes_viram_chaves_diferentes(self, gravador, tmp_path):
        gravador.gravar("contratos", DATA, lote())
        gravador.gravar("contratos", date(2026, 1, 21), lote())
        gravador.gravar("parcelas", DATA, lote())
        assert [str(p) for p in parquets(tmp_path)] == [
            "dlt/contratos/data=2026-01-20/lote.parquet",
            "dlt/contratos/data=2026-01-21/lote.parquet",
            "dlt/parcelas/data=2026-01-20/lote.parquet",
        ]

    def test_limpar_apaga_so_o_arquivo_da_tabela_e_da_data(self, gravador, tmp_path):
        gravador.gravar("contratos", DATA, lote())
        gravador.gravar("contratos", date(2026, 1, 21), lote())
        gravador.gravar("parcelas", DATA, lote())
        gravador.limpar_particao("contratos", DATA)
        assert [str(p) for p in parquets(tmp_path)] == [
            "dlt/contratos/data=2026-01-21/lote.parquet",
            "dlt/parcelas/data=2026-01-20/lote.parquet",
        ]

    def test_limpar_particao_vazia_nao_falha(self, gravador, tmp_path):
        gravador.limpar_particao("contratos", DATA)
        assert parquets(tmp_path) == []

    def test_limpar_nao_engole_falha_de_permissao(self, gravador, monkeypatch):
        def negar(sistema, caminho):
            raise PermissionError("acesso negado")

        monkeypatch.setattr(LocalFileSystem, "rm_file", negar)
        with pytest.raises(PermissionError):
            gravador.limpar_particao("contratos", DATA)

    def test_gravar_depois_de_limpar_recria_a_particao(self, gravador, tmp_path):
        gravador.gravar("contratos", DATA, lote())
        gravador.limpar_particao("contratos", DATA)
        gravador.gravar("contratos", DATA, lote((3, 4)))
        lido = pl.read_parquet(tmp_path / "bucket/dlt/contratos/data=2026-01-20/lote.parquet")
        assert lido.equals(lote((3, 4)))

    def test_canario_do_lote_nao_vai_para_o_log(self, gravador, caplog):
        entrada = pl.DataFrame({"id": [1], "nome": [CANARIO]})
        with caplog.at_level(logging.DEBUG):
            gravador.gravar("contratos", DATA, entrada)
        assert CANARIO not in caplog.text
        assert achar_dado_pessoal(caplog.text) == []


def lote_da_bruta(tabela, sem_linhas=False):
    """Lote como a extração da source 1 o entrega ao gravador da bruta; vazio, a borda recebe a leitura vazia."""
    lido = GeradorSource1(7).ler(tabela, DATA_COM_LINHAS)
    lido = lido.clear() if sem_linhas else lido
    mascarado = borda.aplicar_borda(lido, ODCS, tabela, BANCO_DA_TABELA[tabela], MapaEmMemoria(), b"chave-de-teste")
    return mascarado.drop("cpf_hmac", strict=False)


def ler_particao(tmp_path, tabela):
    return pl.read_parquet(tmp_path / f"bucket/dlt/{tabela}/data=2026-01-20/lote.parquet")


@pytest.mark.parametrize("tabela", TABELAS)
class LoteVazioTest:
    """A documentação do dlt não descreve o lote vazio: estes testes fixam o que a versão instalada faz."""

    def test_o_lote_vazio_gera_o_arquivo_na_chave_fixa_com_as_colunas_do_contrato(self, gravador, tmp_path, tabela):
        gravador.gravar(tabela, DATA, lote_da_bruta(tabela, sem_linhas=True))
        lido = ler_particao(tmp_path, tabela)
        assert [str(p) for p in parquets(tmp_path)] == [f"dlt/{tabela}/data=2026-01-20/lote.parquet"]
        assert lido.height == 0
        assert lido.columns == mascaramento.colunas_publicadas(ODCS, tabela)

    def test_regravar_o_lote_vazio_mantem_zero_linhas(self, gravador, tmp_path, tabela):
        gravador.gravar(tabela, DATA, lote_da_bruta(tabela, sem_linhas=True))
        gravador.gravar(tabela, DATA, lote_da_bruta(tabela, sem_linhas=True))
        assert len(parquets(tmp_path)) == 1
        assert ler_particao(tmp_path, tabela).height == 0

    def test_o_lote_com_linhas_substitui_o_vazio(self, gravador, tmp_path, tabela):
        cheio = lote_da_bruta(tabela)
        gravador.gravar(tabela, DATA, lote_da_bruta(tabela, sem_linhas=True))
        gravador.gravar(tabela, DATA, cheio)
        assert len(parquets(tmp_path)) == 1
        assert ler_particao(tmp_path, tabela).height == cheio.height > 0

    def test_o_lote_vazio_substitui_o_que_tinha_linhas(self, gravador, tmp_path, tabela):
        cheio = lote_da_bruta(tabela)
        gravador.gravar(tabela, DATA, cheio)
        gravador.gravar(tabela, DATA, lote_da_bruta(tabela, sem_linhas=True))
        assert len(parquets(tmp_path)) == 1
        assert ler_particao(tmp_path, tabela).height == 0

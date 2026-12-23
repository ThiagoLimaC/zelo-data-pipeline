"""Testes do adaptador do dlt sobre uma pasta local (o dlt grava igual no S3, sem rede aqui)."""

import logging
from datetime import date

import polars as pl
import pytest
from fsspec.implementations.local import LocalFileSystem
from log_sem_dado_pessoal import achar_dado_pessoal

from zelo_pipeline.adapters.extrator_dlt import GravadorDlt
from zelo_pipeline.ports.gravador_de_particao import GravadorDeParticao

DATA = date(2026, 1, 20)
CANARIO = "CANARIO_PESSOAL_NOME"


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

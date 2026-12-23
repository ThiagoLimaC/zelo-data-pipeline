"""Dublê em memória da porta `GravadorDeParticao` e os testes dele; os testes de tarefa o importam."""

from datetime import date

import polars as pl

from zelo_pipeline.ports.gravador_de_particao import GravadorDeParticao

DATA = date(2026, 1, 20)
OUTRA_DATA = date(2026, 1, 21)


class GravadorEmMemoria(GravadorDeParticao):
    """Guarda a última partição gravada de cada (tabela, data), como a chave fixa do adaptador real."""

    def __init__(self) -> None:
        self.particoes: dict[tuple[str, date], pl.DataFrame] = {}

    def gravar(self, tabela: str, data_processamento: date, lote: pl.DataFrame) -> None:
        """Substitui a partição da tabela na data."""
        self.particoes[(tabela, data_processamento)] = lote

    def limpar_particao(self, tabela: str, data_processamento: date) -> None:
        """Remove a partição da tabela na data, se houver."""
        self.particoes.pop((tabela, data_processamento), None)


class GravadorEmMemoriaTest:
    def test_limpar_tira_so_a_particao_da_tabela_e_da_data(self):
        gravador = GravadorEmMemoria()
        gravador.gravar("contratos", DATA, pl.DataFrame({"a": [1]}))
        gravador.gravar("contratos", OUTRA_DATA, pl.DataFrame({"a": [2]}))
        gravador.limpar_particao("contratos", DATA)
        gravador.limpar_particao("parcelas", DATA)
        assert list(gravador.particoes) == [("contratos", OUTRA_DATA)]

    def test_regravar_a_mesma_tabela_e_data_substitui_a_particao(self):
        gravador = GravadorEmMemoria()
        gravador.gravar("contratos", DATA, pl.DataFrame({"a": [1, 2]}))
        novo = pl.DataFrame({"a": [3]})
        gravador.gravar("contratos", DATA, novo)
        assert gravador.particoes == {("contratos", DATA): novo}

    def test_tabela_ou_data_diferente_nao_afeta_a_outra_particao(self):
        gravador = GravadorEmMemoria()
        original = pl.DataFrame({"a": [1]})
        gravador.gravar("contratos", DATA, original)
        gravador.gravar("parcelas", DATA, pl.DataFrame({"a": [2]}))
        gravador.gravar("contratos", OUTRA_DATA, pl.DataFrame({"a": [3]}))
        assert gravador.particoes[("contratos", DATA)] is original
        assert len(gravador.particoes) == 3

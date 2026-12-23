"""Testes de integração do fluxo da borda: contrato, mascaramento e qualidade com o gerador sintético.

Inclui o teste com canário do fluxo inteiro (guidelines, seção 4.6): o CPF não aparece em log,
exceção nem quarentena.
"""

import itertools
import logging
from datetime import date

import polars as pl
import pytest
from adapters.test_mapa_em_memoria import MapaEmMemoria
from log_sem_dado_pessoal import achar_dado_pessoal

from zelo_pipeline.adapters import gerador_sintetico
from zelo_pipeline.adapters.gerador_sintetico import Defeito
from zelo_pipeline.domain import contrato, mascaramento, qualidade

CPF_A = "52998224725"
CPF_A_PONTUADO = "529.982.247-25"
CPF_MALFORMADO_CANARIO = "CANARIO_PESSOAL_DOCUMENTO"
CHAVE = b"chave-de-teste"
DATA = date(2026, 1, 20)


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(contrato.CAMINHO_PADRAO)


def lote(cpfs: list[str | None]) -> pl.DataFrame:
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


def executar_fluxo(odcs, lote, tabela="contratos", modo=qualidade.Modo.INCREMENTAL, mapa=None):
    """Roda a borda na ordem das guidelines (regra 6): contrato, mascaramento, qualidade."""
    validado = contrato.validar_lote(lote, odcs, tabela)
    mascarado = mascaramento.mascarar(validado, odcs, tabela, mapa or MapaEmMemoria(), CHAVE)
    pessoais = tuple(contrato.colunas_pessoais(odcs, tabela))
    return qualidade.avaliar(mascarado, tabela, qualidade.regras_do_contrato(odcs), modo, pessoais)


class FluxoSinteticoTest:
    def test_defeitos_de_qualidade_plantados_vao_para_a_quarentena_e_o_lote_segue(self, odcs):
        gerador = gerador_sintetico.GeradorSintetico(semente=7)
        lido = gerador.ler("contratos", DATA)
        contratos = executar_fluxo(odcs, lido)
        parcelas = executar_fluxo(odcs, gerador.ler("parcelas", DATA), "parcelas")
        assert contratos.quarentena["regra"].to_list() == ["cpf_formato_valido"]
        assert contratos.duplicatas_exatas == 1
        # O gerador planta um CPF malformado (quarentena) e uma duplicata exata: o lote lido perde dois registros.
        assert contratos.bons.height == lido.height - 2
        assert parcelas.quarentena["regra"].to_list() == ["valor_devido_nao_negativo"]

    def test_reexecutar_com_a_mesma_semente_e_data_da_o_mesmo_resultado(self, odcs):
        def rodar():
            lote = gerador_sintetico.GeradorSintetico(semente=7).ler("contratos", DATA)
            return executar_fluxo(odcs, lote, mapa=MapaEmMemoria(gerar_id=iter(map(str, itertools.count())).__next__))

        um, outro = rodar(), rodar()
        assert um.bons.equals(outro.bons)
        assert um.quarentena.equals(outro.quarentena)

    @pytest.mark.parametrize(
        ("defeito", "tabela", "coluna", "verificacao"),
        [
            (Defeito.VALOR_TIPO_ERRADO, "contratos", "valor_principal", "tipo_diferente_do_contrato"),
            (Defeito.COLUNA_OBRIGATORIA_AUSENTE, "parcelas", "data_vencimento", "coluna_ausente"),
        ],
    )
    def test_defeito_de_contrato_aborta_o_lote(self, odcs, defeito, tabela, coluna, verificacao):
        gerador = gerador_sintetico.GeradorSintetico(semente=7, defeitos=frozenset({defeito}))
        with pytest.raises(contrato.ContratoViolado) as erro:
            executar_fluxo(odcs, gerador.ler(tabela, DATA), tabela)
        assert [(v.coluna, v.verificacao) for v in erro.value.violacoes] == [(coluna, verificacao)]

    def test_fechamento_mensal_com_defeito_plantado_e_limite_zero_aborta(self, odcs):
        lote = gerador_sintetico.GeradorSintetico(semente=7).ler("contratos", DATA)
        with pytest.raises(qualidade.LimiteExcedido, match="cpf_formato_valido"):
            executar_fluxo(odcs, lote, modo=qualidade.Modo.FECHAMENTO_MENSAL)


class CanarioTest:
    """Teste com canário (guidelines, seção 4.6): o CPF não aparece em log, exceção nem quarentena."""

    def _cpfs_em_texto(self, texto: str) -> bool:
        return any(c in texto for c in (CPF_A, CPF_A_PONTUADO, CPF_MALFORMADO_CANARIO))

    def test_fluxo_completo_nao_loga_o_cpf_valido_nem_o_malformado(self, odcs, caplog):
        entrada = lote([CPF_A, CPF_MALFORMADO_CANARIO, CPF_A, None])
        with caplog.at_level(logging.DEBUG):
            resultado = executar_fluxo(odcs, entrada)
        assert resultado.quarentena.height == 2
        assert not self._cpfs_em_texto(caplog.text)
        assert achar_dado_pessoal(caplog.text) == []
        assert mascaramento._hmac(CHAVE, CPF_MALFORMADO_CANARIO) not in caplog.text
        assert "cpf_hmac" not in resultado.bons.columns

    def test_cpf_malformado_so_sobrevive_como_hmac_na_quarentena(self, odcs):
        resultado = executar_fluxo(odcs, lote([CPF_MALFORMADO_CANARIO]))
        celulas = [str(c) for linha in resultado.quarentena.rows() for c in linha]
        assert not any(CPF_MALFORMADO_CANARIO in c for c in celulas)
        assert resultado.quarentena["cpf_hmac"][0] is not None

    def test_mensagem_do_aborto_de_contrato_nao_carrega_o_cpf(self, odcs):
        # O CPF chega como número: tipo diferente do contrato, e o lote aborta.
        quebrado = lote([CPF_A]).with_columns(pl.col("cpf_cliente").cast(pl.Int64))
        with pytest.raises(contrato.ContratoViolado) as erro:
            executar_fluxo(odcs, quebrado)
        assert not self._cpfs_em_texto(str(erro.value))

    def test_avaliar_recusa_lote_que_pulou_o_mascaramento(self, odcs):
        with pytest.raises(ValueError, match="não mascarado") as erro:
            qualidade.avaliar(lote([CPF_A]), "contratos", [], qualidade.Modo.INCREMENTAL, ("cpf_cliente",))
        assert CPF_A not in str(erro.value)

    def test_mensagem_do_aborto_do_fechamento_nao_carrega_o_cpf(self, odcs):
        with pytest.raises(qualidade.LimiteExcedido) as erro:
            executar_fluxo(odcs, lote([CPF_MALFORMADO_CANARIO]), modo=qualidade.Modo.FECHAMENTO_MENSAL)
        assert not self._cpfs_em_texto(str(erro.value))

    def test_registro_de_cpf_valido_reprovado_em_outra_regra_nao_leva_o_cpf_para_a_quarentena(self, odcs):
        entrada = lote([CPF_A]).with_columns(saldo_devedor=pl.lit(-1.0))
        resultado = executar_fluxo(odcs, entrada)
        celulas = [str(c) for linha in resultado.quarentena.rows() for c in linha]
        assert resultado.quarentena["regra"].to_list() == ["saldo_devedor_nao_negativo"]
        assert not any(CPF_A in c for c in celulas)

    def test_aborto_de_contrato_por_nulo_ou_coluna_ausente_nao_carrega_o_cpf(self, odcs):
        sem_saldo = lote([CPF_A]).drop("saldo_devedor")
        nulo = lote([CPF_A]).with_columns(status=pl.lit(None, dtype=pl.String))
        for quebrado in (sem_saldo, nulo):
            with pytest.raises(contrato.ContratoViolado) as erro:
                executar_fluxo(odcs, quebrado)
            assert not self._cpfs_em_texto(str(erro.value))
            assert erro.value.__context__ is None

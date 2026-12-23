"""Testes do tipo de carga, dos lotes do fechamento mensal e do limite de rejeitados entre contratos (seção 2.3)."""

import logging
from datetime import date

import polars as pl
import pytest

from zelo_pipeline.domain import contrato, qualidade
from zelo_pipeline.domain.qualidade import (
    Contagem,
    FechamentoImpedido,
    Impedimento,
    Limite,
    LimiteExcedido,
    LoteAusente,
    Modo,
    Regra,
    TipoDeCarga,
)

CAMINHO_SOURCE1 = contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml")
JANEIRO = date(2026, 1, 1)


def dias(*dias_do_mes: int, mes: int = 1, ano: int = 2026) -> list[date]:
    return [date(ano, mes, d) for d in dias_do_mes]


def regra(
    nome: str, contrato_: str = "a", tabela: str = "t", erro: Limite = Limite(0), aviso: Limite = Limite(0)
) -> Regra:
    justificativa = "observado" if erro.tolera_algo or aviso.tolera_algo else None
    return Regra(
        nome,
        1,
        tabela,
        pl.lit(False),
        limite_aviso=aviso,
        limite_erro=erro,
        justificativa=justificativa,
        contrato=contrato_,
    )


def contagem(nome: str, rejeitados: int, total: int = 100, contrato_: str = "a", tabela: str = "t") -> Contagem:
    return Contagem(contrato_, tabela, nome, rejeitados, total)


class TipoDeCargaTest:
    def test_contrato_da_source1_declara_foto(self):
        assert TipoDeCarga.do_contrato(contrato.carregar_contrato(CAMINHO_SOURCE1)) is TipoDeCarga.FOTO

    def test_contrato_sem_declaracao_e_delta(self):
        assert TipoDeCarga.do_contrato(contrato.carregar_contrato(contrato.CAMINHO_PADRAO)) is TipoDeCarga.DELTA

    def test_tipo_desconhecido_aborta_o_carregamento(self):
        odcs = {"name": "x", "schema": [], "customProperties": [{"property": "tipo_de_carga", "value": "mista"}]}
        with pytest.raises(ValueError, match="tipo_de_carga"):
            TipoDeCarga.do_contrato(odcs)


class LotesDoFechamentoTest:
    def test_foto_conta_so_o_ultimo_lote_do_mes(self):
        assert qualidade.lotes_do_fechamento(TipoDeCarga.FOTO, JANEIRO, dias(3, 15, 31)) == dias(31)

    def test_foto_sem_o_ultimo_lote_do_mes_aborta(self):
        with pytest.raises(LoteAusente, match="2026-01-31"):
            qualidade.lotes_do_fechamento(TipoDeCarga.FOTO, JANEIRO, dias(3, 15, 30))

    def test_foto_de_mes_sem_lote_algum_aborta(self):
        with pytest.raises(LoteAusente, match="2026-01-31"):
            qualidade.lotes_do_fechamento(TipoDeCarga.FOTO, JANEIRO, [])

    @pytest.mark.parametrize(
        ("mes", "ultimo"),
        [
            (date(2028, 2, 10), date(2028, 2, 29)),
            (date(2026, 2, 1), date(2026, 2, 28)),
            (date(2026, 12, 15), date(2026, 12, 31)),
            (date(2026, 4, 30), date(2026, 4, 30)),
        ],
    )
    def test_ultimo_lote_e_o_ultimo_dia_do_calendario_do_mes(self, mes, ultimo):
        assert qualidade.lotes_do_fechamento(TipoDeCarga.FOTO, mes, [ultimo, mes]) == [ultimo]

    def test_foto_ignora_o_lote_de_outro_mes(self):
        outros = [date(2026, 2, 28), date(2025, 1, 31)]
        with pytest.raises(LoteAusente):
            qualidade.lotes_do_fechamento(TipoDeCarga.FOTO, JANEIRO, outros)

    def test_delta_soma_todos_os_lotes_do_mes_em_ordem_e_sem_repetir(self):
        particoes = [*dias(20, 3, 3, 31), date(2025, 12, 31), date(2026, 2, 1)]
        assert qualidade.lotes_do_fechamento(TipoDeCarga.DELTA, JANEIRO, particoes) == dias(3, 20, 31)

    def test_delta_ignora_a_particao_do_mesmo_mes_de_outro_ano(self):
        particoes = [date(2025, 1, 15), *dias(15), date(2027, 1, 15)]
        assert qualidade.lotes_do_fechamento(TipoDeCarga.DELTA, JANEIRO, particoes) == dias(15)

    def test_delta_de_mes_sem_lote_algum_devolve_lista_vazia(self):
        assert qualidade.lotes_do_fechamento(TipoDeCarga.DELTA, JANEIRO, [date(2026, 2, 1)]) == []

    def test_delta_nao_exige_o_ultimo_dia(self):
        assert qualidade.lotes_do_fechamento(TipoDeCarga.DELTA, JANEIRO, dias(3, 4)) == dias(3, 4)


class ContagemTest:
    @pytest.mark.parametrize(("rejeitados", "total"), [(-1, 10), (11, 10)])
    def test_contagem_fora_do_dominio_e_recusada(self, rejeitados, total):
        with pytest.raises(ValueError, match="contagem"):
            Contagem("a", "t", "r", rejeitados, total)

    @pytest.mark.parametrize(("rejeitados", "total"), [(0, 0), (5, 5), (0, 5)])
    def test_contagem_nas_fronteiras_do_dominio_e_aceita(self, rejeitados, total):
        assert Contagem("a", "t", "r", rejeitados, total).rejeitados == rejeitados

    def test_somar_junta_os_lotes_da_mesma_regra_e_mantem_as_outras_separadas(self):
        somadas = qualidade.somar_contagens(
            [
                contagem("r1", 1, 10),
                contagem("r2", 0, 10),
                contagem("r1", 2, 30),
                contagem("r1", 5, 7, contrato_="b"),
            ]
        )
        assert sorted(somadas, key=lambda c: (c.contrato, c.regra)) == [
            contagem("r1", 3, 40),
            contagem("r2", 0, 10),
            contagem("r1", 5, 7, contrato_="b"),
        ]

    def test_somar_sem_contagem_devolve_lista_vazia(self):
        assert qualidade.somar_contagens([]) == []


class AplicarLimiteTest:
    def test_incremental_acima_do_limite_de_erro_nao_aborta_e_marca_o_erro(self):
        resultados = qualidade.aplicar_limite([contagem("r", 3)], [regra("r")], Modo.INCREMENTAL)
        assert [(r.contrato, r.tabela, r.regra, r.rejeitados, r.total, r.erro) for r in resultados] == [
            ("a", "t", "r", 3, 100, True)
        ]

    def test_incremental_registra_no_log_o_que_achou_e_o_limite_aplicado(self, caplog):
        with caplog.at_level(logging.INFO, logger="qualidade"):
            qualidade.aplicar_limite([contagem("r", 3)], [regra("r")], Modo.INCREMENTAL)
        assert "contrato=a tabela=t regra=r" in caplog.text
        assert "rejeitados=3 total=100" in caplog.text
        assert "limite_erro=" in caplog.text

    def test_fechamento_abaixo_do_limite_fecha(self):
        regras = [regra("r", erro=Limite(contagem=3))]
        resultados = qualidade.aplicar_limite([contagem("r", 3)], regras, Modo.FECHAMENTO_MENSAL)
        assert [r.erro for r in resultados] == [False]

    def test_fechamento_acima_do_limite_de_erro_aborta_listando_a_regra(self):
        with pytest.raises(LimiteExcedido, match=r"a\.t\.r \(rejeitados=1, total=100\)"):
            qualidade.aplicar_limite([contagem("r", 1)], [regra("r")], Modo.FECHAMENTO_MENSAL)

    def test_fechamento_aborta_listando_todas_as_regras_de_todos_os_contratos(self):
        regras = [
            regra("r1", "source1", "contratos"),
            regra("r2", "source1", "pagamentos"),
            regra("r1", "zelo_sintetico", "contratos"),
            regra("ok", "zelo_sintetico", "parcelas"),
        ]
        contagens = [
            contagem("r1", 2, 50, "source1", "contratos"),
            contagem("r2", 1, 70, "source1", "pagamentos"),
            contagem("r1", 4, 90, "zelo_sintetico", "contratos"),
            contagem("ok", 0, 90, "zelo_sintetico", "parcelas"),
        ]
        with pytest.raises(LimiteExcedido) as erro:
            qualidade.aplicar_limite(contagens, regras, Modo.FECHAMENTO_MENSAL)
        mensagem = str(erro.value)
        assert "source1.contratos.r1 (rejeitados=2, total=50)" in mensagem
        assert "source1.pagamentos.r2 (rejeitados=1, total=70)" in mensagem
        assert "zelo_sintetico.contratos.r1 (rejeitados=4, total=90)" in mensagem
        assert "ok" not in mensagem

    def test_mesmo_nome_de_regra_em_contratos_diferentes_nao_se_mistura(self):
        regras = [regra("r", "a"), regra("r", "b", erro=Limite(contagem=5))]
        contagens = [contagem("r", 1, contrato_="a"), contagem("r", 1, contrato_="b")]
        with pytest.raises(LimiteExcedido) as erro:
            qualidade.aplicar_limite(contagens, regras, Modo.FECHAMENTO_MENSAL)
        assert "a.t.r" in str(erro.value)
        assert "b.t.r" not in str(erro.value)

    @pytest.mark.parametrize(
        ("limite", "rejeitados", "total"),
        [
            (Limite(contagem=2), 3, 100),
            (Limite(proporcao=0.1), 11, 100),
            (Limite(contagem=5, proporcao=0.1), 6, 50),  # as duas estouram
        ],
    )
    def test_fechamento_aborta_quando_todos_os_limites_declarados_estouram(self, limite, rejeitados, total):
        with pytest.raises(LimiteExcedido):
            qualidade.aplicar_limite(
                [contagem("r", rejeitados, total)], [regra("r", erro=limite)], Modo.FECHAMENTO_MENSAL
            )

    @pytest.mark.parametrize(
        ("limite", "rejeitados", "total"),
        [
            (Limite(contagem=2), 2, 100),
            (Limite(proporcao=0.1), 10, 100),
            (Limite(contagem=5, proporcao=0.1), 6, 100),  # só a contagem estoura
        ],
    )
    def test_fechamento_fecha_se_algum_limite_declarado_nao_estoura(self, limite, rejeitados, total):
        (resultado,) = qualidade.aplicar_limite(
            [contagem("r", rejeitados, total)], [regra("r", erro=limite)], Modo.FECHAMENTO_MENSAL
        )
        assert resultado.erro is False

    @pytest.mark.parametrize("modo", list(Modo))
    def test_aviso_acima_do_limite_alerta_e_nao_aborta_em_nenhum_modo(self, modo):
        regras = [regra("r", aviso=Limite(contagem=0), erro=Limite(contagem=5))]
        (resultado,) = qualidade.aplicar_limite([contagem("r", 2)], regras, modo)
        assert (resultado.aviso, resultado.erro) == (True, False)

    def test_regra_sem_contagem_aborta_em_vez_de_passar(self):
        with pytest.raises(ValueError, match="sem contagem.*a\\.t\\.r2"):
            qualidade.aplicar_limite([contagem("r1", 0)], [regra("r1"), regra("r2")], Modo.FECHAMENTO_MENSAL)

    def test_contagem_de_regra_desconhecida_aborta(self):
        with pytest.raises(ValueError, match="desconhecida.*a\\.t\\.outra"):
            qualidade.aplicar_limite([contagem("outra", 0)], [regra("r")], Modo.INCREMENTAL)

    def test_contagem_repetida_da_mesma_regra_aborta(self):
        with pytest.raises(ValueError, match="repetida"):
            qualidade.aplicar_limite([contagem("r", 0), contagem("r", 0)], [regra("r")], Modo.INCREMENTAL)


class ImpedimentoNoFechamentoTest:
    def test_lote_ausente_numa_source_e_estouro_em_outra_saem_na_mesma_mensagem(self):
        regras = [regra("r", "source1", "pagamentos"), regra("cpf_presente", "zelo_sintetico", "contratos")]
        contagens = [contagem("cpf_presente", 2, 60, "zelo_sintetico", "contratos")]
        impedimentos = [Impedimento("source1", "pagamentos", "lote ausente")]
        with pytest.raises(FechamentoImpedido) as erro:
            qualidade.aplicar_limite(contagens, regras, Modo.FECHAMENTO_MENSAL, impedimentos)
        assert str(erro.value) == (
            "fechamento mensal aborta: source1.pagamentos: lote ausente; "
            "regras acima do limite: zelo_sintetico.contratos.cpf_presente (rejeitados=2, total=60)"
        )

    def test_impedimento_sem_estouro_cita_todos_os_impedimentos_e_nenhuma_regra(self):
        regras = [regra("r", tabela="t"), regra("r", tabela="u"), regra("r", tabela="v")]
        impedimentos = [Impedimento("a", "t", "lote ausente"), Impedimento("a", "u", "sem medição")]
        with pytest.raises(FechamentoImpedido) as erro:
            qualidade.aplicar_limite([contagem("r", 0, tabela="v")], regras, Modo.FECHAMENTO_MENSAL, impedimentos)
        assert str(erro.value) == "fechamento mensal aborta: a.t: lote ausente; a.u: sem medição"

    def test_estouro_de_tabela_impedida_sai_marcado_como_contagem_parcial_e_o_das_outras_nao(self):
        regras = [regra("r", tabela="t"), regra("r", tabela="u")]
        contagens = [contagem("r", 1, tabela="t"), contagem("r", 2, tabela="u")]
        impedimentos = [Impedimento("a", "t", "lote ausente")]
        with pytest.raises(FechamentoImpedido) as erro:
            qualidade.aplicar_limite(contagens, regras, Modo.FECHAMENTO_MENSAL, impedimentos)
        assert str(erro.value) == (
            "fechamento mensal aborta: a.t: lote ausente; regras acima do limite: "
            "a.t.r (rejeitados=1, total=100, contagem parcial); a.u.r (rejeitados=2, total=100)"
        )

    def test_o_log_da_regra_avaliada_diz_que_a_contagem_e_parcial_antes_do_aborto(self, caplog):
        impedimentos = [Impedimento("a", "t", "lote ausente")]
        with caplog.at_level(logging.INFO, logger="qualidade"), pytest.raises(FechamentoImpedido):
            qualidade.aplicar_limite([contagem("r", 1)], [regra("r")], Modo.FECHAMENTO_MENSAL, impedimentos)
        (linha,) = caplog.messages
        assert "tabela=t regra=r" in linha
        assert linha.endswith("contagem parcial")

    def test_regra_sem_contagem_em_tabela_nao_impedida_continua_abortando(self):
        regras = [regra("r", tabela="t"), regra("r", tabela="u")]
        impedimentos = [Impedimento("a", "t", "lote ausente")]
        with pytest.raises(ValueError, match=r"sem contagem: a\.u\.r$"):
            qualidade.aplicar_limite([], regras, Modo.FECHAMENTO_MENSAL, impedimentos)

    def test_impedimento_de_um_contrato_nao_dispensa_a_mesma_tabela_de_outro(self):
        regras = [regra("r", "a"), regra("r", "b")]
        impedimentos = [Impedimento("a", "t", "lote ausente")]
        with pytest.raises(ValueError, match=r"sem contagem: b\.t\.r$"):
            qualidade.aplicar_limite([], regras, Modo.FECHAMENTO_MENSAL, impedimentos)

    def test_impedimento_na_carga_incremental_e_recusado(self):
        impedimentos = [Impedimento("a", "t", "lote ausente")]
        with pytest.raises(ValueError, match="fechamento mensal"):
            qualidade.aplicar_limite([], [regra("r")], Modo.INCREMENTAL, impedimentos)


def zeradas(regras: list[Regra], total: int) -> list[Contagem]:
    return [Contagem(r.contrato, r.tabela, r.nome, 0, total) for r in regras]


def com(contagens: list[Contagem], alterada: Contagem) -> list[Contagem]:
    """Troca a contagem da mesma regra pela alterada."""
    chave = (alterada.contrato, alterada.tabela, alterada.regra)
    return [alterada if (c.contrato, c.tabela, c.regra) == chave else c for c in contagens]


class FotoEDeltaNoFechamentoTest:
    """Um registro ruim num lote do meio do mês, corrigido e reextraído no último dia."""

    def test_foto_o_contrato_c_100_corrigido_no_ultimo_lote_fecha_o_mes(self):
        odcs = contrato.carregar_contrato(CAMINHO_SOURCE1)
        regras = qualidade.regras_do_contrato(odcs)
        saldo = "saldo_devedor_nao_negativo"
        lotes = {
            date(2026, 1, 10): com(zeradas(regras, 100), Contagem("source1", "contratos", saldo, 1, 100)),
            date(2026, 1, 31): zeradas(regras, 100),
        }
        escolhidos = qualidade.lotes_do_fechamento(TipoDeCarga.do_contrato(odcs), JANEIRO, lotes)
        contagens = qualidade.somar_contagens([c for dia in escolhidos for c in lotes[dia]])
        resultados = qualidade.aplicar_limite(contagens, regras, Modo.FECHAMENTO_MENSAL)
        assert escolhidos == [date(2026, 1, 31)]
        assert not any(r.erro for r in resultados)

    def test_delta_o_pagamento_q_555_rejeitado_num_lote_do_mes_aborta_o_fechamento(self):
        regras = [regra("valor_pago_positivo", "source1", "pagamentos")]
        lotes = {
            date(2026, 1, 10): [Contagem("source1", "pagamentos", "valor_pago_positivo", 1, 50)],
            date(2026, 1, 31): [Contagem("source1", "pagamentos", "valor_pago_positivo", 0, 50)],
        }
        escolhidos = qualidade.lotes_do_fechamento(TipoDeCarga.DELTA, JANEIRO, lotes)
        contagens = qualidade.somar_contagens([c for dia in escolhidos for c in lotes[dia]])
        assert escolhidos == [date(2026, 1, 10), date(2026, 1, 31)]
        with pytest.raises(
            LimiteExcedido, match=r"source1\.pagamentos\.valor_pago_positivo \(rejeitados=1, total=100\)"
        ):
            qualidade.aplicar_limite(contagens, regras, Modo.FECHAMENTO_MENSAL)

    def test_foto_com_o_defeito_ainda_no_ultimo_lote_aborta(self):
        regras = [regra("saldo_devedor_nao_negativo", "source1", "contratos")]
        lotes = {date(2026, 1, 31): [Contagem("source1", "contratos", "saldo_devedor_nao_negativo", 1, 100)]}
        escolhidos = qualidade.lotes_do_fechamento(TipoDeCarga.FOTO, JANEIRO, lotes)
        with pytest.raises(LimiteExcedido):
            qualidade.aplicar_limite(lotes[escolhidos[0]], regras, Modo.FECHAMENTO_MENSAL)

"""Testes do gerador da source 1: determinismo, estado por data e perfil conferível da ficha."""

import logging
from datetime import date

import polars as pl
import pytest
from adapters.test_mapa_em_memoria import MapaEmMemoria

from zelo_pipeline.adapters.gerador_source1 import (
    BANCO_DA_TABELA,
    CONTAGEM_DE_DEFEITOS,
    LOCAL_POR_UF,
    GeradorSource1,
    estado_em,
)
from zelo_pipeline.domain import borda, contrato, qualidade

DATA = date(2026, 4, 30)
CONTRATOS = ("credito", "contratos")
PARCELAS = ("credito", "parcelas")
PAGAMENTOS = ("pagamentos", "pagamentos")
CAMINHO_CONTRATO = contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml")
DOMINIO_STATUS = {"ativo", "em_atraso", "quitado", "renegociado", "baixado"}
FAMILIA_PESSOAL = ["cpf_cliente", "telefone", "email", "endereco", "cidade", "cep"]
# UF de cada cidade que o gerador usa, escrita à mão.
UF_DA_CIDADE = {
    "São Paulo": "SP", "Rio de Janeiro": "RJ", "Belo Horizonte": "MG", "Salvador": "BA", "Recife": "PE",
    "Fortaleza": "CE", "Brasília": "DF", "Goiânia": "GO", "Curitiba": "PR", "Porto Alegre": "RS",
}  # fmt: skip


def tabela(semente: int, data: date, chave: tuple[str, str], com_defeitos: bool = False) -> pl.DataFrame:
    return estado_em(semente, data, com_defeitos=com_defeitos)[chave]


class DeterminismoTest:
    @pytest.mark.parametrize("semente", range(5))
    @pytest.mark.parametrize("chave", [CONTRATOS, PARCELAS, PAGAMENTOS])
    def test_mesma_semente_e_data_dao_a_mesma_saida(self, chave, semente):
        assert tabela(semente, DATA, chave, True).equals(tabela(semente, DATA, chave, True))

    @pytest.mark.parametrize("semente", range(5))
    def test_chaves_unicas_para_qualquer_semente_sem_defeito_plantado(self, semente):
        assert tabela(semente, DATA, CONTRATOS)["id_contrato"].is_unique().all()
        assert tabela(semente, DATA, PARCELAS)["id_parcela"].is_unique().all()
        assert tabela(semente, DATA, PAGAMENTOS)["id_pagamento"].is_unique().all()

    def test_semente_diferente_da_saida_diferente(self):
        assert not tabela(7, DATA, CONTRATOS).equals(tabela(8, DATA, CONTRATOS))

    def test_o_adaptador_devolve_a_tabela_do_estado_da_semente_e_da_data(self):
        gerador = GeradorSource1(7)
        for nome, banco in BANCO_DA_TABELA.items():
            assert gerador.ler(nome, DATA).equals(estado_em(7, DATA)[(banco, nome)])

    def test_tabela_fora_da_source_e_erro(self):
        with pytest.raises(ValueError, match="tabela_inexistente"):
            GeradorSource1(7).ler("tabela_inexistente", DATA)

    def test_cada_entidade_nasce_so_da_semente_e_nao_da_data(self):
        cedo = tabela(7, date(2026, 2, 1), CONTRATOS).filter(pl.col("id_contrato") == "C0007")
        tarde = tabela(7, date(2026, 6, 1), CONTRATOS).filter(pl.col("id_contrato") == "C0007")
        colunas_fixas = [
            "cpf_cliente",
            "produto",
            "id_parceiro",
            "data_origem",
            "valor_principal",
            "telefone",
            "email",
            "cidade",
            "cep",
            "estado",
        ]
        assert cedo.select(colunas_fixas).equals(tarde.select(colunas_fixas))


class EstadoPorDataTest:
    def test_dois_contratos_nascem_por_dia_de_origem_e_so_os_ja_nascidos_existem(self):
        ids = tabela(7, date(2026, 1, 2), CONTRATOS)["id_contrato"].to_list()
        assert ids == ["C0000", "C0001", "C0002", "C0003"]

    def test_parcelas_de_contrato_recem_nascido_estao_todas_abertas(self):
        parcelas = tabela(7, date(2026, 1, 2), PARCELAS)
        assert parcelas.height == 12
        assert parcelas["situacao"].unique().to_list() == ["aberta"]

    def test_antes_do_primeiro_dia_de_origem_as_tabelas_vem_vazias_com_o_esquema(self):
        for chave in (CONTRATOS, PARCELAS, PAGAMENTOS):
            vazio = tabela(7, date(2025, 12, 31), chave)
            assert vazio.height == 0
            assert vazio.columns == tabela(7, DATA, chave).columns

    def test_contrato_quitado_nao_deve_nada(self):
        quitado = tabela(7, date(2026, 6, 30), CONTRATOS).filter(pl.col("id_contrato") == "C0000").row(0, named=True)
        assert quitado["status"] == "quitado"
        assert (quitado["saldo_devedor"], quitado["receita_juros_mes"], quitado["valor_atualizado"]) == (0.0, 0.0, None)

    def test_contrato_em_atraso_vira_baixado_noventa_dias_depois_do_primeiro_vencimento_em_aberto(self):
        # C0001: origem 2026-01-01, parcelas de 3033,33 a vencer em 2026-01-31 e 2026-03-02 sem pagamento.
        # 2026-01-31 mais 90 dias é 2026-05-01.
        vespera = tabela(7, date(2026, 4, 30), CONTRATOS).filter(pl.col("id_contrato") == "C0001").row(0, named=True)
        no_dia = tabela(7, date(2026, 5, 1), CONTRATOS).filter(pl.col("id_contrato") == "C0001").row(0, named=True)
        assert vespera["status"] == "em_atraso"
        assert no_dia["status"] == "baixado"
        assert no_dia["saldo_devedor"] == 6066.66  # 2 x 3033,33
        assert no_dia["valor_atualizado"] == 6187.99  # 6066,66 com 2% de encargos
        assert no_dia["receita_juros_mes"] == 169.87  # 6066,66 a 2,8% ao mês

    def test_o_dia_seguinte_traz_dois_contratos_novos(self):
        antes = tabela(7, date(2026, 1, 2), CONTRATOS)["id_contrato"].to_list()
        depois = tabela(7, date(2026, 1, 3), CONTRATOS)["id_contrato"].to_list()
        assert depois[:4] == antes
        assert depois[4:] == ["C0004", "C0005"]

    def test_renegociacao_reescreve_o_contrato_e_as_parcelas_a_vencer_no_dia_45(self):
        antes = date(2026, 2, 15)
        no_dia = date(2026, 2, 16)
        contrato_antes = tabela(7, antes, CONTRATOS).filter(pl.col("id_contrato") == "C0003").row(0, named=True)
        contrato_no_dia = tabela(7, no_dia, CONTRATOS).filter(pl.col("id_contrato") == "C0003").row(0, named=True)
        assert contrato_antes["status"] != "renegociado" and contrato_antes["condicoes_renegociadas"] is None
        assert contrato_no_dia["status"] == "renegociado"
        assert contrato_no_dia["condicoes_renegociadas"] is not None
        assert contrato_no_dia["id_contrato"] == contrato_antes["id_contrato"]
        parcelas = tabela(7, no_dia, PARCELAS).filter(pl.col("id_contrato") == "C0003").sort("numero_parcela")
        assert parcelas["situacao"].to_list() == ["renegociada", "renegociada"]
        # Origem 2026-01-02: vencimentos originais 2026-03-03 e 2026-04-02, mais 60 dias.
        assert parcelas["data_vencimento"].to_list() == [date(2026, 5, 2), date(2026, 6, 1)]

    def test_estorno_aparece_dez_dias_depois_do_pagamento_e_a_parcela_volta_a_ficar_devida(self):
        # C0052-P3 foi paga em 2026-05-01 e é estornada em 2026-05-11.
        antes, depois = date(2026, 5, 10), date(2026, 5, 11)
        pago_antes = tabela(7, antes, PAGAMENTOS).filter(pl.col("id_parcela") == "C0052-P3")
        pago_depois = tabela(7, depois, PAGAMENTOS).filter(pl.col("id_parcela") == "C0052-P3")
        assert pago_antes["situacao"].to_list() == ["confirmado"]
        assert pago_depois["situacao"].to_list() == ["estornado"]
        assert pago_depois["id_pagamento"].to_list() == pago_antes["id_pagamento"].to_list()
        assert tabela(7, antes, PARCELAS).filter(pl.col("id_parcela") == "C0052-P3").height == 0
        assert tabela(7, depois, PARCELAS).filter(pl.col("id_parcela") == "C0052-P3").height == 1

    def test_baixa_duplicada_e_outro_id_pagamento_para_a_mesma_parcela_valor_e_data(self):
        # C0002-P2 foi paga em 2026-03-04 e a baixa duplicada entra três dias depois.
        base = "PG-C0002-P2"
        antes = tabela(7, date(2026, 3, 6), PAGAMENTOS).filter(pl.col("id_parcela") == "C0002-P2")
        depois = tabela(7, date(2026, 3, 7), PAGAMENTOS).filter(pl.col("id_parcela") == "C0002-P2")
        assert antes["id_pagamento"].to_list() == [base]
        assert sorted(depois["id_pagamento"].to_list()) == [base, f"{base}-DUP"]
        assert depois["valor_pago"].n_unique() == 1 and depois["data_pagamento"].n_unique() == 1

    def test_pagamentos_so_trazem_o_mes_corrente_e_o_anterior(self):
        datas = tabela(7, DATA, PAGAMENTOS)["data_pagamento"]
        assert datas.min() >= date(2026, 3, 1)
        assert datas.max() <= DATA

    def test_dois_snapshots_consecutivos_diferem(self):
        for chave in (CONTRATOS, PARCELAS, PAGAMENTOS):
            assert not tabela(7, date(2026, 3, 20), chave).equals(tabela(7, date(2026, 3, 21), chave)), chave


class FormaDoDicionarioTest:
    def test_contratos_trazem_a_familia_pessoal_e_nao_trazem_banco(self):
        colunas = tabela(7, DATA, CONTRATOS).columns
        assert colunas == [
            "id_contrato", "cpf_cliente", "status", "produto", "id_parceiro", "condicoes_renegociadas",
            "data_origem", "valor_principal", "quantidade_parcelas", "taxa_juros_mensal", "saldo_devedor",
            "valor_atualizado", "receita_juros_mes", "updated_at", "telefone", "email", "endereco", "cidade", "cep",
            "estado", "renda_mensal",
        ]  # fmt: skip

    def test_parcelas_e_pagamentos_seguem_o_dicionario(self):
        assert tabela(7, DATA, PARCELAS).columns == [
            "id_parcela", "id_contrato", "numero_parcela", "situacao", "data_vencimento", "valor_devido", "updated_at",
        ]  # fmt: skip
        assert tabela(7, DATA, PAGAMENTOS).columns == [
            "id_pagamento", "id_parcela", "valor_pago", "data_pagamento", "situacao", "meio_pagamento", "updated_at",
        ]  # fmt: skip

    def test_chaves_sao_unicas_sem_defeito_plantado(self):
        assert tabela(7, DATA, CONTRATOS)["id_contrato"].is_unique().all()
        assert tabela(7, DATA, PARCELAS)["id_parcela"].is_unique().all()
        assert tabela(7, DATA, PAGAMENTOS)["id_pagamento"].is_unique().all()

    def test_contrato_tem_tres_parcelas(self):
        assert tabela(7, DATA, CONTRATOS)["quantidade_parcelas"].unique().to_list() == [3]


class PerfilConferivelTest:
    """A contagem de cada defeito plantado e só eles (ficha da source 1, perfil conferível)."""

    def test_sem_defeito_plantado_o_lote_nasce_limpo(self):
        contratos = tabela(7, DATA, CONTRATOS)
        assert contratos.height == 60
        assert contratos["cpf_cliente"].null_count() == 0
        assert contratos["cpf_cliente"].str.len_chars().eq(11).all()
        assert set(contratos["status"]) <= DOMINIO_STATUS
        assert contratos["cep"].str.slice(0, 5).is_in([cep for _, _, cep in LOCAL_POR_UF.values()]).all()
        assert contratos["estado"].null_count() == 0
        assert set(contratos["estado"]) <= {estado for _, estado, _ in LOCAL_POR_UF.values()}
        assert (tabela(7, DATA, PARCELAS)["valor_devido"] > 0).all()
        assert (tabela(7, DATA, PAGAMENTOS)["valor_pago"] > 0).all()

    def test_cada_defeito_aparece_na_contagem_fixa(self):
        contratos = tabela(7, DATA, CONTRATOS, True)
        cpf = contratos["cpf_cliente"]
        estado = contratos["estado"]
        assert cpf.null_count() == CONTAGEM_DE_DEFEITOS["cpf_ausente"] == 2
        assert (cpf == "11111111111").sum() + (cpf == "123").sum() == CONTAGEM_DE_DEFEITOS["cpf_malformado"] == 2
        assert (
            (~contratos["status"].is_in(list(DOMINIO_STATUS))).sum()
            == CONTAGEM_DE_DEFEITOS["status_fora_do_dominio"]
            == 2
        )
        assert estado.null_count() == CONTAGEM_DE_DEFEITOS["estado_ausente"] == 1
        assert (estado == "Atlântida").sum() == CONTAGEM_DE_DEFEITOS["estado_desconhecido"] == 1
        assert (
            (tabela(7, DATA, PARCELAS, True)["valor_devido"] <= 0).sum()
            == CONTAGEM_DE_DEFEITOS["valor_devido_fora_da_faixa"]
            == 2
        )
        assert (
            (tabela(7, DATA, PAGAMENTOS, True)["valor_pago"] <= 0).sum()
            == CONTAGEM_DE_DEFEITOS["valor_pago_fora_da_faixa"]
            == 2
        )

    def test_so_os_defeitos_plantados_diferem_do_lote_limpo(self):
        limpo = tabela(7, DATA, CONTRATOS)
        sujo = tabela(7, DATA, CONTRATOS, True)
        assert limpo.height == sujo.height
        colunas_sem_defeito = [c for c in limpo.columns if c not in ("cpf_cliente", "status", "estado")]
        assert limpo.select(colunas_sem_defeito).equals(sujo.select(colunas_sem_defeito))
        linhas_alteradas = (
            limpo["cpf_cliente"].ne_missing(sujo["cpf_cliente"])
            | limpo["status"].ne(sujo["status"])
            | limpo["estado"].ne_missing(sujo["estado"])
        ).sum()
        assert linhas_alteradas == 2 + 2 + 2 + 1 + 1

    def test_o_contrato_de_parcelas_e_pagamentos_nao_tem_chave_duplicada_nem_nula(self):
        for chave, coluna in ((PARCELAS, "id_parcela"), (PAGAMENTOS, "id_pagamento")):
            ids = tabela(7, DATA, chave, True)[coluna]
            assert ids.null_count() == 0 and ids.is_unique().all()


class PassaPelaBordaTest:
    def test_o_caminho_do_gerador_para_a_borda_nao_loga_valor_pessoal(self, caplog):
        odcs = contrato.carregar_contrato(CAMINHO_CONTRATO)
        lote = tabela(7, DATA, CONTRATOS, True)
        with caplog.at_level(logging.DEBUG):
            borda.aplicar_borda(lote, odcs, "contratos", "credito", MapaEmMemoria(), b"chave-de-teste")
        pessoais = [str(v) for coluna in [*FAMILIA_PESSOAL, "renda_mensal"] for v in lote[coluna].drop_nulls()]
        assert not [v for v in pessoais if v in caplog.text]
        assert "60 registros, 2 sem estado" in caplog.text

    def test_o_lote_com_defeitos_passa_o_contrato_e_so_o_cpf_e_o_estado_ruins_viram_marca(self):
        odcs = contrato.carregar_contrato(CAMINHO_CONTRATO)
        lote = tabela(7, DATA, CONTRATOS, True)
        resultado = borda.aplicar_borda(lote, odcs, "contratos", "credito", MapaEmMemoria(), b"chave-de-teste")
        assert resultado.height == 60
        assert resultado["estado"].null_count() == 2
        assert set(resultado["estado"].drop_nulls()) <= set(UF_DA_CIDADE.values())
        assert resultado["cpf_motivo"].value_counts().sort("cpf_motivo").to_dicts() == [
            {"cpf_motivo": None, "count": 56},
            {"cpf_motivo": "ausente", "count": 2},
            {"cpf_motivo": "malformado", "count": 2},
        ]

    def test_estado_convertido_confere_com_a_uf_da_cidade_de_cada_contrato(self):
        odcs = contrato.carregar_contrato(CAMINHO_CONTRATO)
        lote = tabela(7, DATA, CONTRATOS)
        resultado = borda.aplicar_borda(lote, odcs, "contratos", "credito", MapaEmMemoria(), b"chave-de-teste")
        assert resultado["estado"].to_list() == [UF_DA_CIDADE[cidade] for cidade in lote["cidade"]]

    def test_nenhum_valor_pessoal_do_gerador_sai_da_borda(self):
        odcs = contrato.carregar_contrato(CAMINHO_CONTRATO)
        lote = tabela(7, DATA, CONTRATOS, True)
        resultado = borda.aplicar_borda(lote, odcs, "contratos", "credito", MapaEmMemoria(), b"chave-de-teste")
        saidas = {str(c) for linha in resultado.rows() for c in linha} | set(resultado.columns)
        pessoais = {str(v) for coluna in FAMILIA_PESSOAL for v in lote[coluna].drop_nulls()}
        assert not pessoais & saidas
        for coluna in [*FAMILIA_PESSOAL, "renda_mensal", "valor_principal", "taxa_juros_mensal"]:
            assert coluna not in resultado.columns

    @pytest.mark.parametrize("data", [date(2026, 11, 30), date(2026, 5, 31)])
    @pytest.mark.parametrize(
        ("chave", "nome", "banco"),
        [
            (CONTRATOS, "contratos", "credito"),
            (PARCELAS, "parcelas", "credito"),
            (PAGAMENTOS, "pagamentos", "pagamentos"),
        ],
    )
    def test_o_estado_sem_defeitos_fecha_o_mes_com_a_quarentena_vazia(self, chave, nome, banco, data):
        odcs = contrato.carregar_contrato(CAMINHO_CONTRATO)
        lote = tabela(42, data, chave)
        mascarado = borda.aplicar_borda(lote, odcs, nome, banco, MapaEmMemoria(), b"chave-de-teste")
        resultado = qualidade.avaliar(
            mascarado,
            nome,
            qualidade.regras_do_contrato(odcs),
            qualidade.Modo.FECHAMENTO_MENSAL,
            tuple(contrato.colunas_pessoais(odcs, nome)),
        )
        assert resultado.quarentena.height == 0
        assert resultado.bons.height == lote.height

    def test_em_30_de_novembro_nao_ha_pagamento_no_mes_nem_no_anterior(self):
        assert tabela(42, date(2026, 11, 30), PAGAMENTOS).height == 0

    def test_em_31_de_maio_ha_pagamentos_para_o_lote_limpo_nao_passar_vazio(self):
        # 53 é a contagem medida na réplica de homologação nesta data, com a semente 42.
        assert tabela(42, date(2026, 5, 31), PAGAMENTOS).height == 53

    def test_parcelas_e_pagamentos_com_defeito_tambem_passam_o_contrato(self):
        odcs = contrato.carregar_contrato(CAMINHO_CONTRATO)
        for chave, nome, banco in ((PARCELAS, "parcelas", "credito"), (PAGAMENTOS, "pagamentos", "pagamentos")):
            lote = tabela(7, DATA, chave, True)
            resultado = borda.aplicar_borda(lote, odcs, nome, banco, MapaEmMemoria(), b"chave-de-teste")
            assert resultado.height == lote.height
            assert resultado["banco"].unique().to_list() == [banco]

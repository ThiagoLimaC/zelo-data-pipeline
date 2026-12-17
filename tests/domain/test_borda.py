"""Testes da borda da source 1: UF do estado e a ordem banco, estado, contrato, mascaramento (regras 6, 12 e 17)."""

import logging
from datetime import date, datetime

import polars as pl
import pytest
from adapters.test_mapa_em_memoria import MapaEmMemoria

from zelo_pipeline.domain import borda, contrato

CPF_A = "52998224725"
CPF_B = "11144477735"
CHAVE = b"chave-de-teste"
CONTRATO_SOURCE1 = contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml")

# Valores falsos de contato, endereço, cidade, CEP e renda: nenhum pode sair da borda nem aparecer em log ou exceção.
CANARIO_TELEFONE = "CANARIO_PESSOAL_TELEFONE"
CANARIO_EMAIL = "CANARIO_PESSOAL_EMAIL"
CANARIO_ENDERECO = "CANARIO_PESSOAL_ENDERECO"
CANARIO_CIDADE = "CANARIO_PESSOAL_CIDADE"
CANARIO_CEP = "CANARIO_PESSOAL_CEP"
CANARIO_RENDA = 98765.43
CANARIO_CPF = "CANARIO_PESSOAL_DOCUMENTO"

# As 27 UFs com o nome que o IBGE usa, escritas à mão.
UFS_ESPERADAS = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceará",
    "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul", "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná",
    "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina", "SP": "São Paulo",
    "SE": "Sergipe", "TO": "Tocantins",
}  # fmt: skip

ESQUEMA_CONTRATOS = {
    "id_contrato": pl.String,
    "cpf_cliente": pl.String,
    "status": pl.String,
    "produto": pl.String,
    "id_parceiro": pl.String,
    "condicoes_renegociadas": pl.String,
    "quantidade_parcelas": pl.Int64,
    "data_origem": pl.Date,
    "saldo_devedor": pl.Float64,
    "valor_atualizado": pl.Float64,
    "receita_juros_mes": pl.Float64,
    "updated_at": pl.Datetime,
    "valor_principal": pl.Float64,
    "taxa_juros_mensal": pl.Float64,
    "telefone": pl.String,
    "email": pl.String,
    "endereco": pl.String,
    "cidade": pl.String,
    "cep": pl.String,
    "estado": pl.String,
    "renda_mensal": pl.Float64,
}


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(CONTRATO_SOURCE1)


def lote_contratos(cpfs=(CPF_A, CPF_B), estados=("São Paulo", "DF"), **sobrescritas) -> pl.DataFrame:
    n = len(cpfs)
    colunas = {
        "id_contrato": [f"C{i}" for i in range(n)],
        "cpf_cliente": list(cpfs),
        "status": ["ativo"] * n,
        "produto": ["pessoal"] * n,
        "id_parceiro": [None] * n,
        "condicoes_renegociadas": [None] * n,
        "quantidade_parcelas": [3] * n,
        "data_origem": [date(2026, 1, 5)] * n,
        "saldo_devedor": [500.0] * n,
        "valor_atualizado": [None] * n,
        "receita_juros_mes": [12.5] * n,
        "updated_at": [datetime(2026, 1, 5, 3)] * n,
        "valor_principal": [1000.0] * n,
        "taxa_juros_mensal": [2.5] * n,
        "telefone": [CANARIO_TELEFONE] * n,
        "email": [CANARIO_EMAIL] * n,
        "endereco": [CANARIO_ENDERECO] * n,
        "cidade": [CANARIO_CIDADE] * n,
        "cep": [CANARIO_CEP] * n,
        "estado": list(estados),
        "renda_mensal": [CANARIO_RENDA] * n,
    }
    colunas.update(sobrescritas)
    return pl.DataFrame(colunas, schema=ESQUEMA_CONTRATOS)


def aplicar(odcs, lote, tabela="contratos", banco="credito", mapa=None) -> pl.DataFrame:
    return borda.aplicar_borda(lote, odcs, tabela, banco, mapa or MapaEmMemoria(), CHAVE)


def celulas(quadro: pl.DataFrame) -> list[str]:
    return [str(c) for linha in quadro.rows() for c in linha]


def ufs(estados: list) -> list:
    quadro = pl.DataFrame({"estado": estados}, schema={"estado": pl.String})
    return quadro.select(borda.converter_para_uf(pl.col("estado")).alias("uf"))["uf"].to_list()


class ConverterParaUfTest:
    @pytest.mark.parametrize(("uf", "nome"), list(UFS_ESPERADAS.items()))
    def test_o_nome_oficial_e_a_sigla_dao_a_mesma_uf(self, uf, nome):
        assert ufs([nome, uf]) == [uf, uf]

    @pytest.mark.parametrize(
        ("entrada", "uf"),
        [
            ("sao paulo", "SP"),
            ("SÃO PAULO", "SP"),
            ("  Ceará ", "CE"),
            ("ceara", "CE"),
            ("sp", "SP"),
            (" rj ", "RJ"),
            ("Rio Grande do Norte", "RN"),
            ("rio grande do sul", "RS"),
            ("Espírito Santo", "ES"),
            ("espirito santo", "ES"),
        ],
    )
    def test_ignora_caixa_acento_e_espaco_nas_pontas(self, entrada, uf):
        assert ufs([entrada]) == [uf]

    @pytest.mark.parametrize("entrada", [None, "", "  ", "Atlântida", "XX", "S", "São", "Rio Grande", "Brasil"])
    def test_estado_ausente_ou_desconhecido_da_uf_nula(self, entrada):
        assert ufs([entrada]) == [None]

    def test_cada_linha_tem_a_sua_uf_na_mesma_ordem(self):
        assert ufs(["Rio Grande do Sul", None, "sp"]) == ["RS", None, "SP"]

    def test_as_27_ufs_estao_na_tabela(self):
        assert borda.NOME_POR_UF == UFS_ESPERADAS


class AplicarBordaTest:
    def test_acrescenta_o_banco_converte_o_estado_e_troca_o_cpf_pelo_substituto(self, odcs):
        resultado = aplicar(odcs, lote_contratos())
        assert resultado["banco"].to_list() == ["credito", "credito"]
        assert resultado["estado"].to_list() == ["SP", "DF"]
        assert "cpf_cliente" not in resultado.columns
        assert resultado["id_substituto"].null_count() == 0
        assert resultado["cpf_motivo"].to_list() == [None, None]

    def test_devolve_so_as_colunas_do_contrato_mais_o_que_o_mascaramento_acrescenta(self, odcs):
        resultado = aplicar(odcs, lote_contratos())
        assert resultado.columns == [
            "banco",
            "id_contrato",
            "status",
            "produto",
            "id_parceiro",
            "condicoes_renegociadas",
            "quantidade_parcelas",
            "data_origem",
            "estado",
            "saldo_devedor",
            "valor_atualizado",
            "receita_juros_mes",
            "updated_at",
            "id_substituto",
            "cpf_motivo",
            "cpf_hmac",
        ]

    def test_cidade_e_cep_nao_chegam_ao_resultado_so_a_uf(self, odcs):
        resultado = aplicar(odcs, lote_contratos())
        assert "cidade" not in resultado.columns and "cep" not in resultado.columns
        assert resultado["estado"].null_count() == 0

    def test_sem_a_coluna_estado_o_estado_fica_nulo_e_o_lote_passa(self, odcs):
        resultado = aplicar(odcs, lote_contratos().drop("estado"))
        assert resultado["estado"].to_list() == [None, None]

    def test_estado_desconhecido_ou_ausente_da_uf_nula_e_o_registro_segue(self, odcs):
        resultado = aplicar(odcs, lote_contratos(estados=("Atlântida", None)))
        assert resultado["estado"].to_list() == [None, None]
        assert resultado.height == 2

    def test_cpf_ausente_e_malformado_seguem_para_a_quarentena_com_o_motivo(self, odcs):
        resultado = aplicar(odcs, lote_contratos(cpfs=(None, "123", CPF_A), estados=("SP",) * 3))
        assert resultado["cpf_motivo"].to_list() == ["ausente", "malformado", None]
        assert resultado["id_substituto"].to_list()[:2] == [None, None]

    def test_tabela_sem_coluna_pessoal_nem_estado_so_ganha_o_banco(self, odcs):
        parcelas = pl.DataFrame(
            {
                "id_parcela": ["P1"],
                "id_contrato": ["C0"],
                "numero_parcela": [1],
                "situacao": ["aberta"],
                "data_vencimento": [date(2026, 2, 1)],
                "valor_devido": [10.0],
                "updated_at": [None],
            },
            schema_overrides={"updated_at": pl.Datetime},
        )
        resultado = aplicar(odcs, parcelas, tabela="parcelas")
        assert resultado.columns == [
            "banco",
            "id_parcela",
            "id_contrato",
            "situacao",
            "data_vencimento",
            "valor_devido",
            "updated_at",
        ]
        assert resultado["banco"].to_list() == ["credito"]

    def test_o_banco_do_lote_vem_do_argumento(self, odcs):
        pagamentos = pl.DataFrame(
            {
                "id_pagamento": ["G1"],
                "id_parcela": ["P1"],
                "valor_pago": [10.0],
                "data_pagamento": [date(2026, 2, 3)],
                "situacao": ["confirmado"],
                "meio_pagamento": ["pix"],
            }
        )
        assert aplicar(odcs, pagamentos, "pagamentos", banco="pagamentos")["banco"].to_list() == ["pagamentos"]

    def test_violacao_de_contrato_aborta_o_lote_e_lista_todas_as_violacoes(self, odcs):
        lote = lote_contratos().drop("saldo_devedor", "id_contrato")
        with pytest.raises(contrato.ContratoViolado) as erro:
            aplicar(odcs, lote)
        assert sorted((v.coluna, v.verificacao) for v in erro.value.violacoes) == [
            ("id_contrato", "coluna_ausente"),
            ("saldo_devedor", "coluna_ausente"),
        ]

    def test_o_contrato_vence_o_mascaramento_lote_violado_nao_chega_a_mascarar(self, odcs):
        class MapaQueConta(MapaEmMemoria):
            consultas = 0

            def resolver(self, cpfs):
                MapaQueConta.consultas += 1
                return super().resolver(cpfs)

        with pytest.raises(contrato.ContratoViolado):
            aplicar(odcs, lote_contratos().drop("status"), mapa=MapaQueConta())
        assert MapaQueConta.consultas == 0

    def test_lote_vazio_passa_e_devolve_zero_linhas_com_as_colunas_do_contrato(self, odcs):
        resultado = aplicar(odcs, lote_contratos(cpfs=(), estados=()))
        assert resultado.height == 0
        assert {"banco", "estado", "id_substituto", "cpf_motivo"} <= set(resultado.columns)


class CanarioDaBordaTest:
    def test_nenhum_cpf_contato_endereco_cidade_cep_nem_renda_sai_em_coluna(self, odcs):
        lote = lote_contratos(cpfs=(CPF_A, CANARIO_CPF))
        resultado = aplicar(odcs, lote)
        saidas = celulas(resultado) + resultado.columns
        proibidos = [
            CPF_A,
            CANARIO_CPF,
            CANARIO_TELEFONE,
            CANARIO_EMAIL,
            CANARIO_ENDERECO,
            CANARIO_CIDADE,
            CANARIO_CEP,
            "98765.43",
        ]
        for proibido in proibidos:
            assert not any(proibido in s for s in saidas), proibido
        for coluna in ("telefone", "email", "endereco", "cidade", "cep", "renda_mensal", "cpf_cliente"):
            assert coluna not in resultado.columns

    def test_nenhum_valor_pessoal_vai_para_o_log(self, odcs, caplog):
        lote = lote_contratos(cpfs=(CPF_A, CANARIO_CPF), estados=(CANARIO_CIDADE, "SP"))
        with caplog.at_level(logging.DEBUG):
            aplicar(odcs, lote)
        assert "borda da tabela contratos: 2 registros, 1 sem estado" in caplog.text
        for proibido in (CPF_A, CANARIO_CPF, CANARIO_TELEFONE, CANARIO_EMAIL, CANARIO_ENDERECO, CANARIO_CIDADE):
            assert proibido not in caplog.text
        for proibido in (CANARIO_CEP, "98765"):
            assert proibido not in caplog.text

    def test_nenhum_valor_pessoal_vai_para_a_excecao_do_aborto(self, odcs, caplog):
        lote = lote_contratos(cpfs=(CPF_A, CANARIO_CPF)).drop("saldo_devedor")
        with caplog.at_level(logging.DEBUG), pytest.raises(contrato.ContratoViolado) as erro:
            aplicar(odcs, lote)
        texto = str(erro.value) + caplog.text
        for proibido in (CPF_A, CANARIO_CPF, CANARIO_TELEFONE, CANARIO_EMAIL, CANARIO_ENDERECO, CANARIO_CIDADE):
            assert proibido not in texto
        for proibido in (CANARIO_CEP, "98765"):
            assert proibido not in texto

    def test_estado_com_valor_estranho_nao_chega_ao_resultado_nem_ao_log(self, odcs, caplog):
        with caplog.at_level(logging.DEBUG):
            resultado = aplicar(odcs, lote_contratos(estados=(CANARIO_CIDADE, CANARIO_ENDERECO)))
        assert resultado["estado"].to_list() == [None, None]
        assert CANARIO_CIDADE not in caplog.text and CANARIO_ENDERECO not in caplog.text

    def test_nenhum_valor_pessoal_vai_para_a_excecao_do_mapa_defeituoso(self, odcs):
        class MapaDefeituoso:
            def resolver(self, cpfs):
                return {}

        with pytest.raises(ValueError, match="1 CPF") as erro:
            aplicar(odcs, lote_contratos(cpfs=(CPF_A,), estados=("SP",)), mapa=MapaDefeituoso())
        assert CPF_A not in str(erro.value)

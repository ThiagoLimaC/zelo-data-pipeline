"""Testes do leitor ADBC da source 1 contra um Postgres real em contêiner, semeado pelo semeador e lido pelo leitor.

As fixtures do servidor estão em `conftest.py`. O papel de leitura é o que o semeio cria (`leitor_prod`), o mesmo que a
extração usa na nuvem; as linhas de cada caso são escritas à mão, para o esperado não vir do código que se testa.
"""

import logging
import time
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import unquote, urlsplit

import polars as pl
import psycopg
import pytest
from log_sem_dado_pessoal import CANARIOS
from psycopg import sql

from zelo_pipeline.adapters import gerador_source1, semeador_postgres
from zelo_pipeline.adapters.gerador_source1 import BANCO_DA_TABELA
from zelo_pipeline.adapters.leitor_source1_adbc import (
    ErroDeLeitura,
    LeitorSource1Adbc,
    consulta_da_tabela,
    inicio_da_janela_de_pagamentos,
    uri_do_banco,
)
from zelo_pipeline.domain import contrato

pytestmark = pytest.mark.postgres_real

SEMENTE = 7
DATA = date(2026, 5, 20)
LEITOR = "leitor_prod"
SENHA_LEITOR = "SENHA_CANARIO_LEITOR"
BANCOS = ("credito", "pagamentos")
CANARIO_NOME, CANARIO_DOCUMENTO = CANARIOS
ODCS = contrato.carregar_contrato(contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml"))


@pytest.fixture(autouse=True)
def reiniciar(superusuario):
    """Apaga os bancos e os leitores antes de cada teste: o papel é do cluster, e o resultado não depende da ordem."""
    with psycopg.connect(dbname="postgres", autocommit=True, **superusuario) as conexao:
        for banco in BANCOS:
            conexao.execute(f"DROP DATABASE IF EXISTS {banco} WITH (FORCE)")
        for ambiente in semeador_postgres.AMBIENTES:
            conexao.execute(f"DROP ROLE IF EXISTS {semeador_postgres.nome_do_leitor(ambiente)}")


@pytest.fixture
def semeada(servidor):
    """Conexões do mestre aos dois bancos, já semeados com o estado do gerador e com o leitor criado."""
    with psycopg.connect(dbname="postgres", autocommit=True, **servidor) as administrativa:
        semeador_postgres.garantir_bancos(administrativa, BANCOS)
    abertas = {banco: psycopg.connect(dbname=banco, **servidor) for banco in BANCOS}
    semeador_postgres.semear(abertas, gerador_source1.estado_em(SEMENTE, DATA), "prod", SENHA_LEITOR)
    yield abertas
    for conexao in abertas.values():
        conexao.close()


def _uris(servidor, senha=SENHA_LEITOR):
    return {banco: uri_do_banco(servidor["host"], servidor["port"], banco, LEITOR, senha) for banco in BANCOS}


@pytest.fixture
def uris(servidor):
    return _uris(servidor)


def _inserir(conexoes, tabela, linhas, esvaziar=True):
    """Grava as linhas dadas, como o mestre, depois de esvaziar a tabela; cada linha traz só as colunas que importam."""
    conexao = conexoes[BANCO_DA_TABELA[tabela]]
    if esvaziar:
        conexao.execute(sql.SQL("TRUNCATE {}").format(sql.Identifier(tabela)))
    for linha in linhas:
        comando = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(tabela),
            sql.SQL(", ").join(map(sql.Identifier, linha)),
            sql.SQL(", ").join(sql.Placeholder() * len(linha)),
        )
        conexao.execute(comando, list(linha.values()))
    conexao.commit()


def _executar(conexoes, banco, comando, parametros=None):
    conexoes[banco].execute(comando, parametros)
    conexoes[banco].commit()


def _contrato(id_contrato, **sobrescritas):
    return {
        "id_contrato": id_contrato,
        "status": "ativo",
        "produto": "pessoal",
        "data_origem": date(2026, 1, 5),
        "valor_principal": Decimal("1000.00"),
        "quantidade_parcelas": 3,
        "taxa_juros_mensal": Decimal("2.50"),
        "saldo_devedor": Decimal("800.00"),
        "receita_juros_mes": Decimal("10.00"),
        **sobrescritas,
    }


def _parcela(id_parcela, situacao="aberta", **sobrescritas):
    return {
        "id_parcela": id_parcela,
        "id_contrato": "c1",
        "numero_parcela": 1,
        "situacao": situacao,
        "data_vencimento": date(2026, 6, 1),
        "valor_devido": Decimal("100.00"),
        **sobrescritas,
    }


def _pagamento(id_pagamento, data_pagamento, **sobrescritas):
    return {
        "id_pagamento": id_pagamento,
        "id_parcela": "p1",
        "valor_pago": Decimal("100.00"),
        "data_pagamento": data_pagamento,
        "situacao": "confirmado",
        "meio_pagamento": "pix",
        **sobrescritas,
    }


def _ler(uris, tabela, data=DATA):
    with LeitorSource1Adbc(uris, ODCS) as leitor:
        return leitor.ler(tabela, data)


def _com_banco(lote, tabela):
    return lote.with_columns(banco=pl.lit(BANCO_DA_TABELA[tabela]))


class JanelaPorTabelaTest:
    def test_contratos_saem_inteiros_ordenados_pela_chave_em_ordem_de_byte(self, semeada, uris):
        # A ordem de gravação é embaralhada e mistura maiúscula e minúscula: a ordem de byte põe 'B1' e 'C4' antes.
        _inserir(semeada, "contratos", [_contrato(i) for i in ("b2", "B1", "a3", "C4")])
        assert _ler(uris, "contratos")["id_contrato"].to_list() == ["B1", "C4", "a3", "b2"]

    def test_parcelas_saem_todas_menos_as_pagas(self, semeada, uris):
        situacoes = {"p1": "aberta", "p2": "vencida", "p3": "paga", "p4": "renegociada"}
        _inserir(semeada, "parcelas", [_parcela(i, s) for i, s in situacoes.items()])
        assert _ler(uris, "parcelas")["id_parcela"].to_list() == ["p1", "p2", "p4"]

    def test_pagamentos_saem_do_primeiro_dia_do_mes_anterior_ate_a_data_inclusive(self, semeada, uris):
        datas = {
            "g1": date(2026, 3, 31),
            "g2": date(2026, 4, 1),
            "g3": date(2026, 4, 30),
            "g4": date(2026, 5, 1),
            "g5": date(2026, 5, 20),
            "g6": date(2026, 5, 21),
        }
        _inserir(semeada, "pagamentos", [_pagamento(i, d) for i, d in datas.items()])
        assert _ler(uris, "pagamentos")["id_pagamento"].to_list() == ["g2", "g3", "g4", "g5"]

    def test_a_janela_de_janeiro_alcanca_dezembro_do_ano_anterior(self, semeada, uris):
        datas = {"g1": date(2025, 11, 30), "g2": date(2025, 12, 1), "g3": date(2026, 1, 15), "g4": date(2026, 1, 16)}
        _inserir(semeada, "pagamentos", [_pagamento(i, d) for i, d in datas.items()])
        assert _ler(uris, "pagamentos", date(2026, 1, 15))["id_pagamento"].to_list() == ["g2", "g3"]

    def test_outra_data_de_processamento_muda_a_janela_e_a_mesma_data_da_o_mesmo_lote(self, semeada, uris):
        _inserir(semeada, "pagamentos", [_pagamento("g1", date(2026, 4, 10)), _pagamento("g2", date(2026, 6, 10))])
        assert _ler(uris, "pagamentos", date(2026, 5, 20))["id_pagamento"].to_list() == ["g1"]
        assert _ler(uris, "pagamentos", date(2026, 6, 20))["id_pagamento"].to_list() == ["g2"]
        assert _ler(uris, "pagamentos", DATA).equals(_ler(uris, "pagamentos", DATA))

    def test_linha_sem_valor_na_coluna_da_janela_entra_e_o_contrato_aborta_o_lote(self, semeada, uris):
        _executar(semeada, "credito", "ALTER TABLE parcelas ALTER COLUMN situacao DROP NOT NULL")
        _executar(semeada, "pagamentos", "ALTER TABLE pagamentos ALTER COLUMN data_pagamento DROP NOT NULL")
        _inserir(semeada, "parcelas", [_parcela("p1", "paga"), _parcela("p2", None)])
        _inserir(semeada, "pagamentos", [_pagamento("g1", date(2020, 1, 1)), _pagamento("g2", None)])
        parcelas, pagamentos = _ler(uris, "parcelas"), _ler(uris, "pagamentos")
        assert parcelas["id_parcela"].to_list() == ["p2"]
        assert pagamentos["id_pagamento"].to_list() == ["g2"]
        with pytest.raises(contrato.ContratoViolado) as erro:
            contrato.validar_lote(_com_banco(pagamentos, "pagamentos"), ODCS, "pagamentos")
        assert [(v.coluna, v.verificacao) for v in erro.value.violacoes] == [
            ("data_pagamento", "nulo_em_coluna_obrigatoria")
        ]

    def test_a_leitura_traz_so_as_colunas_do_contrato_e_nenhum_contato_do_titular(self, semeada, uris):
        _inserir(semeada, "contratos", [_contrato("c1", email=f"{CANARIO_NOME}@exemplo.test", telefone=CANARIO_NOME)])
        lote = _ler(uris, "contratos")
        assert lote.columns == contrato.colunas_da_source(ODCS, "contratos")
        assert not {"email", "telefone", "endereco", "cep", "renda_mensal", "valor_principal"} & set(lote.columns)


class TiposDoLoteTest:
    def test_o_lote_chega_nos_tipos_do_contrato_e_passa_pela_validacao_de_borda(self, semeada, uris):
        for tabela in BANCO_DA_TABELA:
            lote = _ler(uris, tabela)
            assert lote.height > 0
            tipos = contrato.tipos_polars(ODCS, tabela)
            assert dict(lote.schema) == {coluna: tipos[coluna] for coluna in lote.columns}
            assert contrato.validar_lote(_com_banco(lote, tabela), ODCS, tabela).height == lote.height

    def test_contratos_chegam_com_o_tipo_escrito_a_mao(self, semeada, uris):
        _inserir(
            semeada,
            "contratos",
            [_contrato("c1", updated_at=datetime(2026, 5, 1, 3, 30), valor_atualizado=Decimal("812.34"))],
        )
        lote = _ler(uris, "contratos")
        assert dict(lote.schema) == {
            "id_contrato": pl.String,
            "cpf_cliente": pl.String,
            "status": pl.String,
            "produto": pl.String,
            "id_parceiro": pl.String,
            "condicoes_renegociadas": pl.String,
            "quantidade_parcelas": pl.Int64,
            "data_origem": pl.Date,
            "estado": pl.String,
            "saldo_devedor": pl.Float64,
            "valor_atualizado": pl.Float64,
            "receita_juros_mes": pl.Float64,
            "updated_at": pl.Datetime("us"),
        }
        assert lote.row(0, named=True) == {
            "id_contrato": "c1",
            "cpf_cliente": None,
            "status": "ativo",
            "produto": "pessoal",
            "id_parceiro": None,
            "condicoes_renegociadas": None,
            "quantidade_parcelas": 3,
            "data_origem": date(2026, 1, 5),
            "estado": None,
            "saldo_devedor": 800.0,
            "valor_atualizado": 812.34,
            "receita_juros_mes": 10.0,
            "updated_at": datetime(2026, 5, 1, 3, 30),
        }

    @pytest.mark.parametrize(
        ("tipo_sql", "escrito", "lido"),
        [
            ("numeric(14,2)", Decimal("999999999999.99"), 999999999999.99),
            ("numeric(7,2)", Decimal("99999.99"), 99999.99),
            ("numeric(7,2)", Decimal("0.01"), 0.01),
            ("numeric(14,2)", Decimal("-5.25"), -5.25),
            ("numeric", Decimal("1234.5678901"), 1234.5678901),
        ],
    )
    def test_numeric_de_qualquer_precisao_vira_float_sem_perder_o_valor(self, semeada, uris, tipo_sql, escrito, lido):
        _executar(semeada, "credito", f"ALTER TABLE parcelas ALTER COLUMN valor_devido TYPE {tipo_sql}")
        _inserir(semeada, "parcelas", [_parcela("p1", valor_devido=escrito)])
        lote = _ler(uris, "parcelas")
        assert lote.schema["valor_devido"] == pl.Float64
        assert lote["valor_devido"].to_list() == [lido]

    def test_numeric_sem_escala_fixa_com_escalas_diferentes_na_mesma_coluna_nao_derruba_a_leitura(self, semeada, uris):
        _executar(semeada, "credito", "ALTER TABLE parcelas ALTER COLUMN valor_devido TYPE numeric")
        valores = [Decimal("1.5"), Decimal("2.25"), Decimal("3.125"), Decimal("4")]
        _inserir(semeada, "parcelas", [_parcela(f"p{i}", valor_devido=v) for i, v in enumerate(valores)])
        assert _ler(uris, "parcelas")["valor_devido"].to_list() == [1.5, 2.25, 3.125, 4.0]

    def test_tabela_vazia_chega_tipada_e_passa_pela_validacao_de_borda(self, semeada, uris):
        _inserir(semeada, "pagamentos", [])
        lote = _ler(uris, "pagamentos")
        assert lote.height == 0
        assert lote.schema["valor_pago"] == pl.Float64
        assert lote.schema["data_pagamento"] == pl.Date
        assert contrato.validar_lote(_com_banco(lote, "pagamentos"), ODCS, "pagamentos").height == 0

    def test_coluna_de_tipo_diferente_do_contrato_segue_para_a_borda_abortar(self, semeada, uris):
        _executar(
            semeada, "credito", "ALTER TABLE parcelas ALTER COLUMN valor_devido TYPE text USING valor_devido::text"
        )
        _inserir(semeada, "parcelas", [_parcela("p1", valor_devido="100.00")])
        lote = _ler(uris, "parcelas")
        assert lote.schema["valor_devido"] == pl.String
        with pytest.raises(contrato.ContratoViolado) as erro:
            contrato.validar_lote(_com_banco(lote, "parcelas"), ODCS, "parcelas")
        assert [(v.coluna, v.verificacao) for v in erro.value.violacoes] == [
            ("valor_devido", "tipo_diferente_do_contrato")
        ]


class IsolamentoTest:
    def test_commit_concorrente_fica_invisivel_para_as_leituras_do_mesmo_banco_ate_o_fim(self, semeada, uris):
        _inserir(semeada, "contratos", [_contrato("c1")])
        _inserir(semeada, "parcelas", [_parcela("p1")])
        with LeitorSource1Adbc(uris, ODCS) as leitor:
            contratos = leitor.ler("contratos", DATA)
            _executar(semeada, "credito", "UPDATE contratos SET status = 'baixado'")
            _inserir(semeada, "parcelas", [_parcela("p2")], esvaziar=False)
            parcelas = leitor.ler("parcelas", DATA)
            assert contratos["status"].to_list() == ["ativo"]
            assert parcelas["id_parcela"].to_list() == ["p1"]
            assert leitor.ler("contratos", DATA).equals(contratos)
            assert leitor.ler("parcelas", DATA).equals(parcelas)
        with LeitorSource1Adbc(uris, ODCS) as depois:
            assert depois.ler("contratos", DATA)["status"].to_list() == ["baixado"]
            assert depois.ler("parcelas", DATA)["id_parcela"].to_list() == ["p1", "p2"]

    def test_o_banco_que_nao_le_em_repeatable_read_aborta_a_leitura(self, semeada, servidor):
        sem_isolamento = {banco: uri.split("?")[0] for banco, uri in _uris(servidor).items()}
        with LeitorSource1Adbc(sem_isolamento, ODCS) as leitor:
            with pytest.raises(ErroDeLeitura, match="repeatable read"):
                leitor.ler("contratos", DATA)

    def test_o_fim_da_leitura_nao_deixa_transacao_nem_sessao_aberta(self, semeada, uris, superusuario):
        def sessoes():
            with psycopg.connect(dbname="postgres", autocommit=True, **superusuario) as conexao:
                return conexao.execute(
                    "SELECT count(*) FILTER (WHERE state = 'idle in transaction'), count(*) "
                    "FROM pg_stat_activity WHERE usename = %s",
                    (LEITOR,),
                ).fetchone()

        with LeitorSource1Adbc(uris, ODCS) as leitor:
            leitor.ler("contratos", DATA)
            leitor.ler("pagamentos", DATA)
            assert sessoes() == (2, 2), "cada banco segura a transação aberta enquanto o leitor está em uso"
        for _ in range(30):
            if sessoes() == (0, 0):
                break
            time.sleep(0.1)
        assert sessoes() == (0, 0)

    def test_fechar_duas_vezes_e_sem_leitura_nao_falha(self, uris):
        leitor = LeitorSource1Adbc(uris, ODCS)
        leitor.fechar()
        leitor.fechar()


class SemDadoPessoalNoLogTest:
    def test_cpf_e_contato_do_titular_nao_aparecem_no_log_da_leitura(self, semeada, uris, caplog):
        _inserir(
            semeada,
            "contratos",
            [
                _contrato(
                    "c1",
                    cpf_cliente=CANARIO_DOCUMENTO,
                    email=f"{CANARIO_NOME}@exemplo.test",
                    endereco=CANARIO_NOME,
                    cep=CANARIO_DOCUMENTO,
                )
            ],
        )
        with caplog.at_level(logging.DEBUG):
            lote = _ler(uris, "contratos")
        assert lote["cpf_cliente"].to_list() == [CANARIO_DOCUMENTO], "o canário foi lido, então o log teve a chance"
        assert caplog.records
        for segredo in (CANARIO_DOCUMENTO, CANARIO_NOME, SENHA_LEITOR):
            assert segredo not in caplog.text

    def test_falha_de_conexao_nao_leva_senha_nem_endereco_ao_log_nem_a_mensagem(self, semeada, servidor, caplog):
        com_senha_errada = _uris(servidor, senha=CANARIO_DOCUMENTO)
        with caplog.at_level(logging.DEBUG), pytest.raises(ErroDeLeitura) as erro:
            _ler(com_senha_errada, "contratos")
        assert str(erro.value) == "falha ao ler a tabela contratos: OperationalError"
        assert erro.value.__cause__ is None and erro.value.__context__ is None
        for segredo in (CANARIO_DOCUMENTO, SENHA_LEITOR, servidor["host"], str(servidor["port"]), LEITOR):
            assert segredo not in caplog.text
            assert segredo not in str(erro.value)

    def test_falha_de_leitura_loga_so_o_tipo_da_excecao(self, semeada, uris, caplog):
        _executar(semeada, "credito", "ALTER TABLE contratos RENAME COLUMN produto TO produto_antigo")
        with caplog.at_level(logging.DEBUG), pytest.raises(ErroDeLeitura) as erro:
            _ler(uris, "contratos")
        assert str(erro.value) == "falha ao ler a tabela contratos: ProgrammingError"
        assert [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR] == [
            "falha ao ler a tabela contratos: ProgrammingError"
        ]


class UsoInvalidoTest:
    def test_tabela_fora_da_source_1_e_recusada_antes_de_abrir_conexao(self):
        with LeitorSource1Adbc({}, ODCS) as leitor, pytest.raises(ValueError, match="não é da source 1"):
            leitor.ler("clientes", DATA)


class UriDoBancoTest:
    def test_usuario_e_senha_com_caractere_especial_voltam_iguais_pelo_uri(self):
        uri = uri_do_banco("localhost", 5432, "credito", "leitor_prod", "p@ss:w/rd #1?")
        partes = urlsplit(uri)
        assert (unquote(partes.username), unquote(partes.password)) == ("leitor_prod", "p@ss:w/rd #1?")
        assert (partes.hostname, partes.port, partes.path) == ("localhost", 5432, "/credito")

    def test_o_uri_fixa_o_isolamento_repeatable_read_com_o_espaco_escapado(self):
        opcoes = urlsplit(uri_do_banco("localhost", 5432, "credito", "u", "s")).query
        assert unquote(opcoes) == "options=-c default_transaction_isolation=repeatable\\ read"


class ConsultaDaTabelaTest:
    @pytest.mark.parametrize(
        ("data", "inicio"),
        [
            (date(2026, 5, 20), date(2026, 4, 1)),
            (date(2026, 1, 1), date(2025, 12, 1)),
            (date(2026, 12, 31), date(2026, 11, 1)),
            (date(2026, 3, 31), date(2026, 2, 1)),
        ],
    )
    def test_a_janela_de_pagamentos_comeca_no_primeiro_dia_do_mes_anterior(self, data, inicio):
        assert inicio_da_janela_de_pagamentos(data) == inicio

    def test_nome_de_coluna_fora_do_padrao_do_contrato_aborta_antes_de_montar_o_sql(self):
        adulterado = contrato.carregar_contrato(contrato.CAMINHO_PADRAO.with_name("source1.odcs.yaml"))
        adulterado["schema"][0]["properties"][1]["name"] = 'id_contrato"; DROP TABLE contratos; --'
        with pytest.raises(ValueError, match="fora do padrão"):
            consulta_da_tabela(adulterado, "contratos", DATA)

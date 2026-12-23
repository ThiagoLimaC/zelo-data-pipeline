"""Testes da tarefa de semeio da source 1: parâmetros, ambiente e código de saída, sem Postgres."""

import logging
from datetime import date

import polars as pl
import pytest
import task_semear_source1
from log_sem_dado_pessoal import CANARIOS

from zelo_pipeline.adapters import gerador_source1, semeador_postgres

DATA = date(2026, 5, 20)
CANARIO_DOCUMENTO = CANARIOS[1]
AMBIENTE = {
    "SOURCE1_HOST": "replica.interno",
    "SOURCE1_MESTRE_USUARIO": "mestre",
    "SOURCE1_MESTRE_SENHA": "SENHA_CANARIO_MESTRE",
    "SOURCE1_AMBIENTE": "prod",
    "SOURCE1_LEITOR_SENHA": "SENHA_CANARIO_LEITOR",
}


class ConexaoFalsa:
    def __init__(self, banco):
        self.banco = banco
        self.fechada = False

    def close(self):
        self.fechada = True


@pytest.fixture
def conexoes(monkeypatch):
    abertas = {}
    monkeypatch.setattr(semeador_postgres, "garantir_bancos", lambda con, bancos: [])

    def conectar(ambiente, banco):
        abertas[banco] = ConexaoFalsa(banco)
        return abertas[banco]

    monkeypatch.setattr(task_semear_source1, "conectar", conectar)
    return abertas


@pytest.fixture
def chamadas(monkeypatch):
    registro = []
    monkeypatch.setattr(
        semeador_postgres,
        "semear",
        lambda con, estado, ambiente, senha: registro.append((con, estado, ambiente, senha)) or {},
    )
    return registro


def test_data_e_obrigatoria_e_valida():
    with pytest.raises(SystemExit) as sem_data:
        task_semear_source1.main([], AMBIENTE)
    assert sem_data.value.code == 2
    with pytest.raises(SystemExit) as invalida:
        task_semear_source1.main(["--data", "20/05/2026"], AMBIENTE)
    assert invalida.value.code == 2


def test_semeia_o_estado_da_data_nos_dois_bancos_e_fecha_as_conexoes(conexoes, chamadas):
    assert task_semear_source1.main(["--data", "2026-05-20", "--semente", "7"], AMBIENTE) == 0
    ((con, estado, ambiente, senha),) = chamadas
    assert set(con) == {"credito", "pagamentos"}
    assert all(c.fechada for c in conexoes.values())
    assert (ambiente, senha) == ("prod", "SENHA_CANARIO_LEITOR")
    esperado = gerador_source1.estado_em(7, DATA)
    assert estado.keys() == esperado.keys()
    assert all(estado[k].equals(esperado[k]) for k in esperado)


def test_reexecutar_com_a_mesma_data_entrega_o_mesmo_estado(conexoes, chamadas):
    for _ in range(2):
        assert task_semear_source1.main(["--data", "2026-05-20"], AMBIENTE) == 0
    primeiro, segundo = chamadas
    assert all(primeiro[1][k].equals(segundo[1][k]) for k in primeiro[1])


def test_data_diferente_entrega_estado_diferente(conexoes, chamadas):
    task_semear_source1.main(["--data", "2026-05-20"], AMBIENTE)
    task_semear_source1.main(["--data", "2026-06-25"], AMBIENTE)
    primeiro, segundo = chamadas
    assert not primeiro[1][("credito", "contratos")].equals(segundo[1][("credito", "contratos")])


def test_homologacao_segue_ate_o_semeador(conexoes, chamadas):
    ambiente = {**AMBIENTE, "SOURCE1_AMBIENTE": "homologacao"}
    assert task_semear_source1.main(["--data", "2026-05-20"], ambiente) == 0
    ((_, _, nome, _),) = chamadas
    assert nome == "homologacao"


@pytest.mark.parametrize("nome", ["prod", "homologacao"])
def test_sem_defeitos_grava_o_estado_limpo_do_gerador_nos_dois_ambientes(conexoes, chamadas, nome):
    argumentos = ["--data", "2026-05-20", "--sem-defeitos"]
    assert task_semear_source1.main(argumentos, {**AMBIENTE, "SOURCE1_AMBIENTE": nome}) == 0
    ((_, estado, _, _),) = chamadas
    limpo = gerador_source1.estado_em(42, DATA, com_defeitos=False)
    assert [k for k in limpo if not estado[k].equals(limpo[k])] == []
    sujo = gerador_source1.estado_em(42, DATA, com_defeitos=True)
    assert [k for k in sujo if estado[k].equals(sujo[k])] == []


def test_sem_a_opcao_o_semeio_segue_plantando_os_defeitos(conexoes, chamadas):
    assert task_semear_source1.main(["--data", "2026-05-20"], AMBIENTE) == 0
    ((_, estado, _, _),) = chamadas
    sujo = gerador_source1.estado_em(42, DATA, com_defeitos=True)
    assert [k for k in sujo if not estado[k].equals(sujo[k])] == []


@pytest.mark.parametrize(("opcao", "modo"), [([], "com defeitos"), (["--sem-defeitos"], "sem defeitos")])
def test_o_log_do_semeio_diz_a_data_e_o_modo(conexoes, chamadas, caplog, opcao, modo):
    with caplog.at_level(logging.INFO):
        assert task_semear_source1.main(["--data", "2026-05-20", *opcao], AMBIENTE) == 0
    assert f"semeio data=2026-05-20 modo={modo}" in caplog.messages


@pytest.mark.parametrize("ausente", ["SOURCE1_MESTRE_SENHA", "SOURCE1_AMBIENTE", "SOURCE1_LEITOR_SENHA"])
def test_variavel_ausente_falha_com_so_o_nome_no_log(conexoes, chamadas, caplog, ausente):
    ambiente = {k: v for k, v in AMBIENTE.items() if k != ausente}
    with caplog.at_level(logging.INFO):
        assert task_semear_source1.main(["--data", "2026-05-20"], ambiente) == 1
    assert ausente in caplog.text
    assert not any(valor in caplog.text for valor in ambiente.values())
    assert chamadas == [] and conexoes == {}


@pytest.mark.parametrize("invalido", ["staging", "PROD", "leitor_prod"])
def test_ambiente_invalido_falha_sem_abrir_conexao_e_sem_o_valor_no_log(conexoes, chamadas, caplog, invalido):
    with caplog.at_level(logging.DEBUG):
        assert task_semear_source1.main(["--data", "2026-05-20"], {**AMBIENTE, "SOURCE1_AMBIENTE": invalido}) == 1
    assert invalido not in caplog.text and "SENHA_CANARIO_LEITOR" not in caplog.text
    assert chamadas == [] and conexoes == {}


def test_falha_do_semeio_devolve_um_fecha_conexoes_e_loga_so_o_tipo(conexoes, monkeypatch, caplog):
    def falha(*args):
        raise RuntimeError(f"Key (cpf_cliente)=({CANARIO_DOCUMENTO}) already exists, senha SENHA_CANARIO_MESTRE")

    monkeypatch.setattr(semeador_postgres, "semear", falha)
    with caplog.at_level(logging.DEBUG):
        assert task_semear_source1.main(["--data", "2026-05-20"], AMBIENTE) == 1
    assert "RuntimeError" in caplog.text
    assert CANARIO_DOCUMENTO not in caplog.text and "SENHA_CANARIO_MESTRE" not in caplog.text
    assert all(c.fechada for c in conexoes.values())


def test_falha_de_conexao_fecha_o_que_abriu(monkeypatch, caplog):
    abertas = []

    def conectar(ambiente, banco):
        if abertas:
            raise OSError("sem rota")
        abertas.append(ConexaoFalsa(banco))
        return abertas[0]

    monkeypatch.setattr(task_semear_source1, "conectar", conectar)
    assert task_semear_source1.main(["--data", "2026-05-20"], AMBIENTE) == 1
    assert abertas[0].fechada


def test_ler_data():
    assert task_semear_source1.ler_data("2026-05-20") == DATA
    with pytest.raises(ValueError):
        task_semear_source1.ler_data("2026-13-01")


def test_executar_passa_o_estado_do_gerador_ao_semeador(chamadas):
    task_semear_source1.executar(DATA, 7, {"credito": object()}, "prod", "a")
    ((_, estado, ambiente, senha),) = chamadas
    assert (ambiente, senha) == ("prod", "a")
    assert isinstance(estado[("credito", "contratos")], pl.DataFrame)
    sujo = gerador_source1.estado_em(7, DATA, com_defeitos=True)
    assert [k for k in sujo if not estado[k].equals(sujo[k])] == []


def test_porta_invalida_falha_sem_o_valor_no_log(conexoes, chamadas, monkeypatch, caplog):
    monkeypatch.undo()  # usa o `conectar` real: a porta é conferida antes de abrir qualquer conexão
    ambiente = {**AMBIENTE, "SOURCE1_PORTA": "porta_segredo"}
    with caplog.at_level(logging.DEBUG):
        assert task_semear_source1.main(["--data", "2026-05-20"], ambiente) == 1
    assert "SOURCE1_PORTA" in caplog.text and "porta_segredo" not in caplog.text


def test_conectar_usa_ssl_porta_e_timeout(monkeypatch):
    recebido = {}
    monkeypatch.setattr(task_semear_source1.psycopg, "connect", lambda **kwargs: recebido.update(kwargs))
    task_semear_source1.conectar({**AMBIENTE, "SOURCE1_PORTA": "6543"}, "credito")
    assert recebido == {
        "host": "replica.interno",
        "port": 6543,
        "dbname": "credito",
        "user": "mestre",
        "password": "SENHA_CANARIO_MESTRE",
        "sslmode": "require",
        "connect_timeout": 10,
    }


def test_cria_os_bancos_pelo_postgres_antes_de_conectar_neles(monkeypatch, chamadas):
    ordem = []

    def conectar(ambiente, banco):
        ordem.append(("conectar", banco))
        return ConexaoFalsa(banco)

    def garantir(conexao, bancos):
        ordem.append(("garantir", conexao.banco, conexao.fechada, bancos))
        return []

    monkeypatch.setattr(task_semear_source1, "conectar", conectar)
    monkeypatch.setattr(semeador_postgres, "garantir_bancos", garantir)
    assert task_semear_source1.main(["--data", "2026-05-20"], AMBIENTE) == 0
    assert ordem[:2] == [("conectar", "postgres"), ("garantir", "postgres", False, ("credito", "pagamentos"))]
    assert {banco for etapa, banco, *_ in ordem[2:]} == {"credito", "pagamentos"}


def test_falha_ao_criar_os_bancos_devolve_um_fecha_a_conexao_e_loga_so_o_tipo(monkeypatch, caplog):
    aberta = ConexaoFalsa("postgres")

    def garantir(conexao, bancos):
        raise OSError("DETALHE_DO_DRIVER")

    monkeypatch.setattr(task_semear_source1, "conectar", lambda ambiente, banco: aberta)
    monkeypatch.setattr(semeador_postgres, "garantir_bancos", garantir)
    with caplog.at_level(logging.INFO):
        assert task_semear_source1.main(["--data", "2026-05-20"], AMBIENTE) == 1
    assert aberta.fechada
    assert "OSError" in caplog.text and "DETALHE_DO_DRIVER" not in caplog.text

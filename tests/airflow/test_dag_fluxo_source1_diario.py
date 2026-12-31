"""Testes da DAG diária da source 1: o arquivo é lido por AST e executado com um Airflow falso, sem AWS.

A ordem das tarefas, a regra de disparo do estado, a rede de cada tarefa, o comando do dbt e a linha de falha são a
regra da DAG.
"""

import ast
import logging
import runpy
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from log_sem_dado_pessoal import CANARIOS, achar_dado_pessoal

CAMINHO = Path(__file__).resolve().parents[2] / "airflow" / "dags" / "fluxo_source1_diario.py"

AMBIENTE = {
    "ECS_CLUSTER": "homologacao-airflow",
    "ECS_SUBNETS": "subnet-a,subnet-b",
    "ECS_SECURITY_GROUPS": "sg-tarefas",
    "ECS_SECURITY_GROUPS_EXTRACAO": "sg-extracao",
    "ECS_LOG_GROUP": "homologacao-tarefas",
    "ECS_TAREFA_EXTRACAO_SOURCE1": "familia-extracao",
    "ECS_TAREFA_QUALIDADE_SOURCE1": "familia-qualidade",
    "ECS_TAREFA_DBT": "familia-dbt",
    "ECS_TAREFA_ESTADO_SOURCES": "familia-estado",
}


class TarefaFalsa:
    """Guarda os argumentos do operador e as dependências que o `>>` declara."""

    def __init__(self, **argumentos):
        self.argumentos = argumentos
        self.depois: list[str] = []

    def __rshift__(self, outra):
        self.depois.append(outra.argumentos["task_id"])
        return outra


class DagFalso:
    def __init__(self, **argumentos):
        self.argumentos = argumentos

    def __enter__(self):
        return self

    def __exit__(self, *erro):
        return False


def _modulo(nome: str, **atributos) -> ModuleType:
    modulo = ModuleType(nome)
    vars(modulo).update(atributos)
    return modulo


def _carregar(monkeypatch, **ambiente) -> dict:
    """Executa o arquivo da DAG com o operador e o DAG falsos e devolve os nomes dele."""
    falsos = {
        "airflow": _modulo("airflow"),
        "airflow.sdk": _modulo("airflow.sdk", DAG=DagFalso, Param=lambda *a, **k: (a, k)),
        "airflow.providers.amazon.aws.operators.ecs": _modulo(
            "airflow.providers.amazon.aws.operators.ecs", EcsRunTaskOperator=TarefaFalsa
        ),
    }
    for nome, modulo in falsos.items():
        monkeypatch.setitem(sys.modules, nome, modulo)
    for nome, valor in {**AMBIENTE, **ambiente}.items():
        monkeypatch.setenv(nome, valor)
    return runpy.run_path(str(CAMINHO))


def _tarefas(nomes: dict) -> dict[str, TarefaFalsa]:
    return {v.argumentos["task_id"]: v for v in nomes.values() if isinstance(v, TarefaFalsa)}


def _comando(tarefa: TarefaFalsa) -> list[str]:
    return tarefa.argumentos["overrides"]["containerOverrides"][0]["command"]


def _rede(tarefa: TarefaFalsa) -> list[str]:
    return tarefa.argumentos["network_configuration"]["awsvpcConfiguration"]["securityGroups"]


@pytest.fixture
def nomes(monkeypatch) -> dict:
    return _carregar(monkeypatch)


def test_a_qualidade_vem_depois_da_extracao_e_libera_o_dbt_e_o_estado(nomes):
    assert {t: tarefa.depois for t, tarefa in _tarefas(nomes).items()} == {
        "extrair": ["medir_qualidade"],
        "medir_qualidade": ["transformar_no_dbt", "gravar_estado"],
        "transformar_no_dbt": [],
        "gravar_estado": [],
    }


def test_so_o_estado_roda_mesmo_com_falha_antes(nomes):
    regras = {t: tarefa.argumentos.get("trigger_rule") for t, tarefa in _tarefas(nomes).items()}
    assert regras == {
        "extrair": None,
        "medir_qualidade": None,
        "transformar_no_dbt": None,
        "gravar_estado": "all_done",
    }


def test_cada_tarefa_usa_a_familia_da_source1(nomes):
    familias = {t: tarefa.argumentos["task_definition"] for t, tarefa in _tarefas(nomes).items()}
    assert familias == {
        "extrair": "familia-extracao",
        "medir_qualidade": "familia-qualidade",
        "transformar_no_dbt": "familia-dbt",
        "gravar_estado": "familia-estado",
    }


def test_so_a_extracao_usa_o_security_group_que_a_replica_aceita(nomes):
    assert {t: _rede(tarefa) for t, tarefa in _tarefas(nomes).items()} == {
        "extrair": ["sg-extracao"],
        "medir_qualidade": ["sg-tarefas"],
        "transformar_no_dbt": ["sg-tarefas"],
        "gravar_estado": ["sg-tarefas"],
    }


@pytest.mark.parametrize("tarefa", ["extrair", "medir_qualidade", "gravar_estado"])
def test_a_data_entra_por_parametro(nomes, tarefa):
    assert _comando(_tarefas(nomes)[tarefa]) == ["--data", "{{ params.data }}"]


def test_na_homologacao_o_dbt_constroi_a_source1_com_os_testes_unitarios(nomes):
    assert _comando(_tarefas(nomes)["transformar_no_dbt"]) == [
        "build", "--select", "tag:source1", "--vars", '{"data_processamento": "{{ params.data }}"}',
    ]  # fmt: skip


@pytest.mark.parametrize("cluster", ["prod-airflow", "outro-airflow"])
def test_fora_da_homologacao_o_dbt_exclui_os_testes_unitarios(monkeypatch, cluster):
    dbt = _tarefas(_carregar(monkeypatch, ECS_CLUSTER=cluster))["transformar_no_dbt"]
    assert _comando(dbt)[-2:] == ["--exclude-resource-type", "unit_test"]


def test_o_disparo_e_manual_uma_execucao_por_vez_e_sem_nova_tentativa(nomes):
    argumentos = nomes["dag"].argumentos
    assert (argumentos["schedule"], argumentos["max_active_runs"], argumentos["default_args"]["retries"]) == (
        None,
        1,
        0,
    )


def test_a_data_e_o_unico_parametro_obrigatorio_e_no_formato_de_data(nomes):
    # O formato é o que protege o JSON do `--vars`, e sem padrão o disparo sem data é recusado.
    posicionais, nomeados = nomes["dag"].argumentos["params"]["data"]
    assert list(nomes["dag"].argumentos["params"]) == ["data"]
    assert (posicionais, nomeados["type"], nomeados["format"]) == ((), "string", "date")


def test_o_comando_troca_o_do_container_tarefa(nomes):
    conteineres = {
        t: tarefa.argumentos["overrides"]["containerOverrides"][0]["name"] for t, tarefa in _tarefas(nomes).items()
    }
    assert conteineres == dict.fromkeys(["extrair", "medir_qualidade", "transformar_no_dbt", "gravar_estado"], "tarefa")


@pytest.mark.parametrize("variavel", ["ECS_SUBNETS", "ECS_SECURITY_GROUPS", "ECS_SECURITY_GROUPS_EXTRACAO"])
def test_variavel_de_rede_vazia_impede_a_dag_de_carregar(monkeypatch, variavel):
    with pytest.raises(ValueError, match=f"Variável vazia: {variavel}"):
        _carregar(monkeypatch, **{variavel: ""})


def test_a_falha_escreve_dag_tarefa_e_data_sem_o_texto_do_erro(nomes, caplog):
    contexto = {
        "ti": SimpleNamespace(dag_id="fluxo_source1_diario", task_id="extrair"),
        "params": {"data": "2026-05-31"},
        "exception": RuntimeError(CANARIOS[0]),
    }
    with caplog.at_level(logging.DEBUG):
        nomes["dag"].argumentos["default_args"]["on_failure_callback"](contexto)
    assert [(r.levelname, r.getMessage()) for r in caplog.records] == [
        ("ERROR", "evento=tarefa_falhou dag=fluxo_source1_diario tarefa=extrair data=2026-05-31 source=source1")
    ]
    assert achar_dado_pessoal(caplog.text) == []


def test_o_arquivo_so_importa_a_biblioteca_padrao_e_o_airflow():
    # Um módulo comum entre DAGs quebraria a regra de cada arquivo ser autocontido.
    nos = list(ast.walk(ast.parse(CAMINHO.read_text(encoding="utf-8"))))
    modulos = [n.module for n in nos if isinstance(n, ast.ImportFrom)]
    modulos += [apelido.name for n in nos if isinstance(n, ast.Import) for apelido in n.names]
    raizes = {modulo.split(".")[0] for modulo in modulos}
    assert raizes - set(sys.stdlib_module_names) == {"airflow"}

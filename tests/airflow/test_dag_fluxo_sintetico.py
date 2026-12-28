"""Testes da DAG do fluxo diário sintético: leitura estática do arquivo, sem Airflow instalado nem AWS.

A ordem das tarefas, o porteiro, os parâmetros e o `max_active_runs` são a regra da DAG; o resto é configuração.
"""

import ast
from pathlib import Path

import pytest

CAMINHO = Path(__file__).resolve().parents[2] / "airflow" / "dags" / "fluxo_sintetico.py"


@pytest.fixture(scope="module")
def arvore() -> ast.Module:
    return ast.parse(CAMINHO.read_text(encoding="utf-8"))


def _cadeia(no: ast.expr) -> list[str]:
    """Achata `a >> b >> c` na lista de nomes, da esquerda para a direita."""
    if isinstance(no, ast.BinOp) and isinstance(no.op, ast.RShift):
        return _cadeia(no.left) + _cadeia(no.right)
    assert isinstance(no, ast.Name)
    return [no.id]


def _cadeias(arvore: ast.Module) -> list[list[str]]:
    return [_cadeia(n.value) for n in ast.walk(arvore) if isinstance(n, ast.Expr) and isinstance(n.value, ast.BinOp)]


def test_o_porteiro_fica_entre_a_extracao_e_a_qualidade_que_roda_antes_do_dbt(arvore):
    assert _cadeias(arvore) == [["extracao", "porteiro", "qualidade", "dbt"]]


def _argumentos_do_dag(arvore: ast.Module) -> dict[str, ast.expr]:
    chamada = next(n for n in ast.walk(arvore) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "DAG")
    return {k.arg: k.value for k in chamada.keywords if k.arg}


def test_so_uma_execucao_por_vez_por_causa_do_mapa_sem_lock(arvore):
    assert ast.literal_eval(_argumentos_do_dag(arvore)["max_active_runs"]) == 1


def test_nenhuma_tarefa_tenta_de_novo(arvore):
    assert ast.literal_eval(_argumentos_do_dag(arvore)["default_args"]) == {"retries": 0}


def test_cada_tarefa_usa_uma_familia_que_o_airflow_conhece(arvore):
    familias = {
        n.args[1].value
        for n in ast.walk(arvore)
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_tarefa" and isinstance(n.args[1], ast.Constant)
    }
    assert familias == {"ECS_TAREFA_EXTRACAO", "ECS_TAREFA_QUALIDADE", "ECS_TAREFA_DBT"}


def test_a_data_entra_por_parametro_e_nao_pelo_relogio(arvore):
    texto = CAMINHO.read_text(encoding="utf-8")
    assert "{{ params.data }}" in texto and "{{ ds }}" not in texto and "now(" not in texto


def _chamada(arvore: ast.Module, nome: str) -> ast.Call:
    return next(n for n in ast.walk(arvore) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == nome)


def _parametros(arvore: ast.Module) -> dict[str, ast.Call]:
    dicionario = _argumentos_do_dag(arvore)["params"]
    assert isinstance(dicionario, ast.Dict)
    return {k.value: v for k, v in zip(dicionario.keys, dicionario.values) if isinstance(k, ast.Constant)}


def test_semente_e_somente_extracao_sao_parametros_com_padrao_e_tipo(arvore):
    parametros = _parametros(arvore)
    assert set(parametros) == {"data", "semente", "somente_extracao"}
    semente, somente = parametros["semente"], parametros["somente_extracao"]
    assert ast.literal_eval(semente.args[0]) == 7
    assert {k.arg: ast.literal_eval(k.value) for k in semente.keywords}["type"] == "integer"
    assert ast.literal_eval(somente.args[0]) is False
    assert {k.arg: ast.literal_eval(k.value) for k in somente.keywords}["type"] == "boolean"


def test_a_extracao_recebe_a_semente_do_parametro(arvore):
    extracao = next(
        n
        for n in ast.walk(arvore)
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_tarefa" and n.args[0].value == "extrair"
    )
    assert ast.literal_eval(extracao.args[2]) == ["--data", "{{ params.data }}", "--semente", "{{ params.semente }}"]


def test_o_dbt_constroi_so_os_modelos_do_sintetico(arvore):
    dbt = next(
        n
        for n in ast.walk(arvore)
        if isinstance(n, ast.Call)
        and getattr(n.func, "id", "") == "_tarefa"
        and n.args[0].value == "transformar_no_dbt"
    )
    assert ast.literal_eval(dbt.args[2]) == [
        "build", "--select", "tag:sintetico", "--vars", '{"data_processamento": "{{ params.data }}"}',
    ]  # fmt: skip


def test_o_porteiro_vem_do_provedor_standard_e_pula_o_resto_pelo_padrao(arvore):
    importacoes = [n for n in ast.walk(arvore) if isinstance(n, ast.ImportFrom)]
    assert any(
        n.module == "airflow.providers.standard.operators.python"
        and [a.name for a in n.names] == ["ShortCircuitOperator"]
        for n in importacoes
    )
    # O padrão do Airflow pula todas as tarefas abaixo, sem olhar a regra de disparo.
    assert "ignore_downstream_trigger_rules" not in {k.arg for k in _chamada(arvore, "ShortCircuitOperator").keywords}


def test_o_porteiro_decide_pelo_parametro_somente_extracao():
    texto = CAMINHO.read_text(encoding="utf-8")
    assert 'return not params["somente_extracao"]' in texto

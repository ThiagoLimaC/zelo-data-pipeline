"""Testes da DAG do fluxo sintético: leitura estática do arquivo, sem Airflow instalado nem AWS.

A ordem das tarefas e o `max_active_runs` são o que a DAG tem de regra; o resto é configuração.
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


def test_a_qualidade_roda_antes_do_dbt_e_o_hmac_sai_antes_da_copia(arvore):
    assert _cadeias(arvore) == [["extracao", "qualidade", "dbt", "elimina_hmac", "mes_fechado"]]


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
    assert familias == {
        "ECS_TAREFA_EXTRACAO",
        "ECS_TAREFA_QUALIDADE",
        "ECS_TAREFA_DBT",
        "ECS_TAREFA_ELIMINA_HMAC",
        "ECS_TAREFA_MES_FECHADO",
    }


def test_a_data_entra_por_parametro_e_nao_pelo_relogio(arvore):
    texto = CAMINHO.read_text(encoding="utf-8")
    assert "{{ params.data }}" in texto and "{{ ds }}" not in texto and "now(" not in texto

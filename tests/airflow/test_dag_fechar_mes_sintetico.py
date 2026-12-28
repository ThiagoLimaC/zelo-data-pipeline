"""Testes da DAG de fechamento do mês: leitura estática do arquivo, sem Airflow instalado nem AWS.

A ordem das fases, o descarte em falha e a execução de um dia por vez são o que a DAG tem de regra.
"""

import ast
from pathlib import Path

import pytest

CAMINHO = Path(__file__).resolve().parents[2] / "airflow" / "dags" / "fechar_mes_sintetico.py"
FABRICAS = ("_tarefa", "_tarefa_mapeada")


@pytest.fixture(scope="module")
def arvore() -> ast.Module:
    return ast.parse(CAMINHO.read_text(encoding="utf-8"))


def _nomes(no: ast.expr) -> list[str]:
    """Achata `a >> [b, c] >> d` em nomes; a lista vira um item entre colchetes."""
    if isinstance(no, ast.BinOp) and isinstance(no.op, ast.RShift):
        return _nomes(no.left) + _nomes(no.right)
    if isinstance(no, ast.List):
        return ["[" + ",".join(e.id for e in no.elts if isinstance(e, ast.Name)) + "]"]
    assert isinstance(no, ast.Name)
    return [no.id]


def _cadeias(arvore: ast.Module) -> list[list[str]]:
    return [_nomes(n.value) for n in ast.walk(arvore) if isinstance(n, ast.Expr) and isinstance(n.value, ast.BinOp)]


def _chamadas(arvore: ast.Module, *nomes: str) -> list[ast.Call]:
    achadas = [n for n in ast.walk(arvore) if isinstance(n, ast.Call) and getattr(n.func, "id", "") in nomes]
    return sorted(achadas, key=lambda c: c.lineno)


def _tarefa_por_id(arvore: ast.Module, task_id: str) -> ast.Call:
    achadas = [c for c in _chamadas(arvore, *FABRICAS) if ast.literal_eval(c.args[0]) == task_id]
    assert len(achadas) == 1
    return achadas[0]


def _trigger_rule(chamada: ast.Call) -> str | None:
    return next((ast.literal_eval(k.value) for k in chamada.keywords if k.arg == "trigger_rule"), None)


def test_ordem_eliminar_copiar_reexecutar_eliminar_comparar_e_descartar_em_falha(arvore):
    assert _cadeias(arvore) == [
        ["eliminar_antes", "copiar", "qualidade", "dbt", "eliminar_depois", "comparar"],
        ["[copiar,qualidade,dbt,eliminar_depois,comparar]", "descartar"],
        ["[comparar,descartar]", "concluido"],
    ]


def test_as_tarefas_do_airflow_tem_os_nomes_do_fechamento(arvore):
    ids = [ast.literal_eval(c.args[0]) for c in _chamadas(arvore, *FABRICAS)]
    assert ids == [
        "eliminar_hmac",
        "copiar_mes",
        "medir_qualidade",
        "transformar_no_dbt",
        "eliminar_hmac_de_novo",
        "comparar_e_travar",
        "descartar_copia",
    ]


def test_a_folha_unica_usa_a_regra_padrao_para_o_run_falhar_se_a_comparacao_falhou(arvore):
    """Sem folha com `all_success`, o descarte bem-sucedido deixaria o run em `success` depois de uma falha."""
    folha = next(f for f in ast.walk(arvore) if isinstance(f, ast.FunctionDef) and f.name == "fechamento_concluido")
    assert "trigger_rule" not in ast.unparse(folha)


def test_descartar_roda_so_quando_algum_passo_falha(arvore):
    assert _trigger_rule(_tarefa_por_id(arvore, "descartar_copia")) == "one_failed"


def test_comparar_e_travar_so_roda_se_tudo_antes_passou(arvore):
    assert _trigger_rule(_tarefa_por_id(arvore, "comparar_e_travar")) is None


def test_mes_sem_dia_com_particao_nao_pula_a_comparacao(arvore):
    assert _trigger_rule(_tarefa_por_id(arvore, "eliminar_hmac_de_novo")) == "none_failed"


def _argumentos_do_dag(arvore: ast.Module) -> dict[str, ast.expr]:
    return {k.arg: k.value for k in _chamadas(arvore, "DAG")[0].keywords if k.arg}


def test_so_uma_execucao_por_vez_por_causa_do_mapa_sem_lock(arvore):
    assert ast.literal_eval(_argumentos_do_dag(arvore)["max_active_runs"]) == 1


def test_nenhuma_tarefa_tenta_de_novo(arvore):
    assert ast.literal_eval(_argumentos_do_dag(arvore)["default_args"]) == {"retries": 0}


def test_os_dias_vem_da_fase_copiar_e_a_reexecucao_e_uma_tarefa_por_dia(arvore):
    mapeadas = {ast.literal_eval(c.args[0]) for c in _chamadas(arvore, "_tarefa_mapeada")}
    assert mapeadas == {"medir_qualidade", "transformar_no_dbt"}
    assert "copiar.output" in CAMINHO.read_text(encoding="utf-8")


def test_a_reexecucao_do_dbt_constroi_so_os_modelos_do_sintetico(arvore):
    funcao = next(f for f in ast.walk(arvore) if isinstance(f, ast.FunctionDef) and f.name == "sobrescritas_do_dbt")
    comando = next(n for n in ast.walk(funcao) if isinstance(n, ast.List))
    assert [ast.literal_eval(e) for e in comando.elts[:4]] == ["build", "--select", "tag:sintetico", "--vars"]


def test_a_reexecucao_roda_um_dia_por_vez(arvore):
    assert "max_active_tis_per_dag=1" in CAMINHO.read_text(encoding="utf-8")


def test_cada_tarefa_usa_uma_familia_que_o_airflow_conhece(arvore):
    familias = {ast.literal_eval(c.args[1]) for c in _chamadas(arvore, *FABRICAS)}
    assert familias == {"ECS_TAREFA_ELIMINA_HMAC", "ECS_TAREFA_MES_FECHADO", "ECS_TAREFA_QUALIDADE", "ECS_TAREFA_DBT"}


def test_cada_fase_da_tarefa_do_mes_fechado_e_disparada(arvore):
    texto = CAMINHO.read_text(encoding="utf-8")
    assert all(f'"{fase}"' in texto for fase in ("copiar", "comparar", "descartar"))


def test_a_comparacao_recebe_a_saida_da_copia_pelo_xcom(arvore):
    assert "xcom_pull(task_ids='copiar_mes')" in CAMINHO.read_text(encoding="utf-8")


def test_a_data_entra_por_parametro_e_nao_pelo_relogio(arvore):
    texto = CAMINHO.read_text(encoding="utf-8")
    assert "{{ params.data }}" in texto and "{{ ds }}" not in texto and "now(" not in texto

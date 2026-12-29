"""DAG do fechamento do mês sintético: copia, reexecuta o mês na tabela viva, compara e só então trava.

A ordem é obrigatória (ADR 0011): eliminar o HMAC da quarentena, copiar o mês sem trava (a fase `copiar` mede e
imprime a soma de hash e os dias com partição), reexecutar cada dia pelo mesmo caminho do dia a dia (Soda e depois
dbt), eliminar o HMAC de novo, e só então comparar. A fase `comparar` trava e grava o `metadados.json` se a
reexecução reproduziu a cópia; se não, apaga a cópia e falha. `descartar_copia` roda quando qualquer passo falha e
só apaga cópia que nunca foi travada: recusa mês publicado ou objeto com retenção. `fechamento_concluido` é a única
folha: o Airflow dá o estado do run pelas folhas, e sem ela o descarte bem-sucedido deixaria o run em `success`
mesmo com a comparação falhando.

Os dias vêm da própria fase `copiar` (XCom da última linha do log) e rodam um de cada vez, porque o dbt e o Soda
gravam na mesma tabela viva. `eliminar_hmac_de_novo` roda mesmo se o mapeamento ficar vazio (mês sem partição),
para o fechamento não passar calado sem comparar. `max_active_runs=1`: o mapa de identificadores no S3 não tem
lock. A data é o parâmetro `data` e o mês dela é o do fechamento. Nenhuma tarefa tenta de novo (regra 13).
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any

from airflow.providers.amazon.aws.operators.ecs import EcsRunTaskOperator
from airflow.sdk import DAG, Param, task


def _lista(nome: str) -> list[str]:
    itens = [i for i in os.environ[nome].split(",") if i]
    if not itens:
        raise ValueError(f"Variável vazia: {nome}")
    return itens


def _sobrescrita(comando: list[str]) -> dict[str, Any]:
    """Monta o `overrides` do ECS que troca o comando do contêiner `tarefa`."""
    return {"containerOverrides": [{"name": "tarefa", "command": comando}]}


def _argumentos(task_id: str, familia: str) -> dict[str, Any]:
    return {
        "task_id": task_id,
        "cluster": os.environ["ECS_CLUSTER"],
        "task_definition": os.environ[familia],
        "launch_type": "FARGATE",
        "network_configuration": {
            "awsvpcConfiguration": {
                "subnets": _lista("ECS_SUBNETS"),
                "securityGroups": _lista("ECS_SECURITY_GROUPS"),
                "assignPublicIp": "DISABLED",
            }
        },
        "awslogs_group": os.environ["ECS_LOG_GROUP"],
        "awslogs_stream_prefix": "ecs/tarefa",
        "reattach": True,
    }


def _tarefa(task_id: str, familia: str, comando: list[str], **extra: Any) -> EcsRunTaskOperator:
    """Cria a tarefa do ECS que roda `comando` na task definition da família que a variável nomeia."""
    return EcsRunTaskOperator(**_argumentos(task_id, familia), overrides=_sobrescrita(comando), **extra)


def _tarefa_mapeada(task_id: str, familia: str, sobrescritas: Any) -> Any:
    """Cria uma tarefa do ECS por item de `sobrescritas` (mapeamento dinâmico), uma por vez.

    `max_active_tis_per_dag=1` serializa os dias: o dbt e o Soda gravam na mesma tabela viva.
    """
    return EcsRunTaskOperator.partial(**_argumentos(task_id, familia), max_active_tis_per_dag=1).expand(
        overrides=sobrescritas
    )


@task
def sobrescritas_da_qualidade(saida_da_copia: str) -> list[dict[str, Any]]:
    """Um comando do Soda por dia com partição, lido da saída da fase `copiar`."""
    return [_sobrescrita(["--data", dia]) for dia in json.loads(saida_da_copia)["dias"]]


@task
def sobrescritas_do_dbt(saida_da_copia: str) -> list[dict[str, Any]]:
    """Um comando do dbt por dia com partição, lido da saída da fase `copiar`."""
    return [
        _sobrescrita(["build", "--select", "tag:sintetico", "--vars", json.dumps({"data_processamento": dia})])
        for dia in json.loads(saida_da_copia)["dias"]
    ]


@task
def fechamento_concluido() -> None:
    """Folha da DAG: só roda se a comparação passou, para uma falha no meio nunca terminar o run em sucesso."""


with DAG(
    dag_id="fechar_mes_sintetico",
    schedule=None,
    start_date=datetime(2026, 11, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 0},
    tags=["t6", "sintetico"],
    params={"data": Param(type="string", format="date", description="Último dia do mês a fechar, AAAA-MM-DD")},
) as dag:
    data = ["--data", "{{ params.data }}"]
    eliminar_antes = _tarefa("eliminar_hmac", "ECS_TAREFA_ELIMINA_HMAC", data)
    copiar = _tarefa("copiar_mes", "ECS_TAREFA_MES_FECHADO", ["--fase", "copiar", *data])
    qualidade = _tarefa_mapeada("medir_qualidade", "ECS_TAREFA_QUALIDADE", sobrescritas_da_qualidade(copiar.output))
    dbt = _tarefa_mapeada("transformar_no_dbt", "ECS_TAREFA_DBT", sobrescritas_do_dbt(copiar.output))
    eliminar_depois = _tarefa("eliminar_hmac_de_novo", "ECS_TAREFA_ELIMINA_HMAC", data, trigger_rule="none_failed")
    comparar = _tarefa(
        "comparar_e_travar",
        "ECS_TAREFA_MES_FECHADO",
        ["--fase", "comparar", *data, "--copia", "{{ ti.xcom_pull(task_ids='copiar_mes') }}"],
    )
    descartar = _tarefa(
        "descartar_copia", "ECS_TAREFA_MES_FECHADO", ["--fase", "descartar", *data], trigger_rule="one_failed"
    )

    eliminar_antes >> copiar >> qualidade >> dbt >> eliminar_depois >> comparar
    [copiar, qualidade, dbt, eliminar_depois, comparar] >> descartar
    concluido = fechamento_concluido()
    [comparar, descartar] >> concluido

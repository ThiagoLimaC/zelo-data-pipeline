"""DAG diária da source 1: extração, qualidade, dbt e estado da source.

O Soda roda antes do dbt, porque o `int` tira da publicação o que a quarentena rejeitou. O estado é gravado por
tarefa própria, depois da qualidade e com `trigger_rule="all_done"`: a falha da extração ou da qualidade também
precisa aparecer no estado. Ela lê as medições, e o dbt segue dependendo da qualidade, então a falha continua
marcando a execução.

O disparo é manual e a data é o parâmetro `data` (AAAA-MM-DD): a DAG não semeia a réplica. `max_active_runs=1`: o
mapa de identificadores no S3 não tem lock. Nenhuma tarefa tenta de novo (regra 13). A falha de uma tarefa escreve
uma linha de erro padronizada no log dela, sem o texto do erro. O arquivo é autocontido, sem módulo comum entre DAGs.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime
from typing import Any

from airflow.providers.amazon.aws.operators.ecs import EcsRunTaskOperator
from airflow.sdk import DAG, Param

log = logging.getLogger(__name__)


def _lista(nome: str) -> list[str]:
    itens = [i for i in os.environ[nome].split(",") if i]
    if not itens:
        raise ValueError(f"Variável vazia: {nome}")
    return itens


def _tarefa(
    task_id: str, familia: str, comando: list[str], rede: str = "ECS_SECURITY_GROUPS", **extra: Any
) -> EcsRunTaskOperator:
    """Cria a tarefa do ECS da família que a variável nomeia, no security group da variável `rede`."""
    return EcsRunTaskOperator(
        task_id=task_id,
        cluster=os.environ["ECS_CLUSTER"],
        task_definition=os.environ[familia],
        launch_type="FARGATE",
        overrides={"containerOverrides": [{"name": "tarefa", "command": comando}]},
        network_configuration={
            "awsvpcConfiguration": {
                "subnets": _lista("ECS_SUBNETS"),
                "securityGroups": _lista(rede),
                "assignPublicIp": "DISABLED",
            }
        },
        awslogs_group=os.environ["ECS_LOG_GROUP"],
        awslogs_stream_prefix="ecs/tarefa",
        reattach=True,
        **extra,
    )


def _registrar_falha(context: dict[str, Any]) -> None:
    """Escreve a linha de erro da tarefa que falhou. O texto do erro fica de fora, porque pode trazer dado."""
    tarefa = context["ti"]
    log.error(
        "evento=tarefa_falhou dag=%s tarefa=%s data=%s source=source1",
        tarefa.dag_id,
        tarefa.task_id,
        context["params"]["data"],
    )


with DAG(
    dag_id="fluxo_source1_diario",
    schedule=None,
    start_date=datetime(2026, 11, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 0, "on_failure_callback": _registrar_falha},
    tags=["t5", "source1"],
    params={"data": Param(type="string", format="date", description="Data de processamento, AAAA-MM-DD")},
) as dag:
    data = ["--data", "{{ params.data }}"]
    comando_dbt = ["build", "--select", "tag:source1", "--vars", '{"data_processamento": "{{ params.data }}"}']
    # Os testes unitários criam objetos de prova no warehouse. Só a homologação os roda: fora dela, inclusive num
    # ambiente de nome desconhecido, ficam de fora.
    if os.environ["ECS_CLUSTER"] != "homologacao-airflow":
        comando_dbt += ["--exclude-resource-type", "unit_test"]

    # A réplica só aceita o security group da extração.
    extracao = _tarefa("extrair", "ECS_TAREFA_EXTRACAO_SOURCE1", data, rede="ECS_SECURITY_GROUPS_EXTRACAO")
    qualidade = _tarefa("medir_qualidade", "ECS_TAREFA_QUALIDADE_SOURCE1", data)
    dbt = _tarefa("transformar_no_dbt", "ECS_TAREFA_DBT", comando_dbt)
    estado = _tarefa("gravar_estado", "ECS_TAREFA_ESTADO_SOURCES", data, trigger_rule="all_done")

    extracao >> qualidade >> dbt
    qualidade >> estado

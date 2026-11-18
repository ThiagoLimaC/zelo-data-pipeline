"""DAG de teste da T9: o Airflow dispara a tarefa de teste no ECS Fargate.

A data de processamento é o parâmetro obrigatório `data` (AAAA-MM-DD), e entra por
{{ params.data }}: no Airflow 3 uma execução manual pode ficar sem `logical_date`, e
sem ela {{ ds }} não existe. A chave do Snowflake chega à tarefa pelo
bloco `secrets` da definição da tarefa no ECS (nunca por variável do DAG).
Os nomes do cluster, da definição, das sub-redes, do grupo de segurança e do grupo de
log vêm de variáveis de ambiente do serviço do Airflow, definidas no PR B
(infraestrutura). Sem elas a DAG falha ao carregar, em vez de apontar para produção.
"""

from __future__ import annotations

import os
from datetime import datetime

from airflow.providers.amazon.aws.operators.ecs import EcsRunTaskOperator
from airflow.sdk import DAG, Param


def _lista(nome: str) -> list[str]:
    itens = [i for i in os.environ[nome].split(",") if i]
    if not itens:
        raise ValueError(f"Variável vazia: {nome}")
    return itens


with DAG(
    dag_id="teste_snowflake",
    schedule=None,
    start_date=datetime(2026, 11, 1),
    catchup=False,
    tags=["t9", "teste"],
    params={"data": Param(type="string", format="date", description="Data de processamento, AAAA-MM-DD")},
) as dag:
    EcsRunTaskOperator(
        task_id="conectar_ao_snowflake",
        cluster=os.environ["ECS_CLUSTER"],
        task_definition=os.environ["ECS_TAREFA_TESTE"],
        launch_type="FARGATE",
        overrides={
            "containerOverrides": [
                {
                    "name": "tarefa",
                    "command": ["--data", "{{ params.data }}"],
                }
            ]
        },
        network_configuration={
            "awsvpcConfiguration": {
                "subnets": _lista("ECS_SUBNETS"),
                "securityGroups": _lista("ECS_SECURITY_GROUPS"),
                "assignPublicIp": "DISABLED",
            }
        },
        awslogs_group=os.environ["ECS_LOG_GROUP"],
        awslogs_stream_prefix="ecs/tarefa",
        reattach=True,
    )

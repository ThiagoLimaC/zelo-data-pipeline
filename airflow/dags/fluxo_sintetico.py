"""DAG do fluxo sintético da T5: extração, qualidade, dbt, eliminação do HMAC e mês fechado.

A ordem é obrigatória: o Soda roda antes do dbt, porque o `int` tira da publicação o que a
quarentena rejeitou (`NOT EXISTS` nas visões de chave); sem a qualidade antes, o dado ruim é
publicado sem erro. O HMAC sai da quarentena antes da cópia (security design, seção 4.4), e o mês
fechado só passa se a contagem por arquivo e a retenção de cada objeto conferem.

`max_active_runs=1`: o mapa de identificadores no S3 não tem lock, então duas execuções ao mesmo
tempo corromperiam o mapa. A data é o parâmetro `data` (AAAA-MM-DD, e o mês dela é o do fechamento),
e entra por {{ params.data }}. Nenhuma tarefa tenta de novo: o retry só vale em operação idempotente
(regra 13), e cada tarefa já cuida da própria idempotência. As chaves chegam pelo bloco `secrets`
das task definitions (nunca por variável da DAG), e os nomes das famílias, da rede e do log vêm
de variáveis de ambiente do serviço do Airflow.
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


def _tarefa(task_id: str, familia: str, comando: list[str]) -> EcsRunTaskOperator:
    """Cria a tarefa do ECS que roda `comando` na task definition da família que a variável nomeia."""
    return EcsRunTaskOperator(
        task_id=task_id,
        cluster=os.environ["ECS_CLUSTER"],
        task_definition=os.environ[familia],
        launch_type="FARGATE",
        overrides={"containerOverrides": [{"name": "tarefa", "command": comando}]},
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


with DAG(
    dag_id="fluxo_sintetico",
    schedule=None,
    start_date=datetime(2026, 11, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 0},
    tags=["t5", "sintetico"],
    params={"data": Param(type="string", format="date", description="Data de processamento, AAAA-MM-DD")},
) as dag:
    data = ["--data", "{{ params.data }}"]
    extracao = _tarefa("extrair", "ECS_TAREFA_EXTRACAO", data)
    qualidade = _tarefa("medir_qualidade", "ECS_TAREFA_QUALIDADE", data)
    dbt = _tarefa(
        "transformar_no_dbt", "ECS_TAREFA_DBT", ["build", "--vars", '{"data_processamento": "{{ params.data }}"}']
    )
    elimina_hmac = _tarefa("eliminar_hmac", "ECS_TAREFA_ELIMINA_HMAC", data)
    mes_fechado = _tarefa("fechar_o_mes", "ECS_TAREFA_MES_FECHADO", data)

    extracao >> qualidade >> dbt >> elimina_hmac >> mes_fechado

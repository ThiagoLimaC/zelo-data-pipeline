#!/usr/bin/env bash
# Abre um túnel do ECS Exec (Session Manager) para a API server do Airflow e deixa
# a interface em http://localhost:8080. O Airflow não é exposto na rede, então o
# túnel é o único caminho. O desenvolvedor roda este roteiro com as credenciais da
# AWS; a IA nunca o executa.
#
# Requisitos: AWS CLI v2 e o plugin do Session Manager (`session-manager-plugin`).
#
# Uso: ops/airflow-ui.sh [prod|homologacao] [porta-local]
#   Sem ambiente, é prod. O cluster é <ambiente>-airflow.
# Variáveis opcionais: AIRFLOW_CLUSTER (padrão <ambiente>-airflow) e AIRFLOW_SERVICO
# (padrão airflow).
set -euo pipefail

export AWS_DEFAULT_REGION="us-east-2"

if (($# > 2)) || [[ ! "${1-prod}" =~ ^(prod|homologacao)$ ]]; then
  echo "Uso: ops/airflow-ui.sh [prod|homologacao] [porta-local]" >&2
  exit 2
fi
ambiente="${1-prod}"
cluster="${AIRFLOW_CLUSTER:-${ambiente}-airflow}"
servico="${AIRFLOW_SERVICO:-airflow}"
porta_local="${2:-8080}"
conteiner="api-server"
porta_remota=8080

tarefa_arn="$(aws ecs list-tasks --cluster "${cluster}" --service-name "${servico}" \
  --desired-status RUNNING --query 'taskArns[0]' --output text)"
if [[ -z "${tarefa_arn}" || "${tarefa_arn}" == "None" ]]; then
  echo "Nenhuma tarefa RUNNING no serviço ${servico} do cluster ${cluster}." >&2
  exit 1
fi
tarefa_id="${tarefa_arn##*/}"

runtime_id="$(aws ecs describe-tasks --cluster "${cluster}" --tasks "${tarefa_arn}" \
  --query "tasks[0].containers[?name=='${conteiner}'].runtimeId | [0]" --output text)"
if [[ -z "${runtime_id}" || "${runtime_id}" == "None" ]]; then
  echo "Contêiner ${conteiner} sem runtimeId: a tarefa ainda está subindo?" >&2
  exit 1
fi

echo "Túnel para ${conteiner} (tarefa ${tarefa_id}). Abra http://localhost:${porta_local}"
exec aws ssm start-session \
  --target "ecs:${cluster}_${tarefa_id}_${runtime_id}" \
  --document-name AWS-StartPortForwardingSession \
  --parameters "portNumber=${porta_remota},localPortNumber=${porta_local}"

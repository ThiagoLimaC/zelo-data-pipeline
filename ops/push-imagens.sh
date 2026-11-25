#!/usr/bin/env bash
# Constrói e envia ao ECR as imagens do Airflow e das tarefas. O `ops/ambiente.sh
# ligar` chama este roteiro entre as duas fases do apply da produção, porque
# `airflow_ligado=false` destrói os repositórios (e as imagens), e o serviço só
# sobe com as duas imagens já no ECR. Também roda sozinho, com o ECR já criado.
# O desenvolvedor roda este roteiro com as credenciais da AWS; a IA nunca o
# executa.
#
# Requisitos: AWS CLI v2, Docker com buildx, jq e terraform. Este roteiro não lê o
# `.env`: as credenciais da AWS vêm do perfil ou do ambiente. O `terraform init`
# de infra/envs/prod precisa ter rodado (o `ambiente.sh` já faz isso), porque as
# URLs dos repositórios saem do estado.
#
# Uso: ops/push-imagens.sh
set -euo pipefail

REGIAO="us-east-2"
export AWS_DEFAULT_REGION="${REGIAO}"

# Tem de bater com tag_imagem_airflow e tag_imagem_tarefas do módulo airflow, que
# a produção não sobrescreve. Os repositórios são IMMUTABLE, mas nascem vazios a
# cada `ligar`, então a mesma tag é enviada de novo.
TAG="v1"

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"

for ferramenta in aws docker jq terraform; do
  if ! command -v "${ferramenta}" >/dev/null 2>&1; then
    echo "Falta o comando ${ferramenta} no PATH." >&2
    exit 1
  fi
done

conta="$(aws sts get-caller-identity --query Account --output text)"
registro="${conta}.dkr.ecr.${REGIAO}.amazonaws.com"

# O output é null com airflow_ligado=false: aí não há repositório para receber.
saida="$(terraform -chdir=infra/envs/prod output -json airflow)"
url_airflow="$(jq -r '.repositorios.airflow // empty' <<<"${saida}")"
url_tarefas="$(jq -r '.repositorios.tarefas // empty' <<<"${saida}")"
if [[ -z "${url_airflow}" || -z "${url_tarefas}" ]]; then
  echo "Sem repositórios ECR no estado da produção: aplique com airflow_ligado=true antes." >&2
  exit 1
fi

# A senha vai por stdin, para não aparecer na lista de processos.
aws ecr get-login-password | docker login --username AWS --password-stdin "${registro}"

# Constrói e envia uma imagem. Os argumentos são a URL do repositório, o
# Dockerfile e o contexto de build.
# - O contexto do Airflow é a pasta dele (airflow/dags/). O das tarefas é a raiz do
#   repositório, porque a imagem copia src/, contracts/, tasks/ e o uv.lock.
# - O Fargate das task definitions é X86_64, então a imagem é amd64 mesmo em
#   máquina ARM.
# - `--provenance=false` evita o índice OCI com atestado que o buildx anexa, para
#   o ECR guardar um manifesto único.
enviar() {
  local url="$1" dockerfile="$2" contexto="$3"
  local repositorio="${url#*/}"

  # Tag imutável: reenviar a mesma tag no mesmo repositório falha, então o roteiro
  # pode rodar de novo sem desfazer nada.
  # Só ImageNotFoundException significa "ausente"; credencial expirada ou rede
  # abortam, em vez de seguir para um build que falharia no push.
  local erro
  if erro="$(aws ecr describe-images --repository-name "${repositorio}" \
    --image-ids "imageTag=${TAG}" 2>&1 >/dev/null)"; then
    echo "${repositorio}:${TAG} já está no ECR, pulando."
    return
  elif [[ "${erro}" != *"ImageNotFoundException"* ]]; then
    echo "Falha ao conferir ${repositorio}:${TAG}: ${erro}" >&2
    exit 1
  fi

  docker build --platform linux/amd64 --provenance=false \
    -t "${url}:${TAG}" -f "${dockerfile}" "${contexto}"
  docker push "${url}:${TAG}"
}

enviar "${url_airflow}" airflow/Dockerfile airflow
enviar "${url_tarefas}" tasks/Dockerfile .

echo "Pronto: imagens ${TAG} no ECR."

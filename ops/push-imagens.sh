#!/usr/bin/env bash
# Constrói as imagens do Airflow e das tarefas e as envia ao ECR dos ambientes, com
# o hash curto do commit atual como tag. Sem argumento, constrói cada imagem uma vez
# e a envia aos dois ambientes (prod e homologacao); com `prod` ou `homologacao`,
# envia só a esse. O que já está no ECR com a tag é pulado, e o build só roda se
# alguma imagem faltar. O ECR é persistente (o `ops/ambiente.sh desligar` não o
# toca). Este roteiro é contingência: a CI é a dona das imagens (deploy-homolog.yml e
# deploy-prod.yml) e o Terraform escolhe a mais recente por digest, então ele só serve
# quando a CI está fora do ar. O desenvolvedor roda este roteiro com as credenciais da
# AWS; a IA nunca o executa.
#
# Requisitos: AWS CLI v2, Docker com buildx, git, jq e terraform. Este roteiro não lê o
# `.env`: as credenciais da AWS vêm do perfil ou do ambiente. O `terraform init`
# de terraform/envs/<ambiente> precisa ter rodado, porque as URLs dos repositórios
# saem do estado, e o ECR precisa existir (o `ops/ambiente.sh desligar` o cria).
#
# A árvore git tem de estar limpa: a tag é o hash do commit, e uma imagem construída
# com mudança não commitada teria uma tag que não a descreve.
#
# O `docker push` tem até 3 tentativas, com espera exponencial e jitter. Só ele
# repete, e depois de cada falha confere no ECR se a imagem chegou (a tag é imutável,
# então reenviar uma imagem que já chegou falharia sempre); o build e a conferência do
# ECR falham de vez. Ao fim, o resumo lista o que subiu, o que já
# estava e o que faltou; com falta, o roteiro sai com erro.
#
# Uso: ops/push-imagens.sh [prod|homologacao]
set -euo pipefail

REGIAO="us-east-2"
export AWS_DEFAULT_REGION="${REGIAO}"

TENTATIVAS_DO_PUSH=3
ESPERA_BASE_SEGUNDOS=5
ESPERA_TETO_SEGUNDOS=60

if (($# > 1)) || [[ ! "${1-todos}" =~ ^(todos|prod|homologacao)$ ]]; then
  echo "Uso: ops/push-imagens.sh [prod|homologacao]" >&2
  exit 2
fi
if (($# == 0)); then
  ambientes=(prod homologacao)
else
  ambientes=("$1")
fi

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"

for ferramenta in aws docker git jq terraform; do
  if ! command -v "${ferramenta}" >/dev/null 2>&1; then
    echo "Falta o comando ${ferramenta} no PATH." >&2
    exit 1
  fi
done

if [[ -n "$(git status --porcelain)" ]]; then
  echo "A árvore git tem mudanças não commitadas. Faça o commit (ou guarde-as) antes: a tag da imagem é o hash do commit." >&2
  exit 1
fi
tag="$(git rev-parse --short=12 HEAD)"
commit_completo="$(git rev-parse HEAD)"

conta="$(aws sts get-caller-identity --query Account --output text)"
registro="${conta}.dkr.ecr.${REGIAO}.amazonaws.com"

# URL de cada repositório, por ambiente e imagem. Os repositórios existem mesmo com o
# Airflow desligado: sem eles no estado, o ECR ainda não foi criado.
declare -A url_por_destino
for ambiente in "${ambientes[@]}"; do
  saida="$(terraform -chdir="terraform/envs/${ambiente}" output -json airflow)"
  url_airflow="$(jq -r '.repositorios.airflow // empty' <<<"${saida}")"
  url_tarefas="$(jq -r '.repositorios.tarefas // empty' <<<"${saida}")"
  if [[ -z "${url_airflow}" || -z "${url_tarefas}" ]]; then
    echo "Sem repositórios ECR no estado de ${ambiente}: rode ops/ambiente.sh desligar para criá-los." >&2
    exit 1
  fi
  url_por_destino["${ambiente}:airflow"]="${url_airflow}"
  url_por_destino["${ambiente}:tarefas"]="${url_tarefas}"
done

subiu=()
existia=()
faltou=()

# Devolve 0 se a tag já está no repositório (a URL é o argumento) e 1 se não está. Só
# ImageNotFoundException significa "ausente"; credencial expirada ou rede abortam, em
# vez de seguir para um build que falharia no push.
imagem_no_ecr() {
  local repositorio="${1#*/}" erro
  if erro="$(aws ecr describe-images --repository-name "${repositorio}" \
    --image-ids "imageTag=${tag}" 2>&1 >/dev/null)"; then
    return 0
  elif [[ "${erro}" == *"ImageNotFoundException"* ]]; then
    return 1
  fi
  echo "Falha ao conferir ${repositorio}:${tag}: ${erro}" >&2
  exit 1
}

# `docker push` com até TENTATIVAS_DO_PUSH tentativas. A espera dobra a cada falha e leva
# um jitter de 0 a metade dela, para tentativas simultâneas não baterem juntas no ECR,
# e o teto vale depois do jitter. O push pode falhar no cliente depois de o ECR gravar
# o manifesto, e a tag imutável recusaria o reenvio: por isso confere antes de repetir.
push_com_tentativas() {
  local referencia="$1" tentativa=1 espera
  while true; do
    if docker push "${referencia}"; then
      return 0
    fi
    if imagem_no_ecr "${referencia%:*}"; then
      echo "${referencia} chegou ao ECR apesar da falha do push."
      return 0
    fi
    if ((tentativa >= TENTATIVAS_DO_PUSH)); then
      return 1
    fi
    espera=$((ESPERA_BASE_SEGUNDOS * (1 << (tentativa - 1))))
    espera=$((espera + RANDOM % (espera / 2 + 1)))
    ((espera > ESPERA_TETO_SEGUNDOS)) && espera="${ESPERA_TETO_SEGUNDOS}"
    echo "Falha no push de ${referencia} (tentativa ${tentativa}/${TENTATIVAS_DO_PUSH}); nova tentativa em ${espera}s." >&2
    sleep "${espera}"
    tentativa=$((tentativa + 1))
  done
}

# Constrói uma imagem (uma vez) e a envia a cada ambiente que ainda não a tem. Os
# argumentos são o nome da imagem (airflow ou tarefas), o Dockerfile, o contexto de
# build; o que sobra vai ao `docker build` (build-args).
# - O contexto do Airflow é a pasta dele (airflow/dags/). O das tarefas é a raiz do
#   repositório, porque a imagem copia src/, contracts/, tasks/ e o uv.lock.
# - O Fargate das task definitions é X86_64, então a imagem é amd64 mesmo em
#   máquina ARM.
# - `--provenance=false` evita o índice OCI com atestado que o buildx anexa, para
#   o ECR guardar um manifesto único.
enviar() {
  local imagem="$1" dockerfile="$2" contexto="$3"
  shift 3
  local local_ref="zelo-${imagem}:${tag}"
  local ambiente url construida=0

  for ambiente in "${ambientes[@]}"; do
    url="${url_por_destino[${ambiente}:${imagem}]}"
    if imagem_no_ecr "${url}"; then
      echo "${url#*/}:${tag} já está no ECR, pulando."
      existia+=("${ambiente}/${imagem}")
      continue
    fi
    if ((!construida)); then
      docker build --platform linux/amd64 --provenance=false \
        "$@" -t "${local_ref}" -f "${dockerfile}" "${contexto}"
      construida=1
    fi
    docker tag "${local_ref}" "${url}:${tag}"
    if push_com_tentativas "${url}:${tag}"; then
      subiu+=("${ambiente}/${imagem}")
    else
      faltou+=("${ambiente}/${imagem}")
    fi
  done
}

# A senha vai por stdin, para não aparecer na lista de processos. Os dois ambientes
# usam o mesmo registro (mesma conta e região).
aws ecr get-login-password | docker login --username AWS --password-stdin "${registro}"

enviar airflow airflow/Dockerfile airflow
# O hash do commit vai à imagem das tarefas, para o metadados.json do mês fechado dizer qual código rodou.
enviar tarefas tasks/Dockerfile . --build-arg "COMMIT_DO_CODIGO=${commit_completo}"

echo
echo "== Resumo (tag ${tag}) =="
echo "Subiu: ${subiu[*]:-nada}"
echo "Já estava: ${existia[*]:-nada}"
echo "Faltou: ${faltou[*]:-nada}"
if ((${#faltou[@]} > 0)); then
  echo "Rode ops/push-imagens.sh de novo: ele pula o que já subiu e tenta só o que faltou." >&2
  exit 1
fi
echo "Pronto: as imagens ${tag} estão no ECR."

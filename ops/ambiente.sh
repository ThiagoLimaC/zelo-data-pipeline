#!/usr/bin/env bash
# Liga e desliga o ambiente pago, que cobra por hora, nos dois ambientes (prod e
# homologação): NAT, RDS de metadados do Airflow, Airflow e o serviço. O
# desenvolvedor roda este roteiro com as credenciais da AWS; a IA nunca o executa
# nem aplica Terraform.
#
# Uso: ops/ambiente.sh ligar|desligar [--sim]
#   --sim  pula a confirmação antes de cada apply (o plano é mostrado igual).
#
# ligar, em duas fases por ambiente, porque `airflow_ligado=false` destrói o ECR e
# o serviço só sobe com as imagens já enviadas:
#   1. prod com NAT e Airflow ligados e o serviço em 0 (NAT, ECR vazio, RDS novo,
#      cluster e papéis). O NAT sobe aqui porque o `validation` de
#      terraform/envs/prod/main.tf exige `nat_ligado` com `airflow_ligado`.
#   2. ops/push-imagens.sh prod envia as imagens.
#   3. prod com o serviço em 1.
#   4. homologação com NAT e Airflow ligados e o serviço em 0 (ela acha o NAT da
#      produção por tag, então vem depois), ops/push-imagens.sh homologacao e a
#      homologação com o serviço em 1.
# desligar faz o inverso: homologação sem NAT, sem Airflow e sem serviço (o ECR dela
# é esvaziado antes) e depois prod, no mesmo estado. O RDS é destruído sem snapshot
# (já é assim no módulo): o `ligar` seguinte o cria vazio.
#
# Os dois ambientes sobem e descem juntos de propósito: aplicar um ambiente sem os
# `-var` de ligado derrubaria o Airflow dele.
#
# Reexecutar `ligar` com tudo ligado é seguro, mas a fase 1 de cada ambiente derruba
# o serviço (de 1 para 0) até a fase 2 subir de novo: o plano mostra isso na
# confirmação.
#
# Precisa do `.env` na raiz, com TF_VAR_snowflake_conta (e as credenciais da AWS,
# se não vierem do perfil). Na primeira vez, os segredos dos dois ambientes já têm de
# ter valor (o Airflow lê airflow-banco-senha ao criar o RDS).
set -euo pipefail

REGIAO="us-east-2"

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"

uso() {
  echo "Uso: ops/ambiente.sh ligar|desligar [--sim]" >&2
  exit 2
}

(($# <= 2)) || uso
acao="${1:-}"
sim=0
case "${2:-}" in
  "") ;;
  --sim) sim=1 ;;
  *) uso ;;
esac
[[ "${acao}" == "ligar" || "${acao}" == "desligar" ]] || uso

# O .env entra por `source`, em tempo de execução: o valor nunca passa pela IA.
if [[ ! -f .env ]]; then
  echo "Falta o arquivo .env na raiz do repositório." >&2
  exit 1
fi
set -a
# shellcheck source=/dev/null
source .env
set +a
# Depois do source, para um .env com outra região não desviar os comandos: a
# região vale para todos, mesmo sem região padrão no perfil.
export AWS_DEFAULT_REGION="${REGIAO}"

# Só o `ligar` precisa da conta do Snowflake: o `validation` dos dois ambientes exige
# com airflow_ligado=true, e o `desligar` aplica com ele em false.
if [[ "${acao}" == "ligar" && -z "${TF_VAR_snowflake_conta:-}" ]]; then
  echo "Falta TF_VAR_snowflake_conta no .env." >&2
  exit 1
fi

for ferramenta in aws terraform jq; do
  if ! command -v "${ferramenta}" >/dev/null 2>&1; then
    echo "Falta o comando ${ferramenta} no PATH." >&2
    exit 1
  fi
done

# O bucket do estado vem da conta, como em ops/bootstrap-estado.sh.
conta="$(aws sts get-caller-identity --query Account --output text)"
bucket="zelo-tfstate-${conta}"

# O plano salvo vai para uma pasta temporária, apagada ao sair.
tmp="$(mktemp -d)"
trap 'rm -rf "${tmp}"' EXIT

# Gancho do `aplicar`: só o `desligar` o define. Zerado aqui para um valor
# herdado do ambiente do usuário não rodar nos applies do `ligar`.
ANTES_DO_APPLY=""

# Pergunta antes de aplicar. Sem terminal e sem --sim, a resposta vem vazia e o
# roteiro aborta, em vez de aplicar sem ninguém olhar.
confirmar() {
  local resposta=""
  if ((sim)); then
    return 0
  fi
  read -r -p "Aplicar? [s/N] " resposta || true
  [[ "${resposta}" == "s" || "${resposta}" == "S" ]]
}

# Esvazia os dois repositórios ECR de um ambiente (o argumento). O módulo airflow
# não usa force_delete, e o destroy de um repositório com imagem falha, então o
# `desligar` apaga as imagens antes (o `ligar` as reenvia). Repositório que não
# existe é ignorado; qualquer outro erro aborta.
esvaziar_ecr() {
  local ambiente="$1"
  local repositorio erro ids resultado
  for repositorio in "${ambiente}-airflow" "${ambiente}-tarefas"; do
    if ! erro="$(aws ecr describe-repositories --repository-names "${repositorio}" 2>&1 >/dev/null)"; then
      if [[ "${erro}" == *"RepositoryNotFoundException"* ]]; then
        continue
      fi
      echo "Falha ao conferir o repositório ${repositorio}: ${erro}" >&2
      exit 1
    fi
    ids="$(aws ecr list-images --repository-name "${repositorio}" --query 'imageIds' --output json)"
    if [[ "${ids}" != "[]" ]]; then
      # A API aceita até 100 ids por chamada; a política de ciclo de vida guarda
      # só dez imagens, então cabe numa chamada.
      resultado="$(aws ecr batch-delete-image --repository-name "${repositorio}" --image-ids "${ids}" --output json)"
      # A API devolve falhas no corpo da resposta, sem erro no código de saída.
      if [[ "$(jq '.failures | length' <<<"${resultado}")" != "0" ]]; then
        echo "Falha ao apagar imagens de ${repositorio}: ${resultado}" >&2
        exit 1
      fi
    fi
    # Confere de novo: o destroy só passa com o repositório vazio.
    if [[ "$(aws ecr list-images --repository-name "${repositorio}" --query 'imageIds' --output json)" != "[]" ]]; then
      echo "O repositório ${repositorio} ainda tem imagens." >&2
      exit 1
    fi
    echo "Repositório ${repositorio} vazio."
  done
}

# Roda init, plano e apply de um ambiente. O primeiro argumento é o ambiente
# (prod ou homologacao), e o resto são os -var. Se a variável ANTES_DO_APPLY nomear uma
# função, ela roda depois da confirmação e antes do apply, recebendo o ambiente.
aplicar() {
  local ambiente="$1"
  shift
  local dir="terraform/envs/${ambiente}"
  local plano="${tmp}/${ambiente}.tfplan"

  echo
  echo "== ${ambiente}: $* =="
  terraform -chdir="${dir}" init -input=false -reconfigure -backend-config="bucket=${bucket}"
  terraform -chdir="${dir}" plan -input=false -out="${plano}" "$@"

  if ! confirmar; then
    echo "Cancelado em ${ambiente}. O que já foi aplicado antes continua ligado." >&2
    exit 1
  fi
  if [[ -n "${ANTES_DO_APPLY:-}" ]]; then
    "${ANTES_DO_APPLY}" "${ambiente}"
  fi
  terraform -chdir="${dir}" apply -input=false "${plano}"
}

if [[ "${acao}" == "ligar" ]]; then
  # Fase 1 de cada ambiente: tudo menos o serviço. Fase 2: com as imagens no ECR, o
  # serviço sobe. A homologação vem depois de prod porque acha o NAT dele por tag.
  aplicar prod -var=nat_ligado=true -var=airflow_ligado=true -var=airflow_servico_ligado=false
  ops/push-imagens.sh prod
  aplicar prod -var=nat_ligado=true -var=airflow_ligado=true -var=airflow_servico_ligado=true
  aplicar homologacao -var=nat_ligado=true -var=airflow_ligado=true -var=airflow_servico_ligado=false
  ops/push-imagens.sh homologacao
  aplicar homologacao -var=nat_ligado=true -var=airflow_ligado=true -var=airflow_servico_ligado=true
  echo
  echo "Ambientes ligados. Lembre de rodar ops/ambiente.sh desligar ao terminar."
else
  ANTES_DO_APPLY=esvaziar_ecr aplicar homologacao -var=nat_ligado=false -var=airflow_ligado=false -var=airflow_servico_ligado=false
  ANTES_DO_APPLY=esvaziar_ecr aplicar prod -var=nat_ligado=false -var=airflow_ligado=false -var=airflow_servico_ligado=false
  echo
  echo "Ambientes desligados."
fi

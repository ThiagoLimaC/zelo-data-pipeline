#!/usr/bin/env bash
# Liga e desliga o ambiente pago, que cobra por hora, nos dois ambientes (prod e
# homologação): NAT, RDS de metadados do Airflow, Airflow e o serviço. É só o
# interruptor de custo: não constrói nem envia imagem. O desenvolvedor roda este
# roteiro com as credenciais da AWS; a IA nunca o executa nem aplica Terraform.
#
# Uso: ops/ambiente.sh ligar|desligar [--sim]
#   --sim  pula só a pergunta antes de cada apply (o plano e os textos saem iguais).
#
# ligar: um apply por ambiente, com NAT, Airflow e serviço ligados, na ordem prod e
# homologação (ela acha o NAT da produção por tag, então vem depois). O NAT sobe junto
# do Airflow porque o `validation` de terraform/envs/prod/main.tf exige `nat_ligado`
# com `airflow_ligado`. Antes de qualquer apply, um pré-voo confere nos dois ambientes
# que a imagem da tag (o hash curto do commit atual) já está nos dois repositórios ECR e
# que o segredo airflow-senha tem valor; sem isso o roteiro aborta e diz o passo que
# resolve. O ECR é persistente e não é tocado aqui: as imagens vêm de
# ops/push-imagens.sh, que é um passo manual até a automação de deploy da CI assumi-lo.
#
# desligar faz o inverso: homologação sem NAT, sem Airflow e sem serviço, e depois
# prod, no mesmo estado. O RDS é destruído sem snapshot (já é assim no módulo): o
# `ligar` seguinte o cria vazio. O ECR e as imagens ficam.
#
# Os dois ambientes sobem e descem juntos de propósito: aplicar um ambiente sem os
# `-var` de ligado derrubaria o Airflow dele. Reexecutar `ligar` com tudo ligado é
# seguro: com a mesma tag o plano não muda nada, e o resumo diz isso. Com outra tag, o plano
# substitui as task definitions e o serviço do Airflow, e o resumo conta isso como esperado.
#
# Precisa do `.env` na raiz, com TF_VAR_snowflake_conta (e as credenciais da AWS,
# se não vierem do perfil). Na primeira vez, os segredos dos dois ambientes já têm de
# ter valor (o Airflow lê airflow-banco-senha ao criar o RDS e airflow-senha ao subir).
set -Eeuo pipefail
umask 077

REGIAO="us-east-2"
AMBIENTES_DO_LIGAR=(prod homologacao)
AMBIENTES_DO_DESLIGAR=(homologacao prod)

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"

uso() {
  echo "Uso: ops/ambiente.sh ligar|desligar [--sim]" >&2
  exit 2
}

(($# >= 1 && $# <= 2)) || uso
acao="${1}"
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

for ferramenta in aws terraform jq git; do
  if ! command -v "${ferramenta}" >/dev/null 2>&1; then
    echo "Falta o comando ${ferramenta} no PATH." >&2
    exit 1
  fi
done

if [[ "${acao}" == "ligar" ]]; then
  ambientes=("${AMBIENTES_DO_LIGAR[@]}")
else
  ambientes=("${AMBIENTES_DO_DESLIGAR[@]}")
fi
total="${#ambientes[@]}"

# O bucket do estado vem da conta, como em ops/bootstrap-estado.sh.
conta="$(aws sts get-caller-identity --query Account --output text)"
bucket="zelo-tfstate-${conta}"

# O plano salvo vai para uma pasta temporária, apagada ao sair.
tmp="$(mktemp -d)"
trap 'rm -rf "${tmp}"' EXIT

# Texto fixo de cada ação e ambiente: o que o apply liga ou desliga e o que custa.
texto_da_acao() {
  local acao_do_texto="$1" ambiente="$2"
  case "${acao_do_texto}:${ambiente}" in
    ligar:prod)
      echo "Liga o NAT, o RDS novo e vazio, o cluster e o serviço do Airflow de prod, com as imagens que já estão no ECR. O NAT e o RDS passam a cobrar por hora."
      ;;
    ligar:homologacao)
      echo "Liga o RDS novo e vazio, o cluster e o serviço do Airflow da homologação, com a rota de saída pelo NAT de prod. O RDS passa a cobrar por hora."
      ;;
    desligar:homologacao)
      echo "Desliga o serviço, o cluster e o RDS da homologação e tira a rota pelo NAT. O RDS é destruído sem snapshot. As imagens do ECR ficam."
      ;;
    desligar:prod)
      echo "Desliga o serviço, o cluster, o RDS e o NAT de prod. O RDS é destruído sem snapshot. As imagens do ECR ficam."
      ;;
  esac
}

# Painel inicial: todos os passos da execução, antes de qualquer chamada à AWS além da
# conta.
painel_inicial() {
  local i=0 ambiente
  echo "== ops/ambiente.sh ${acao}: ${total} passos =="
  for ambiente in "${ambientes[@]}"; do
    i=$((i + 1))
    echo "  [${i}/${total}] ${ambiente} · ${acao}: $(texto_da_acao "${acao}" "${ambiente}")"
  done
  if ((sim)); then
    echo "  --sim: sem pergunta antes de cada apply."
  else
    echo "  Cada apply pede confirmação depois do plano."
  fi
}

# Aborta com a mensagem do passo que resolve.
abortar_preparo() {
  echo "Pré-voo: $1" >&2
  echo "  Passo que resolve: $2" >&2
  exit 1
}

# Confere num repositório ECR se a tag existe. Só ImageNotFoundException e
# RepositoryNotFoundException são respostas esperadas; credencial expirada ou rede
# abortam com o erro original.
conferir_imagem() {
  local ambiente="$1" repositorio="$2" tag="$3" erro
  if erro="$(aws ecr describe-images --repository-name "${repositorio}" \
    --image-ids "imageTag=${tag}" 2>&1 >/dev/null)"; then
    return 0
  fi
  case "${erro}" in
    *ImageNotFoundException*)
      abortar_preparo "a imagem ${repositorio}:${tag} não está no ECR de ${ambiente}." \
        "ops/push-imagens.sh (com a árvore git limpa, no commit ${tag})."
      ;;
    *RepositoryNotFoundException*)
      abortar_preparo "o repositório ${repositorio} não existe." \
        "ops/ambiente.sh desligar (aplica o módulo do ECR) e depois ops/push-imagens.sh."
      ;;
    *)
      echo "Falha ao conferir ${repositorio}:${tag}: ${erro}" >&2
      exit 1
      ;;
  esac
}

# Confere que o segredo airflow-senha do ambiente tem uma versão corrente, sem ler o
# valor.
conferir_segredo_da_senha() {
  local ambiente="$1" segredo="${1}-airflow-senha" erro versoes
  # As crases são JMESPath (literal), não substituição de comando.
  # shellcheck disable=SC2016
  if ! versoes="$(aws secretsmanager list-secret-version-ids --secret-id "${segredo}" \
    --query 'Versions[?contains(VersionStages, `AWSCURRENT`)] | length(@)' --output text 2>&1)"; then
    erro="${versoes}"
    if [[ "${erro}" == *ResourceNotFoundException* ]]; then
      abortar_preparo "o segredo ${segredo} não existe." \
        "ops/ambiente.sh desligar (cria os nomes dos segredos) e depois grave a senha do Airflow."
    fi
    echo "Falha ao conferir o segredo ${segredo}: ${erro}" >&2
    exit 1
  fi
  if [[ "${versoes}" != "1" ]]; then
    abortar_preparo "o segredo ${segredo} não tem valor." \
      "grave a senha do Airflow de ${ambiente} nele (AIRFLOW_SENHA_* do .env) com o seu script de gravação de segredo (fora do repositório)."
  fi
}

# Pré-voo do `ligar`: nos dois ambientes, antes de qualquer apply, para o segundo
# ambiente não falhar depois de o primeiro já ter ligado e começado a cobrar.
pre_voo() {
  local tag="$1" ambiente repositorio
  echo
  echo "== Pré-voo: imagens ${tag} e senha do Airflow nos dois ambientes =="
  for ambiente in "${AMBIENTES_DO_LIGAR[@]}"; do
    for repositorio in "${ambiente}-airflow" "${ambiente}-tarefas"; do
      conferir_imagem "${ambiente}" "${repositorio}" "${tag}"
      echo "  ${repositorio}:${tag} no ECR."
    done
    conferir_segredo_da_senha "${ambiente}"
    echo "  ${ambiente}-airflow-senha tem valor."
  done
}

# Resume o plano salvo (primeiro argumento, o caminho do JSON de `terraform show
# -json`): quantos recursos criar, alterar, destruir e substituir, e as destruições
# fora da lista esperada da ação (segundo argumento, ligar ou desligar). Um recurso
# substituído conta como substituição, e não como criação nem destruição. Lista
# esperada do `desligar`: o Airflow, o fluxo, a extração, o NAT e a rota dele. No `ligar`,
# só a substituição de task definition e de serviço ECS é esperada (a tag nova entra no
# contêiner); qualquer outra destruição é destacada.
resumir_plano() {
  local json="$1" acao_do_resumo="$2"
  jq -r --arg acao "${acao_do_resumo}" '
    def esperado_no_desligar:
      test("^module\\.(airflow|fluxo|extracao)\\[")
      or test("^module\\.rede\\.aws_(nat_gateway\\.this|route\\.privada_saida)\\[");
    def esperado_no_ligar: test("\\.aws_ecs_(task_definition|service)\\.");
    def destroi: (.change.actions | index("delete")) != null;
    def substitui: destroi and (.change.actions | index("create")) != null;
    (.resource_changes // []) as $rc
    | ($rc | map(select(.change.actions == ["create"])) | length) as $criar
    | ($rc | map(select(.change.actions == ["update"])) | length) as $alterar
    | ($rc | map(select(destroi and (substitui | not))) | length) as $destruir
    | ($rc | map(select(substitui)) | length) as $substituir
    | ($rc | map(select(destroi and (.address | (if $acao == "desligar" then esperado_no_desligar else esperado_no_ligar end) | not)))) as $inesperados
    | "  Plano: \($criar) a criar, \($alterar) a alterar, \($destruir) a destruir, \($substituir) a substituir."
      + (if ($criar + $alterar + $destruir + $substituir) == 0 then "\n  Nada a mudar: o ambiente já está neste estado." else "" end)
      + (if ($inesperados | length) > 0
         then "\n  ATENÇÃO: destruição fora do esperado para \($acao):"
              + ($inesperados | map("\n    - \(.address) (\(.change.actions | join("+")))") | join(""))
         else "" end)
  ' "${json}"
}

# Roda init, plano, resumo e apply de um ambiente. Os três primeiros argumentos são o
# número do passo, o ambiente (prod ou homologacao) e a ação; o resto são os -var.
aplicar() {
  local numero="$1" ambiente="$2" acao_do_passo="$3"
  shift 3
  local dir="terraform/envs/${ambiente}"
  local plano="${tmp}/${ambiente}.tfplan"
  local json="${tmp}/${ambiente}.json"
  local resposta=""

  echo
  echo "== [${numero}/${total}] ${ambiente} · ${acao_do_passo} =="
  texto_da_acao "${acao_do_passo}" "${ambiente}"
  terraform -chdir="${dir}" init -input=false -reconfigure -backend-config="bucket=${bucket}"
  terraform -chdir="${dir}" plan -input=false -out="${plano}" "$@"
  terraform -chdir="${dir}" show -json "${plano}" >"${json}"
  resumir_plano "${json}" "${acao_do_passo}"

  # Sem terminal e sem --sim, a resposta vem vazia e o roteiro aborta, em vez de
  # aplicar sem ninguém olhar.
  if ((!sim)); then
    read -r -p "Aplicar? [s/N] " resposta || true
    if [[ "${resposta}" != "s" && "${resposta}" != "S" ]]; then
      echo "Cancelado em ${ambiente}. O que já foi aplicado antes continua como está." >&2
      exit 1
    fi
  fi
  terraform -chdir="${dir}" apply -input=false "${plano}"
  aplicados+=("${ambiente}")
}

# Depois de um apply, uma falha no resto do roteiro deixa o ambiente já aplicado como
# está: diz isso, em vez de sair em silêncio com o NAT e o RDS cobrando.
aplicados=()
avisar_estado_parcial() {
  if ((${#aplicados[@]} > 0)); then
    echo "Falha depois de aplicar: ${aplicados[*]}. Esses ambientes ficaram no estado novo; repita ops/ambiente.sh ${acao} (os -var são fixos) ou rode a ação contrária." >&2
  fi
}
trap 'avisar_estado_parcial' ERR

painel_inicial

if [[ "${acao}" == "ligar" ]]; then
  if [[ -n "$(git status --porcelain)" ]]; then
    echo "Aviso: a árvore git tem mudanças. O ligar usa a tag do commit atual, a mesma do último push-imagens.sh." >&2
  fi
  tag="$(git rev-parse --short=12 HEAD)"
  pre_voo "${tag}"
  passo=0
  for ambiente in "${ambientes[@]}"; do
    passo=$((passo + 1))
    aplicar "${passo}" "${ambiente}" ligar -var=nat_ligado=true -var=airflow_ligado=true \
      -var=airflow_servico_ligado=true "-var=tag_imagem=${tag}"
  done
  echo
  echo "Ambientes ligados. Lembre de rodar ops/ambiente.sh desligar ao terminar."
else
  passo=0
  for ambiente in "${ambientes[@]}"; do
    passo=$((passo + 1))
    aplicar "${passo}" "${ambiente}" desligar -var=nat_ligado=false -var=airflow_ligado=false \
      -var=airflow_servico_ligado=false
  done
  echo
  echo "Ambientes desligados. As imagens do ECR continuam lá."
fi

#!/usr/bin/env bash
# Liga e desliga o ambiente pago, que cobra por hora: a réplica simulada da source 1 (RDS), e nos dois
# ambientes (prod e homologação) o NAT, o RDS de metadados do Airflow, o Airflow e o serviço. É só o interruptor de custo: não constrói, não envia e não escolhe imagem. A CI é
# a dona das imagens, e o Terraform escolhe por digest a mais recente do ECR. O desenvolvedor roda este
# roteiro com as credenciais da AWS; a IA nunca o executa nem aplica Terraform.
#
# Uso: ops/ambiente.sh ligar|desligar [--sim]
#   --sim  pula só a pergunta antes de cada apply (o plano e os textos saem iguais).
#
# ligar: um apply por raiz, na ordem réplica da source 1, prod e homologação. A réplica é a primeira
# porque o endereço do RDS entra nos dois ambientes por -var, para a tarefa de extração. Cada ambiente tem
# VPC e NAT próprios e as variáveis dele (nat_<ambiente>_ligado e as do Airflow). O NAT sobe junto do
# Airflow porque o `validation` do serviço, em cada raiz, exige o NAT ligado com o Airflow. Antes de
# qualquer apply, um pré-voo confere que os segredos airflow-senha dos dois ambientes, os dois leitores da source 1 e o
# mestre da réplica têm valor; sem isso o roteiro aborta e diz o passo que resolve. O ECR é persistente e
# não é tocado aqui. Com o ECR já criado e sem imagem, o plano do Terraform falha na leitura da imagem e
# nada é aplicado: o desenvolvedor espera o deploy da CI. Sem o ECR criado, a leitura adia para o apply,
# que falha no meio; rode `desligar` antes para criá-lo. O RDS da réplica nasce vazio: encher é outro
# passo, ops/semear-source1.sh, que o desenvolvedor roda quando quiser, com a data que quiser.
#
# desligar faz o inverso: homologação sem NAT, sem Airflow e sem serviço, depois prod, no mesmo
# estado, e por último a réplica (`ligada=false`). Os RDS são destruídos sem snapshot (já é assim nos
# módulos): o `ligar` seguinte os cria vazios. O ECR, as imagens e os nomes dos segredos ficam.
#
# Os ambientes sobem e descem juntos de propósito: aplicar um ambiente sem os `-var` de ligado derrubaria
# o Airflow dele. Reexecutar `ligar` com tudo ligado é seguro: com o mesmo digest o plano não muda nada, e
# o resumo diz isso. Com um digest novo (a CI enviou uma imagem), o plano substitui as task definitions e o
# serviço do Airflow, e o resumo conta isso como esperado.
#
# Precisa do `.env` na raiz, com TF_VAR_snowflake_conta (e as credenciais da AWS, se não vierem do
# perfil). A imagem do semeio é a mais recente que o deploy da homologação enviou ao ECR. Na primeira
# vez, os segredos dos dois ambientes já têm de ter valor (o Airflow lê
# airflow-banco-senha ao criar o RDS e airflow-senha ao subir).
set -Eeuo pipefail
umask 077

REGIAO="us-east-2"
AMBIENTES_DO_LIGAR=(source1-replica prod homologacao)
AMBIENTES_DO_DESLIGAR=(homologacao prod source1-replica)
AMBIENTES_COM_AIRFLOW=(prod homologacao)

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"

uso() {
  echo "Uso: ops/ambiente.sh ligar|desligar [--sim]" >&2
  exit 2
}

(($# >= 1)) || uso
acao="${1}"
shift
sim=0
case "${acao}" in
  ligar | desligar)
    (($# <= 1)) || uso
    case "${1:-}" in
      "") ;;
      --sim) sim=1 ;;
      *) uso ;;
    esac
    ;;
  *) uso ;;
esac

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
# com airflow_<ambiente>_ligado=true, e o `desligar` aplica com ele em false.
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

case "${acao}" in
  ligar) ambientes=("${AMBIENTES_DO_LIGAR[@]}") ;;
  desligar) ambientes=("${AMBIENTES_DO_DESLIGAR[@]}") ;;
esac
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
    ligar:source1-replica)
      echo "Liga o RDS novo e vazio da réplica da source 1, e a task definition do semeio. O RDS passa a cobrar por hora."
      ;;
    ligar:prod)
      echo "Liga o NAT, o RDS novo e vazio, o cluster e o serviço do Airflow de prod, com a imagem mais recente do ECR, e passa o endereço da réplica à extração. O NAT e o RDS passam a cobrar por hora."
      ;;
    ligar:homologacao)
      echo "Liga o NAT, o RDS novo e vazio, o cluster e o serviço do Airflow da homologação, com a imagem mais recente do ECR, e passa o endereço da réplica à extração. O NAT e o RDS passam a cobrar por hora."
      ;;
    desligar:homologacao)
      echo "Desliga o serviço, o cluster, o RDS e o NAT da homologação. O RDS é destruído sem snapshot. As imagens do ECR ficam."
      ;;
    desligar:prod)
      echo "Desliga o serviço, o cluster, o RDS e o NAT de prod. O RDS é destruído sem snapshot. As imagens do ECR ficam."
      ;;
    desligar:source1-replica)
      echo "Desliga o RDS da réplica da source 1, com os dados dela. O RDS é destruído sem snapshot. Os nomes dos segredos ficam."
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

# Confere que o segredo (primeiro argumento) tem uma versão corrente, sem ler o valor. O segundo
# argumento diz o que gravar nele quando falta o valor.
conferir_segredo() {
  local segredo="$1" o_que_gravar="$2" erro versoes
  # As crases são JMESPath (literal), não substituição de comando.
  # shellcheck disable=SC2016
  if ! versoes="$(aws secretsmanager list-secret-version-ids --secret-id "${segredo}" \
    --query 'Versions[?contains(VersionStages, `AWSCURRENT`)] | length(@)' --output text 2>&1)"; then
    erro="${versoes}"
    if [[ "${erro}" == *ResourceNotFoundException* ]]; then
      abortar_preparo "o segredo ${segredo} não existe." \
        "ops/ambiente.sh desligar (cria os nomes dos segredos) e depois grave ${o_que_gravar}."
    fi
    echo "Falha ao conferir o segredo ${segredo}: ${erro}" >&2
    exit 1
  fi
  if [[ "${versoes}" != "1" ]]; then
    abortar_preparo "o segredo ${segredo} não tem valor." \
      "grave ${o_que_gravar} nele, com o seu script de gravação de segredo (fora do repositório)."
  fi
}

# Os três segredos da source 1: o dos leitores de cada ambiente e o do mestre da réplica.
conferir_segredos_da_source1() {
  local ambiente
  for ambiente in "${AMBIENTES_COM_AIRFLOW[@]}"; do
    conferir_segredo "${ambiente}-source1-leitor" "a senha do usuário leitor da source 1 de ${ambiente} (só letras e números)"
    echo "  ${ambiente}-source1-leitor tem valor."
  done
  conferir_segredo "source1-replica-mestre" "a senha do usuário mestre da réplica da source 1 (só letras e números, 16 caracteres ou mais)"
  echo "  source1-replica-mestre tem valor."
}

# Pré-voo do `ligar`: nos dois ambientes e na réplica, antes de qualquer apply, para o segundo apply
# não falhar depois de o primeiro já ter ligado e começado a cobrar.
pre_voo() {
  local ambiente
  echo
  echo "== Pré-voo: senha do Airflow e segredos da source 1 =="
  for ambiente in "${AMBIENTES_COM_AIRFLOW[@]}"; do
    conferir_segredo "${ambiente}-airflow-senha" "a senha do Airflow de ${ambiente} (AIRFLOW_SENHA_* do .env)"
    echo "  ${ambiente}-airflow-senha tem valor."
  done
  conferir_segredos_da_source1
}

# Resume o plano salvo (primeiro argumento, o caminho do JSON de `terraform show
# -json`): quantos recursos criar, alterar, destruir e substituir, e as destruições
# fora da lista esperada da ação (segundo argumento, ligar ou desligar). Um recurso
# substituído conta como substituição, e não como criação nem destruição. Lista
# esperada do `desligar`: o Airflow, o fluxo, a extração, o NAT e a rota dele, e na réplica o RDS, a
# task definition do semeio e a política dos segredos. No `ligar`, só a substituição de task definition e
# de serviço ECS é esperada (o digest novo entra no contêiner, e o endereço novo do RDS entra na
# extração); qualquer outra destruição é destacada.
resumir_plano() {
  local json="$1" acao_do_resumo="$2"
  jq -r --arg acao "${acao_do_resumo}" '
    def esperado_no_desligar:
      test("^module\\.(airflow|fluxo|extracao)\\[")
      or test("^module\\.rede\\.aws_(nat_gateway\\.this|route\\.privada_saida)\\[")
      or test("^aws_(db_instance\\.replica|ecs_task_definition\\.semeio|iam_role_policy\\.execucao_segredos)\\[");
    def esperado_no_ligar: test("(^|\\.)aws_ecs_(task_definition|service)\\.");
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

# Roda init, plano, resumo e apply de uma raiz. Os três primeiros argumentos são o número do
# passo, a raiz (source1-replica, prod ou homologacao) e a ação; o resto são os -var.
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
      avisar_estado_parcial
      exit 1
    fi
  fi
  terraform -chdir="${dir}" apply -input=false "${plano}"
  aplicados+=("${ambiente}")
}

# Depois de um apply, uma falha no resto do roteiro deixa o que já foi aplicado como está: diz isso, em
# vez de sair em silêncio com o NAT e os RDS cobrando.
aplicados=()
avisar_estado_parcial() {
  if ((${#aplicados[@]} > 0)); then
    echo "Falha depois de aplicar: ${aplicados[*]}. Essas raízes ficaram no estado novo; repita ops/ambiente.sh ${acao} (os -var são fixos) ou rode a ação contrária." >&2
    if [[ " ${aplicados[*]} " == *" source1-replica "* ]]; then
      echo "A réplica da source 1 (RDS) cobra por hora enquanto estiver ligada: se não for repetir, rode ops/ambiente.sh desligar." >&2
    fi
  fi
}
trap 'avisar_estado_parcial' ERR

painel_inicial

if [[ "${acao}" == "ligar" ]]; then
  pre_voo
  passo=0
  endereco_replica=""
  for ambiente in "${ambientes[@]}"; do
    passo=$((passo + 1))
    if [[ "${ambiente}" == "source1-replica" ]]; then
      aplicar "${passo}" "${ambiente}" ligar -var=ligada=true
      # O endereço entra nos dois ambientes por -var: a tarefa de extração o recebe em SOURCE1_HOST.
      endereco_replica="$(terraform -chdir="terraform/envs/${ambiente}" output -json endereco | jq -r '. // empty')"
      if [[ -z "${endereco_replica}" ]]; then
        echo "O Terraform não devolveu o endereço da réplica da source 1." >&2
        avisar_estado_parcial
        exit 1
      fi
    else
      aplicar "${passo}" "${ambiente}" ligar -var="nat_${ambiente}_ligado=true" -var="airflow_${ambiente}_ligado=true" \
        -var="airflow_servico_${ambiente}_ligado=true" -var="source1_host=${endereco_replica}"
    fi
  done
  echo
  echo "Ambientes ligados. A réplica da source 1 está vazia: quando quiser enchê-la, rode ops/semear-source1.sh --data AAAA-MM-DD."
  echo "Lembre de rodar ops/ambiente.sh desligar ao terminar."
else
  passo=0
  for ambiente in "${ambientes[@]}"; do
    passo=$((passo + 1))
    if [[ "${ambiente}" == "source1-replica" ]]; then
      aplicar "${passo}" "${ambiente}" desligar -var=ligada=false
    else
      aplicar "${passo}" "${ambiente}" desligar -var="nat_${ambiente}_ligado=false" -var="airflow_${ambiente}_ligado=false" \
        -var="airflow_servico_${ambiente}_ligado=false"
    fi
  done
  echo
  echo "Ambientes desligados. As imagens do ECR continuam lá."
fi

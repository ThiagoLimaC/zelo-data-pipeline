#!/usr/bin/env bash
# Semeia a réplica simulada da source 1 de um ambiente: dispara a tarefa Fargate do semeio, que recria o
# esquema dos dois bancos, carrega o estado do gerador na data e cria o leitor do ambiente ou renova a senha dele.
# É um passo à parte do ops/ambiente.sh, de propósito: ligar a infraestrutura não obriga a semear, e
# quando semear, com qual data e quantas vezes é escolha do desenvolvedor (o jeito de gerar o dado sintético
# pode mudar entre uma execução e outra). Reexecutar com a mesma data e a mesma opção dá o mesmo banco
# (TRUNCATE mais carga).
# O desenvolvedor roda este roteiro com as credenciais da AWS; a IA nunca o executa.
#
# Uso: ops/semear-source1.sh --ambiente prod|homologacao --data AAAA-MM-DD [--sem-defeitos] [--sim]
#   --sem-defeitos  grava a réplica sem os defeitos de qualidade plantados (o padrão é com eles). A imagem da
#                   tarefa no ambiente precisa ter a opção; uma imagem anterior a ela recusa o comando.
#   --sim           pula só a pergunta antes de disparar a tarefa.
#
# A tarefa roda na sub-rede privada do ambiente e sai pelo NAT dele, então o pré-voo confere que o RDS da
# réplica do ambiente existe e está disponível, que o NAT do ambiente está ligado (ops/ambiente.sh ligar) e
# que os dois segredos da source 1 do ambiente (leitor e mestre) têm valor. Falha do semeio aborta: a réplica
# fica com dado parcial e cobrando, e o roteiro manda rodar `ops/ambiente.sh desligar <ambiente>` (ou semear
# de novo, que converge).
#
# Precisa do `.env` na raiz (as credenciais da AWS, se não vierem do perfil).
set -Eeuo pipefail
umask 077

REGIAO="us-east-2"

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"

uso() {
  echo "Uso: ops/semear-source1.sh --ambiente prod|homologacao --data AAAA-MM-DD [--sem-defeitos] [--sim]" >&2
  exit 2
}

sim=0
sem_defeitos=0
modo="com os defeitos plantados"
data=""
ambiente=""
while (($# > 0)); do
  case "${1}" in
    --sim)
      sim=1
      shift
      ;;
    --sem-defeitos)
      sem_defeitos=1
      modo="sem defeitos"
      shift
      ;;
    --ambiente)
      (($# >= 2)) || uso
      ambiente="${2}"
      shift 2
      ;;
    --data)
      (($# >= 2)) || uso
      data="${2}"
      shift 2
      ;;
    *) uso ;;
  esac
done
[[ -n "${data}" ]] || uso
case "${ambiente}" in
  prod | homologacao) ;;
  *) uso ;;
esac
rds_da_replica="${ambiente}-source1-replica"
nat_do_ambiente="${ambiente}-nat"
dir_do_ambiente="terraform/envs/${ambiente}"
# O date -d aceita "tomorrow" e datas fora do calendário; a volta à forma canônica barra os dois.
if [[ ! "${data}" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || [[ "$(date -d "${data}" +%F 2>/dev/null)" != "${data}" ]]; then
  echo "Data inválida: use AAAA-MM-DD, uma data de calendário." >&2
  exit 2
fi

# O .env entra por `source`, em tempo de execução: o valor nunca passa pela IA.
if [[ ! -f .env ]]; then
  echo "Falta o arquivo .env na raiz do repositório." >&2
  exit 1
fi
set -a
# shellcheck source=/dev/null
source .env
set +a
# Depois do source, para um .env com outra região não desviar os comandos.
export AWS_DEFAULT_REGION="${REGIAO}"

for ferramenta in aws terraform jq; do
  if ! command -v "${ferramenta}" >/dev/null 2>&1; then
    echo "Falta o comando ${ferramenta} no PATH." >&2
    exit 1
  fi
done

# O bucket do estado vem da conta, como em ops/bootstrap-estado.sh.
conta="$(aws sts get-caller-identity --query Account --output text)"
bucket="zelo-tfstate-${conta}"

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
        "ops/ambiente.sh desligar ${ambiente} (cria os nomes dos segredos) e depois grave ${o_que_gravar}."
    fi
    echo "Falha ao conferir o segredo ${segredo}: ${erro}" >&2
    exit 1
  fi
  if [[ "${versoes}" != "1" ]]; then
    abortar_preparo "o segredo ${segredo} não tem valor." \
      "grave ${o_que_gravar} nele, com o seu script de gravação de segredo (fora do repositório)."
  fi
}

# O RDS da réplica do ambiente existe e está disponível, o NAT do ambiente está ligado (a tarefa sai por ele
# para o ECR, os segredos e o log) e os dois segredos da source 1 do ambiente têm valor.
pre_voo() {
  local estado nats
  echo "== Pré-voo: réplica, NAT e segredos da source 1 de ${ambiente} =="
  if ! estado="$(aws rds describe-db-instances --db-instance-identifier "${rds_da_replica}" \
    --query 'DBInstances[0].DBInstanceStatus' --output text 2>&1)"; then
    if [[ "${estado}" == *DBInstanceNotFound* ]]; then
      abortar_preparo "o RDS da réplica da source 1 de ${ambiente} não existe." "ops/ambiente.sh ligar ${ambiente}."
    fi
    echo "Falha ao conferir o RDS da réplica: ${estado}" >&2
    exit 1
  fi
  if [[ "${estado}" != "available" ]]; then
    abortar_preparo "o RDS da réplica está em '${estado}', e não disponível." \
      "espere o RDS ficar disponível e rode de novo."
  fi
  echo "  RDS ${rds_da_replica} disponível."
  nats="$(aws ec2 describe-nat-gateways \
    --filter "Name=tag:Name,Values=${nat_do_ambiente}" "Name=state,Values=available" \
    --query 'length(NatGateways)' --output text)"
  if [[ "${nats}" != "1" ]]; then
    abortar_preparo "o NAT de ${ambiente} não está ligado, e a tarefa do semeio sai por ele." "ops/ambiente.sh ligar ${ambiente}."
  fi
  echo "  NAT ${nat_do_ambiente} ligado."
  conferir_segredo "${ambiente}-source1-leitor" "a senha do usuário leitor da source 1 de ${ambiente} (só letras e números)"
  echo "  ${ambiente}-source1-leitor tem valor."
  conferir_segredo "${ambiente}-source1-mestre" "a senha do usuário mestre da réplica da source 1 de ${ambiente} (só letras e números, 16 caracteres ou mais)"
  echo "  ${ambiente}-source1-mestre tem valor."
}

# Dispara a tarefa e espera o fim. É uma sequência linear (ler as saídas, confirmar, disparar, esperar e
# conferir o código), e dividi-la só espalharia as variáveis por funções.
semear() {
  local saida cluster familia subnets grupo_seguranca grupo_de_log rede sobrescritas retorno arn codigo motivo resposta=""

  terraform -chdir="${dir_do_ambiente}" init -input=false -reconfigure -backend-config="bucket=${bucket}"
  saida="$(terraform -chdir="${dir_do_ambiente}" output -json semeio)"
  # A saída é nula com a réplica desligada no estado do Terraform; o `// empty` evita o erro do jq nos campos.
  familia="$(jq -r '.familia // empty' <<<"${saida}")"
  if [[ -z "${familia}" ]]; then
    abortar_preparo "a task definition do semeio não existe: a réplica de ${ambiente} está desligada no estado do Terraform." "ops/ambiente.sh ligar ${ambiente}."
  fi
  cluster="$(jq -r '.cluster' <<<"${saida}")"
  subnets="$(jq -r '.subnets | join(",")' <<<"${saida}")"
  grupo_seguranca="$(jq -r '.security_group' <<<"${saida}")"
  grupo_de_log="$(jq -r '.grupo_de_log' <<<"${saida}")"

  echo
  echo "== Semear a réplica da source 1 de ${ambiente} com a data ${data}, ${modo} =="
  echo "Recria o esquema da réplica, carrega o estado de ${data} e cria o leitor de ${ambiente} ou renova a senha dele. Reexecutar com a mesma data e a mesma opção dá o mesmo banco."
  if ((!sim)); then
    read -r -p "Semear? [s/N] " resposta || true
    if [[ "${resposta}" != "s" && "${resposta}" != "S" ]]; then
      echo "Cancelado: nada foi semeado." >&2
      exit 1
    fi
  fi

  rede="awsvpcConfiguration={subnets=[${subnets}],securityGroups=[${grupo_seguranca}],assignPublicIp=DISABLED}"
  sobrescritas="$(jq -nc --arg d "${data}" --argjson sem "${sem_defeitos}" \
    '{containerOverrides: [{name: "semeio", command: (["--data", $d] + if $sem == 1 then ["--sem-defeitos"] else [] end)}]}')"
  retorno="$(aws ecs run-task --cluster "${cluster}" --task-definition "${familia}" --launch-type FARGATE \
    --network-configuration "${rede}" --overrides "${sobrescritas}" --output json)"
  arn="$(jq -r '.tasks[0].taskArn // empty' <<<"${retorno}")"
  if [[ -z "${arn}" ]]; then
    echo "O ECS não iniciou a tarefa do semeio: $(jq -r '[.failures[]?.reason] | join("; ")' <<<"${retorno}")." >&2
    echo "  A réplica segue ligada e cobrando: rode ops/ambiente.sh desligar ${ambiente}." >&2
    exit 1
  fi
  echo "  Tarefa iniciada: ${arn##*/}. Esperando o fim (até 10 minutos)."

  if ! aws ecs wait tasks-stopped --cluster "${cluster}" --tasks "${arn}"; then
    # O desligar não para tarefa (o cluster é mantido), então para aqui: ela seguiria escrevendo no banco.
    aws ecs stop-task --cluster "${cluster}" --task "${arn}" --reason "semeio sem fim em 10 minutos" >/dev/null || true
    echo "O semeio não terminou a tempo e a tarefa foi parada. A réplica ficou com dado parcial e cobrando: semeie de novo ou rode ops/ambiente.sh desligar ${ambiente}." >&2
    exit 1
  fi
  codigo="$(aws ecs describe-tasks --cluster "${cluster}" --tasks "${arn}" \
    --query 'tasks[0].containers[0].exitCode' --output text)"
  if [[ "${codigo}" != "0" ]]; then
    motivo="$(aws ecs describe-tasks --cluster "${cluster}" --tasks "${arn}" \
      --query 'tasks[0].stoppedReason' --output text)"
    echo "O semeio falhou (código de saída: ${codigo}; motivo: ${motivo})." >&2
    echo "  Log: grupo ${grupo_de_log}, fluxo ecs/semeio/${arn##*/}." >&2
    echo "  A réplica ficou com dado parcial e cobrando: semeie de novo ou rode ops/ambiente.sh desligar ${ambiente}." >&2
    exit 1
  fi
  echo "  Semeio concluído para ${data}, ${modo}."
}

pre_voo
semear

#!/usr/bin/env bash
# Extrai a réplica da source 1 de um ambiente: dispara a tarefa Fargate da extração, que lê os dois bancos
# (credito e pagamentos) com o leitor do ambiente, passa o lote pela borda (contrato e mascaramento) e grava a bruta
# (source1/<tabela>/data=AAAA-MM-DD/lote.parquet) e os rejeitados. Passo à parte do ops/ambiente.sh e do
# ops/semear-source1.sh, de propósito: quando extrair e com qual data é escolha do desenvolvedor, e ainda não há DAG
# para a source 1. Reexecutar com a mesma data regrava as mesmas partições, com o mesmo conteúdo se a réplica não mudou.
# Os rejeitados da data são limpos antes de gravar; uma partição da bruta que a releitura deixa sem registro não é
# apagada, e fica a da execução anterior. Depois de reextrair, rode de novo a qualidade (ops/qualidade-source1.sh).
# O desenvolvedor roda este roteiro com as credenciais da AWS; a IA nunca o executa.
#
# Uso: ops/extrair-source1.sh --ambiente prod|homologacao --data AAAA-MM-DD [--sim]
#   --sim  pula só a pergunta antes de disparar a tarefa.
#
# A tarefa roda na sub-rede privada do ambiente com o security group da extração, o único que a réplica aceita, e sai
# pelo NAT dele. O pré-voo confere que o RDS da réplica existe e está disponível, que o NAT está ligado, que a extração
# existe no Terraform (ela só existe com o Airflow ligado: ops/ambiente.sh ligar) e que os segredos do leitor e da
# chave do HMAC têm valor. A réplica precisa estar semeada (ops/semear-source1.sh): sem o leitor no banco a tarefa
# falha na conexão. A violação de contrato e a falha de leitura abortam antes de gravar qualquer tabela (a tarefa
# valida as três antes de gravar); uma falha no meio da gravação no S3 pode deixar só parte das tabelas, e rodar de
# novo com a mesma data converge.
#
# Ao fim, imprime o pico de memória que a tarefa registrou no log, para a medição do `ti-16`.
#
# Precisa do `.env` na raiz (as credenciais da AWS, se não vierem do perfil).
set -Eeuo pipefail
umask 077

REGIAO="us-east-2"

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"

uso() {
  echo "Uso: ops/extrair-source1.sh --ambiente prod|homologacao --data AAAA-MM-DD [--sim]" >&2
  exit 2
}

sim=0
data=""
ambiente=""
while (($# > 0)); do
  case "${1}" in
    --sim)
      sim=1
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
# para o ECR, os segredos, o S3 e o log) e os dois segredos que a tarefa lê têm valor.
pre_voo() {
  local estado nats
  echo "== Pré-voo: réplica, NAT e segredos da extração de ${ambiente} =="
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
    abortar_preparo "o NAT de ${ambiente} não está ligado, e a tarefa da extração sai por ele." "ops/ambiente.sh ligar ${ambiente}."
  fi
  echo "  NAT ${nat_do_ambiente} ligado."
  conferir_segredo "${ambiente}-source1-leitor" "a senha do usuário leitor da source 1 de ${ambiente} (a mesma que o semeio usou)"
  echo "  ${ambiente}-source1-leitor tem valor."
  conferir_segredo "${ambiente}-hmac-chave" "a chave do HMAC de ${ambiente}"
  echo "  ${ambiente}-hmac-chave tem valor."
}

# Mostra o pico de memória que a tarefa registrou no log (ti-16). O log pode chegar ao CloudWatch alguns segundos
# depois do fim da tarefa, então a falta da linha não é erro.
mostrar_pico_de_memoria() {
  local grupo_de_log="$1" fluxo="$2" linha
  linha="$(aws logs filter-log-events --log-group-name "${grupo_de_log}" --log-stream-names "${fluxo}" \
    --filter-pattern '"pico de memória"' --query 'events[-1].message' --output text 2>/dev/null || true)"
  if [[ -n "${linha}" && "${linha}" != "None" ]]; then
    echo "  ${linha}"
  else
    echo "  A linha do pico de memória ainda não chegou ao log: veja o grupo ${grupo_de_log}, fluxo ${fluxo}."
  fi
}

# Dispara a tarefa e espera o fim. É uma sequência linear (ler as saídas, confirmar, disparar, esperar e
# conferir o código), e dividi-la só espalharia as variáveis por funções.
extrair() {
  local saida cluster familia subnets grupo_seguranca grupo_de_log rede sobrescritas retorno arn codigo motivo fluxo resposta=""

  terraform -chdir="${dir_do_ambiente}" init -input=false -reconfigure -backend-config="bucket=${bucket}"
  saida="$(terraform -chdir="${dir_do_ambiente}" output -json extracao)"
  # A saída é nula com o Airflow desligado no estado do Terraform; o `// empty` evita o erro do jq nos campos.
  familia="$(jq -r '.familia_source1 // empty' <<<"${saida}")"
  if [[ -z "${familia}" ]]; then
    abortar_preparo "a task definition da extração da source 1 não existe: o Airflow de ${ambiente} está desligado no estado do Terraform." "ops/ambiente.sh ligar ${ambiente}."
  fi
  cluster="$(jq -r '.cluster' <<<"${saida}")"
  subnets="$(jq -r '.subnets | join(",")' <<<"${saida}")"
  grupo_seguranca="$(jq -r '.security_group' <<<"${saida}")"
  grupo_de_log="$(jq -r '.grupo_de_log' <<<"${saida}")"

  echo
  echo "== Extrair a source 1 de ${ambiente} com a data ${data} =="
  echo "Lê a réplica de ${ambiente}, valida e mascara as três tabelas e grava a bruta e os rejeitados em source1/<tabela>/data=${data}/. Reexecutar com a mesma data regrava as mesmas partições."
  if ((!sim)); then
    read -r -p "Extrair? [s/N] " resposta || true
    if [[ "${resposta}" != "s" && "${resposta}" != "S" ]]; then
      echo "Cancelado: nada foi extraído." >&2
      exit 1
    fi
  fi

  rede="awsvpcConfiguration={subnets=[${subnets}],securityGroups=[${grupo_seguranca}],assignPublicIp=DISABLED}"
  sobrescritas="$(jq -nc --arg d "${data}" '{containerOverrides: [{name: "tarefa", command: ["--data", $d]}]}')"
  retorno="$(aws ecs run-task --cluster "${cluster}" --task-definition "${familia}" --launch-type FARGATE \
    --network-configuration "${rede}" --overrides "${sobrescritas}" --output json)"
  arn="$(jq -r '.tasks[0].taskArn // empty' <<<"${retorno}")"
  if [[ -z "${arn}" ]]; then
    echo "O ECS não iniciou a tarefa da extração: $(jq -r '[.failures[]?.reason] | join("; ")' <<<"${retorno}")." >&2
    exit 1
  fi
  fluxo="ecs/tarefa/${arn##*/}"
  echo "  Tarefa iniciada: ${arn##*/}. Esperando o fim (até 10 minutos)."

  if ! aws ecs wait tasks-stopped --cluster "${cluster}" --tasks "${arn}"; then
    # O desligar não para tarefa (o cluster é mantido), então para aqui: ela seguiria gravando no S3.
    aws ecs stop-task --cluster "${cluster}" --task "${arn}" --reason "extração sem fim em 10 minutos" >/dev/null || true
    echo "A espera pela tarefa falhou (tempo de 10 minutos ou erro do ECS) e a tarefa foi parada. Pode haver partição gravada só de parte das tabelas: rode de novo com a mesma data." >&2
    exit 1
  fi
  codigo="$(aws ecs describe-tasks --cluster "${cluster}" --tasks "${arn}" \
    --query 'tasks[0].containers[0].exitCode' --output text)"
  if [[ "${codigo}" != "0" ]]; then
    motivo="$(aws ecs describe-tasks --cluster "${cluster}" --tasks "${arn}" \
      --query 'tasks[0].stoppedReason' --output text)"
    echo "A extração falhou (código de saída: ${codigo}; motivo: ${motivo})." >&2
    echo "  Log: grupo ${grupo_de_log}, fluxo ${fluxo}." >&2
    mostrar_pico_de_memoria "${grupo_de_log}" "${fluxo}" >&2
    exit 1
  fi
  echo "  Extração concluída para ${data}."
  mostrar_pico_de_memoria "${grupo_de_log}" "${fluxo}"
  echo "  Log: grupo ${grupo_de_log}, fluxo ${fluxo}."
}

pre_voo
extrair

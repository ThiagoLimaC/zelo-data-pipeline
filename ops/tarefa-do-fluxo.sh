# shellcheck shell=bash
# Disparo à mão de uma tarefa do fluxo no ECS Fargate, para ops/qualidade-source1.sh, ops/limite-fechamento.sh e
# ops/transformar-source1.sh: só se usa com `source`, a partir da raiz do repositório e com `set -Eeuo pipefail`. A tarefa roda na sub-rede privada do
# ambiente com o security group das tarefas e sai pelo NAT dele até o Snowflake.
#
# Precisa do `.env` na raiz (as credenciais da AWS, se não vierem do perfil).

REGIAO="us-east-2"

# Aborta com a mensagem do passo que resolve.
abortar_preparo() {
  echo "Pré-voo: $1" >&2
  echo "  Passo que resolve: $2" >&2
  exit 1
}

# Carrega o .env e confere as ferramentas.
preparar() {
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

  local ferramenta
  for ferramenta in aws terraform jq; do
    if ! command -v "${ferramenta}" >/dev/null 2>&1; then
      echo "Falta o comando ${ferramenta} no PATH." >&2
      exit 1
    fi
  done
}

# O NAT do ambiente está ligado e o segredo da tarefa tem valor (sem ler o valor). O segundo argumento é o nome do
# segredo sem o ambiente, `<usuário>-chave`; sem ele, o da qualidade.
conferir_preparo() {
  local ambiente="$1" chave="${2:-qualidade-chave}" segredo nats versoes
  segredo="${ambiente}-${chave}"
  nats="$(aws ec2 describe-nat-gateways \
    --filter "Name=tag:Name,Values=${ambiente}-nat" "Name=state,Values=available" \
    --query 'length(NatGateways)' --output text)"
  if [[ "${nats}" != "1" ]]; then
    abortar_preparo "o NAT de ${ambiente} não está ligado, e a tarefa sai por ele." "ops/ambiente.sh ligar ${ambiente}."
  fi
  # As crases são JMESPath (literal), não substituição de comando.
  # shellcheck disable=SC2016
  if ! versoes="$(aws secretsmanager list-secret-version-ids --secret-id "${segredo}" \
    --query 'Versions[?contains(VersionStages, `AWSCURRENT`)] | length(@)' --output text 2>&1)"; then
    echo "Falha ao conferir o segredo ${segredo}: ${versoes}" >&2
    exit 1
  fi
  if [[ "${versoes}" != "1" ]]; then
    abortar_preparo "o segredo ${segredo} não tem valor." \
      "grave a chave do usuário de ${chave%-chave} nele, com o seu script de gravação de segredo (fora do repositório)."
  fi
  echo "  NAT ligado e ${segredo} com valor."
}

# As linhas das tarefas de qualidade e de fechamento; quem dispara outra tarefa passa o próprio filtro.
FILTRO_DO_LOG=' (INFO|WARNING|ERROR) (qualidade|quarentena|fechamento) '

# As linhas agregadas que a tarefa registrou (contagens, regras e o motivo do aborto). O log pode chegar ao
# CloudWatch alguns segundos depois do fim da tarefa, então a falta das linhas não é erro.
mostrar_log() {
  local grupo_de_log="$1" fluxo="$2" filtro="$3" linhas
  linhas="$(aws logs filter-log-events --log-group-name "${grupo_de_log}" --log-stream-names "${fluxo}" \
    --query 'events[].[message]' --output text 2>/dev/null | grep -E "${filtro}" || true)"
  if [[ -n "${linhas}" ]]; then
    echo "${linhas}"
  else
    echo "  As linhas da tarefa ainda não chegaram ao log."
  fi
  echo "  Log: grupo ${grupo_de_log}, fluxo ${fluxo}."
}

# Dispara a tarefa e espera o fim. Argumentos: ambiente, chave da família na saída `disparo_do_fluxo`, o
# `command` em JSON, o que se vai fazer (para a pergunta), `1` para pular a pergunta e, opcional, o filtro do log.
# É uma sequência linear (ler as saídas, confirmar, disparar, esperar e conferir o código), e dividi-la só
# espalharia as variáveis por funções.
disparar() {
  local ambiente="$1" tarefa="$2" comando="$3" o_que="$4" sim="$5" filtro="${6:-${FILTRO_DO_LOG}}"
  local dir conta saida familia cluster subnets grupo_seguranca grupo_de_log rede sobrescritas retorno arn codigo motivo fluxo resposta=""

  dir="terraform/envs/${ambiente}"
  # O bucket do estado vem da conta, como em ops/bootstrap-estado.sh.
  conta="$(aws sts get-caller-identity --query Account --output text)"
  terraform -chdir="${dir}" init -input=false -reconfigure -backend-config="bucket=zelo-tfstate-${conta}"
  saida="$(terraform -chdir="${dir}" output -json disparo_do_fluxo)"
  # A saída é nula com o Airflow desligado no estado do Terraform; o `// empty` evita o erro do jq.
  familia="$(jq -r --arg t "${tarefa}" '.familias[$t] // empty' <<<"${saida}")"
  if [[ -z "${familia}" ]]; then
    abortar_preparo "a task definition ${tarefa} não existe: o Airflow de ${ambiente} está desligado no estado do Terraform." "ops/ambiente.sh ligar ${ambiente}."
  fi
  cluster="$(jq -r '.cluster' <<<"${saida}")"
  subnets="$(jq -r '.subnets | join(",")' <<<"${saida}")"
  grupo_seguranca="$(jq -r '.security_group' <<<"${saida}")"
  grupo_de_log="$(jq -r '.grupo_de_log' <<<"${saida}")"

  echo
  echo "== ${o_que} =="
  if ((!sim)); then
    read -r -p "Disparar? [s/N] " resposta || true
    if [[ "${resposta}" != "s" && "${resposta}" != "S" ]]; then
      echo "Cancelado: nada foi disparado." >&2
      exit 1
    fi
  fi

  rede="awsvpcConfiguration={subnets=[${subnets}],securityGroups=[${grupo_seguranca}],assignPublicIp=DISABLED}"
  sobrescritas="$(jq -nc --argjson c "${comando}" '{containerOverrides: [{name: "tarefa", command: $c}]}')"
  retorno="$(aws ecs run-task --cluster "${cluster}" --task-definition "${familia}" --launch-type FARGATE \
    --network-configuration "${rede}" --overrides "${sobrescritas}" --output json)"
  arn="$(jq -r '.tasks[0].taskArn // empty' <<<"${retorno}")"
  if [[ -z "${arn}" ]]; then
    echo "O ECS não iniciou a tarefa: $(jq -r '[.failures[]?.reason] | join("; ")' <<<"${retorno}")." >&2
    exit 1
  fi
  fluxo="ecs/tarefa/${arn##*/}"
  echo "  Tarefa iniciada: ${arn##*/}. Esperando o fim (até 10 minutos)."

  if ! aws ecs wait tasks-stopped --cluster "${cluster}" --tasks "${arn}"; then
    # O desligar não para tarefa (o cluster é mantido), então para aqui.
    aws ecs stop-task --cluster "${cluster}" --task "${arn}" --reason "sem fim em 10 minutos" >/dev/null || true
    echo "A espera pela tarefa falhou (tempo de 10 minutos ou erro do ECS) e a tarefa foi parada: rode de novo com os mesmos argumentos." >&2
    exit 1
  fi
  codigo="$(aws ecs describe-tasks --cluster "${cluster}" --tasks "${arn}" \
    --query 'tasks[0].containers[0].exitCode' --output text)"
  if [[ "${codigo}" != "0" ]]; then
    motivo="$(aws ecs describe-tasks --cluster "${cluster}" --tasks "${arn}" \
      --query 'tasks[0].stoppedReason' --output text)"
    echo "A tarefa falhou (código de saída: ${codigo}; motivo: ${motivo})." >&2
    mostrar_log "${grupo_de_log}" "${fluxo}" "${filtro}" >&2
    exit 1
  fi
  echo "  Concluído."
  mostrar_log "${grupo_de_log}" "${fluxo}" "${filtro}"
}

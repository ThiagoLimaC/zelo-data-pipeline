#!/usr/bin/env bash
# Liga e desliga o ambiente pago de UM ambiente (prod ou homologação), que cobra por hora: o NAT, o RDS de
# metadados do Airflow, o Airflow, o serviço e a réplica simulada da source 1 (RDS e semeio). É só o
# interruptor de custo: não constrói, não envia e não escolhe imagem. A CI é a dona das imagens, e o
# Terraform escolhe por digest a mais recente do ECR. O desenvolvedor roda este roteiro com as credenciais
# da AWS; a IA nunca o executa nem aplica Terraform.
#
# Uso: ops/ambiente.sh ligar prod|homologacao [--sim]
#      ops/ambiente.sh desligar [prod|homologacao] [--sim]
#   --sim  pula só a pergunta antes de cada apply (o plano e os textos saem iguais).
#
# ligar liga um ambiente por vez, e o ambiente é obrigatório: o plano gratuito da AWS limita as instâncias
# RDS, e a réplica e o Airflow de cada ambiente não cabem juntos com os do outro. É um apply só, na raiz do
# ambiente, com tudo dele (nat_<ambiente>_ligado, airflow_<ambiente>_ligado, airflow_servico_<ambiente>_ligado
# e replica_<ambiente>_ligada): cada ambiente tem VPC, NAT, Airflow e réplica próprios, e o endereço da
# réplica chega à extração dentro do mesmo apply. O NAT sobe junto do Airflow porque o `validation` do
# serviço exige o NAT ligado com o Airflow.
#
# Antes de qualquer apply, um pré-voo confere que o outro ambiente não tem RDS (o Airflow nem a réplica dele)
# e que os segredos airflow-senha, source1-leitor e source1-mestre do ambiente têm valor; sem isso o roteiro
# aborta e diz o passo que resolve, antes de criar qualquer coisa que cobra. O ECR é persistente e não é
# tocado aqui. Com o ECR já criado e sem imagem, o plano do Terraform falha na leitura da imagem e nada é
# aplicado: o desenvolvedor espera o deploy da CI. Sem o ECR criado, a leitura adia para o apply, que falha
# no meio; rode `desligar` antes para criá-lo. O RDS da réplica nasce vazio: encher é outro passo,
# ops/semear-source1.sh, que o desenvolvedor roda quando quiser, com a data que quiser.
#
# desligar faz o inverso: sem argumento desliga os dois ambientes (homologação, depois prod); com o ambiente,
# só ele. Cada ambiente fica sem NAT, sem Airflow, sem serviço e sem réplica, no mesmo apply. Os RDS são
# destruídos sem snapshot (já é assim nos módulos): o `ligar` seguinte os cria vazios. O ECR, as imagens e os
# nomes dos segredos ficam.
#
# Reexecutar `ligar` com o ambiente já ligado é seguro: com o mesmo digest o plano não muda nada, e o resumo
# diz isso. Com um digest novo (a CI enviou uma imagem), o plano substitui as task definitions e o serviço do
# Airflow, e o resumo conta isso como esperado.
#
# Precisa do `.env` na raiz, com TF_VAR_snowflake_conta (e as credenciais da AWS, se não vierem do perfil). A
# imagem do semeio é a mais recente que o deploy da homologação enviou ao ECR. Na primeira vez, os segredos
# do ambiente já têm de ter valor (o Airflow lê airflow-banco-senha ao criar o RDS e airflow-senha ao subir).
set -Eeuo pipefail
umask 077

REGIAO="us-east-2"
AMBIENTES_DO_DESLIGAR=(homologacao prod)

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"

uso() {
  echo "Uso: ops/ambiente.sh ligar prod|homologacao [--sim]" >&2
  echo "     ops/ambiente.sh desligar [prod|homologacao] [--sim]" >&2
  exit 2
}

(($# >= 1)) || uso
acao="${1}"
shift
case "${acao}" in
  ligar | desligar) ;;
  *) uso ;;
esac

sim=0
alvo=""
for argumento in "$@"; do
  case "${argumento}" in
    --sim) sim=1 ;;
    prod | homologacao)
      [[ -z "${alvo}" ]] || uso
      alvo="${argumento}"
      ;;
    *) uso ;;
  esac
done
if [[ "${acao}" == "ligar" && -z "${alvo}" ]]; then
  echo "O ligar pede o ambiente: a réplica e o Airflow de cada ambiente não cabem juntos com os do outro no plano gratuito, então liga-se um por vez." >&2
  uso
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
# Depois do source, para um .env com outra região não desviar os comandos: a
# região vale para todos, mesmo sem região padrão no perfil.
export AWS_DEFAULT_REGION="${REGIAO}"

# Só o `ligar` precisa da conta do Snowflake: o `validation` do ambiente a exige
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

if [[ -n "${alvo}" ]]; then
  ambientes=("${alvo}")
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

# Texto fixo da ação sobre um ambiente: o que o apply liga ou desliga e o que custa.
texto_da_acao() {
  local acao_do_texto="$1" ambiente="$2"
  case "${acao_do_texto}" in
    ligar)
      echo "Liga o NAT, o RDS novo e vazio, o cluster e o serviço do Airflow de ${ambiente}, com a imagem mais recente do ECR, e o RDS novo e vazio da réplica da source 1 de ${ambiente}, cujo endereço vai à extração no mesmo apply. O NAT e os dois RDS passam a cobrar por hora."
      ;;
    desligar)
      echo "Desliga o serviço, o cluster, o RDS do Airflow, a réplica da source 1 (RDS e semeio) e o NAT de ${ambiente}. Os RDS são destruídos sem snapshot, e a réplica perde os dados. As imagens do ECR e os nomes dos segredos ficam."
      ;;
  esac
}

# Painel inicial: todos os passos da execução, antes de qualquer chamada à AWS além da
# conta.
painel_inicial() {
  local i=0 ambiente
  echo "== ops/ambiente.sh ${acao}: ${total} passo(s) =="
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
        "ops/ambiente.sh desligar ${alvo} (cria os nomes dos segredos) e depois grave ${o_que_gravar}."
    fi
    echo "Falha ao conferir o segredo ${segredo}: ${erro}" >&2
    exit 1
  fi
  if [[ "${versoes}" != "1" ]]; then
    abortar_preparo "o segredo ${segredo} não tem valor." \
      "grave ${o_que_gravar} nele, com o seu script de gravação de segredo (fora do repositório)."
  fi
}

# Aborta se o RDS (primeiro argumento) existir em qualquer estado, inclusive apagando: ele ainda conta no
# limite de instâncias do plano gratuito. O segundo argumento é o ambiente dono do RDS.
conferir_rds_ausente() {
  local rds="$1" ambiente_do_rds="$2" retorno
  if retorno="$(aws rds describe-db-instances --db-instance-identifier "${rds}" \
    --query 'DBInstances[0].DBInstanceStatus' --output text 2>&1)"; then
    abortar_preparo "o RDS ${rds} existe (estado ${retorno}), e o limite de instâncias RDS do plano gratuito não comporta os dois ambientes ligados." \
      "ops/ambiente.sh desligar ${ambiente_do_rds}, espere o RDS sumir e rode de novo."
  fi
  if [[ "${retorno}" != *DBInstanceNotFound* ]]; then
    echo "Falha ao conferir o RDS ${rds}: ${retorno}" >&2
    exit 1
  fi
  echo "  RDS ${rds} não existe."
}

# Pré-voo do `ligar`, antes do apply, para não criar nada que cobra e só então descobrir que falta
# segredo ou que a AWS recusa a instância: o outro ambiente sem RDS e os três segredos do ambiente.
pre_voo() {
  local ambiente="$1" outro
  if [[ "${ambiente}" == "prod" ]]; then
    outro="homologacao"
  else
    outro="prod"
  fi
  echo
  echo "== Pré-voo: ${outro} sem RDS, senha do Airflow e segredos da source 1 de ${ambiente} =="
  conferir_rds_ausente "${outro}-airflow" "${outro}"
  conferir_rds_ausente "${outro}-source1-replica" "${outro}"
  conferir_segredo "${ambiente}-airflow-senha" "a senha do Airflow de ${ambiente} (AIRFLOW_SENHA_* do .env)"
  echo "  ${ambiente}-airflow-senha tem valor."
  conferir_segredo "${ambiente}-source1-leitor" "a senha do usuário leitor da source 1 de ${ambiente} (só letras e números)"
  echo "  ${ambiente}-source1-leitor tem valor."
  conferir_segredo "${ambiente}-source1-mestre" "a senha do usuário mestre da réplica da source 1 de ${ambiente} (só letras e números, 16 caracteres ou mais)"
  echo "  ${ambiente}-source1-mestre tem valor."
}

# Resume o plano salvo (primeiro argumento, o caminho do JSON de `terraform show
# -json`): quantos recursos criar, alterar, destruir e substituir, e as destruições
# fora da lista esperada da ação (segundo argumento, ligar ou desligar). Um recurso
# substituído conta como substituição, e não como criação nem destruição. Lista
# esperada do `desligar`: o Airflow, o fluxo, a extração, o NAT e a rota dele, e tudo o que mora no módulo
# da réplica (o RDS, os grupos de segurança, o cluster e a task definition do semeio, os papéis e o log). No
# `ligar`, só a substituição de task definition e de serviço ECS é esperada (o digest novo entra no
# contêiner, e o endereço novo do RDS entra na extração); qualquer outra destruição é destacada.
resumir_plano() {
  local json="$1" acao_do_resumo="$2"
  jq -r --arg acao "${acao_do_resumo}" '
    def esperado_no_desligar:
      test("^module\\.(airflow|fluxo|extracao|source1_replica)\\[")
      or test("^module\\.rede\\.aws_(nat_gateway\\.this|route\\.privada_saida)\\[");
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

# Depois de começar um apply, uma falha (ou um cancelamento) deixa o ambiente como está, e o NAT e os RDS que
# já nasceram cobram: diz isso e o que fazer, em vez de sair em silêncio. O ambiente entra em `tocados` antes
# do apply, porque um apply que falha no meio já criou parte do que cobra, e sai dali quando o apply termina,
# para o aviso cobrir só o apply em andamento. Os que terminaram ficam em `concluidos`.
tocados=()
concluidos=()
avisar_estado_parcial() {
  local ambiente
  if ((${#concluidos[@]} > 0)); then
    echo "Já concluído nesta execução: ${concluidos[*]}." >&2
  fi
  ((${#tocados[@]} > 0)) || return 0
  for ambiente in "${tocados[@]}"; do
    if [[ "${acao}" == "ligar" ]]; then
      echo "O apply de ${ambiente} começou e pode não ter terminado: o NAT e os RDS que ele já criou cobram por hora. Repita ops/ambiente.sh ligar ${ambiente} (converge) ou rode ops/ambiente.sh desligar ${ambiente}." >&2
    else
      echo "O apply de ${ambiente} começou e pode não ter terminado: o que sobrou dele pode estar cobrando. Repita ops/ambiente.sh desligar ${ambiente}." >&2
    fi
  done
}
trap 'avisar_estado_parcial' ERR

# Roda init, plano, resumo e apply da raiz de um ambiente. Os três primeiros argumentos são o número do
# passo, o ambiente e a ação; o resto são os -var.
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
  tocados+=("${ambiente}")
  terraform -chdir="${dir}" apply -input=false "${plano}"
  concluidos+=("${ambiente}")
  tocados=()
}

painel_inicial

# Os quatro interruptores do ambiente andam juntos num só apply, para o plano nunca ligar o Airflow sem o NAT
# nem a réplica sem o ambiente: todos true no ligar e todos false no desligar.
if [[ "${acao}" == "ligar" ]]; then
  valor="true"
  pre_voo "${alvo}"
else
  valor="false"
fi

passo=0
for ambiente in "${ambientes[@]}"; do
  passo=$((passo + 1))
  aplicar "${passo}" "${ambiente}" "${acao}" \
    -var="nat_${ambiente}_ligado=${valor}" \
    -var="airflow_${ambiente}_ligado=${valor}" \
    -var="airflow_servico_${ambiente}_ligado=${valor}" \
    -var="replica_${ambiente}_ligada=${valor}"
done

echo
if [[ "${acao}" == "ligar" ]]; then
  echo "Ambiente ${alvo} ligado. A réplica da source 1 está vazia: quando quiser enchê-la, rode ops/semear-source1.sh --ambiente ${alvo} --data AAAA-MM-DD."
  echo "Lembre de rodar ops/ambiente.sh desligar ${alvo} ao terminar."
else
  echo "Desligado: ${ambientes[*]}. As imagens do ECR continuam lá."
fi

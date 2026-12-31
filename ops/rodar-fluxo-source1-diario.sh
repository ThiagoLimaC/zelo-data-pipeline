#!/usr/bin/env bash
# Roda a DAG `fluxo_source1_diario` (extração, qualidade, dbt e estado da source 1) numa data e espera o fim. O
# desenvolvedor roda este roteiro com as credenciais da AWS; a IA nunca o executa.
#
# Uso: ops/rodar-fluxo-source1-diario.sh <prod|homologacao> AAAA-MM-DD
#
# A DAG não semeia a réplica: ela extrai o que a réplica guarda agora e grava com a data informada. Antes, semeie o
# estado da data (ops/semear-source1.sh).
#
# O que faz: abre o túnel do ECS Exec até a API do Airflow do ambiente (ops/airflow-ui.sh), pega um token,
# tira a DAG da pausa, dispara uma execução com `conf.data` (que vira `params.data`) e acompanha até o fim.
#
# Túnel: se a porta já responde, o roteiro aborta com 2, porque não sabe de que ambiente é o túnel aberto. Para
# reaproveitar um túnel aberto à mão com ops/airflow-ui.sh, passe REUTILIZAR_TUNEL=<ambiente> igual ao argumento.
#
# Espera: o padrão é 3600 s. Se a espera estoura, o roteiro sai com 3: a DAG segue rodando no Airflow, e isso não é
# falha dela.
#
# Sai com 0 só se a execução termina em `success`. A execução falha quando uma tarefa falha ou quando a source fica
# `atrasada`, depois de o estado ser gravado.
# Códigos de saída: 0 sucesso, 1 falha da DAG ou do acesso, 2 uso ou túnel, 3 estouro da espera.
#
# Precisa do `.env` na raiz, com AIRFLOW_SENHA_<AMBIENTE> (AIRFLOW_SENHA_PROD ou AIRFLOW_SENHA_HOMOLOGACAO) e,
# opcionalmente, AIRFLOW_USUARIO (padrão admin). Requisitos: AWS CLI v2, session-manager-plugin, curl e jq. O
# ambiente tem de estar ligado (ops/ambiente.sh ligar).
#
# Variáveis opcionais: PORTA_LOCAL (padrão 8080), ESPERA_MAXIMA em segundos e REUTILIZAR_TUNEL (ambiente do túnel já
# aberto).
set -euo pipefail

REGIAO="us-east-2"
DAG="fluxo_source1_diario"
INTERVALO=15

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"

# O date -d aceita datas fora da forma canônica; a volta a ela barra as que não são de calendário.
if (($# != 2)) || [[ ! "$1" =~ ^(prod|homologacao)$ ]] ||
  [[ ! "$2" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || [[ "$(date -d "$2" +%F 2>/dev/null)" != "$2" ]]; then
  echo "Uso: ops/rodar-fluxo-source1-diario.sh <prod|homologacao> AAAA-MM-DD" >&2
  exit 2
fi
ambiente="$1"
data="$2"

# O .env entra por `source`, em tempo de execução: o valor nunca passa pela IA.
if [[ ! -f .env ]]; then
  echo "Falta o arquivo .env na raiz do repositório." >&2
  exit 1
fi
set -a
# shellcheck source=/dev/null
source .env
set +a
export AWS_DEFAULT_REGION="${REGIAO}"

# A senha é de cada ambiente, sem reserva, para a senha de um nunca ser tentada no outro.
nome_senha="AIRFLOW_SENHA_${ambiente^^}"
if [[ -z "${!nome_senha:-}" ]]; then
  echo "Falta ${nome_senha} no .env." >&2
  exit 1
fi
AIRFLOW_SENHA="${!nome_senha}"
usuario="${AIRFLOW_USUARIO:-admin}"
porta="${PORTA_LOCAL:-8080}"
espera_maxima="${ESPERA_MAXIMA:-3600}"

for ferramenta in aws session-manager-plugin curl jq; do
  if ! command -v "${ferramenta}" >/dev/null 2>&1; then
    echo "Falta o comando ${ferramenta} no PATH." >&2
    exit 1
  fi
done

base="http://localhost:${porta}"

# Porta ocupada por uma API que responde: disparar a DAG no ambiente errado é o risco, então só reaproveita com
# REUTILIZAR_TUNEL igual ao argumento. O túnel aberto aqui roda em segundo plano e cai junto com o roteiro.
tunel=""
if curl -sf "${base}/api/v2/monitor/health" >/dev/null 2>&1; then
  if [[ "${REUTILIZAR_TUNEL:-}" != "${ambiente}" ]]; then
    echo "A porta ${porta} já tem uma API do Airflow respondendo, e não sei de que ambiente ela é." >&2
    echo "Feche o túnel, use outra PORTA_LOCAL, ou, se ele é do ambiente ${ambiente}, rode com REUTILIZAR_TUNEL=${ambiente}." >&2
    exit 2
  fi
  echo "API do Airflow já responde em ${base}: reaproveitando o túnel aberto, declarado de ${ambiente}."
else
  ops/airflow-ui.sh "${ambiente}" "${porta}" >/dev/null &
  tunel=$!
fi
cabecalho=""
limpar() {
  [[ -z "${tunel}" ]] || kill "${tunel}" 2>/dev/null || true
  [[ -z "${cabecalho}" ]] || rm -f "${cabecalho}"
}
trap limpar EXIT

echo "Esperando a API do Airflow em ${base}..."
pronto=0
for _ in $(seq 1 30); do
  if curl -sf "${base}/api/v2/monitor/health" >/dev/null 2>&1; then
    pronto=1
    break
  fi
  sleep 2
done
if ((pronto == 0)); then
  echo "A API do Airflow não respondeu: o ambiente está ligado e o serviço em 1?" >&2
  exit 1
fi

# O jq lê usuário e senha do ambiente e o curl lê o JSON por stdin: nenhum dos dois aparece na lista de processos.
export AIRFLOW_USUARIO="${usuario}" AIRFLOW_SENHA
# -S mostra o motivo (por exemplo HTTP 401) em vez de sair calado por causa do `set -e`.
token="$(jq -n '{username: env.AIRFLOW_USUARIO, password: env.AIRFLOW_SENHA}' |
  curl -sSf -X POST "${base}/auth/token" -H 'Content-Type: application/json' -d @- | jq -r '.access_token')" || token=""
if [[ -z "${token}" || "${token}" == "null" ]]; then
  echo "Não consegui o token do Airflow: confira AIRFLOW_USUARIO e ${nome_senha} (a senha gerada muda a cada novo contêiner do api-server)." >&2
  exit 1
fi

# O token vai por arquivo de cabeçalho, também fora da lista de processos.
cabecalho="$(mktemp)"
printf 'Authorization: Bearer %s\n' "${token}" >"${cabecalho}"
api() {
  local metodo="$1" caminho="$2" corpo="${3:-}"
  if [[ -n "${corpo}" ]]; then
    curl -sSf -X "${metodo}" "${base}/api/v2${caminho}" -H "@${cabecalho}" -H 'Content-Type: application/json' -d "${corpo}"
  else
    curl -sSf -X "${metodo}" "${base}/api/v2${caminho}" -H "@${cabecalho}"
  fi
}

# A DAG nasce pausada (padrão do Airflow); sem tirar a pausa, a execução ficaria na fila.
api PATCH "/dags/${DAG}" '{"is_paused": false}' >/dev/null

corpo="$(jq -n --arg data "${data}" '{logical_date: null, conf: {data: $data}}')"
execucao="$(api POST "/dags/${DAG}/dagRuns" "${corpo}" | jq -r '.dag_run_id')"
if [[ -z "${execucao}" || "${execucao}" == "null" ]]; then
  echo "O Airflow não aceitou a execução da DAG ${DAG}." >&2
  exit 1
fi
echo "Execução ${execucao} (data ${data}) disparada."

inicio="${SECONDS}"
while :; do
  estado="$(api GET "/dags/${DAG}/dagRuns/${execucao}" | jq -r '.state')" || {
    echo "Falha ao consultar a execução ${execucao} no Airflow (rede ou token). A DAG segue rodando: veja a UI." >&2
    exit 1
  }
  echo "[$((SECONDS - inicio))s] estado: ${estado}"
  case "${estado}" in
    success)
      echo "DAG ${DAG} concluída."
      exit 0
      ;;
    failed)
      echo "A execução falhou. Tarefas que não passaram:" >&2
      api GET "/dags/${DAG}/dagRuns/${execucao}/taskInstances" |
        jq -r '.task_instances[] | select(.state != "success") | "  \(.task_id): \(.state)"' >&2
      exit 1
      ;;
  esac
  if ((SECONDS - inicio > espera_maxima)); then
    echo "Passou de ${espera_maxima}s sem terminar. A DAG segue rodando no Airflow: confira a execução ${execucao} na interface." >&2
    exit 3
  fi
  sleep "${INTERVALO}"
done

#!/usr/bin/env bash
# Roda uma DAG do fluxo sintético e espera o fim: `fluxo_sintetico` (extração, qualidade e dbt do dia, o padrão) ou
# `fechar_mes_sintetico` (fechamento do mês, com reexecução e comparação). O desenvolvedor roda este roteiro com as
# credenciais da AWS; a IA nunca o executa.
#
# Uso: [DAG=<fluxo_sintetico|fechar_mes_sintetico>] ops/rodar-fluxo-sintetico.sh <ambiente> AAAA-MM-DD
#   O ambiente é prod ou homologacao. Para `fechar_mes_sintetico` a data tem de ser o último dia de um mês já
#   terminado (por exemplo 2026-10-31): a fase de cópia recusa qualquer outra, para não gravar um mês parcial como v1,
#   que fica travada pela retenção do ambiente (5 anos em prod, 7 dias na homologação). O roteiro confere o último
#   dia do mês antes de disparar; a recusa de mês ainda não terminado é da tarefa. Para `fluxo_sintetico` vale qualquer data.
#
# O que faz: abre o túnel do ECS Exec até a API do Airflow do ambiente (ops/airflow-ui.sh), ou reaproveita um já
# aberto na mesma porta, pega um token,
# tira a DAG da pausa, dispara uma execução com `conf.data` (que vira `params.data`) e acompanha até o fim.
# A data é o parâmetro de processamento e, no fechamento, o mês dela é o do fechamento (guidelines, regra 1).
#
# Sai com 0 só se a execução termina em `success`. No fechamento, isso quer dizer que a reexecução do mês reproduziu
# a cópia (contagem e soma de hash por nível), a contagem por arquivo do `COPY INTO` bateu com a da tabela e a
# retenção de cada objeto está conferida. Se a comparação falha, a DAG falha e a cópia é descartada, sem objeto
# travado.
#
# Precisa do `.env` na raiz, com AIRFLOW_SENHA_<AMBIENTE> (AIRFLOW_SENHA_PROD ou
# AIRFLOW_SENHA_HOMOLOGACAO: a senha do usuário do Airflow daquele ambiente, que o gerenciador de
# autenticação simples grava no log do api-server na primeira subida; cada ambiente tem a sua, e não
# há senha única de reserva) e, opcionalmente, AIRFLOW_USUARIO (padrão admin). Requisitos: AWS CLI v2,
# session-manager-plugin, curl e jq. O ambiente tem de estar ligado (ops/ambiente.sh ligar).
#
# Variáveis opcionais: PORTA_LOCAL (padrão 8080), ESPERA_MAXIMA em segundos (padrão 3600).
set -euo pipefail

REGIAO="us-east-2"
DAG="${DAG:-fluxo_sintetico}"
INTERVALO=15

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"

if (($# != 2)) || [[ ! "$1" =~ ^(prod|homologacao)$ ]] ||
  [[ ! "$2" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || ! date -d "$2" >/dev/null 2>&1; then
  echo "Uso: [DAG=<fluxo_sintetico|fechar_mes_sintetico>] ops/rodar-fluxo-sintetico.sh <prod|homologacao> AAAA-MM-DD" >&2
  exit 2
fi
ambiente="$1"
data="$2"

if [[ ! "${DAG}" =~ ^(fluxo_sintetico|fechar_mes_sintetico)$ ]]; then
  echo "DAG inválida: use fluxo_sintetico ou fechar_mes_sintetico." >&2
  exit 2
fi
# O fechamento só vale no último dia do mês: confere aqui, antes de abrir o túnel, em vez de falhar na DAG.
if [[ "${DAG}" == "fechar_mes_sintetico" && "$(date -d "${data} + 1 day" +%d)" != "01" ]]; then
  echo "Para fechar_mes_sintetico a data tem de ser o último dia do mês (${data} não é)." >&2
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
export AWS_DEFAULT_REGION="${REGIAO}"

# A senha é de cada ambiente, sem reserva: uma AIRFLOW_SENHA solta no .env não vale, para a senha
# de um ambiente nunca ser tentada no outro.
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

# Se a API já responde na porta (túnel aberto à mão com ops/airflow.sh), reaproveita-o em vez de abrir outro. Confira
# que o túnel aberto é do mesmo ambiente: a senha é de cada ambiente, então um túnel de outro ambiente falha no token.
# Sem túnel prévio, o túnel roda em segundo plano e cai junto com este roteiro.
tunel=""
if curl -sf "${base}/api/v2/monitor/health" >/dev/null 2>&1; then
  echo "API do Airflow já responde em ${base}: reaproveitando o túnel aberto."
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
    echo "Passou de ${espera_maxima}s sem terminar: confira a execução ${execucao} na interface." >&2
    exit 1
  fi
  sleep "${INTERVALO}"
done

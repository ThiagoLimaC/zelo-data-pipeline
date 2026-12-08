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
# O que faz: abre o túnel do ECS Exec até a API do Airflow do ambiente (ops/airflow-ui.sh), pega um token,
# tira a DAG da pausa, dispara uma execução com `conf.data` (que vira `params.data`) e acompanha até o fim.
# A data é o parâmetro de processamento e, no fechamento, o mês dela é o do fechamento (guidelines, regra 1).
# No `fluxo_sintetico`, o `conf` leva também `semente` e `somente_extracao`.
#
# Túnel: se a porta já responde, o roteiro aborta com 2, porque não sabe de que ambiente é o túnel aberto. Para
# reaproveitar um túnel aberto à mão com ops/airflow.sh, passe REUTILIZAR_TUNEL=<ambiente> igual ao argumento.
#
# Espera: o padrão é 3600 s no `fluxo_sintetico` e 10800 s no `fechar_mes_sintetico` (o fechamento de 17 dias levou
# 70 min). Se a espera estoura, o roteiro sai com 3: a DAG segue rodando no Airflow, e isso não é falha dela.
#
# Sai com 0 só se a execução termina em `success`. No fechamento, isso quer dizer que a reexecução do mês reproduziu
# a cópia (contagem e soma de hash por nível), a contagem por arquivo do `COPY INTO` bateu com a da tabela e a
# retenção de cada objeto está conferida. Se a comparação falha, a DAG falha e a cópia é descartada, sem objeto
# travado. Atenção: rodar o fechamento de novo depois dessa falha passa por construção, porque a tabela viva já
# tem o resultado novo e a reexecução reproduz a si mesma. Antes de rodar de novo, entenda a causa da divergência.
# Códigos de saída: 0 sucesso, 1 falha da DAG ou do acesso, 2 uso ou túnel, 3 estouro da espera.
#
# Precisa do `.env` na raiz, com AIRFLOW_SENHA_<AMBIENTE> (AIRFLOW_SENHA_PROD ou
# AIRFLOW_SENHA_HOMOLOGACAO: a senha do usuário do Airflow daquele ambiente, que o gerenciador de
# autenticação simples grava no log do api-server na primeira subida; cada ambiente tem a sua, e não
# há senha única de reserva) e, opcionalmente, AIRFLOW_USUARIO (padrão admin). Requisitos: AWS CLI v2,
# session-manager-plugin, curl e jq. O ambiente tem de estar ligado (ops/ambiente.sh ligar).
#
# Variáveis opcionais: PORTA_LOCAL (padrão 8080), ESPERA_MAXIMA em segundos (manda sobre o padrão da DAG),
# REUTILIZAR_TUNEL (ambiente do túnel já aberto), e, só no `fluxo_sintetico`, SEMENTE (padrão 7) e
# SOMENTE_EXTRACAO (0 ou 1, padrão 0): com 1, a DAG para depois da extração.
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

semente="${SEMENTE:-7}"
somente_extracao="${SOMENTE_EXTRACAO:-0}"
if [[ ! "${semente}" =~ ^(0|[1-9][0-9]*)$ ]] || [[ ! "${somente_extracao}" =~ ^[01]$ ]]; then
  echo "SEMENTE tem de ser um inteiro não negativo, sem zero à esquerda, e SOMENTE_EXTRACAO, 0 ou 1." >&2
  exit 2
fi
if [[ "${DAG}" == "fechar_mes_sintetico" && (-n "${SEMENTE:-}" || "${somente_extracao}" == "1") ]]; then
  echo "SEMENTE e SOMENTE_EXTRACAO valem só para o fluxo_sintetico." >&2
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
# O fechamento reexecuta o mês inteiro e é bem mais lento que o fluxo de um dia.
if [[ "${DAG}" == "fechar_mes_sintetico" ]]; then
  espera_padrao=10800
else
  espera_padrao=3600
fi
espera_maxima="${ESPERA_MAXIMA:-${espera_padrao}}"

for ferramenta in aws session-manager-plugin curl jq; do
  if ! command -v "${ferramenta}" >/dev/null 2>&1; then
    echo "Falta o comando ${ferramenta} no PATH." >&2
    exit 1
  fi
done

base="http://localhost:${porta}"

# Porta ocupada por uma API que responde: o roteiro não sabe de que ambiente ela é, e disparar a DAG no ambiente
# errado é o risco. Só reaproveita com REUTILIZAR_TUNEL=<ambiente> igual ao argumento; sem isso, aborta.
# Sem túnel prévio, o túnel roda em segundo plano e cai junto com este roteiro.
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

if [[ "${DAG}" == "fluxo_sintetico" ]]; then
  corpo="$(jq -n --arg data "${data}" --argjson semente "${semente}" --argjson somente "$((somente_extracao))" \
    '{logical_date: null, conf: {data: $data, semente: $semente, somente_extracao: ($somente == 1)}}')"
else
  corpo="$(jq -n --arg data "${data}" '{logical_date: null, conf: {data: $data}}')"
fi
execucao="$(api POST "/dags/${DAG}/dagRuns" "${corpo}" | jq -r '.dag_run_id')"
if [[ -z "${execucao}" || "${execucao}" == "null" ]]; then
  echo "O Airflow não aceitou a execução da DAG ${DAG}." >&2
  exit 1
fi
echo "Execução ${execucao} (data ${data}) disparada."
[[ "${DAG}" != "fluxo_sintetico" ]] || echo "Semente ${semente}, somente extração: ${somente_extracao}."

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
      if [[ "${DAG}" == "fechar_mes_sintetico" ]]; then
        echo "Não rode o fechamento de novo sem entender a divergência: a tabela viva já tem o resultado novo, e a nova execução passa por construção." >&2
      fi
      exit 1
      ;;
  esac
  if ((SECONDS - inicio > espera_maxima)); then
    echo "Passou de ${espera_maxima}s sem terminar. A DAG segue rodando no Airflow: confira a execução ${execucao} na interface." >&2
    exit 3
  fi
  sleep "${INTERVALO}"
done

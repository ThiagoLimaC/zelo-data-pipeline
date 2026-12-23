#!/usr/bin/env bash
# Roda a qualidade da source 1 de um ambiente sobre uma partição já extraída (ops/extrair-source1.sh): o Soda mede a
# bruta, os reprovados e os rejeitados vão à quarentena `SOURCE1_*`, a medição é registrada e o limite de rejeitados
# vai ao log sem abortar. Reexecutar com a mesma data refaz a quarentena e a medição daquela partição. Toda data
# extraída de novo precisa passar por aqui antes do fechamento (ops/limite-fechamento.sh).
# O desenvolvedor roda este roteiro com as credenciais da AWS; a IA nunca o executa.
#
# Uso: ops/qualidade-source1.sh --ambiente prod|homologacao --data AAAA-MM-DD [--sim]
#   --sim  pula só a pergunta antes de disparar a tarefa.
set -Eeuo pipefail
umask 077

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"
# shellcheck source=ops/tarefa-do-fluxo.sh
source ops/tarefa-do-fluxo.sh

uso() {
  echo "Uso: ops/qualidade-source1.sh --ambiente prod|homologacao --data AAAA-MM-DD [--sim]" >&2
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
# O date -d aceita "tomorrow" e datas fora do calendário; a volta à forma canônica barra os dois.
if [[ ! "${data}" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || [[ "$(date -d "${data}" +%F 2>/dev/null)" != "${data}" ]]; then
  echo "Data inválida: use AAAA-MM-DD, uma data de calendário." >&2
  exit 2
fi

preparar
echo "== Pré-voo: NAT e chave de qualidade de ${ambiente} =="
conferir_preparo "${ambiente}"
disparar "${ambiente}" qualidade_source1 "$(jq -nc --arg d "${data}" '["--data", $d]')" \
  "Qualidade da source 1 de ${ambiente} na data ${data}: refaz a quarentena e a medição dessa partição" "${sim}"

#!/usr/bin/env bash
# Confere o limite de rejeitados do fechamento de um mês: conta, por regra, os rejeitados dos lotes que valem no
# fechamento de cada source e sai com erro se o mês não pode fechar, por lote ou medição de qualidade ausente ou por
# regra acima do limite (o log lista todos os casos). Não apaga nem grava dado; só atualiza os metadados das tabelas
# externas. Antes dele, cada lote que conta precisa ter passado pela qualidade (ops/qualidade-source1.sh); em carga em
# `foto`, como a source 1, conta o lote do último dia do mês.
# O desenvolvedor roda este roteiro com as credenciais da AWS; a IA nunca o executa.
#
# Uso: ops/limite-fechamento.sh --ambiente prod|homologacao --mes AAAA-MM --contratos source1[,outra] [--sim]
#   --contratos  as sources que entram no fechamento, separadas por vírgula.
#   --sim        pula só a pergunta antes de disparar a tarefa.
set -Eeuo pipefail
umask 077

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"
# shellcheck source=ops/tarefa-do-fluxo.sh
source ops/tarefa-do-fluxo.sh

uso() {
  echo "Uso: ops/limite-fechamento.sh --ambiente prod|homologacao --mes AAAA-MM --contratos source1[,outra] [--sim]" >&2
  exit 2
}

sim=0
mes=""
contratos=""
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
    --mes)
      (($# >= 2)) || uso
      mes="${2}"
      shift 2
      ;;
    --contratos)
      (($# >= 2)) || uso
      contratos="${2}"
      shift 2
      ;;
    *) uso ;;
  esac
done
case "${ambiente}" in
  prod | homologacao) ;;
  *) uso ;;
esac
[[ "${mes}" =~ ^[0-9]{4}-(0[1-9]|1[0-2])$ ]] || uso
[[ "${contratos}" =~ ^[a-z][a-z0-9_]*(,[a-z][a-z0-9_]*)*$ ]] || uso

preparar
echo "== Pré-voo: NAT e chave de qualidade de ${ambiente} =="
conferir_preparo "${ambiente}"
disparar "${ambiente}" limite_fechamento \
  "$(jq -nc --arg m "${mes}" --arg c "${contratos}" '["--mes", $m, "--contratos"] + ($c | split(","))')" \
  "Limite de rejeitados do fechamento de ${mes} em ${ambiente}, sources ${contratos}" "${sim}"

#!/usr/bin/env bash
# Roda o `dbt build` da source 1 de um ambiente sobre uma data já extraída e qualificada (ops/extrair-source1.sh e
# ops/qualidade-source1.sh): histórico, fatos, dimensões, N1 e N0, com os testes de dado. Fora de prod, roda também os
# testes unitários. O dia que falhar tem de ser reexecutado, mesmo com dias posteriores já processados.
# O desenvolvedor roda este roteiro com as credenciais da AWS; a IA nunca o executa.
#
# Uso: ops/transformar-source1.sh --ambiente prod|homologacao --data AAAA-MM-DD [--reconstruir] [--sim]
#   --reconstruir  apaga e refaz as tabelas da source 1 lendo tudo até a data: use o último dia processado, senão
#                  os dias posteriores saem das tabelas.
#   --sim          pula só a pergunta antes de disparar a tarefa.
set -Eeuo pipefail
umask 077

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"
# shellcheck source=ops/tarefa-do-fluxo.sh
source ops/tarefa-do-fluxo.sh

uso() {
  echo "Uso: ops/transformar-source1.sh --ambiente prod|homologacao --data AAAA-MM-DD [--reconstruir] [--sim]" >&2
  exit 2
}

# Na saída com erro, depois do pré-voo: sem a reexecução, o histórico fica sem o dia e nenhum teste acusa.
avisar_dia_pendente() {
  local codigo=$?
  ((codigo == 0)) && return
  echo "A data ${data} não terminou: rode de novo com a mesma data e as mesmas opções, mesmo que dias posteriores já tenham sido processados." >&2
}

sim=0
reconstruir=0
data=""
ambiente=""
while (($# > 0)); do
  case "${1}" in
    --sim)
      sim=1
      shift
      ;;
    --reconstruir)
      reconstruir=1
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

# Sem cor, para o filtro do log casar as linhas do dbt.
argumentos=(build --no-use-colors --select tag:source1 --vars "{data_processamento: '${data}'}")
o_que="dbt build da source 1 de ${ambiente} na data ${data}"
# Os testes unitários criam objetos de prova no warehouse; em prod só rodam os modelos e os testes de dado.
if [[ "${ambiente}" == "prod" ]]; then
  argumentos+=(--exclude-resource-type unit_test)
fi
if ((reconstruir)); then
  argumentos+=(--full-refresh)
  o_que+=", RECONSTRUINDO as tabelas com tudo até essa data (dias posteriores saem delas)"
fi
# As linhas de resultado do dbt, sem o detalhe do erro, que fica só no CloudWatch.
filtro='[0-9]+ of [0-9]+ (ERROR|FAIL|WARN) |Done\. PASS=|Completed |(Failure|Error|Warning) in '

preparar
echo "== Pré-voo: NAT e chave do dbt de ${ambiente} =="
conferir_preparo "${ambiente}" dbt-chave
trap avisar_dia_pendente EXIT
disparar "${ambiente}" dbt "$(jq -nc '$ARGS.positional' --args -- "${argumentos[@]}")" "${o_que}" "${sim}" "${filtro}"

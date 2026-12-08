#!/usr/bin/env bash
# Reextrai um dia do fluxo sintético com uma semente e para depois da extração: a qualidade e o dbt ficam `skipped`.
# O desenvolvedor roda este roteiro com as credenciais da AWS; a IA nunca o executa.
#
# Uso: ops/reextrair-dia.sh <prod|homologacao> AAAA-MM-DD --semente N
#   Serve para provocar uma divergência de propósito, com uma semente diferente da que gravou a viva. Rodar o fluxo
#   inteiro refaria a viva e não divergiria: por isso a DAG roda só até a extração.
#
# Só fixa SOMENTE_EXTRACAO e a semente e delega a ops/rodar-fluxo-sintetico.sh, que tem o túnel, o token, a espera e
# as exigências do .env (e as variáveis REUTILIZAR_TUNEL, PORTA_LOCAL e ESPERA_MAXIMA). Os códigos de saída são os dele:
# 0 sucesso, 1 falha da DAG ou do acesso, 2 uso ou túnel, 3 estouro da espera (a DAG segue rodando).
set -euo pipefail

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if (($# != 4)) || [[ "$3" != "--semente" ]] || [[ ! "$4" =~ ^(0|[1-9][0-9]*)$ ]]; then
  echo "Uso: ops/reextrair-dia.sh <prod|homologacao> AAAA-MM-DD --semente N" >&2
  exit 2
fi

DAG="fluxo_sintetico" SOMENTE_EXTRACAO=1 SEMENTE="$4" exec "${raiz}/ops/rodar-fluxo-sintetico.sh" "$1" "$2"

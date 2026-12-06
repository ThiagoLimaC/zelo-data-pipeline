#!/usr/bin/env bash
# Roda a DAG `fechar_mes_sintetico` (copia o mês, reexecuta na tabela viva, compara e só então trava) e espera o fim.
# O desenvolvedor roda este roteiro com as credenciais da AWS; a IA nunca o executa.
#
# Uso: ops/fechar-mes-sintetico.sh <prod|homologacao> AAAA-MM-DD
#   A data tem de ser o último dia de um mês já terminado (por exemplo 2026-10-31).
#
# Só fixa a DAG e delega a ops/rodar-fluxo-sintetico.sh, que tem o túnel, o token, a espera e as exigências do .env.
# Sai com 0 só se a execução termina em `success`: a reexecução reproduziu a cópia e a retenção está conferida.
# Se a comparação falha, a DAG falha, a cópia é descartada sem objeto travado e o roteiro sai com 1.
set -euo pipefail

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if (($# != 2)); then
  echo "Uso: ops/fechar-mes-sintetico.sh <prod|homologacao> AAAA-MM-DD" >&2
  exit 2
fi

DAG="fechar_mes_sintetico" exec "${raiz}/ops/rodar-fluxo-sintetico.sh" "$@"

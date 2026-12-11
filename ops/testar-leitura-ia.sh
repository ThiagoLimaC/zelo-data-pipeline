#!/usr/bin/env bash
# Confere, na AWS real, que o usuário só de leitura do agente de IA lê o que deve e é barrado no resto.
# O desenvolvedor roda este roteiro depois do apply e cola a saída no PR; a IA nunca o executa.
#
# Uso: ops/testar-leitura-ia.sh prod|homologacao
#
# As credenciais do agente entram por variável de ambiente, e o roteiro nunca as imprime:
#   IA_AWS_ACCESS_KEY_ID e IA_AWS_SECRET_ACCESS_KEY (a chave do output `chave_ia` da raiz do ambiente,
#   lida com `terraform output` fora da sessão da IA).
# O roteiro ignora o perfil e qualquer token de sessão do desenvolvedor, para que o teste valha para a
# chave do agente e não para uma credencial mais ampla.
#
# Só imprime PASSOU ou FALHOU por verificação, sem a saída dos comandos (ela pode ter dado). Um teste que
# deve ser barrado só passa com AccessDenied: outro erro (rede, nome errado) aparece como FALHOU. Os testes
# de escrita usam o bucket de entrada, que não tem Object Lock: se a escrita fosse permitida por engano,
# o objeto de teste poderia ser apagado, o que não vale para a bruta nem para o mês fechado. Se algum teste de
# escrita aparecer como "funcionou", apague leitura-ia-teste-nao-deve-existir da entrada com o seu perfil
# (o agente não consegue apagá-lo; o objeto some sozinho em 7 dias).
set -Eeuo pipefail
umask 077

REGIAO="us-east-2"

(($# == 1)) || {
  echo "Uso: ops/testar-leitura-ia.sh prod|homologacao" >&2
  exit 2
}
ambiente="${1}"
[[ "${ambiente}" == "prod" || "${ambiente}" == "homologacao" ]] || {
  echo "Ambiente inválido: use prod ou homologacao." >&2
  exit 2
}

: "${IA_AWS_ACCESS_KEY_ID:?Defina IA_AWS_ACCESS_KEY_ID com o id da chave do agente.}"
: "${IA_AWS_SECRET_ACCESS_KEY:?Defina IA_AWS_SECRET_ACCESS_KEY com o segredo da chave do agente.}"

unset AWS_PROFILE AWS_SESSION_TOKEN AWS_SECURITY_TOKEN AWS_DEFAULT_PROFILE AWS_REGION \
  AWS_ROLE_ARN AWS_WEB_IDENTITY_TOKEN_FILE
export AWS_ACCESS_KEY_ID="${IA_AWS_ACCESS_KEY_ID}"
export AWS_SECRET_ACCESS_KEY="${IA_AWS_SECRET_ACCESS_KEY}"
export AWS_DEFAULT_REGION="${REGIAO}"
export AWS_PAGER=""

falhas=0

# Saída e erro dos comandos ficam em arquivo temporário e nunca vão ao terminal.
saida="$(mktemp)"
arquivo_de_teste="$(mktemp)"
trap 'rm -f "${saida}" "${arquivo_de_teste}"' EXIT

deve_passar() {
  local nome="${1}"
  shift
  if "$@" >"${saida}" 2>&1; then
    echo "PASSOU  ${nome}"
  else
    echo "FALHOU  ${nome} (deveria funcionar)"
    falhas=$((falhas + 1))
  fi
}

deve_falhar() {
  local nome="${1}"
  shift
  if "$@" >"${saida}" 2>&1; then
    echo "FALHOU  ${nome} (deveria ser barrado e funcionou)"
    falhas=$((falhas + 1))
  elif grep -qE "AccessDenied|not authorized|UnauthorizedOperation" "${saida}"; then
    echo "PASSOU  ${nome} (barrado)"
  else
    echo "FALHOU  ${nome} (erro que não é de permissão)"
    falhas=$((falhas + 1))
  fi
}

identidade="$(aws sts get-caller-identity --query Arn --output text)"
conta="$(cut -d: -f5 <<<"${identidade}")"
# Se a chave não for a do agente, os testes de bloqueio acusariam sem dizer a causa.
if [[ "${identidade}" != *":user/zelo-${ambiente}-ia-leitura" ]]; then
  echo "A chave não é do usuário zelo-${ambiente}-ia-leitura. Confira IA_AWS_ACCESS_KEY_ID." >&2
  exit 2
fi
bruta="zelo-${ambiente}-bruta-${conta}"
entrada="zelo-${ambiente}-entrada-${conta}"
estado="zelo-tfstate-${conta}"
grupo_de_log="${ambiente}-tarefas"

echo "Ambiente: ${ambiente}"

echo "--- Leitura, deve funcionar"
deve_passar "s3 ls da pasta dlt/ da bruta" aws s3 ls "s3://${bruta}/dlt/"
# O `--output text` imprime uma segunda linha ("None", do token de paginação): fica só a primeira.
chave_do_objeto="$(aws s3api list-objects-v2 --bucket "${bruta}" --prefix dlt/ --max-keys 1 \
  --query 'Contents[0].Key' --output text 2>/dev/null | sed -n 1p || true)"
if [[ -n "${chave_do_objeto}" && "${chave_do_objeto}" != "None" ]]; then
  deve_passar "get de um objeto de dlt/ na bruta" \
    aws s3api get-object --bucket "${bruta}" --key "${chave_do_objeto}" /dev/null
else
  echo "PULADO  get de um objeto de dlt/ na bruta (a pasta está vazia)"
fi
deve_passar "ecs describe-clusters do Airflow" aws ecs describe-clusters --clusters "${ambiente}-airflow"
deve_passar "logs filter-log-events no grupo de tarefas" \
  aws logs filter-log-events --log-group-name "${grupo_de_log}" --max-items 1
deve_passar "rds describe-db-instances" aws rds describe-db-instances
deve_passar "secretsmanager list-secrets (só metadados)" aws secretsmanager list-secrets

echo "--- Escrita e segredo, deve ser barrado"
printf 'teste' >"${arquivo_de_teste}"
deve_falhar "s3 cp para a entrada" \
  aws s3 cp "${arquivo_de_teste}" "s3://${entrada}/leitura-ia-teste-nao-deve-existir"
deve_falhar "s3 rm na entrada" aws s3 rm "s3://${entrada}/leitura-ia-teste-nao-deve-existir"
primeiro_segredo="$(aws secretsmanager list-secrets --max-results 1 --query 'SecretList[0].Name' \
  --output text 2>/dev/null | sed -n 1p || true)"
if [[ -n "${primeiro_segredo}" && "${primeiro_segredo}" != "None" ]]; then
  deve_falhar "secretsmanager get-secret-value" \
    aws secretsmanager get-secret-value --secret-id "${primeiro_segredo}"
else
  echo "PULADO  secretsmanager get-secret-value (nenhum segredo listado)"
fi
deve_falhar "ecs execute-command" \
  aws ecs execute-command --cluster "${ambiente}-airflow" --task teste --command ls --interactive
deve_falhar "leitura do bucket do estado" aws s3 ls "s3://${estado}/"

echo
if ((falhas > 0)); then
  echo "${falhas} verificação(ões) falharam."
  exit 1
fi
echo "Todas as verificações passaram."

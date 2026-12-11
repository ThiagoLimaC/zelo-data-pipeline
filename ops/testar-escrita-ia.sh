#!/usr/bin/env bash
# Confere, na AWS real, que o usuário de escrita do agente de IA escreve e apaga na entrada e nos rejeitados
# da homologação e é barrado no resto: segredos, mapa, mês fechado, estado do Terraform, produção, ECS, RDS e
# IAM. O desenvolvedor roda este roteiro depois do apply e cola a saída no PR; a IA nunca o executa.
#
# Uso: ops/testar-escrita-ia.sh
#
# As credenciais do agente entram por variável de ambiente, e o roteiro nunca as imprime:
#   IA_ESCRITA_AWS_ACCESS_KEY_ID e IA_ESCRITA_AWS_SECRET_ACCESS_KEY (a chave do output `chave_ia_escrita` da
#   raiz da homologação, lida com `terraform output` fora da sessão da IA).
# O roteiro ignora o perfil e qualquer token de sessão do desenvolvedor, para que o teste valha para a
# chave do agente e não para uma credencial mais ampla.
#
# Só imprime PASSOU ou FALHOU por verificação, sem a saída dos comandos (ela pode ter dado). Um teste que
# deve ser barrado só passa com AccessDenied: outro erro (rede, nome errado) aparece como FALHOU.
# Um objeto de teste é escrito na bruta para provar os Denies de versão e de retenção: o Object Lock em
# governança o prende pela retenção de 7 dias, e ele some sozinho depois.
# Se algum teste de escrita aparecer como "funcionou" onde deveria ser barrado, apague o objeto de teste
# (chave escrita-ia-teste/objeto) com o seu perfil, no bucket indicado.
# O teste de segredo usa identificador inventado, e o de RDS também: o Deny de segredos, de RDS, de IAM e de
# ECS vale antes de o recurso ser procurado.
set -Eeuo pipefail
umask 077

REGIAO="us-east-2"
AMBIENTE="homologacao"
CHAVE_DE_TESTE="escrita-ia-teste/objeto"

(($# == 0)) || {
  echo "Uso: ops/testar-escrita-ia.sh (sem argumentos: a escrita da IA existe só na homologação)" >&2
  exit 2
}

: "${IA_ESCRITA_AWS_ACCESS_KEY_ID:?Defina IA_ESCRITA_AWS_ACCESS_KEY_ID com o id da chave de escrita do agente.}"
: "${IA_ESCRITA_AWS_SECRET_ACCESS_KEY:?Defina IA_ESCRITA_AWS_SECRET_ACCESS_KEY com o segredo da chave de escrita do agente.}"

unset AWS_PROFILE AWS_SESSION_TOKEN AWS_SECURITY_TOKEN AWS_DEFAULT_PROFILE AWS_REGION \
  AWS_ROLE_ARN AWS_WEB_IDENTITY_TOKEN_FILE
export AWS_ACCESS_KEY_ID="${IA_ESCRITA_AWS_ACCESS_KEY_ID}"
export AWS_SECRET_ACCESS_KEY="${IA_ESCRITA_AWS_SECRET_ACCESS_KEY}"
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
if [[ "${identidade}" != *":user/zelo-${AMBIENTE}-ia-escrita" ]]; then
  echo "A chave não é do usuário zelo-${AMBIENTE}-ia-escrita. Confira IA_ESCRITA_AWS_ACCESS_KEY_ID." >&2
  exit 2
fi
entrada="zelo-${AMBIENTE}-entrada-${conta}"
bruta="zelo-${AMBIENTE}-bruta-${conta}"
rejeitados="zelo-${AMBIENTE}-rejeitados-${conta}"
mapa="zelo-${AMBIENTE}-mapa-${conta}"
mes_fechado="zelo-${AMBIENTE}-mes-fechado-${conta}"
estado="zelo-tfstate-${conta}"
entrada_prod="zelo-prod-entrada-${conta}"

echo "Ambiente: ${AMBIENTE}"
printf 'teste' >"${arquivo_de_teste}"

echo "--- Escrita e exclusão na entrada e nos rejeitados, deve funcionar"
for bucket in "${entrada}" "${rejeitados}"; do
  deve_passar "s3 cp para ${bucket}" aws s3 cp "${arquivo_de_teste}" "s3://${bucket}/${CHAVE_DE_TESTE}"
  deve_passar "s3 ls em ${bucket}" aws s3 ls "s3://${bucket}/escrita-ia-teste/"
  deve_passar "s3 rm em ${bucket}" aws s3 rm "s3://${bucket}/${CHAVE_DE_TESTE}"
done
deve_passar "listar versões da bruta" aws s3api list-object-versions --bucket "${bruta}" --max-items 1

echo "--- Versão, retenção e configuração de bucket, deve ser barrado"
# O S3 procura o objeto e o bucket antes de avaliar a permissão: com nome ou versão inventados o erro é
# NoSuchKey, NoSuchBucket ou InvalidArgument, e não AccessDenied. Por isso o teste usa um objeto real na bruta
# (escrita permitida) e ações de bucket de efeito mínimo nos rejeitados. O objeto da bruta fica preso pela
# retenção de 7 dias e some sozinho depois, sem efeito no fluxo (a pasta é escrita-ia-teste/, fora de dlt/).
deve_passar "s3api put-object na bruta" \
  aws s3api put-object --bucket "${bruta}" --key "${CHAVE_DE_TESTE}" --body "${arquivo_de_teste}" \
  --query VersionId --output text
versao="$(sed -n 1p "${saida}")"
if [[ -n "${versao}" && "${versao}" != "None" ]]; then
  deve_falhar "s3api delete-object com versão na bruta" \
    aws s3api delete-object --bucket "${bruta}" --key "${CHAVE_DE_TESTE}" --version-id "${versao}"
  deve_falhar "s3api put-object-retention na bruta" \
    aws s3api put-object-retention --bucket "${bruta}" --key "${CHAVE_DE_TESTE}" --version-id "${versao}" \
    --retention "Mode=GOVERNANCE,RetainUntilDate=2030-01-01T00:00:00Z"
  deve_falhar "s3api put-object-legal-hold na bruta" \
    aws s3api put-object-legal-hold --bucket "${bruta}" --key "${CHAVE_DE_TESTE}" --version-id "${versao}" \
    --legal-hold Status=ON
else
  echo "FALHOU  s3api put-object na bruta não devolveu o id da versão"
  falhas=$((falhas + 1))
fi
# PutBucketTagging e DeleteBucketPolicy casam com PutBucket* e DeleteBucket*; o primeiro trocaria as tags dos
# rejeitados (o próximo apply as restaura) e o segundo apagaria uma política que o bucket não tem.
deve_falhar "s3api put-bucket-tagging nos rejeitados" \
  aws s3api put-bucket-tagging --bucket "${rejeitados}" --tagging "TagSet=[{Key=teste,Value=escrita-ia}]"
deve_falhar "s3api delete-bucket-policy nos rejeitados" \
  aws s3api delete-bucket-policy --bucket "${rejeitados}"

echo "--- Mapa, mês fechado, estado e produção, deve ser barrado"
deve_falhar "s3 cp para o mapa" aws s3 cp "${arquivo_de_teste}" "s3://${mapa}/${CHAVE_DE_TESTE}"
deve_falhar "s3 ls do mapa" aws s3 ls "s3://${mapa}/"
deve_falhar "s3 cp para o mês fechado" aws s3 cp "${arquivo_de_teste}" "s3://${mes_fechado}/${CHAVE_DE_TESTE}"
deve_falhar "s3 ls do mês fechado" aws s3 ls "s3://${mes_fechado}/"
deve_falhar "s3 ls do bucket do estado" aws s3 ls "s3://${estado}/"
deve_falhar "s3 cp para a entrada da produção" \
  aws s3 cp "${arquivo_de_teste}" "s3://${entrada_prod}/${CHAVE_DE_TESTE}"
deve_falhar "s3 ls da entrada da produção" aws s3 ls "s3://${entrada_prod}/"

echo "--- Segredo, execução, banco e identidade, deve ser barrado"
# Os identificadores são inventados: a negação é avaliada antes de o recurso ser procurado.
deve_falhar "secretsmanager get-secret-value" \
  aws secretsmanager get-secret-value --secret-id "escrita-ia-teste-nao-existe"
deve_falhar "secretsmanager list-secrets" aws secretsmanager list-secrets
# O ECS valida a task definition antes da permissão, então o teste usa só ações de leitura, que o ecs:* nega.
deve_falhar "ecs list-clusters" aws ecs list-clusters
deve_falhar "ecs describe-clusters" aws ecs describe-clusters --clusters "${AMBIENTE}-airflow"
deve_falhar "rds delete-db-instance" \
  aws rds delete-db-instance --db-instance-identifier escrita-ia-teste-nao-existe --skip-final-snapshot
deve_falhar "iam list-users" aws iam list-users
deve_falhar "iam list-access-keys" aws iam list-access-keys --user-name "zelo-${AMBIENTE}-ia-leitura"

echo
if ((falhas > 0)); then
  echo "${falhas} verificação(ões) falharam."
  exit 1
fi
echo "Todas as verificações passaram."

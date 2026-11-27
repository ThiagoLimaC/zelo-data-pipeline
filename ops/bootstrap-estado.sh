#!/usr/bin/env bash
# Cria o bucket S3 do estado do Terraform (ADR 0016). Reexecutável: cada passo
# confere o que já existe. O desenvolvedor roda este roteiro com as credenciais
# da AWS; a IA nunca o executa.
#
# Uso: ops/bootstrap-estado.sh
# Depois: terraform -chdir=terraform/envs/prod init -backend-config="bucket=<nome impresso>"
#
# A criptografia padrão (SSE-S3) já vale para bucket novo, então não se configura.
set -euo pipefail

REGIAO="us-east-2"
# A região vale para todos os comandos, mesmo sem região padrão no perfil.
export AWS_DEFAULT_REGION="${REGIAO}"

conta="$(aws sts get-caller-identity --query Account --output text)"
bucket="zelo-tfstate-${conta}"

# Só um 404 significa "não existe". Credencial expirada ou 403 abortam.
if erro="$(aws s3api head-bucket --bucket "${bucket}" 2>&1)"; then
  echo "Bucket ${bucket} já existe."
elif [[ "${erro}" == *"(404)"* ]]; then
  # Fora de us-east-1, a região vai em LocationConstraint.
  aws s3api create-bucket \
    --bucket "${bucket}" \
    --region "${REGIAO}" \
    --create-bucket-configuration "LocationConstraint=${REGIAO}"
  echo "Bucket ${bucket} criado."
else
  echo "Falha ao conferir o bucket ${bucket}: ${erro}" >&2
  exit 1
fi

# Versionamento: recomendado pela HashiCorp para recuperar o estado.
aws s3api put-bucket-versioning \
  --bucket "${bucket}" \
  --versioning-configuration Status=Enabled

# Bloqueio de todo acesso público.
aws s3api put-public-access-block \
  --bucket "${bucket}" \
  --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

echo "Pronto. Use -backend-config=\"bucket=${bucket}\" no terraform init."

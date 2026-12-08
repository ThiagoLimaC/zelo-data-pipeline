#!/usr/bin/env bash
# Cria a tag producao-<hash> que aprova a promoção de uma imagem para produção. O hash são os
# 12 primeiros caracteres do commit, que a CI deu à imagem em homologacao-*. Aceita também o hash
# completo (como o graph do editor o copia) e usa só os 12 primeiros. Este roteiro confere que as duas
# imagens (airflow e tarefas) existem em homologacao-* e cria a tag, local, na main atual
# (origin/main). Ele não envia a tag: imprime o `git push` para o desenvolvedor rodar, e o
# push é o que dispara o deploy-prod.yml.
#
# O papel de produção só é assumido pelo nome da tag (producao-*), não pelo commit para o qual
# ela aponta, e o digest promovido sai do hash. Por isso a tag aponta para a main atual e o
# hash fica só no nome. O desenvolvedor roda este roteiro com as credenciais da AWS; a IA
# nunca o executa.
#
# Requisitos: AWS CLI v2 e git. Só lê o ECR (describe-images).
#
# Uso: ops/gerar-tag.sh <hash de 12 a 40 caracteres>
set -euo pipefail

REGIAO="us-east-2"
export AWS_DEFAULT_REGION="${REGIAO}"

if (($# != 1)) || [[ ! "$1" =~ ^[0-9a-f]{12,40}$ ]]; then
  echo "Uso: ops/gerar-tag.sh <hash de 12 a 40 caracteres hexadecimais>" >&2
  exit 2
fi
hash="${1:0:12}"
tag="producao-${hash}"

raiz="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${raiz}"

for ferramenta in aws git; do
  if ! command -v "${ferramenta}" >/dev/null 2>&1; then
    echo "Falta o comando ${ferramenta} no PATH." >&2
    exit 1
  fi
done

if git rev-parse --quiet --verify "refs/tags/${tag}" >/dev/null; then
  echo "A tag ${tag} já existe localmente. Nada a criar." >&2
  exit 1
fi
if [[ -n "$(git ls-remote --tags origin "refs/tags/${tag}")" ]]; then
  echo "A tag ${tag} já existe no remoto. Nada a criar." >&2
  exit 1
fi

# Só ImageNotFoundException significa "ausente"; credencial expirada ou rede abortam.
for imagem in airflow tarefas; do
  repositorio="homologacao-${imagem}"
  if ! erro="$(aws ecr describe-images --repository-name "${repositorio}" \
    --image-ids "imageTag=${hash}" 2>&1 >/dev/null)"; then
    if [[ "${erro}" == *"ImageNotFoundException"* ]]; then
      echo "A tag ${hash} não existe em ${repositorio}: só se promove o que a homologação já recebeu." >&2
    else
      echo "Falha ao conferir ${repositorio}:${hash}: ${erro}" >&2
    fi
    exit 1
  fi
done

git fetch --quiet origin main
commit="$(git rev-parse origin/main)"
git tag "${tag}" "${commit}"

echo "Tag ${tag} criada em ${commit} (origin/main). As imagens ${hash} existem em homologacao-airflow e homologacao-tarefas."
echo "Para promover, envie a tag:"
echo "  git push origin ${tag}"

# Acesso da CI à AWS por OIDC (ADR 0016). A CI assume um papel de vida curta,
# sem chave de acesso guardada, e só alcança o ECR: homologação constrói e envia
# as imagens, e produção copia o digest aprovado de homologacao-* para prod-*.
# O Terraform segue dono das task definitions e dos serviços; nenhum papel daqui
# toca ecs, iam nem estado do Terraform.
#
# O bucket do estado entra por -backend-config, como nos outros ambientes:
#   terraform init -backend-config="bucket=zelo-tfstate-<conta>"
# Os repositórios do ECR são nomeados por convenção (<ambiente>-airflow e
# <ambiente>-tarefas), sem ler o estado dos outros ambientes.

terraform {
  required_version = "~> 1.17.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.73.0"
    }
  }

  backend "s3" {
    key          = "ci/terraform.tfstate"
    region       = "us-east-2"
    encrypt      = true
    use_lockfile = true
  }
}

# Adaptação de portfólio: a conta só acessa us-east-2 (plano global, seção 10).
provider "aws" {
  region = "us-east-2"

  default_tags {
    tags = {
      Projeto  = "zelo"
      Ambiente = "ci"
    }
  }
}

data "aws_caller_identity" "atual" {}

data "aws_region" "atual" {}

# O repositório nasceu depois de 2026-07-15, então o `sub` do token leva os ids
# imutáveis do dono e do repositório (repo:<dono>@<id>/<repo>@<id>). Não é segredo.
variable "sub_prefixo" {
  description = "Prefixo imutável do sub do token OIDC do GitHub Actions (repo:<dono>@<id>/<repo>@<id>)."
  type        = string
  default     = "repo:ThiagoLimaC@150944198/zelo-data-pipeline@1382245253"

  validation {
    condition     = can(regex("^repo:[A-Za-z0-9-]+@[0-9]+/[A-Za-z0-9._-]+@[0-9]+$", var.sub_prefixo))
    error_message = "sub_prefixo deve ter a forma repo:<dono>@<id>/<repo>@<id>."
  }
}

locals {
  github_oidc_url = "https://token.actions.githubusercontent.com"
  audiencia       = "sts.amazonaws.com"

  repositorios_homologacao = ["homologacao-airflow", "homologacao-tarefas"]
  repositorios_producao    = ["prod-airflow", "prod-tarefas"]

  arn_ecr_prefixo = "arn:aws:ecr:${data.aws_region.atual.region}:${data.aws_caller_identity.atual.account_id}:repository"

  arns_homologacao = [for r in local.repositorios_homologacao : "${local.arn_ecr_prefixo}/${r}"]
  arns_producao    = [for r in local.repositorios_producao : "${local.arn_ecr_prefixo}/${r}"]

  acoes_leitura = [
    "ecr:BatchCheckLayerAvailability",
    "ecr:BatchGetImage",
    "ecr:GetDownloadUrlForLayer",
    "ecr:DescribeImages",
  ]

  acoes_escrita = [
    "ecr:InitiateLayerUpload",
    "ecr:UploadLayerPart",
    "ecr:CompleteLayerUpload",
    "ecr:PutImage",
  ]

  # O token de login do ECR não aceita recurso: a AWS exige "*" nessa ação.
  declaracao_token = {
    Sid      = "TokenDoEcr"
    Effect   = "Allow"
    Action   = ["ecr:GetAuthorizationToken"]
    Resource = "*"
  }
}

# Sem thumbprint_list: a AWS valida o provedor do GitHub pelas autoridades
# certificadoras de confiança dela.
resource "aws_iam_openid_connect_provider" "github" {
  url            = local.github_oidc_url
  client_id_list = [local.audiencia]
}

# Homologação: só o push em main assume o papel (build e envio automáticos).
resource "aws_iam_role" "homologacao" {
  name                 = "zelo-ci-homologacao"
  max_session_duration = 3600

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = local.audiencia
          "token.actions.githubusercontent.com:sub" = "${var.sub_prefixo}:ref:refs/heads/main"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "homologacao" {
  name = "ecr-homologacao"
  role = aws_iam_role.homologacao.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      local.declaracao_token,
      {
        Sid      = "ImagensDeHomologacao"
        Effect   = "Allow"
        Action   = concat(local.acoes_leitura, local.acoes_escrita)
        Resource = local.arns_homologacao
      },
    ]
  })
}

# Produção: só uma tag producao-* (a aprovação do desenvolvedor) assume o papel.
# StringLike por causa do curinga; a tag em si é criada pelo desenvolvedor.
resource "aws_iam_role" "producao" {
  name                 = "zelo-ci-producao"
  max_session_duration = 3600

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = local.audiencia
        }
        StringLike = {
          "token.actions.githubusercontent.com:sub" = "${var.sub_prefixo}:ref:refs/tags/producao-*"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "producao" {
  name = "ecr-producao"
  role = aws_iam_role.producao.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      local.declaracao_token,
      {
        Sid      = "LeituraDaHomologacao"
        Effect   = "Allow"
        Action   = local.acoes_leitura
        Resource = local.arns_homologacao
      },
      {
        Sid      = "ImagensDeProducao"
        Effect   = "Allow"
        Action   = concat(local.acoes_leitura, local.acoes_escrita)
        Resource = local.arns_producao
      },
    ]
  })
}

output "papeis_arn" {
  description = "ARN dos papéis que a CI assume, por ambiente (homologacao e producao)."
  value = {
    homologacao = aws_iam_role.homologacao.arn
    producao    = aws_iam_role.producao.arn
  }
}

output "provedor_oidc_arn" {
  description = "ARN do provedor OIDC do GitHub Actions."
  value       = aws_iam_openid_connect_provider.github.arn
}

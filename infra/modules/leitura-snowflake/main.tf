# Papel IAM que o Snowflake assume para ler a bruta e os rejeitados pela integração de storage
# (ADR 0005, ti-32; security design, seção 4.4). Só leitura, só da pasta `dlt/` (o dataset do dlt).
#
# A confiança nasce em duas voltas: o apply de infra/envs/snowflake cria a integração e devolve o
# usuário IAM e o ID externo (output `integracao_s3`); com eles nas variáveis abaixo, este módulo
# cria o papel. O nome é fixo, então o Snowflake monta o ARN antes de o papel existir.

variable "nome" {
  description = "Prefixo do ambiente (prod ou teste). Dá o nome zelo-<nome>-snowflake-leitura."
  type        = string
}

variable "buckets_arn" {
  description = "ARNs dos buckets que o Snowflake lê: a bruta e os rejeitados."
  type        = list(string)
}

variable "snowflake_usuario_iam_arn" {
  description = "Usuário IAM da integração de storage (output integracao_s3 de infra/envs/snowflake). Nulo adia a criação do papel."
  type        = string
  default     = null
}

variable "snowflake_id_externo" {
  description = "ID externo da integração de storage. Nulo adia a criação do papel."
  type        = string
  default     = null
}

variable "tags" {
  description = "Tags extras."
  type        = map(string)
  default     = {}
}

data "aws_caller_identity" "atual" {}

locals {
  nome_do_papel = "zelo-${var.nome}-snowflake-leitura"
  # A pasta do dataset do dlt: o mesmo prefixo do stage e da tabela externa.
  pasta = "dlt/"
  criar = var.snowflake_usuario_iam_arn != null && var.snowflake_id_externo != null
}

resource "aws_iam_role" "this" {
  count = local.criar ? 1 : 0

  name = local.nome_do_papel
  tags = var.tags

  # O ID externo impede que outra conta do Snowflake assuma o papel (confused deputy).
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { AWS = var.snowflake_usuario_iam_arn }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "sts:ExternalId" = var.snowflake_id_externo } }
    }]
  })
}

resource "aws_iam_role_policy" "leitura" {
  count = local.criar ? 1 : 0

  name = "leitura-dlt"
  role = aws_iam_role.this[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:GetObjectVersion"]
        Resource = [for arn in var.buckets_arn : "${arn}/${local.pasta}*"]
      },
      {
        Effect    = "Allow"
        Action    = ["s3:ListBucket", "s3:GetBucketLocation"]
        Resource  = var.buckets_arn
        Condition = { StringLike = { "s3:prefix" = ["${local.pasta}*"] } }
      },
    ]
  })
}

output "papel_arn" {
  description = "ARN do papel, montado pelo nome: vale antes de o papel existir."
  value       = "arn:aws:iam::${data.aws_caller_identity.atual.account_id}:role/${local.nome_do_papel}"
}

output "papel_criado" {
  description = "Verdadeiro se o papel existe, isto é, se a integração já devolveu o usuário IAM e o ID externo."
  value       = local.criar
}

output "pasta_lida" {
  description = "Pasta que o papel lê em cada bucket."
  value       = local.pasta
}

output "buckets_lidos" {
  description = "Recursos S3 do papel: a pasta de cada bucket."
  value       = [for arn in var.buckets_arn : "${arn}/${local.pasta}*"]
}

# Usuário IAM com chave de acesso que o Snowflake usa para ler a bruta e os rejeitados pelo stage externo
# (ADR 0005, ti-32; security design, seção 4.4). Só leitura, só das pastas dos datasets do dlt: `dlt/` (sintético)
# e `source1/`.
#
# O stage usa a chave do usuário no lugar de uma integração de storage: a integração da conta de trial
# não conseguia assumir o papel (AssumeRole negado em todos os papéis, mesmo com a trust policy aberta).
# A chave é de longa duração e fica no estado do Terraform, que mora num bucket privado e criptografado,
# fora do repositório. A raiz do Snowflake lê a chave do estado da raiz da AWS (output `chaves_snowflake`).

variable "nome" {
  description = "Prefixo do ambiente (prod ou homologacao). Dá o nome zelo-<nome>-snowflake-leitura."
  type        = string
}

variable "buckets_arn" {
  description = "ARNs dos buckets que o Snowflake lê: a bruta e os rejeitados."
  type        = list(string)
}

variable "tags" {
  description = "Tags extras."
  type        = map(string)
  default     = {}
}

locals {
  nome_do_usuario = "zelo-${var.nome}-snowflake-leitura"
  # As pastas dos datasets do dlt: os mesmos prefixos dos stages do Snowflake.
  pastas  = ["dlt/", "source1/"]
  objetos = [for par in setproduct(var.buckets_arn, local.pastas) : "${par[0]}/${par[1]}*"]
}

resource "aws_iam_user" "this" {
  name = local.nome_do_usuario
  tags = var.tags
}

# O ListBucket leva a condição de prefixo; o GetBucketLocation não tem o contexto `s3:prefix`, então a
# condição o negaria. Por isso são dois blocos.
resource "aws_iam_user_policy" "leitura" {
  name = "leitura-dlt"
  user = aws_iam_user.this.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:GetObjectVersion"]
        Resource = local.objetos
      },
      {
        Effect    = "Allow"
        Action    = "s3:ListBucket"
        Resource  = var.buckets_arn
        Condition = { StringLike = { "s3:prefix" = [for p in local.pastas : "${p}*"] } }
      },
      {
        Effect   = "Allow"
        Action   = "s3:GetBucketLocation"
        Resource = var.buckets_arn
      },
    ]
  })
}

resource "aws_iam_access_key" "this" {
  user = aws_iam_user.this.name
}

output "usuario_arn" {
  description = "ARN do usuário IAM de leitura do Snowflake."
  value       = aws_iam_user.this.arn
}

output "chave" {
  description = "Chave de acesso do usuário (id e segredo). O segredo fica no estado do Terraform."
  value       = { id = aws_iam_access_key.this.id, segredo = aws_iam_access_key.this.secret }
  sensitive   = true
}

output "pastas_lidas" {
  description = "Pastas que o usuário lê em cada bucket."
  value       = local.pastas
}

output "buckets_lidos" {
  description = "Recursos que a política libera para ler objeto: cada pasta de cada bucket."
  value = distinct(flatten([
    for s in jsondecode(aws_iam_user_policy.leitura.policy).Statement : flatten([s.Resource])
    if anytrue([for a in flatten([s.Action]) : startswith(a, "s3:GetObject") || a == "*" || a == "s3:*"])
  ]))
}

output "prefixos_listados" {
  description = "Prefixos que o ListBucket da política libera; `*` se algum statement lista sem condição."
  value = flatten([
    for s in jsondecode(aws_iam_user_policy.leitura.policy).Statement : try(s.Condition.StringLike["s3:prefix"], ["*"])
    if contains(flatten([s.Action]), "s3:ListBucket")
  ])
}

output "acoes_s3" {
  description = "Todas as ações S3 que o usuário recebe, sem repetição."
  value       = distinct(flatten([for s in jsondecode(aws_iam_user_policy.leitura.policy).Statement : s.Action]))
}

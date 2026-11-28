# Usuário IAM com chave de acesso que o Snowflake usa para escrever o mês fechado no bucket final pelo
# stage externo (ADR 0011, ti-33; security design, seção 4.4). Espelho do módulo leitura-snowflake: a
# chave de longa duração substitui a integração de storage, que a conta de trial não conseguiu usar.
# O Snowflake recebe só s3:PutObject e s3:DeleteObject (a documentação do unload exige os dois) e a
# localização do bucket. Sem DeleteObjectVersion: ele não apaga versão alguma, e num bucket versionado
# o DeleteObject só põe uma marca de exclusão. A chave fica no estado do Terraform (bucket privado).

variable "nome" {
  description = "Prefixo do ambiente (prod ou homologacao). Dá o nome zelo-<nome>-snowflake-escrita."
  type        = string
}

variable "bucket_arn" {
  description = "ARN do bucket do mês fechado."
  type        = string
}

variable "tags" {
  description = "Tags extras."
  type        = map(string)
  default     = {}
}

locals {
  nome_do_usuario = "zelo-${var.nome}-snowflake-escrita"
}

resource "aws_iam_user" "this" {
  name = local.nome_do_usuario
  tags = var.tags
}

resource "aws_iam_user_policy" "escrita" {
  name = "escrita-mes-fechado"
  user = aws_iam_user.this.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:DeleteObject"]
        Resource = "${var.bucket_arn}/*"
      },
      {
        Effect   = "Allow"
        Action   = ["s3:ListBucket", "s3:GetBucketLocation"]
        Resource = var.bucket_arn
      },
      # Num bucket versionado, um PutObject ou DeleteObject na chave do metadados.json esconderia o arquivo
      # travado atrás de uma versão nova sem trava. O Snowflake só grava os níveis; os metadados são do pipeline.
      {
        Effect   = "Deny"
        Action   = ["s3:PutObject", "s3:DeleteObject"]
        Resource = "${var.bucket_arn}/metadados/*"
      },
    ]
  })
}

resource "aws_iam_access_key" "this" {
  user = aws_iam_user.this.name
}

output "usuario_arn" {
  description = "ARN do usuário IAM de escrita do Snowflake."
  value       = aws_iam_user.this.arn
}

output "chave" {
  description = "Chave de acesso do usuário (id e segredo). O segredo fica no estado do Terraform."
  value       = { id = aws_iam_access_key.this.id, segredo = aws_iam_access_key.this.secret }
  sensitive   = true
}

output "acoes_s3" {
  description = "Todas as ações S3 que o usuário recebe (as permitidas), sem repetição."
  value       = distinct(flatten([for s in jsondecode(aws_iam_user_policy.escrita.policy).Statement : s.Action if s.Effect == "Allow"]))
}

output "recursos_negados" {
  description = "Recursos em que a política nega a gravação e a exclusão ao usuário: o prefixo dos metadados."
  value       = [for s in jsondecode(aws_iam_user_policy.escrita.policy).Statement : s.Resource if s.Effect == "Deny"]
}

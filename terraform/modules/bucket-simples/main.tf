# Bucket sem Object Lock (ADR 0016): serve à entrada e a todos os buckets do
# ambiente de homologação. Sem versionamento e sem prevent_destroy. A expiração é
# opcional (entrada: 7 dias, premissa 🧭, ADR 0014).
#
# object_lock_enabled = false é explícito para que a saída object_lock seja
# conhecida no plan, também com mock_provider.

variable "bucket" {
  description = "Nome do bucket (único no mundo, até 63 caracteres)."
  type        = string
}

variable "expiracao_dias" {
  description = "Dias até os objetos expirarem. Nulo não cria regra de expiração."
  type        = number
  default     = null
}

variable "force_destroy" {
  description = "Apaga os objetos ao destruir o bucket. Só para o ambiente de homologação."
  type        = bool
  default     = false
}

variable "tags" {
  description = "Tags extras."
  type        = map(string)
  default     = {}
}

resource "aws_s3_bucket" "this" {
  bucket              = var.bucket
  object_lock_enabled = false
  force_destroy       = var.force_destroy

  tags = var.tags
}

resource "aws_s3_bucket_public_access_block" "this" {
  bucket = aws_s3_bucket.this.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "this" {
  count = var.expiracao_dias == null ? 0 : 1

  bucket = aws_s3_bucket.this.id

  rule {
    id     = "expirar-objetos"
    status = "Enabled"

    filter {}

    expiration {
      days = var.expiracao_dias
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

output "bucket" {
  description = "Nome do bucket."
  value       = aws_s3_bucket.this.bucket
}

output "arn" {
  description = "ARN do bucket."
  value       = aws_s3_bucket.this.arn
}

output "object_lock" {
  description = "Verdadeiro se o bucket tem Object Lock. Sempre falso neste módulo."
  value       = aws_s3_bucket.this.object_lock_enabled
}

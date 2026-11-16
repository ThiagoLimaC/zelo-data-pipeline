# Bucket com Object Lock (ADR 0016): bruta e mês fechado de produção.
# object_lock_enabled no bucket, versionamento explícito e a configuração de
# retenção em GOVERNANCE por 5 anos, no recurso aws_s3_bucket_object_lock_configuration
# (o bloco object_lock_configuration do bucket está obsoleto e não se mistura).
#
# prevent_destroy não aceita valor condicional, por isso este módulo é separado
# do bucket-simples. Desligar a janela exige s3:BypassGovernanceRetention e
# retirar o prevent_destroy.

variable "bucket" {
  description = "Nome do bucket (único no mundo, até 63 caracteres)."
  type        = string
}

variable "retencao_anos" {
  description = "Retenção padrão do Object Lock, em anos (GOVERNANCE)."
  type        = number
  default     = 5
}

variable "tags" {
  description = "Tags extras."
  type        = map(string)
  default     = {}
}

resource "aws_s3_bucket" "this" {
  bucket              = var.bucket
  object_lock_enabled = true
  force_destroy       = false

  tags = var.tags

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_public_access_block" "this" {
  bucket = aws_s3_bucket.this.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "this" {
  bucket = aws_s3_bucket.this.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_object_lock_configuration" "this" {
  bucket = aws_s3_bucket.this.id

  rule {
    default_retention {
      mode  = "GOVERNANCE"
      years = var.retencao_anos
    }
  }

  depends_on = [aws_s3_bucket_versioning.this]
}

output "bucket" {
  value = aws_s3_bucket.this.bucket
}

output "arn" {
  value = aws_s3_bucket.this.arn
}

output "object_lock" {
  description = "Verdadeiro se o bucket tem Object Lock. Sempre verdadeiro neste módulo."
  value       = aws_s3_bucket.this.object_lock_enabled
}

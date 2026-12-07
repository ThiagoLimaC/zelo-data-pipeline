# Bucket com Object Lock (ADR 0016): bruta e mês fechado de produção.
# object_lock_enabled no bucket, versionamento explícito e a configuração de
# retenção em GOVERNANCE por 5 anos, no recurso aws_s3_bucket_object_lock_configuration
# (o bloco object_lock_configuration do bucket está obsoleto e não se mistura).
# O mês fechado passa retencao_padrao_anos = null: sem retenção padrão (ADR 0011), o pipeline
# trava cada objeto depois de conferir a contagem, e um unload falho não fica preso por 5 anos.
#
# A retenção padrão é em anos ou em dias, nunca nos dois (a homologação usa dias para o teste real
# não prender o bucket por 5 anos). Quem passa dias precisa passar retencao_padrao_anos = null.
#
# prevent_destroy não aceita valor condicional, por isso este módulo é separado
# do bucket-simples. Desligar a janela exige s3:BypassGovernanceRetention e
# retirar o prevent_destroy.

variable "bucket" {
  description = "Nome do bucket (único no mundo, até 63 caracteres)."
  type        = string
}

variable "retencao_padrao_anos" {
  description = "Retenção padrão do Object Lock, em anos (GOVERNANCE). Nulo cria o bucket travável, mas sem retenção padrão: a retenção é aplicada por objeto."
  type        = number
  default     = 5
}

variable "retencao_padrao_dias" {
  description = "Retenção padrão do Object Lock, em dias (GOVERNANCE). Exclusiva com retencao_padrao_anos: quem usa dias passa os anos como nulo."
  type        = number
  default     = null

  validation {
    condition     = var.retencao_padrao_dias == null || var.retencao_padrao_anos == null
    error_message = "Use retencao_padrao_dias ou retencao_padrao_anos, não os dois: passe retencao_padrao_anos = null ao usar dias."
  }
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

  dynamic "rule" {
    for_each = var.retencao_padrao_anos == null && var.retencao_padrao_dias == null ? [] : [1]
    content {
      default_retention {
        mode  = "GOVERNANCE"
        years = var.retencao_padrao_anos
        days  = var.retencao_padrao_dias
      }
    }
  }

  depends_on = [aws_s3_bucket_versioning.this]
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
  description = "Verdadeiro se o bucket tem Object Lock. Sempre verdadeiro neste módulo."
  value       = aws_s3_bucket.this.object_lock_enabled
}

output "retencao_padrao_anos" {
  description = "Retenção padrão do bucket, em anos, ou nulo se a retenção é por objeto."
  value       = var.retencao_padrao_anos
}

output "retencao_padrao_dias" {
  description = "Retenção padrão do bucket, em dias, ou nulo se a retenção é em anos ou por objeto."
  value       = var.retencao_padrao_dias
}

output "modo_retencao" {
  description = "Modo do Object Lock. Sempre GOVERNANCE neste módulo."
  value       = "GOVERNANCE"
}

output "versionamento" {
  description = "Estado do versionamento do bucket. Sempre Enabled, exigência do Object Lock."
  value       = aws_s3_bucket_versioning.this.versioning_configuration[0].status
}

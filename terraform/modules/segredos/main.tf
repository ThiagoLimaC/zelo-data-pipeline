# Segredos da v1 no Secrets Manager (ADR 0008). O módulo cria só o segredo, sem
# versão: o valor nunca passa pelo Terraform nem pelo estado. O desenvolvedor
# grava o valor fora do código, e a T9 reaproveita os nomes.

variable "nome" {
  description = "Prefixo do ambiente (prod ou homologacao)."
  type        = string
}

variable "segredos" {
  description = "Nomes dos segredos, sem o prefixo."
  type        = set(string)
}

variable "dias_recuperacao" {
  description = "Janela de recuperação após apagar o segredo (0 apaga na hora)."
  type        = number
  default     = 7
}

variable "tags" {
  description = "Tags extras."
  type        = map(string)
  default     = {}
}

resource "aws_secretsmanager_secret" "this" {
  for_each = var.segredos

  name                    = "${var.nome}-${each.key}"
  recovery_window_in_days = var.dias_recuperacao

  tags = var.tags
}

output "arns" {
  description = "ARN de cada segredo do Secrets Manager, por nome lógico."
  value       = { for k, s in aws_secretsmanager_secret.this : k => s.arn }
}

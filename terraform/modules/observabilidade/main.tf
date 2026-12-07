# Observabilidade da v1 (ADR 0012): só os grupos de log. Os alarmes entram com
# cada componente, quando houver métrica a observar.

variable "nome" {
  description = "Prefixo do ambiente (prod ou homologacao)."
  type        = string
}

variable "retencao_dias" {
  description = "Retenção dos grupos de log, em dias (valores aceitos pelo CloudWatch)."
  type        = number
}

variable "tags" {
  description = "Tags extras."
  type        = map(string)
  default     = {}
}

locals {
  grupos = toset(["airflow", "tarefas"])
}

resource "aws_cloudwatch_log_group" "this" {
  for_each = local.grupos

  name              = "${var.nome}-${each.key}"
  retention_in_days = var.retencao_dias

  tags = var.tags
}

output "grupos_de_log" {
  description = "Nome de cada grupo de log do CloudWatch, por componente."
  value       = { for k, g in aws_cloudwatch_log_group.this : k => g.name }
}

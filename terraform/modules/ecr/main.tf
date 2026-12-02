# ECR do ambiente (ADR 0008): um repositório por imagem (Airflow e tarefas), com tags
# imutáveis. Fica fora do módulo airflow e sempre ligado, porque o `ambiente.sh desligar` destrói o
# Airflow e não pode levar as imagens junto: o `ligar` seguinte só usa a tag que já está no ECR, sem
# reenviar nada. O custo dos repositórios é desprezível perto do RDS e do NAT.

variable "nome" {
  description = "Prefixo do ambiente (prod ou homologacao)."
  type        = string
}

variable "tags" {
  description = "Tags extras."
  type        = map(string)
  default     = {}
}

locals {
  repositorios = toset(["airflow", "tarefas"])
}

resource "aws_ecr_repository" "this" {
  for_each = local.repositorios

  name                 = "${var.nome}-${each.key}"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  tags = var.tags
}

# Guarda as dez imagens mais recentes de cada repositório.
resource "aws_ecr_lifecycle_policy" "this" {
  for_each = local.repositorios

  repository = aws_ecr_repository.this[each.key].name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Manter as dez imagens mais recentes"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 10
      }
      action = { type = "expire" }
    }]
  })
}

output "repositorios" {
  description = "URL de cada repositório, por imagem (airflow e tarefas)."
  value       = { for k, r in aws_ecr_repository.this : k => r.repository_url }
}

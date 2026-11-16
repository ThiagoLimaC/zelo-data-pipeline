# Ambiente de produção (ADR 0016). O bucket do estado nasce de
# scripts/bootstrap-estado.sh e entra por -backend-config:
#   terraform init -backend-config="bucket=zelo-tfstate-<conta>"
# A VPC e o NAT ficam neste estado, e o teste os acha por tag Name.

terraform {
  required_version = "~> 1.17.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.73.0"
    }
  }

  backend "s3" {
    key          = "prod/terraform.tfstate"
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
      Ambiente = "prod"
    }
  }
}

data "aws_caller_identity" "atual" {}

locals {
  nome = "prod"
  # O nome do bucket é único no mundo: o sufixo é a conta.
  sufixo = data.aws_caller_identity.atual.account_id
}

# O NAT cobra por hora (US$ 0,045 em Ohio). Padrão desligado: liga só para usar.
#   terraform apply -var nat_ligado=true    # antes de trabalhar
#   terraform apply -var nat_ligado=false   # ao terminar
# O resto da base (VPC, buckets, segredos, logs) fica ligado, porque os buckets
# com Object Lock não se destroem.
variable "nat_ligado" {
  description = "Liga o NAT da produção. O endereço IPv4 fica alocado de qualquer forma."
  type        = bool
  default     = false
}

module "rede" {
  source = "../../modules/rede"

  nome       = local.nome
  nat_ligado = var.nat_ligado
}

# Os dois segredos da etapa 0. Os demais entram com a T9.
module "segredos" {
  source = "../../modules/segredos"

  nome     = local.nome
  segredos = ["dbt-chave", "airflow-banco-senha"]
}

# Retenção de 5 anos (1827 dias), premissa 🧭.
module "observabilidade" {
  source = "../../modules/observabilidade"

  nome          = local.nome
  retencao_dias = 1827
}

# Entrada: sem Object Lock, com expiração de 7 dias (ADR 0014, premissa 🧭).
module "bucket_entrada" {
  source = "../../modules/bucket-simples"

  bucket         = "zelo-${local.nome}-entrada-${local.sufixo}"
  expiracao_dias = 7
}

# Bruta e mês fechado: Object Lock em GOVERNANCE por 5 anos (ADR 0016).
module "bucket_bruta" {
  source = "../../modules/bucket-travado"

  bucket = "zelo-${local.nome}-bruta-${local.sufixo}"
}

module "bucket_mes_fechado" {
  source = "../../modules/bucket-travado"

  bucket = "zelo-${local.nome}-mes-fechado-${local.sufixo}"
}

output "buckets" {
  value = {
    entrada     = module.bucket_entrada.bucket
    bruta       = module.bucket_bruta.bucket
    mes_fechado = module.bucket_mes_fechado.bucket
  }
}

output "vpc_id" {
  value = module.rede.vpc_id
}

output "nat_ligado" {
  value = var.nat_ligado
}

output "subnet_ids_privadas" {
  value = module.rede.subnet_ids_privadas
}

output "segredos_arns" {
  value = module.segredos.arns
}

output "grupos_de_log" {
  value = module.observabilidade.grupos_de_log
}

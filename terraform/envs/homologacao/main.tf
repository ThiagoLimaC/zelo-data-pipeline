# Ambiente de homologação (ADR 0016): exercita o desenho com os mesmos módulos da
# produção, sem Object Lock. Não cria VPC nem NAT: acha os da produção por tag
# Name, então o plan real da homologação só roda depois do apply da produção.
# O bucket do estado nasce de ops/bootstrap-estado.sh e entra por -backend-config:
#   terraform init -backend-config="bucket=zelo-tfstate-<conta>"

terraform {
  required_version = "~> 1.17.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.73.0"
    }
  }

  backend "s3" {
    key          = "homologacao/terraform.tfstate"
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
      Ambiente = "homologacao"
    }
  }
}

data "aws_caller_identity" "atual" {}

# O NAT da produção cobra por hora e fica desligado por padrão. Com nat_ligado,
# a homologação acha o NAT da produção e roteia a saída das sub-redes privadas por ele
# (a produção precisa estar com nat_ligado = true).
variable "nat_ligado" {
  description = "Liga a rota da homologação para o NAT da produção."
  type        = bool
  default     = false
}

# Os nomes vêm das tags Name do módulo rede da produção.
data "aws_vpc" "prod" {
  tags = {
    Name = "prod-vpc"
  }
}

data "aws_nat_gateway" "prod" {
  count = var.nat_ligado ? 1 : 0

  state = "available"

  tags = {
    Name = "prod-nat"
  }
}

locals {
  nome   = "homologacao"
  sufixo = data.aws_caller_identity.atual.account_id
}

module "rede" {
  source = "../../modules/rede"

  nome                     = local.nome
  vpc_id_existente         = data.aws_vpc.prod.id
  nat_ligado               = var.nat_ligado
  nat_gateway_id_existente = one(data.aws_nat_gateway.prod[*].id)
  # CIDRs próprios dentro da VPC da produção (10.0.0.0/16), sem colidir com os dela.
  cidrs_privadas = ["10.0.20.0/24", "10.0.21.0/24"]
}

# Só o segredo do par de chaves do dbt (T9): a homologação não tem Airflow. O valor
# o desenvolvedor grava fora do código. Janela de recuperação 0, como a homologação
# se desfaz.
module "segredos" {
  source = "../../modules/segredos"

  nome             = local.nome
  segredos         = ["dbt-chave"]
  dias_recuperacao = 0
}

# Retenção curta de 30 dias, premissa.
module "observabilidade" {
  source = "../../modules/observabilidade"

  nome          = local.nome
  retencao_dias = 30
}

# Cinco buckets simples: nenhum com Object Lock. force_destroy deixa a homologação
# ser desfeita sem esvaziar à mão.
module "bucket_entrada" {
  source = "../../modules/bucket-simples"

  bucket         = "zelo-${local.nome}-entrada-${local.sufixo}"
  expiracao_dias = 7
  force_destroy  = true
}

module "bucket_bruta" {
  source = "../../modules/bucket-simples"

  bucket        = "zelo-${local.nome}-bruta-${local.sufixo}"
  force_destroy = true
}

module "bucket_mes_fechado" {
  source = "../../modules/bucket-simples"

  bucket        = "zelo-${local.nome}-mes-fechado-${local.sufixo}"
  force_destroy = true
}

module "bucket_mapa" {
  source = "../../modules/bucket-simples"

  bucket        = "zelo-${local.nome}-mapa-${local.sufixo}"
  force_destroy = true
}

module "bucket_rejeitados" {
  source = "../../modules/bucket-simples"

  bucket         = "zelo-${local.nome}-rejeitados-${local.sufixo}"
  expiracao_dias = 60
  force_destroy  = true
}

# Usuário IAM que o Snowflake usa, pela chave de acesso do stage, para ler a bruta e rejeitados/ pela tabela
# externa (ADR 0005, ti-32). A chave vai ao estado deste Terraform, e a raiz do Snowflake a lê de lá.
module "leitura_snowflake" {
  source = "../../modules/leitura-snowflake"

  nome        = local.nome
  buckets_arn = [module.bucket_bruta.arn, module.bucket_rejeitados.arn]
}

# Usuário IAM que o Snowflake usa para gravar o mês fechado no bucket final pelo `COPY INTO <location>` (ADR 0011, ti-33).
module "escrita_snowflake" {
  source = "../../modules/escrita-snowflake"

  nome       = local.nome
  bucket_arn = module.bucket_mes_fechado.arn
}

output "chaves_snowflake" {
  description = "Chaves de acesso dos usuários que o Snowflake usa nos stages, por função (leitura e escrita), cada uma com id e segredo. A raiz do Snowflake as lê deste estado."
  value = {
    leitura = module.leitura_snowflake.chave
    escrita = module.escrita_snowflake.chave
  }
  sensitive = true
}

output "usuarios_snowflake_arn" {
  description = "ARN dos usuários IAM de leitura e de escrita que o Snowflake usa nos stages."
  value = {
    leitura = module.leitura_snowflake.usuario_arn
    escrita = module.escrita_snowflake.usuario_arn
  }
}

output "buckets" {
  value = {
    entrada     = module.bucket_entrada.bucket
    bruta       = module.bucket_bruta.bucket
    mes_fechado = module.bucket_mes_fechado.bucket
    mapa        = module.bucket_mapa.bucket
    rejeitados  = module.bucket_rejeitados.bucket
  }
}

output "subnet_ids_privadas" {
  value = module.rede.subnet_ids_privadas
}

output "grupos_de_log" {
  value = module.observabilidade.grupos_de_log
}

output "segredos_arns" {
  value = module.segredos.arns
}

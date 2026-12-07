# Raiz própria do Snowflake (estado separado do da AWS). O bucket do estado é o
# mesmo de ops/bootstrap-estado.sh:
#   terraform init -backend-config="bucket=zelo-tfstate-<conta>"
# A credencial de bootstrap entra só por variável de ambiente, nunca por arquivo:
#   SNOWFLAKE_ORGANIZATION_NAME, SNOWFLAKE_ACCOUNT_NAME, SNOWFLAKE_USER,
#   SNOWFLAKE_AUTHENTICATOR=SNOWFLAKE_JWT, SNOWFLAKE_PRIVATE_KEY,
#   SNOWFLAKE_PRIVATE_KEY_PASSPHRASE e SNOWFLAKE_ROLE.
# O papel de bootstrap precisa criar banco, warehouse, usuário e papéis, e fazer
# as concessões (na conta de trial, ACCOUNTADMIN).
# Fonte: página de configuração do provedor snowflakedb/snowflake 2.23.0.

terraform {
  required_version = "~> 1.17.0"

  required_providers {
    snowflake = {
      source  = "snowflakedb/snowflake"
      version = "~> 2.23.0"
    }
  }

  backend "s3" {
    key          = "snowflake/terraform.tfstate"
    region       = "us-east-2"
    encrypt      = true
    use_lockfile = true
  }
}

# As tabelas externas e as tabelas da quarentena ainda são recursos em prévia no provedor 2.23.0:
# ficam desligados até serem listados aqui.
provider "snowflake" {
  preview_features_enabled = [
    "snowflake_external_table_resource",
    "snowflake_table_resource",
  ]
}

variable "chave_publica_dbt_prod" {
  description = "Chave pública RSA do dbt em produção, em uma linha, sem cabeçalho."
  type        = string
  default     = null
}

variable "chave_publica_dbt_homologacao" {
  description = "Chave pública RSA do dbt na homologação, em uma linha, sem cabeçalho."
  type        = string
  default     = null
}

# Nulo deixa a leitura do S3 desligada. Com a conta, os nomes dos buckets saem da convenção das
# raízes da AWS (zelo-<ambiente>-bruta-<conta>), e as chaves dos stages vêm do estado delas.
variable "conta_aws" {
  description = "ID da conta AWS dos buckets. Nulo desliga os stages e as tabelas externas."
  type        = string
  default     = null
}

variable "bucket_estado" {
  description = "Bucket do estado do Terraform (o mesmo do -backend-config), de onde a raiz lê as chaves de acesso das raízes da AWS. Obrigatório com conta_aws."
  type        = string
  default     = null

  validation {
    condition     = var.bucket_estado != null || var.conta_aws == null
    error_message = "Com conta_aws, informe bucket_estado: as chaves dos stages vêm do estado das raízes da AWS."
  }
}

variable "chaves_publicas_prod" {
  description = "Chaves públicas RSA dos usuários de serviço de produção, por nome: qualidade, elimina_hmac e mes_fechado. Em uma linha, sem cabeçalho."
  type        = map(string)
  default     = {}
}

variable "chaves_publicas_homologacao" {
  description = "Chaves públicas RSA dos usuários de serviço da homologação, por nome: qualidade, elimina_hmac e mes_fechado."
  type        = map(string)
  default     = {}
}

locals {
  leitura = var.conta_aws != null
}

# As chaves de acesso dos stages nascem nas raízes da AWS (prod e homologacao) e ficam no estado delas, que é
# privado e criptografado. Aplique as raízes da AWS antes desta. A leitura exige permissão de leitura
# no bucket do estado, que o desenvolvedor já tem.
data "terraform_remote_state" "aws" {
  for_each = local.leitura ? toset(["prod", "homologacao"]) : toset([])

  backend = "s3"
  config = {
    bucket = var.bucket_estado
    key    = "${each.key}/terraform.tfstate"
    region = "us-east-2"
  }
}

module "prod" {
  source = "../../modules/snowflake"

  ambiente           = "PROD"
  chave_publica_dbt  = var.chave_publica_dbt_prod
  bucket_bruta       = local.leitura ? "zelo-prod-bruta-${var.conta_aws}" : null
  bucket_rejeitados  = local.leitura ? "zelo-prod-rejeitados-${var.conta_aws}" : null
  chave_aws_leitura  = local.leitura ? data.terraform_remote_state.aws["prod"].outputs.chaves_snowflake.leitura : null
  bucket_mes_fechado = local.leitura ? "zelo-prod-mes-fechado-${var.conta_aws}" : null
  chave_aws_escrita  = local.leitura ? data.terraform_remote_state.aws["prod"].outputs.chaves_snowflake.escrita : null
  chaves_publicas    = var.chaves_publicas_prod
}

module "homologacao" {
  source = "../../modules/snowflake"

  ambiente           = "HOMOLOGACAO"
  chave_publica_dbt  = var.chave_publica_dbt_homologacao
  bucket_bruta       = local.leitura ? "zelo-homologacao-bruta-${var.conta_aws}" : null
  bucket_rejeitados  = local.leitura ? "zelo-homologacao-rejeitados-${var.conta_aws}" : null
  chave_aws_leitura  = local.leitura ? data.terraform_remote_state.aws["homologacao"].outputs.chaves_snowflake.leitura : null
  bucket_mes_fechado = local.leitura ? "zelo-homologacao-mes-fechado-${var.conta_aws}" : null
  chave_aws_escrita  = local.leitura ? data.terraform_remote_state.aws["homologacao"].outputs.chaves_snowflake.escrita : null
  chaves_publicas    = var.chaves_publicas_homologacao
}

output "bancos" {
  description = "Nome do banco do Snowflake, por ambiente."
  value = {
    prod        = module.prod.banco
    homologacao = module.homologacao.banco
  }
}

output "warehouses" {
  description = "Nome do warehouse do Snowflake, por ambiente."
  value = {
    prod        = module.prod.warehouse
    homologacao = module.homologacao.warehouse
  }
}

output "usuarios_dbt" {
  description = "Nome do usuário de serviço do dbt, por ambiente."
  value = {
    prod        = module.prod.usuario_dbt
    homologacao = module.homologacao.usuario_dbt
  }
}

output "usuarios_de_servico" {
  description = "Usuários de serviço do Soda, da eliminação do HMAC e do mês fechado, por ambiente."
  value = {
    prod        = module.prod.usuarios_de_servico
    homologacao = module.homologacao.usuarios_de_servico
  }
}

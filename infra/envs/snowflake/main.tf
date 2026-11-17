# Raiz própria do Snowflake (estado separado do da AWS). O bucket do estado é o
# mesmo de scripts/bootstrap-estado.sh:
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

provider "snowflake" {}

variable "chave_publica_dbt_prod" {
  description = "Chave pública RSA do dbt em produção, em uma linha, sem cabeçalho."
  type        = string
  default     = null
}

variable "chave_publica_dbt_teste" {
  description = "Chave pública RSA do dbt no teste, em uma linha, sem cabeçalho."
  type        = string
  default     = null
}

module "prod" {
  source = "../../modules/snowflake"

  ambiente          = "PROD"
  chave_publica_dbt = var.chave_publica_dbt_prod
}

module "teste" {
  source = "../../modules/snowflake"

  ambiente          = "TESTE"
  chave_publica_dbt = var.chave_publica_dbt_teste
}

output "bancos" {
  value = {
    prod  = module.prod.banco
    teste = module.teste.banco
  }
}

output "warehouses" {
  value = {
    prod  = module.prod.warehouse
    teste = module.teste.warehouse
  }
}

output "usuarios_dbt" {
  value = {
    prod  = module.prod.usuario_dbt
    teste = module.teste.usuario_dbt
  }
}

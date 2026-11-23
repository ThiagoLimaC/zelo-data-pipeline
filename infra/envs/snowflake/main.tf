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

variable "chave_publica_dbt_teste" {
  description = "Chave pública RSA do dbt no teste, em uma linha, sem cabeçalho."
  type        = string
  default     = null
}

# Nulo deixa a leitura do S3 desligada. Com a conta, os nomes dos buckets e do papel saem da
# convenção das raízes da AWS (zelo-<ambiente>-bruta-<conta> e zelo-<ambiente>-snowflake-leitura).
variable "conta_aws" {
  description = "ID da conta AWS dos buckets. Nulo desliga a integração de storage, os stages e as tabelas externas."
  type        = string
  default     = null
}

locals {
  leitura = var.conta_aws != null
}

module "prod" {
  source = "../../modules/snowflake"

  ambiente              = "PROD"
  chave_publica_dbt     = var.chave_publica_dbt_prod
  bucket_bruta          = local.leitura ? "zelo-prod-bruta-${var.conta_aws}" : null
  bucket_rejeitados     = local.leitura ? "zelo-prod-rejeitados-${var.conta_aws}" : null
  papel_aws_leitura_arn = local.leitura ? "arn:aws:iam::${var.conta_aws}:role/zelo-prod-snowflake-leitura" : null
}

module "teste" {
  source = "../../modules/snowflake"

  ambiente              = "TESTE"
  chave_publica_dbt     = var.chave_publica_dbt_teste
  bucket_bruta          = local.leitura ? "zelo-teste-bruta-${var.conta_aws}" : null
  bucket_rejeitados     = local.leitura ? "zelo-teste-rejeitados-${var.conta_aws}" : null
  papel_aws_leitura_arn = local.leitura ? "arn:aws:iam::${var.conta_aws}:role/zelo-teste-snowflake-leitura" : null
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

output "integracao_s3" {
  description = "Usuário IAM e ID externo de cada integração de storage: o desenvolvedor os passa às raízes da AWS (variáveis snowflake_usuario_iam_arn e snowflake_id_externo). Nulos sem conta_aws."
  value = {
    prod  = module.prod.integracao_s3
    teste = module.teste.integracao_s3
  }
}

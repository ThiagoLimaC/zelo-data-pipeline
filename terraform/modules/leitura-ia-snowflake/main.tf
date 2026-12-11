# Acesso só de leitura do agente de IA a um ambiente do Snowflake: papel, usuário de serviço com par
# de chaves, warehouse XS próprio e resource monitor mensal que o suspende ao atingir a cota. O papel
# só tem USAGE e SELECT, não recebe papel nenhum e não entra na hierarquia do SYSADMIN, para o agente
# não herdar escrita. O banco, os esquemas e as tabelas vêm do módulo `snowflake`: este módulo só
# concede sobre eles, e a raiz o instancia com `depends_on` no módulo `snowflake`.
# Quem aplica precisa de ACCOUNTADMIN: criar o resource monitor e atribuí-lo ao warehouse exige esse papel.
# O monitor não tem `notify_users`: o aviso de 75% não tem destinatário nomeado, e a suspensão vale do mesmo jeito.
# Fonte: provedor snowflakedb/snowflake 2.23.0, páginas dos recursos warehouse (argumentos
# `statement_timeout_in_seconds` e `resource_monitor`), resource_monitor, service_user,
# grant_privileges_to_account_role e grant_account_role, no repositório do provedor (tag v2.23.0,
# docs/resources). O plural `EXTERNAL TABLES` não está na página de concessões: a fonte é
# `PluralObjectTypeExternalTables` em pkg/sdk/object_types.go da mesma tag, e a sintaxe
# `GRANT ... ON { ALL | FUTURE } <tipo no plural> IN SCHEMA` está na página GRANT <privileges> do Snowflake.

terraform {
  required_providers {
    snowflake = {
      source  = "snowflakedb/snowflake"
      version = "~> 2.23.0"
    }
  }
}

variable "ambiente" {
  description = "Sufixo do ambiente em maiúsculas (PROD ou HOMOLOGACAO). Dá o nome ZELO_<ambiente>_IA_*."
  type        = string

  validation {
    condition     = can(regex("^[A-Z]+$", var.ambiente))
    error_message = "O ambiente usa só letras maiúsculas, como PROD ou HOMOLOGACAO."
  }
}

variable "banco" {
  description = "Nome do banco do ambiente, criado pelo módulo snowflake."
  type        = string
}

variable "esquemas" {
  description = "Esquemas do banco que o agente lê: TRATADA, INT, MART_N0 e QUARENTENA."
  type        = set(string)

  validation {
    condition     = length(var.esquemas) > 0
    error_message = "Sem esquema para ler o papel não leria nada: informe ao menos um."
  }
}

variable "chave_publica" {
  description = "Chave pública RSA do usuário do agente, em uma linha, sem cabeçalho nem rodapé. Nula até o desenvolvedor gerar o par."
  type        = string
  default     = null
}

variable "credito_cota" {
  description = "Créditos por mês do resource monitor do agente. Ao atingir 90% o warehouse suspende depois das consultas em curso, e ao atingir 100% suspende na hora."
  type        = number

  validation {
    condition     = var.credito_cota > 0
    error_message = "A cota de créditos é maior que zero: sem cota o monitor não limita nada."
  }
}

variable "auto_suspend_segundos" {
  description = "Segundos de inatividade até o warehouse do agente suspender. Cada retomada cobra no mínimo 60 segundos."
  type        = number
  default     = 60

  validation {
    condition     = var.auto_suspend_segundos >= 60
    error_message = "O warehouse suspende com no mínimo 60 segundos: zero ou valor negativo o deixaria ligado ou no padrão do Snowflake."
  }
}

variable "tempo_limite_consulta_segundos" {
  description = "Segundos até o Snowflake cancelar uma consulta do agente. Limita o crédito que uma consulta presa gasta antes de o monitor agir."
  type        = number
  default     = 300
}

locals {
  nome = "ZELO_${var.ambiente}_IA"

  # Tabelas externas à parte: a TRATADA guarda as BRUTA_* e REJEITADOS_* como tabela externa, que o SELECT em
  # TABLES não alcança.
  tipos_lidos = ["TABLES", "VIEWS", "EXTERNAL TABLES"]

  leituras = {
    for par in setproduct(var.esquemas, local.tipos_lidos) :
    "${par[0]}-${par[1]}" => { esquema = par[0], tipo = par[1] }
  }
}

resource "snowflake_resource_monitor" "this" {
  name                      = "${local.nome}_MONITOR"
  credit_quota              = var.credito_cota
  frequency                 = "MONTHLY"
  start_timestamp           = "IMMEDIATELY"
  notify_triggers           = [75]
  suspend_trigger           = 90
  suspend_immediate_trigger = 100
}

resource "snowflake_warehouse" "this" {
  name                         = "${local.nome}_XS"
  warehouse_size               = "XSMALL"
  auto_suspend                 = var.auto_suspend_segundos
  auto_resume                  = "true"
  initially_suspended          = true
  statement_timeout_in_seconds = var.tempo_limite_consulta_segundos
  resource_monitor             = snowflake_resource_monitor.this.fully_qualified_name
}

resource "snowflake_account_role" "leitura" {
  name = "${local.nome}_LEITURA"
}

resource "snowflake_grant_privileges_to_account_role" "warehouse" {
  account_role_name = snowflake_account_role.leitura.name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "WAREHOUSE"
    object_name = snowflake_warehouse.this.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "banco" {
  account_role_name = snowflake_account_role.leitura.name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "DATABASE"
    object_name = var.banco
  }
}

resource "snowflake_grant_privileges_to_account_role" "esquema" {
  for_each = var.esquemas

  account_role_name = snowflake_account_role.leitura.name
  privileges        = ["USAGE"]

  on_schema {
    schema_name = "\"${var.banco}\".\"${each.key}\""
  }
}

# Os objetos existentes e os que o dbt ou o Terraform criarem depois: o grant de futuros não alcança
# o que já existe, e o de existentes não alcança o que vem depois.
resource "snowflake_grant_privileges_to_account_role" "leitura_atuais" {
  for_each = local.leituras

  account_role_name = snowflake_account_role.leitura.name
  privileges        = ["SELECT"]

  on_schema_object {
    all {
      object_type_plural = each.value.tipo
      in_schema          = "\"${var.banco}\".\"${each.value.esquema}\""
    }
  }
}

resource "snowflake_grant_privileges_to_account_role" "leitura_futuras" {
  for_each = local.leituras

  account_role_name = snowflake_account_role.leitura.name
  privileges        = ["SELECT"]

  on_schema_object {
    future {
      object_type_plural = each.value.tipo
      in_schema          = "\"${var.banco}\".\"${each.value.esquema}\""
    }
  }
}

# Usuário de serviço só com par de chaves, sem senha. A chave pública entra por variável; a privada
# fica com o desenvolvedor e vai só ao processo do MCP.
resource "snowflake_service_user" "this" {
  name              = local.nome
  default_role      = snowflake_account_role.leitura.name
  default_warehouse = snowflake_warehouse.this.name
  rsa_public_key    = var.chave_publica
}

resource "snowflake_grant_account_role" "ao_usuario" {
  role_name = snowflake_account_role.leitura.name
  user_name = snowflake_service_user.this.name
}

output "papel" {
  description = "Nome do papel de leitura do agente."
  value       = snowflake_account_role.leitura.name
}

output "usuario" {
  description = "Nome do usuário de serviço do agente."
  value       = snowflake_service_user.this.name
}

output "warehouse" {
  description = "Nome do warehouse do agente."
  value       = snowflake_warehouse.this.name
}

output "monitor" {
  description = "Nome do resource monitor que suspende o warehouse do agente."
  value       = snowflake_resource_monitor.this.name
}

output "credito_cota" {
  description = "Créditos mensais do resource monitor do agente."
  value       = snowflake_resource_monitor.this.credit_quota
}

output "esquemas_lidos" {
  description = "Esquemas em que o agente tem USAGE e SELECT, em ordem alfabética."
  value       = sort(tolist(var.esquemas))
}

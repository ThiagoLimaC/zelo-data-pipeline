# Um ambiente do Snowflake (ADR 0017): banco, warehouse XS, esquemas por nível,
# papéis por esquema e o usuário de serviço do dbt com par de chaves (ADR 0009).
# Nenhum dado pessoal entra em nome de objeto nem em comentário (ADR 0017, residência).
# Fonte dos recursos: provedor snowflakedb/snowflake 2.23.0 (páginas de
# warehouse, schema, service_user, grant_privileges_to_account_role e
# grant_account_role, no registro do Terraform).

terraform {
  required_providers {
    snowflake = {
      source  = "snowflakedb/snowflake"
      version = "~> 2.23.0"
    }
  }
}

variable "ambiente" {
  description = "Sufixo do ambiente em maiúsculas (PROD ou TESTE). Dá o nome ZELO_<ambiente>."
  type        = string

  validation {
    condition     = can(regex("^[A-Z]+$", var.ambiente))
    error_message = "O ambiente usa só letras maiúsculas, como PROD ou TESTE."
  }
}

variable "chave_publica_dbt" {
  description = "Chave pública RSA do usuário do dbt, em uma linha, sem cabeçalho nem rodapé. Nula até o desenvolvedor gerar o par."
  type        = string
  default     = null
}

variable "auto_suspend_segundos" {
  description = "Segundos de inatividade até o warehouse suspender. Cada retomada cobra no mínimo 60 segundos."
  type        = number
  default     = 60
}

locals {
  nome = "ZELO_${var.ambiente}"

  # Um esquema por nível de acesso (security design, seção 7.1). A quarentena é
  # TRANSIENT, sem Fail-safe, e com Time Travel 0 para a eliminação do titular não
  # deixar o dado no histórico (retencao-e-exclusao, seção 6). O dbt não escreve na
  # quarentena (camadas-e-modelo-temporal, "Quem não escreve"): `dbt` diz onde ele
  # ganha privilégio. A VERIFICACAO é permanente, para o ti-25 usar tabela nativa
  # permanente como o par real da TRATADA.
  esquemas = {
    TRATADA     = { transiente = false, dbt = true }
    MART_N0     = { transiente = false, dbt = true }
    MART_N1     = { transiente = false, dbt = true }
    QUARENTENA  = { transiente = true, dbt = false }
    VERIFICACAO = { transiente = false, dbt = true }
  }
}

resource "snowflake_database" "this" {
  name = local.nome
}

# XS consome 1 crédito por hora (ADR 0017). Nasce suspenso e retoma sozinho.
resource "snowflake_warehouse" "this" {
  name                = "${local.nome}_XS"
  warehouse_size      = "XSMALL"
  auto_suspend        = var.auto_suspend_segundos
  auto_resume         = "true"
  initially_suspended = true
}

resource "snowflake_schema" "this" {
  for_each = local.esquemas

  database                    = snowflake_database.this.name
  name                        = each.key
  is_transient                = each.value.transiente ? "true" : "false"
  data_retention_time_in_days = each.value.transiente ? 0 : null
}

# Papel do dbt: dono do que ele cria. Os papéis de leitura recebem SELECT por esquema.
resource "snowflake_account_role" "dbt" {
  name = "${local.nome}_DBT"
}

resource "snowflake_account_role" "leitor_n0" {
  name = "${local.nome}_LEITOR_N0"
}

resource "snowflake_account_role" "leitor_n1" {
  name = "${local.nome}_LEITOR_N1"
}

resource "snowflake_grant_privileges_to_account_role" "dbt_warehouse" {
  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["USAGE", "OPERATE"]

  on_account_object {
    object_type = "WAREHOUSE"
    object_name = snowflake_warehouse.this.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "dbt_banco" {
  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "DATABASE"
    object_name = snowflake_database.this.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "dbt_esquema" {
  for_each = { for nome, e in local.esquemas : nome => snowflake_schema.this[nome] if e.dbt }

  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["USAGE", "CREATE TABLE", "CREATE VIEW", "CREATE PROCEDURE"]

  on_schema {
    schema_name = each.value.fully_qualified_name
  }
}

# Leitura por nível: USAGE no banco e no esquema do nível, SELECT nas tabelas e
# visões atuais e futuras do esquema. Sem política por linha (ADR 0017).
locals {
  leitores = {
    N0 = { papel = snowflake_account_role.leitor_n0.name, esquema = "MART_N0" }
    N1 = { papel = snowflake_account_role.leitor_n1.name, esquema = "MART_N1" }
  }
}

resource "snowflake_grant_privileges_to_account_role" "leitor_banco" {
  for_each = local.leitores

  account_role_name = each.value.papel
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "DATABASE"
    object_name = snowflake_database.this.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "leitor_esquema" {
  for_each = local.leitores

  account_role_name = each.value.papel
  privileges        = ["USAGE"]

  on_schema {
    schema_name = snowflake_schema.this[each.value.esquema].fully_qualified_name
  }
}

# Tabelas e visões futuras: o mart do dbt nasce como tabela ou como visão, e o
# dbt é o dono dos dois. Não há objeto atual a conceder: o esquema nasce vazio.
locals {
  leitura_futura = {
    for par in setproduct(keys(local.leitores), ["TABLES", "VIEWS"]) :
    "${par[0]}-${par[1]}" => { nivel = par[0], tipo = par[1] }
  }
}

resource "snowflake_grant_privileges_to_account_role" "leitor_futuros" {
  for_each = local.leitura_futura

  account_role_name = local.leitores[each.value.nivel].papel
  privileges        = ["SELECT"]

  on_schema_object {
    future {
      object_type_plural = each.value.tipo
      in_schema          = snowflake_schema.this[local.leitores[each.value.nivel].esquema].fully_qualified_name
    }
  }
}

# Os papéis entram na hierarquia administrativa: o SYSADMIN enxerga o que eles criam.
resource "snowflake_grant_account_role" "ao_sysadmin" {
  for_each = {
    dbt       = snowflake_account_role.dbt.name
    leitor_n0 = snowflake_account_role.leitor_n0.name
    leitor_n1 = snowflake_account_role.leitor_n1.name
  }

  role_name        = each.value
  parent_role_name = "SYSADMIN"
}

# Usuário de serviço do dbt, só com par de chaves. A chave pública entra por
# variável; a privada e a passphrase ficam no segredo <ambiente>-dbt-chave.
resource "snowflake_service_user" "dbt" {
  name              = "${local.nome}_DBT"
  default_role      = snowflake_account_role.dbt.name
  default_warehouse = snowflake_warehouse.this.name
  rsa_public_key    = var.chave_publica_dbt
}

resource "snowflake_grant_account_role" "dbt_ao_usuario" {
  role_name = snowflake_account_role.dbt.name
  user_name = snowflake_service_user.dbt.name
}

output "banco" {
  value = snowflake_database.this.name
}

output "warehouse" {
  value = snowflake_warehouse.this.name
}

output "esquemas" {
  value = keys(snowflake_schema.this)
}

output "esquemas_do_dbt" {
  description = "Esquemas em que o dbt tem privilégio de escrita."
  value       = sort(keys(snowflake_grant_privileges_to_account_role.dbt_esquema))
}

output "leituras_futuras" {
  description = "Concessões de leitura por nível, como nivel-tipo."
  value       = sort(keys(snowflake_grant_privileges_to_account_role.leitor_futuros))
}

output "warehouse_tamanho" {
  value = snowflake_warehouse.this.warehouse_size
}

output "warehouse_auto_suspend" {
  value = snowflake_warehouse.this.auto_suspend
}

output "quarentena_transiente" {
  value = snowflake_schema.this["QUARENTENA"].is_transient
}

output "quarentena_retencao" {
  value = snowflake_schema.this["QUARENTENA"].data_retention_time_in_days
}

output "usuario_dbt" {
  value = snowflake_service_user.dbt.name
}

output "papel_dbt" {
  value = snowflake_account_role.dbt.name
}

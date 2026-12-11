# Escrita do agente de IA num ambiente do Snowflake, só na homologação: um papel de escrita independente e um
# usuário de serviço só dele, com par de chaves e sem senha. O usuário de leitura (módulo `leitura-ia-snowflake`)
# não recebe o papel de escrita: um usuário só com os dois papéis herdaria o DML na sessão de leitura pelos
# papéis secundários, e por isso o usuário de escrita desliga os papéis secundários (`NONE`). O papel tem USAGE
# no banco, no warehouse e nos esquemas, CREATE TABLE e CREATE VIEW por esquema, DML (SELECT, INSERT, UPDATE,
# DELETE e TRUNCATE) nas tabelas atuais e futuras e SELECT nas visões e nas tabelas externas atuais e futuras.
# Não recebe papel nenhum, não é concedido a papel pai, não tem stage, OWNERSHIP, ALL PRIVILEGES nem WITH GRANT
# OPTION e não entra na hierarquia do SYSADMIN. O warehouse e o resource monitor são os do módulo de leitura, e
# a cota deles é o teto de consumo do agente. O banco, os esquemas e o warehouse vêm de fora: este módulo só
# concede sobre eles, e a raiz o instancia com `depends_on` nos módulos que os criam.
# A validação do `ambiente` recusa qualquer valor que não seja HOMOLOGACAO: a produção só tem a leitura.
# Posse: o agente cria só objetos com prefixo `IA_` e os limpa. O papel não recebe OWNERSHIP, então os objetos
# que o dbt criar não ficam sob o controle dele, e um objeto `IA_*` que colidir com um modelo do dbt faz o
# `dbt run` falhar visível.
# Quem aplica precisa de um papel que crie usuário e conceda privilégios sobre esses objetos (na conta de
# trial, ACCOUNTADMIN).
# Fonte: provedor snowflakedb/snowflake 2.23.0, páginas dos recursos account_role,
# grant_privileges_to_account_role, grant_account_role e service_user (argumento
# `default_secondary_roles_option`), no repositório do provedor (tag v2.23.0,
# docs/resources). `CREATE TABLE` e `CREATE VIEW` são `SchemaPrivilege` em pkg/sdk/privileges.go e entram
# em `on_schema` com o nome qualificado do esquema; `TRUNCATE` é `SchemaObjectPrivilege` da mesma tag. O
# plural `EXTERNAL TABLES` é `PluralObjectTypeExternalTables` em pkg/sdk/object_types.go.

terraform {
  required_providers {
    snowflake = {
      source  = "snowflakedb/snowflake"
      version = "~> 2.23.0"
    }
  }
}

variable "ambiente" {
  description = "Sufixo do ambiente em maiúsculas. Só HOMOLOGACAO é aceito: a escrita do agente não existe em produção. Dá o nome ZELO_<ambiente>_IA_ESCRITA."
  type        = string

  validation {
    condition     = var.ambiente == "HOMOLOGACAO"
    error_message = "A escrita do agente só existe na homologação: o ambiente é HOMOLOGACAO."
  }
}

variable "banco" {
  description = "Nome do banco do ambiente, criado pelo módulo snowflake."
  type        = string
}

variable "esquemas" {
  description = "Esquemas do banco em que o agente escreve: TRATADA, INT, MART_N0 e QUARENTENA."
  type        = set(string)

  validation {
    condition     = length(var.esquemas) > 0
    error_message = "Sem esquema para escrever o papel não faria nada: informe ao menos um."
  }
}

variable "warehouse" {
  description = "Nome do warehouse do agente, criado pelo módulo leitura-ia-snowflake, que tem o resource monitor com a cota."
  type        = string
}

variable "chave_publica" {
  description = "Chave pública RSA do usuário de escrita do agente, em uma linha, sem cabeçalho nem rodapé. Nula até o desenvolvedor gerar o par."
  type        = string
  default     = null
}

locals {
  nome = "ZELO_${var.ambiente}_IA_ESCRITA"

  # DML só em tabelas. Visões e tabelas externas só leem: a TRATADA guarda as BRUTA_* e REJEITADOS_* como
  # tabela externa, que o SELECT em TABLES não alcança.
  privilegios_por_tipo = {
    "TABLES"          = ["SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE"]
    "VIEWS"           = ["SELECT"]
    "EXTERNAL TABLES" = ["SELECT"]
  }

  objetos = {
    for par in setproduct(var.esquemas, keys(local.privilegios_por_tipo)) :
    "${par[0]}-${par[1]}" => {
      esquema    = par[0]
      tipo       = par[1]
      privilegio = local.privilegios_por_tipo[par[1]]
    }
  }
}

resource "snowflake_account_role" "escrita" {
  name = local.nome
}

resource "snowflake_grant_privileges_to_account_role" "warehouse" {
  account_role_name = snowflake_account_role.escrita.name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "WAREHOUSE"
    object_name = var.warehouse
  }
}

resource "snowflake_grant_privileges_to_account_role" "banco" {
  account_role_name = snowflake_account_role.escrita.name
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "DATABASE"
    object_name = var.banco
  }
}

resource "snowflake_grant_privileges_to_account_role" "esquema" {
  for_each = var.esquemas

  account_role_name = snowflake_account_role.escrita.name
  privileges        = ["USAGE", "CREATE TABLE", "CREATE VIEW"]

  on_schema {
    schema_name = "\"${var.banco}\".\"${each.key}\""
  }
}

# Os objetos existentes e os que o dbt ou o Terraform criarem depois: o grant de futuros não alcança
# o que já existe, e o de existentes não alcança o que vem depois.
resource "snowflake_grant_privileges_to_account_role" "objetos_atuais" {
  for_each = local.objetos

  account_role_name = snowflake_account_role.escrita.name
  privileges        = each.value.privilegio

  on_schema_object {
    all {
      object_type_plural = each.value.tipo
      in_schema          = "\"${var.banco}\".\"${each.value.esquema}\""
    }
  }
}

resource "snowflake_grant_privileges_to_account_role" "objetos_futuros" {
  for_each = local.objetos

  account_role_name = snowflake_account_role.escrita.name
  privileges        = each.value.privilegio

  on_schema_object {
    future {
      object_type_plural = each.value.tipo
      in_schema          = "\"${var.banco}\".\"${each.value.esquema}\""
    }
  }
}

# Usuário de serviço só com par de chaves, sem senha. Sem papéis secundários: a sessão tem só o papel de
# escrita. A chave pública entra por variável; a privada fica com o desenvolvedor, fora do repositório.
resource "snowflake_service_user" "this" {
  name                           = local.nome
  default_role                   = snowflake_account_role.escrita.name
  default_warehouse              = var.warehouse
  default_secondary_roles_option = "NONE"
  rsa_public_key                 = var.chave_publica
}

resource "snowflake_grant_account_role" "ao_usuario" {
  role_name = snowflake_account_role.escrita.name
  user_name = snowflake_service_user.this.name
}

output "papel" {
  description = "Nome do papel de escrita do agente."
  value       = snowflake_account_role.escrita.name
}

output "usuario" {
  description = "Nome do usuário de serviço de escrita do agente."
  value       = snowflake_service_user.this.name
}

output "esquemas_escritos" {
  description = "Esquemas em que o agente cria tabelas e visões, em ordem alfabética."
  value       = sort(tolist(var.esquemas))
}

output "chave_publica" {
  description = "Chave pública RSA do usuário de escrita, a mesma da variável. Não é segredo: serve para o teste de fiação da raiz conferir que não é a chave da leitura."
  value       = snowflake_service_user.this.rsa_public_key
}

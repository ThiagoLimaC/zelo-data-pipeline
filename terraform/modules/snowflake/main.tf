# Um ambiente do Snowflake (ADR 0017): banco, warehouse XS, um esquema por camada (BRUTA, REJEITADOS,
# STAGING, INT, marts, quarentena e mês fechado) e o CONTROLE do estado das sources, papéis por esquema
# e o usuário de serviço do dbt com par de chaves (ADR 0009).
# Nenhum dado pessoal entra em nome de objeto nem em comentário (ADR 0017, residência).
# Fonte dos recursos: provedor snowflakedb/snowflake 2.23.0 (páginas de
# warehouse, schema, service_user, grant_privileges_to_account_role,
# grant_account_role, stage_external_s3, external_table,
# table e grant_ownership, no registro do Terraform).

terraform {
  required_providers {
    snowflake = {
      source  = "snowflakedb/snowflake"
      version = "~> 2.23.0"
    }
  }
}

variable "ambiente" {
  description = "Sufixo do ambiente em maiúsculas (PROD ou HOMOLOGACAO). Dá o nome ZELO_<ambiente>."
  type        = string

  validation {
    condition     = can(regex("^[A-Z]+$", var.ambiente))
    error_message = "O ambiente usa só letras maiúsculas, como PROD ou HOMOLOGACAO."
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

variable "bucket_bruta" {
  description = "Bucket S3 da camada bruta. Nulo (ou sem a chave de leitura) desliga a leitura do S3: stages e tabelas externas."
  type        = string
  default     = null
}

variable "bucket_rejeitados" {
  description = "Bucket S3 de rejeitados/, com o CPF malformado e o HMAC (expiração de 60 dias)."
  type        = string
  default     = null
}

variable "chave_aws_leitura" {
  description = "Chave de acesso (id e segredo) do usuário IAM que lê os dois buckets. Os stages de leitura a usam no lugar de uma integração de storage. Nula desliga a leitura do S3."
  type        = object({ id = string, segredo = string })
  default     = null
  sensitive   = true
}

variable "bucket_mes_fechado" {
  description = "Bucket S3 do mês fechado (Object Lock sem retenção padrão). Nulo (ou sem a chave de escrita) desliga o stage do `COPY INTO`."
  type        = string
  default     = null
}

variable "chave_aws_escrita" {
  description = "Chave de acesso (id e segredo) do usuário IAM que grava o mês fechado. O stage do `COPY INTO` a usa no lugar de uma integração de storage. Nula desliga o stage do mês fechado."
  type        = object({ id = string, segredo = string })
  default     = null
  sensitive   = true
}

variable "chaves_publicas" {
  description = "Chaves públicas RSA dos usuários de serviço, em uma linha, sem cabeçalho, por nome: qualidade, elimina_hmac e mes_fechado. Chave ausente deixa o usuário sem chave até o desenvolvedor gerar o par."
  type        = map(string)
  default     = {}
}

locals {
  nome = "ZELO_${var.ambiente}"

  # Um esquema por camada. BRUTA e REJEITADOS guardam as tabelas externas e os stages sobre o S3, e os
  # rejeitados ficam à parte porque levam o HMAC. MES_FECHADO guarda só o stage de escrita, longe dos marts.
  # A quarentena é TRANSIENT, sem Fail-safe, e com Time Travel 0 para a eliminação do titular não deixar o
  # dado no histórico (retencao-e-exclusao, seção 6). `dbt` diz onde o dbt cria objeto: ele não escreve na
  # bruta, na quarentena nem no mês fechado (camadas-e-modelo-temporal, "Quem não escreve"). CONTROLE não é
  # camada de dado: guarda o estado de cada source, que a qualidade grava e o dbt só lê.
  esquemas = {
    BRUTA       = { transiente = false, dbt = false }
    REJEITADOS  = { transiente = false, dbt = false }
    STAGING     = { transiente = false, dbt = true }
    INT         = { transiente = false, dbt = true }
    MART_N0     = { transiente = false, dbt = true }
    MART_N1     = { transiente = false, dbt = true }
    QUARENTENA  = { transiente = true, dbt = false }
    MES_FECHADO = { transiente = false, dbt = false }
    CONTROLE    = { transiente = false, dbt = false }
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
    dbt          = snowflake_account_role.dbt.name
    leitor_n0    = snowflake_account_role.leitor_n0.name
    leitor_n1    = snowflake_account_role.leitor_n1.name
    qualidade    = snowflake_account_role.qualidade.name
    elimina_hmac = snowflake_account_role.elimina_hmac.name
    mes_fechado  = snowflake_account_role.mes_fechado.name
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

# Leitura da bruta e dos rejeitados pelo Snowflake (ADR 0005, ti-32) e quarentena (ADR 0012, ti-35).
# As colunas saem dos contratos ODCS, a mesma fonte do conversor do Soda em
# src/zelo_pipeline/adapters/checks_soda.py: os nomes BRUTA.<PREFIXO><TABELA>, REJEITADOS.<PREFIXO><TABELA>
# e QUARENTENA.<PREFIXO><TABELA> e as colunas de mascaramento valem nos dois lados. Neste módulo, uma source
# nova entra com o contrato e uma linha em `contratos`; `dataset` é a pasta que o dlt cria no bucket.
locals {
  # `nonsensitive` só do teste de nulo: a chave em si segue sensível, mas `count` não aceita condição sensível.
  leitura_s3 = var.bucket_bruta != null && var.bucket_rejeitados != null && nonsensitive(var.chave_aws_leitura != null)

  # O sintético da etapa 0 não tem prefixo nas tabelas.
  contratos = {
    sintetico = { arquivo = "zelo_sintetico.odcs.yaml", dataset = "dlt", prefixo = "" }
    source1   = { arquivo = "source1.odcs.yaml", dataset = "source1", prefixo = "SOURCE1_" }
  }

  odcs = { for k, c in local.contratos : k => yamldecode(file("${path.module}/../../../contracts/${c.arquivo}")) }

  # `number` vira FLOAT: a bruta guarda o valor sem arredondar, e o dbt converte no stg.
  tipos = { string = "VARCHAR", date = "DATE", number = "FLOAT", integer = "NUMBER(38,0)", timestamp = "TIMESTAMP_NTZ" }

  # A chave é o prefixo em minúsculas mais a tabela (`contratos`, `source1_contratos`): em maiúsculas, é o
  # nome da relação.
  tabelas = merge([
    for k, c in local.contratos : {
      for t in local.odcs[k].schema : "${lower(c.prefixo)}${t.name}" => {
        contrato = k
        tabela   = t.name
        pessoal  = anytrue([for p in t.properties : contains([for x in try(p.customProperties, []) : x.property], "dado_pessoal")])
        chave    = [for p in t.properties : p.name if try(p.primaryKey, false)]
        comuns = [
          for p in t.properties : { name = p.name, type = local.tipos[p.logicalType] }
          if !contains([for x in try(p.customProperties, []) : x.property], "dado_pessoal")
        ]
      }
    }
  ]...)

  # O que o mascaramento publica na bruta: o CPF sai, entram o substituto e o motivo. O HMAC só existe
  # nos rejeitados e na quarentena (regra 6).
  colunas_bruta = {
    for n, t in local.tabelas : n => concat(
      t.comuns,
      [for c in ["id_substituto", "cpf_motivo"] : { name = c, type = "VARCHAR" } if t.pessoal]
    )
  }

  colunas_rejeitados = {
    for n, t in local.tabelas : n => concat(local.colunas_bruta[n], [{ name = "cpf_hmac", type = "VARCHAR" }]) if t.pessoal
  }

  colunas_quarentena = {
    for n, t in local.tabelas : n => concat(
      local.colunas_bruta[n],
      [for c in ["cpf_hmac"] : { name = c, type = "VARCHAR" } if t.pessoal],
      [
        { name = "data_particao", type = "DATE" },
        { name = "regra", type = "VARCHAR" },
        { name = "versao_regra", type = "NUMBER(38,0)" },
      ]
    )
  }

  # Um stage por bucket e dataset do dlt, no esquema da camada; a tabela externa lê só `<dataset>/<tabela>/`.
  # A chave leva o esquema porque a bruta e os rejeitados têm nomes iguais.
  stages = local.leitura_s3 ? merge([
    for k, c in local.contratos : {
      "BRUTA.STAGE_${upper(k)}" = {
        esquema = "BRUTA", nome = "STAGE_${upper(k)}", url = "s3://${var.bucket_bruta}/${c.dataset}/"
      }
      "REJEITADOS.STAGE_${upper(k)}" = {
        esquema = "REJEITADOS", nome = "STAGE_${upper(k)}", url = "s3://${var.bucket_rejeitados}/${c.dataset}/"
      }
    }
  ]...) : {}

  externas = local.leitura_s3 ? merge(
    {
      for n, c in local.colunas_bruta : "BRUTA.${upper(n)}" => {
        esquema = "BRUTA", nome = upper(n), tabela = local.tabelas[n].tabela,
        stage   = "STAGE_${upper(local.tabelas[n].contrato)}", colunas = c
      }
    },
    {
      for n, c in local.colunas_rejeitados : "REJEITADOS.${upper(n)}" => {
        esquema = "REJEITADOS", nome = upper(n), tabela = local.tabelas[n].tabela,
        stage   = "STAGE_${upper(local.tabelas[n].contrato)}", colunas = c
      }
    }
  ) : {}
}

# Os stages leem com a chave de acesso de um usuário IAM, não com uma integração de storage: a
# integração da conta de trial não conseguia assumir o papel da AWS. A chave é de longa duração e vem
# do estado da raiz da AWS. O provedor não lê as credenciais de volta (o Snowflake não as devolve no
# DESCRIBE), então uma troca de chave só aparece no plano se a variável mudar.
resource "snowflake_stage_external_s3" "this" {
  for_each = local.stages

  database = snowflake_database.this.name
  schema   = snowflake_schema.this[each.value.esquema].name
  name     = each.value.nome
  url      = each.value.url

  credentials {
    aws_key_id     = var.chave_aws_leitura.id
    aws_secret_key = var.chave_aws_leitura.segredo
  }
}

# Sem atualização automática (não há fila de eventos) e sem refresh na criação (a confiança com a
# AWS ainda pode não existir). A tarefa de qualidade atualiza a partição do dia.
resource "snowflake_external_table" "this" {
  for_each = local.externas

  database          = snowflake_database.this.name
  schema            = snowflake_schema.this[each.value.esquema].name
  name              = each.value.nome
  file_format       = "TYPE = PARQUET"
  location          = "@${snowflake_database.this.name}.${each.value.esquema}.${each.value.stage}/${each.value.tabela}/"
  auto_refresh      = false
  refresh_on_create = false
  partition_by      = ["DATA_PARTICAO"]

  dynamic "column" {
    for_each = each.value.colunas
    content {
      name = upper(column.value.name)
      type = column.value.type
      as   = "(VALUE:${column.value.name}::${column.value.type})"
    }
  }

  # A data vem do caminho data=AAAA-MM-DD/, não de uma coluna do arquivo.
  column {
    name = "DATA_PARTICAO"
    type = "DATE"
    as   = "TO_DATE(SPLIT_PART(SPLIT_PART(METADATA$FILENAME, 'data=', 2), '/', 1))"
  }

  depends_on = [snowflake_stage_external_s3.this]

  # O Snowflake não deixa apagar nem recriar um stage com tabela externa ativa (erro 093694). Trocar a
  # chave de acesso do stage o recria, então a tabela externa é recriada junto, antes do stage. A referência
  # é ao `for_each` inteiro: qualquer mudança em um stage recria todas as tabelas externas do ambiente.
  lifecycle {
    replace_triggered_by = [snowflake_stage_external_s3.this]
  }
}

resource "snowflake_table" "quarentena" {
  for_each = local.colunas_quarentena

  database                    = snowflake_database.this.name
  schema                      = snowflake_schema.this["QUARENTENA"].name
  name                        = upper(each.key)
  data_retention_time_in_days = 0

  dynamic "column" {
    for_each = each.value
    content {
      name = upper(column.value.name)
      type = column.value.type
    }
  }
}

# Uma linha por source, tabela e partição que a qualidade mediu, gravada na transação da quarentena. O
# fechamento só conta o lote que tem medição. Não leva dado de registro.
locals {
  colunas_das_medicoes = [
    { name = "SOURCE", type = "VARCHAR" },
    { name = "TABELA", type = "VARCHAR" },
    { name = "DATA_PARTICAO", type = "DATE" },
    { name = "REGRAS", type = "VARCHAR" },
    { name = "TOTAL", type = "NUMBER(38,0)" },
    { name = "MEDIDA_EM", type = "TIMESTAMP_NTZ" },
  ]
  privilegios_nas_medicoes = ["INSERT", "DELETE", "SELECT"]
}

resource "snowflake_table" "medicoes" {
  database                    = snowflake_database.this.name
  schema                      = snowflake_schema.this["QUARENTENA"].name
  name                        = "MEDICOES"
  data_retention_time_in_days = 0

  dynamic "column" {
    for_each = local.colunas_das_medicoes
    content {
      name = column.value.name
      type = column.value.type
    }
  }
}

# Estado de cada source integrada no mês, uma linha por (source, mês). A tarefa do estado, com o papel de
# qualidade, substitui a linha com DELETE e INSERT numa transação, e ATUALIZADO_EM é UTC (SYSDATE()).
# O dbt só lê. Não leva dado de registro.
locals {
  colunas_das_sources = [
    { name = "SOURCE", type = "VARCHAR" },
    { name = "MES_REFERENCIA", type = "DATE" },
    { name = "ESTADO", type = "VARCHAR" },
    { name = "DATA_ESPERADA", type = "DATE" },
    { name = "DIAS_FALTANTES", type = "NUMBER(38,0)" },
    { name = "ATUALIZADO_EM", type = "TIMESTAMP_NTZ" },
  ]
}

resource "snowflake_table" "sources" {
  database = snowflake_database.this.name
  schema   = snowflake_schema.this["CONTROLE"].name
  name     = "SOURCES"

  dynamic "column" {
    for_each = local.colunas_das_sources
    content {
      name = column.value.name
      type = column.value.type
    }
  }
}

# Montado dos nomes, que o plano conhece, para o teste conferir em que tabela cada concessão cai.
locals {
  nome_das_sources = "\"${snowflake_database.this.name}\".\"${snowflake_table.sources.schema}\".\"${snowflake_table.sources.name}\""
}

# Qualidade: lê a bruta e os rejeitados (tabelas externas na BRUTA e em REJEITADOS) e escreve na quarentena. O REFRESH da tabela
# externa exige ser dona dela e ter USAGE no stage (documentação do ALTER EXTERNAL TABLE).
# Reexecutar a data refaz a partição da quarentena: o DELETE com WHERE e o INSERT ... SELECT pedem
# SELECT (ti-35, pergunta sobre o privilégio).
resource "snowflake_account_role" "qualidade" {
  name = "${local.nome}_QUALIDADE"
}

# Eliminação do HMAC no fechamento do mês e no reprocessamento. O UPDATE do Snowflake é por tabela,
# não por coluna: restringir à coluna do HMAC fica com a tarefa que usa o papel.
resource "snowflake_account_role" "elimina_hmac" {
  name = "${local.nome}_ELIMINA_HMAC"
}

# Cópia do mês fechado (ADR 0011): lê o mart, o par do `int` e a quarentena do mês e grava no stage
# externo do bucket final. Não lê a bruta nem o mapa, e o HMAC já saiu da quarentena quando ela roda.
resource "snowflake_account_role" "mes_fechado" {
  name = "${local.nome}_MES_FECHADO"
}

locals {
  papeis_de_qualidade = {
    qualidade    = snowflake_account_role.qualidade.name
    elimina_hmac = snowflake_account_role.elimina_hmac.name
    mes_fechado  = snowflake_account_role.mes_fechado.name
  }

  # Esquemas de que cada papel precisa enxergar.
  uso_de_esquema = {
    for par in [
      { papel = "qualidade", esquema = "BRUTA" },
      { papel = "qualidade", esquema = "REJEITADOS" },
      { papel = "qualidade", esquema = "QUARENTENA" },
      { papel = "qualidade", esquema = "CONTROLE" },
      { papel = "elimina_hmac", esquema = "QUARENTENA" },
      { papel = "mes_fechado", esquema = "MES_FECHADO" },
      { papel = "mes_fechado", esquema = "INT" },
      { papel = "mes_fechado", esquema = "MART_N0" },
      { papel = "mes_fechado", esquema = "QUARENTENA" },
    ] : "${par.papel}-${par.esquema}" => par
  }

  privilegios_na_quarentena = {
    qualidade    = ["INSERT", "DELETE", "SELECT"]
    elimina_hmac = ["UPDATE", "SELECT"]
  }

  grants_na_quarentena = {
    for par in setproduct(keys(local.privilegios_na_quarentena), keys(local.colunas_quarentena)) :
    "${par[0]}-${par[1]}" => { papel = par[0], tabela = par[1] }
  }
}

resource "snowflake_grant_privileges_to_account_role" "qualidade_warehouse" {
  for_each = local.papeis_de_qualidade

  account_role_name = each.value
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "WAREHOUSE"
    object_name = snowflake_warehouse.this.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "qualidade_banco" {
  for_each = local.papeis_de_qualidade

  account_role_name = each.value
  privileges        = ["USAGE"]

  on_account_object {
    object_type = "DATABASE"
    object_name = snowflake_database.this.name
  }
}

resource "snowflake_grant_privileges_to_account_role" "qualidade_esquema" {
  for_each = local.uso_de_esquema

  account_role_name = local.papeis_de_qualidade[each.value.papel]
  privileges        = ["USAGE"]

  on_schema {
    schema_name = snowflake_schema.this[each.value.esquema].fully_qualified_name
  }
}

resource "snowflake_grant_privileges_to_account_role" "qualidade_quarentena" {
  for_each = local.grants_na_quarentena

  account_role_name = local.papeis_de_qualidade[each.value.papel]
  privileges        = local.privilegios_na_quarentena[each.value.papel]

  on_schema_object {
    object_name = snowflake_table.quarentena[each.value.tabela].fully_qualified_name
    object_type = "TABLE"
  }
}

resource "snowflake_grant_privileges_to_account_role" "qualidade_medicoes" {
  account_role_name = snowflake_account_role.qualidade.name
  privileges        = local.privilegios_nas_medicoes

  on_schema_object {
    object_name = snowflake_table.medicoes.fully_qualified_name
    object_type = "TABLE"
  }
}

resource "snowflake_grant_privileges_to_account_role" "qualidade_sources" {
  account_role_name = snowflake_account_role.qualidade.name
  privileges        = ["SELECT", "INSERT", "DELETE"]

  on_schema_object {
    object_name = local.nome_das_sources
    object_type = "TABLE"
  }
}

resource "snowflake_grant_privileges_to_account_role" "dbt_sources" {
  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["SELECT"]

  on_schema_object {
    object_name = local.nome_das_sources
    object_type = "TABLE"
  }
}

resource "snowflake_grant_privileges_to_account_role" "qualidade_stage" {
  for_each = snowflake_stage_external_s3.this

  account_role_name = snowflake_account_role.qualidade.name
  privileges        = ["USAGE"]

  on_schema_object {
    object_name = each.value.fully_qualified_name
    object_type = "STAGE"
  }
}

resource "snowflake_grant_ownership" "externa_para_qualidade" {
  for_each = snowflake_external_table.this

  account_role_name = snowflake_account_role.qualidade.name

  # O grant futuro do agente de IA já alcança a tabela externa na criação, e o Snowflake recusa a troca de dono de
  # objeto com concessão sem COPY ou REVOKE.
  outbound_privileges = "COPY"

  on {
    object_type = "EXTERNAL TABLE"
    object_name = each.value.fully_qualified_name
  }
}

# Leitura do dbt sobre o que ele não escreve: as tabelas externas da bruta (stg), a quarentena, de
# onde o int tira o registro rejeitado, e o controle das sources. Os rejeitados ficam de fora, porque
# guardam o HMAC. Na BRUTA e no CONTROLE o dbt tem só USAGE e SELECT, sem CREATE.
resource "snowflake_grant_privileges_to_account_role" "dbt_so_uso" {
  for_each = { for e in ["BRUTA", "CONTROLE"] : e => snowflake_schema.this[e] }

  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["USAGE"]

  # Montado dos nomes, que o plano conhece, para o teste conferir o esquema concedido.
  on_schema {
    schema_name = "\"${snowflake_database.this.name}\".\"${each.value.name}\""
  }
}

# A posse das externas é do papel de qualidade, e o SELECT do dbt entra depois da troca de dono.
resource "snowflake_grant_privileges_to_account_role" "dbt_externas" {
  for_each = { for k, t in snowflake_external_table.this : k => t if local.externas[k].esquema == "BRUTA" }

  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["SELECT"]

  on_schema_object {
    object_name = each.value.fully_qualified_name
    object_type = "EXTERNAL TABLE"
  }

  depends_on = [snowflake_grant_ownership.externa_para_qualidade]
}

resource "snowflake_grant_privileges_to_account_role" "dbt_quarentena_esquema" {
  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["USAGE"]

  on_schema {
    schema_name = snowflake_schema.this["QUARENTENA"].fully_qualified_name
  }
}

# O Snowflake não concede SELECT por coluna, e a tabela da quarentena guarda o HMAC. O dbt lê uma
# visão só com a chave e a partição, o bastante para tirar o rejeitado do int.
locals {
  colunas_visao_de_chaves = {
    for n, t in local.tabelas : n => concat(t.chave, ["data_particao"])
  }
}

resource "snowflake_view" "chaves_da_quarentena" {
  for_each = local.colunas_visao_de_chaves

  database  = snowflake_database.this.name
  schema    = snowflake_schema.this["QUARENTENA"].name
  name      = "CHAVES_${upper(each.key)}"
  statement = "SELECT ${join(", ", [for c in each.value : upper(c)])} FROM ${snowflake_table.quarentena[each.key].fully_qualified_name}"
}

resource "snowflake_grant_privileges_to_account_role" "dbt_quarentena" {
  for_each = snowflake_view.chaves_da_quarentena

  account_role_name = snowflake_account_role.dbt.name
  privileges        = ["SELECT"]

  on_schema_object {
    object_name = each.value.fully_qualified_name
    object_type = "VIEW"
  }
}

output "banco" {
  description = "Nome do banco do Snowflake."
  value       = snowflake_database.this.name
}

output "warehouse" {
  description = "Nome do warehouse."
  value       = snowflake_warehouse.this.name
}

output "esquemas" {
  description = "Nomes dos esquemas criados no banco."
  value       = keys(snowflake_schema.this)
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
  description = "Tamanho do warehouse."
  value       = snowflake_warehouse.this.warehouse_size
}

output "warehouse_auto_suspend" {
  description = "Segundos de inatividade até o warehouse suspender."
  value       = snowflake_warehouse.this.auto_suspend
}

output "quarentena_transiente" {
  description = "Diz se o esquema da quarentena é transiente."
  value       = snowflake_schema.this["QUARENTENA"].is_transient
}

output "quarentena_retencao" {
  description = "Dias de retenção do Time Travel no esquema da quarentena."
  value       = snowflake_schema.this["QUARENTENA"].data_retention_time_in_days
}

output "usuario_dbt" {
  description = "Nome do usuário de serviço do dbt."
  value       = snowflake_service_user.dbt.name
}

output "papel_dbt" {
  description = "Nome do papel do dbt."
  value       = snowflake_account_role.dbt.name
}

output "leitura_s3" {
  description = "Verdadeiro se os stages e as tabelas externas de leitura existem neste ambiente."
  type        = bool
  value       = local.leitura_s3
}

output "tabelas_externas" {
  description = "Tabelas externas sobre a bruta e os rejeitados, como ESQUEMA.NOME, em ordem alfabética."
  value       = sort([for t in snowflake_external_table.this : "${t.schema}.${t.name}"])
}

output "tabelas_quarentena" {
  description = "Tabelas da quarentena, uma por tabela de cada contrato, pela chave com o prefixo em minúsculas."
  value       = sort(keys(snowflake_table.quarentena))
}

output "concessoes_na_troca_de_dono" {
  description = "O que a troca de dono faz com as concessões de cada tabela externa, por ESQUEMA.NOME."
  type        = map(string)
  value       = { for n, g in snowflake_grant_ownership.externa_para_qualidade : n => g.outbound_privileges }
}

output "stages" {
  description = "URL de cada stage de leitura, por ESQUEMA.NOME."
  type        = map(string)
  value       = { for s in snowflake_stage_external_s3.this : "${s.schema}.${s.name}" => s.url }
}

output "locais_das_externas" {
  description = "Stage e pasta que cada tabela externa lê, por ESQUEMA.NOME."
  type        = map(string)
  value       = { for t in snowflake_external_table.this : "${t.schema}.${t.name}" => t.location }
}

output "nomes_na_quarentena" {
  description = "Nomes, na quarentena, da tabela e das visões de chaves e do mês fechado, pela chave da tabela."
  type        = object({ tabelas = map(string), chaves = map(string), mes_fechado = map(string) })
  value = {
    tabelas     = { for n, t in snowflake_table.quarentena : n => t.name }
    chaves      = { for n, v in snowflake_view.chaves_da_quarentena : n => v.name }
    mes_fechado = { for n, v in snowflake_view.mes_fechado : n => v.name }
  }
}

output "colunas_publicadas" {
  description = "Colunas da bruta por tabela, na ordem do mascaramento (sem o HMAC)."
  value       = { for n, c in local.colunas_bruta : n => [for x in c : x.name] }
}

output "colunas_quarentena" {
  description = "Colunas da quarentena por tabela, com o HMAC e as de controle."
  value       = { for n, c in local.colunas_quarentena : n => [for x in c : x.name] }
}

# Escrita do mês fechado: o stage externo que o `COPY INTO <location>` usa, com a chave do usuário que
# só enxerga o bucket final (a de leitura não o enxerga).
locals {
  escrita_s3 = var.bucket_mes_fechado != null && nonsensitive(var.chave_aws_escrita != null)
}

resource "snowflake_stage_external_s3" "mes_fechado" {
  count = local.escrita_s3 ? 1 : 0

  database = snowflake_database.this.name
  schema   = snowflake_schema.this["MES_FECHADO"].name
  name     = "STAGE_COPIA"
  url      = "s3://${var.bucket_mes_fechado}/"

  credentials {
    aws_key_id     = var.chave_aws_escrita.id
    aws_secret_key = var.chave_aws_escrita.segredo
  }
}

resource "snowflake_grant_privileges_to_account_role" "mes_fechado_stage" {
  count = local.escrita_s3 ? 1 : 0

  account_role_name = snowflake_account_role.mes_fechado.name
  privileges        = ["USAGE"]

  on_schema_object {
    object_name = snowflake_stage_external_s3.mes_fechado[0].fully_qualified_name
    object_type = "STAGE"
  }
}

# O mart e o par são tabelas do dbt, que nascem a cada `dbt run`: o SELECT vale para as futuras.
resource "snowflake_grant_privileges_to_account_role" "mes_fechado_futuras" {
  for_each = { for e in ["INT", "MART_N0"] : e => snowflake_schema.this[e] }

  account_role_name = snowflake_account_role.mes_fechado.name
  privileges        = ["SELECT"]

  on_schema_object {
    future {
      object_type_plural = "TABLES"
      in_schema          = each.value.fully_qualified_name
    }
  }
}

# O dbt já pode ter criado as tabelas: o grant de futuras não as alcança, então as atuais entram também.
resource "snowflake_grant_privileges_to_account_role" "mes_fechado_existentes" {
  for_each = { for e in ["INT", "MART_N0"] : e => snowflake_schema.this[e] }

  account_role_name = snowflake_account_role.mes_fechado.name
  privileges        = ["SELECT"]

  on_schema_object {
    all {
      object_type_plural = "TABLES"
      in_schema          = each.value.fully_qualified_name
    }
  }
}

# O Snowflake não concede SELECT por coluna e a tabela da quarentena guarda o HMAC, então o mês
# fechado lê uma visão por tabela sem o `cpf_hmac` (como o dbt lê as visões de chave). O privilégio
# fecha o que a ordem da DAG só protegia: a cópia vai para um bucket travado por 5 anos, sem contorno.
locals {
  colunas_visao_do_mes_fechado = {
    for n, colunas in local.colunas_quarentena : n => [for c in colunas : c.name if c.name != "cpf_hmac"]
  }
}

resource "snowflake_view" "mes_fechado" {
  for_each = local.colunas_visao_do_mes_fechado

  database  = snowflake_database.this.name
  schema    = snowflake_schema.this["QUARENTENA"].name
  name      = "MES_FECHADO_${upper(each.key)}"
  statement = "SELECT ${join(", ", [for c in each.value : upper(c)])} FROM ${snowflake_table.quarentena[each.key].fully_qualified_name}"
}

resource "snowflake_grant_privileges_to_account_role" "mes_fechado_quarentena" {
  for_each = snowflake_view.mes_fechado

  account_role_name = snowflake_account_role.mes_fechado.name
  privileges        = ["SELECT"]

  on_schema_object {
    object_name = each.value.fully_qualified_name
    object_type = "VIEW"
  }
}

output "colunas_visao_do_mes_fechado" {
  description = "Colunas de cada visão da quarentena que o mês fechado lê, sem a coluna do HMAC."
  value       = local.colunas_visao_do_mes_fechado
}

# Usuários de serviço do Soda, da eliminação do HMAC e do mês fechado, cada um com o seu papel e o
# seu par de chaves: a chave pública vem por variável, a privada fica no
# segredo <ambiente>-<nome>-chave, com o valor gravado pelo desenvolvedor.
resource "snowflake_service_user" "fluxo" {
  for_each = {
    qualidade    = snowflake_account_role.qualidade.name
    elimina_hmac = snowflake_account_role.elimina_hmac.name
    mes_fechado  = snowflake_account_role.mes_fechado.name
  }

  name              = each.value
  default_role      = each.value
  default_warehouse = snowflake_warehouse.this.name
  rsa_public_key    = try(var.chaves_publicas[each.key], null)
}

resource "snowflake_grant_account_role" "fluxo_ao_usuario" {
  for_each = snowflake_service_user.fluxo

  role_name = local.papeis_de_qualidade[each.key]
  user_name = each.value.name
}

output "stage_mes_fechado" {
  description = "Stage externo do bucket do mês fechado, como ESQUEMA.NOME, ou nulo sem a chave de escrita."
  value       = local.escrita_s3 ? "${snowflake_stage_external_s3.mes_fechado[0].schema}.${snowflake_stage_external_s3.mes_fechado[0].name}" : null
}

output "papel_mes_fechado" {
  description = "Papel que copia o mês fechado: lê o mart, o par e a quarentena e usa o stage de escrita."
  value       = snowflake_account_role.mes_fechado.name
}

output "usuarios_de_servico" {
  description = "Usuário de serviço de cada tarefa do fluxo (Soda, eliminação do HMAC e mês fechado), por nome."
  value       = { for k, u in snowflake_service_user.fluxo : k => u.name }
}

output "papel_qualidade" {
  description = "Papel que lê a bruta e escreve na quarentena."
  value       = snowflake_account_role.qualidade.name
}

output "papel_elimina_hmac" {
  description = "Papel que elimina o HMAC da quarentena, usado só no fechamento do mês e no reprocessamento."
  value       = snowflake_account_role.elimina_hmac.name
}

output "medicoes" {
  description = "Tabela das medições: nome, colunas e os privilégios do papel de qualidade."
  type        = object({ nome = string, colunas = list(string), privilegios = set(string) })
  value = {
    nome        = snowflake_table.medicoes.name
    colunas     = [for c in local.colunas_das_medicoes : c.name]
    privilegios = snowflake_grant_privileges_to_account_role.qualidade_medicoes.privileges
  }
}

output "controle_das_sources" {
  description = "Tabela do estado das sources: esquema, nome, colunas com o tipo e, por papel, os privilégios e a tabela da concessão."
  type        = object({ esquema = string, nome = string, colunas = list(string), privilegios = map(set(string)), concessoes_em = map(string) })
  value = {
    esquema = snowflake_table.sources.schema
    nome    = snowflake_table.sources.name
    colunas = [for c in snowflake_table.sources.column : "${c.name} ${c.type}"]
    privilegios = {
      for g in [
        snowflake_grant_privileges_to_account_role.qualidade_sources,
        snowflake_grant_privileges_to_account_role.dbt_sources,
      ] : g.account_role_name => g.privileges
    }
    concessoes_em = {
      for g in [
        snowflake_grant_privileges_to_account_role.qualidade_sources,
        snowflake_grant_privileges_to_account_role.dbt_sources,
      ] : g.account_role_name => one(g.on_schema_object).object_name
    }
  }
}

output "privilegios_na_quarentena" {
  description = "Privilégios de cada papel de qualidade nas tabelas da quarentena."
  value       = local.privilegios_na_quarentena
}

output "esquemas_com_usage_do_dbt" {
  description = "Esquemas em que o dbt tem USAGE, com ou sem privilégio de criação."
  type        = list(string)
  value = sort(concat(
    keys(snowflake_grant_privileges_to_account_role.dbt_esquema),
    keys(snowflake_grant_privileges_to_account_role.dbt_so_uso),
    [snowflake_schema.this["QUARENTENA"].name],
  ))
}

output "privilegios_so_de_uso_do_dbt" {
  description = "Privilégios do dbt nos esquemas em que ele não cria nada, fora a quarentena, pelo nome qualificado."
  type        = map(set(string))
  value       = { for g in snowflake_grant_privileges_to_account_role.dbt_so_uso : one(g.on_schema).schema_name => g.privileges }
}

output "esquemas_do_fluxo" {
  description = "Esquemas que cada papel do fluxo (qualidade, eliminação do HMAC e mês fechado) enxerga, como papel-ESQUEMA."
  type        = list(string)
  value       = sort(keys(snowflake_grant_privileges_to_account_role.qualidade_esquema))
}

output "leituras_do_dbt" {
  description = "O que o dbt lê sem escrever: as tabelas externas da bruta e as visões de chave da quarentena."
  value = {
    externas   = sort(keys(snowflake_grant_privileges_to_account_role.dbt_externas))
    quarentena = sort(keys(snowflake_grant_privileges_to_account_role.dbt_quarentena))
  }
}

output "colunas_visao_de_chaves" {
  description = "Colunas da visão de chaves da quarentena por tabela: a chave e a partição, sem coluna pessoal."
  value       = local.colunas_visao_de_chaves
}

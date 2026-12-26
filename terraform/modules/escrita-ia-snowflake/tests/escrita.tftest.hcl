# Confere, sem credencial, o que o papel de escrita do agente de IA pode no Snowflake: lista fechada de
# privilégios, nenhum papel concedido a ele ou por ele, concessão só ao usuário de escrita que o módulo cria e recusa de qualquer
# ambiente que não seja a homologação. Os valores esperados vêm da decisão de acesso do papel de escrita, não da
# execução do módulo.
# Fonte: https://developer.hashicorp.com/terraform/language/tests/mocking

mock_provider "snowflake" {}

variables {
  ambiente            = "HOMOLOGACAO"
  banco               = "ZELO_HOMOLOGACAO"
  esquemas            = ["STAGING", "INT", "MART_N0", "QUARENTENA"]
  esquemas_so_leitura = ["BRUTA", "REJEITADOS"]
  warehouse           = "ZELO_HOMOLOGACAO_IA_XS"
}

run "papel_leva_o_nome_do_ambiente_e_nao_o_da_leitura" {
  command = plan

  assert {
    condition     = snowflake_account_role.escrita.name == "ZELO_HOMOLOGACAO_IA_ESCRITA"
    error_message = "O papel de escrita é ZELO_HOMOLOGACAO_IA_ESCRITA."
  }
}

# O conjunto permitido é escrito aqui. OWNERSHIP, ALL, MODIFY, OPERATE, REFERENCES e CREATE de stage, de
# tarefa ou de qualquer outro objeto ficam de fora.
run "so_os_privilegios_da_lista_fechada" {
  command = plan

  assert {
    condition = length(setsubtract(
      toset(flatten(concat(
        [snowflake_grant_privileges_to_account_role.warehouse.privileges],
        [snowflake_grant_privileges_to_account_role.banco.privileges],
        [for g in snowflake_grant_privileges_to_account_role.esquema : g.privileges],
        [for g in snowflake_grant_privileges_to_account_role.objetos_atuais : g.privileges],
        [for g in snowflake_grant_privileges_to_account_role.objetos_futuros : g.privileges],
        [for g in snowflake_grant_privileges_to_account_role.esquema_so_leitura : g.privileges],
        [for g in snowflake_grant_privileges_to_account_role.externas_atuais : g.privileges],
        [for g in snowflake_grant_privileges_to_account_role.externas_futuras : g.privileges],
      ))),
      toset(["USAGE", "CREATE TABLE", "CREATE VIEW", "SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE"])
    )) == 0
    error_message = "O papel de escrita só pode ter USAGE, CREATE TABLE, CREATE VIEW, SELECT, INSERT, UPDATE, DELETE e TRUNCATE."
  }

  # `all_privileges` deixa `privileges` vazio e `with_grant_option` deixa o papel repassar o que tem: nenhum dos dois entra.
  assert {
    condition = alltrue([
      for g in concat(
        [snowflake_grant_privileges_to_account_role.warehouse, snowflake_grant_privileges_to_account_role.banco],
        values(snowflake_grant_privileges_to_account_role.esquema),
        values(snowflake_grant_privileges_to_account_role.objetos_atuais),
        values(snowflake_grant_privileges_to_account_role.objetos_futuros),
        values(snowflake_grant_privileges_to_account_role.esquema_so_leitura),
        values(snowflake_grant_privileges_to_account_role.externas_atuais),
        values(snowflake_grant_privileges_to_account_role.externas_futuras),
      ) : g.account_role_name == "ZELO_HOMOLOGACAO_IA_ESCRITA" && g.all_privileges != true && g.with_grant_option != true
    ])
    error_message = "Toda concessão é do papel de escrita, sem ALL PRIVILEGES e sem WITH GRANT OPTION."
  }
}

run "usage_no_banco_e_no_warehouse_recebido" {
  command = plan

  assert {
    condition     = snowflake_grant_privileges_to_account_role.banco.privileges == toset(["USAGE"]) && snowflake_grant_privileges_to_account_role.warehouse.privileges == toset(["USAGE"])
    error_message = "O banco e o warehouse concedem só USAGE."
  }

  assert {
    condition     = one(snowflake_grant_privileges_to_account_role.warehouse.on_account_object).object_name == "ZELO_HOMOLOGACAO_IA_XS" && one(snowflake_grant_privileges_to_account_role.warehouse.on_account_object).object_type == "WAREHOUSE"
    error_message = "O USAGE é no warehouse da entrada, o do agente com o resource monitor."
  }

  assert {
    condition     = one(snowflake_grant_privileges_to_account_role.banco.on_account_object).object_name == "ZELO_HOMOLOGACAO" && one(snowflake_grant_privileges_to_account_role.banco.on_account_object).object_type == "DATABASE"
    error_message = "O USAGE é no banco da entrada."
  }
}

run "esquemas_com_usage_e_criacao_de_tabela_e_visao" {
  command = plan

  assert {
    condition     = join(",", sort(keys(snowflake_grant_privileges_to_account_role.esquema))) == "INT,MART_N0,QUARENTENA,STAGING"
    error_message = "O agente cria objetos em quatro esquemas: STAGING, INT, MART_N0 e QUARENTENA, e não na BRUTA nem nos REJEITADOS."
  }

  assert {
    condition     = alltrue([for g in snowflake_grant_privileges_to_account_role.esquema : g.privileges == toset(["USAGE", "CREATE TABLE", "CREATE VIEW"])])
    error_message = "Em cada esquema o papel tem USAGE, CREATE TABLE e CREATE VIEW, e nenhum outro CREATE."
  }

  assert {
    condition     = one(snowflake_grant_privileges_to_account_role.esquema["STAGING"].on_schema).schema_name == "\"ZELO_HOMOLOGACAO\".\"STAGING\""
    error_message = "O esquema é o nome qualificado, com o banco da entrada."
  }
}

run "dml_em_tabelas_atuais_e_futuras" {
  command = plan

  assert {
    condition = alltrue(flatten([
      for esquema in ["STAGING", "INT", "MART_N0", "QUARENTENA"] : [
        snowflake_grant_privileges_to_account_role.objetos_atuais["${esquema}-TABLES"].privileges == toset(["SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE"]),
        snowflake_grant_privileges_to_account_role.objetos_futuros["${esquema}-TABLES"].privileges == toset(["SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE"]),
      ]
    ]))
    error_message = "Nas tabelas dos quatro esquemas, atuais e futuras, o papel tem SELECT, INSERT, UPDATE, DELETE e TRUNCATE."
  }

  assert {
    condition     = one(one(snowflake_grant_privileges_to_account_role.objetos_atuais["INT-TABLES"].on_schema_object).all).object_type_plural == "TABLES" && one(one(snowflake_grant_privileges_to_account_role.objetos_futuros["INT-TABLES"].on_schema_object).future).object_type_plural == "TABLES"
    error_message = "A concessão de tabelas atuais é `all` e a de futuras é `future`."
  }
}

run "so_select_em_visoes_e_tabelas_externas" {
  command = plan

  assert {
    condition = alltrue(flatten([
      for tipo in ["VIEWS", "EXTERNAL TABLES"] : [
        for esquema in ["STAGING", "INT", "MART_N0", "QUARENTENA"] : [
          snowflake_grant_privileges_to_account_role.objetos_atuais["${esquema}-${tipo}"].privileges == toset(["SELECT"]),
          snowflake_grant_privileges_to_account_role.objetos_futuros["${esquema}-${tipo}"].privileges == toset(["SELECT"]),
        ]
      ]
    ]))
    error_message = "Em visões e tabelas externas, atuais e futuras, dos quatro esquemas, o papel só tem SELECT."
  }

  assert {
    condition     = length(snowflake_grant_privileges_to_account_role.objetos_atuais) == 12 && length(snowflake_grant_privileges_to_account_role.objetos_futuros) == 12
    error_message = "Há uma concessão por esquema e por tipo (tabelas, visões e tabelas externas), nos objetos atuais e nos futuros."
  }
}

run "nos_esquemas_do_s3_so_usage_e_select_em_tabelas_externas" {
  command = plan

  assert {
    condition     = join(",", sort(keys(snowflake_grant_privileges_to_account_role.esquema_so_leitura))) == "BRUTA,REJEITADOS"
    error_message = "Os esquemas só de leitura são a BRUTA e os REJEITADOS."
  }

  assert {
    condition     = alltrue([for g in snowflake_grant_privileges_to_account_role.esquema_so_leitura : g.privileges == toset(["USAGE"])])
    error_message = "Na BRUTA e nos REJEITADOS o papel tem só USAGE, sem CREATE TABLE nem CREATE VIEW."
  }

  assert {
    condition     = one(snowflake_grant_privileges_to_account_role.esquema_so_leitura["REJEITADOS"].on_schema).schema_name == "\"ZELO_HOMOLOGACAO\".\"REJEITADOS\""
    error_message = "O esquema é o nome qualificado, com o banco da entrada."
  }

  assert {
    condition = alltrue(flatten([
      for esquema in ["BRUTA", "REJEITADOS"] : [
        snowflake_grant_privileges_to_account_role.externas_atuais[esquema].privileges == toset(["SELECT"]),
        snowflake_grant_privileges_to_account_role.externas_futuras[esquema].privileges == toset(["SELECT"]),
        one(one(snowflake_grant_privileges_to_account_role.externas_atuais[esquema].on_schema_object).all).object_type_plural == "EXTERNAL TABLES",
        one(one(snowflake_grant_privileges_to_account_role.externas_futuras[esquema].on_schema_object).future).object_type_plural == "EXTERNAL TABLES",
        one(one(snowflake_grant_privileges_to_account_role.externas_atuais[esquema].on_schema_object).all).in_schema == "\"ZELO_HOMOLOGACAO\".\"${esquema}\"",
        one(one(snowflake_grant_privileges_to_account_role.externas_futuras[esquema].on_schema_object).future).in_schema == "\"ZELO_HOMOLOGACAO\".\"${esquema}\"",
      ]
    ]))
    error_message = "Na BRUTA e nos REJEITADOS o papel só tem SELECT nas tabelas externas, atuais e futuras."
  }
}

run "esquema_nas_duas_listas_e_recusado" {
  command = plan

  variables {
    esquemas_so_leitura = ["BRUTA", "STAGING"]
  }

  expect_failures = [var.esquemas_so_leitura]
}

# Stage não entra: o COPY INTO no stage do mês fechado precisa de privilégio de stage, que o papel não tem.
# Aqui só se confere que as concessões deste módulo alcançam tabelas, visões e tabelas externas. Que não
# existe outra concessão (de stage, por exemplo) é conferido na revisão do módulo e no `SHOW GRANTS TO ROLE`
# de `ops/testar-escrita-ia.sql`, porque o teste não enumera os recursos do módulo.
run "nenhuma_concessao_de_stage_nem_de_outro_tipo" {
  command = plan

  assert {
    condition = length(setsubtract(
      toset([for g in values(snowflake_grant_privileges_to_account_role.objetos_atuais) : one(one(g.on_schema_object).all).object_type_plural]),
      toset(["TABLES", "VIEWS", "EXTERNAL TABLES"])
      )) == 0 && length(setsubtract(
      toset([for g in values(snowflake_grant_privileges_to_account_role.objetos_futuros) : one(one(g.on_schema_object).future).object_type_plural]),
      toset(["TABLES", "VIEWS", "EXTERNAL TABLES"])
    )) == 0
    error_message = "O papel não tem concessão sobre stage nem sobre outro tipo de objeto além de tabelas, visões e tabelas externas."
  }
}

# O módulo declara um único grant de papel: o papel de escrita ao usuário de escrita, que ele mesmo cria. O teste
# confere esse grant, mas não enumera os recursos do módulo: que não existe outro grant de papel (ao SYSADMIN
# ou ao usuário de leitura, por exemplo) é conferido na revisão do módulo e no `SHOW GRANTS OF ROLE` e no
# `SHOW GRANTS TO USER` de `ops/testar-escrita-ia.sql`.
run "papel_so_ao_usuario_de_escrita_e_sem_papel_pai" {
  command = plan

  assert {
    condition     = snowflake_grant_account_role.ao_usuario.role_name == "ZELO_HOMOLOGACAO_IA_ESCRITA" && snowflake_grant_account_role.ao_usuario.user_name == "ZELO_HOMOLOGACAO_IA_ESCRITA"
    error_message = "O papel de escrita é concedido ao usuário de escrita, que leva o mesmo nome."
  }

  assert {
    condition     = snowflake_grant_account_role.ao_usuario.user_name != "ZELO_HOMOLOGACAO_IA"
    error_message = "O papel de escrita não é concedido ao usuário de leitura: ele ganharia o DML na sessão de leitura pelos papéis secundários."
  }

  assert {
    condition     = snowflake_grant_account_role.ao_usuario.parent_role_name == null
    error_message = "O papel de escrita não é concedido a nenhum papel pai, nem ao SYSADMIN."
  }
}

run "usuario_de_escrita_so_com_o_papel_de_escrita_e_sem_papeis_secundarios" {
  command = plan

  assert {
    condition     = snowflake_service_user.this.name == "ZELO_HOMOLOGACAO_IA_ESCRITA" && snowflake_service_user.this.default_role == "ZELO_HOMOLOGACAO_IA_ESCRITA"
    error_message = "O usuário de escrita tem o papel de escrita como papel padrão."
  }

  assert {
    condition     = snowflake_service_user.this.default_secondary_roles_option == "NONE"
    error_message = "Sem papéis secundários: a sessão do usuário de escrita tem só o papel de escrita."
  }

  assert {
    condition     = snowflake_service_user.this.default_warehouse == "ZELO_HOMOLOGACAO_IA_XS"
    error_message = "O warehouse padrão é o do agente, o que tem o resource monitor."
  }
}

# O recurso `snowflake_service_user` não tem argumento de senha: o tipo SERVICE só autentica por chave.
run "usuario_com_a_chave_publica_da_variavel" {
  command = plan

  variables {
    chave_publica = "MIIBIjANchave-de-teste"
  }

  assert {
    condition     = snowflake_service_user.this.rsa_public_key == "MIIBIjANchave-de-teste"
    error_message = "A chave pública do usuário de escrita é a da variável."
  }
}

run "usuario_sem_chave_ate_o_desenvolvedor_gerar_o_par" {
  command = plan

  assert {
    condition     = snowflake_service_user.this.rsa_public_key == null
    error_message = "Sem a variável, o usuário nasce sem chave."
  }
}

run "producao_e_recusada" {
  command = plan

  variables {
    ambiente = "PROD"
  }

  expect_failures = [var.ambiente]
}

run "ambiente_em_minusculas_e_recusado" {
  command = plan

  variables {
    ambiente = "homologacao"
  }

  expect_failures = [var.ambiente]
}

run "sem_esquema_e_recusado" {
  command = plan

  variables {
    esquemas = []
  }

  expect_failures = [var.esquemas]
}

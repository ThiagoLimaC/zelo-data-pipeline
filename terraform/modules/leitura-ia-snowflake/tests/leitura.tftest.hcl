# Confere, sem credencial, o que o papel do agente de IA pode no Snowflake: só USAGE e SELECT, nenhum
# papel concedido a ele ou por ele, usuário só com esse papel, warehouse XS que suspende sozinho e
# resource monitor com gatilhos até 100% e cota igual à variável. Os valores esperados vêm da decisão de
# acesso da issue, não da execução do módulo.
# Fonte: https://developer.hashicorp.com/terraform/language/tests/mocking

mock_provider "snowflake" {}

# O nome qualificado é calculado pelo provedor: o teste fixa o valor para conferir a atribuição ao warehouse.
override_resource {
  target          = snowflake_resource_monitor.this
  override_during = plan
  values = {
    fully_qualified_name = "\"ZELO_PROD_IA_MONITOR\""
  }
}

variables {
  ambiente     = "PROD"
  banco        = "ZELO_PROD"
  esquemas     = ["BRUTA", "REJEITADOS", "STAGING", "INT", "MART_N0", "QUARENTENA"]
  credito_cota = 20
}

run "nomes_seguem_o_ambiente" {
  command = plan

  assert {
    condition     = snowflake_account_role.leitura.name == "ZELO_PROD_IA_LEITURA" && snowflake_service_user.this.name == "ZELO_PROD_IA" && snowflake_warehouse.this.name == "ZELO_PROD_IA_XS"
    error_message = "Papel, usuário e warehouse seguem ZELO_<ambiente>_IA_*."
  }
}

# O conjunto permitido é escrito aqui. OWNERSHIP, ALL, MODIFY, OPERATE e qualquer CREATE ficam de fora.
run "so_usage_e_select" {
  command = plan

  assert {
    condition = length(setsubtract(
      toset(flatten(concat(
        [snowflake_grant_privileges_to_account_role.warehouse.privileges],
        [snowflake_grant_privileges_to_account_role.banco.privileges],
        [for g in snowflake_grant_privileges_to_account_role.esquema : g.privileges],
        [for g in snowflake_grant_privileges_to_account_role.leitura_atuais : g.privileges],
        [for g in snowflake_grant_privileges_to_account_role.leitura_futuras : g.privileges],
      ))),
      toset(["USAGE", "SELECT"])
    )) == 0
    error_message = "O papel do agente só pode ter USAGE e SELECT."
  }

  # `all_privileges` deixa `privileges` vazio e `with_grant_option` deixa o papel repassar o que tem: nenhum dos dois entra.
  assert {
    condition = alltrue([
      for g in concat(
        [snowflake_grant_privileges_to_account_role.warehouse, snowflake_grant_privileges_to_account_role.banco],
        values(snowflake_grant_privileges_to_account_role.esquema),
        values(snowflake_grant_privileges_to_account_role.leitura_atuais),
        values(snowflake_grant_privileges_to_account_role.leitura_futuras),
      ) : g.account_role_name == "ZELO_PROD_IA_LEITURA" && g.all_privileges != true && g.with_grant_option != true
    ])
    error_message = "Toda concessão é do papel do agente, sem ALL PRIVILEGES e sem WITH GRANT OPTION."
  }
}

run "usage_no_banco_nos_esquemas_e_no_warehouse" {
  command = plan

  assert {
    condition     = snowflake_grant_privileges_to_account_role.banco.privileges == toset(["USAGE"]) && snowflake_grant_privileges_to_account_role.warehouse.privileges == toset(["USAGE"])
    error_message = "O banco e o warehouse concedem só USAGE."
  }

  assert {
    condition     = join(",", sort(keys(snowflake_grant_privileges_to_account_role.esquema))) == "BRUTA,INT,MART_N0,QUARENTENA,REJEITADOS,STAGING"
    error_message = "O agente tem USAGE nos seis esquemas: BRUTA, REJEITADOS, STAGING, INT, MART_N0 e QUARENTENA."
  }
}

run "select_em_tabelas_visoes_e_externas_atuais_e_futuras" {
  command = plan

  assert {
    condition     = length(snowflake_grant_privileges_to_account_role.leitura_atuais) == 18 && length(snowflake_grant_privileges_to_account_role.leitura_futuras) == 18
    error_message = "Há uma concessão de SELECT por esquema e por tipo (tabelas, visões e tabelas externas), nos objetos atuais e nos futuros."
  }

  assert {
    condition = alltrue([
      for chave in ["BRUTA-EXTERNAL TABLES", "REJEITADOS-EXTERNAL TABLES"] :
      contains(keys(snowflake_grant_privileges_to_account_role.leitura_atuais), chave) && contains(keys(snowflake_grant_privileges_to_account_role.leitura_futuras), chave)
    ])
    error_message = "A bruta e os rejeitados são tabelas externas, que o SELECT em tabelas não alcança."
  }

  assert {
    condition     = alltrue([for g in snowflake_grant_privileges_to_account_role.leitura_atuais : g.privileges == toset(["SELECT"])]) && alltrue([for g in snowflake_grant_privileges_to_account_role.leitura_futuras : g.privileges == toset(["SELECT"])])
    error_message = "As concessões de objetos dão só SELECT."
  }
}

# O módulo declara um único grant de papel: o papel do agente ao usuário dele. O teste confere esse grant, mas
# não enumera os recursos do módulo: que não existe outro grant de papel (ao SYSADMIN, por exemplo) é conferido
# na revisão do módulo e no `SHOW GRANTS TO USER` de `ops/testar-leitura-ia.sql`.
run "usuario_so_com_o_papel_do_agente" {
  command = plan

  assert {
    condition     = snowflake_grant_account_role.ao_usuario.role_name == "ZELO_PROD_IA_LEITURA" && snowflake_grant_account_role.ao_usuario.user_name == "ZELO_PROD_IA"
    error_message = "O usuário recebe o papel de leitura do agente."
  }

  assert {
    condition     = snowflake_grant_account_role.ao_usuario.parent_role_name == null
    error_message = "O papel do agente não é concedido a nenhum papel pai, nem ao SYSADMIN."
  }

  assert {
    condition     = snowflake_service_user.this.default_role == "ZELO_PROD_IA_LEITURA"
    error_message = "O papel padrão do usuário é o de leitura."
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
    error_message = "A chave pública do usuário é a da variável."
  }
}

run "usuario_sem_chave_ate_o_desenvolvedor_gerar_o_par" {
  command = plan

  assert {
    condition     = snowflake_service_user.this.rsa_public_key == null
    error_message = "Sem a variável, o usuário nasce sem chave."
  }
}

run "warehouse_xs_que_suspende_sozinho_com_monitor" {
  command = plan

  assert {
    condition     = snowflake_warehouse.this.warehouse_size == "XSMALL"
    error_message = "O warehouse do agente é XSMALL."
  }

  assert {
    condition     = snowflake_warehouse.this.auto_suspend == 60
    error_message = "O warehouse do agente suspende em 60 segundos de inatividade."
  }

  assert {
    condition     = snowflake_warehouse.this.resource_monitor == snowflake_resource_monitor.this.fully_qualified_name
    error_message = "O warehouse do agente tem o resource monitor do agente atribuído."
  }

  assert {
    condition     = snowflake_warehouse.this.statement_timeout_in_seconds == 300
    error_message = "O warehouse cancela consulta com mais de 300 segundos."
  }
}

run "monitor_suspende_ate_100_por_cento_com_a_cota_da_variavel" {
  command = plan

  variables {
    credito_cota = 7
  }

  assert {
    condition     = snowflake_resource_monitor.this.credit_quota == 7
    error_message = "A cota do monitor é a da variável."
  }

  assert {
    condition     = snowflake_resource_monitor.this.suspend_trigger <= 100 && snowflake_resource_monitor.this.suspend_immediate_trigger <= 100
    error_message = "Os gatilhos de suspensão não passam de 100% da cota."
  }

  assert {
    condition     = snowflake_resource_monitor.this.suspend_trigger == 90 && snowflake_resource_monitor.this.suspend_immediate_trigger == 100 && snowflake_resource_monitor.this.notify_triggers == toset([75])
    error_message = "O monitor avisa a 75%, suspende a 90% e suspende na hora a 100%."
  }

  assert {
    condition     = snowflake_resource_monitor.this.frequency == "MONTHLY" && snowflake_resource_monitor.this.start_timestamp == "IMMEDIATELY"
    error_message = "A cota é mensal e vale desde a criação."
  }
}

run "cota_zero_e_recusada" {
  command = plan

  variables {
    credito_cota = 0
  }

  expect_failures = [var.credito_cota]
}

run "sem_esquema_e_recusado" {
  command = plan

  variables {
    esquemas = []
  }

  expect_failures = [var.esquemas]
}

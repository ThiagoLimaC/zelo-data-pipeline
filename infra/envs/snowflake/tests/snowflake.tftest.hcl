# Confere o Snowflake sem credencial: dois bancos, warehouse XS, esquemas por
# nível, quarentena transiente e usuário do dbt sem senha.
# Fonte: https://developer.hashicorp.com/terraform/language/tests/mocking

mock_provider "snowflake" {}

run "bancos_e_warehouses" {
  command = plan

  assert {
    condition     = module.prod.banco == "ZELO_PROD" && module.teste.banco == "ZELO_TESTE"
    error_message = "Os bancos são ZELO_PROD e ZELO_TESTE."
  }

  assert {
    condition     = module.prod.warehouse == "ZELO_PROD_XS" && module.teste.warehouse == "ZELO_TESTE_XS"
    error_message = "Cada ambiente tem o próprio warehouse."
  }

  assert {
    condition     = module.prod.warehouse != module.teste.warehouse
    error_message = "Produção e teste não dividem warehouse."
  }
}

run "warehouse_xs_suspende_sozinho" {
  command = plan

  assert {
    condition     = module.prod.warehouse_tamanho == "XSMALL"
    error_message = "O warehouse é XS (ADR 0017)."
  }

  assert {
    condition     = module.prod.warehouse_auto_suspend == 60
    error_message = "O warehouse suspende em 60 segundos por padrão."
  }
}

run "esquemas_por_nivel" {
  command = plan

  assert {
    condition     = contains(module.prod.esquemas, "MART_N0") && contains(module.prod.esquemas, "MART_N1")
    error_message = "O N0 e o N1 têm um esquema cada."
  }

  assert {
    condition     = contains(module.prod.esquemas, "TRATADA") && contains(module.prod.esquemas, "QUARENTENA")
    error_message = "Faltam os esquemas TRATADA ou QUARENTENA."
  }
}

run "quarentena_transiente" {
  command = plan

  assert {
    condition     = module.prod.quarentena_transiente == "true"
    error_message = "A quarentena é TRANSIENT, sem Fail-safe."
  }

  assert {
    condition     = module.prod.quarentena_retencao == 0
    error_message = "A quarentena tem Time Travel 0."
  }
}

run "usuario_do_dbt" {
  command = plan

  assert {
    condition     = module.prod.usuario_dbt == "ZELO_PROD_DBT" && module.teste.usuario_dbt == "ZELO_TESTE_DBT"
    error_message = "Cada ambiente tem o próprio usuário do dbt."
  }

  assert {
    condition     = module.prod.papel_dbt == "ZELO_PROD_DBT"
    error_message = "O papel do dbt de produção é ZELO_PROD_DBT."
  }
}

run "dbt_nao_escreve_na_quarentena" {
  command = plan

  assert {
    condition     = !contains(module.prod.esquemas_do_dbt, "QUARENTENA")
    error_message = "O dbt não escreve na quarentena (camadas e modelo temporal)."
  }

  assert {
    condition     = contains(module.prod.esquemas_do_dbt, "TRATADA") && contains(module.prod.esquemas_do_dbt, "MART_N1")
    error_message = "O dbt escreve na TRATADA e nos marts."
  }
}

run "leitores_so_nos_marts" {
  command = plan

  assert {
    condition     = join(",", module.prod.leituras_futuras) == "N0-TABLES,N0-VIEWS,N1-TABLES,N1-VIEWS"
    error_message = "Cada leitor lê tabelas e visões do próprio mart, e de nenhum outro esquema."
  }
}

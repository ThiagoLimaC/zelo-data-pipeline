# Confere o RETENCAO_DIAS da tarefa do mês fechado, sem credencial: ausente por padrão (a task
# definition de prod não muda) e presente só quando o ambiente pede retenção em dias.
# Fonte: https://developer.hashicorp.com/terraform/language/tests/mocking

mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "123456789012"
    }
  }

  mock_data "aws_region" {
    defaults = {
      region = "us-east-2"
    }
  }
}

variables {
  nome         = "teste"
  imagem       = "123456789012.dkr.ecr.us-east-2.amazonaws.com/teste:tag"
  grupo_de_log = "teste-tarefas"
  segredos_arns = {
    "dbt-chave"          = "arn:aws:secretsmanager:us-east-2:123456789012:secret:a"
    "qualidade-chave"    = "arn:aws:secretsmanager:us-east-2:123456789012:secret:b"
    "elimina-hmac-chave" = "arn:aws:secretsmanager:us-east-2:123456789012:secret:c"
    "mes-fechado-chave"  = "arn:aws:secretsmanager:us-east-2:123456789012:secret:d"
  }
  snowflake_conta     = "org-conta"
  snowflake_banco     = "ZELO_TESTE"
  snowflake_warehouse = "ZELO_TESTE_XS"
  bucket_mes_fechado  = { bucket = "zelo-mes-fechado", arn = "arn:aws:s3:::zelo-mes-fechado" }
}

run "sem_retencao_dias_nao_injeta_a_variavel" {
  command = plan

  assert {
    condition     = !strcontains(aws_ecs_task_definition.this["mes_fechado"].container_definitions, "RETENCAO_DIAS")
    error_message = "Sem retencao_dias, a task definition do mês fechado não leva RETENCAO_DIAS."
  }
}

run "com_retencao_dias_injeta_so_no_mes_fechado" {
  command = plan

  variables {
    retencao_dias = 7
  }

  assert {
    condition     = strcontains(aws_ecs_task_definition.this["mes_fechado"].container_definitions, "{\"name\":\"RETENCAO_DIAS\",\"value\":\"7\"}")
    error_message = "Com retencao_dias = 7, o mês fechado leva RETENCAO_DIAS=7."
  }

  assert {
    condition     = !strcontains(aws_ecs_task_definition.this["dbt"].container_definitions, "RETENCAO_DIAS")
    error_message = "Só a tarefa do mês fechado recebe RETENCAO_DIAS."
  }
}

run "qualidade_da_source1_e_limite_do_fechamento" {
  command = plan

  assert {
    condition     = aws_ecs_task_definition.this["qualidade_source1"].family == "teste-tarefa-qualidade-source1" && jsondecode(aws_ecs_task_definition.this["qualidade_source1"].container_definitions)[0].entryPoint == ["python", "task_qualidade.py", "--contrato", "source1"]
    error_message = "A qualidade da source 1 tem a própria família e leva o contrato no entryPoint."
  }

  assert {
    condition     = aws_ecs_task_definition.this["limite_fechamento"].family == "teste-tarefa-limite-fechamento" && jsondecode(aws_ecs_task_definition.this["limite_fechamento"].container_definitions)[0].entryPoint == ["python", "task_limite_fechamento.py"]
    error_message = "O limite do fechamento tem a própria família, e o mês e as sources vêm de quem dispara."
  }

  assert {
    condition     = alltrue([for k in ["qualidade_source1", "limite_fechamento"] : jsondecode(aws_ecs_task_definition.this[k].container_definitions)[0].secrets[0].valueFrom == "${var.segredos_arns["qualidade-chave"]}:chave_privada_pem::" && contains(jsondecode(aws_ecs_task_definition.this[k].container_definitions)[0].environment, { name = "SNOWFLAKE_ROLE", value = "ZELO_TESTE_QUALIDADE" })])
    error_message = "As duas rodam com a chave e o papel de qualidade."
  }
}

run "estado_das_sources_roda_como_qualidade_sem_acesso_ao_s3" {
  command = plan

  assert {
    condition     = aws_ecs_task_definition.this["estado_sources"].family == "teste-tarefa-estado-sources" && jsondecode(aws_ecs_task_definition.this["estado_sources"].container_definitions)[0].entryPoint == ["python", "task_estado_sources.py"]
    error_message = "O estado das sources tem a própria família, e a data vem de quem dispara."
  }

  assert {
    condition     = jsondecode(aws_ecs_task_definition.this["estado_sources"].container_definitions)[0].secrets[0].valueFrom == "${var.segredos_arns["qualidade-chave"]}:chave_privada_pem::" && contains(jsondecode(aws_ecs_task_definition.this["estado_sources"].container_definitions)[0].environment, { name = "SNOWFLAKE_ROLE", value = "ZELO_TESTE_QUALIDADE" })
    error_message = "O estado das sources grava o controle com a chave e o papel de qualidade."
  }

  assert {
    condition     = contains(jsondecode(aws_ecs_task_definition.this["estado_sources"].container_definitions)[0].environment, { name = "SNOWFLAKE_USER", value = "ZELO_TESTE_QUALIDADE" })
    error_message = "O estado das sources conecta com o usuário de qualidade."
  }

  assert {
    condition     = aws_ecs_task_definition.this["estado_sources"].task_role_arn == null
    error_message = "O estado das sources não tem papel de tarefa: só o mês fechado alcança o S3."
  }
}

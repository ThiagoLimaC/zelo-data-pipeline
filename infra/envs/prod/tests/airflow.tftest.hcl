# Confere o Airflow em produção, sem credencial: desligado por padrão, e, ligado,
# um serviço com três contêineres da mesma imagem, LocalExecutor, ECS Exec,
# banco db.t4g.micro e a chave do dbt só pelo bloco `secrets`.
# Fonte: https://developer.hashicorp.com/terraform/language/tests/mocking

mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "123456789012"
    }
  }

  mock_data "aws_availability_zones" {
    defaults = {
      names = ["us-east-2a", "us-east-2b", "us-east-2c"]
    }
  }

  mock_data "aws_region" {
    defaults = {
      region = "us-east-2"
    }
  }

  # O ARN do segredo precisa ser um ARN válido para entrar no bloco `secrets`.
  mock_resource "aws_secretsmanager_secret" {
    defaults = {
      arn = "arn:aws:secretsmanager:us-east-2:123456789012:secret:prod-x-AbCdEf"
    }
  }

  mock_resource "aws_iam_role" {
    defaults = {
      arn = "arn:aws:iam::123456789012:role/prod-x"
    }
  }

  mock_resource "aws_ecs_cluster" {
    defaults = {
      arn = "arn:aws:ecs:us-east-2:123456789012:cluster/prod-airflow"
    }
  }

  mock_resource "aws_ecs_task_definition" {
    defaults = {
      arn_without_revision = "arn:aws:ecs:us-east-2:123456789012:task-definition/prod-tarefa-teste"
    }
  }

  mock_resource "aws_db_instance" {
    defaults = {
      address = "prod-airflow.abcdefghijkl.us-east-2.rds.amazonaws.com"
    }
  }

  mock_ephemeral "aws_secretsmanager_secret_version" {
    defaults = {
      secret_string = "K7m2Xp9Qz4Rn8Lw3" # gitleaks:allow
    }
  }
}

run "desligado_por_padrao" {
  command = plan

  assert {
    condition     = length(module.airflow) == 0
    error_message = "O Airflow nasce desligado."
  }

  assert {
    condition     = contains(keys(module.segredos.arns), "airflow-jwt") && contains(keys(module.segredos.arns), "dbt-chave") && contains(keys(module.segredos.arns), "airflow-banco-senha")
    error_message = "Os três segredos existem mesmo com o Airflow desligado."
  }
}

run "ligado_sem_conta_falha" {
  command = plan

  variables {
    airflow_ligado = true
  }

  expect_failures = [var.snowflake_conta]
}

run "servico_exige_airflow_ligado" {
  command = plan

  variables {
    airflow_servico_ligado = true
    nat_ligado             = true
  }

  expect_failures = [var.airflow_servico_ligado]
}

run "servico_exige_nat_ligado" {
  command = plan

  variables {
    airflow_ligado         = true
    airflow_servico_ligado = true
    snowflake_conta        = "org-conta"
  }

  expect_failures = [var.airflow_servico_ligado]
}

run "tres_conteineres_da_mesma_imagem" {
  command = apply

  variables {
    airflow_ligado  = true
    snowflake_conta = "org-conta"
  }

  assert {
    condition     = length(module.airflow) == 1
    error_message = "Ligado, o módulo existe."
  }

  assert {
    condition     = module.airflow[0].conteineres_do_airflow == ["scheduler", "api-server", "dag-processor"]
    error_message = "A task definition tem scheduler, API server e processador de DAG."
  }

  assert {
    condition     = module.airflow[0].ecs_exec_ligado == true
    error_message = "O serviço habilita o ECS Exec."
  }

  assert {
    condition     = module.airflow[0].banco_classe == "db.t4g.micro"
    error_message = "O banco de metadados é db.t4g.micro."
  }

  assert {
    condition     = keys(module.airflow[0].repositorios_ecr) == ["airflow", "tarefas"]
    error_message = "Um ECR para a imagem do Airflow e outro para a da tarefa."
  }

  assert {
    condition     = endswith(module.airflow[0].tarefa_teste_segredos["DBT_CHAVE_PEM"], ":chave_privada_pem::") && endswith(module.airflow[0].tarefa_teste_segredos["DBT_CHAVE_PASSPHRASE"], ":passphrase::")
    error_message = "A chave e a passphrase chegam pelo bloco secrets, com arn:chave-json::."
  }

  assert {
    condition     = !contains(module.airflow[0].tarefa_teste_ambiente, "DBT_CHAVE_PEM") && !contains(module.airflow[0].tarefa_teste_ambiente, "DBT_CHAVE_PASSPHRASE")
    error_message = "A chave não pode aparecer como variável em texto."
  }

  assert {
    condition     = alltrue([for c in ["scheduler", "api-server", "dag-processor"] : alltrue([for n in ["ECS_CLUSTER", "ECS_TAREFA_TESTE", "ECS_SUBNETS", "ECS_SECURITY_GROUPS", "ECS_LOG_GROUP"] : contains(module.airflow[0].ambiente_por_conteiner[c], n)])])
    error_message = "Os três contêineres enxergam as cinco variáveis ECS_* que a DAG exige."
  }

  assert {
    condition     = alltrue([for c in ["scheduler", "api-server", "dag-processor"] : contains(keys(module.airflow[0].segredos_por_conteiner[c]), "AIRFLOW__API_AUTH__JWT_SECRET") && contains(keys(module.airflow[0].segredos_por_conteiner[c]), "AIRFLOW_BANCO_SENHA")])
    error_message = "Os três contêineres recebem o JWT e a senha do banco pelo bloco secrets."
  }

  assert {
    condition     = alltrue([for c in ["api-server", "dag-processor"] : length(module.airflow[0].dependencias_por_conteiner[c]) == 1 && module.airflow[0].dependencias_por_conteiner[c][0].containerName == "scheduler" && module.airflow[0].dependencias_por_conteiner[c][0].condition == "HEALTHY"])
    error_message = "O API server e o processador de DAG esperam o scheduler ficar saudável."
  }

  assert {
    condition     = strcontains(module.airflow[0].comando_do_scheduler, "export AIRFLOW__DATABASE__SQL_ALCHEMY_CONN") && strcontains(module.airflow[0].comando_do_scheduler, "$${AIRFLOW_BANCO_SENHA}") && strcontains(module.airflow[0].comando_do_scheduler, "db migrate")
    error_message = "O scheduler monta a URL do banco com a senha do ambiente e migra o banco."
  }

  assert {
    condition     = strcontains(module.airflow[0].healthcheck_do_scheduler, "export AIRFLOW__DATABASE__SQL_ALCHEMY_CONN")
    error_message = "O healthcheck é outro processo e precisa exportar a URL do banco."
  }

  assert {
    condition     = module.airflow[0].tarefa_teste_ambiente_valores["SNOWFLAKE_USER"] == "ZELO_PROD_DBT" && module.airflow[0].tarefa_teste_ambiente_valores["SNOWFLAKE_WAREHOUSE"] == "ZELO_PROD_XS" && module.airflow[0].tarefa_teste_ambiente_valores["SNOWFLAKE_ROLE"] == "ZELO_PROD_DBT" && module.airflow[0].tarefa_teste_ambiente_valores["SNOWFLAKE_ACCOUNT"] == "org-conta"
    error_message = "A tarefa de teste recebe conta, usuário, warehouse e papel."
  }

  assert {
    condition     = keys(module.airflow[0].papeis_de_execucao) == ["airflow", "teste"]
    error_message = "Cada task definition tem o próprio papel de execução."
  }

  assert {
    condition     = module.airflow[0].tarefas_desejadas == 0
    error_message = "O serviço nasce com 0 tarefas até as imagens estarem no ECR."
  }

  assert {
    condition     = module.airflow[0].familia_tarefa_teste == "prod-tarefa-teste"
    error_message = "A DAG aponta para a família prod-tarefa-teste."
  }
}

run "servico_sobe_so_com_o_interruptor" {
  command = apply

  variables {
    airflow_ligado         = true
    airflow_servico_ligado = true
    nat_ligado             = true
    snowflake_conta        = "org-conta"
  }

  assert {
    condition     = module.airflow[0].servico == "airflow" && module.airflow[0].tarefas_desejadas == 1
    error_message = "O serviço se chama airflow e sobe com uma tarefa."
  }
}

# Extração da T5: a chave do HMAC chega só pelo bloco `secrets`, e o papel da
# tarefa não contorna a retenção do Object Lock.
run "tarefa_de_extracao_ligada" {
  command = apply

  variables {
    airflow_ligado  = true
    snowflake_conta = "org-conta"
  }

  assert {
    condition     = length(module.extracao) == 1 && module.extracao[0].familia == "prod-tarefa-extracao"
    error_message = "Com o Airflow ligado, a família prod-tarefa-extracao existe."
  }

  assert {
    condition     = keys(module.extracao[0].segredos) == ["HMAC_CHAVE"] && !contains(keys(module.extracao[0].ambiente), "HMAC_CHAVE")
    error_message = "A chave do HMAC chega só pelo bloco secrets, nunca como variável em texto."
  }

  assert {
    condition     = alltrue([for n in ["BUCKET_BRUTA", "BUCKET_REJEITADOS", "BUCKET_MAPA", "AWS_DEFAULT_REGION"] : contains(keys(module.extracao[0].ambiente), n)])
    error_message = "A tarefa recebe os três buckets e a região."
  }

  assert {
    condition     = !contains(module.extracao[0].acoes_s3_da_tarefa, "s3:BypassGovernanceRetention") && !contains(module.extracao[0].acoes_s3_da_tarefa, "s3:*")
    error_message = "O papel da tarefa não contorna a retenção nem recebe todas as ações do S3."
  }

  assert {
    condition     = keys(module.extracao[0].papeis) == ["execucao", "tarefa"]
    error_message = "A extração tem um papel de execução e um da tarefa, separados."
  }
}

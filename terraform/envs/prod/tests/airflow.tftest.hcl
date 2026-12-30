# Confere o Airflow em produção, sem credencial: desligado por padrão, e, ligado,
# um serviço com três contêineres da mesma imagem, LocalExecutor, ECS Exec,
# banco db.t4g.micro e a chave do dbt só pelo bloco `secrets`.
# Fonte: https://developer.hashicorp.com/terraform/language/tests/mocking

mock_provider "aws" {
  # O provedor falso gera um ARN inválido, e o anexo da política do agente de IA o valida.
  mock_resource "aws_iam_policy" {
    defaults = {
      arn = "arn:aws:iam::123456789012:policy/mock"
    }
  }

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

# Os repositórios do mock não têm URL real: o módulo airflow tira o nome do repositório dela.
override_resource {
  target = module.ecr.aws_ecr_repository.this["airflow"]
  values = {
    repository_url = "123456789012.dkr.ecr.us-east-2.amazonaws.com/prod-airflow"
  }
}

override_resource {
  target = module.ecr.aws_ecr_repository.this["tarefas"]
  values = {
    repository_url = "123456789012.dkr.ecr.us-east-2.amazonaws.com/prod-tarefas"
  }
}

# As imagens que a CI enviou: o mais recente do Airflow (uma tag só) e a das tarefas com a mesma tag.
# Os digests diferem para um teste pegar as duas imagens trocadas.
override_data {
  target = module.airflow[0].data.aws_ecr_image.airflow
  values = {
    image_digest = "sha256:a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1"
    image_tags   = ["a1b2c3d4e5f6"]
  }
}

override_data {
  target = module.airflow[0].data.aws_ecr_image.tarefas
  values = {
    image_digest = "sha256:b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2"
  }
}

run "desligado_por_padrao" {
  command = plan

  assert {
    condition     = length(module.airflow) == 0
    error_message = "O Airflow nasce desligado."
  }

  assert {
    condition     = alltrue([for k in ["airflow-jwt", "dbt-chave", "airflow-banco-senha", "airflow-senha"] : contains(keys(module.segredos.arns), k)])
    error_message = "Os quatro segredos do Airflow existem mesmo com o Airflow desligado."
  }

  assert {
    condition     = keys(module.ecr.repositorios) == ["airflow", "tarefas"]
    error_message = "O ECR existe com o Airflow desligado: o desligar não o destrói."
  }
}

run "ligado_sem_conta_falha" {
  command = plan

  variables {
    airflow_prod_ligado = true
  }

  expect_failures = [var.snowflake_conta]
}

run "servico_exige_airflow_ligado" {
  command = plan

  variables {
    airflow_servico_prod_ligado = true
    nat_prod_ligado             = true
  }

  expect_failures = [var.airflow_servico_prod_ligado]
}

run "servico_exige_nat_ligado" {
  command = plan

  variables {
    airflow_prod_ligado         = true
    airflow_servico_prod_ligado = true
    snowflake_conta             = "org-conta"
  }

  expect_failures = [var.airflow_servico_prod_ligado]
}

run "tres_conteineres_da_mesma_imagem" {
  command = apply

  variables {
    airflow_prod_ligado = true
    snowflake_conta     = "org-conta"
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
    condition     = keys(module.ecr.repositorios) == ["airflow", "tarefas"]
    error_message = "Um ECR para a imagem do Airflow e outro para a da tarefa."
  }

  assert {
    condition     = alltrue([for c in ["scheduler", "api-server", "dag-processor"] : alltrue([for n in ["ECS_CLUSTER", "ECS_TAREFA_EXTRACAO", "ECS_TAREFA_QUALIDADE", "ECS_TAREFA_DBT", "ECS_TAREFA_ELIMINA_HMAC", "ECS_TAREFA_MES_FECHADO", "ECS_TAREFA_EXTRACAO_SOURCE1", "ECS_TAREFA_QUALIDADE_SOURCE1", "ECS_TAREFA_ESTADO_SOURCES", "ECS_SUBNETS", "ECS_SECURITY_GROUPS", "ECS_SECURITY_GROUPS_EXTRACAO", "ECS_LOG_GROUP"] : contains(module.airflow[0].ambiente_por_conteiner[c], n)])])
    error_message = "Os três contêineres enxergam as variáveis ECS_* que as DAGs exigem."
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
    condition     = module.airflow[0].tarefas_desejadas == 0
    error_message = "O serviço nasce com 0 tarefas: só o interruptor do serviço sobe a tarefa."
  }

  assert {
    condition     = module.airflow[0].imagem_por_conteiner == { for c in ["scheduler", "api-server", "dag-processor"] : c => "123456789012.dkr.ecr.us-east-2.amazonaws.com/prod-airflow@sha256:a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1" }
    error_message = "Os três contêineres usam a imagem do Airflow por repositório@digest, e nenhum por tag."
  }

  assert {
    condition     = module.airflow[0].imagem_tarefas == "123456789012.dkr.ecr.us-east-2.amazonaws.com/prod-tarefas@sha256:b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2"
    error_message = "A imagem das tarefas é a do repositório de tarefas, por digest, e não a do Airflow."
  }

  assert {
    condition     = module.airflow[0].tag_das_imagens == "a1b2c3d4e5f6"
    error_message = "Sem trava, a tag das tarefas é a única tag da imagem mais recente do Airflow."
  }

  assert {
    condition     = strcontains(module.airflow[0].comando_do_api_server, "json.dumps") && strcontains(module.airflow[0].comando_do_api_server, "export AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE=/tmp/airflow-senhas.json") && strcontains(module.airflow[0].comando_do_api_server, "exec airflow api-server")
    error_message = "O API server grava o JSON de senhas em /tmp, aponta o Airflow para ele e só então sobe."
  }

  assert {
    condition     = module.airflow[0].segredos_por_conteiner["api-server"]["AIRFLOW_SENHA_ADMIN"] == module.segredos.arns["airflow-senha"] && !contains(keys(module.airflow[0].segredos_por_conteiner["scheduler"]), "AIRFLOW_SENHA_ADMIN") && !contains(keys(module.airflow[0].segredos_por_conteiner["dag-processor"]), "AIRFLOW_SENHA_ADMIN")
    error_message = "A senha do admin chega só ao API server, pelo bloco secrets."
  }

  assert {
    condition     = strcontains(module.airflow[0].comando_do_api_server, "os.environ[\"AIRFLOW_SENHA_ADMIN\"]") && !strcontains(module.airflow[0].comando_do_api_server, "AIRFLOW_SENHA_ADMIN=")
    error_message = "O comando lê a senha do ambiente do contêiner e não a traz escrita."
  }

  assert {
    condition     = keys(module.airflow[0].segredos_por_papel_de_execucao) == ["airflow"] && contains(module.airflow[0].segredos_por_papel_de_execucao["airflow"], "airflow-senha")
    error_message = "Só o papel de execução do Airflow existe no módulo, e ele lê airflow-senha."
  }

  assert {
    condition     = alltrue([for c, n in module.airflow[0].ambiente_por_conteiner : !contains(n, "AIRFLOW_SENHA_ADMIN")])
    error_message = "A senha não pode aparecer como variável em texto nem no comando."
  }

}

run "servico_sobe_so_com_o_interruptor" {
  command = apply

  variables {
    airflow_prod_ligado         = true
    airflow_servico_prod_ligado = true
    nat_prod_ligado             = true
    snowflake_conta             = "org-conta"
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
    airflow_prod_ligado = true
    snowflake_conta     = "org-conta"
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

# Extração da source 1: a mesma imagem e os mesmos papéis da sintética, com outro entryPoint, o leitor do ambiente
# no bloco secrets e o prefixo `source1/` nos dois buckets. O endereço da réplica é conferido em replica.tftest.hcl.
run "tarefa_de_extracao_da_source1" {
  command = apply

  variables {
    airflow_prod_ligado = true
    snowflake_conta     = "org-conta"
  }

  assert {
    condition     = module.extracao[0].source1.familia == "prod-tarefa-extracao-source1" && module.extracao[0].source1.entrypoint == ["python", "task_extracao_source1.py"]
    error_message = "A tarefa da source 1 tem a própria família e roda task_extracao_source1.py."
  }

  assert {
    condition     = keys(module.extracao[0].source1.segredos) == ["HMAC_CHAVE", "SOURCE1_LEITOR_SENHA"] && !contains(keys(module.extracao[0].source1.ambiente), "SOURCE1_LEITOR_SENHA") && !contains(keys(module.extracao[0].source1.ambiente), "HMAC_CHAVE")
    error_message = "A senha do leitor e a chave do HMAC chegam só pelo bloco secrets, nunca como variável em texto."
  }

  assert {
    condition     = module.extracao[0].source1.ambiente["SOURCE1_AMBIENTE"] == "prod" && alltrue([for n in ["BUCKET_BRUTA", "BUCKET_REJEITADOS", "BUCKET_MAPA", "AWS_DEFAULT_REGION"] : contains(keys(module.extracao[0].source1.ambiente), n)])
    error_message = "O ambiente dá o nome do leitor, e a tarefa recebe os três buckets e a região."
  }

  assert {
    condition     = length([for r in module.extracao[0].recursos_s3_da_tarefa : r if endswith(r, "/source1/*")]) == 2 && !contains(module.extracao[0].acoes_s3_da_tarefa, "s3:BypassGovernanceRetention")
    error_message = "O papel da tarefa escreve na pasta source1/ da bruta e dos rejeitados, sem contornar a retenção."
  }

  assert {
    condition     = toset(module.extracao[0].recursos_s3_que_a_tarefa_apaga) == toset(["${module.bucket_bruta.arn}/dlt/_dlt_*", "${module.bucket_bruta.arn}/source1/_dlt_*", "${module.bucket_rejeitados.arn}/dlt/_dlt_*", "${module.bucket_rejeitados.arn}/source1/_dlt_*", "${module.bucket_rejeitados.arn}/source1/*"])
    error_message = "Fora o estado do dlt, a tarefa só apaga em rejeitados/source1/: a bruta segue imutável."
  }

  assert {
    condition     = output.disparo_do_fluxo.security_group == module.rede.security_group_tarefas_id && output.disparo_do_fluxo.familias == module.fluxo[0].familias && output.disparo_do_fluxo.cluster == module.airflow[0].cluster
    error_message = "A saída diz onde disparar uma tarefa do fluxo, com o security group das tarefas."
  }

  assert {
    condition     = output.extracao.familia_source1 == module.extracao[0].source1.familia && output.extracao.cluster == module.airflow[0].cluster && output.extracao.security_group == module.rede.security_group_extracao_id && output.extracao.security_group != module.rede.security_group_tarefas_id
    error_message = "A saída diz onde disparar a tarefa: o cluster do Airflow e o security group da extração, e não o das tarefas."
  }
}

# Fluxo: as sete tarefas do ECS, cada uma com a chave do próprio usuário
# do Snowflake pelo bloco `secrets`, e só o mês fechado com papel de tarefa no S3, sem contorno do
# modo governança. O Airflow dispara todas pela convenção de nome.
run "tarefas_do_fluxo_ligadas" {
  command = apply

  variables {
    airflow_prod_ligado = true
    snowflake_conta     = "org-conta"
  }

  # A imagem das tarefas não tem ENTRYPOINT padrão: as task definitions que a usam (extração e as
  # do fluxo) declaram o próprio. A do Airflow fica de fora: usa a imagem oficial e só define `command`.
  assert {
    condition     = module.extracao[0].entrypoint == ["python", "task_extracao.py"] && length(module.fluxo[0].entrypoints) == 7 && alltrue([for e in values(module.fluxo[0].entrypoints) : length(e) > 0])
    error_message = "Toda task definition da imagem das tarefas declara o próprio entryPoint."
  }

  assert {
    condition     = module.fluxo[0].familias == { qualidade = "prod-tarefa-qualidade", qualidade_source1 = "prod-tarefa-qualidade-source1", limite_fechamento = "prod-tarefa-limite-fechamento", dbt = "prod-tarefa-dbt", elimina_hmac = "prod-tarefa-elimina-hmac", mes_fechado = "prod-tarefa-mes-fechado", estado_sources = "prod-tarefa-estado-sources" }
    error_message = "Cada tarefa do fluxo tem a família prod-tarefa-<tarefa>, a mesma convenção que o Airflow usa."
  }

  # O Airflow monta o nome da família por convenção: aqui ele é conferido contra quem cria a task definition.
  assert {
    condition     = module.airflow[0].variaveis_ecs["ECS_TAREFA_EXTRACAO_SOURCE1"] == module.extracao[0].source1.familia && module.airflow[0].variaveis_ecs["ECS_TAREFA_QUALIDADE_SOURCE1"] == module.fluxo[0].familias["qualidade_source1"] && module.airflow[0].variaveis_ecs["ECS_TAREFA_ESTADO_SOURCES"] == module.fluxo[0].familias["estado_sources"]
    error_message = "O Airflow recebe as famílias da extração e da qualidade da source 1 e a do estado das sources."
  }

  assert {
    condition     = module.airflow[0].variaveis_ecs["ECS_SECURITY_GROUPS_EXTRACAO"] == module.rede.security_group_extracao_id && module.airflow[0].variaveis_ecs["ECS_SECURITY_GROUPS"] == module.rede.security_group_tarefas_id
    error_message = "O Airflow recebe o security group da extração à parte do das tarefas."
  }

  assert {
    condition     = toset(module.airflow[0].tarefas_que_o_airflow_dispara) == toset([for f in ["extracao", "extracao-source1", "qualidade", "qualidade-source1", "dbt", "elimina-hmac", "mes-fechado", "estado-sources"] : "arn:aws:ecs:us-east-2:123456789012:task-definition/prod-tarefa-${f}:*"])
    error_message = "O papel do Airflow dispara só estas famílias: o limite do fechamento fica de fora."
  }

  assert {
    condition     = module.fluxo[0].entrypoints["estado_sources"] == ["python", "task_estado_sources.py"] && module.fluxo[0].ambiente["estado_sources"]["SNOWFLAKE_ROLE"] == "ZELO_PROD_QUALIDADE" && keys(module.fluxo[0].segredos["estado_sources"]) == ["QUALIDADE_CHAVE_PASSPHRASE", "QUALIDADE_CHAVE_PEM"]
    error_message = "O estado das sources roda task_estado_sources.py com o papel e a chave de qualidade."
  }

  assert {
    condition     = alltrue([for c in ["scheduler", "api-server", "dag-processor"] : alltrue([for n in ["ECS_TAREFA_EXTRACAO", "ECS_TAREFA_QUALIDADE", "ECS_TAREFA_DBT", "ECS_TAREFA_ELIMINA_HMAC", "ECS_TAREFA_MES_FECHADO"] : contains(module.airflow[0].ambiente_por_conteiner[c], n)])])
    error_message = "Os três contêineres do Airflow recebem o nome da família de cada tarefa do fluxo."
  }

  assert {
    condition     = module.fluxo[0].segredos["qualidade"] == { QUALIDADE_CHAVE_PEM = module.fluxo[0].segredos["qualidade"]["QUALIDADE_CHAVE_PEM"], QUALIDADE_CHAVE_PASSPHRASE = module.fluxo[0].segredos["qualidade"]["QUALIDADE_CHAVE_PASSPHRASE"] } && alltrue([for k, v in module.fluxo[0].segredos : alltrue([for n in values(v) : length(n) > 0])])
    error_message = "Cada tarefa recebe a chave só pelo bloco secrets."
  }

  assert {
    condition     = keys(module.fluxo[0].segredos["dbt"]) == ["DBT_ENV_SECRET_CHAVE_PASSPHRASE", "DBT_ENV_SECRET_CHAVE_PEM"] && keys(module.fluxo[0].segredos["elimina_hmac"]) == ["ELIMINA_HMAC_CHAVE_PASSPHRASE", "ELIMINA_HMAC_CHAVE_PEM"] && keys(module.fluxo[0].segredos["mes_fechado"]) == ["MES_FECHADO_CHAVE_PASSPHRASE", "MES_FECHADO_CHAVE_PEM"]
    error_message = "Os nomes das variáveis da chave são os que as tarefas e o perfil do dbt leem."
  }

  assert {
    condition     = alltrue([for k, a in module.fluxo[0].ambiente : alltrue([for n in ["SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_WAREHOUSE", "SNOWFLAKE_ROLE", "SNOWFLAKE_DATABASE"] : contains(keys(a), n)])])
    error_message = "Toda tarefa do fluxo recebe a conta, o usuário, o warehouse, o papel e o banco do Snowflake."
  }

  assert {
    condition     = module.fluxo[0].ambiente["qualidade"]["SNOWFLAKE_USER"] == "ZELO_PROD_QUALIDADE" && module.fluxo[0].ambiente["elimina_hmac"]["SNOWFLAKE_ROLE"] == "ZELO_PROD_ELIMINA_HMAC" && module.fluxo[0].ambiente["mes_fechado"]["SNOWFLAKE_ROLE"] == "ZELO_PROD_MES_FECHADO" && module.fluxo[0].ambiente["dbt"]["SNOWFLAKE_USER"] == "ZELO_PROD_DBT"
    error_message = "Cada tarefa conecta com o usuário e o papel dela, e não há usuário único."
  }

  assert {
    condition     = module.fluxo[0].entrypoints["dbt"] == ["dbt"] && module.fluxo[0].entrypoints["mes_fechado"] == ["python", "task_mes_fechado.py"] && module.fluxo[0].entrypoints["elimina_hmac"] == ["python", "task_elimina_hmac.py"] && module.fluxo[0].entrypoints["qualidade"] == ["python", "task_qualidade.py"]
    error_message = "Cada tarefa roda o programa dela, na mesma imagem."
  }

  assert {
    condition     = !contains(module.fluxo[0].acoes_s3_do_mes_fechado, "s3:BypassGovernanceRetention") && !contains(module.fluxo[0].acoes_s3_do_mes_fechado, "s3:*") && !contains(module.fluxo[0].acoes_s3_do_mes_fechado, "s3:DeleteObject")
    error_message = "O mês fechado não contorna a governança nem apaga sem informar a versão."
  }

  assert {
    condition     = toset(module.fluxo[0].acoes_s3_do_mes_fechado) == toset(["s3:DeleteObjectVersion", "s3:GetObjectRetention", "s3:ListBucket", "s3:ListBucketVersions", "s3:PutObject", "s3:PutObjectRetention"])
    error_message = "O papel do mês fechado recebe a trava por objeto, a leitura da retenção e a limpeza de um unload falho."
  }

  assert {
    condition     = module.fluxo[0].ambiente["mes_fechado"]["BUCKET_MES_FECHADO"] == module.bucket_mes_fechado.bucket && !contains(keys(module.fluxo[0].ambiente["qualidade"]), "BUCKET_MES_FECHADO")
    error_message = "Só a tarefa do mês fechado conhece o bucket do mês fechado."
  }
}

# A trava `tag_imagem` vence a imagem mais recente: a tag das duas imagens é a dela.
run "tag_imagem_trava_o_par" {
  command = apply

  variables {
    airflow_prod_ligado = true
    snowflake_conta     = "org-conta"
    tag_imagem          = "ffffffffffff"
  }

  assert {
    condition     = module.airflow[0].tag_das_imagens == "ffffffffffff"
    error_message = "Com tag_imagem, as duas imagens são escolhidas por ela, e não pela mais recente."
  }
}

# A réplica de prod usa estas duas coisas: o nome do segredo do leitor existe mesmo com o Airflow
# desligado, e a saída é o security group da extração (o único que a réplica aceita), nunca o das tarefas.
run "segredo_e_security_group_da_extracao_da_source1" {
  command = plan

  assert {
    condition     = contains(keys(module.segredos.arns), "source1-leitor")
    error_message = "O segredo source1-leitor existe em prod, para o desenvolvedor gravar a senha do leitor."
  }

  assert {
    condition     = output.security_group_extracao_id == module.rede.security_group_extracao_id && output.security_group_extracao_id != module.rede.security_group_tarefas_id
    error_message = "A saída security_group_extracao_id é o security group da extração, e não o das tarefas."
  }
}

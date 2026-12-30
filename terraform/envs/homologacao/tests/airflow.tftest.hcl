# Confere o Airflow e o fluxo da homologação, sem credencial: desligados por padrão, os interruptores
# e suas validações, o isolamento por prefixo `homologacao-` (nada da produção) e a retenção de 7 dias
# no mês fechado. O conteúdo dos módulos já é provado em prod: aqui só a ligação desta raiz.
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
      arn = "arn:aws:secretsmanager:us-east-2:123456789012:secret:homologacao-x-AbCdEf"
    }
  }

  mock_resource "aws_iam_role" {
    defaults = {
      arn = "arn:aws:iam::123456789012:role/homologacao-x"
    }
  }

  mock_resource "aws_ecs_cluster" {
    defaults = {
      arn = "arn:aws:ecs:us-east-2:123456789012:cluster/homologacao-airflow"
    }
  }

  mock_resource "aws_db_instance" {
    defaults = {
      address = "homologacao-airflow.abcdefghijkl.us-east-2.rds.amazonaws.com"
    }
  }

  mock_ephemeral "aws_secretsmanager_secret_version" {
    defaults = {
      secret_string = "valorficticiodeteste"
    }
  }
}

# Os repositórios do mock não têm URL real: o módulo airflow tira o nome do repositório dela.
override_resource {
  target = module.ecr.aws_ecr_repository.this["airflow"]
  values = {
    repository_url = "123456789012.dkr.ecr.us-east-2.amazonaws.com/homologacao-airflow"
  }
}

override_resource {
  target = module.ecr.aws_ecr_repository.this["tarefas"]
  values = {
    repository_url = "123456789012.dkr.ecr.us-east-2.amazonaws.com/homologacao-tarefas"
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
    condition     = length(module.airflow) == 0 && length(module.extracao) == 0 && length(module.fluxo) == 0
    error_message = "Airflow, extração e fluxo da homologação nascem desligados."
  }

  assert {
    condition     = alltrue([for v in values(output.extracao) : v == null])
    error_message = "Com o Airflow desligado a saída da extração é toda nula, e o roteiro de extração manda ligar o ambiente."
  }

  assert {
    condition     = keys(module.ecr.repositorios) == ["airflow", "tarefas"]
    error_message = "O ECR da homologação existe com o Airflow desligado: o desligar não o destrói."
  }

  assert {
    condition     = output.fluxo == null && output.disparo_do_fluxo == null && output.airflow.ligado == false
    error_message = "Desligado, as saídas do fluxo e do Airflow ficam nulas."
  }
}

# Os mesmos segredos de prod existem mesmo com o Airflow desligado: o desenvolvedor grava os valores
# antes da fase 2.
run "segredos_iguais_aos_de_prod" {
  command = plan

  assert {
    condition     = toset(keys(module.segredos.arns)) == toset(["dbt-chave", "airflow-banco-senha", "airflow-jwt", "airflow-senha", "hmac-chave", "qualidade-chave", "elimina-hmac-chave", "mes-fechado-chave", "source1-leitor", "source1-mestre"])
    error_message = "A homologação tem os mesmos dez segredos da produção."
  }
}

run "ligado_sem_conta_falha" {
  command = plan

  variables {
    airflow_homologacao_ligado = true
  }

  expect_failures = [var.snowflake_conta]
}

run "servico_exige_airflow_ligado" {
  command = plan

  variables {
    airflow_servico_homologacao_ligado = true
    nat_homologacao_ligado             = true
  }

  expect_failures = [var.airflow_servico_homologacao_ligado]
}

run "servico_exige_nat_ligado" {
  command = plan

  variables {
    airflow_homologacao_ligado         = true
    airflow_servico_homologacao_ligado = true
    snowflake_conta                    = "org-conta"
  }

  expect_failures = [var.airflow_servico_homologacao_ligado]
}

# Fase 1: o Airflow nasce com o serviço em 0 e tudo com o prefixo da homologação.
run "airflow_homologacao_ligado_com_o_prefixo_da_homologacao" {
  command = apply

  variables {
    airflow_homologacao_ligado = true
    snowflake_conta            = "org-conta"
  }

  # A imagem das tarefas não tem ENTRYPOINT padrão: as task definitions que a usam (extração e as
  # do fluxo) declaram o próprio. A do Airflow fica de fora: usa a imagem oficial e só define `command`.
  assert {
    condition     = module.extracao[0].entrypoint == ["python", "task_extracao.py"] && length(module.fluxo[0].entrypoints) == 7 && alltrue([for e in values(module.fluxo[0].entrypoints) : length(e) > 0])
    error_message = "Toda task definition da imagem das tarefas declara o próprio entryPoint."
  }

  assert {
    condition     = length(module.airflow) == 1 && module.airflow[0].tarefas_desejadas == 0
    error_message = "Ligado, o Airflow existe e o serviço nasce com 0 tarefas."
  }

  assert {
    condition     = module.extracao[0].familia == "homologacao-tarefa-extracao"
    error_message = "As famílias de task definition levam o prefixo homologacao-."
  }

  assert {
    condition     = length(module.fluxo[0].familias) == 7 && alltrue([for f in values(module.fluxo[0].familias) : startswith(f, "homologacao-tarefa-")])
    error_message = "As sete tarefas do fluxo da homologação levam a família homologacao-tarefa-<tarefa>."
  }

  assert {
    condition     = module.airflow[0].variaveis_ecs["ECS_SECURITY_GROUPS_EXTRACAO"] == module.rede.security_group_extracao_id && module.airflow[0].variaveis_ecs["ECS_TAREFA_ESTADO_SOURCES"] == module.fluxo[0].familias["estado_sources"]
    error_message = "O Airflow da homologação recebe o security group da extração e a família do estado das sources."
  }

  assert {
    condition     = length(output.grupos_de_log) > 0 && alltrue([for g in values(output.grupos_de_log) : startswith(g, "homologacao-")])
    error_message = "Os grupos de log da homologação levam o prefixo homologacao-, e nenhum é o de prod."
  }

  assert {
    condition     = keys(module.ecr.repositorios) == ["airflow", "tarefas"]
    error_message = "A homologação tem o próprio par de repositórios ECR (airflow e tarefas)."
  }

  assert {
    condition     = module.airflow[0].imagem_por_conteiner == { for c in ["scheduler", "api-server", "dag-processor"] : c => "123456789012.dkr.ecr.us-east-2.amazonaws.com/homologacao-airflow@sha256:a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1a1" }
    error_message = "Os três contêineres usam a imagem do Airflow por repositório@digest, e nenhum por tag."
  }

  assert {
    condition     = module.airflow[0].imagem_tarefas == "123456789012.dkr.ecr.us-east-2.amazonaws.com/homologacao-tarefas@sha256:b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2b2"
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

# Isolamento: usuário, papel, warehouse e banco do Snowflake são os da homologação, e os buckets,
# os dela.
run "snowflake_e_buckets_so_da_homologacao" {
  command = apply

  variables {
    airflow_homologacao_ligado = true
    snowflake_conta            = "org-conta"
  }

  assert {
    condition     = module.extracao[0].ambiente["BUCKET_BRUTA"] == module.bucket_bruta.bucket && module.extracao[0].ambiente["BUCKET_REJEITADOS"] == module.bucket_rejeitados.bucket && module.extracao[0].ambiente["BUCKET_MAPA"] == module.bucket_mapa.bucket
    error_message = "A extração da homologação lê e grava só nos buckets da homologação, nunca nos de prod."
  }

  assert {
    condition     = length(module.fluxo[0].ambiente) == 7 && alltrue([for k, a in module.fluxo[0].ambiente : startswith(a["SNOWFLAKE_USER"], "ZELO_HOMOLOGACAO_") && startswith(a["SNOWFLAKE_ROLE"], "ZELO_HOMOLOGACAO_") && a["SNOWFLAKE_DATABASE"] == "ZELO_HOMOLOGACAO" && a["SNOWFLAKE_WAREHOUSE"] == "ZELO_HOMOLOGACAO_XS"])
    error_message = "Toda tarefa do fluxo conecta no banco, no warehouse e com o usuário da homologação."
  }

  assert {
    condition     = alltrue([for b in values(output.buckets) : startswith(b, "zelo-homologacao-")])
    error_message = "Todo bucket da homologação leva o prefixo zelo-homologacao-."
  }

  assert {
    condition     = module.fluxo[0].ambiente["mes_fechado"]["BUCKET_MES_FECHADO"] == module.bucket_mes_fechado.bucket && startswith(module.fluxo[0].ambiente["mes_fechado"]["BUCKET_MES_FECHADO"], "zelo-homologacao-")
    error_message = "O mês fechado grava no bucket da homologação."
  }
}

# A retenção por objeto do mês fechado é a mesma dos 7 dias do bucket, vinda de um só lugar.
run "mes_fechado_recebe_a_retencao_de_7_dias" {
  command = apply

  variables {
    airflow_homologacao_ligado = true
    snowflake_conta            = "org-conta"
  }

  assert {
    condition     = module.fluxo[0].ambiente["mes_fechado"]["RETENCAO_DIAS"] == "7" && module.bucket_bruta.retencao_padrao_dias == 7
    error_message = "O mês fechado trava cada objeto por 7 dias, a mesma janela da bruta."
  }
}

run "servico_sobe_so_com_o_interruptor" {
  command = apply

  variables {
    airflow_homologacao_ligado         = true
    airflow_servico_homologacao_ligado = true
    nat_homologacao_ligado             = true
    snowflake_conta                    = "org-conta"
  }

  assert {
    condition     = module.airflow[0].servico == "airflow" && module.airflow[0].tarefas_desejadas == 1
    error_message = "O serviço se chama airflow e sobe com uma tarefa."
  }
}

# A trava `tag_imagem` vence a imagem mais recente: a tag das duas imagens é a dela.
run "tag_imagem_trava_o_par" {
  command = apply

  variables {
    airflow_homologacao_ligado = true
    snowflake_conta            = "org-conta"
    tag_imagem                 = "ffffffffffff"
  }

  assert {
    condition     = module.airflow[0].tag_das_imagens == "ffffffffffff"
    error_message = "Com tag_imagem, as duas imagens são escolhidas por ela, e não pela mais recente."
  }
}

# O security group da extração existe sempre, para a réplica o liberar. O endereço da réplica na extração
# é conferido em replica.tftest.hcl.
run "security_group_da_extracao" {
  command = apply

  variables {
    airflow_homologacao_ligado = true
    snowflake_conta            = "org-conta"
  }

  assert {
    condition     = output.security_group_extracao_id == module.rede.security_group_extracao_id && output.security_group_extracao_id != module.rede.security_group_tarefas_id
    error_message = "A saída é o security group da extração, e não o das tarefas."
  }
}

# Onde o ops/extrair-source1.sh dispara a tarefa: o cluster do Airflow, as sub-redes privadas e o security group da
# extração, o único que a réplica aceita, e não o das tarefas.
run "saida_da_extracao_da_source1" {
  command = apply

  variables {
    airflow_homologacao_ligado = true
    snowflake_conta            = "org-conta"
  }

  assert {
    condition     = output.extracao.familia_source1 == "homologacao-tarefa-extracao-source1" && output.extracao.cluster == module.airflow[0].cluster
    error_message = "A saída traz a família da tarefa da source 1 e o cluster do Airflow."
  }

  assert {
    condition     = output.extracao.security_group == module.rede.security_group_extracao_id && output.extracao.security_group != module.rede.security_group_tarefas_id && output.extracao.subnets == module.rede.subnet_ids_privadas
    error_message = "A tarefa roda nas sub-redes privadas com o security group da extração."
  }

  assert {
    condition     = output.extracao.grupo_de_log == module.observabilidade.grupos_de_log["tarefas"]
    error_message = "O log da tarefa vai ao grupo das tarefas."
  }
}

run "extracao_sem_endereco_nao_leva_source1_host" {
  command = apply

  variables {
    airflow_homologacao_ligado = true
    snowflake_conta            = "org-conta"
  }

  assert {
    condition     = !contains(keys(module.extracao[0].ambiente), "SOURCE1_HOST")
    error_message = "Sem endereço, a extração fica sem SOURCE1_HOST."
  }
}

# Confere a réplica da source 1 sem credencial: o RDS é privado, criptografado e sem snapshot final, a
# entrada é só dos security groups da extração e do semeio, nenhum valor de segredo vai ao plano, e
# `ligada=false` não cria o RDS. A raiz não está na matriz da CI: o teste roda local.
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

  # O ARN do segredo precisa ser um ARN válido para entrar no bloco `secrets`.
  mock_resource "aws_secretsmanager_secret" {
    defaults = {
      arn = "arn:aws:secretsmanager:us-east-2:123456789012:secret:source1-replica-mestre-AbCdEf"
    }
  }

  mock_data "aws_secretsmanager_secret" {
    defaults = {
      arn = "arn:aws:secretsmanager:us-east-2:123456789012:secret:leitor-AbCdEf"
    }
  }

  mock_resource "aws_iam_role" {
    defaults = {
      arn = "arn:aws:iam::123456789012:role/source1-replica-x"
    }
  }

  mock_resource "aws_db_instance" {
    defaults = {
      address = "source1-replica.abcdefghijkl.us-east-2.rds.amazonaws.com"
    }
  }

  mock_data "aws_ecr_image" {
    defaults = {
      image_digest = "sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    }
  }

  # Valor falso do segredo: o teste confere que ele não aparece em nenhum recurso planejado.
  mock_ephemeral "aws_secretsmanager_secret_version" {
    defaults = {
      secret_string = "xxxxxxxxxxxxxxxxxxxx"
    }
  }
}

# ARNs distintos por leitor: com o mesmo ARN nos dois, trocar um leitor pelo outro passaria despercebido.
override_data {
  target = data.aws_secretsmanager_secret.leitor["prod"]
  values = {
    arn = "arn:aws:secretsmanager:us-east-2:123456789012:secret:prod-source1-leitor-AbCdEf"
  }
}

override_data {
  target = data.aws_secretsmanager_secret.leitor["homologacao"]
  values = {
    arn = "arn:aws:secretsmanager:us-east-2:123456789012:secret:homologacao-source1-leitor-GhIjKl"
  }
}

override_data {
  target = data.terraform_remote_state.prod
  values = {
    outputs = {
      vpc_id                     = "vpc-0123456789abcdef0"
      subnet_ids_privadas        = ["subnet-0aaaaaaaaaaaaaaaa", "subnet-0bbbbbbbbbbbbbbbb"]
      security_group_extracao_id = "sg-0prod000000000000"
    }
  }
}

override_data {
  target = data.terraform_remote_state.homologacao
  values = {
    outputs = {
      security_group_extracao_id = "sg-0homologacao00000"
      airflow                    = { repositorios = { tarefas = "123456789012.dkr.ecr.us-east-2.amazonaws.com/homologacao-tarefas", airflow = "123456789012.dkr.ecr.us-east-2.amazonaws.com/homologacao-airflow" } }
    }
  }
}

run "rds_privado_criptografado_e_sem_snapshot_final" {
  command = plan

  variables {
    ligada = true
  }

  assert {
    condition     = length(aws_db_instance.replica) == 1 && aws_db_instance.replica[0].publicly_accessible == false && aws_db_instance.replica[0].storage_encrypted == true
    error_message = "O RDS da réplica é privado e criptografado."
  }

  assert {
    condition     = aws_db_instance.replica[0].skip_final_snapshot == true && aws_db_instance.replica[0].backup_retention_period == 0 && aws_db_instance.replica[0].deletion_protection == false
    error_message = "O RDS é destruído sem snapshot final e sem backup, e sem proteção contra exclusão."
  }

  assert {
    condition     = aws_db_instance.replica[0].engine == "postgres" && aws_db_instance.replica[0].engine_version == "18" && aws_db_instance.replica[0].instance_class == "db.t4g.micro" && aws_db_instance.replica[0].allocated_storage == 20
    error_message = "O RDS é Postgres 18, db.t4g.micro e 20 GB."
  }
}

run "entrada_so_dos_security_groups_da_extracao_e_do_semeio" {
  command = plan

  variables {
    ligada = true
  }

  assert {
    condition     = toset(keys(aws_vpc_security_group_ingress_rule.da_extracao)) == toset(["prod", "homologacao"])
    error_message = "A réplica tem uma regra de entrada por ambiente com extração."
  }

  assert {
    condition     = aws_vpc_security_group_ingress_rule.da_extracao["prod"].referenced_security_group_id == "sg-0prod000000000000" && aws_vpc_security_group_ingress_rule.da_extracao["homologacao"].referenced_security_group_id == "sg-0homologacao00000"
    error_message = "Cada regra aponta para o security group da extração do ambiente."
  }

  assert {
    condition     = alltrue([for r in values(aws_vpc_security_group_ingress_rule.da_extracao) : r.cidr_ipv4 == null && r.from_port == 5432 && r.to_port == 5432])
    error_message = "A entrada é só pela 5432 e nunca por CIDR."
  }

  assert {
    condition     = aws_vpc_security_group_ingress_rule.do_semeio.cidr_ipv4 == null && aws_vpc_security_group_ingress_rule.do_semeio.from_port == 5432 && aws_vpc_security_group_ingress_rule.do_semeio.to_port == 5432
    error_message = "O semeio entra pelo próprio security group, pela 5432."
  }
}

# Ambiente que ainda não aplicou a saída nova: a regra dele não existe, e a do outro segue.
run "ambiente_sem_security_group_da_extracao_nao_ganha_regra" {
  command = plan

  variables {
    ligada = true
  }

  override_data {
    target = data.terraform_remote_state.homologacao
    values = {
      outputs = {
        airflow = { repositorios = { tarefas = "123456789012.dkr.ecr.us-east-2.amazonaws.com/homologacao-tarefas" } }
      }
    }
  }

  assert {
    condition     = toset(keys(aws_vpc_security_group_ingress_rule.da_extracao)) == toset(["prod"])
    error_message = "Sem o security group da homologação no estado, só a regra de prod existe."
  }
}

# Apply no provedor falso: o endereço do RDS só existe depois do apply, e a task definition o leva.
run "nenhum_valor_de_segredo_no_plano" {
  command = apply

  variables {
    ligada = true
  }

  assert {
    condition     = aws_db_instance.replica[0].password == null
    error_message = "A senha entra por password_wo e não aparece no plano."
  }

  assert {
    condition     = !strcontains(aws_ecs_task_definition.semeio[0].container_definitions, "xxxxxxxxxxxxxxxxxxxx")
    error_message = "A task definition não leva o valor do segredo, só o ARN."
  }

  assert {
    condition     = toset([for s in jsondecode(aws_ecs_task_definition.semeio[0].container_definitions)[0].secrets : s.name]) == toset(["SOURCE1_MESTRE_SENHA", "SOURCE1_LEITOR_PROD_SENHA", "SOURCE1_LEITOR_HOMOLOGACAO_SENHA"])
    error_message = "As três senhas chegam pelo bloco secrets."
  }

  assert {
    condition = {
      for s in jsondecode(aws_ecs_task_definition.semeio[0].container_definitions)[0].secrets : s.name => s.valueFrom
      } == {
      SOURCE1_MESTRE_SENHA             = "arn:aws:secretsmanager:us-east-2:123456789012:secret:source1-replica-mestre-AbCdEf"
      SOURCE1_LEITOR_PROD_SENHA        = "arn:aws:secretsmanager:us-east-2:123456789012:secret:prod-source1-leitor-AbCdEf"
      SOURCE1_LEITOR_HOMOLOGACAO_SENHA = "arn:aws:secretsmanager:us-east-2:123456789012:secret:homologacao-source1-leitor-GhIjKl"
    }
    error_message = "Cada senha vem do segredo do seu usuário: o mestre, o leitor de prod e o leitor da homologação."
  }

  assert {
    condition     = toset(flatten([for st in jsondecode(aws_iam_role_policy.execucao_segredos[0].policy).Statement : st.Resource])) == toset(["arn:aws:secretsmanager:us-east-2:123456789012:secret:source1-replica-mestre-AbCdEf", "arn:aws:secretsmanager:us-east-2:123456789012:secret:prod-source1-leitor-AbCdEf", "arn:aws:secretsmanager:us-east-2:123456789012:secret:homologacao-source1-leitor-GhIjKl"])
    error_message = "O papel de execução lê exatamente os três segredos que o bloco secrets injeta, sem curinga."
  }
}

run "desligada_nao_cria_o_rds_e_mantem_o_segredo" {
  command = plan

  variables {
    ligada = false
  }

  assert {
    condition     = length(aws_db_instance.replica) == 0 && length(aws_ecs_task_definition.semeio) == 0
    error_message = "Desligada, a réplica não cria o RDS nem a task definition."
  }

  assert {
    condition     = output.semeio.familia == null && output.semeio.cluster == "source1-replica-semeio"
    error_message = "Desligada, o roteiro de semeio não acha a família da tarefa, e o cluster segue existindo."
  }

  assert {
    condition     = toset(keys(module.segredos.arns)) == toset(["mestre"])
    error_message = "O nome do segredo do mestre existe com a réplica desligada."
  }

  assert {
    condition     = output.endereco == null
    error_message = "Sem RDS, não há endereço."
  }

  assert {
    condition     = length(data.aws_ecr_image.tarefas) == 0 && length(data.aws_secretsmanager_secret.leitor) == 0
    error_message = "Desligada, a raiz não lê a imagem nem os segredos dos leitores."
  }
}

run "imagem_mais_recente_do_ecr_da_homologacao" {
  command = apply

  variables {
    ligada = true
  }

  assert {
    condition     = output.semeio.familia == "source1-replica-semear" && output.ligada == true
    error_message = "Ligada, o roteiro de semeio acha a família da task definition."
  }

  assert {
    condition     = data.aws_ecr_image.tarefas[0].repository_name == "homologacao-tarefas" && data.aws_ecr_image.tarefas[0].most_recent == true && data.aws_ecr_image.tarefas[0].image_tag == null
    error_message = "Sem trava, a imagem é a mais recente do repositório homologacao-tarefas."
  }

  assert {
    condition     = startswith(jsondecode(aws_ecs_task_definition.semeio[0].container_definitions)[0].image, "123456789012.dkr.ecr.us-east-2.amazonaws.com/homologacao-tarefas@sha256:") && !strcontains(aws_ecs_task_definition.semeio[0].container_definitions, "prod-tarefas")
    error_message = "A task definition fixa a imagem por digest do repositório da homologação, nunca o de prod."
  }
}

run "tag_travada_usa_a_tag_informada" {
  command = apply

  variables {
    ligada            = true
    tag_imagem_semeio = "0123456789ab"
  }

  assert {
    condition     = data.aws_ecr_image.tarefas[0].image_tag == "0123456789ab" && data.aws_ecr_image.tarefas[0].most_recent == null
    error_message = "Com a trava, a imagem é a da tag informada, e não a mais recente."
  }
}

run "tag_fora_do_formato_do_hash_falha" {
  command = plan

  variables {
    ligada            = true
    tag_imagem_semeio = "latest"
  }

  expect_failures = [var.tag_imagem_semeio]
}

run "tag_com_tamanho_ou_caixa_errados_falha" {
  command = plan

  variables {
    ligada            = true
    tag_imagem_semeio = "0123456789ABC"
  }

  expect_failures = [var.tag_imagem_semeio]
}

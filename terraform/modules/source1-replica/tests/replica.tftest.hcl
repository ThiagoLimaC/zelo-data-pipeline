# Confere o módulo da réplica da source 1 sem credencial, direto nos recursos: a entrada só por referência
# de security group (nunca por CIDR, e sem regra inline), o prefixo do ambiente em todo nome, a senha do
# mestre só por password_wo e a versão dela, as validações de `nome` e de `tag_imagem_semeio` e a
# postcondition da senha do mestre. As raízes provam a ligação de cada ambiente.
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

  mock_resource "aws_iam_role" {
    defaults = {
      arn = "arn:aws:iam::123456789012:role/mock"
    }
  }

  mock_resource "aws_db_instance" {
    defaults = {
      address = "mock.abcdefghijkl.us-east-2.rds.amazonaws.com"
    }
  }

  mock_data "aws_ecr_image" {
    defaults = {
      image_digest = "sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    }
  }

  # Senha falsa válida: letras e números, 16 caracteres ou mais.
  mock_ephemeral "aws_secretsmanager_secret_version" {
    defaults = {
      secret_string = "xxxxxxxxxxxxxxxxxxxx"
    }
  }
}

# Mesmo provedor falso, com a senha do mestre fora da regra: 20 caracteres com símbolo e 8 só com letras e números.
mock_provider "aws" {
  alias = "senha_com_simbolo"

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

  mock_ephemeral "aws_secretsmanager_secret_version" {
    defaults = {
      secret_string = "senha-com-simbolo!!!"
    }
  }
}

mock_provider "aws" {
  alias = "senha_curta"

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

  mock_ephemeral "aws_secretsmanager_secret_version" {
    defaults = {
      secret_string = "Curta123"
    }
  }
}

variables {
  nome                       = "homologacao"
  vpc_id                     = "vpc-0123456789abcdef0"
  subnet_ids                 = ["subnet-0aaaaaaaaaaaaaaaa", "subnet-0bbbbbbbbbbbbbbbb"]
  security_group_extracao_id = "sg-0extracao00000000"
  segredo_mestre_arn         = "arn:aws:secretsmanager:us-east-2:123456789012:secret:homologacao-source1-mestre-AbCdEf"
  segredo_leitor_arn         = "arn:aws:secretsmanager:us-east-2:123456789012:secret:homologacao-source1-leitor-GhIjKl"
  repositorio_tarefas        = "123456789012.dkr.ecr.us-east-2.amazonaws.com/homologacao-tarefas"
}

run "entrada_so_por_referencia_de_security_group" {
  command = apply

  assert {
    condition     = aws_vpc_security_group_ingress_rule.da_extracao.referenced_security_group_id == "sg-0extracao00000000" && aws_vpc_security_group_ingress_rule.da_extracao.cidr_ipv4 == null
    error_message = "A extração entra pelo security group recebido, e não por CIDR."
  }

  assert {
    condition     = aws_vpc_security_group_ingress_rule.do_semeio.referenced_security_group_id == aws_security_group.semeio.id && aws_vpc_security_group_ingress_rule.do_semeio.cidr_ipv4 == null
    error_message = "O semeio entra pelo próprio security group, e não por CIDR."
  }

  assert {
    condition     = alltrue([for r in [aws_vpc_security_group_ingress_rule.da_extracao, aws_vpc_security_group_ingress_rule.do_semeio] : r.from_port == 5432 && r.to_port == 5432 && r.ip_protocol == "tcp"])
    error_message = "As duas regras abrem só a 5432 por TCP."
  }

  assert {
    condition     = length(aws_security_group.replica.ingress) == 0
    error_message = "O security group da réplica não tem regra de entrada inline, só as duas regras por referência."
  }
}

run "tudo_leva_o_prefixo_da_homologacao" {
  command = apply

  assert {
    condition     = alltrue([for n in [aws_db_instance.replica.identifier, aws_db_subnet_group.this.name, aws_security_group.replica.name, aws_security_group.semeio.name, aws_ecs_cluster.semeio.name, aws_ecs_task_definition.semeio.family, aws_iam_role.execucao.name] : startswith(n, "homologacao-source1-replica")]) && startswith(aws_cloudwatch_log_group.semeio.name, "/zelo/homologacao-source1-replica")
    error_message = "Todo nome do módulo leva o prefixo homologacao-source1-replica, para não colidir com o de prod na mesma conta."
  }
}

run "tudo_leva_o_prefixo_de_prod" {
  command = apply

  variables {
    nome = "prod"
  }

  assert {
    condition     = alltrue([for n in [aws_db_instance.replica.identifier, aws_db_subnet_group.this.name, aws_security_group.replica.name, aws_security_group.semeio.name, aws_ecs_cluster.semeio.name, aws_ecs_task_definition.semeio.family, aws_iam_role.execucao.name] : startswith(n, "prod-source1-replica")]) && startswith(aws_cloudwatch_log_group.semeio.name, "/zelo/prod-source1-replica")
    error_message = "Todo nome do módulo leva o prefixo prod-source1-replica, para não colidir com o da homologação na mesma conta."
  }
}

run "versao_da_senha_do_mestre_chega_ao_rds" {
  command = plan

  variables {
    versao_senha_mestre = 3
  }

  assert {
    condition     = aws_db_instance.replica.password_wo_version == 3
    error_message = "A versão da senha do mestre vai ao RDS em password_wo_version."
  }
}

run "sem_trava_usa_a_imagem_mais_recente" {
  command = plan

  assert {
    condition     = data.aws_ecr_image.tarefas.most_recent == true && data.aws_ecr_image.tarefas.image_tag == null && data.aws_ecr_image.tarefas.repository_name == "homologacao-tarefas"
    error_message = "Sem trava, a imagem é a mais recente do repositório de tarefas."
  }
}

run "tag_travada_usa_a_tag_informada" {
  command = plan

  variables {
    tag_imagem_semeio = "0123456789ab"
  }

  assert {
    condition     = data.aws_ecr_image.tarefas.image_tag == "0123456789ab" && data.aws_ecr_image.tarefas.most_recent == null
    error_message = "Com a trava, a imagem é a da tag informada, e não a mais recente."
  }
}

run "tag_fora_do_formato_do_hash_falha" {
  command = plan

  variables {
    tag_imagem_semeio = "latest"
  }

  expect_failures = [var.tag_imagem_semeio]
}

run "tag_com_tamanho_ou_caixa_errados_falha" {
  command = plan

  variables {
    tag_imagem_semeio = "0123456789ABC"
  }

  expect_failures = [var.tag_imagem_semeio]
}

run "nome_de_outro_ambiente_falha" {
  command = plan

  variables {
    nome = "staging"
  }

  expect_failures = [var.nome]
}

# A postcondition não mostra o valor e recusa o que o RDS recusa. O valor falso muda por provedor falso,
# porque o recurso efêmero devolve o que o mock manda.
run "senha_do_mestre_com_simbolo_falha" {
  command = plan

  providers = {
    aws = aws.senha_com_simbolo
  }

  expect_failures = [ephemeral.aws_secretsmanager_secret_version.mestre]
}

run "senha_do_mestre_curta_falha" {
  command = plan

  providers = {
    aws = aws.senha_curta
  }

  expect_failures = [ephemeral.aws_secretsmanager_secret_version.mestre]
}

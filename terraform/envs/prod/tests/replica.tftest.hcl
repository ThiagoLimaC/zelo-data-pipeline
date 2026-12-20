# Confere a réplica da source 1 de prod, sem credencial: o RDS é privado, criptografado e sem snapshot
# final, a entrada é só dos security groups da extração do próprio ambiente e do semeio, nenhum valor de
# segredo vai ao plano, o semeio recebe só o leitor de prod, e `replica_prod_ligada` em falso não cria
# nada, não lê o ECR da homologação e mantém o nome do segredo do mestre.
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
      arn = "arn:aws:ecs:us-east-2:123456789012:cluster/prod-x"
    }
  }

  mock_resource "aws_db_instance" {
    defaults = {
      address = "prod-source1-replica.abcdefghijkl.us-east-2.rds.amazonaws.com"
    }
  }

  # O ECR da homologação, de onde o semeio de prod tira a imagem: a CI só envia imagem a ele.
  mock_data "aws_ecr_repository" {
    defaults = {
      repository_url = "123456789012.dkr.ecr.us-east-2.amazonaws.com/homologacao-tarefas"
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

# ARN distinto por segredo: com o mesmo ARN no mestre e no leitor, trocar um pelo outro passaria despercebido.
override_resource {
  target = module.segredos.aws_secretsmanager_secret.this["source1-mestre"]
  values = {
    arn = "arn:aws:secretsmanager:us-east-2:123456789012:secret:prod-source1-mestre-AbCdEf"
  }
}

override_resource {
  target = module.segredos.aws_secretsmanager_secret.this["source1-leitor"]
  values = {
    arn = "arn:aws:secretsmanager:us-east-2:123456789012:secret:prod-source1-leitor-GhIjKl"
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

# As imagens do Airflow, só para os testes que ligam o Airflow e a extração junto com a réplica.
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

run "desligada_nao_cria_a_replica_nem_le_o_ecr_e_mantem_o_segredo" {
  command = plan

  variables {
    replica_prod_ligada = false
  }

  assert {
    condition     = length(module.source1_replica) == 0
    error_message = "Desligada, a réplica não cria o RDS, a task definition do semeio nem a política de execução."
  }

  assert {
    condition     = length(data.aws_ecr_repository.tarefas_da_homologacao) == 0
    error_message = "Desligada, a raiz de prod não lê o repositório de tarefas da homologação."
  }

  assert {
    condition     = output.semeio == null
    error_message = "Sem réplica, o roteiro de semeio não acha onde disparar a tarefa."
  }

  assert {
    condition     = contains(keys(module.segredos.arns), "source1-mestre") && contains(keys(module.segredos.arns), "source1-leitor")
    error_message = "Os nomes dos segredos do mestre e do leitor existem com a réplica desligada."
  }
}

run "rds_privado_criptografado_e_sem_snapshot_final" {
  command = apply

  variables {
    replica_prod_ligada = true
  }

  assert {
    condition     = length(module.source1_replica) == 1 && module.source1_replica[0].banco.publico == false && module.source1_replica[0].banco.criptografado == true
    error_message = "O RDS da réplica é privado e criptografado."
  }

  assert {
    condition     = module.source1_replica[0].banco.pula_snapshot_final == true && module.source1_replica[0].banco.retencao_backup == 0 && module.source1_replica[0].banco.protegido == false
    error_message = "O RDS é destruído sem snapshot final e sem backup, e sem proteção contra exclusão."
  }

  assert {
    condition     = module.source1_replica[0].banco.motor == "postgres" && module.source1_replica[0].banco.versao == "18" && module.source1_replica[0].banco.classe == "db.t4g.micro" && module.source1_replica[0].banco.armazenamento_gb == 20
    error_message = "O RDS é Postgres 18, db.t4g.micro e 20 GB."
  }

  assert {
    condition     = module.source1_replica[0].banco.tipo_armazenamento == "gp3" && module.source1_replica[0].banco.multi_az == false
    error_message = "O RDS usa armazenamento gp3 e uma só zona."
  }

  assert {
    condition     = module.source1_replica[0].banco.identificador == "prod-source1-replica"
    error_message = "O identificador do RDS leva o prefixo de prod, para não colidir com o da homologação na mesma conta."
  }
}

run "entrada_so_dos_security_groups_da_extracao_e_do_semeio" {
  command = apply

  variables {
    replica_prod_ligada = true
  }

  assert {
    condition     = toset(keys(module.source1_replica[0].regras_de_entrada)) == toset(["da_extracao", "do_semeio"])
    error_message = "A réplica tem só duas regras de entrada: a da extração e a do semeio."
  }

  assert {
    condition     = module.source1_replica[0].regras_de_entrada.da_extracao.grupo_de_origem == module.rede.security_group_extracao_id && module.source1_replica[0].regras_de_entrada.da_extracao.grupo_de_origem != module.rede.security_group_tarefas_id
    error_message = "A entrada da extração vem do security group da extração de prod, e não do das tarefas."
  }

  assert {
    condition     = module.source1_replica[0].regras_de_entrada.do_semeio.grupo_de_origem == module.source1_replica[0].semeio.security_group
    error_message = "O semeio entra pelo próprio security group."
  }

  assert {
    condition     = alltrue([for r in values(module.source1_replica[0].regras_de_entrada) : r.cidr == null && r.porta_de == 5432 && r.porta_ate == 5432])
    error_message = "A entrada é só pela 5432 e nunca por CIDR."
  }
}

# Apply no provedor falso: o endereço do RDS só existe depois do apply, e a task definition o leva.
run "semeio_recebe_o_contrato_e_so_o_leitor_de_prod" {
  command = apply

  variables {
    replica_prod_ligada = true
  }

  assert {
    condition     = module.source1_replica[0].banco.senha_no_plano == false
    error_message = "A senha entra por password_wo e não aparece no plano."
  }

  assert {
    condition     = !strcontains(module.source1_replica[0].definicao_do_conteiner, "xxxxxxxxxxxxxxxxxxxx")
    error_message = "A task definition não leva o valor do segredo, só o ARN."
  }

  assert {
    condition     = module.source1_replica[0].ambiente == { SOURCE1_HOST = "prod-source1-replica.abcdefghijkl.us-east-2.rds.amazonaws.com", SOURCE1_MESTRE_USUARIO = "mestre", SOURCE1_AMBIENTE = "prod" }
    error_message = "O semeio recebe o endereço, o usuário do mestre e o ambiente em texto, e nada mais."
  }

  assert {
    condition = module.source1_replica[0].segredos == {
      SOURCE1_MESTRE_SENHA = "arn:aws:secretsmanager:us-east-2:123456789012:secret:prod-source1-mestre-AbCdEf"
      SOURCE1_LEITOR_SENHA = "arn:aws:secretsmanager:us-east-2:123456789012:secret:prod-source1-leitor-GhIjKl"
    }
    error_message = "O mestre vem do segredo do mestre, e o leitor do segredo do leitor de prod; as variáveis por ambiente antigas não existem."
  }

  assert {
    condition     = module.source1_replica[0].segredos_do_papel_de_execucao == toset(["arn:aws:secretsmanager:us-east-2:123456789012:secret:prod-source1-mestre-AbCdEf", "arn:aws:secretsmanager:us-east-2:123456789012:secret:prod-source1-leitor-GhIjKl"])
    error_message = "O papel de execução lê exatamente os dois segredos que o bloco secrets injeta, sem curinga."
  }
}

run "tudo_leva_o_prefixo_de_prod" {
  command = apply

  variables {
    replica_prod_ligada = true
  }

  assert {
    condition     = output.semeio.cluster == "prod-source1-replica-semeio" && output.semeio.familia == "prod-source1-replica-semear" && output.semeio.grupo_de_log == "/zelo/prod-source1-replica-semeio"
    error_message = "O cluster, a família e o log do semeio levam o prefixo prod-source1-replica."
  }

  assert {
    condition     = output.semeio.subnets == tolist(module.rede.subnet_ids_privadas) && output.semeio.security_group == module.source1_replica[0].regras_de_entrada.do_semeio.grupo_de_origem
    error_message = "O semeio roda nas sub-redes privadas de prod, com o security group dele."
  }
}

# A CI só envia imagem ao ECR da homologação: o semeio de prod usa a imagem das tarefas de lá, por digest.
run "imagem_do_semeio_e_a_do_ecr_da_homologacao" {
  command = apply

  variables {
    replica_prod_ligada = true
  }

  assert {
    condition     = data.aws_ecr_repository.tarefas_da_homologacao[0].name == "homologacao-tarefas"
    error_message = "Em prod, o repositório de tarefas da réplica é lido por nome: homologacao-tarefas."
  }

  assert {
    condition     = startswith(jsondecode(module.source1_replica[0].definicao_do_conteiner)[0].image, "123456789012.dkr.ecr.us-east-2.amazonaws.com/homologacao-tarefas@sha256:") && !strcontains(module.source1_replica[0].definicao_do_conteiner, "prod-tarefas")
    error_message = "A task definition fixa a imagem por digest do repositório de tarefas da homologação, e não o de prod, que não recebe imagem."
  }
}

# As duas travas da réplica chegam ao módulo pelas variáveis da raiz.
run "versao_da_senha_e_tag_da_imagem_chegam_ao_modulo" {
  command = apply

  variables {
    replica_prod_ligada         = true
    source1_versao_senha_mestre = 2
    source1_tag_imagem_semeio   = "0123456789ab"
  }

  assert {
    condition     = module.source1_replica[0].banco.versao_senha == 2
    error_message = "A versão da senha do mestre da raiz vai ao RDS."
  }

  assert {
    condition     = module.source1_replica[0].imagem.tag == "0123456789ab" && module.source1_replica[0].imagem.mais_recente == null
    error_message = "A tag travada da raiz escolhe a imagem do semeio, no lugar da mais recente."
  }
}

# O endereço do RDS chega à extração de prod em SOURCE1_HOST, sem passar por variável de entrada.
run "endereco_da_replica_na_extracao" {
  command = apply

  variables {
    airflow_prod_ligado = true
    replica_prod_ligada = true
    snowflake_conta     = "org-conta"
  }

  assert {
    condition     = module.extracao[0].ambiente["SOURCE1_HOST"] == module.source1_replica[0].endereco && module.extracao[0].ambiente["SOURCE1_HOST"] == "prod-source1-replica.abcdefghijkl.us-east-2.rds.amazonaws.com"
    error_message = "A extração recebe o endereço da réplica do próprio prod em SOURCE1_HOST."
  }

  assert {
    condition     = module.extracao[0].source1.ambiente["SOURCE1_HOST"] == module.source1_replica[0].endereco && module.extracao[0].source1.ambiente["SOURCE1_AMBIENTE"] == "prod"
    error_message = "A extração da source 1 recebe o endereço da réplica e o ambiente prod, que dá o nome do leitor."
  }

  assert {
    condition     = module.extracao[0].source1.segredos["SOURCE1_LEITOR_SENHA"] == "arn:aws:secretsmanager:us-east-2:123456789012:secret:prod-source1-leitor-GhIjKl" && module.extracao[0].source1.segredos["HMAC_CHAVE"] != module.extracao[0].source1.segredos["SOURCE1_LEITOR_SENHA"]
    error_message = "A senha do leitor vem do segredo source1-leitor do próprio ambiente, e a chave do HMAC de outro segredo."
  }
}

run "replica_desligada_deixa_a_extracao_sem_endereco" {
  command = apply

  variables {
    airflow_prod_ligado = true
    replica_prod_ligada = false
    snowflake_conta     = "org-conta"
  }

  assert {
    condition     = !contains(keys(module.extracao[0].ambiente), "SOURCE1_HOST")
    error_message = "Sem réplica, a extração fica sem SOURCE1_HOST."
  }

  assert {
    condition     = !contains(keys(module.extracao[0].source1.ambiente), "SOURCE1_HOST")
    error_message = "Sem réplica, a extração da source 1 também fica sem SOURCE1_HOST."
  }
}

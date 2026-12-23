# Confere o Object Lock da homologação, sem credencial: bruta e mês fechado travados em GOVERNANCE,
# com versionamento e retenção curta de 7 dias; entrada, mapa e rejeitados sem trava. O conteúdo do
# módulo bucket-travado já é provado em prod e nos testes do módulo: aqui só a ligação desta raiz.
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
}

run "bruta_e_mes_fechado_travados_em_governanca" {
  command = plan

  assert {
    condition     = module.bucket_bruta.object_lock == true && module.bucket_mes_fechado.object_lock == true
    error_message = "A bruta e o mês fechado da homologação precisam de Object Lock."
  }

  assert {
    condition     = module.bucket_bruta.modo_retencao == "GOVERNANCE" && module.bucket_mes_fechado.modo_retencao == "GOVERNANCE"
    error_message = "A trava da homologação é em GOVERNANCE, o modo de prod."
  }

  assert {
    condition     = module.bucket_bruta.versionamento == "Enabled" && module.bucket_mes_fechado.versionamento == "Enabled"
    error_message = "O Object Lock exige o versionamento ligado."
  }
}

# A bruta tem retenção padrão de 7 dias, e não de 5 anos, para o teste real não prender o bucket.
# O mês fechado não tem padrão (ADR 0011): o pipeline trava cada objeto por RETENCAO_DIAS.
run "retencao_curta_em_dias" {
  command = plan

  assert {
    condition     = module.bucket_bruta.retencao_padrao_dias == 7 && module.bucket_bruta.retencao_padrao_anos == null
    error_message = "A bruta da homologação retém 7 dias, sem retenção em anos."
  }

  assert {
    condition     = module.bucket_mes_fechado.retencao_padrao_dias == null && module.bucket_mes_fechado.retencao_padrao_anos == null
    error_message = "O mês fechado da homologação não tem retenção padrão."
  }
}

run "entrada_mapa_e_rejeitados_sem_object_lock" {
  command = plan

  assert {
    condition     = module.bucket_entrada.object_lock == false && module.bucket_mapa.object_lock == false && module.bucket_rejeitados.object_lock == false
    error_message = "Entrada, mapa e rejeitados da homologação não podem ter Object Lock."
  }
}

# A homologação tem VPC própria, pelo mesmo módulo de prod, em faixa que não sobrepõe a dela (10.0.0.0/16).
# Os recursos da rede são provados no teste do módulo: aqui só o que esta raiz passa a ele.
run "vpc_propria_da_homologacao" {
  command = plan

  assert {
    condition     = module.rede.cidr_vpc == "10.1.0.0/16"
    error_message = "A VPC da homologação é a 10.1.0.0/16, e não a de prod."
  }
}

# Padrão (NAT desligado): sem NAT, e portanto sem rota de saída.
run "nat_desligado_por_padrao" {
  command = plan

  assert {
    condition     = module.rede.nat_gateway_id == null
    error_message = "Sem nat_homologacao_ligado, a homologação não tem NAT."
  }
}

# NAT ligado: o NAT é o da própria homologação, criado pelo módulo rede.
run "nat_ligado_cria_o_nat_da_homologacao" {
  command = apply

  variables {
    nat_homologacao_ligado = true
  }

  assert {
    condition     = module.rede.nat_gateway_id != null
    error_message = "Com nat_homologacao_ligado, a homologação tem o NAT dela."
  }
}

# Leitura do Snowflake (ti-32): um usuário IAM com chave de acesso, que lê só as pastas dlt/ e source1/ da bruta e dos
# rejeitados, e só lê (sem escrita nem exclusão).
run "usuario_de_leitura_do_snowflake_le_so_as_pastas_dos_datasets" {
  command = apply

  assert {
    condition     = join(",", module.leitura_snowflake.pastas_lidas) == "dlt/,source1/"
    error_message = "O Snowflake lê só as pastas dlt/ e source1/ de cada bucket."
  }

  assert {
    condition = toset(module.leitura_snowflake.buckets_lidos) == toset([
      "${module.bucket_bruta.arn}/dlt/*",
      "${module.bucket_bruta.arn}/source1/*",
      "${module.bucket_rejeitados.arn}/dlt/*",
      "${module.bucket_rejeitados.arn}/source1/*",
    ])
    error_message = "O Snowflake lê só dlt/ e source1/ da bruta e dos rejeitados, e mais nada."
  }

  assert {
    condition     = join(",", module.leitura_snowflake.prefixos_listados) == "dlt/*,source1/*"
    error_message = "A listagem do Snowflake fica nos prefixos dlt/ e source1/."
  }

  assert {
    condition     = toset(module.leitura_snowflake.acoes_s3) == toset(["s3:GetBucketLocation", "s3:GetObject", "s3:GetObjectVersion", "s3:ListBucket"])
    error_message = "O usuário de leitura recebe só ações de leitura, sem Put nem Delete."
  }
}

run "usuario_de_escrita_do_snowflake_so_grava_e_apaga_marca" {
  command = apply

  assert {
    condition     = toset(module.escrita_snowflake.acoes_s3) == toset(["s3:DeleteObject", "s3:GetBucketLocation", "s3:ListBucket", "s3:PutObject"])
    error_message = "O Snowflake recebe só PutObject, DeleteObject e a localização do bucket, sem DeleteObjectVersion nem leitura."
  }

  assert {
    condition     = length(module.escrita_snowflake.recursos_negados) == 1 && endswith(module.escrita_snowflake.recursos_negados[0], "/metadados/*")
    error_message = "O Snowflake não grava nem apaga em metadados/: uma versão nova esconderia o metadados.json travado."
  }
}

# A raiz do Snowflake lê as duas chaves deste estado: o output tem de existir, sensível, com as duas funções.
run "chaves_do_snowflake_saem_do_estado" {
  command = apply

  assert {
    condition     = nonsensitive(toset(keys(output.chaves_snowflake))) == toset(["escrita", "leitura"])
    error_message = "A raiz do Snowflake precisa das chaves de leitura e de escrita."
  }
}

# O agente de IA só lê: o conjunto de ações é o fechado do módulo, e a chave sai sensível pelo output.
run "agente_de_ia_so_le_e_a_chave_sai_do_estado" {
  command = apply

  assert {
    condition     = alltrue([for a in module.leitura_ia.acoes_permitidas : can(regex("^[a-z0-9]+:(Describe|List|Get|Filter)", a))])
    error_message = "O agente de IA recebe só ação de leitura."
  }

  assert {
    condition = [for s in jsondecode(module.leitura_ia.politica).Statement : s if s.Sid == "LeituraDeObjetosDlt"][0].Resource == [
      "${module.bucket_bruta.arn}/dlt/*",
      "${module.bucket_rejeitados.arn}/dlt/*",
    ]
    error_message = "O agente lê só a pasta dlt/ da bruta e dos rejeitados."
  }

  assert {
    condition = [for s in jsondecode(module.leitura_ia.politica).Statement : s if s.Sid == "LeituraDeObjetosInteiros"][0].Resource == [
      "${module.bucket_mes_fechado.arn}/*",
      "${module.bucket_entrada.arn}/*",
      "${module.bucket_mapa.arn}/*",
    ]
    error_message = "O agente lê por inteiro o mês fechado, a entrada e o mapa, e mais nenhum bucket."
  }

  assert {
    condition = [for s in jsondecode(module.leitura_ia.politica).Statement : s if s.Sid == "NegaTudoNosBucketsNegados"][0].Resource == [
      "arn:aws:s3:::zelo-tfstate-123456789012",
      "arn:aws:s3:::zelo-tfstate-123456789012/*",
    ]
    error_message = "O Deny s3:* vale no bucket do estado da conta, e nos objetos dele."
  }

  assert {
    condition = [for s in jsondecode(module.leitura_ia.politica).Statement : s if s.Sid == "LeituraDeLogs"][0].Resource == [
      "arn:aws:logs:us-east-2:123456789012:log-group:homologacao-airflow:*",
      "arn:aws:logs:us-east-2:123456789012:log-group:homologacao-tarefas:*",
    ]
    error_message = "O agente lê eventos só dos grupos de log de homologação."
  }

  assert {
    condition     = contains(module.leitura_ia.acoes_negadas, "secretsmanager:GetSecretValue") && contains(module.leitura_ia.acoes_negadas, "ecs:ExecuteCommand")
    error_message = "O agente de IA tem Deny em GetSecretValue e em ecs:ExecuteCommand."
  }

  assert {
    condition     = nonsensitive(toset(keys(output.chave_ia))) == toset(["id", "segredo"])
    error_message = "O output chave_ia traz o id e o segredo da chave do agente."
  }
}

# O agente de IA escreve só na entrada, na bruta e nos rejeitados da homologação. O mapa, o mês fechado e o
# estado ficam negados, a produção também, e a chave sai sensível pelo output.
run "escrita_da_ia_so_nos_tres_buckets_da_homologacao" {
  command = apply

  assert {
    condition = [for s in jsondecode(module.escrita_ia.politica).Statement : s if s.Sid == "EscritaEmObjetos"][0].Resource == [
      "arn:aws:s3:::${module.bucket_entrada.bucket}/*",
      "arn:aws:s3:::${module.bucket_bruta.bucket}/*",
      "arn:aws:s3:::${module.bucket_rejeitados.bucket}/*",
    ]
    error_message = "A IA escreve e apaga só na entrada, na bruta e nos rejeitados."
  }

  assert {
    condition = [for s in jsondecode(module.escrita_ia.politica).Statement : s if s.Sid == "ListaDosBucketsDeEscrita"][0].Resource == [
      "arn:aws:s3:::${module.bucket_entrada.bucket}",
      "arn:aws:s3:::${module.bucket_bruta.bucket}",
      "arn:aws:s3:::${module.bucket_rejeitados.bucket}",
    ]
    error_message = "A IA lista só a entrada, a bruta e os rejeitados."
  }

  assert {
    condition = [for s in jsondecode(module.escrita_ia.politica).Statement : s if s.Sid == "NegaTudoNosBucketsNegados"][0].Resource == [
      "arn:aws:s3:::${module.bucket_mapa.bucket}",
      "arn:aws:s3:::${module.bucket_mapa.bucket}/*",
      "arn:aws:s3:::${module.bucket_mes_fechado.bucket}",
      "arn:aws:s3:::${module.bucket_mes_fechado.bucket}/*",
      "arn:aws:s3:::zelo-tfstate-123456789012",
      "arn:aws:s3:::zelo-tfstate-123456789012/*",
      "arn:aws:s3:::zelo-prod-*",
      "arn:aws:s3:::zelo-prod-*/*",
    ]
    error_message = "O Deny s3:* vale no mapa, no mês fechado, no estado da conta e em tudo o que começa por zelo-prod-."
  }

  assert {
    condition     = length([for s in jsondecode(module.escrita_ia.politica).Statement : s if s.Effect == "Allow" && anytrue([for r in flatten([s.Resource]) : can(regex("mapa|mes-fechado|tfstate|zelo-prod", r))])]) == 0
    error_message = "Nenhum Allow da escrita alcança mapa, mês fechado, estado nem produção."
  }
}

run "escrita_da_ia_nega_versao_retencao_segredo_iam_ecs_e_rds" {
  command = apply

  assert {
    condition = length(setsubtract(
      toset(["s3:DeleteObjectVersion", "s3:BypassGovernanceRetention", "s3:PutObjectRetention", "s3:PutObjectLegalHold", "s3:PutBucket*", "s3:DeleteBucket*", "secretsmanager:*", "iam:*", "ecs:*", "rds:*"]),
      toset(module.escrita_ia.acoes_negadas),
    )) == 0
    error_message = "A escrita da IA nega apagar versão, contornar a retenção, mexer em bucket, segredos, IAM, ECS e RDS."
  }

  assert {
    condition     = alltrue([for a in module.escrita_ia.acoes_permitidas : startswith(a, "s3:") && !can(regex("[*?]", a))])
    error_message = "A escrita da IA permite só ações S3 explícitas."
  }
}

run "chave_da_escrita_da_ia_sai_do_estado" {
  command = apply

  assert {
    condition     = issensitive(output.chave_ia_escrita)
    error_message = "O output chave_ia_escrita é sensível."
  }

  assert {
    condition     = nonsensitive(toset(keys(output.chave_ia_escrita))) == toset(["id", "segredo"])
    error_message = "O output chave_ia_escrita traz o id e o segredo da chave de escrita."
  }
}

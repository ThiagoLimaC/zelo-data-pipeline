# Confere a ligação do Object Lock em produção, sem credencial: bruta e mês
# fechado travados, entrada não. A saída object_lock vem do módulo de bucket.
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

run "object_lock_por_bucket" {
  command = plan

  assert {
    condition     = module.bucket_bruta.object_lock == true
    error_message = "O bucket da bruta precisa de Object Lock."
  }

  assert {
    condition     = module.bucket_mes_fechado.object_lock == true
    error_message = "O bucket do mês fechado precisa de Object Lock."
  }

  assert {
    condition     = module.bucket_entrada.object_lock == false
    error_message = "O bucket de entrada não pode ter Object Lock."
  }
}

# O mapa se elimina reescrevendo o arquivo, e os rejeitados expiram em 60 dias:
# nenhum dos dois pode ter Object Lock.
run "mapa_e_rejeitados_sem_object_lock" {
  command = plan

  assert {
    condition     = module.bucket_mapa.object_lock == false && module.bucket_rejeitados.object_lock == false
    error_message = "Os buckets do mapa e de rejeitados não podem ter Object Lock."
  }

  assert {
    condition     = contains(keys(module.segredos.arns), "hmac-chave")
    error_message = "O segredo hmac-chave existe mesmo com o Airflow desligado."
  }

  assert {
    condition     = length(module.extracao) == 0
    error_message = "A tarefa de extração depende do ECR do Airflow e nasce desligada."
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

# Mês fechado (ADR 0011): Object Lock sem retenção padrão, para um unload falho não ficar preso por 5
# anos; a bruta segue com 5 anos. O pipeline trava cada objeto depois de conferir a contagem.
run "mes_fechado_sem_retencao_padrao" {
  command = plan

  assert {
    condition     = module.bucket_mes_fechado.retencao_padrao_anos == null
    error_message = "O bucket do mês fechado não tem retenção padrão."
  }

  assert {
    condition     = module.bucket_bruta.retencao_padrao_anos == 5
    error_message = "A bruta mantém a retenção padrão de 5 anos."
  }
}

# Escrita do Snowflake no mês fechado: o usuário IAM só recebe PutObject e DeleteObject (e a listagem).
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
      "arn:aws:logs:us-east-2:123456789012:log-group:prod-airflow:*",
      "arn:aws:logs:us-east-2:123456789012:log-group:prod-tarefas:*",
    ]
    error_message = "O agente lê eventos só dos grupos de log de prod."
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

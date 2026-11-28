# Confere a ligação do Object Lock em produção, sem credencial: bruta e mês
# fechado travados, entrada não. A saída object_lock vem do módulo de bucket.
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

# Leitura do Snowflake (ti-32): um usuário IAM com chave de acesso, que lê só a pasta dlt/ da bruta e dos
# rejeitados, e só lê (sem escrita nem exclusão).
run "usuario_de_leitura_do_snowflake_le_so_a_pasta_dlt" {
  command = apply

  assert {
    condition     = module.leitura_snowflake.pasta_lida == "dlt/"
    error_message = "O Snowflake lê só a pasta dlt/ de cada bucket."
  }

  assert {
    condition     = length(module.leitura_snowflake.buckets_lidos) == 2
    error_message = "O Snowflake lê a bruta e os rejeitados, e mais nenhum bucket."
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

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

# Leitura do Snowflake (ti-32): sem a integração, o papel não nasce, mas o ARN já existe por nome.
run "papel_de_leitura_do_snowflake_espera_a_integracao" {
  command = plan

  assert {
    condition     = module.leitura_snowflake.papel_criado == false
    error_message = "Sem o usuário IAM e o ID externo da integração, o papel de leitura não deve ser criado."
  }

  assert {
    condition     = module.leitura_snowflake.papel_arn == "arn:aws:iam::123456789012:role/zelo-prod-snowflake-leitura"
    error_message = "O ARN do papel sai do nome fixo, para o Snowflake montá-lo antes de o papel existir."
  }
}

run "papel_de_leitura_do_snowflake_le_so_a_pasta_dlt" {
  command = plan

  variables {
    snowflake_usuario_iam_arn = "arn:aws:iam::210987654321:user/usuario-de-teste"
    snowflake_id_externo      = "id-externo-de-teste"
  }

  assert {
    condition     = module.leitura_snowflake.papel_criado == true
    error_message = "Com a integração devolvida, o papel de leitura deve ser criado."
  }

  assert {
    condition     = module.leitura_snowflake.pasta_lida == "dlt/"
    error_message = "O Snowflake lê só a pasta dlt/ de cada bucket."
  }

  assert {
    condition     = length(module.leitura_snowflake.buckets_lidos) == 2
    error_message = "O Snowflake lê a bruta e os rejeitados, e mais nenhum bucket."
  }
}

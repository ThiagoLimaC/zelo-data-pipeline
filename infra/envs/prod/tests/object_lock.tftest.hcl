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

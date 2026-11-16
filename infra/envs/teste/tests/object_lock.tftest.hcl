# Confere a ligação do Object Lock no teste, sem credencial: nenhum bucket
# travado. A VPC e o NAT da produção entram por override_data.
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

override_data {
  target = data.aws_vpc.prod
  values = {
    id = "vpc-0123456789abcdef0"
  }
}

override_data {
  target = data.aws_nat_gateway.prod
  values = {
    id = "nat-0123456789abcdef0"
  }
}

run "nenhum_bucket_travado" {
  command = plan

  assert {
    condition     = module.bucket_entrada.object_lock == false
    error_message = "O bucket de entrada do teste não pode ter Object Lock."
  }

  assert {
    condition     = module.bucket_bruta.object_lock == false
    error_message = "O bucket da bruta do teste não pode ter Object Lock."
  }

  assert {
    condition     = module.bucket_mes_fechado.object_lock == false
    error_message = "O bucket do mês fechado do teste não pode ter Object Lock."
  }
}

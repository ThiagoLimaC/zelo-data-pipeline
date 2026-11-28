# Confere os segredos da homologação, sem credencial: só o par de chaves do dbt (a homologação
# não tem Airflow). Só o nome nasce no código, sem versão nem valor.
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
  target = data.aws_nat_gateway.prod[0]
  values = {
    id = "nat-0123456789abcdef0"
  }
}

run "so_a_chave_do_dbt" {
  command = plan

  assert {
    condition     = keys(module.segredos.arns) == ["dbt-chave"]
    error_message = "A homologação tem só o segredo dbt-chave."
  }
}

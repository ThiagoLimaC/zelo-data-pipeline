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
  target = data.aws_nat_gateway.prod[0]
  values = {
    id = "nat-0123456789abcdef0"
  }
}

# Padrão (NAT desligado): a busca do NAT some e a validação do módulo rede passa.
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

# NAT ligado: a busca acha o NAT da produção e o módulo rede recebe o id dele.
run "nat_ligado_com_o_id_do_nat_da_producao" {
  command = plan

  variables {
    nat_ligado = true
  }

  assert {
    condition     = module.rede.nat_gateway_id == "nat-0123456789abcdef0"
    error_message = "Com nat_ligado, o módulo rede deve usar o NAT da produção."
  }

  assert {
    condition     = module.bucket_bruta.object_lock == false
    error_message = "Ligar o NAT não pode mudar o Object Lock dos buckets."
  }
}

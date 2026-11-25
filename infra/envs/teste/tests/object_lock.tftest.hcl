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

# Leitura do Snowflake (ti-32): sem a integração, o papel não nasce, mas o ARN já existe por nome.
run "papel_de_leitura_do_snowflake_espera_a_integracao" {
  command = plan

  assert {
    condition     = module.leitura_snowflake.papel_criado == false
    error_message = "Sem o usuário IAM e o ID externo da integração, o papel de leitura não deve ser criado."
  }

  assert {
    condition     = module.leitura_snowflake.papel_arn == "arn:aws:iam::123456789012:role/zelo-teste-snowflake-leitura"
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

# Confere a ligação do Object Lock na homologação, sem credencial: nenhum bucket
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
    error_message = "O bucket de entrada da homologação não pode ter Object Lock."
  }

  assert {
    condition     = module.bucket_bruta.object_lock == false
    error_message = "O bucket da bruta da homologação não pode ter Object Lock."
  }

  assert {
    condition     = module.bucket_mes_fechado.object_lock == false
    error_message = "O bucket do mês fechado da homologação não pode ter Object Lock."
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

# Confere o Object Lock da homologação, sem credencial: bruta e mês fechado travados em GOVERNANCE,
# com versionamento e retenção curta de 7 dias; entrada, mapa e rejeitados sem trava. O conteúdo do
# módulo bucket-travado já é provado em prod e nos testes do módulo: aqui só a ligação desta raiz.
# A VPC e o NAT da produção entram por override_data.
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

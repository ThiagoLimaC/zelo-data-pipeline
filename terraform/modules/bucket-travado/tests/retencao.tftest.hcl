# Confere a retenção padrão do bucket travado, sem credencial: em anos (o padrão de prod),
# em dias (homologação) e a exclusão mútua entre as duas.
# Fonte: https://developer.hashicorp.com/terraform/language/tests/mocking

mock_provider "aws" {}

variables {
  bucket = "zelo-teste-travado"
}

run "padrao_e_cinco_anos" {
  command = plan

  assert {
    condition     = output.retencao_padrao_anos == 5
    error_message = "Sem variável, a retenção padrão são os 5 anos do ADR 0016."
  }

  assert {
    condition     = output.retencao_padrao_dias == null
    error_message = "Sem variável, não há retenção padrão em dias."
  }

  assert {
    condition     = output.modo_retencao == "GOVERNANCE" && output.versionamento == "Enabled"
    error_message = "O bucket é GOVERNANCE e versionado."
  }

  assert {
    condition     = one(aws_s3_bucket_object_lock_configuration.this.rule).default_retention[0].years == 5
    error_message = "A regra padrão trava por 5 anos."
  }
}

run "retencao_em_dias" {
  command = plan

  variables {
    retencao_padrao_anos = null
    retencao_padrao_dias = 7
  }

  assert {
    condition     = one(aws_s3_bucket_object_lock_configuration.this.rule).default_retention[0].days == 7
    error_message = "A regra padrão trava por 7 dias."
  }

  assert {
    condition     = output.retencao_padrao_dias == 7 && output.retencao_padrao_anos == null
    error_message = "As saídas refletem a retenção em dias."
  }
}

run "sem_retencao_padrao" {
  command = plan

  variables {
    retencao_padrao_anos = null
  }

  assert {
    condition     = length(aws_s3_bucket_object_lock_configuration.this.rule) == 0
    error_message = "Sem anos nem dias, não há regra padrão: a retenção é por objeto (ADR 0011)."
  }
}

run "anos_e_dias_juntos_sao_recusados" {
  command = plan

  variables {
    retencao_padrao_dias = 7
  }

  expect_failures = [var.retencao_padrao_dias]
}

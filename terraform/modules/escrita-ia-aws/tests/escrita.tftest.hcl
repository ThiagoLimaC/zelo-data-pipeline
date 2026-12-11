# Confere, sem credencial, o que o usuário de escrita do agente de IA pode e não pode fazer: as ações
# permitidas são um conjunto fechado escrito aqui, os Denies obrigatórios existem, a produção, o mapa, o
# mês fechado e o estado ficam fora, e o módulo recusa o que não é homologação. Os valores esperados vêm da
# decisão de acesso (security design, seção 8.1), não da execução do módulo.
# Fonte: https://developer.hashicorp.com/terraform/language/tests/mocking

mock_provider "aws" {
  # O provedor falso gera um ARN inválido, e o anexo da política o valida.
  mock_resource "aws_iam_policy" {
    defaults = {
      arn = "arn:aws:iam::123456789012:policy/mock"
    }
  }
}

variables {
  nome = "homologacao"
  buckets_escrita_arn = [
    "arn:aws:s3:::zelo-homologacao-entrada-1",
    "arn:aws:s3:::zelo-homologacao-bruta-1",
    "arn:aws:s3:::zelo-homologacao-rejeitados-1",
  ]
  buckets_negados_arn = [
    "arn:aws:s3:::zelo-homologacao-mapa-1",
    "arn:aws:s3:::zelo-homologacao-mes-fechado-1",
    "arn:aws:s3:::zelo-tfstate-1",
  ]
}

run "usuario_e_politica_levam_o_nome_da_homologacao" {
  command = plan

  assert {
    condition     = aws_iam_user.this.name == "zelo-homologacao-ia-escrita"
    error_message = "O usuário se chama zelo-homologacao-ia-escrita."
  }

  assert {
    condition     = aws_iam_user_policy_attachment.escrita.user == "zelo-homologacao-ia-escrita"
    error_message = "A política é anexada ao usuário de escrita, e a ele só."
  }
}

run "todo_allow_pertence_ao_conjunto_fechado" {
  command = plan

  assert {
    condition = length(setsubtract(
      toset(flatten([for s in jsondecode(aws_iam_policy.escrita.policy).Statement : s.Action if s.Effect == "Allow"])),
      toset([
        "s3:AbortMultipartUpload",
        "s3:DeleteObject",
        "s3:GetBucketLocation",
        "s3:GetObject",
        "s3:GetObjectVersion",
        "s3:ListBucket",
        "s3:ListBucketMultipartUploads",
        "s3:ListBucketVersions",
        "s3:PutObject",
      ]),
    )) == 0
    error_message = "A política permite uma ação fora do conjunto fechado de escrita no S3."
  }

  assert {
    condition     = length(output.acoes_permitidas) == 9
    error_message = "A política permite exatamente as 9 ações do conjunto fechado, nem uma a menos."
  }
}

# Regra independente do conjunto fechado: nenhum Allow tem curinga, serviço fora do S3 nem a ação que
# mexe em versão, retenção, configuração de bucket, segredo ou identidade.
run "nenhum_allow_tem_curinga_nem_acao_proibida" {
  command = plan

  assert {
    condition = alltrue([
      for a in flatten([for s in jsondecode(aws_iam_policy.escrita.policy).Statement : s.Action if s.Effect == "Allow"]) :
      startswith(a, "s3:") && !can(regex("[*?]", a))
    ])
    error_message = "Há Allow com curinga ou de serviço que não é o S3."
  }

  assert {
    condition = length([
      for a in flatten([for s in jsondecode(aws_iam_policy.escrita.policy).Statement : s.Action if s.Effect == "Allow"]) : a
      if can(regex("DeleteObjectVersion|BypassGovernanceRetention|Retention|LegalHold|PutBucket|DeleteBucket|Lifecycle|ObjectLock|Policy|Acl", a))
    ]) == 0
    error_message = "Há Allow que apaga versão, contorna a retenção ou altera configuração de bucket."
  }
}

run "denies_obrigatorios_presentes" {
  command = plan

  assert {
    condition = length(setsubtract(
      toset([
        "s3:DeleteObjectVersion", "s3:BypassGovernanceRetention", "s3:PutObjectRetention", "s3:PutObjectLegalHold",
        "s3:PutBucket*", "s3:DeleteBucket*", "secretsmanager:*", "iam:*", "ecs:*", "rds:*", "s3:*",
      ]),
      toset(output.acoes_negadas),
    )) == 0
    error_message = "Falta um Deny obrigatório: versão e retenção, configuração de bucket, segredos, IAM, ECS, RDS ou o S3 nos buckets negados."
  }

  assert {
    condition     = alltrue([for s in jsondecode(aws_iam_policy.escrita.policy).Statement : s.Resource == "*" if s.Effect == "Deny" && s.Sid != "NegaTudoNosBucketsNegados"])
    error_message = "Os Denies de versão, configuração, segredos, IAM, ECS e RDS valem em qualquer recurso."
  }
}

run "allow_de_s3_so_nos_tres_buckets_de_escrita" {
  command = plan

  assert {
    condition = [for s in jsondecode(aws_iam_policy.escrita.policy).Statement : s if s.Sid == "EscritaEmObjetos"][0].Resource == [
      "arn:aws:s3:::zelo-homologacao-entrada-1/*",
      "arn:aws:s3:::zelo-homologacao-bruta-1/*",
      "arn:aws:s3:::zelo-homologacao-rejeitados-1/*",
    ]
    error_message = "A escrita em objetos vale só na entrada, na bruta e nos rejeitados."
  }

  assert {
    condition = [for s in jsondecode(aws_iam_policy.escrita.policy).Statement : s if s.Sid == "ListaDosBucketsDeEscrita"][0].Resource == [
      "arn:aws:s3:::zelo-homologacao-entrada-1",
      "arn:aws:s3:::zelo-homologacao-bruta-1",
      "arn:aws:s3:::zelo-homologacao-rejeitados-1",
    ]
    error_message = "A listagem vale só nos três buckets de escrita."
  }

  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_policy.escrita.policy).Statement :
      !anytrue([for r in flatten([s.Resource]) : r == "*"])
      if s.Effect == "Allow"
    ])
    error_message = "Todo Allow tem ARN explícito, nunca Resource \"*\"."
  }
}

run "negados_incluem_mapa_mes_fechado_estado_e_producao" {
  command = plan

  assert {
    condition = [for s in jsondecode(aws_iam_policy.escrita.policy).Statement : s if s.Sid == "NegaTudoNosBucketsNegados"][0].Resource == [
      "arn:aws:s3:::zelo-homologacao-mapa-1",
      "arn:aws:s3:::zelo-homologacao-mapa-1/*",
      "arn:aws:s3:::zelo-homologacao-mes-fechado-1",
      "arn:aws:s3:::zelo-homologacao-mes-fechado-1/*",
      "arn:aws:s3:::zelo-tfstate-1",
      "arn:aws:s3:::zelo-tfstate-1/*",
      "arn:aws:s3:::zelo-prod-*",
      "arn:aws:s3:::zelo-prod-*/*",
    ]
    error_message = "O Deny s3:* cobre mapa, mês fechado, estado e tudo o que começa por zelo-prod-, no bucket e nos objetos."
  }

  assert {
    condition = length([
      for s in jsondecode(aws_iam_policy.escrita.policy).Statement : s
      if s.Effect == "Allow" && anytrue([for r in flatten([s.Resource]) : can(regex("zelo-tfstate|zelo-prod|mapa|mes-fechado", r))])
    ]) == 0
    error_message = "Nenhum Allow pode alcançar estado, produção, mapa nem mês fechado."
  }
}

run "producao_fica_negada_mesmo_com_lista_negada_minima" {
  command = plan

  variables {
    buckets_negados_arn = ["arn:aws:s3:::zelo-tfstate-1"]
  }

  assert {
    condition = contains(
      [for s in jsondecode(aws_iam_policy.escrita.policy).Statement : s if s.Sid == "NegaTudoNosBucketsNegados"][0].Resource,
      "arn:aws:s3:::zelo-prod-*/*",
    )
    error_message = "O Deny da produção é fixo no módulo e não depende da lista do chamador."
  }
}

run "chave_sai_sensivel_com_id_e_segredo" {
  command = apply

  assert {
    condition     = issensitive(output.chave)
    error_message = "O output chave é sensível."
  }

  assert {
    condition     = nonsensitive(toset(keys(output.chave))) == toset(["id", "segredo"])
    error_message = "O output chave traz o id e o segredo da chave do agente."
  }
}

run "ambiente_que_nao_e_homologacao_e_recusado" {
  command = plan

  variables {
    nome = "prod"
  }

  expect_failures = [var.nome]
}

run "bucket_de_producao_na_escrita_e_recusado" {
  command = plan

  variables {
    buckets_escrita_arn = ["arn:aws:s3:::zelo-prod-entrada-1"]
  }

  expect_failures = [var.buckets_escrita_arn]
}

run "bucket_com_curinga_ou_caminho_na_escrita_e_recusado" {
  command = plan

  variables {
    buckets_escrita_arn = ["arn:aws:s3:::zelo-homologacao-*"]
  }

  expect_failures = [var.buckets_escrita_arn]
}

run "bucket_de_homologacao_com_caminho_e_recusado" {
  command = plan

  variables {
    buckets_escrita_arn = ["arn:aws:s3:::zelo-homologacao-entrada-1/dlt"]
  }

  expect_failures = [var.buckets_escrita_arn]
}

run "bucket_com_ponto_de_interrogacao_na_escrita_e_recusado" {
  command = plan

  variables {
    buckets_escrita_arn = ["arn:aws:s3:::zelo-homologacao-entrada-?"]
  }

  expect_failures = [var.buckets_escrita_arn]
}

run "mapa_na_escrita_e_recusado" {
  command = plan

  variables {
    buckets_escrita_arn = ["arn:aws:s3:::zelo-homologacao-entrada-1", "arn:aws:s3:::zelo-homologacao-mapa-1"]
  }

  expect_failures = [var.buckets_escrita_arn]
}

run "mes_fechado_na_escrita_e_recusado" {
  command = plan

  variables {
    buckets_escrita_arn = ["arn:aws:s3:::zelo-homologacao-mes-fechado-1"]
  }

  expect_failures = [var.buckets_escrita_arn]
}

run "bucket_fora_do_prefixo_e_recusado" {
  command = plan

  variables {
    buckets_escrita_arn = ["arn:aws:s3:::zelo-tfstate-1"]
  }

  expect_failures = [var.buckets_escrita_arn]
}

run "buckets_de_escrita_vazios_sao_recusados" {
  command = plan

  variables {
    buckets_escrita_arn = []
  }

  expect_failures = [var.buckets_escrita_arn]
}

run "buckets_negados_vazios_sao_recusados" {
  command = plan

  variables {
    buckets_negados_arn = []
  }

  expect_failures = [var.buckets_negados_arn]
}

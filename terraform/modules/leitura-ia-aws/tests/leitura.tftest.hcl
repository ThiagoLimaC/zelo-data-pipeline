# Confere, sem credencial, o que o usuário do agente de IA pode e não pode fazer: as ações permitidas
# são um conjunto fechado escrito aqui, nenhuma tem verbo de escrita (regex independente da lista do
# módulo), os Denies obrigatórios existem e o bucket do estado fica fora. Os valores esperados vêm da
# decisão de acesso (security design, seção 8.1), não da execução do módulo.
# Fonte: https://developer.hashicorp.com/terraform/language/tests/mocking

mock_provider "aws" {}

variables {
  nome                 = "prod"
  buckets_dlt_arn      = ["arn:aws:s3:::zelo-prod-bruta-1", "arn:aws:s3:::zelo-prod-rejeitados-1"]
  buckets_inteiros_arn = ["arn:aws:s3:::zelo-prod-mes-fechado-1", "arn:aws:s3:::zelo-prod-entrada-1", "arn:aws:s3:::zelo-prod-mapa-1"]
  buckets_negados_arn  = ["arn:aws:s3:::zelo-tfstate-1"]
  grupos_de_log_arn = [
    "arn:aws:logs:us-east-2:1:log-group:prod-airflow",
    "arn:aws:logs:us-east-2:1:log-group:prod-tarefas",
  ]
}

run "usuario_tem_o_nome_do_ambiente" {
  command = plan

  assert {
    condition     = aws_iam_user.this.name == "zelo-prod-ia-leitura"
    error_message = "O usuário se chama zelo-<ambiente>-ia-leitura."
  }
}

run "politica_cabe_no_limite_da_gerenciada" {
  command = plan

  assert {
    condition     = length(replace(aws_iam_policy.leitura.policy, " ", "")) <= 6144
    error_message = "A política passa do limite de 6144 caracteres da política gerenciada."
  }

  assert {
    condition     = aws_iam_user_policy_attachment.leitura.user == "zelo-prod-ia-leitura"
    error_message = "A política é anexada ao usuário do agente."
  }
}

run "todo_allow_pertence_ao_conjunto_fechado" {
  command = plan

  assert {
    condition = length(setsubtract(
      toset(flatten([for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s.Action if s.Effect == "Allow"])),
      toset([
        "cloudwatch:DescribeAlarms",
        "cloudwatch:GetMetricData",
        "cloudwatch:GetMetricStatistics",
        "cloudwatch:ListMetrics",
        "ecr:DescribeImages",
        "ecr:DescribeRepositories",
        "ecr:ListImages",
        "ecs:DescribeClusters",
        "ecs:DescribeServices",
        "ecs:DescribeTaskDefinition",
        "ecs:DescribeTasks",
        "ecs:ListClusters",
        "ecs:ListServices",
        "ecs:ListTaskDefinitionFamilies",
        "ecs:ListTaskDefinitions",
        "ecs:ListTasks",
        "logs:DescribeLogGroups",
        "logs:DescribeLogStreams",
        "logs:FilterLogEvents",
        "logs:GetLogEvents",
        "rds:DescribeDBClusters",
        "rds:DescribeDBInstances",
        "rds:ListTagsForResource",
        "s3:GetBucketLocation",
        "s3:GetObject",
        "s3:GetObjectVersion",
        "s3:ListBucket",
        "secretsmanager:DescribeSecret",
        "secretsmanager:ListSecrets",
      ]),
    )) == 0
    error_message = "A política permite uma ação fora do conjunto fechado de leitura."
  }

  assert {
    condition     = length(output.acoes_permitidas) == 29
    error_message = "A política permite exatamente as 29 ações do conjunto fechado, nem uma a menos."
  }
}

# Regra independente do conjunto fechado: só entra verbo de leitura (lista branca), e uma lista negra
# barra as leituras que entregam credencial ou segredo mesmo começando por Get.
run "todo_allow_comeca_por_verbo_de_leitura" {
  command = plan

  assert {
    condition = alltrue([
      for a in flatten([for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s.Action if s.Effect == "Allow"]) :
      can(regex("^[a-z0-9]+:(Describe|List|Get|Filter)[A-Za-z]*$", a))
    ])
    error_message = "Há Allow que não começa por Describe, List, Get ou Filter, ou que tem curinga."
  }
}

run "nenhum_allow_le_credencial_ou_segredo" {
  command = plan

  assert {
    condition = length([
      for a in flatten([for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s.Action if s.Effect == "Allow"]) : a
      if can(regex("SecretValue|AuthorizationToken|GetParameter|DownloadUrlForLayer|GetFunction|Decrypt|AssumeRole|PassRole|FederationToken|GetSessionToken", a))
    ]) == 0
    error_message = "Há Allow que lê segredo, credencial ou imagem."
  }
}

run "denies_obrigatorios_presentes" {
  command = plan

  assert {
    condition = length(setsubtract(
      toset(["secretsmanager:GetSecretValue", "secretsmanager:BatchGetSecretValue", "ecs:ExecuteCommand", "ecs:RunTask", "ssm:StartSession", "s3:Put*", "s3:Delete*", "s3:Restore*", "s3:PutBucket*"]),
      toset(flatten([for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s.Action if s.Effect == "Deny"])),
    )) == 0
    error_message = "Falta um Deny obrigatório: segredos, execução (ECS e SSM) ou escrita no S3."
  }

  assert {
    condition = anytrue([
      for s in jsondecode(aws_iam_policy.leitura.policy).Statement :
      s.Effect == "Deny" && s.Action == "s3:*"
      && toset(s.Resource) == toset(["arn:aws:s3:::zelo-tfstate-1", "arn:aws:s3:::zelo-tfstate-1/*"])
    ])
    error_message = "O bucket do estado precisa de Deny s3:* no bucket e nos objetos."
  }

  assert {
    condition     = alltrue([for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s.Resource == "*" if s.Effect == "Deny" && s.Sid != "NegaTudoNosBucketsNegados"])
    error_message = "Os Denies de segredos, execução e escrita valem em qualquer recurso."
  }
}

run "bucket_do_estado_fora_dos_allow" {
  command = plan

  assert {
    condition = length([
      for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s
      if s.Effect == "Allow" && anytrue([for r in flatten([s.Resource]) : can(regex("zelo-tfstate", r))])
    ]) == 0
    error_message = "Nenhum Allow pode alcançar o bucket do estado."
  }
}

run "acao_s3_nunca_com_asterisco" {
  command = plan

  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_policy.leitura.policy).Statement :
      !anytrue([for r in flatten([s.Resource]) : r == "*"])
      if s.Effect == "Allow" && anytrue([for a in flatten([s.Action]) : startswith(a, "s3:")])
    ])
    error_message = "Toda ação S3 permitida tem ARN explícito, nunca Resource \"*\"."
  }
}

run "dlt_so_na_pasta_e_listagem_com_prefixo" {
  command = plan

  assert {
    condition = [for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s if s.Sid == "LeituraDeObjetosDlt"][0].Resource == [
      "arn:aws:s3:::zelo-prod-bruta-1/dlt/*",
      "arn:aws:s3:::zelo-prod-rejeitados-1/dlt/*",
    ]
    error_message = "A bruta e os rejeitados são lidos só na pasta dlt/."
  }

  assert {
    condition = [for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s if s.Sid == "ListaDaPastaDlt"][0].Condition == {
      StringLike = { "s3:prefix" = ["dlt/*"] }
    }
    error_message = "A listagem da bruta e dos rejeitados exige o prefixo dlt/."
  }
}

run "leitura_inteira_dos_buckets_informados" {
  command = plan

  assert {
    condition = [for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s if s.Sid == "LeituraDeObjetosInteiros"][0].Resource == [
      "arn:aws:s3:::zelo-prod-mes-fechado-1/*",
      "arn:aws:s3:::zelo-prod-entrada-1/*",
      "arn:aws:s3:::zelo-prod-mapa-1/*",
    ]
    error_message = "Mês fechado, entrada e mapa são lidos por inteiro."
  }
}

run "lista_vazia_desliga_a_leitura_inteira" {
  command = plan

  variables {
    buckets_inteiros_arn = []
  }

  assert {
    condition = length([
      for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s
      if s.Effect == "Allow" && anytrue([for r in flatten([s.Resource]) : endswith(r, "/*") && !endswith(r, "/dlt/*") && !endswith(r, ":*")])
    ]) == 0
    error_message = "Com buckets_inteiros_arn vazia, nenhum Allow lê um bucket por inteiro."
  }

  assert {
    condition     = length([for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s if s.Sid == "LeituraDeObjetosInteiros" || s.Sid == "ListaDeBucketsInteiros"]) == 0
    error_message = "Com buckets_inteiros_arn vazia, os dois blocos da leitura inteira somem."
  }
}

run "logs_so_dos_grupos_informados" {
  command = plan

  assert {
    condition = [for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s if s.Sid == "LeituraDeLogs"][0].Resource == [
      "arn:aws:logs:us-east-2:1:log-group:prod-airflow:*",
      "arn:aws:logs:us-east-2:1:log-group:prod-tarefas:*",
    ]
    error_message = "A leitura de eventos de log vale só nos grupos informados."
  }
}

run "bruta_vazia_e_recusada" {
  command = plan

  variables {
    buckets_dlt_arn = []
  }

  expect_failures = [var.buckets_dlt_arn]
}

run "grupos_de_log_vazios_sao_recusados" {
  command = plan

  variables {
    grupos_de_log_arn = []
  }

  expect_failures = [var.grupos_de_log_arn]
}

run "buckets_negados_vazios_sao_recusados" {
  command = plan

  variables {
    buckets_negados_arn = []
  }

  expect_failures = [var.buckets_negados_arn]
}

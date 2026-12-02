# Confere, sem credencial, o que cada papel da CI pode assumir e alcançar:
# o sub de cada papel, as ações de ECR de um conjunto fechado, os recursos com
# ARN explícito e o isolamento entre homologação e produção. Os valores
# esperados vêm da decisão de acesso (ADR 0016), não da execução do módulo.
# Fonte: https://developer.hashicorp.com/terraform/language/tests/mocking

mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "123456789012"
    }
  }

  mock_data "aws_region" {
    defaults = {
      region = "us-east-2"
    }
  }
}

# O ARN do provedor só existe depois do apply; sem ele a trust policy fica
# desconhecida no plan e o teste não consegue lê-la.
override_resource {
  target          = aws_iam_openid_connect_provider.github
  override_during = plan
  values = {
    arn = "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com"
  }
}

variables {
  sub_prefixo = "repo:dono@1/repositorio@2"
}

run "provedor_aceita_so_a_audiencia_do_sts" {
  command = plan

  assert {
    condition     = toset(aws_iam_openid_connect_provider.github.client_id_list) == toset(["sts.amazonaws.com"])
    error_message = "O provedor OIDC aceita só a audiência sts.amazonaws.com."
  }

  assert {
    condition     = aws_iam_openid_connect_provider.github.url == "https://token.actions.githubusercontent.com"
    error_message = "O provedor OIDC é o do GitHub Actions."
  }
}

run "confianca_da_homologacao_so_na_main" {
  command = plan

  assert {
    condition     = length(jsondecode(aws_iam_role.homologacao.assume_role_policy).Statement) == 1
    error_message = "A trust policy de homologação tem exatamente uma declaração."
  }

  assert {
    condition = (
      jsondecode(aws_iam_role.homologacao.assume_role_policy).Statement[0].Effect == "Allow"
      && jsondecode(aws_iam_role.homologacao.assume_role_policy).Statement[0].Action == "sts:AssumeRoleWithWebIdentity"
      && jsondecode(aws_iam_role.homologacao.assume_role_policy).Statement[0].Principal.Federated == "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com"
    )
    error_message = "A homologação concede sts:AssumeRoleWithWebIdentity só ao provedor OIDC do GitHub."
  }

  assert {
    condition = jsondecode(aws_iam_role.homologacao.assume_role_policy).Statement[0].Condition == {
      StringEquals = {
        "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
        "token.actions.githubusercontent.com:sub" = "repo:dono@1/repositorio@2:ref:refs/heads/main"
      }
    }
    error_message = "A homologação exige aud sts.amazonaws.com e sub do prefixo com ref:refs/heads/main, em StringEquals, e nenhuma outra condição."
  }

  assert {
    condition     = aws_iam_role.homologacao.max_session_duration == 3600
    error_message = "A sessão do papel de homologação dura 3600 s."
  }
}

run "confianca_da_producao_so_na_tag" {
  command = plan

  assert {
    condition     = length(jsondecode(aws_iam_role.producao.assume_role_policy).Statement) == 1
    error_message = "A trust policy de produção tem exatamente uma declaração."
  }

  assert {
    condition = (
      jsondecode(aws_iam_role.producao.assume_role_policy).Statement[0].Effect == "Allow"
      && jsondecode(aws_iam_role.producao.assume_role_policy).Statement[0].Action == "sts:AssumeRoleWithWebIdentity"
      && jsondecode(aws_iam_role.producao.assume_role_policy).Statement[0].Principal.Federated == "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com"
    )
    error_message = "A produção concede sts:AssumeRoleWithWebIdentity só ao provedor OIDC do GitHub."
  }

  assert {
    condition = jsondecode(aws_iam_role.producao.assume_role_policy).Statement[0].Condition == {
      StringEquals = {
        "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
      }
      StringLike = {
        "token.actions.githubusercontent.com:sub" = "repo:dono@1/repositorio@2:ref:refs/tags/producao-*"
      }
    }
    error_message = "A produção exige aud em StringEquals e sub do prefixo com ref:refs/tags/producao-* em StringLike (curinga), e nenhuma outra condição."
  }

  assert {
    condition     = aws_iam_role.producao.max_session_duration == 3600
    error_message = "A sessão do papel de produção dura 3600 s."
  }
}

run "homologacao_tem_so_as_acoes_de_ecr_dos_repositorios_de_homologacao" {
  command = plan

  assert {
    condition     = length(jsondecode(aws_iam_role_policy.homologacao.policy).Statement) == 2
    error_message = "A política de homologação tem o token do ECR e as imagens de homologação, nada mais."
  }

  assert {
    condition = [for s in jsondecode(aws_iam_role_policy.homologacao.policy).Statement : s if s.Sid == "ImagensDeHomologacao"][0] == {
      Sid    = "ImagensDeHomologacao"
      Effect = "Allow"
      Action = [
        "ecr:BatchCheckLayerAvailability",
        "ecr:BatchGetImage",
        "ecr:GetDownloadUrlForLayer",
        "ecr:DescribeImages",
        "ecr:InitiateLayerUpload",
        "ecr:UploadLayerPart",
        "ecr:CompleteLayerUpload",
        "ecr:PutImage",
      ]
      Resource = [
        "arn:aws:ecr:us-east-2:123456789012:repository/homologacao-airflow",
        "arn:aws:ecr:us-east-2:123456789012:repository/homologacao-tarefas",
      ]
    }
    error_message = "A homologação lê e escreve só em homologacao-airflow e homologacao-tarefas, com as oito ações de pull e push."
  }
}

run "producao_le_homologacao_e_escreve_so_em_producao" {
  command = plan

  assert {
    condition     = length(jsondecode(aws_iam_role_policy.producao.policy).Statement) == 3
    error_message = "A política de produção tem o token do ECR, a leitura de homologação e as imagens de produção, nada mais."
  }

  assert {
    condition = [for s in jsondecode(aws_iam_role_policy.producao.policy).Statement : s if s.Sid == "LeituraDaHomologacao"][0] == {
      Sid    = "LeituraDaHomologacao"
      Effect = "Allow"
      Action = [
        "ecr:BatchCheckLayerAvailability",
        "ecr:BatchGetImage",
        "ecr:GetDownloadUrlForLayer",
        "ecr:DescribeImages",
      ]
      Resource = [
        "arn:aws:ecr:us-east-2:123456789012:repository/homologacao-airflow",
        "arn:aws:ecr:us-east-2:123456789012:repository/homologacao-tarefas",
      ]
    }
    error_message = "A produção só lê de homologacao-airflow e homologacao-tarefas: quatro ações de leitura, nenhuma de escrita."
  }

  assert {
    condition = [for s in jsondecode(aws_iam_role_policy.producao.policy).Statement : s if s.Sid == "ImagensDeProducao"][0] == {
      Sid    = "ImagensDeProducao"
      Effect = "Allow"
      Action = [
        "ecr:BatchCheckLayerAvailability",
        "ecr:BatchGetImage",
        "ecr:GetDownloadUrlForLayer",
        "ecr:DescribeImages",
        "ecr:InitiateLayerUpload",
        "ecr:UploadLayerPart",
        "ecr:CompleteLayerUpload",
        "ecr:PutImage",
      ]
      Resource = [
        "arn:aws:ecr:us-east-2:123456789012:repository/prod-airflow",
        "arn:aws:ecr:us-east-2:123456789012:repository/prod-tarefas",
      ]
    }
    error_message = "A produção lê e escreve só em prod-airflow e prod-tarefas, com as oito ações de pull e push."
  }
}

run "so_o_token_do_ecr_usa_asterisco_nos_dois_papeis" {
  command = plan

  assert {
    condition = [for s in jsondecode(aws_iam_role_policy.homologacao.policy).Statement : s if s.Sid == "TokenDoEcr"][0] == {
      Sid      = "TokenDoEcr"
      Effect   = "Allow"
      Action   = ["ecr:GetAuthorizationToken"]
      Resource = "*"
    }
    error_message = "Na homologação, o único Resource \"*\" é o de ecr:GetAuthorizationToken."
  }

  assert {
    condition = [for s in jsondecode(aws_iam_role_policy.producao.policy).Statement : s if s.Sid == "TokenDoEcr"][0] == {
      Sid      = "TokenDoEcr"
      Effect   = "Allow"
      Action   = ["ecr:GetAuthorizationToken"]
      Resource = "*"
    }
    error_message = "Na produção, o único Resource \"*\" é o de ecr:GetAuthorizationToken."
  }
}

run "sub_prefixo_padrao_e_o_imutavel_do_repositorio" {
  command = plan

  variables {
    sub_prefixo = "repo:ThiagoLimaC@150944198/zelo-data-pipeline@1382245253"
  }

  assert {
    condition = (
      jsondecode(aws_iam_role.homologacao.assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:sub"]
      == "repo:ThiagoLimaC@150944198/zelo-data-pipeline@1382245253:ref:refs/heads/main"
    )
    error_message = "O prefixo imutável do repositório é repo:ThiagoLimaC@150944198/zelo-data-pipeline@1382245253."
  }
}

run "sub_prefixo_sem_id_e_recusado" {
  command = plan

  variables {
    sub_prefixo = "repo:dono/repositorio"
  }

  expect_failures = [var.sub_prefixo]
}

run "sub_prefixo_com_curinga_e_recusado" {
  command = plan

  variables {
    sub_prefixo = "repo:dono@1/*@2"
  }

  expect_failures = [var.sub_prefixo]
}

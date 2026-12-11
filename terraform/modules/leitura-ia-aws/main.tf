# Usuário IAM só de leitura que o agente de IA usa pelos MCPs, com chave de acesso criada aqui
# (security design, seção 8.1). A restrição vale no servidor: o hook do cliente é barreira, e a chamada
# por MCP não passa por ele.
#
# A política é uma lista fechada de ações, sem curinga, para que uma ação nova não entre sem revisão:
# ECS, ECR, RDS, CloudWatch e Logs só de describe, list e get, e Secrets Manager só de metadados.
# O S3 é lido na pasta do dataset do dlt dos buckets em `buckets_dlt_arn` e no bucket inteiro dos que
# estão em `buckets_inteiros_arn` (mês fechado, entrada e mapa, que guardam dado pessoal em claro: a
# decisão é do desenvolvedor porque o dado hoje é sintético, e a lista vazia desliga a leitura).
# Os Denies valem mesmo que uma política futura conceda o contrário.
#
# A chave é de longa duração e fica no estado do Terraform, que mora num bucket privado e criptografado.
# O desenvolvedor a lê pelo output sensível da raiz e a exporta só ao processo do MCP. A rotação é
# `-replace=module.leitura_ia.aws_iam_access_key.this`, na raiz do ambiente.

variable "nome" {
  description = "Prefixo do ambiente (prod ou homologacao). Dá o nome zelo-<nome>-ia-leitura."
  type        = string
}

variable "buckets_dlt_arn" {
  description = "ARNs dos buckets lidos só na pasta dlt/: a bruta e os rejeitados."
  type        = list(string)

  validation {
    condition     = length(var.buckets_dlt_arn) > 0
    error_message = "Informe ao menos um bucket em buckets_dlt_arn."
  }
}

variable "buckets_inteiros_arn" {
  description = "ARNs dos buckets lidos por inteiro: mês fechado, entrada e mapa. Vazia, desliga a leitura inteira (use quando o dado deixar de ser sintético)."
  type        = list(string)
  default     = []
}

variable "buckets_negados_arn" {
  description = "ARNs dos buckets em que toda ação S3 é negada, como o do estado do Terraform (guarda chaves, e o agente não escreve nele)."
  type        = list(string)

  validation {
    condition     = length(var.buckets_negados_arn) > 0
    error_message = "Informe ao menos um bucket em buckets_negados_arn: o do estado do Terraform."
  }
}

variable "grupos_de_log_arn" {
  description = "ARNs dos grupos de log do CloudWatch que o agente lê (sem o sufixo :*)."
  type        = list(string)

  validation {
    condition     = length(var.grupos_de_log_arn) > 0
    error_message = "Informe ao menos um grupo de log em grupos_de_log_arn."
  }
}

variable "tags" {
  description = "Tags extras."
  type        = map(string)
  default     = {}
}

locals {
  nome_do_usuario = "zelo-${var.nome}-ia-leitura"
  # A pasta do dataset do dlt: o mesmo prefixo do stage e da tabela externa do Snowflake.
  pasta = "dlt/"

  # Ficam em Resource "*" porque a conta guarda só os recursos deste projeto, e listar cada ARN faria
  # a política passar do limite de tamanho. Todas são de leitura de metadado ou de métrica.
  acoes_de_servicos = [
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
    "rds:DescribeDBClusters",
    "rds:DescribeDBInstances",
    "rds:ListTagsForResource",
    "secretsmanager:DescribeSecret",
    "secretsmanager:ListSecrets",
  ]

  acoes_de_logs = [
    "logs:DescribeLogStreams",
    "logs:FilterLogEvents",
    "logs:GetLogEvents",
  ]

  acoes_de_objeto = ["s3:GetObject", "s3:GetObjectVersion"]

  # O ListBucket leva a condição de prefixo; o GetBucketLocation não tem o contexto `s3:prefix`, então a
  # condição o negaria. Por isso são blocos separados.
  leitura_inteira = [
    {
      Sid      = "LeituraDeObjetosInteiros"
      Effect   = "Allow"
      Action   = local.acoes_de_objeto
      Resource = [for arn in var.buckets_inteiros_arn : "${arn}/*"]
    },
    {
      Sid      = "ListaDeBucketsInteiros"
      Effect   = "Allow"
      Action   = ["s3:GetBucketLocation", "s3:ListBucket"]
      Resource = var.buckets_inteiros_arn
    },
  ]
}

resource "aws_iam_user" "this" {
  name = local.nome_do_usuario
  tags = var.tags
}

# Política gerenciada e não inline: a inline de usuário aceita 2048 caracteres e esta passa de 2500.
resource "aws_iam_policy" "leitura" {
  name = "zelo-${var.nome}-ia-leitura"
  tags = var.tags

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [
        {
          Sid      = "LeituraDeServicos"
          Effect   = "Allow"
          Action   = local.acoes_de_servicos
          Resource = "*"
        },
        {
          Sid      = "LeituraDeLogs"
          Effect   = "Allow"
          Action   = local.acoes_de_logs
          Resource = [for arn in var.grupos_de_log_arn : "${arn}:*"]
        },
        {
          Sid      = "LeituraDeObjetosDlt"
          Effect   = "Allow"
          Action   = local.acoes_de_objeto
          Resource = [for arn in var.buckets_dlt_arn : "${arn}/${local.pasta}*"]
        },
        {
          Sid       = "ListaDaPastaDlt"
          Effect    = "Allow"
          Action    = "s3:ListBucket"
          Resource  = var.buckets_dlt_arn
          Condition = { StringLike = { "s3:prefix" = ["${local.pasta}*"] } }
        },
        {
          Sid      = "LocalizacaoDosBucketsDlt"
          Effect   = "Allow"
          Action   = "s3:GetBucketLocation"
          Resource = var.buckets_dlt_arn
        },
      ],
      length(var.buckets_inteiros_arn) > 0 ? local.leitura_inteira : [],
      [
        {
          Sid      = "NegaSegredos"
          Effect   = "Deny"
          Action   = ["secretsmanager:BatchGetSecretValue", "secretsmanager:GetSecretValue"]
          Resource = "*"
        },
        {
          Sid      = "NegaExecucao"
          Effect   = "Deny"
          Action   = ["ecs:ExecuteCommand", "ecs:RunTask", "ssm:StartSession"]
          Resource = "*"
        },
        {
          Sid      = "NegaEscritaNoS3"
          Effect   = "Deny"
          Action   = ["s3:Delete*", "s3:Put*", "s3:PutBucket*", "s3:Restore*"]
          Resource = "*"
        },
        {
          Sid      = "NegaTudoNosBucketsNegados"
          Effect   = "Deny"
          Action   = "s3:*"
          Resource = flatten([for arn in var.buckets_negados_arn : [arn, "${arn}/*"]])
        },
      ],
    )
  })
}

resource "aws_iam_user_policy_attachment" "leitura" {
  user       = aws_iam_user.this.name
  policy_arn = aws_iam_policy.leitura.arn
}

resource "aws_iam_access_key" "this" {
  user = aws_iam_user.this.name
}

output "usuario_arn" {
  description = "ARN do usuário IAM só de leitura do agente de IA."
  value       = aws_iam_user.this.arn
}

output "chave" {
  description = "Chave de acesso do usuário (id e segredo). O segredo fica no estado do Terraform."
  value       = { id = aws_iam_access_key.this.id, segredo = aws_iam_access_key.this.secret }
  sensitive   = true
}

output "acoes_permitidas" {
  description = "Todas as ações que a política permite, sem repetição."
  value = distinct(flatten([
    for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s.Action if s.Effect == "Allow"
  ]))
}

output "politica" {
  description = "Documento JSON da política do agente, para a raiz conferir a fiação (ARNs de buckets e de grupos de log)."
  value       = aws_iam_policy.leitura.policy
}

output "acoes_negadas" {
  description = "Todas as ações que a política nega, sem repetição."
  value = distinct(flatten([
    for s in jsondecode(aws_iam_policy.leitura.policy).Statement : s.Action if s.Effect == "Deny"
  ]))
}

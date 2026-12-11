# Usuário IAM de escrita que o agente de IA usa na AWS, só na homologação, com chave de acesso criada aqui
# (security design, seção 8.1; matriz de ação por ambiente das engineering guidelines). É um usuário à parte
# do de leitura (modules/leitura-ia-aws): a política de leitura nega toda escrita no S3, e um Deny vence
# qualquer Allow, então a escrita não caberia no mesmo usuário. A produção não usa este módulo.
#
# A fronteira vale no servidor: o módulo recusa (validation) qualquer nome de ambiente que não seja
# homologacao e qualquer bucket de escrita fora do prefixo zelo-homologacao-, e a política tem uma lista
# fechada de ações, sem curinga no Allow. O S3 é escrito e apagado só nos buckets em `buckets_escrita_arn`
# (entrada, bruta e rejeitados). A bruta tem Object Lock em GOVERNANCE: apagar nela deixa marca de
# exclusão, e as versões antigas ficam pelo prazo de retenção, porque a política nega apagar versão e
# contornar a governança.
#
# Os Denies valem mesmo que uma política futura conceda o contrário: segredos, IAM, ECS e RDS inteiros;
# configuração de bucket, versão de objeto, retenção e legal hold; e o S3 inteiro nos buckets em
# `buckets_negados_arn` (mapa, mês fechado e estado do Terraform) e em tudo o que começa por zelo-prod-.
# Este módulo não dá leitura de logs nem de serviços: isso é do usuário de leitura.
#
# A chave é de longa duração e fica no estado do Terraform, que mora num bucket privado e criptografado.
# O desenvolvedor a lê pelo output sensível da raiz e a exporta só ao processo dos roteiros de ops/. A
# rotação é `-replace=module.escrita_ia.aws_iam_access_key.this`, na raiz do ambiente.

variable "nome" {
  description = "Prefixo do ambiente. Só homologacao é aceito. Dá o nome zelo-<nome>-ia-escrita."
  type        = string

  validation {
    condition     = var.nome == "homologacao"
    error_message = "A escrita da IA existe só na homologacao."
  }
}

variable "buckets_escrita_arn" {
  description = "ARNs dos buckets em que a IA escreve e apaga: entrada, bruta e rejeitados da homologação. Cada um começa por arn:aws:s3:::zelo-homologacao- e é o ARN do bucket, sem curinga nem caminho."
  type        = list(string)

  validation {
    condition     = length(var.buckets_escrita_arn) > 0
    error_message = "Informe ao menos um bucket em buckets_escrita_arn."
  }

  validation {
    condition = alltrue([
      for arn in var.buckets_escrita_arn :
      startswith(arn, "arn:aws:s3:::zelo-homologacao-") && !can(regex("[*?/]", trimprefix(arn, "arn:aws:s3:::")))
    ])
    error_message = "Todo bucket de escrita é o ARN de um bucket da homologação (arn:aws:s3:::zelo-homologacao-<nome>), sem curinga nem caminho."
  }

  # O mapa (liga o dado pessoal ao HMAC) e o mês fechado nunca são escritos pela IA, mesmo que o chamador erre a lista.
  validation {
    condition     = alltrue([for arn in var.buckets_escrita_arn : !can(regex("zelo-homologacao-(mapa|mes-fechado)-", arn))])
    error_message = "O mapa e o mês fechado não entram em buckets_escrita_arn."
  }
}

variable "buckets_negados_arn" {
  description = "ARNs dos buckets em que toda ação S3 é negada: mapa, mês fechado e estado do Terraform."
  type        = list(string)

  validation {
    condition     = length(var.buckets_negados_arn) > 0
    error_message = "Informe ao menos um bucket em buckets_negados_arn."
  }
}

variable "tags" {
  description = "Tags extras."
  type        = map(string)
  default     = {}
}

locals {
  nome_do_usuario = "zelo-${var.nome}-ia-escrita"

  # Tudo o que é da produção fica fora, mesmo que o chamador esqueça de listar: o prefixo é fixo no módulo.
  buckets_da_producao_arn = ["arn:aws:s3:::zelo-prod-*"]

  acoes_de_objeto = [
    "s3:AbortMultipartUpload",
    "s3:DeleteObject",
    "s3:GetObject",
    "s3:GetObjectVersion",
    "s3:PutObject",
  ]

  acoes_de_bucket = [
    "s3:GetBucketLocation",
    "s3:ListBucket",
    "s3:ListBucketMultipartUploads",
    "s3:ListBucketVersions",
  ]

  buckets_negados = concat(var.buckets_negados_arn, local.buckets_da_producao_arn)
}

resource "aws_iam_user" "this" {
  name = local.nome_do_usuario
  tags = var.tags
}

# Política gerenciada e não inline, como a de leitura: a inline de usuário aceita só 2048 caracteres.
resource "aws_iam_policy" "escrita" {
  name = local.nome_do_usuario
  tags = var.tags

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "EscritaEmObjetos"
        Effect   = "Allow"
        Action   = local.acoes_de_objeto
        Resource = [for arn in var.buckets_escrita_arn : "${arn}/*"]
      },
      {
        Sid      = "ListaDosBucketsDeEscrita"
        Effect   = "Allow"
        Action   = local.acoes_de_bucket
        Resource = var.buckets_escrita_arn
      },
      {
        Sid      = "NegaVersaoRetencaoELegalHold"
        Effect   = "Deny"
        Action   = ["s3:BypassGovernanceRetention", "s3:DeleteObjectVersion", "s3:PutObjectLegalHold", "s3:PutObjectRetention"]
        Resource = "*"
      },
      {
        Sid      = "NegaConfiguracaoDeBucket"
        Effect   = "Deny"
        Action   = ["s3:DeleteBucket*", "s3:PutBucket*"]
        Resource = "*"
      },
      {
        Sid      = "NegaSegredosIamEcsRds"
        Effect   = "Deny"
        Action   = ["ecs:*", "iam:*", "rds:*", "secretsmanager:*"]
        Resource = "*"
      },
      {
        Sid      = "NegaTudoNosBucketsNegados"
        Effect   = "Deny"
        Action   = "s3:*"
        Resource = flatten([for arn in local.buckets_negados : [arn, "${arn}/*"]])
      },
    ]
  })
}

resource "aws_iam_user_policy_attachment" "escrita" {
  user       = aws_iam_user.this.name
  policy_arn = aws_iam_policy.escrita.arn
}

resource "aws_iam_access_key" "this" {
  user = aws_iam_user.this.name
}

output "usuario_arn" {
  description = "ARN do usuário IAM de escrita do agente de IA na homologação."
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
    for s in jsondecode(aws_iam_policy.escrita.policy).Statement : s.Action if s.Effect == "Allow"
  ]))
}

output "acoes_negadas" {
  description = "Todas as ações que a política nega, sem repetição."
  value = distinct(flatten([
    for s in jsondecode(aws_iam_policy.escrita.policy).Statement : s.Action if s.Effect == "Deny"
  ]))
}

output "politica" {
  description = "Documento JSON da política do agente, para a raiz conferir a fiação (ARNs de buckets)."
  value       = aws_iam_policy.escrita.policy
}

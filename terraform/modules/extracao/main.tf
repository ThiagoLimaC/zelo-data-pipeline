# Tarefa de extração da T5 (ADR 0006 e ADR 0015, security design 4.4): a task
# definition que roda tasks/task_extracao.py na imagem das tarefas do ECR, mais os
# dois papéis. O papel de execução lê só o segredo hmac-chave (o ECS o injeta pelo
# bloco `secrets`). O papel da tarefa é o único com acesso ao bucket do mapa e
# escreve só na bruta e em rejeitados/, sem BypassGovernanceRetention.
#
# Quem dispara a tarefa é a DAG do PR F. O cluster, a rede e o log vêm do módulo airflow.

variable "nome" {
  description = "Prefixo do ambiente (prod)."
  type        = string
}

variable "imagem" {
  description = "Imagem das tarefas no ECR, por digest (repositório@digest do módulo airflow)."
  type        = string
}

variable "grupo_de_log" {
  description = "Grupo de log das tarefas (módulo observabilidade)."
  type        = string
}

variable "segredo_hmac_arn" {
  description = "ARN do segredo hmac-chave, em texto puro. Só o papel de execução da extração o lê."
  type        = string
}

variable "buckets" {
  description = "Buckets da extração, cada um com `bucket` (nome) e `arn`: bruta, rejeitados e mapa."
  type        = map(object({ bucket = string, arn = string }))

  validation {
    condition     = alltrue([for k in ["bruta", "rejeitados", "mapa"] : contains(keys(var.buckets), k)])
    error_message = "São necessários os buckets bruta, rejeitados e mapa."
  }
}

variable "source1_host" {
  description = "Endereço da réplica da source 1 (RDS). Nulo, a variável SOURCE1_HOST não entra na tarefa."
  type        = string
  default     = null
}

variable "tags" {
  description = "Tags extras."
  type        = map(string)
  default     = {}
}

data "aws_region" "atual" {}

data "aws_caller_identity" "atual" {}

locals {
  regiao  = data.aws_region.atual.region
  conta   = data.aws_caller_identity.atual.account_id
  familia = "${var.nome}-tarefa-extracao"

  # Datasets do dlt: a pasta que ele cria antes da tabela e onde grava os arquivos `_dlt_*` e `init`.
  datasets = { bruta = "dlt", rejeitados = "dlt" }

  assume_role = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "aws:SourceAccount" = local.conta } }
    }]
  })
}

resource "aws_iam_role" "execucao" {
  name               = "${var.nome}-extracao-execucao"
  assume_role_policy = local.assume_role

  tags = var.tags
}

resource "aws_iam_role_policy_attachment" "execucao" {
  role       = aws_iam_role.execucao.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "execucao_segredo" {
  name = "segredo-hmac"
  role = aws_iam_role.execucao.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = var.segredo_hmac_arn
    }]
  })
}

resource "aws_iam_role" "tarefa" {
  name               = "${var.nome}-extracao-tarefa"
  assume_role_policy = local.assume_role

  tags = var.tags
}

# O dlt lista o dataset e lê e grava os arquivos de controle. O DeleteObject vale só para
# `_dlt_*`: o dlt apaga estados antigos, e em bucket versionado isso põe só um marcador de exclusão.
resource "aws_iam_role_policy" "tarefa_s3" {
  name = "s3-da-extracao"
  role = aws_iam_role.tarefa.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [for k, d in local.datasets : {
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = var.buckets[k].arn
        Condition = {
          StringLike = { "s3:prefix" = [d, "${d}/*"] }
        }
      }],
      # O s3fs (destino do dlt) confirma que o bucket existe com `head_bucket` e `get_bucket_location`; o primeiro
      # cai na condição de prefixo acima e o segundo precisa desta permissão. Sem ela o s3fs conclui que o bucket
      # não existe e tenta `CreateBucket`, que falha.
      [for k, d in local.datasets : {
        Effect   = "Allow"
        Action   = "s3:GetBucketLocation"
        Resource = var.buckets[k].arn
      }],
      [for k, d in local.datasets : {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject"]
        Resource = "${var.buckets[k].arn}/${d}/*"
      }],
      [for k, d in local.datasets : {
        Effect   = "Allow"
        Action   = "s3:DeleteObject"
        Resource = "${var.buckets[k].arn}/${d}/_dlt_*"
      }],
      [
        {
          Effect   = "Allow"
          Action   = "s3:ListBucket"
          Resource = var.buckets["mapa"].arn
        },
        {
          Effect   = "Allow"
          Action   = ["s3:GetObject", "s3:PutObject"]
          Resource = "${var.buckets["mapa"].arn}/*"
        },
      ],
    )
  })
}

resource "aws_ecs_task_definition" "this" {
  family                   = local.familia
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.execucao.arn
  task_role_arn            = aws_iam_role.tarefa.arn

  # x86_64 explícito: as imagens são construídas para essa arquitetura.
  runtime_platform {
    cpu_architecture        = "X86_64"
    operating_system_family = "LINUX"
  }

  container_definitions = jsonencode([
    {
      name       = "tarefa"
      image      = var.imagem
      essential  = true
      entryPoint = ["python", "task_extracao.py"]
      environment = concat([
        { name = "BUCKET_BRUTA", value = var.buckets["bruta"].bucket },
        { name = "BUCKET_REJEITADOS", value = var.buckets["rejeitados"].bucket },
        { name = "BUCKET_MAPA", value = var.buckets["mapa"].bucket },
        { name = "AWS_DEFAULT_REGION", value = local.regiao },
      ], var.source1_host == null ? [] : [{ name = "SOURCE1_HOST", value = var.source1_host }])
      # O segredo é um texto puro: o valor inteiro vira a chave do HMAC.
      secrets = [
        { name = "HMAC_CHAVE", valueFrom = var.segredo_hmac_arn },
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = var.grupo_de_log
          "awslogs-region"        = local.regiao
          "awslogs-stream-prefix" = "ecs"
        }
      }
    },
  ])

  tags = var.tags
}

output "familia" {
  description = "Família da task definition, que a DAG do PR F dispara."
  value       = aws_ecs_task_definition.this.family
}

output "papeis" {
  description = "ARNs dos papéis de execução e da tarefa."
  value       = { execucao = aws_iam_role.execucao.arn, tarefa = aws_iam_role.tarefa.arn }
}

output "entrypoint" {
  description = "O entryPoint da task definition da extração."
  value       = jsondecode(aws_ecs_task_definition.this.container_definitions)[0].entryPoint
}

output "ambiente" {
  description = "Variáveis de ambiente em texto da tarefa, por nome."
  value       = { for e in jsondecode(aws_ecs_task_definition.this.container_definitions)[0].environment : e.name => e.value }
}

output "segredos" {
  description = "Segredos injetados pelo bloco secrets, por nome da variável."
  value       = { for s in jsondecode(aws_ecs_task_definition.this.container_definitions)[0].secrets : s.name => s.valueFrom }
}

output "acoes_s3_da_tarefa" {
  description = "Todas as ações S3 que o papel da tarefa recebe, sem repetição."
  value       = distinct(flatten([for s in jsondecode(aws_iam_role_policy.tarefa_s3.policy).Statement : s.Action]))
}

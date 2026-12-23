# Tarefas de extração da T5 (ADR 0006 e ADR 0015, security design 4.4): duas task
# definitions na imagem das tarefas do ECR, mais os dois papéis que as duas dividem. A
# sintética roda tasks/task_extracao.py e a da source 1 roda tasks/task_extracao_source1.py,
# que lê a réplica Postgres pelo leitor do ambiente. O papel de execução lê só os segredos
# que o ECS injeta pelo bloco `secrets` (hmac-chave e source1-leitor). O papel da tarefa é
# o único com acesso ao bucket do mapa e escreve só na bruta e em rejeitados/, sem
# BypassGovernanceRetention, nas pastas dos datasets `dlt` (sintética) e `source1`. Fora o estado
# do dlt, só apaga em rejeitados/source1/.
#
# Quem dispara a tarefa sintética é a DAG do PR F, e a da source 1 é disparada por
# ops/extrair-source1.sh (a DAG dela é outra tarefa). O cluster, a rede e o log vêm do módulo
# airflow. A tarefa da source 1 roda com o security group da extração, o único que a réplica aceita.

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

variable "segredo_source1_leitor_arn" {
  description = "ARN do segredo da senha do leitor da source 1 do ambiente, em texto puro. Só o papel de execução da extração o lê."
  type        = string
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
  # `dlt` é o da extração sintética e `source1` o da extração da réplica, nos mesmos dois buckets.
  datasets = [for p in setproduct(["bruta", "rejeitados"], ["dlt", "source1"]) : { camada = p[0], pasta = p[1] }]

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

# O leitor da source 1 é o segundo segredo que o ECS injeta, e só a tarefa da source 1 o declara no bloco `secrets`.
# O papel é o mesmo da sintética, então o limite é do que cada task definition declara, e não do papel.
resource "aws_iam_role_policy" "execucao_segredo_source1" {
  name = "segredo-source1-leitor"
  role = aws_iam_role.execucao.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = var.segredo_source1_leitor_arn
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
      [for d in local.datasets : {
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = var.buckets[d.camada].arn
        Condition = {
          StringLike = { "s3:prefix" = [d.pasta, "${d.pasta}/*"] }
        }
      }],
      # O s3fs (destino do dlt) confirma que o bucket existe com `head_bucket` e `get_bucket_location`; o primeiro
      # cai na condição de prefixo acima e o segundo precisa desta permissão. Sem ela o s3fs conclui que o bucket
      # não existe e tenta `CreateBucket`, que falha.
      [for c in ["bruta", "rejeitados"] : {
        Effect   = "Allow"
        Action   = "s3:GetBucketLocation"
        Resource = var.buckets[c].arn
      }],
      [for d in local.datasets : {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject"]
        Resource = "${var.buckets[d.camada].arn}/${d.pasta}/*"
      }],
      [for d in local.datasets : {
        Effect   = "Allow"
        Action   = "s3:DeleteObject"
        Resource = "${var.buckets[d.camada].arn}/${d.pasta}/_dlt_*"
      }],
      [
        # A reextração limpa a partição dos rejeitados antes de gravar, para o registro corrigido sair da conta
        # do limite. A bruta segue sem exclusão.
        {
          Effect   = "Allow"
          Action   = "s3:DeleteObject"
          Resource = "${var.buckets["rejeitados"].arn}/source1/*"
        },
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

# Extração da source 1: a mesma imagem e os mesmos papéis, outro entryPoint. O security group da extração, o
# único que a réplica aceita na 5432, é escolhido por quem dispara a tarefa (ops/extrair-source1.sh), porque a task
# definition do ECS não leva rede. Sem SOURCE1_HOST (réplica desligada) a tarefa falha ao conferir o ambiente.
resource "aws_ecs_task_definition" "source1" {
  family                   = "${local.familia}-source1"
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
      entryPoint = ["python", "task_extracao_source1.py"]
      environment = concat([
        { name = "BUCKET_BRUTA", value = var.buckets["bruta"].bucket },
        { name = "BUCKET_REJEITADOS", value = var.buckets["rejeitados"].bucket },
        { name = "BUCKET_MAPA", value = var.buckets["mapa"].bucket },
        { name = "AWS_DEFAULT_REGION", value = local.regiao },
        # O ambiente dá o nome do leitor (`leitor_<ambiente>`), o mesmo papel que o semeio criou no banco.
        { name = "SOURCE1_AMBIENTE", value = var.nome },
      ], var.source1_host == null ? [] : [{ name = "SOURCE1_HOST", value = var.source1_host }])
      # Os valores chegam só pelo ECS; a tarefa os lê do ambiente e nunca os loga.
      secrets = [
        { name = "HMAC_CHAVE", valueFrom = var.segredo_hmac_arn },
        { name = "SOURCE1_LEITOR_SENHA", valueFrom = var.segredo_source1_leitor_arn },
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

  depends_on = [aws_iam_role_policy.execucao_segredo_source1]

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

output "source1" {
  description = "A tarefa da extração da source 1: família da task definition, entryPoint, variáveis de ambiente em texto e segredos injetados, por nome."
  value = {
    familia    = aws_ecs_task_definition.source1.family
    entrypoint = jsondecode(aws_ecs_task_definition.source1.container_definitions)[0].entryPoint
    ambiente   = { for e in jsondecode(aws_ecs_task_definition.source1.container_definitions)[0].environment : e.name => e.value }
    segredos   = { for s in jsondecode(aws_ecs_task_definition.source1.container_definitions)[0].secrets : s.name => s.valueFrom }
  }
}

output "acoes_s3_da_tarefa" {
  description = "Todas as ações S3 que o papel da tarefa recebe, sem repetição."
  value       = distinct(flatten([for s in jsondecode(aws_iam_role_policy.tarefa_s3.policy).Statement : s.Action]))
}

output "recursos_s3_que_a_tarefa_apaga" {
  description = "Recursos S3 em que o papel da tarefa tem DeleteObject."
  value       = [for s in jsondecode(aws_iam_role_policy.tarefa_s3.policy).Statement : s.Resource if contains(flatten([s.Action]), "s3:DeleteObject")]
}

output "recursos_s3_da_tarefa" {
  description = "Todos os recursos S3 que o papel da tarefa alcança, sem repetição."
  value       = distinct(flatten([for s in jsondecode(aws_iam_role_policy.tarefa_s3.policy).Statement : s.Resource]))
}

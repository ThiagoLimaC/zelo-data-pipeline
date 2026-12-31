# Tarefas do fluxo que rodam no ECS Fargate (ADR 0008): qualidade (Soda), transformação (dbt),
# eliminação do HMAC, mês fechado, a qualidade da source 1, o limite de rejeitados do fechamento e o estado
# das sources. Cada uma é uma task definition da imagem das tarefas, com o
# entryPoint próprio e o papel de execução que lê só o segredo dela. Cada usuário do Snowflake tem o
# seu par de chaves, então uma tarefa nunca lê a chave de outra.
# Só a tarefa do mês fechado tem papel de tarefa (S3), e ninguém recebe o contorno do modo
# governança do Object Lock (ADR 0011).
#
# A extração tem módulo próprio (extracao). A DAG fluxo_sintetico dispara as do sintético; a qualidade da
# source 1 e o limite são disparados pelos roteiros de ops/, e o estado das sources é para a DAG da source 1. Os nomes das famílias vêm da convenção
# `<nome>-tarefa-<tarefa>`, que o módulo airflow também usa.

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

variable "segredos_arns" {
  description = "ARNs do módulo segredos, por nome sem prefixo. Precisa de dbt-chave, qualidade-chave, elimina-hmac-chave e mes-fechado-chave."
  type        = map(string)

  validation {
    condition     = alltrue([for k in ["dbt-chave", "qualidade-chave", "elimina-hmac-chave", "mes-fechado-chave"] : contains(keys(var.segredos_arns), k)])
    error_message = "Faltam segredos: são necessários dbt-chave, qualidade-chave, elimina-hmac-chave e mes-fechado-chave."
  }
}

variable "snowflake_conta" {
  description = "Identificador da conta do Snowflake (organização-conta)."
  type        = string

  validation {
    condition     = length(var.snowflake_conta) > 0
    error_message = "Informe o identificador da conta do Snowflake."
  }
}

variable "snowflake_banco" {
  description = "Banco do Snowflake do ambiente (ZELO_PROD)."
  type        = string
}

variable "snowflake_warehouse" {
  description = "Warehouse que as tarefas usam (ZELO_PROD_XS)."
  type        = string
}

variable "bucket_mes_fechado" {
  description = "Bucket do mês fechado, com `bucket` (nome) e `arn`."
  type        = object({ bucket = string, arn = string })
}

variable "retencao_dias" {
  description = "Retenção por objeto do mês fechado, em dias. Nulo mantém os 5 anos do código e não injeta RETENCAO_DIAS na tarefa."
  type        = number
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
  regiao = data.aws_region.atual.region
  conta  = data.aws_caller_identity.atual.account_id

  # Usuário e papel têm o mesmo nome no Snowflake (módulo snowflake): ZELO_PROD_<TAREFA>.
  prefixo_snowflake = "ZELO_${upper(var.nome)}"

  # `prefixo_chave` dá os nomes das variáveis da chave: <prefixo>_PEM e <prefixo>_PASSPHRASE.
  tarefas = {
    qualidade = {
      entrypoint    = ["python", "task_qualidade.py"]
      segredo       = "qualidade-chave"
      prefixo_chave = "QUALIDADE_CHAVE"
      snowflake     = "${local.prefixo_snowflake}_QUALIDADE"
      extras        = []
    }
    # A source vai no entryPoint, e a data no `command` de quem dispara.
    qualidade_source1 = {
      entrypoint    = ["python", "task_qualidade.py", "--contrato", "source1"]
      segredo       = "qualidade-chave"
      prefixo_chave = "QUALIDADE_CHAVE"
      snowflake     = "${local.prefixo_snowflake}_QUALIDADE"
      extras        = []
    }
    # Usa o usuário de qualidade porque atualiza as tabelas externas, o que exige ser o dono delas. O mês e as
    # sources vão no `command` de quem dispara.
    limite_fechamento = {
      entrypoint    = ["python", "task_limite_fechamento.py"]
      segredo       = "qualidade-chave"
      prefixo_chave = "QUALIDADE_CHAVE"
      snowflake     = "${local.prefixo_snowflake}_QUALIDADE"
      extras        = []
    }
    # Grava CONTROLE.SOURCES com o papel de qualidade, que também lê as medições. A data vai no `command`.
    estado_sources = {
      entrypoint    = ["python", "task_estado_sources.py"]
      segredo       = "qualidade-chave"
      prefixo_chave = "QUALIDADE_CHAVE"
      snowflake     = "${local.prefixo_snowflake}_QUALIDADE"
      extras        = []
    }
    dbt = {
      entrypoint = ["dbt"]
      segredo    = "dbt-chave"
      # O prefixo DBT_ENV_SECRET_ faz o dbt esconder o valor em log (regra 17).
      prefixo_chave = "DBT_ENV_SECRET_CHAVE"
      snowflake     = "${local.prefixo_snowflake}_DBT"
      # O perfil e o projeto vêm da imagem; o destino e o log vão para /tmp, porque o usuário da tarefa não escreve em /app.
      extras = [
        { name = "DBT_PROFILES_DIR", value = "/app/dbt" },
        { name = "DBT_PROJECT_DIR", value = "/app/dbt" },
        { name = "DBT_TARGET_PATH", value = "/tmp/dbt-target" },
        { name = "DBT_LOG_PATH", value = "/tmp/dbt-logs" },
        { name = "DBT_SEND_ANONYMOUS_USAGE_STATS", value = "false" },
      ]
    }
    elimina_hmac = {
      entrypoint    = ["python", "task_elimina_hmac.py"]
      segredo       = "elimina-hmac-chave"
      prefixo_chave = "ELIMINA_HMAC_CHAVE"
      snowflake     = "${local.prefixo_snowflake}_ELIMINA_HMAC"
      extras        = []
    }
    mes_fechado = {
      entrypoint    = ["python", "task_mes_fechado.py"]
      segredo       = "mes-fechado-chave"
      prefixo_chave = "MES_FECHADO_CHAVE"
      snowflake     = "${local.prefixo_snowflake}_MES_FECHADO"
      extras = concat([
        { name = "BUCKET_MES_FECHADO", value = var.bucket_mes_fechado.bucket },
        { name = "AWS_DEFAULT_REGION", value = local.regiao },
        { name = "IMAGEM_DAS_TAREFAS", value = var.imagem },
        ],
        # Só existe quando o ambiente pede retenção em dias: em prod a task definition não muda.
        var.retencao_dias == null ? [] : [{ name = "RETENCAO_DIAS", value = tostring(var.retencao_dias) }],
      )
    }
  }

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
  for_each = local.tarefas

  name               = "${var.nome}-fluxo-${replace(each.key, "_", "-")}-execucao"
  assume_role_policy = local.assume_role

  tags = var.tags
}

resource "aws_iam_role_policy_attachment" "execucao" {
  for_each = local.tarefas

  role       = aws_iam_role.execucao[each.key].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "execucao_segredo" {
  for_each = local.tarefas

  name = "segredo-da-tarefa"
  role = aws_iam_role.execucao[each.key].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = var.segredos_arns[each.value.segredo]
    }]
  })
}

# Papel da tarefa do mês fechado: grava o `metadados.json`, lista, trava e confere a retenção e
# limpa um unload que falhou. Nenhuma ação é de contorno do modo governança, e `DeleteObjectVersion`
# não alcança uma versão já travada.
resource "aws_iam_role" "mes_fechado" {
  name               = "${var.nome}-fluxo-mes-fechado-tarefa"
  assume_role_policy = local.assume_role

  tags = var.tags
}

resource "aws_iam_role_policy" "mes_fechado_s3" {
  name = "s3-do-mes-fechado"
  role = aws_iam_role.mes_fechado.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:ListBucket", "s3:ListBucketVersions"]
        Resource = var.bucket_mes_fechado.arn
      },
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject", "s3:PutObjectRetention", "s3:GetObjectRetention", "s3:DeleteObjectVersion"]
        Resource = "${var.bucket_mes_fechado.arn}/*"
      },
    ]
  })
}

resource "aws_ecs_task_definition" "this" {
  for_each = local.tarefas

  family                   = "${var.nome}-tarefa-${replace(each.key, "_", "-")}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.execucao[each.key].arn
  task_role_arn            = each.key == "mes_fechado" ? aws_iam_role.mes_fechado.arn : null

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
      entryPoint = each.value.entrypoint
      environment = concat(
        [
          { name = "SNOWFLAKE_ACCOUNT", value = var.snowflake_conta },
          { name = "SNOWFLAKE_USER", value = each.value.snowflake },
          { name = "SNOWFLAKE_WAREHOUSE", value = var.snowflake_warehouse },
          { name = "SNOWFLAKE_ROLE", value = each.value.snowflake },
          { name = "SNOWFLAKE_DATABASE", value = var.snowflake_banco },
        ],
        each.value.extras,
      )
      # A chave e a passphrase saem do JSON do segredo por `arn:chave-json::`.
      secrets = [
        { name = "${each.value.prefixo_chave}_PEM", valueFrom = "${var.segredos_arns[each.value.segredo]}:chave_privada_pem::" },
        { name = "${each.value.prefixo_chave}_PASSPHRASE", valueFrom = "${var.segredos_arns[each.value.segredo]}:passphrase::" },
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

output "familias" {
  description = "Família da task definition de cada tarefa do fluxo, por nome."
  value       = { for k, t in aws_ecs_task_definition.this : k => t.family }
}

output "papeis_de_execucao" {
  description = "ARN do papel de execução de cada tarefa."
  value       = { for k, r in aws_iam_role.execucao : k => r.arn }
}

output "papel_do_mes_fechado" {
  description = "ARN do papel da tarefa do mês fechado, o único com acesso ao bucket."
  value       = aws_iam_role.mes_fechado.arn
}

output "ambiente" {
  description = "Variáveis de ambiente em texto de cada tarefa, por nome."
  value       = { for k, t in aws_ecs_task_definition.this : k => { for e in jsondecode(t.container_definitions)[0].environment : e.name => e.value } }
}

output "segredos" {
  description = "Segredos injetados pelo bloco secrets de cada tarefa, por nome da variável."
  value       = { for k, t in aws_ecs_task_definition.this : k => { for s in jsondecode(t.container_definitions)[0].secrets : s.name => s.valueFrom } }
}

output "entrypoints" {
  description = "O entryPoint de cada tarefa."
  value       = { for k, t in aws_ecs_task_definition.this : k => jsondecode(t.container_definitions)[0].entryPoint }
}

output "acoes_s3_do_mes_fechado" {
  description = "Todas as ações S3 que o papel da tarefa do mês fechado recebe, sem repetição."
  value       = distinct(flatten([for s in jsondecode(aws_iam_role_policy.mes_fechado_s3.policy).Statement : s.Action]))
}

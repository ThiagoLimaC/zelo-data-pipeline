# Airflow 3.3.2 em Fargate (ADR 0008, seção 7.4 da infraestrutura): um serviço ECS
# com uma task definition de três contêineres da mesma imagem (scheduler, API
# server e processador de DAG), LocalExecutor, banco de metadados em RDS
# PostgreSQL e ECS Exec. A tarefa de teste da T9 tem task definition própria,
# disparada pela DAG por EcsRunTaskOperator. Os repositórios ECR vêm do módulo
# ecr, que não se destrói junto com o Airflow.
#
# Os valores dos segredos nunca passam pelo código nem pelo estado: o ECS os
# injeta pelo bloco `secrets`, e a senha do banco entra no RDS por argumento
# write-only, lida de um recurso efêmero. A senha do Airflow (airflow-senha) chega
# só ao API server, que a grava num arquivo JSON em /tmp ao subir.

variable "nome" {
  description = "Prefixo do ambiente (prod)."
  type        = string
}

variable "vpc_id" {
  description = "VPC onde ficam o banco e as tarefas."
  type        = string
}

variable "subnet_ids" {
  description = "Duas sub-redes privadas, em zonas distintas (exigência do grupo de sub-redes do RDS)."
  type        = list(string)

  validation {
    condition     = length(var.subnet_ids) == 2
    error_message = "São exatamente duas sub-redes privadas."
  }
}

variable "security_group_tarefas_id" {
  description = "Security group das tarefas (sem entrada, saída livre pelo NAT)."
  type        = string
}

variable "segredos_arns" {
  description = "ARNs do módulo segredos, por nome sem prefixo. Precisa de dbt-chave, airflow-banco-senha, airflow-jwt e airflow-senha."
  type        = map(string)

  validation {
    condition     = alltrue([for k in ["dbt-chave", "airflow-banco-senha", "airflow-jwt", "airflow-senha"] : contains(keys(var.segredos_arns), k)])
    error_message = "Faltam segredos: são necessários dbt-chave, airflow-banco-senha, airflow-jwt e airflow-senha."
  }
}

variable "grupos_de_log" {
  description = "Grupos de log do módulo observabilidade (airflow e tarefas)."
  type        = map(string)

  validation {
    condition     = alltrue([for k in ["airflow", "tarefas"] : contains(keys(var.grupos_de_log), k)])
    error_message = "São necessários os grupos airflow e tarefas."
  }
}

variable "snowflake_conta" {
  description = "Identificador da conta do Snowflake (organização-conta). Sem valor padrão: o desenvolvedor informa depois de abrir a conta."
  type        = string

  validation {
    condition     = length(var.snowflake_conta) > 0
    error_message = "Informe o identificador da conta do Snowflake."
  }
}

variable "snowflake_usuario" {
  description = "Usuário de serviço do dbt."
  type        = string
}

variable "snowflake_warehouse" {
  description = "Warehouse que a tarefa de teste usa."
  type        = string
}

variable "snowflake_papel" {
  description = "Papel do dbt."
  type        = string
}

variable "repositorios_ecr" {
  description = "URL dos repositórios do módulo ecr, por imagem (airflow e tarefas)."
  type        = map(string)

  validation {
    condition     = alltrue([for k in ["airflow", "tarefas"] : contains(keys(var.repositorios_ecr), k)])
    error_message = "São necessários os repositórios airflow e tarefas."
  }
}

variable "tag_imagem" {
  description = "Trava opcional: tag das duas imagens no ECR (hash curto do commit). Nula, o Airflow usa a imagem mais recente do repositório e as tarefas usam a mesma tag dela."
  type        = string
  default     = null
}

variable "desired_count" {
  description = "Tarefas do serviço do Airflow: 0 mantém o Airflow criado e sem tarefa rodando, 1 o sobe."
  type        = number
  default     = 0

  validation {
    condition     = contains([0, 1], var.desired_count)
    error_message = "O LocalExecutor roda em uma tarefa só: 0 ou 1."
  }
}

variable "versao_postgres" {
  description = "Versão principal do PostgreSQL do banco de metadados."
  type        = string
  default     = "17"
}

variable "versao_senha_banco" {
  description = "Aumente para o RDS reaplicar a senha depois de trocar o valor do segredo (argumento write-only)."
  type        = number
  default     = 1
}

variable "tags" {
  description = "Tags extras."
  type        = map(string)
  default     = {}
}

data "aws_region" "atual" {}

data "aws_caller_identity" "atual" {}

# As imagens vêm da CI, que é a dona delas. O nome do repositório sai da URL
# (`<conta>.dkr.ecr.<região>.amazonaws.com/<nome>`). Sem imagem no repositório, o plano falha aqui.
data "aws_ecr_image" "airflow" {
  repository_name = split("/", var.repositorios_ecr["airflow"])[1]
  image_tag       = var.tag_imagem
  most_recent     = var.tag_imagem == null ? true : null

  lifecycle {
    # Uma imagem com mais de uma tag, ou sem tag, não diz qual é a do par. A condição fica aqui,
    # e não na leitura das tarefas, para falhar antes de o `one()` do local tentar a tag.
    postcondition {
      condition     = var.tag_imagem != null || length(self.image_tags) == 1
      error_message = "A imagem mais recente do Airflow precisa ter uma tag só: use tag_imagem para escolher o par."
    }
  }
}

data "aws_ecr_image" "tarefas" {
  repository_name = split("/", var.repositorios_ecr["tarefas"])[1]
  image_tag       = local.tag_das_imagens
}

locals {
  regiao = data.aws_region.atual.region
  conta  = data.aws_caller_identity.atual.account_id

  # A tag das duas imagens: a trava, ou a única tag da imagem mais recente do Airflow. Os dois
  # repositórios são escolhidos pela mesma tag porque o mais recente de cada um, sozinho, não
  # garante o par que a CI enviou junto.
  tag_das_imagens = var.tag_imagem != null ? var.tag_imagem : one(data.aws_ecr_image.airflow.image_tags)

  # Por digest, e não por tag: a task definition só muda quando a imagem muda, e reaplicar sem
  # imagem nova não substitui o serviço.
  imagem_airflow = "${var.repositorios_ecr["airflow"]}@${data.aws_ecr_image.airflow.image_digest}"
  imagem_tarefas = "${var.repositorios_ecr["tarefas"]}@${data.aws_ecr_image.tarefas.image_digest}"

  familia_teste = "${var.nome}-tarefa-teste"

  # Tarefas do fluxo da T5 (módulos extracao e fluxo). As famílias seguem `<nome>-tarefa-<tarefa>` e
  # os papéis `<nome>-extracao-*` e `<nome>-fluxo-*`: o Airflow as dispara por convenção de nome, sem
  # depender dos módulos (que dependem deste pela imagem e pelo cluster).
  tarefas_do_fluxo = {
    ECS_TAREFA_EXTRACAO     = "${var.nome}-tarefa-extracao"
    ECS_TAREFA_QUALIDADE    = "${var.nome}-tarefa-qualidade"
    ECS_TAREFA_DBT          = "${var.nome}-tarefa-dbt"
    ECS_TAREFA_ELIMINA_HMAC = "${var.nome}-tarefa-elimina-hmac"
    ECS_TAREFA_MES_FECHADO  = "${var.nome}-tarefa-mes-fechado"
  }

  # Comuns aos três contêineres. A DAG lê as cinco ECS_* ao carregar e ao rodar
  # (airflow/dags/teste_snowflake.py). O servidor de execução fica no mesmo
  # processo de rede da tarefa (awsvpc), por isso localhost.
  ambiente_airflow = [
    { name = "AIRFLOW__CORE__EXECUTOR", value = "LocalExecutor" },
    { name = "AIRFLOW__CORE__LOAD_EXAMPLES", value = "False" },
    { name = "AIRFLOW__CORE__EXECUTION_API_SERVER_URL", value = "http://localhost:8080/execution/" },
    # Usuário fixo do SimpleAuthManager; a senha dele vem do arquivo que o API server monta.
    { name = "AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_USERS", value = "admin:admin" },
    { name = "ECS_CLUSTER", value = aws_ecs_cluster.this.name },
    { name = "ECS_TAREFA_TESTE", value = local.familia_teste },
    { name = "ECS_SUBNETS", value = join(",", var.subnet_ids) },
    { name = "ECS_SECURITY_GROUPS", value = var.security_group_tarefas_id },
    { name = "ECS_LOG_GROUP", value = var.grupos_de_log["tarefas"] },
    # As famílias do fluxo da T5 (airflow/dags/fluxo_sintetico.py).
    { name = "ECS_TAREFA_EXTRACAO", value = local.tarefas_do_fluxo["ECS_TAREFA_EXTRACAO"] },
    { name = "ECS_TAREFA_QUALIDADE", value = local.tarefas_do_fluxo["ECS_TAREFA_QUALIDADE"] },
    { name = "ECS_TAREFA_DBT", value = local.tarefas_do_fluxo["ECS_TAREFA_DBT"] },
    { name = "ECS_TAREFA_ELIMINA_HMAC", value = local.tarefas_do_fluxo["ECS_TAREFA_ELIMINA_HMAC"] },
    { name = "ECS_TAREFA_MES_FECHADO", value = local.tarefas_do_fluxo["ECS_TAREFA_MES_FECHADO"] },
  ]

  # A senha do banco chega só pelo bloco `secrets`; o comando monta a URL de
  # conexão em tempo de execução, para o valor não aparecer na task definition.
  # A senha precisa ser alfanumérica (vai na URL sem codificação).
  segredos_airflow = [
    { name = "AIRFLOW_BANCO_SENHA", valueFrom = var.segredos_arns["airflow-banco-senha"] },
    { name = "AIRFLOW__API_AUTH__JWT_SECRET", valueFrom = var.segredos_arns["airflow-jwt"] },
  ]

  # Só o API server lê a senha do Airflow (login do usuário admin).
  segredos_api_server = concat(local.segredos_airflow, [
    { name = "AIRFLOW_SENHA_ADMIN", valueFrom = var.segredos_arns["airflow-senha"] },
  ])

  conexao_banco = "postgresql+psycopg2://airflow:$${AIRFLOW_BANCO_SENHA}@${aws_db_instance.this.address}:5432/airflow"

  # O export vale só para o processo que o roda: o healthcheck e a sessão de ECS
  # Exec são processos à parte e precisam repetir o export (a senha vem do
  # ambiente do contêiner, que recebe o bloco `secrets`).
  exporta_conexao = "export AIRFLOW__DATABASE__SQL_ALCHEMY_CONN=\"${local.conexao_banco}\""

  # O SimpleAuthManager lê um JSON usuário→senha a cada login e só gera senha para usuário ausente
  # dele, então a senha fixa também some do log. O python monta o JSON (aspas e barras da senha
  # escapadas por json.dumps) e o umask, num subshell, deixa o arquivo legível só pelo dono.
  arquivo_de_senhas = "/tmp/airflow-senhas.json"

  grava_senhas = join("; ", [
    "(umask 077; python -c 'import json, os; print(json.dumps({\"admin\": os.environ[\"AIRFLOW_SENHA_ADMIN\"]}))' > ${local.arquivo_de_senhas})",
    "export AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE=${local.arquivo_de_senhas}",
  ])

  log_airflow = {
    logDriver = "awslogs"
    options = {
      "awslogs-group"         = var.grupos_de_log["airflow"]
      "awslogs-region"        = local.regiao
      "awslogs-stream-prefix" = "ecs"
    }
  }
}

# Banco de metadados: PostgreSQL db.t4g.micro, 20 GB, nas sub-redes privadas, sem
# acesso público. Só o security group das tarefas alcança a porta 5432.
resource "aws_db_subnet_group" "this" {
  name       = "${var.nome}-airflow"
  subnet_ids = var.subnet_ids

  tags = var.tags
}

resource "aws_security_group" "banco" {
  name        = "${var.nome}-airflow-banco"
  description = "Banco de metadados do Airflow: entrada so das tarefas"
  vpc_id      = var.vpc_id

  tags = merge(var.tags, { Name = "${var.nome}-airflow-banco" })
}

resource "aws_vpc_security_group_ingress_rule" "banco_das_tarefas" {
  security_group_id            = aws_security_group.banco.id
  referenced_security_group_id = var.security_group_tarefas_id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}

# A senha vem do segredo airflow-banco-senha. O recurso efêmero não grava o valor
# no estado nem no plano, e password_wo também não.
ephemeral "aws_secretsmanager_secret_version" "banco_senha" {
  secret_id = var.segredos_arns["airflow-banco-senha"]

  # A senha entra na URL de conexão sem codificação e o RDS recusa alguns
  # símbolos: só letras e números, com 16 caracteres ou mais. A mensagem não
  # mostra o valor.
  lifecycle {
    postcondition {
      condition     = can(regex("^[A-Za-z0-9]{16,}$", self.secret_string))
      error_message = "O segredo airflow-banco-senha precisa ter só letras e números, com 16 caracteres ou mais."
    }
  }
}

# Os metadados (histórico de execuções) se refazem reexecutando as DAGs, então o
# banco não guarda snapshot final nem tem proteção contra exclusão.
resource "aws_db_instance" "this" {
  identifier = "${var.nome}-airflow"

  engine                 = "postgres"
  engine_version         = var.versao_postgres
  instance_class         = "db.t4g.micro"
  allocated_storage      = 20
  storage_type           = "gp3"
  storage_encrypted      = true
  multi_az               = false
  publicly_accessible    = false
  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [aws_security_group.banco.id]

  db_name             = "airflow"
  username            = "airflow"
  password_wo         = ephemeral.aws_secretsmanager_secret_version.banco_senha.secret_string
  password_wo_version = var.versao_senha_banco

  # 1 dia: o plano gratuito da conta recusou 7 (FreeTierRestrictionError, em
  # 2026-11-17). O limite exato do plano não consta na documentação lida.
  backup_retention_period    = 1
  auto_minor_version_upgrade = true
  deletion_protection        = false
  skip_final_snapshot        = true

  tags = var.tags
}

resource "aws_ecs_cluster" "this" {
  name = "${var.nome}-airflow"

  tags = var.tags
}

# Papéis de execução (puxam a imagem, gravam o log e leem os segredos que o bloco
# `secrets` injeta), um por task definition, para cada uma ler só os seus:
# o Airflow lê o banco, o JWT e a senha do admin, e a tarefa de teste lê só a chave do dbt.
locals {
  execucoes = {
    airflow = ["airflow-banco-senha", "airflow-jwt", "airflow-senha"]
    teste   = ["dbt-chave"]
  }
}

resource "aws_iam_role" "execucao" {
  for_each = local.execucoes

  name = "${var.nome}-airflow-execucao-${each.key}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "aws:SourceAccount" = local.conta } }
    }]
  })

  tags = var.tags
}

resource "aws_iam_role_policy_attachment" "execucao" {
  for_each = local.execucoes

  role       = aws_iam_role.execucao[each.key].name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "execucao_segredos" {
  for_each = local.execucoes

  name = "segredos"
  role = aws_iam_role.execucao[each.key].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = [for k in each.value : var.segredos_arns[k]]
    }]
  })
}

# Papel da tarefa do Airflow: dispara e acompanha a tarefa de teste, lê o log
# dela e abre sessão de ECS Exec (permissões do Session Manager, seção 7.4).
resource "aws_iam_role" "airflow" {
  name = "${var.nome}-airflow-tarefa"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "aws:SourceAccount" = local.conta } }
    }]
  })

  tags = var.tags
}

resource "aws_iam_role_policy" "airflow_ecs" {
  name = "disparar-tarefas"
  role = aws_iam_role.airflow.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = "ecs:RunTask"
        Resource = concat(
          ["${aws_ecs_task_definition.teste.arn_without_revision}:*"],
          [for familia in values(local.tarefas_do_fluxo) : "arn:aws:ecs:${local.regiao}:${local.conta}:task-definition/${familia}:*"],
        )
        Condition = {
          ArnEquals = { "ecs:cluster" = aws_ecs_cluster.this.arn }
        }
      },
      {
        # O reattach da DAG procura a tarefa já iniciada por startedBy.
        Effect   = "Allow"
        Action   = "ecs:ListTasks"
        Resource = "*"
        Condition = {
          ArnEquals = { "ecs:cluster" = aws_ecs_cluster.this.arn }
        }
      },
      {
        Effect   = "Allow"
        Action   = ["ecs:DescribeTasks", "ecs:StopTask"]
        Resource = "arn:aws:ecs:${local.regiao}:${local.conta}:task/${aws_ecs_cluster.this.name}/*"
      },
      {
        Effect   = "Allow"
        Action   = "ecs:DescribeTaskDefinition"
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = "iam:PassRole"
        # Só os papéis das tarefas (o de teste, os da extração e os do fluxo): o Airflow não passa o dele.
        Resource = [
          aws_iam_role.execucao["teste"].arn,
          "arn:aws:iam::${local.conta}:role/${var.nome}-extracao-*",
          "arn:aws:iam::${local.conta}:role/${var.nome}-fluxo-*",
        ]
        Condition = {
          StringEquals = { "iam:PassedToService" = "ecs-tasks.amazonaws.com" }
        }
      },
      {
        Effect   = "Allow"
        Action   = "logs:GetLogEvents"
        Resource = "arn:aws:logs:${local.regiao}:${local.conta}:log-group:${var.grupos_de_log["tarefas"]}:log-stream:*"
      },
    ]
  })
}

resource "aws_iam_role_policy" "airflow_ecs_exec" {
  name = "ecs-exec"
  role = aws_iam_role.airflow.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "ssmmessages:CreateControlChannel",
        "ssmmessages:CreateDataChannel",
        "ssmmessages:OpenControlChannel",
        "ssmmessages:OpenDataChannel",
      ]
      Resource = "*"
    }]
  })
}

# Três contêineres da mesma imagem. O scheduler migra o banco e só depois os
# outros dois sobem (dependsOn HEALTHY); sem o JWT igual nos dois lados o API
# server recusaria os tokens do scheduler.
resource "aws_ecs_task_definition" "airflow" {
  family                   = "${var.nome}-airflow"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 2048
  memory                   = 4096
  execution_role_arn       = aws_iam_role.execucao["airflow"].arn
  task_role_arn            = aws_iam_role.airflow.arn

  # x86_64 explícito: as imagens são construídas para essa arquitetura.
  runtime_platform {
    cpu_architecture        = "X86_64"
    operating_system_family = "LINUX"
  }

  container_definitions = jsonencode([
    {
      name             = "scheduler"
      image            = local.imagem_airflow
      essential        = true
      cpu              = 1024
      memory           = 2048
      command          = ["bash", "-c", "${local.exporta_conexao}; airflow db migrate && exec airflow scheduler"]
      environment      = local.ambiente_airflow
      secrets          = local.segredos_airflow
      logConfiguration = local.log_airflow
      healthCheck = {
        command     = ["CMD-SHELL", "${local.exporta_conexao}; airflow jobs check --job-type SchedulerJob --hostname \"$HOSTNAME\""]
        interval    = 30
        timeout     = 30
        retries     = 5
        startPeriod = 180
      }
    },
    {
      name             = "api-server"
      image            = local.imagem_airflow
      essential        = true
      cpu              = 512
      memory           = 1024
      command          = ["bash", "-c", "${local.exporta_conexao}; ${local.grava_senhas}; exec airflow api-server"]
      environment      = local.ambiente_airflow
      secrets          = local.segredos_api_server
      logConfiguration = local.log_airflow
      dependsOn        = [{ containerName = "scheduler", condition = "HEALTHY" }]
    },
    {
      name             = "dag-processor"
      image            = local.imagem_airflow
      essential        = true
      cpu              = 512
      memory           = 1024
      command          = ["bash", "-c", "${local.exporta_conexao}; exec airflow dag-processor"]
      environment      = local.ambiente_airflow
      secrets          = local.segredos_airflow
      logConfiguration = local.log_airflow
      dependsOn        = [{ containerName = "scheduler", condition = "HEALTHY" }]
    },
  ])

  tags = var.tags
}

# Tarefa de teste da T9: contêiner próprio, sem papel de tarefa (só consulta o
# Snowflake). A chave e a passphrase chegam pelo bloco `secrets`, extraídas do
# JSON do segredo dbt-chave por `arn:chave-json::`.
resource "aws_ecs_task_definition" "teste" {
  family                   = local.familia_teste
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.execucao["teste"].arn

  # x86_64 explícito: as imagens são construídas para essa arquitetura.
  runtime_platform {
    cpu_architecture        = "X86_64"
    operating_system_family = "LINUX"
  }

  container_definitions = jsonencode([
    {
      name      = "tarefa"
      image     = local.imagem_tarefas
      essential = true
      environment = [
        { name = "SNOWFLAKE_ACCOUNT", value = var.snowflake_conta },
        { name = "SNOWFLAKE_USER", value = var.snowflake_usuario },
        { name = "SNOWFLAKE_WAREHOUSE", value = var.snowflake_warehouse },
        { name = "SNOWFLAKE_ROLE", value = var.snowflake_papel },
      ]
      secrets = [
        { name = "DBT_CHAVE_PEM", valueFrom = "${var.segredos_arns["dbt-chave"]}:chave_privada_pem::" },
        { name = "DBT_CHAVE_PASSPHRASE", valueFrom = "${var.segredos_arns["dbt-chave"]}:passphrase::" },
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = var.grupos_de_log["tarefas"]
          "awslogs-region"        = local.regiao
          "awslogs-stream-prefix" = "ecs"
        }
      }
    },
  ])

  tags = var.tags
}

# Um serviço só. Com uma tarefa e o LocalExecutor, a atualização para a tarefa
# velha antes de subir a nova (mínimo 0%, máximo 100%), para não haver dois
# schedulers no mesmo banco.
resource "aws_ecs_service" "airflow" {
  name            = "airflow"
  cluster         = aws_ecs_cluster.this.id
  task_definition = aws_ecs_task_definition.airflow.arn
  desired_count   = var.desired_count
  launch_type     = "FARGATE"

  enable_execute_command             = true
  deployment_minimum_healthy_percent = 0
  deployment_maximum_percent         = 100

  # Imagem ausente ou contêiner que não sobe: o ECS para o deploy em vez de
  # reiniciar a tarefa sem fim (e cobrar Fargate).
  deployment_circuit_breaker {
    enable   = true
    rollback = false
  }

  network_configuration {
    subnets          = var.subnet_ids
    security_groups  = [var.security_group_tarefas_id]
    assign_public_ip = false
  }

  # As políticas e a regra do banco precisam existir antes da primeira tarefa.
  depends_on = [
    aws_iam_role_policy_attachment.execucao,
    aws_iam_role_policy.execucao_segredos,
    aws_iam_role_policy.airflow_ecs,
    aws_iam_role_policy.airflow_ecs_exec,
    aws_vpc_security_group_ingress_rule.banco_das_tarefas,
  ]

  tags = var.tags
}

output "imagem_tarefas" {
  description = "Imagem das tarefas por digest (repositório@digest), que as task definitions da extração e do fluxo usam."
  value       = local.imagem_tarefas
}

output "tag_das_imagens" {
  description = "Tag que escolheu as duas imagens: a trava tag_imagem ou a tag da imagem mais recente do Airflow."
  value       = local.tag_das_imagens
}

output "cluster" {
  description = "Nome do cluster ECS do Airflow."
  value       = aws_ecs_cluster.this.name
}

output "servico" {
  description = "Nome do serviço ECS do Airflow."
  value       = aws_ecs_service.airflow.name
}

output "familia_tarefa_teste" {
  description = "Família da task definition da tarefa de teste do Snowflake."
  value       = aws_ecs_task_definition.teste.family
}

output "banco_endereco" {
  description = "Endereço do banco de metadados do Airflow."
  value       = aws_db_instance.this.address
}

output "banco_classe" {
  description = "Classe da instância do banco de metadados do Airflow."
  value       = aws_db_instance.this.instance_class
}

output "ecs_exec_ligado" {
  description = "Diz se o ECS Exec está ligado no serviço do Airflow."
  value       = aws_ecs_service.airflow.enable_execute_command
}

output "conteineres_do_airflow" {
  description = "Nomes dos contêineres da task definition do Airflow."
  value       = [for c in jsondecode(aws_ecs_task_definition.airflow.container_definitions) : c.name]
}

output "tarefa_teste_segredos" {
  description = "Segredos injetados na tarefa de teste, por nome da variável, com o ARN de origem."
  value       = { for s in jsondecode(aws_ecs_task_definition.teste.container_definitions)[0].secrets : s.name => s.valueFrom }
}

output "tarefa_teste_ambiente" {
  description = "Nomes das variáveis de ambiente da tarefa de teste."
  value       = [for e in jsondecode(aws_ecs_task_definition.teste.container_definitions)[0].environment : e.name]
}

output "ambiente_do_airflow" {
  description = "Nomes das variáveis de ambiente do primeiro contêiner do Airflow."
  value       = [for e in jsondecode(aws_ecs_task_definition.airflow.container_definitions)[0].environment : e.name]
}

output "tarefas_desejadas" {
  description = "Quantidade de tarefas desejada no serviço do Airflow."
  value       = aws_ecs_service.airflow.desired_count
}

output "segredos_por_conteiner" {
  description = "Segredos injetados em cada contêiner do Airflow, por nome da variável, com o ARN de origem."
  value       = { for c in jsondecode(aws_ecs_task_definition.airflow.container_definitions) : c.name => { for s in c.secrets : s.name => s.valueFrom } }
}

output "ambiente_por_conteiner" {
  description = "Nomes das variáveis de ambiente de cada contêiner do Airflow."
  value       = { for c in jsondecode(aws_ecs_task_definition.airflow.container_definitions) : c.name => [for e in c.environment : e.name] }
}

output "dependencias_por_conteiner" {
  description = "Contêineres de que cada contêiner do Airflow depende para subir."
  value       = { for c in jsondecode(aws_ecs_task_definition.airflow.container_definitions) : c.name => try(c.dependsOn, []) }
}

# Depois do apply, o provedor devolve os contêineres em ordem alfabética
# (api-server, dag-processor, scheduler), então o scheduler se acha pelo nome e
# não pela posição.
locals {
  scheduler = one([for c in jsondecode(aws_ecs_task_definition.airflow.container_definitions) : c if c.name == "scheduler"])
}

output "comando_do_api_server" {
  description = "Comando do contêiner api-server, que grava o arquivo de senhas antes de subir."
  value       = one([for c in jsondecode(aws_ecs_task_definition.airflow.container_definitions) : c.command[2] if c.name == "api-server"])
}

output "imagem_por_conteiner" {
  description = "Imagem (repositório@digest) de cada contêiner do Airflow."
  value       = { for c in jsondecode(aws_ecs_task_definition.airflow.container_definitions) : c.name => c.image }
}

output "comando_do_scheduler" {
  description = "Comando que o contêiner do scheduler executa."
  value       = local.scheduler.command[2]
}

output "healthcheck_do_scheduler" {
  description = "Comando da verificação de saúde do scheduler."
  value       = local.scheduler.healthCheck.command[1]
}

output "tarefa_teste_ambiente_valores" {
  description = "Variáveis de ambiente da tarefa de teste, com o valor de cada uma."
  value       = { for e in jsondecode(aws_ecs_task_definition.teste.container_definitions)[0].environment : e.name => e.value }
}

output "segredos_por_papel_de_execucao" {
  description = "Nomes dos segredos que cada papel de execução pode ler."
  value       = local.execucoes
}

output "papeis_de_execucao" {
  description = "ARN de cada papel de execução do ECS, por tarefa."
  value       = { for k, r in aws_iam_role.execucao : k => r.arn }
}

# Réplica simulada da source 1: um RDS Postgres que faz o papel da réplica de leitura do core, mais a
# tarefa Fargate que o semeia. É fonte compartilhada, então tem estado próprio e fica fora dos ambientes
# (prefixo source1-replica-). Lê a VPC e as sub-redes do estado do prod, o ECR do estado da homologação e os
# security groups da extração do estado de prod e de homologação, tudo por terraform_remote_state. O ops/ambiente.sh liga e desliga:
# `ligada=false` destrói o RDS e mantém o segredo do mestre, o cluster e os papéis.
# O bucket do estado nasce de ops/bootstrap-estado.sh e entra por -backend-config:
#   terraform init -backend-config="bucket=zelo-tfstate-<conta>"

terraform {
  required_version = "~> 1.17.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.73.0"
    }
  }

  backend "s3" {
    key          = "source1-replica/terraform.tfstate"
    region       = "us-east-2"
    encrypt      = true
    use_lockfile = true
  }
}

# Adaptação de portfólio: a conta só acessa us-east-2 (plano global, seção 10).
provider "aws" {
  region = "us-east-2"

  default_tags {
    tags = {
      Projeto  = "zelo"
      Ambiente = "source1-replica"
    }
  }
}

data "aws_caller_identity" "atual" {}

data "aws_region" "atual" {}

# O RDS cobra por hora. Padrão desligado: o ops/ambiente.sh liga com ligada=true.
variable "ligada" {
  description = "Cria o RDS da réplica e a task definition do semeio. Falso destrói o RDS e mantém os nomes dos segredos."
  type        = bool
  default     = false
}

variable "usuario_mestre" {
  description = "Nome do usuário mestre do RDS, o dono do esquema que o semeio recria."
  type        = string
  default     = "mestre"
}

variable "versao_postgres" {
  description = "Versão principal do PostgreSQL do RDS, a mesma major da imagem do teste do semeio."
  type        = string
  default     = "18"
}

variable "tag_imagem_semeio" {
  description = "Trava opcional: tag da imagem das tarefas no ECR da homologação (hash de 12 caracteres do commit). Nula, o semeio usa a imagem mais recente que o deploy da homologação enviou."
  type        = string
  default     = null

  validation {
    condition     = var.tag_imagem_semeio == null || can(regex("^[0-9a-f]{12}$", var.tag_imagem_semeio))
    error_message = "tag_imagem_semeio é o hash de 12 caracteres do commit (a tag de homologacao-tarefas)."
  }
}

variable "versao_senha_mestre" {
  description = "Aumente para o RDS reaplicar a senha depois de trocar o valor do segredo source1-replica-mestre (argumento write-only)."
  type        = number
  default     = 1
}

data "terraform_remote_state" "prod" {
  backend = "s3"

  config = {
    bucket = "zelo-tfstate-${data.aws_caller_identity.atual.account_id}"
    key    = "prod/terraform.tfstate"
    region = "us-east-2"
  }
}

data "terraform_remote_state" "homologacao" {
  backend = "s3"

  config = {
    bucket = "zelo-tfstate-${data.aws_caller_identity.atual.account_id}"
    key    = "homologacao/terraform.tfstate"
    region = "us-east-2"
  }
}

locals {
  nome   = "source1-replica"
  regiao = data.aws_region.atual.region
  conta  = data.aws_caller_identity.atual.account_id

  # O try cobre o ambiente que ainda não aplicou a saída nova: sem o security group da extração, a regra
  # de entrada dele simplesmente não existe.
  grupos_da_extracao = { for k, e in {
    prod        = try(data.terraform_remote_state.prod.outputs.security_group_extracao_id, null)
    homologacao = try(data.terraform_remote_state.homologacao.outputs.security_group_extracao_id, null)
  } : k => e if e != null }

  vpc_id     = data.terraform_remote_state.prod.outputs.vpc_id
  subnet_ids = data.terraform_remote_state.prod.outputs.subnet_ids_privadas
  # O ECR da homologação, e não o de prod: a imagem chega a ele no merge na main, e a `prod-tarefas` só
  # recebe a imagem com a tag de produção. A VPC e as sub-redes seguem as de prod, onde o NAT está.
  repositorio_tarefas = data.terraform_remote_state.homologacao.outputs.airflow.repositorios["tarefas"]
}

# Só o nome do segredo do mestre nasce aqui: o desenvolvedor grava o valor fora do código, e ele
# sobrevive ao `ligada=false`. Os dois leitores nascem nos ambientes (prod-source1-leitor e
# homologacao-source1-leitor). Janela de recuperação 0, como a homologação.
module "segredos" {
  source = "../../modules/segredos"

  nome             = local.nome
  segredos         = ["mestre"]
  dias_recuperacao = 0
}

resource "aws_db_subnet_group" "this" {
  name       = local.nome
  subnet_ids = local.subnet_ids
}

# Só a extração alcança a réplica (a rede é o corte, como num primário real); o semeio entra porque recria
# o esquema. Por isso não há regra por CIDR.
resource "aws_security_group" "replica" {
  name        = "${local.nome}-banco"
  description = "Replica da source 1: entrada so da extracao e do semeio"
  vpc_id      = local.vpc_id

  tags = { Name = "${local.nome}-banco" }
}

resource "aws_vpc_security_group_ingress_rule" "da_extracao" {
  for_each = local.grupos_da_extracao

  security_group_id            = aws_security_group.replica.id
  referenced_security_group_id = each.value
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  description                  = "Extracao de ${each.key}"
}

resource "aws_vpc_security_group_ingress_rule" "do_semeio" {
  security_group_id            = aws_security_group.replica.id
  referenced_security_group_id = aws_security_group.semeio.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  description                  = "Semeio"
}

# O semeio não recebe conexão e sai pelo NAT de prod (imagem, segredos e log) e para o RDS.
resource "aws_security_group" "semeio" {
  name        = "${local.nome}-semeio"
  description = "Semeio da source 1: sem entrada, saida livre"
  vpc_id      = local.vpc_id

  tags = { Name = "${local.nome}-semeio" }
}

resource "aws_vpc_security_group_egress_rule" "semeio_saida" {
  security_group_id = aws_security_group.semeio.id
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

# A senha vem do segredo source1-replica-mestre. O recurso efêmero e o password_wo não gravam o valor
# no estado nem no plano.
ephemeral "aws_secretsmanager_secret_version" "mestre" {
  count = var.ligada ? 1 : 0

  secret_id = module.segredos.arns["mestre"]

  # O RDS recusa alguns símbolos na senha do mestre: só letras e números, com 16 caracteres ou mais.
  # A mensagem não mostra o valor.
  lifecycle {
    postcondition {
      condition     = can(regex("^[A-Za-z0-9]{16,}$", self.secret_string))
      error_message = "O segredo source1-replica-mestre precisa ter só letras e números, com 16 caracteres ou mais."
    }
  }
}

# Os dados se refazem da semente, então o RDS não guarda backup nem snapshot final.
resource "aws_db_instance" "replica" {
  count = var.ligada ? 1 : 0

  identifier = local.nome

  engine                 = "postgres"
  engine_version         = var.versao_postgres
  instance_class         = "db.t4g.micro"
  allocated_storage      = 20
  storage_type           = "gp3"
  storage_encrypted      = true
  multi_az               = false
  publicly_accessible    = false
  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [aws_security_group.replica.id]

  db_name             = "postgres"
  username            = var.usuario_mestre
  password_wo         = ephemeral.aws_secretsmanager_secret_version.mestre[0].secret_string
  password_wo_version = var.versao_senha_mestre

  backup_retention_period    = 0
  auto_minor_version_upgrade = true
  deletion_protection        = false
  skip_final_snapshot        = true
}

# Semeio: tarefa Fargate que recria o esquema e carrega o estado do gerador. O ops/semear-source1.sh a
# dispara com `--data`. A imagem é a mais recente que o deploy da homologação enviou (ou a tag travada em tag_imagem_semeio), fixada por digest na task definition.
resource "aws_ecs_cluster" "semeio" {
  name = "${local.nome}-semeio"
}

resource "aws_cloudwatch_log_group" "semeio" {
  name              = "/zelo/${local.nome}-semeio"
  retention_in_days = 30
}

# Os dois leitores nascem nos ambientes. Só são lidos quando o RDS existe, que é quando o semeio roda.
data "aws_secretsmanager_secret" "leitor" {
  for_each = var.ligada ? toset(["prod", "homologacao"]) : toset([])

  name = "${each.key}-source1-leitor"
}

data "aws_ecr_image" "tarefas" {
  count = var.ligada ? 1 : 0

  repository_name = split("/", local.repositorio_tarefas)[1]
  image_tag       = var.tag_imagem_semeio
  most_recent     = var.tag_imagem_semeio == null ? true : null
}

resource "aws_iam_role" "execucao" {
  name = "${local.nome}-semeio-execucao"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = { StringEquals = { "aws:SourceAccount" = local.conta } }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "execucao" {
  role       = aws_iam_role.execucao.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# O papel de execução lê só os três segredos que o bloco `secrets` injeta. O semeio não chama a AWS,
# então a tarefa fica sem papel próprio.
resource "aws_iam_role_policy" "execucao_segredos" {
  count = var.ligada ? 1 : 0

  name = "segredos"
  role = aws_iam_role.execucao.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = concat([module.segredos.arns["mestre"]], [for s in values(data.aws_secretsmanager_secret.leitor) : s.arn])
    }]
  })
}

resource "aws_ecs_task_definition" "semeio" {
  count = var.ligada ? 1 : 0

  family                   = "${local.nome}-semear"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 512
  memory                   = 1024
  execution_role_arn       = aws_iam_role.execucao.arn

  # x86_64 explícito: as imagens são construídas para essa arquitetura.
  runtime_platform {
    cpu_architecture        = "X86_64"
    operating_system_family = "LINUX"
  }

  container_definitions = jsonencode([
    {
      name       = "semeio"
      image      = "${local.repositorio_tarefas}@${data.aws_ecr_image.tarefas[0].image_digest}"
      essential  = true
      entryPoint = ["python", "task_semear_source1.py"]
      environment = [
        { name = "SOURCE1_HOST", value = aws_db_instance.replica[0].address },
        { name = "SOURCE1_MESTRE_USUARIO", value = var.usuario_mestre },
      ]
      # Os valores chegam só pelo ECS; o semeio os lê do ambiente e nunca os loga.
      secrets = [
        { name = "SOURCE1_MESTRE_SENHA", valueFrom = module.segredos.arns["mestre"] },
        { name = "SOURCE1_LEITOR_PROD_SENHA", valueFrom = data.aws_secretsmanager_secret.leitor["prod"].arn },
        { name = "SOURCE1_LEITOR_HOMOLOGACAO_SENHA", valueFrom = data.aws_secretsmanager_secret.leitor["homologacao"].arn },
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.semeio.name
          "awslogs-region"        = local.regiao
          "awslogs-stream-prefix" = "ecs"
        }
      }
    },
  ])

  depends_on = [aws_iam_role_policy.execucao_segredos]
}

output "ligada" {
  description = "Diz se o RDS da réplica existe."
  value       = var.ligada
}

output "endereco" {
  description = "Endereço do RDS da réplica, que o ops/ambiente.sh passa à extração de cada ambiente (nulo com a réplica desligada)."
  value       = one(aws_db_instance.replica[*].address)
}

output "semeio" {
  description = "Onde o ops/semear-source1.sh dispara a tarefa: cluster, família da task definition, sub-redes, security group e grupo de log (a família é nula com a réplica desligada)."
  value = {
    cluster        = aws_ecs_cluster.semeio.name
    familia        = one(aws_ecs_task_definition.semeio[*].family)
    subnets        = local.subnet_ids
    security_group = aws_security_group.semeio.id
    grupo_de_log   = aws_cloudwatch_log_group.semeio.name
  }
}

output "segredos_arns" {
  description = "ARN do segredo do mestre da réplica, por nome."
  value       = module.segredos.arns
}

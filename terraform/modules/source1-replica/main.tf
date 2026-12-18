# Réplica simulada da source 1 de um ambiente: um RDS Postgres que faz o papel da réplica de leitura do
# core, mais a tarefa Fargate (o semeio) que recria o esquema e o carrega. Cada ambiente (prod e
# homologacao) instancia o módulo na própria VPC, atrás do interruptor `replica_<ambiente>_ligada`: a
# réplica deixou de ser compartilhada. Desligado, o módulo some inteiro, e os segredos ficam na raiz do
# ambiente, com o nome mantido.
#
# O módulo só injeta o contrato de variáveis do semeio (SOURCE1_HOST, SOURCE1_MESTRE_USUARIO,
# SOURCE1_MESTRE_SENHA, SOURCE1_AMBIENTE e SOURCE1_LEITOR_SENHA). O código do semeio não é daqui.
# Só a extração do mesmo ambiente alcança o banco, pelo security group dela, e nunca por CIDR.

variable "nome" {
  description = "Ambiente dono da réplica (prod ou homologacao). É o prefixo de todos os recursos e o valor de SOURCE1_AMBIENTE."
  type        = string

  validation {
    condition     = contains(["prod", "homologacao"], var.nome)
    error_message = "nome é o ambiente dono da réplica: prod ou homologacao."
  }
}

variable "vpc_id" {
  description = "VPC do ambiente, onde ficam o RDS e o semeio."
  type        = string
}

variable "subnet_ids" {
  description = "Sub-redes privadas do ambiente, para o grupo de sub-redes do RDS e para a tarefa do semeio."
  type        = list(string)
}

variable "security_group_extracao_id" {
  description = "Security group da extração do mesmo ambiente, o único (além do semeio) que a réplica aceita na 5432."
  type        = string
}

variable "segredo_mestre_arn" {
  description = "ARN do segredo da senha do usuário mestre (só letras e números, 16 caracteres ou mais). O valor é gravado pelo desenvolvedor."
  type        = string
}

variable "segredo_leitor_arn" {
  description = "ARN do segredo da senha do leitor do mesmo ambiente, que o semeio cria como papel do banco."
  type        = string
}

variable "repositorio_tarefas" {
  description = "URL do repositório ECR das tarefas, de onde vem a imagem do semeio (a CI só envia imagem ao da homologação)."
  type        = string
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

variable "versao_senha_mestre" {
  description = "Aumente para o RDS reaplicar a senha depois de trocar o valor do segredo do mestre (argumento write-only)."
  type        = number
  default     = 1
}

variable "tag_imagem_semeio" {
  description = "Trava opcional: tag da imagem das tarefas no ECR (hash de 12 caracteres do commit). Nula, o semeio usa a imagem mais recente do repositório."
  type        = string
  default     = null

  validation {
    condition     = var.tag_imagem_semeio == null || can(regex("^[0-9a-f]{12}$", var.tag_imagem_semeio))
    error_message = "tag_imagem_semeio é o hash de 12 caracteres do commit (a tag do repositório de tarefas)."
  }
}

data "aws_caller_identity" "atual" {}

data "aws_region" "atual" {}

locals {
  prefixo = "${var.nome}-source1-replica"
  regiao  = data.aws_region.atual.region
  conta   = data.aws_caller_identity.atual.account_id
}

resource "aws_db_subnet_group" "this" {
  name       = local.prefixo
  subnet_ids = var.subnet_ids
}

# Só a extração alcança a réplica (a rede é o corte, como num primário real); o semeio entra porque recria
# o esquema. Por isso não há regra por CIDR.
resource "aws_security_group" "replica" {
  name        = "${local.prefixo}-banco"
  description = "Replica da source 1: entrada so da extracao e do semeio"
  vpc_id      = var.vpc_id

  tags = { Name = "${local.prefixo}-banco" }
}

resource "aws_vpc_security_group_ingress_rule" "da_extracao" {
  security_group_id            = aws_security_group.replica.id
  referenced_security_group_id = var.security_group_extracao_id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  description                  = "Extracao de ${var.nome}"
}

resource "aws_vpc_security_group_ingress_rule" "do_semeio" {
  security_group_id            = aws_security_group.replica.id
  referenced_security_group_id = aws_security_group.semeio.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  description                  = "Semeio"
}

# O semeio não recebe conexão e sai pelo NAT do ambiente (imagem, segredos e log) e para o RDS.
resource "aws_security_group" "semeio" {
  name        = "${local.prefixo}-semeio"
  description = "Semeio da source 1: sem entrada, saida livre"
  vpc_id      = var.vpc_id

  tags = { Name = "${local.prefixo}-semeio" }
}

resource "aws_vpc_security_group_egress_rule" "semeio_saida" {
  security_group_id = aws_security_group.semeio.id
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

# O recurso efêmero e o password_wo não gravam o valor da senha no estado nem no plano.
ephemeral "aws_secretsmanager_secret_version" "mestre" {
  secret_id = var.segredo_mestre_arn

  # O RDS recusa alguns símbolos na senha do mestre: só letras e números, com 16 caracteres ou mais.
  # A mensagem não mostra o valor.
  lifecycle {
    postcondition {
      condition     = can(regex("^[A-Za-z0-9]{16,}$", self.secret_string))
      error_message = "O segredo source1-mestre do ambiente precisa ter só letras e números, com 16 caracteres ou mais."
    }
  }
}

# Os dados se refazem da semente, então o RDS não guarda backup nem snapshot final.
resource "aws_db_instance" "replica" {
  identifier = local.prefixo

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
  password_wo         = ephemeral.aws_secretsmanager_secret_version.mestre.secret_string
  password_wo_version = var.versao_senha_mestre

  backup_retention_period    = 0
  auto_minor_version_upgrade = true
  deletion_protection        = false
  skip_final_snapshot        = true
}

# Semeio: tarefa Fargate que recria o esquema e carrega o estado do gerador. A imagem é a mais recente
# do repositório (ou a tag travada em tag_imagem_semeio), fixada por digest na task definition.
resource "aws_ecs_cluster" "semeio" {
  name = "${local.prefixo}-semeio"
}

resource "aws_cloudwatch_log_group" "semeio" {
  name              = "/zelo/${local.prefixo}-semeio"
  retention_in_days = 30
}

data "aws_ecr_image" "tarefas" {
  repository_name = split("/", var.repositorio_tarefas)[1]
  image_tag       = var.tag_imagem_semeio
  most_recent     = var.tag_imagem_semeio == null ? true : null
}

resource "aws_iam_role" "execucao" {
  name = "${local.prefixo}-semeio-execucao"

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

# O papel de execução lê só os dois segredos do próprio ambiente que o bloco `secrets` injeta: o do mestre
# e o do leitor. Nenhum segredo de outro ambiente entra aqui. O semeio não chama a AWS, então a tarefa
# fica sem papel próprio.
resource "aws_iam_role_policy" "execucao_segredos" {
  name = "segredos"
  role = aws_iam_role.execucao.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = [var.segredo_mestre_arn, var.segredo_leitor_arn]
    }]
  })
}

resource "aws_ecs_task_definition" "semeio" {
  family                   = "${local.prefixo}-semear"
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
      image      = "${var.repositorio_tarefas}@${data.aws_ecr_image.tarefas.image_digest}"
      essential  = true
      entryPoint = ["python", "task_semear_source1.py"]
      environment = [
        { name = "SOURCE1_HOST", value = aws_db_instance.replica.address },
        { name = "SOURCE1_MESTRE_USUARIO", value = var.usuario_mestre },
        { name = "SOURCE1_AMBIENTE", value = var.nome },
      ]
      # Os valores chegam só pelo ECS; o semeio os lê do ambiente e nunca os loga.
      secrets = [
        { name = "SOURCE1_MESTRE_SENHA", valueFrom = var.segredo_mestre_arn },
        { name = "SOURCE1_LEITOR_SENHA", valueFrom = var.segredo_leitor_arn },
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

output "endereco" {
  description = "Endereço do RDS da réplica, que a raiz passa à extração do mesmo ambiente."
  value       = aws_db_instance.replica.address
}

output "semeio" {
  description = "Onde o roteiro de semeio dispara a tarefa: cluster, família da task definition, sub-redes, security group e grupo de log."
  value = {
    cluster        = aws_ecs_cluster.semeio.name
    familia        = aws_ecs_task_definition.semeio.family
    subnets        = var.subnet_ids
    security_group = aws_security_group.semeio.id
    grupo_de_log   = aws_cloudwatch_log_group.semeio.name
  }
}

# As saídas abaixo existem para os testes das raízes, que só enxergam as saídas de um módulo, como nas
# saídas do módulo extracao. O teste do módulo lê os recursos direto.
output "banco" {
  description = "Propriedades do RDS que o teste confere: identificador, multi-AZ, tipo de armazenamento, acesso público, criptografia, backup, snapshot final, proteção, motor, versão, classe, armazenamento e se a senha foi gravada no plano."
  value = {
    identificador       = aws_db_instance.replica.identifier
    multi_az            = aws_db_instance.replica.multi_az
    tipo_armazenamento  = aws_db_instance.replica.storage_type
    publico             = aws_db_instance.replica.publicly_accessible
    criptografado       = aws_db_instance.replica.storage_encrypted
    retencao_backup     = aws_db_instance.replica.backup_retention_period
    pula_snapshot_final = aws_db_instance.replica.skip_final_snapshot
    protegido           = aws_db_instance.replica.deletion_protection
    motor               = aws_db_instance.replica.engine
    versao              = aws_db_instance.replica.engine_version
    classe              = aws_db_instance.replica.instance_class
    armazenamento_gb    = aws_db_instance.replica.allocated_storage
    senha_no_plano      = nonsensitive(aws_db_instance.replica.password != null)
    versao_senha        = aws_db_instance.replica.password_wo_version
  }
}

output "imagem" {
  description = "Como o semeio escolhe a imagem: a tag travada (nula sem trava) e se usa a mais recente do repositório."
  value = {
    tag          = data.aws_ecr_image.tarefas.image_tag
    mais_recente = data.aws_ecr_image.tarefas.most_recent
  }
}

output "regras_de_entrada" {
  description = "Regras de entrada do security group da réplica, por origem: o security group de origem, o CIDR (sempre nulo) e as portas."
  value = {
    for k, r in {
      da_extracao = aws_vpc_security_group_ingress_rule.da_extracao
      do_semeio   = aws_vpc_security_group_ingress_rule.do_semeio
      } : k => {
      grupo_de_origem = r.referenced_security_group_id
      cidr            = r.cidr_ipv4
      porta_de        = r.from_port
      porta_ate       = r.to_port
    }
  }
}

output "ambiente" {
  description = "Variáveis de ambiente em texto da tarefa do semeio, por nome."
  value       = { for e in jsondecode(aws_ecs_task_definition.semeio.container_definitions)[0].environment : e.name => e.value }
}

output "segredos" {
  description = "Segredos que o bloco secrets da tarefa do semeio injeta, por nome da variável."
  value       = { for s in jsondecode(aws_ecs_task_definition.semeio.container_definitions)[0].secrets : s.name => s.valueFrom }
}

output "definicao_do_conteiner" {
  description = "JSON do contêiner da task definition do semeio, para conferir que nenhum valor de segredo entra nele."
  value       = aws_ecs_task_definition.semeio.container_definitions
}

output "segredos_do_papel_de_execucao" {
  description = "ARNs que a política do papel de execução do semeio pode ler."
  value       = toset(flatten([for st in jsondecode(aws_iam_role_policy.execucao_segredos.policy).Statement : st.Resource]))
}

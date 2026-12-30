# Ambiente de produção (ADR 0016). O bucket do estado nasce de
# ops/bootstrap-estado.sh e entra por -backend-config:
#   terraform init -backend-config="bucket=zelo-tfstate-<conta>"
# A VPC e o NAT ficam neste estado. A homologação tem os dela.

terraform {
  required_version = "~> 1.17.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.73.0"
    }
  }

  backend "s3" {
    key          = "prod/terraform.tfstate"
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
      Ambiente = "prod"
    }
  }
}

data "aws_caller_identity" "atual" {}

data "aws_region" "atual" {}

locals {
  nome = "prod"
  # O nome do bucket é único no mundo: o sufixo é a conta.
  sufixo = data.aws_caller_identity.atual.account_id
}

# O NAT cobra por hora (US$ 0,045 em Ohio). Padrão desligado: liga só para usar.
#   terraform apply -var nat_prod_ligado=true    # antes de trabalhar
#   terraform apply -var nat_prod_ligado=false   # ao terminar
# O resto da base (VPC, buckets, segredos, logs) fica ligado, porque os buckets
# com Object Lock não se destroem.
variable "nat_prod_ligado" {
  description = "Liga o NAT da produção. O endereço IPv4 fica alocado de qualquer forma."
  type        = bool
  default     = false
}

module "rede" {
  source = "../../modules/rede"

  nome       = local.nome
  nat_ligado = var.nat_prod_ligado
}

# Os segredos da etapa 0, o JWT do Airflow (a mesma chave no scheduler e no
# API server, exigência da configuração do Airflow 3.3.2), a chave do HMAC da
# extração (texto puro; só o papel de execução da extração a lê) e o par de chaves
# de cada usuário de serviço do fluxo (JSON com chave_privada_pem e passphrase, como o dbt-chave).
# Só o nome nasce aqui: o desenvolvedor grava o valor fora do código. O source1-leitor é a senha do usuário
# somente leitura da réplica da source 1 (a tarefa de extração a injeta quando a extração da source 1 existir),
# e o source1-mestre é a do dono do esquema da réplica, que só o RDS e o semeio leem.
module "segredos" {
  source = "../../modules/segredos"

  nome     = local.nome
  segredos = ["dbt-chave", "airflow-banco-senha", "airflow-jwt", "airflow-senha", "hmac-chave", "qualidade-chave", "elimina-hmac-chave", "mes-fechado-chave", "source1-leitor", "source1-mestre"]
}

# Retenção de 5 anos (1827 dias), premissa 🧭.
module "observabilidade" {
  source = "../../modules/observabilidade"

  nome          = local.nome
  retencao_dias = 1827
}

# Airflow (T9). Apply em fases: 1) airflow_prod_ligado=false cria os segredos, e o
# desenvolvedor grava os valores; 2) airflow_prod_ligado=true cria RDS, cluster e
# papéis, com o serviço em 0 (o ECR é sempre ligado); 3) depois do push das imagens,
# airflow_servico_prod_ligado=true sobe o serviço. O RDS e o Fargate cobram por hora.
variable "airflow_prod_ligado" {
  description = "Cria o Airflow (RDS, cluster, papéis e task definitions). Os segredos precisam ter valor antes."
  type        = bool
  default     = false
}

variable "airflow_servico_prod_ligado" {
  description = "Sobe o serviço do Airflow (1 tarefa). Exige airflow_prod_ligado, que já exige as duas imagens enviadas pela CI ao ECR."
  type        = bool
  default     = false

  # A imagem (ECR), os segredos, os logs, o ECS Exec e o Snowflake saem todos
  # pelo NAT: sem ele a tarefa não inicia e o ECS tenta de novo.
  validation {
    condition     = !var.airflow_servico_prod_ligado || (var.airflow_prod_ligado && var.nat_prod_ligado)
    error_message = "airflow_servico_prod_ligado exige airflow_prod_ligado e nat_prod_ligado."
  }
}

variable "snowflake_conta" {
  description = "Identificador da conta do Snowflake (organização-conta), dado pelo desenvolvedor depois de abrir a conta."
  type        = string
  default     = ""

  validation {
    condition     = !var.airflow_prod_ligado || length(var.snowflake_conta) > 0
    error_message = "Com airflow_prod_ligado, informe snowflake_conta."
  }
}

# Para trocar a senha do banco: grave o novo valor no segredo airflow-banco-senha
# e some 1 aqui. O RDS reaplica a senha, e o serviço precisa reiniciar para ler
# o valor novo (desired_count 0 e depois 1, ou um novo deploy forçado).
variable "airflow_versao_senha_banco" {
  description = "Versão da senha do banco do Airflow. Aumente depois de trocar o valor do segredo."
  type        = number
  default     = 1
}

# O ECR saiu do módulo airflow: quem já tinha o Airflow ligado mantém os repositórios e as imagens.
moved {
  from = module.airflow[0].aws_ecr_repository.this
  to   = module.ecr.aws_ecr_repository.this
}

moved {
  from = module.airflow[0].aws_ecr_lifecycle_policy.this
  to   = module.ecr.aws_ecr_lifecycle_policy.this
}

# ECR sempre ligado, fora do `count` do Airflow: o `desligar` destrói o Airflow e mantém as imagens.
# A CI envia as imagens com o hash do commit como tag, e o Airflow só as referencia por digest.
module "ecr" {
  source = "../../modules/ecr"

  nome = local.nome
}

variable "tag_imagem" {
  description = "Trava opcional: tag das imagens no ECR (hash curto do commit). Nula, o Terraform usa a imagem mais recente do repositório do Airflow e as tarefas usam a mesma tag dela."
  type        = string
  default     = null
}

module "airflow" {
  source = "../../modules/airflow"
  count  = var.airflow_prod_ligado ? 1 : 0

  nome                       = local.nome
  vpc_id                     = module.rede.vpc_id
  subnet_ids                 = module.rede.subnet_ids_privadas
  security_group_tarefas_id  = module.rede.security_group_tarefas_id
  security_group_extracao_id = module.rede.security_group_extracao_id
  segredos_arns              = module.segredos.arns
  grupos_de_log              = module.observabilidade.grupos_de_log
  repositorios_ecr           = module.ecr.repositorios
  tag_imagem                 = var.tag_imagem
  desired_count              = var.airflow_servico_prod_ligado ? 1 : 0
  versao_senha_banco         = var.airflow_versao_senha_banco
}

# Entrada: sem Object Lock, com expiração de 7 dias (ADR 0014, premissa 🧭).
module "bucket_entrada" {
  source = "../../modules/bucket-simples"

  bucket         = "zelo-${local.nome}-entrada-${local.sufixo}"
  expiracao_dias = 7
}

# Bruta e mês fechado: Object Lock em GOVERNANCE por 5 anos (ADR 0016).
module "bucket_bruta" {
  source = "../../modules/bucket-travado"

  bucket = "zelo-${local.nome}-bruta-${local.sufixo}"
}

# O mês fechado não tem retenção padrão (ADR 0011): o pipeline trava cada objeto depois de conferir a
# contagem, para um unload que falha pela metade não ficar preso por 5 anos.
module "bucket_mes_fechado" {
  source = "../../modules/bucket-travado"

  bucket               = "zelo-${local.nome}-mes-fechado-${local.sufixo}"
  retencao_padrao_anos = null
}

# Mapa de identificadores: sem Object Lock (eliminar um titular é reescrever o
# arquivo) e sem expiração. Só o papel da extração o grava; o agente de IA o lê (módulo leitura_ia).
module "bucket_mapa" {
  source = "../../modules/bucket-simples"

  bucket = "zelo-${local.nome}-mapa-${local.sufixo}"
}

# Rejeitados por CPF malformado, com o HMAC como evidência: sem Object Lock e com
# expiração de 60 dias, o teto do HMAC (security design, seção 4.4).
module "bucket_rejeitados" {
  source = "../../modules/bucket-simples"

  bucket         = "zelo-${local.nome}-rejeitados-${local.sufixo}"
  expiracao_dias = 60
}

# Tarefa de extração da T5. Usa a imagem das tarefas, que o módulo airflow monta, então só existe com o Airflow ligado.
module "extracao" {
  source = "../../modules/extracao"
  count  = var.airflow_prod_ligado ? 1 : 0

  nome                       = local.nome
  imagem                     = module.airflow[0].imagem_tarefas
  grupo_de_log               = module.observabilidade.grupos_de_log["tarefas"]
  segredo_hmac_arn           = module.segredos.arns["hmac-chave"]
  segredo_source1_leitor_arn = module.segredos.arns["source1-leitor"]
  source1_host               = one(module.source1_replica[*].endereco)
  buckets = {
    bruta      = { bucket = module.bucket_bruta.bucket, arn = module.bucket_bruta.arn }
    rejeitados = { bucket = module.bucket_rejeitados.bucket, arn = module.bucket_rejeitados.arn }
    mapa       = { bucket = module.bucket_mapa.bucket, arn = module.bucket_mapa.arn }
  }
}

# Réplica da source 1 de prod (RDS e semeio), na VPC de prod. O RDS cobra por hora e conta no limite de 2
# instâncias RDS do plano gratuito, então nasce desligada: o ops/ambiente.sh liga com
# replica_prod_ligada=true. Desligada, o RDS, o semeio e as regras somem, e os segredos ficam.
variable "replica_prod_ligada" {
  description = "Cria a réplica da source 1 de prod (RDS, security groups e semeio). Os segredos source1-mestre e source1-leitor precisam ter valor antes."
  type        = bool
  default     = false
}

# A CI só envia imagem ao ECR da homologação (no merge na main), então o semeio de prod usa a imagem das
# tarefas de lá. O data fica atrás do mesmo interruptor da réplica, para o plano sem réplica não depender
# do repositório da homologação.
data "aws_ecr_repository" "tarefas_da_homologacao" {
  count = var.replica_prod_ligada ? 1 : 0

  name = "homologacao-tarefas"
}

# Para trocar a senha do mestre: grave o novo valor no segredo source1-mestre e some 1 aqui. O RDS reaplica a
# senha (argumento write-only).
variable "source1_versao_senha_mestre" {
  description = "Versão da senha do mestre da réplica de prod. Aumente depois de trocar o valor do segredo source1-mestre."
  type        = number
  default     = 1
}

variable "source1_tag_imagem_semeio" {
  description = "Trava opcional: tag da imagem das tarefas no ECR da homologação (hash de 12 caracteres do commit). Nula, o semeio usa a imagem mais recente."
  type        = string
  default     = null
}

module "source1_replica" {
  source = "../../modules/source1-replica"
  count  = var.replica_prod_ligada ? 1 : 0

  nome                       = local.nome
  vpc_id                     = module.rede.vpc_id
  subnet_ids                 = module.rede.subnet_ids_privadas
  security_group_extracao_id = module.rede.security_group_extracao_id
  segredo_mestre_arn         = module.segredos.arns["source1-mestre"]
  segredo_leitor_arn         = module.segredos.arns["source1-leitor"]
  repositorio_tarefas        = data.aws_ecr_repository.tarefas_da_homologacao[0].repository_url
  versao_senha_mestre        = var.source1_versao_senha_mestre
  tag_imagem_semeio          = var.source1_tag_imagem_semeio
}

# Usuário IAM que o Snowflake usa, pela chave de acesso do stage, para ler a bruta e rejeitados/ pela tabela
# externa (ADR 0005, ti-32). A chave vai ao estado deste Terraform, e a raiz do Snowflake a lê de lá.
module "leitura_snowflake" {
  source = "../../modules/leitura-snowflake"

  nome        = local.nome
  buckets_arn = [module.bucket_bruta.arn, module.bucket_rejeitados.arn]
}

# Usuário IAM que o Snowflake usa para gravar o mês fechado no bucket final pelo `COPY INTO <location>` (ADR 0011, ti-33).
module "escrita_snowflake" {
  source = "../../modules/escrita-snowflake"

  nome       = local.nome
  bucket_arn = module.bucket_mes_fechado.arn
}

# Usuário IAM só de leitura do agente de IA, para os MCPs (security design, seção 8.1). A chave vai ao estado
# deste Terraform, e o desenvolvedor a lê pelo output sensível `chave_ia`, fora da sessão da IA. A entrada, o
# mapa e o mês fechado são lidos por inteiro porque o dado é sintético: com dado real, esvazie
# `buckets_inteiros_arn` e reaplique.
module "leitura_ia" {
  source = "../../modules/leitura-ia-aws"

  nome                 = local.nome
  buckets_dlt_arn      = [module.bucket_bruta.arn, module.bucket_rejeitados.arn]
  buckets_inteiros_arn = [module.bucket_mes_fechado.arn, module.bucket_entrada.arn, module.bucket_mapa.arn]
  buckets_negados_arn  = ["arn:aws:s3:::zelo-tfstate-${local.sufixo}"]
  grupos_de_log_arn    = [for g in module.observabilidade.grupos_de_log : "arn:aws:logs:${data.aws_region.atual.region}:${data.aws_caller_identity.atual.account_id}:log-group:${g}"]
}

output "chave_ia" {
  description = "Chave de acesso (id e segredo) do usuário só de leitura do agente de IA. Leia com terraform output fora da sessão da IA e exporte só ao processo do MCP."
  value       = module.leitura_ia.chave
  sensitive   = true
}

output "chaves_snowflake" {
  description = "Chaves de acesso dos usuários que o Snowflake usa nos stages, por função (leitura e escrita), cada uma com id e segredo. A raiz do Snowflake as lê deste estado."
  value = {
    leitura = module.leitura_snowflake.chave
    escrita = module.escrita_snowflake.chave
  }
  sensitive = true
}

# As tarefas do fluxo (Soda, dbt, eliminação do HMAC e mês fechado). Usam a imagem das tarefas, que o
# módulo airflow monta, então só existem com o Airflow ligado.
module "fluxo" {
  source = "../../modules/fluxo"
  count  = var.airflow_prod_ligado ? 1 : 0

  nome                = local.nome
  imagem              = module.airflow[0].imagem_tarefas
  grupo_de_log        = module.observabilidade.grupos_de_log["tarefas"]
  segredos_arns       = module.segredos.arns
  snowflake_conta     = var.snowflake_conta
  snowflake_banco     = "ZELO_PROD"
  snowflake_warehouse = "ZELO_PROD_XS"
  bucket_mes_fechado  = { bucket = module.bucket_mes_fechado.bucket, arn = module.bucket_mes_fechado.arn }
}

output "usuarios_snowflake_arn" {
  description = "ARN dos usuários IAM de leitura e de escrita que o Snowflake usa nos stages."
  value = {
    leitura = module.leitura_snowflake.usuario_arn
    escrita = module.escrita_snowflake.usuario_arn
  }
}

output "buckets" {
  description = "Nome de cada bucket do fluxo, por camada."
  value = {
    entrada     = module.bucket_entrada.bucket
    bruta       = module.bucket_bruta.bucket
    mes_fechado = module.bucket_mes_fechado.bucket
    mapa        = module.bucket_mapa.bucket
    rejeitados  = module.bucket_rejeitados.bucket
  }
}

output "vpc_id" {
  description = "Identificador da VPC de produção."
  value       = module.rede.vpc_id
}

output "nat_ligado" {
  description = "Diz se o NAT gateway está ligado."
  value       = var.nat_prod_ligado
}

output "subnet_ids_privadas" {
  description = "Identificadores das subnets privadas de produção."
  value       = module.rede.subnet_ids_privadas
}

output "security_group_extracao_id" {
  description = "Grupo de segurança da extração, o único que a réplica da source 1 de prod aceita na 5432."
  value       = module.rede.security_group_extracao_id
}

output "semeio" {
  description = "Onde o roteiro de semeio dispara a tarefa: cluster, família da task definition, sub-redes, security group e grupo de log. Nulo com a réplica desligada."
  value       = one(module.source1_replica[*].semeio)
}

output "segredos_arns" {
  description = "ARN de cada segredo de produção."
  value       = module.segredos.arns
}

output "grupos_de_log" {
  description = "Nome de cada grupo de log de produção."
  value       = module.observabilidade.grupos_de_log
}

output "airflow" {
  description = "Estado do Airflow de produção: interruptor, repositórios ECR, cluster e serviço (nulos com o Airflow desligado)."
  value = {
    ligado       = var.airflow_prod_ligado
    repositorios = module.ecr.repositorios
    cluster      = one(module.airflow[*].cluster)
    servico      = one(module.airflow[*].servico)
  }
}

output "fluxo" {
  description = "Famílias das task definitions do fluxo, ou nulo com o Airflow desligado."
  value       = one(module.fluxo[*].familias)
}

output "disparo_do_fluxo" {
  description = "Onde disparar à mão uma tarefa do fluxo: as famílias, o cluster, as sub-redes, o security group das tarefas e o grupo de log. Nulo com o Airflow desligado."
  value = length(module.fluxo) == 0 ? null : {
    familias       = module.fluxo[0].familias
    cluster        = module.airflow[0].cluster
    subnets        = module.rede.subnet_ids_privadas
    security_group = module.rede.security_group_tarefas_id
    grupo_de_log   = module.observabilidade.grupos_de_log["tarefas"]
  }
}

output "extracao" {
  description = "Onde disparar a extração: a família da sintética e a da source 1, mais o cluster, as sub-redes, o security group da extração e o grupo de log da source 1. Tudo nulo com o Airflow desligado."
  value = {
    familia         = one(module.extracao[*].familia)
    familia_source1 = one(module.extracao[*].source1.familia)
    cluster         = one(module.airflow[*].cluster)
    subnets         = length(module.extracao) == 0 ? null : module.rede.subnet_ids_privadas
    security_group  = length(module.extracao) == 0 ? null : module.rede.security_group_extracao_id
    grupo_de_log    = length(module.extracao) == 0 ? null : module.observabilidade.grupos_de_log["tarefas"]
  }
}

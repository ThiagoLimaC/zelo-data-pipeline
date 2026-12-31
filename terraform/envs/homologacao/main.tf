# Ambiente de homologação (ADR 0016): espelha a produção com os mesmos módulos, para o teste
# real do fluxo valer para prod. Tem Object Lock em GOVERNANCE com retenção curta (7 dias), Airflow,
# e as task definitions, cada um atrás do seu interruptor, como em prod (o ECR fica sempre ligado). Tem VPC,
# NAT e IP próprios, pelo mesmo módulo rede de prod, e não lê o estado nem a rede de prod.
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
    key          = "homologacao/terraform.tfstate"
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
      Ambiente = "homologacao"
    }
  }
}

data "aws_caller_identity" "atual" {}

data "aws_region" "atual" {}

# O NAT da homologação cobra por hora e fica desligado por padrão. O endereço IPv4 fica alocado de
# qualquer forma, para o IP não mudar a cada ciclo.
variable "nat_homologacao_ligado" {
  description = "Liga o NAT da homologação e a rota de saída das sub-redes privadas por ele."
  type        = bool
  default     = false
}

# Airflow, como em prod: 1) airflow_homologacao_ligado=false cria os segredos, e o desenvolvedor grava os
# valores; 2) airflow_homologacao_ligado=true cria RDS, cluster e papéis, com o serviço em 0 (o ECR é sempre
# ligado); 3) depois do push das imagens, airflow_servico_homologacao_ligado=true sobe o serviço. O RDS e o
# Fargate cobram por hora.
variable "airflow_homologacao_ligado" {
  description = "Cria o Airflow da homologação (RDS, cluster, papéis e task definitions). Os segredos precisam ter valor antes."
  type        = bool
  default     = false
}

variable "airflow_servico_homologacao_ligado" {
  description = "Sobe o serviço do Airflow da homologação (1 tarefa). Exige airflow_homologacao_ligado, que já exige as duas imagens enviadas pela CI ao ECR."
  type        = bool
  default     = false

  # A imagem (ECR), os segredos, os logs, o ECS Exec e o Snowflake saem todos pelo NAT da
  # homologação: sem ele a tarefa não inicia e o ECS tenta de novo.
  validation {
    condition     = !var.airflow_servico_homologacao_ligado || (var.airflow_homologacao_ligado && var.nat_homologacao_ligado)
    error_message = "airflow_servico_homologacao_ligado exige airflow_homologacao_ligado e nat_homologacao_ligado."
  }
}

variable "snowflake_conta" {
  description = "Identificador da conta do Snowflake (organização-conta), o mesmo da produção."
  type        = string
  default     = ""

  validation {
    condition     = !var.airflow_homologacao_ligado || length(var.snowflake_conta) > 0
    error_message = "Com airflow_homologacao_ligado, informe snowflake_conta."
  }
}

variable "airflow_versao_senha_banco" {
  description = "Versão da senha do banco do Airflow. Aumente depois de trocar o valor do segredo airflow-banco-senha."
  type        = number
  default     = 1
}

locals {
  nome   = "homologacao"
  sufixo = data.aws_caller_identity.atual.account_id

  # Retenção curta do Object Lock, premissa 🧭: o teste real não pode prender o bucket por 5 anos.
  # Vale para a bruta (padrão do bucket) e para o mês fechado (RETENCAO_DIAS, por objeto).
  # Não confundir com a retenção de logs da observabilidade, que é outra.
  retencao_dias = 7
}

module "rede" {
  source = "../../modules/rede"

  nome       = local.nome
  nat_ligado = var.nat_homologacao_ligado
  # Faixa própria, sem sobrepor a VPC de prod (10.0.0.0/16).
  cidr_vpc       = "10.1.0.0/16"
  cidr_publica   = "10.1.0.0/24"
  cidrs_privadas = ["10.1.10.0/24", "10.1.11.0/24"]
}

# Os mesmos segredos da produção (o Airflow e o fluxo leem todos). Só o nome nasce aqui: o
# desenvolvedor grava o valor fora do código. Janela de recuperação 0, como a homologação
# se desfaz.
module "segredos" {
  source = "../../modules/segredos"

  nome             = local.nome
  segredos         = ["dbt-chave", "airflow-banco-senha", "airflow-jwt", "airflow-senha", "hmac-chave", "qualidade-chave", "elimina-hmac-chave", "mes-fechado-chave", "source1-leitor", "source1-mestre"]
  dias_recuperacao = 0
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
  count  = var.airflow_homologacao_ligado ? 1 : 0

  nome                       = local.nome
  vpc_id                     = module.rede.vpc_id
  subnet_ids                 = module.rede.subnet_ids_privadas
  security_group_tarefas_id  = module.rede.security_group_tarefas_id
  security_group_extracao_id = module.rede.security_group_extracao_id
  segredos_arns              = module.segredos.arns
  grupos_de_log              = module.observabilidade.grupos_de_log
  repositorios_ecr           = module.ecr.repositorios
  tag_imagem                 = var.tag_imagem
  desired_count              = var.airflow_servico_homologacao_ligado ? 1 : 0
  versao_senha_banco         = var.airflow_versao_senha_banco
}

# Retenção curta de 30 dias, premissa.
module "observabilidade" {
  source = "../../modules/observabilidade"

  nome          = local.nome
  retencao_dias = 30
}

# Bruta e mês fechado travados, como em prod, mas com retenção de dias. Os módulos mantêm
# prevent_destroy e force_destroy = false: desfazer a homologação é passo manual do dono
# (bypass da governança e retirada do prevent_destroy). Os outros três buckets seguem simples,
# com force_destroy.
module "bucket_entrada" {
  source = "../../modules/bucket-simples"

  bucket         = "zelo-${local.nome}-entrada-${local.sufixo}"
  expiracao_dias = 7
  force_destroy  = true
}

module "bucket_bruta" {
  source = "../../modules/bucket-travado"

  bucket               = "zelo-${local.nome}-bruta-${local.sufixo}"
  retencao_padrao_anos = null
  retencao_padrao_dias = local.retencao_dias
}

# Sem retenção padrão (ADR 0011): o pipeline trava cada objeto por RETENCAO_DIAS depois de conferir a contagem.
module "bucket_mes_fechado" {
  source = "../../modules/bucket-travado"

  bucket               = "zelo-${local.nome}-mes-fechado-${local.sufixo}"
  retencao_padrao_anos = null
}

module "bucket_mapa" {
  source = "../../modules/bucket-simples"

  bucket        = "zelo-${local.nome}-mapa-${local.sufixo}"
  force_destroy = true
}

module "bucket_rejeitados" {
  source = "../../modules/bucket-simples"

  bucket         = "zelo-${local.nome}-rejeitados-${local.sufixo}"
  expiracao_dias = 60
  force_destroy  = true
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

# Tarefa de extração da T5. Usa a imagem das tarefas, que o módulo airflow monta, então só existe com o Airflow ligado.
module "extracao" {
  source = "../../modules/extracao"
  count  = var.airflow_homologacao_ligado ? 1 : 0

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

# Réplica da source 1 da homologação (RDS e semeio), na VPC da homologação. O RDS cobra por hora e conta no
# limite de 2 instâncias RDS do plano gratuito, então nasce desligada: o ops/ambiente.sh liga com
# replica_homologacao_ligada=true. Desligada, o RDS, o semeio e as regras somem, e os segredos ficam.
variable "replica_homologacao_ligada" {
  description = "Cria a réplica da source 1 da homologação (RDS, security groups e semeio). Os segredos source1-mestre e source1-leitor precisam ter valor antes."
  type        = bool
  default     = false
}

# Para trocar a senha do mestre: grave o novo valor no segredo source1-mestre e some 1 aqui. O RDS reaplica a
# senha (argumento write-only).
variable "source1_versao_senha_mestre" {
  description = "Versão da senha do mestre da réplica da homologação. Aumente depois de trocar o valor do segredo source1-mestre."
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
  count  = var.replica_homologacao_ligada ? 1 : 0

  nome                       = local.nome
  vpc_id                     = module.rede.vpc_id
  subnet_ids                 = module.rede.subnet_ids_privadas
  security_group_extracao_id = module.rede.security_group_extracao_id
  segredo_mestre_arn         = module.segredos.arns["source1-mestre"]
  segredo_leitor_arn         = module.segredos.arns["source1-leitor"]
  repositorio_tarefas        = module.ecr.repositorios["tarefas"]
  versao_senha_mestre        = var.source1_versao_senha_mestre
  tag_imagem_semeio          = var.source1_tag_imagem_semeio
}

# As tarefas do fluxo (Soda, dbt, eliminação do HMAC e mês fechado). Usam a imagem das tarefas, que o
# módulo airflow monta, então só existem com o Airflow ligado. O mês fechado trava cada objeto por local.retencao_dias.
module "fluxo" {
  source = "../../modules/fluxo"
  count  = var.airflow_homologacao_ligado ? 1 : 0

  nome                = local.nome
  imagem              = module.airflow[0].imagem_tarefas
  grupo_de_log        = module.observabilidade.grupos_de_log["tarefas"]
  segredos_arns       = module.segredos.arns
  snowflake_conta     = var.snowflake_conta
  snowflake_banco     = "ZELO_HOMOLOGACAO"
  snowflake_warehouse = "ZELO_HOMOLOGACAO_XS"
  bucket_mes_fechado  = { bucket = module.bucket_mes_fechado.bucket, arn = module.bucket_mes_fechado.arn }
  retencao_dias       = local.retencao_dias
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

# Usuário IAM de escrita do agente de IA, só na homologação (matriz de ação por ambiente das guidelines). Escreve
# e apaga na entrada, na bruta e nos rejeitados. O mapa, o mês fechado e o estado do Terraform ficam negados, e a
# produção também, pelo prefixo fixo do módulo. É outro usuário que o de leitura, porque o Deny de escrita da
# política de leitura venceria qualquer Allow. A chave sai pelo output sensível `chave_ia_escrita`.
# Os ARNs saem do nome do bucket, que o plano já conhece, e não do atributo `arn`, que só existe depois do
# apply: assim a validação do módulo (prefixo zelo-homologacao-) roda no plan que o desenvolvedor lê.
module "escrita_ia" {
  source = "../../modules/escrita-ia-aws"

  nome = local.nome
  buckets_escrita_arn = [
    "arn:aws:s3:::${module.bucket_entrada.bucket}",
    "arn:aws:s3:::${module.bucket_bruta.bucket}",
    "arn:aws:s3:::${module.bucket_rejeitados.bucket}",
  ]
  buckets_negados_arn = [
    "arn:aws:s3:::${module.bucket_mapa.bucket}",
    "arn:aws:s3:::${module.bucket_mes_fechado.bucket}",
    "arn:aws:s3:::zelo-tfstate-${local.sufixo}",
  ]
}

output "chave_ia_escrita" {
  description = "Chave de acesso (id e segredo) do usuário de escrita do agente de IA na homologação. Leia com terraform output fora da sessão da IA e exporte só ao processo dos roteiros de ops/."
  value       = module.escrita_ia.chave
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

output "subnet_ids_privadas" {
  description = "Identificadores das subnets privadas da homologação."
  value       = module.rede.subnet_ids_privadas
}

output "grupos_de_log" {
  description = "Nome de cada grupo de log da homologação."
  value       = module.observabilidade.grupos_de_log
}

output "security_group_extracao_id" {
  description = "Grupo de segurança da extração, o único que a réplica da source 1 da homologação aceita na 5432."
  value       = module.rede.security_group_extracao_id
}

output "semeio" {
  description = "Onde o roteiro de semeio dispara a tarefa: cluster, família da task definition, sub-redes, security group e grupo de log. Nulo com a réplica desligada."
  value       = one(module.source1_replica[*].semeio)
}

output "segredos_arns" {
  description = "ARN de cada segredo da homologação."
  value       = module.segredos.arns
}

output "airflow" {
  description = "Estado do Airflow da homologação: interruptor, repositórios ECR, cluster e serviço (nulos com o Airflow desligado)."
  value = {
    ligado       = var.airflow_homologacao_ligado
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

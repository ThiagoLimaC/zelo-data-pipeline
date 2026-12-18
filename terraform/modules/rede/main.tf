# Rede da v1 (ADR 0016): VPC, sub-rede pública com o NAT, duas sub-redes
# privadas (duas zonas, para o RDS da T9), rotas e endpoint de gateway do S3.
# Cada ambiente instancia o módulo e tem a própria rede, com NAT e IP próprios.

variable "nome" {
  description = "Prefixo dos recursos (prod ou homologacao)."
  type        = string
}

variable "cidr_vpc" {
  description = "CIDR da VPC."
  type        = string
  default     = "10.0.0.0/16"
}

variable "cidr_publica" {
  description = "CIDR da sub-rede pública, onde fica o NAT."
  type        = string
  default     = "10.0.0.0/24"
}

variable "cidrs_privadas" {
  description = "CIDRs das duas sub-redes privadas, uma por zona."
  type        = list(string)
  default     = ["10.0.10.0/24", "10.0.11.0/24"]

  validation {
    condition     = length(var.cidrs_privadas) == 2
    error_message = "São exatamente duas sub-redes privadas."
  }
}

variable "nat_ligado" {
  description = "Liga o NAT, que cobra por hora. Desligado, o NAT e a rota de saída somem e o endereço IPv4 fica alocado, para o IP não mudar."
  type        = bool
  default     = true
}

variable "tags" {
  description = "Tags extras."
  type        = map(string)
  default     = {}
}

locals {
  vpc_id = aws_vpc.this[0].id
  nat_id = one(aws_nat_gateway.this[*].id)
  zonas  = slice(data.aws_availability_zones.disponiveis.names, 0, 2)
}

data "aws_availability_zones" "disponiveis" {
  state = "available"
}

data "aws_region" "atual" {}

# O count = 1 da VPC, do gateway de internet, da sub-rede pública, da tabela de rotas dela e do IP do
# NAT mantém os endereços no estado de prod (aws_vpc.this[0] e os demais): sem ele, o plano de prod
# trocaria a VPC, as sub-redes e as rotas.
resource "aws_vpc" "this" {
  count = 1

  cidr_block           = var.cidr_vpc
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = merge(var.tags, { Name = "${var.nome}-vpc" })
}

resource "aws_internet_gateway" "this" {
  count = 1

  vpc_id = aws_vpc.this[0].id

  tags = merge(var.tags, { Name = "${var.nome}-igw" })
}

resource "aws_subnet" "publica" {
  count = 1

  vpc_id            = aws_vpc.this[0].id
  cidr_block        = var.cidr_publica
  availability_zone = local.zonas[0]

  tags = merge(var.tags, { Name = "${var.nome}-publica" })
}

resource "aws_route_table" "publica" {
  count = 1

  vpc_id = aws_vpc.this[0].id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this[0].id
  }

  tags = merge(var.tags, { Name = "${var.nome}-publica" })
}

resource "aws_route_table_association" "publica" {
  count = 1

  subnet_id      = aws_subnet.publica[0].id
  route_table_id = aws_route_table.publica[0].id
}

# O endereço fica alocado mesmo com o NAT desligado (cerca de US$ 3,60 por mês),
# para o IP da network policy do Snowflake não mudar a cada ciclo.
resource "aws_eip" "nat" {
  count = 1

  domain = "vpc"

  tags = merge(var.tags, { Name = "${var.nome}-nat" })
}

# NAT zonal (padrão do provedor), na sub-rede pública. Só existe ligado.
resource "aws_nat_gateway" "this" {
  count = var.nat_ligado ? 1 : 0

  allocation_id = aws_eip.nat[0].id
  subnet_id     = aws_subnet.publica[0].id

  tags = merge(var.tags, { Name = "${var.nome}-nat" })

  depends_on = [aws_internet_gateway.this]
}

resource "aws_subnet" "privada" {
  count = 2

  vpc_id            = local.vpc_id
  cidr_block        = var.cidrs_privadas[count.index]
  availability_zone = local.zonas[count.index]

  tags = merge(var.tags, { Name = "${var.nome}-privada-${count.index + 1}" })
}

resource "aws_route_table" "privada" {
  vpc_id = local.vpc_id

  tags = merge(var.tags, { Name = "${var.nome}-privada" })
}

# Rota de saída pelo NAT, em recurso próprio para sumir com o NAT desligado.
resource "aws_route" "privada_saida" {
  count = var.nat_ligado ? 1 : 0

  route_table_id         = aws_route_table.privada.id
  destination_cidr_block = "0.0.0.0/0"
  nat_gateway_id         = local.nat_id
}

resource "aws_route_table_association" "privada" {
  count = 2

  subnet_id      = aws_subnet.privada[count.index].id
  route_table_id = aws_route_table.privada.id
}

# Endpoint de gateway do S3: o tráfego para o S3 não passa pelo NAT.
resource "aws_vpc_endpoint" "s3" {
  vpc_id            = local.vpc_id
  service_name      = "com.amazonaws.${data.aws_region.atual.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.privada.id]

  tags = merge(var.tags, { Name = "${var.nome}-s3" })
}

# Security group das tarefas: sem entrada, saída livre (pelo NAT).
resource "aws_security_group" "tarefas" {
  name        = "${var.nome}-tarefas"
  description = "Tarefas do pipeline: sem entrada, saida livre"
  vpc_id      = local.vpc_id

  tags = merge(var.tags, { Name = "${var.nome}-tarefas" })
}

resource "aws_vpc_security_group_egress_rule" "tarefas_saida" {
  security_group_id = aws_security_group.tarefas.id
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

# Security group da extração: sem entrada, saída livre. É o único que a réplica da source 1 aceita
# (o módulo source1-replica do mesmo ambiente referencia o id dele), então só a tarefa que o usa alcança o banco.
resource "aws_security_group" "extracao" {
  name        = "${var.nome}-extracao"
  description = "Extracao da source 1: sem entrada, saida livre"
  vpc_id      = local.vpc_id

  tags = merge(var.tags, { Name = "${var.nome}-extracao" })
}

resource "aws_vpc_security_group_egress_rule" "extracao_saida" {
  security_group_id = aws_security_group.extracao.id
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

output "vpc_id" {
  description = "Identificador da VPC."
  value       = local.vpc_id
}

output "cidr_vpc" {
  description = "CIDR da VPC."
  value       = aws_vpc.this[0].cidr_block
}

output "nat_gateway_id" {
  description = "Identificador do NAT gateway (nulo com o NAT desligado)."
  value       = local.nat_id
}

output "subnet_ids_privadas" {
  description = "Identificadores das subnets privadas."
  value       = aws_subnet.privada[*].id
}

output "security_group_tarefas_id" {
  description = "Identificador do grupo de segurança das tarefas."
  value       = aws_security_group.tarefas.id
}

output "security_group_extracao_id" {
  description = "Identificador do grupo de segurança da extração, o único que a réplica da source 1 aceita."
  value       = aws_security_group.extracao.id
}

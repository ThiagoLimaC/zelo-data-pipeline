# Confere a rede de um ambiente, sem credencial: a VPC e as sub-redes nos CIDRs recebidos, o NAT e a rota
# de saída só com nat_ligado, e o IP do NAT alocado sempre. Os endereços aws_vpc.this[0] e os demais com
# índice são os do estado de prod: mudá-los faria o plano de prod trocar VPC, sub-rede e rota.
# Fonte: https://developer.hashicorp.com/terraform/language/tests/mocking

mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = {
      names = ["us-east-2a", "us-east-2b", "us-east-2c"]
    }
  }

  mock_data "aws_region" {
    defaults = {
      region = "us-east-2"
    }
  }
}

variables {
  nome = "homologacao"
}

run "vpc_e_sub_redes_nos_cidrs_recebidos" {
  command = plan

  variables {
    cidr_vpc       = "10.1.0.0/16"
    cidr_publica   = "10.1.0.0/24"
    cidrs_privadas = ["10.1.10.0/24", "10.1.11.0/24"]
  }

  assert {
    condition     = aws_vpc.this[0].cidr_block == "10.1.0.0/16" && aws_vpc.this[0].tags["Name"] == "homologacao-vpc"
    error_message = "A VPC usa o CIDR recebido e leva o nome do ambiente."
  }

  assert {
    condition     = aws_subnet.publica[0].cidr_block == "10.1.0.0/24" && [for s in aws_subnet.privada : s.cidr_block] == ["10.1.10.0/24", "10.1.11.0/24"]
    error_message = "A sub-rede pública e as duas privadas usam os CIDRs recebidos."
  }

  assert {
    condition     = [for s in aws_subnet.privada : s.availability_zone] == ["us-east-2a", "us-east-2b"]
    error_message = "As duas sub-redes privadas ficam em zonas diferentes."
  }
}

# Os padrões são os de prod: sem CIDR informado, a rede é a 10.0.0.0/16.
run "padroes_sao_os_de_prod" {
  command = plan

  variables {
    nome = "prod"
  }

  assert {
    condition     = aws_vpc.this[0].cidr_block == "10.0.0.0/16" && aws_subnet.publica[0].cidr_block == "10.0.0.0/24" && [for s in aws_subnet.privada : s.cidr_block] == ["10.0.10.0/24", "10.0.11.0/24"]
    error_message = "Sem CIDR informado, a rede é a de prod: 10.0.0.0/16, pública 10.0.0.0/24 e privadas 10.0.10.0/24 e 10.0.11.0/24."
  }
}

run "nat_desligado_nao_cria_nat_nem_rota_e_guarda_o_ip" {
  command = plan

  variables {
    nat_ligado = false
  }

  assert {
    condition     = length(aws_nat_gateway.this) == 0 && length(aws_route.privada_saida) == 0
    error_message = "Com o NAT desligado, não há NAT nem rota de saída."
  }

  assert {
    condition     = length(aws_eip.nat) == 1
    error_message = "O IP do NAT fica alocado com o NAT desligado, para o IP não mudar."
  }

  assert {
    condition     = output.nat_gateway_id == null
    error_message = "Sem NAT, a saída nat_gateway_id é nula."
  }
}

run "nat_ligado_cria_o_nat_na_sub_rede_publica_e_a_rota_de_saida" {
  command = apply

  variables {
    nat_ligado = true
  }

  assert {
    condition     = length(aws_nat_gateway.this) == 1 && aws_nat_gateway.this[0].tags["Name"] == "homologacao-nat"
    error_message = "Com o NAT ligado, existe um NAT, com o nome do ambiente."
  }

  assert {
    condition     = length(aws_route.privada_saida) == 1 && aws_route.privada_saida[0].destination_cidr_block == "0.0.0.0/0" && aws_route.privada_saida[0].nat_gateway_id == aws_nat_gateway.this[0].id
    error_message = "Com o NAT ligado, a rota de saída das privadas aponta para o NAT do módulo."
  }
}

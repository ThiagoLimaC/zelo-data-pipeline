# Confere o Snowflake sem credencial: dois bancos, warehouse XS, esquemas por
# nível, quarentena transiente e usuário do dbt sem senha.
# Fonte: https://developer.hashicorp.com/terraform/language/tests/mocking

mock_provider "snowflake" {}

# As chaves dos stages vêm do estado das raízes da AWS (data terraform_remote_state). O teste não lê
# estado nenhum: troca a leitura por valores fixos, só com o formato dos outputs.
override_data {
  target = data.terraform_remote_state.aws["prod"]
  values = {
    outputs = {
      chaves_snowflake = {
        leitura = { id = "id-de-teste-leitura", segredo = "segredo-de-teste-leitura" }
        escrita = { id = "id-de-teste-escrita", segredo = "segredo-de-teste-escrita" }
      }
    }
  }
}

override_data {
  target = data.terraform_remote_state.aws["homologacao"]
  values = {
    outputs = {
      chaves_snowflake = {
        leitura = { id = "id-de-teste-leitura", segredo = "segredo-de-teste-leitura" }
        escrita = { id = "id-de-teste-escrita", segredo = "segredo-de-teste-escrita" }
      }
    }
  }
}

# `conta_aws = null` fixa o padrão: o `terraform.tfvars` local do desenvolvedor pode defini-la, e o
# teste não pode depender do arquivo. Os runs que precisam da conta a passam no próprio bloco.
variables {
  bucket_estado = "zelo-tfstate-de-teste"
  conta_aws     = null
}

run "bancos_e_warehouses" {
  command = plan

  assert {
    condition     = module.prod.banco == "ZELO_PROD" && module.homologacao.banco == "ZELO_HOMOLOGACAO"
    error_message = "Os bancos são ZELO_PROD e ZELO_HOMOLOGACAO."
  }

  assert {
    condition     = module.prod.warehouse == "ZELO_PROD_XS" && module.homologacao.warehouse == "ZELO_HOMOLOGACAO_XS"
    error_message = "Cada ambiente tem o próprio warehouse."
  }

  assert {
    condition     = module.prod.warehouse != module.homologacao.warehouse
    error_message = "Produção e homologação não dividem warehouse."
  }
}

run "warehouse_xs_suspende_sozinho" {
  command = plan

  assert {
    condition     = module.prod.warehouse_tamanho == "XSMALL"
    error_message = "O warehouse é XS (ADR 0017)."
  }

  assert {
    condition     = module.prod.warehouse_auto_suspend == 60
    error_message = "O warehouse suspende em 60 segundos por padrão."
  }
}

run "esquemas_por_nivel" {
  command = plan

  assert {
    condition     = contains(module.prod.esquemas, "MART_N0") && contains(module.prod.esquemas, "MART_N1")
    error_message = "O N0 e o N1 têm um esquema cada."
  }

  # A lista é fechada: nenhum esquema mistura camadas.
  assert {
    condition     = join(",", sort(module.prod.esquemas)) == "BRUTA,CONTROLE,INT,MART_N0,MART_N1,MES_FECHADO,QUARENTENA,REJEITADOS,STAGING"
    error_message = "Há um esquema por camada na produção, mais o CONTROLE."
  }

  assert {
    condition     = !contains(module.homologacao.esquemas, "TRATADA")
    error_message = "A homologação não tem esquema TRATADA."
  }
}

run "quarentena_transiente" {
  command = plan

  assert {
    condition     = module.prod.quarentena_transiente == "true"
    error_message = "A quarentena é TRANSIENT, sem Fail-safe."
  }

  assert {
    condition     = module.prod.quarentena_retencao == 0
    error_message = "A quarentena tem Time Travel 0."
  }
}

run "usuario_do_dbt" {
  command = plan

  assert {
    condition     = module.prod.usuario_dbt == "ZELO_PROD_DBT" && module.homologacao.usuario_dbt == "ZELO_HOMOLOGACAO_DBT"
    error_message = "Cada ambiente tem o próprio usuário do dbt."
  }

  assert {
    condition     = module.prod.papel_dbt == "ZELO_PROD_DBT"
    error_message = "O papel do dbt de produção é ZELO_PROD_DBT."
  }
}

run "dbt_nao_escreve_na_quarentena" {
  command = plan

  assert {
    condition     = !contains(module.prod.esquemas_do_dbt, "QUARENTENA")
    error_message = "O dbt não escreve na quarentena (camadas e modelo temporal)."
  }

  assert {
    condition     = join(",", module.prod.esquemas_do_dbt) == "INT,MART_N0,MART_N1,STAGING"
    error_message = "O dbt cria objetos no STAGING, no INT e nos marts."
  }
}

run "dbt_so_usa_a_bruta_e_nao_alcanca_os_rejeitados" {
  command = plan

  assert {
    condition     = join(",", module.prod.esquemas_com_usage_do_dbt) == "BRUTA,CONTROLE,INT,MART_N0,MART_N1,QUARENTENA,STAGING"
    error_message = "O dbt não tem USAGE nos REJEITADOS nem no MES_FECHADO."
  }

  assert {
    condition     = join(",", keys(module.prod.privilegios_so_de_uso_do_dbt)) == "\"ZELO_PROD\".\"BRUTA\",\"ZELO_PROD\".\"CONTROLE\""
    error_message = "Os esquemas em que o dbt só usa são a BRUTA e o CONTROLE."
  }

  assert {
    condition     = alltrue([for p in values(module.prod.privilegios_so_de_uso_do_dbt) : p == toset(["USAGE"])])
    error_message = "Na BRUTA e no CONTROLE o dbt tem só USAGE no esquema, sem CREATE."
  }
}

run "controle_das_sources_so_a_qualidade_grava" {
  command = plan

  assert {
    condition     = module.prod.controle_das_sources.esquema == "CONTROLE" && module.prod.controle_das_sources.nome == "SOURCES"
    error_message = "O estado das sources fica em CONTROLE.SOURCES."
  }

  assert {
    condition     = join(",", module.prod.controle_das_sources.colunas) == "SOURCE VARCHAR,MES_REFERENCIA DATE,ESTADO VARCHAR,DATA_ESPERADA DATE,DIAS_FALTANTES NUMBER(38,0),ATUALIZADO_EM TIMESTAMP_NTZ"
    error_message = "A tabela tem as colunas e os tipos que a tarefa do estado grava."
  }

  assert {
    condition = module.prod.controle_das_sources.privilegios == tomap({
      "ZELO_PROD_QUALIDADE" = toset(["DELETE", "INSERT", "SELECT"])
      "ZELO_PROD_DBT"       = toset(["SELECT"])
    })
    error_message = "Só a qualidade grava o controle, sem UPDATE, e o dbt só o lê."
  }

  assert {
    condition     = alltrue([for tabela in values(module.prod.controle_das_sources.concessoes_em) : tabela == "\"ZELO_PROD\".\"CONTROLE\".\"SOURCES\""])
    error_message = "As concessões dos dois papéis caem em CONTROLE.SOURCES."
  }
}

run "leitores_so_nos_marts" {
  command = plan

  assert {
    condition     = join(",", module.prod.leituras_futuras) == "N0-TABLES,N0-VIEWS,N1-TABLES,N1-VIEWS"
    error_message = "Cada leitor lê tabelas e visões do próprio mart, e de nenhum outro esquema."
  }
}

run "quarentena_tem_uma_tabela_por_tabela_do_contrato" {
  command = plan

  assert {
    condition     = join(",", module.prod.tabelas_quarentena) == "contratos,parcelas,source1_contratos,source1_pagamentos,source1_parcelas"
    error_message = "A quarentena tem uma tabela por tabela de cada contrato, com o prefixo da source."
  }

  assert {
    condition     = join(",", module.prod.colunas_quarentena["contratos"]) == "id_contrato,status,data_origem,valor_principal,saldo_devedor,id_substituto,cpf_motivo,cpf_hmac,data_particao,regra,versao_regra"
    error_message = "A quarentena da tabela pessoal leva o HMAC e as colunas de controle."
  }

  assert {
    condition     = !contains(module.prod.colunas_quarentena["parcelas"], "cpf_hmac")
    error_message = "A tabela sem coluna pessoal não tem HMAC."
  }
}

# As colunas publicadas são as de mascaramento.colunas_publicadas (o CPF sai, entram o substituto e o motivo).
run "colunas_da_bruta_seguem_o_mascaramento" {
  command = plan

  assert {
    condition     = join(",", module.prod.colunas_publicadas["contratos"]) == "id_contrato,status,data_origem,valor_principal,saldo_devedor,id_substituto,cpf_motivo"
    error_message = "A bruta publica o substituto e o motivo no lugar do CPF, sem o HMAC."
  }

  assert {
    condition     = !contains(module.prod.colunas_publicadas["contratos"], "cpf_cliente")
    error_message = "O CPF não chega à bruta."
  }
}

run "leitura_do_s3_desligada_sem_a_conta" {
  command = plan

  assert {
    condition     = module.prod.leitura_s3 == false && length(module.prod.tabelas_externas) == 0
    error_message = "Sem conta_aws não há stage nem tabela externa."
  }
}

run "tabelas_externas_sobre_a_bruta_e_os_rejeitados" {
  command = plan

  variables {
    conta_aws = "123456789012"
  }

  assert {
    condition     = join(",", module.prod.tabelas_externas) == "BRUTA.CONTRATOS,BRUTA.PARCELAS,BRUTA.SOURCE1_CONTRATOS,BRUTA.SOURCE1_PAGAMENTOS,BRUTA.SOURCE1_PARCELAS,REJEITADOS.CONTRATOS,REJEITADOS.SOURCE1_CONTRATOS"
    error_message = "A bruta tem uma tabela externa por tabela, e os rejeitados só a tabela com CPF."
  }

  assert {
    condition     = module.prod.leitura_s3 == true && module.homologacao.leitura_s3 == true
    error_message = "Os dois ambientes leem o S3 quando há a conta."
  }
}

run "medicoes_da_qualidade" {
  command = plan

  assert {
    condition     = module.prod.medicoes.nome == "MEDICOES" && join(",", module.prod.medicoes.colunas) == "SOURCE,TABELA,DATA_PARTICAO,REGRAS,TOTAL,MEDIDA_EM"
    error_message = "A quarentena tem a tabela das medições, sem coluna de registro."
  }

  assert {
    condition     = module.homologacao.medicoes.privilegios == toset(["DELETE", "INSERT", "SELECT"])
    error_message = "A qualidade grava, refaz e lê a medição, e não a atualiza."
  }
}

run "papeis_de_qualidade" {
  command = plan

  assert {
    condition     = module.prod.papel_qualidade == "ZELO_PROD_QUALIDADE" && module.prod.papel_elimina_hmac == "ZELO_PROD_ELIMINA_HMAC"
    error_message = "Os papéis de qualidade seguem o nome ZELO_<ambiente>_<papel>."
  }

  assert {
    condition     = contains(module.prod.privilegios_na_quarentena["qualidade"], "INSERT") && !contains(module.prod.privilegios_na_quarentena["qualidade"], "UPDATE")
    error_message = "A qualidade insere na quarentena e não a atualiza."
  }

  assert {
    condition     = contains(module.prod.privilegios_na_quarentena["qualidade"], "DELETE") && !contains(module.prod.privilegios_na_quarentena["elimina_hmac"], "DELETE")
    error_message = "Só a qualidade apaga da quarentena, para refazer a partição."
  }

  assert {
    condition     = contains(module.prod.privilegios_na_quarentena["elimina_hmac"], "UPDATE") && !contains(module.prod.privilegios_na_quarentena["elimina_hmac"], "INSERT")
    error_message = "Só o papel de eliminação atualiza a quarentena, e ele não insere."
  }
}

run "stages_por_bucket_e_pasta_da_source" {
  command = plan

  variables {
    conta_aws = "123456789012"
  }

  assert {
    condition = module.prod.stages == tomap({
      "BRUTA.STAGE_SINTETICO"      = "s3://zelo-prod-bruta-123456789012/dlt/"
      "REJEITADOS.STAGE_SINTETICO" = "s3://zelo-prod-rejeitados-123456789012/dlt/"
      "BRUTA.STAGE_SOURCE1"        = "s3://zelo-prod-bruta-123456789012/source1/"
      "REJEITADOS.STAGE_SOURCE1"   = "s3://zelo-prod-rejeitados-123456789012/source1/"
    })
    error_message = "Há um stage por bucket e pasta: o sintético segue em dlt/ e a source 1 lê source1/."
  }

  assert {
    condition     = module.prod.locais_das_externas["BRUTA.CONTRATOS"] == "@ZELO_PROD.BRUTA.STAGE_SINTETICO/contratos/" && module.prod.locais_das_externas["BRUTA.SOURCE1_CONTRATOS"] == "@ZELO_PROD.BRUTA.STAGE_SOURCE1/contratos/" && module.prod.locais_das_externas["REJEITADOS.SOURCE1_CONTRATOS"] == "@ZELO_PROD.REJEITADOS.STAGE_SOURCE1/contratos/"
    error_message = "Cada tabela externa lê a pasta da tabela no stage da própria source e camada."
  }
}

# Sem COPY, a troca de dono falha na externa nova, que o grant futuro do agente já alcança.
run "troca_de_dono_copia_as_concessoes_em_todas_as_externas" {
  command = plan

  variables {
    conta_aws = "123456789012"
  }

  assert {
    condition     = length(module.prod.concessoes_na_troca_de_dono) == 7 && alltrue([for n, v in module.prod.concessoes_na_troca_de_dono : v == "COPY"])
    error_message = "A troca de dono das sete externas leva as concessões junto."
  }
}

# A source 1 tem o banco de origem na chave, e o prefixo entra no nome da tabela e das visões.
run "quarentena_da_source1_com_o_prefixo" {
  command = plan

  assert {
    condition     = join(",", module.prod.colunas_quarentena["source1_parcelas"]) == "banco,id_parcela,id_contrato,situacao,data_vencimento,valor_devido,updated_at,data_particao,regra,versao_regra"
    error_message = "A quarentena da source 1 leva as colunas do contrato dela e as de controle."
  }

  assert {
    condition     = join(",", module.prod.colunas_quarentena["source1_contratos"]) == "banco,id_contrato,status,produto,id_parceiro,condicoes_renegociadas,quantidade_parcelas,data_origem,estado,saldo_devedor,valor_atualizado,receita_juros_mes,updated_at,id_substituto,cpf_motivo,cpf_hmac,data_particao,regra,versao_regra"
    error_message = "O CPF não chega à quarentena: entram o substituto, o motivo e o HMAC."
  }

  assert {
    condition     = join(",", module.prod.colunas_visao_de_chaves["source1_contratos"]) == "banco,id_contrato,data_particao"
    error_message = "A visão de chaves da source 1 leva a chave composta e a partição."
  }

  assert {
    condition     = module.prod.nomes_na_quarentena.tabelas["source1_contratos"] == "SOURCE1_CONTRATOS" && module.prod.nomes_na_quarentena.chaves["source1_contratos"] == "CHAVES_SOURCE1_CONTRATOS" && module.prod.nomes_na_quarentena.mes_fechado["source1_contratos"] == "MES_FECHADO_SOURCE1_CONTRATOS"
    error_message = "Os nomes da quarentena da source 1 levam o prefixo SOURCE1_."
  }

  assert {
    condition     = module.prod.nomes_na_quarentena.tabelas["contratos"] == "CONTRATOS" && module.prod.nomes_na_quarentena.chaves["contratos"] == "CHAVES_CONTRATOS" && module.prod.nomes_na_quarentena.mes_fechado["contratos"] == "MES_FECHADO_CONTRATOS"
    error_message = "O sintético mantém os nomes, sem prefixo."
  }
}

# O dbt lê a bruta e a quarentena sem escrever nelas (stg e int).
run "dbt_le_a_bruta_e_a_quarentena" {
  command = plan

  variables {
    conta_aws = "123456789012"
  }

  assert {
    condition     = contains(module.prod.esquemas, "INT")
    error_message = "O dbt tem um esquema INT para o int, à parte do STAGING."
  }

  assert {
    condition     = join(",", module.prod.leituras_do_dbt.externas) == "BRUTA.CONTRATOS,BRUTA.PARCELAS,BRUTA.SOURCE1_CONTRATOS,BRUTA.SOURCE1_PAGAMENTOS,BRUTA.SOURCE1_PARCELAS"
    error_message = "O dbt lê só as tabelas externas da bruta: os rejeitados guardam o HMAC."
  }

  assert {
    condition     = join(",", module.prod.leituras_do_dbt.quarentena) == "contratos,parcelas,source1_contratos,source1_pagamentos,source1_parcelas"
    error_message = "O dbt lê só as visões de chave da quarentena, sem o HMAC, para tirar o registro rejeitado do int."
  }

  assert {
    condition     = !contains(module.prod.esquemas_do_dbt, "QUARENTENA")
    error_message = "A leitura da quarentena não dá escrita ao dbt."
  }
}

# A visão da quarentena só tem a chave e a partição: o SELECT do dbt não alcança o HMAC.
run "visao_de_chaves_sem_o_hmac" {
  command = plan

  assert {
    condition     = join(",", module.prod.colunas_visao_de_chaves["contratos"]) == "id_contrato,data_particao"
    error_message = "A visão de chaves leva a chave e a partição, e nenhuma coluna pessoal."
  }
}

# Mês fechado (ADR 0011): o papel só lê o mart, o par e a quarentena e escreve no stage; cada tarefa do
# fluxo tem o usuário de serviço do próprio papel, e a escrita no S3 espera a conta.
run "papel_e_usuarios_do_fluxo" {
  command = plan

  assert {
    condition     = module.prod.papel_mes_fechado == "ZELO_PROD_MES_FECHADO" && module.homologacao.papel_mes_fechado == "ZELO_HOMOLOGACAO_MES_FECHADO"
    error_message = "O papel do mês fechado leva o nome do ambiente."
  }

  assert {
    condition     = module.prod.usuarios_de_servico == { qualidade = "ZELO_PROD_QUALIDADE", elimina_hmac = "ZELO_PROD_ELIMINA_HMAC", mes_fechado = "ZELO_PROD_MES_FECHADO" }
    error_message = "Cada tarefa do fluxo tem o usuário de serviço do próprio papel, e não há usuário único."
  }

  assert {
    condition     = !contains(keys(module.prod.privilegios_na_quarentena), "mes_fechado")
    error_message = "O mês fechado não tem privilégio nas tabelas da quarentena, só nas visões sem o HMAC."
  }

  assert {
    condition     = alltrue([for t, colunas in module.prod.colunas_visao_do_mes_fechado : !contains(colunas, "cpf_hmac")]) && contains(keys(module.prod.colunas_visao_do_mes_fechado), "contratos")
    error_message = "As visões do mês fechado cobrem as tabelas da quarentena e nenhuma traz o cpf_hmac."
  }
}

run "papeis_do_fluxo_nos_esquemas_da_camada" {
  command = plan

  assert {
    condition     = join(",", module.prod.esquemas_do_fluxo) == "elimina_hmac-QUARENTENA,mes_fechado-INT,mes_fechado-MART_N0,mes_fechado-MES_FECHADO,mes_fechado-QUARENTENA,qualidade-BRUTA,qualidade-CONTROLE,qualidade-QUARENTENA,qualidade-REJEITADOS"
    error_message = "A qualidade enxerga a BRUTA, os REJEITADOS, a quarentena e o CONTROLE, e o mês fechado enxerga o MES_FECHADO."
  }
}

run "escrita_do_s3_desligada_sem_a_conta" {
  command = plan

  assert {
    condition     = module.prod.stage_mes_fechado == null
    error_message = "Sem a conta da AWS não há stage do mês fechado."
  }
}

run "stage_do_mes_fechado_com_a_conta" {
  command = plan

  variables {
    conta_aws = "123456789012"
  }

  assert {
    condition     = module.prod.stage_mes_fechado == "MES_FECHADO.STAGE_COPIA" && module.homologacao.stage_mes_fechado == "MES_FECHADO.STAGE_COPIA"
    error_message = "Com a conta, o stage externo do bucket do mês fechado existe nos dois ambientes."
  }
}

# Agente de IA: um conjunto por ambiente, com a cota de cada um. O papel, o usuário, o warehouse e o
# monitor seguem ZELO_<ambiente>_IA_* e não dividem nome entre os ambientes.
run "agente_de_ia_tem_um_conjunto_por_ambiente" {
  command = plan

  assert {
    condition     = module.leitura_ia_prod.papel == "ZELO_PROD_IA_LEITURA" && module.leitura_ia_homologacao.papel == "ZELO_HOMOLOGACAO_IA_LEITURA"
    error_message = "Cada ambiente tem o próprio papel de leitura do agente."
  }

  assert {
    condition     = module.leitura_ia_prod.usuario == "ZELO_PROD_IA" && module.leitura_ia_homologacao.usuario == "ZELO_HOMOLOGACAO_IA"
    error_message = "Cada ambiente tem o próprio usuário do agente."
  }

  assert {
    condition     = module.leitura_ia_prod.warehouse == "ZELO_PROD_IA_XS" && module.leitura_ia_homologacao.warehouse == "ZELO_HOMOLOGACAO_IA_XS" && module.leitura_ia_prod.monitor != module.leitura_ia_homologacao.monitor
    error_message = "Cada ambiente tem o próprio warehouse e o próprio monitor do agente, que não dividem a cota."
  }
}

run "agente_de_ia_cota_padrao_de_cada_ambiente" {
  command = plan

  assert {
    condition     = module.leitura_ia_prod.credito_cota == 20 && module.leitura_ia_homologacao.credito_cota == 20
    error_message = "A cota do agente é de 20 créditos por mês em produção e na homologação, esta cobrindo leitura e escrita."
  }
}

run "agente_de_ia_cota_vem_da_variavel" {
  command = plan

  variables {
    credito_cota_ia_homologacao = 1
  }

  assert {
    condition     = module.leitura_ia_homologacao.credito_cota == 1 && module.leitura_ia_prod.credito_cota == 20
    error_message = "A cota da homologação muda sozinha, para o teste do monitor com cota baixa."
  }
}

run "agente_de_ia_le_os_sete_esquemas" {
  command = plan

  assert {
    condition     = join(",", module.leitura_ia_prod.esquemas_lidos) == "BRUTA,CONTROLE,INT,MART_N0,QUARENTENA,REJEITADOS,STAGING"
    error_message = "Na produção o agente lê a BRUTA, os REJEITADOS, o STAGING, o INT, o MART_N0, a QUARENTENA e o CONTROLE, e não o MART_N1 nem o MES_FECHADO."
  }

  assert {
    condition     = join(",", module.leitura_ia_homologacao.esquemas_lidos) == "BRUTA,CONTROLE,INT,MART_N0,QUARENTENA,REJEITADOS,STAGING"
    error_message = "Na homologação o agente lê os mesmos sete esquemas."
  }
}

# Escrita do agente: só na homologação, com usuário próprio (e não o da leitura) e o warehouse da leitura, que tem o
# monitor. Produção não tem módulo de escrita, e o output só traz a homologação.
run "escrita_do_agente_so_na_homologacao_com_usuario_proprio" {
  command = plan

  assert {
    condition     = module.escrita_ia_homologacao.papel == "ZELO_HOMOLOGACAO_IA_ESCRITA" && module.escrita_ia_homologacao.usuario == "ZELO_HOMOLOGACAO_IA_ESCRITA" && module.escrita_ia_homologacao.usuario != module.leitura_ia_homologacao.usuario
    error_message = "O papel de escrita da homologação é concedido a um usuário próprio, e não ao usuário da leitura."
  }

  assert {
    condition     = join(",", module.escrita_ia_homologacao.esquemas_escritos) == "INT,MART_N0,QUARENTENA,STAGING"
    error_message = "O agente escreve no STAGING, no INT, no MART_N0 e na QUARENTENA, e não no MART_N1 nem no MES_FECHADO."
  }

  assert {
    condition     = join(",", module.escrita_ia_homologacao.esquemas_so_leitura) == "BRUTA,CONTROLE,REJEITADOS"
    error_message = "Na BRUTA, nos REJEITADOS e no CONTROLE o agente de escrita só lê."
  }
}

run "escrita_do_agente_so_le_o_controle" {
  command = plan

  assert {
    condition = alltrue([for g in [
      snowflake_grant_privileges_to_account_role.escrita_ia_le_o_controle_atual,
      snowflake_grant_privileges_to_account_role.escrita_ia_le_o_controle_futuro,
    ] : g.account_role_name == "ZELO_HOMOLOGACAO_IA_ESCRITA" && g.privileges == toset(["SELECT"])])
    error_message = "No CONTROLE o usuário de escrita do agente tem só SELECT."
  }

  assert {
    condition     = one(one(snowflake_grant_privileges_to_account_role.escrita_ia_le_o_controle_atual.on_schema_object).all).in_schema == "\"ZELO_HOMOLOGACAO\".\"CONTROLE\"" && one(one(snowflake_grant_privileges_to_account_role.escrita_ia_le_o_controle_futuro.on_schema_object).future).in_schema == "\"ZELO_HOMOLOGACAO\".\"CONTROLE\""
    error_message = "A leitura vale para as tabelas atuais e futuras do CONTROLE da homologação."
  }

  assert {
    condition     = one(one(snowflake_grant_privileges_to_account_role.escrita_ia_le_o_controle_atual.on_schema_object).all).object_type_plural == "TABLES"
    error_message = "A leitura atual do CONTROLE é em tabelas."
  }

  assert {
    condition     = one(one(snowflake_grant_privileges_to_account_role.escrita_ia_le_o_controle_futuro.on_schema_object).future).object_type_plural == "TABLES"
    error_message = "A leitura futura do CONTROLE é em tabelas."
  }
}

run "output_escrita_ia_so_traz_a_homologacao" {
  command = plan

  assert {
    condition     = keys(output.escrita_ia) == ["homologacao"]
    error_message = "O output da escrita traz só a homologação: produção não tem escrita."
  }

  assert {
    condition     = output.escrita_ia.homologacao.papel == "ZELO_HOMOLOGACAO_IA_ESCRITA" && output.escrita_ia.homologacao.usuario == "ZELO_HOMOLOGACAO_IA_ESCRITA"
    error_message = "O output da escrita traz o papel e o usuário de escrita da homologação."
  }
}

# A chave pública do usuário de escrita vem da variável dela, e não da do usuário de leitura: trocar uma pela
# outra daria a escrita a quem tem a chave de leitura.
run "chave_da_escrita_vem_da_variavel_da_escrita" {
  command = plan

  variables {
    chave_publica_ia_homologacao         = "chave-da-leitura"
    chave_publica_ia_escrita_homologacao = "chave-da-escrita"
  }

  assert {
    condition     = module.escrita_ia_homologacao.chave_publica == "chave-da-escrita"
    error_message = "O usuário de escrita usa a chave da variável de escrita, e nunca a da leitura."
  }
}

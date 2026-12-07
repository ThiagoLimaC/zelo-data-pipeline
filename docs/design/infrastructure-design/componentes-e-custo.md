---
Status: Em vigor
Versão: 1.12
Atualizado em: 2026-12-06
---

# Infrastructure design doc do pipeline v1: componentes e custo

> **Escopo:** parte do [Infrastructure design doc do pipeline v1](./README.md). Seções 2 e 3.

## 2. Componentes e justificativa

<a name="componentes"></a>
A tabela lista os componentes que o [HLD](../system-design-hld.md#3-contêineres) já tem, cada um com a ADR ou a seção do HLD que o justifica. "Operado" segue o HLD: **time** é o que o time mantém, e **gerenciado** é serviço da AWS que o time só configura, e o serviço gerenciado de terceiro leva o qualificador "fora da AWS".

| Componente | O que faz | ADR ou seção do HLD | Operado |
| --- | --- | --- | --- |
| Função de extração | lê o lote das sources, valida o contrato, troca o CPF pelo identificador substituto e grava a partição | [0006](../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0013](../../decisions/0013-manipular-o-lote-da-extracao-em-polars.md) | time |
| Réplica de leitura (source 1) | recebe a leitura do snapshot noturno, para a extração nunca tocar o banco primário | [0006](../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [HLD, implantação](../system-design-hld.md#4-implantação) | gerenciado |
| Mapa de identificadores | guarda a correspondência entre o CPF e o identificador substituto, com acesso restrito; o local está em aberto 🧭 | [0006](../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [security design](../security-design/classificacao-e-mascaramento.md#identificador-substituto-e-mapeamento) | time 🧭 |
| Camada bruta (S3) | Parquet já mascarado, nunca reescrito, guardado por pelo menos 5 anos | [0005](../../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) | gerenciado |
| Verificação de qualidade (Soda Core) | mede volume, frescor, validade e reconciliação | [0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | time |
| Quarentena | tabela que acompanha a partição regravada na reexecução, com o registro mascarado e a regra violada | [0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | time |
| Transformação (dbt Core) | histórico SCD Type 2 e marts, em SQL, com versão fixada | [0009](../../decisions/0009-transformar-com-dbt-core.md) | time |
| Snowflake (warehouse XS) | camada tratada em tabelas nativas e marts por nível de acesso | [0005](../../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md) | gerenciado, fora da AWS |
| Mês fechado (S3) | cópia em Parquet, por mês e versão, com Object Lock | [0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) | gerenciado |
| Airflow (plano de controle) | agenda, repete e passa a data de processamento | [0007](../../decisions/0007-processar-em-batch-diario-com-sql-serverless.md), [0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | time |
| Banco de metadados do Airflow | guarda o estado do orquestrador | [0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | gerenciado |
| Tarefas em contêiner | rodam o dlt, o dbt e os testes sob o Airflow | [0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | time |
| Secrets Manager | guarda os segredos de conexão | [0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | gerenciado |
| CloudWatch | logs, métricas e alarmes, e o estado de cada source | [0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | gerenciado |
| Grafana | painel de operação por papel, lendo o CloudWatch | [0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | time |
| Power BI e Excel | consumo em modo de importação, pelo endpoint público do Snowflake com network policy; o gateway é o plano B 🧭 | [0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md), [seção 7.5](./rede-e-chegada-dos-arquivos.md#power-bi-workgroup-publico) | cliente |
| NAT (tradução de endereço de rede) | dá a saída de rede e o IP fixo das tarefas em contêiner para as APIs das sources 3 e 4 | [seção 7.3](./rede-e-chegada-dos-arquivos.md#saida-de-rede) | gerenciado |
| Balanceador (ALB) | acesso das pessoas ao Grafana; o Airflow não é exposto | [seção 7.4](./rede-e-chegada-dos-arquivos.md#acesso-grafana-airflow) | gerenciado |
| Bucket de entrada (S3) | recebe os arquivos das sources 5, 7 e 8 antes do mascaramento, sem Object Lock | [seção 8.1](./rede-e-chegada-dos-arquivos.md#bucket-de-entrada) | gerenciado |

<a name="candidatos"></a>
Um item pode entrar na tabela, e ainda não entra porque a decisão não é deste documento. Ele tem o dono que decide e aparece no [cenário pessimista](#custo-pessimista).

| Candidato | Para que serviria | Quem decide |
| --- | --- | --- |
| KMS (serviço de gerenciamento de chaves) | chaves de criptografia gerenciadas pelo cliente | o [security design](../security-design/README.md) |

## 3. Custo, capacidade e crescimento

### 3.1 Premissas de custo

| Premissa | Valor | Origem |
| --- | --- | --- |
| <a name="premissa-cambio"></a>Câmbio | R$ 5,50 por US$ | premissa de projeto 🧮; esta linha é a dona do valor, e as ADRs guardam o da data de cada decisão |
| Região | São Paulo (`sa-east-1`) | [ADR 0004](../../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md) |
| Volume bruto em 12 meses | 269,0 GB (v1) | [contexto, seção 10](../../intention/business-context.md#trajetoria-crescimento) |
| <a name="premissa-ecr"></a>Preço do ECR | US$ 0,10 por GB por mês de armazenamento | 🧮 estimativa, preço de São Paulo não conferido na lista da AWS |
| <a name="premissa-uso-snowflake"></a>Uso do Snowflake por mês | 60 h em XS (60 créditos, 1 crédito por hora) e 100 GB armazenados (v1) | 🧮: cerca de 2 h por dia de batch e consulta; 100 GB é a camada tratada em 12 meses ([ADR 0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md)) |
| Usuários de consumo | 12 nominais e 3 simultâneos (v1) | P29 e P30, [contexto, seção 3](../../intention/business-context.md#premissas-numeradas) |
| Rede de saída (v1) | 1 NAT em 1 zona, 730 h, com 1 endereço IPv4 público | 🧮 [seção 7.3](./rede-e-chegada-dos-arquivos.md#saida-de-rede); o pessimista usa 2 NAT |
| Tráfego pelo NAT por mês (v1) | 30 GB | 🧮: 10 GB das respostas das APIs das sources 3 e 4 (as duas somam cerca de 1,4 GB por ano em Parquet, [contexto, seção 10](../../intention/business-context.md#trajetoria-crescimento), com folga para o JSON de origem) mais os 20 GB de log da linha do CloudWatch. O tráfego de imagens e de chamadas a serviços da AWS não está contado 🧭 |
| Balanceador do Grafana (v1) | 1 balanceador em 2 zonas, 730 h, 1 LCU | 🧮 [seção 7.4](./rede-e-chegada-dos-arquivos.md#acesso-grafana-airflow); o pessimista usa 2 balanceadores com 2 LCU cada |
| Licença de Power BI e de Excel | do cliente, fora do teto da plataforma | premissa de projeto |

Preços de São Paulo conferidos nas ADRs: Athena US$ 9 por TB lido; Athena Spark US$ 0,35 por DPU-hora (unidade de processamento de dados, a unidade de cobrança do Spark no Athena); Snowflake Standard em São Paulo US$ 3,10 por crédito e US$ 40,50 por TB por mês de armazenamento (Service Consumption Table de 2026-11-09, lida direto, [ADR 0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md)); S3 Standard US$ 0,0405 por GB por mês; Fargate US$ 0,0696 por vCPU-hora e US$ 0,0076 por GB-hora (x86), US$ 0,0557 e US$ 0,00612 (ARM); Secrets Manager US$ 0,40 por segredo e US$ 0,000005 por chamada; CloudWatch US$ 0,135 por alarme padrão, US$ 0,90 por GB de log ingerido e US$ 0,0408 por GB armazenado. RDS (banco relacional gerenciado) para PostgreSQL, sob demanda, instância única: db.t4g.large US$ 0,275 por hora, db.t4g.micro US$ 0,034 por hora e disco de uso geral US$ 0,219 por GB por mês. O Amazon Managed Grafana não existe em São Paulo.

Preços de São Paulo conferidos em 2026-11-03 na lista de preços pública da AWS (publicada entre 2026-09-11 e 2026-11-03), páginas de [VPC e NAT Gateway](https://aws.amazon.com/vpc/pricing/), [Elastic Load Balancing](https://aws.amazon.com/elasticloadbalancing/pricing/), [KMS](https://aws.amazon.com/kms/pricing/) e [MWAA](https://aws.amazon.com/managed-workflows-for-apache-airflow/pricing/):

| Item | Preço em São Paulo |
| --- | --- |
| NAT Gateway | US$ 0,093 por hora e US$ 0,093 por GB processado |
| Application Load Balancer | US$ 0,034 por hora e US$ 0,011 por LCU-hora (unidade de capacidade do balanceador) |
| KMS, chave gerenciada pelo cliente | US$ 1 por chave por mês e US$ 0,03 por 10 mil requisições |
| Endereço IPv4 público | US$ 0,005 por endereço por hora |
| Endpoint de rede (interface) | US$ 0,021 por hora e US$ 0,01 por GB processado |
| Amazon Managed Workflows for Apache Airflow (MWAA), ambiente pequeno | US$ 0,84249 por hora (micro: US$ 0,498617); nós de trabalho e servidor web adicionais à parte |

O preço do Snowflake não está na lista da AWS: vem da Service Consumption Table da Snowflake, citada acima.

### 3.2 Custo mensal por componente

<a name="custo-mensal"></a>
Em R$ por mês, câmbio de R$ 5,50, no volume do v1. As linhas de componente são de produção e vêm do bloco "Custo mensal" da ADR indicada. As linhas de rede vêm das seções [7.3](./rede-e-chegada-dos-arquivos.md#saida-de-rede) e [7.4](./rede-e-chegada-dos-arquivos.md#acesso-grafana-airflow), e a de ambientes não produtivos, da [seção 4.4](./ambientes-operacao-e-recuperacao.md#custo-nao-producao).

| ADR | Componente | Premissa | v1 (R$ por mês) |
| --- | --- | --- | --- |
| [0005](../../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) | Camada bruta (S3) | 5 anos ([security design](../security-design/retencao-e-exclusao.md#retencao-camada-bruta)), 1.345 GB 🧮 | R$ 300,00 |
| [0006](../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md) | Réplicas de leitura | duas, db.t4g.large, 200 GB cada 🧮 | R$ 2.690,00 |
| [0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | Airflow, plano de controle | 2 vCPU e 4 GB no Fargate (contêineres sem servidor da AWS), 730 h 🧮 | R$ 681,00 |
| [0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | Banco de metadados do Airflow | db.t4g.micro e 20 GB 🧮 | R$ 161,00 |
| [0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | Tarefas em contêiner | 4 vCPU e 16 GB por 90 h 🧮 | R$ 198,00 |
| [0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | Secrets Manager | 14 segredos 🧮: os 10 anteriores, o par de chaves do dbt, o do Power BI, o `airflow-jwt` e o `airflow-senha` ([security design, segredos por nome](../security-design/acesso-segredos-e-logs.md#segredos-da-v1-por-nome)) | R$ 30,80 |
| [0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | ECR (registro de imagens) | 2 repositórios de produção (`airflow` e `tarefas`), cerca de 10 GB 🧮, sempre ligado ([preço](#premissa-ecr)) | R$ 5,50 |
| [0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md) | Snowflake Standard | [uso do Snowflake](#premissa-uso-snowflake): XS, 60 créditos, 100 GB | R$ 1.045,00 |
| [0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) | Mês fechado (S3) | 5 anos ([security design](../security-design/retencao-e-exclusao.md#55-donos-dos-prazos-copiados)), até 2 versões por mês, 36 GB 🧮 | R$ 8,00 |
| [0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | CloudWatch | 20 alarmes e 20 GB de log por mês 🧮, sem o acúmulo da retenção do log | R$ 118,00 |
| [0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | Grafana | 0,5 vCPU e 1 GB no Fargate, 730 h 🧮 | R$ 170,00 |
| 0007 e 0009 | sem linha própria (computação e leitura contadas acima) | | R$ 0,00 |
| [7.3](./rede-e-chegada-dos-arquivos.md#saida-de-rede) | NAT, horas | 1 gateway, 730 h 🧮 | R$ 373,00 |
| [7.3](./rede-e-chegada-dos-arquivos.md#saida-de-rede) | NAT, endereço IPv4 público | 1 endereço, 730 h 🧮 | R$ 20,00 |
| [7.3](./rede-e-chegada-dos-arquivos.md#saida-de-rede) | NAT, tráfego | 30 GB por mês 🧮 | R$ 15,00 |
| [7.4](./rede-e-chegada-dos-arquivos.md#acesso-grafana-airflow) | Balanceador do Grafana | 1 balanceador, 730 h, 1 LCU 🧮 | R$ 181,00 |
| [7.4](./rede-e-chegada-dos-arquivos.md#acesso-grafana-airflow) | Endereços IPv4 do balanceador | 2 endereços (2 zonas), 730 h 🧮 | R$ 40,00 |
| | Ambientes não produtivos | homologação reduzida ligada N = 20 h por mês 🧮, conta em [4.4](./ambientes-operacao-e-recuperacao.md#custo-nao-producao) | R$ 462,10 |
| | **Total** | | **R$ 6.498,40** |
| | <a name="custo-total-pct-teto"></a>% do teto base (~R$ 301 mil) | | 2,2% |
| | % do teto conservador (~R$ 95 mil) | | 6,8% |

As linhas de rede somam R$ 629,00 (NAT R$ 408,00 e balanceador R$ 221,00), e a produção, sem a homologação, soma R$ 6.036,30. Contas: Snowflake, (60 × 3,10 + 0,1 × 40,50) × 5,50 = R$ 1.045; NAT, 0,093 × 730 × 5,50; IPv4, 0,005 × 730 × 5,50 por endereço; tráfego, 30 × 0,093 × 5,50; balanceador, (0,034 × 730 + 0,011 × 1 × 730) × 5,50, tudo com os preços da [seção 3.1](#31-premissas-de-custo). O total soma abaixo do teto base. O KMS, o único candidato da [seção 2](#candidatos), não está no total, e o [cenário pessimista](#custo-pessimista) o cobre, com a homologação ligada o mês inteiro.

### 3.3 Custo lido contra os dois tetos

**Folga.** O v1 cabe nos dois tetos com folga. A [restrição 4](../../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto) deixou de ser a que decide a escolha de ferramenta: ela continua exigindo previsibilidade, garantida pela computação cobrada só enquanto roda e pelo [gatilho de custo](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#gatilho-custo-120-creditos) de 120 créditos de computação por mês do Snowflake.

| | Teto base | Teto conservador |
| --- | --- | --- |
| Teto mensal | R$ 301.000,00 | R$ 95.000,00 |
| Folga no v1 (R$ 6.498,40) | R$ 294.501,60 (o teto é 46 vezes o custo) | R$ 88.501,60 (o teto é 15 vezes o custo) |
| Folga no pessimista (R$ 9.275,40) | R$ 291.724,60 (o teto é 32 vezes) | R$ 85.724,60 (o teto é 10 vezes) |

**Teste do teto conservador.** O v1 e o pessimista cabem no conservador sem mudar parâmetro nenhum, com 6,8% e 9,8% dele. A retenção de 5 anos do log operacional ([security design, seção 8.3](../security-design/acesso-segredos-e-logs.md#retencao-de-log)) não entra nas linhas do CloudWatch: o armazenamento acumulado chega a cerca de R$ 269 por mês no quinto ano (20 GB por mês, conta sem compressão 🧮), e cabe na folga do teto sem mudar a homologação. Os parâmetros que a homologação reduziria, se o teto apertasse, são a frequência da carga (que corta créditos do Snowflake e horas de tarefas em contêiner), a retenção da camada tratada e as horas N do ambiente de homologação ([seção 4.4](./ambientes-operacao-e-recuperacao.md#custo-nao-producao)). A retenção da camada bruta e a do mês fechado são de 5 anos pela trilha e não entram como alavanca.

<a name="custo-pessimista"></a>
**Cenário pessimista.** Soma ao custo de produção do v1 sem as linhas de rede (R$ 5.407,30) as linhas de rede no uso máximo, o KMS, que ainda não está na tabela, e os 5 anos da camada tratada, e troca a homologação de N horas pela homologação ligada o mês inteiro. Cada uso é o máximo plausível, premissa 🧮 deste documento, e o preço é o de São Paulo da [seção 3.1](#31-premissas-de-custo). As linhas de rede do v1 (R$ 629) não se somam a estas: o pessimista as substitui pelo máximo.

| Linha | Premissa de uso máximo 🧮 | Conta | R$ por mês |
| --- | --- | --- | --- |
| NAT, horas | 2 gateways (2 zonas), 730 h | 2 × 0,093 × 730 × 5,50 | R$ 747,00 |
| NAT, tráfego | 540 GB, o dobro do volume bruto de 12 meses passando em um mês | 540 × 0,093 × 5,50 | R$ 276,00 |
| Balanceador | 2 (Airflow e Grafana), 730 h, 2 LCU cada | 2 × (0,034 × 730 + 0,011 × 2 × 730) × 5,50 | R$ 450,00 |
| KMS | 10 chaves e 1 mi de requisições por mês | (10 × 1 + 100 × 0,03) × 5,50 | R$ 72,00 |
| Endereço IPv4 público | 6 endereços: 1 por gateway NAT e 1 por zona de cada balanceador, 730 h | 6 × 0,005 × 730 × 5,50 | R$ 120,00 |
| Camada tratada em 5 anos | 511 GB (100 GB em 12 meses, [ADR 0005](../../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md)); os 100 GB do v1 já estão na linha do Snowflake, o acréscimo é de 411 GB, no armazenamento do Snowflake | 0,411 × 40,50 × 5,50 | R$ 92,00 |
| Ambientes não produtivos | homologação reduzida ligada o mês inteiro, [conta em 4.4](./ambientes-operacao-e-recuperacao.md#custo-nao-producao) | soma da coluna "ligado o mês inteiro" | R$ 2.111,10 |
| **Acréscimo** | | | **R$ 3.868,10** |
| **Total pessimista** (5.407,30 + 3.868,10) | | | **R$ 9.275,40** |
| % do teto base / do conservador | | | 3,1% / 9,8% |

Os 511 GB inteiros custariam R$ 114 por mês no mesmo preço. A camada tratada não tem cópia agendada: a recuperação é o Time Travel de 1 dia mais a reexecução sobre a bruta ([seção 6.2](./ambientes-operacao-e-recuperacao.md#protecao-do-que-nao-se-refaz)), e o armazenamento de Time Travel e de fail-safe não está contado 🧭.

<a name="custo-por-contrato-ativo"></a>
**Custo por contrato ativo.** É o custo total dividido pelos 1,5 mi de contratos ativos do v1 (P1).

| | Custo total | Por contrato ativo por mês |
| --- | --- | --- |
| v1 | R$ 6.498,40 | R$ 0,0043 |
| Pessimista | R$ 9.275,40 | R$ 0,0062 |
| Teto base | R$ 301.000,00 | R$ 0,2007 |
| Teto conservador | R$ 95.000,00 | R$ 0,0633 |

**Leitura das linhas.**

- As duas maiores linhas são as réplicas de leitura (R$ 2.690) e o Airflow (R$ 1.066, a soma das quatro linhas dele), juntas ~58% do total.
- O motor é a terceira maior linha (R$ 1.045), e o Snowflake Standard custa R$ 550 por mês a mais que o Athena (R$ 495 na premissa de 10 TB lidos, valor datado da [ADR 0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md)). A edição Enterprise, no mesmo uso, custaria ~R$ 1.557 e levaria o total a ~R$ 7.000.
- O custo também não exclui o MWAA, o Airflow gerenciado da AWS (o ambiente pequeno custa R$ 3.383 por mês em São Paulo, só o ambiente, contra R$ 1.066 do Airflow em contêiner; o micro, R$ 2.002). A [ADR 0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) mantém o Airflow em contêiner e registra o ponto a reconfirmar.
- O Snowflake a 60 créditos por mês (R$ 1.045) fica abaixo do [gatilho de custo](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#gatilho-custo-120-creditos) de 120 créditos (R$ 2.046 de computação), com folga de duas vezes na premissa.
- O benefício das horas (R$ 453,6 mil por ano, P12 em 600 h) cobre o engenheiro (R$ 216 mil por ano) sozinho, então o teto é positivo mesmo sem captura de vazamento (~R$ 20 mil/mês, dos quais o total usa ~28%). O vazamento (P17), a premissa mais incerta, define os tetos acima desse piso ([contexto, seção 9](../../intention/business-context.md#orcamento-teto-plataforma)).

**Alavancas de custo, sem necessidade hoje.** O processador ARM (arquitetura de menor custo da AWS) no Fargate leva o plano de controle do Airflow de R$ 681 a R$ 546 e o Grafana de R$ 170 a R$ 136. O painel no Power BI em vez do Grafana (ADR 0012) corta mais R$ 136. A réplica de leitura restaurada por noite numa instância temporária também reduziria a maior linha, e não foi avaliada (ADR 0006).

### 3.4 Capacidade e crescimento

O dimensionamento do design usa o volume do v1 (P28). O volume em linhas e GB por entidade está na [seção 10 do contexto de negócio](../../intention/business-context.md#trajetoria-crescimento). Os snapshots diários de contratos, de parcelas e de pagamentos são cerca de 98% do volume bruto, então a decisão de manter snapshot completo ([ADR 0006](../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md)) é a que mais pesa no armazenamento e na leitura.

<a name="crescimento-x10"></a>
**Leitura do ×10.** O ×10 é uma sensibilidade sobre o volume do v1 (269,0 GB em 12 meses), e não a previsão dos estágios 1 e 2, que seguem sem multiplicador ([A1](../../intention/business-context.md#14-pontos-em-aberto)). O fator vem da definição do escopo e não tem origem em documento lido. A tabela diz, por componente, o que escala com o volume e o que muda de degrau, e soma só a produção: a homologação reduzida da [seção 4.4](./ambientes-operacao-e-recuperacao.md#custo-nao-producao) fica fixo, porque roda sobre dado sintético pequeno. O ponto de mudança de cada degrau é premissa 🧮, sem medição até a implementação.

| Componente | Comportamento no ×10 | Ponto de mudança 🧮 | R$ por mês no ×10 |
| --- | --- | --- | --- |
| Camada bruta e mês fechado (S3) | escala com o volume | nenhum, o S3 não muda de degrau | R$ 3.080,00 (R$ 300,00 e R$ 8,00 viram R$ 3.000,00 e R$ 80,00) |
| Snowflake | créditos e armazenamento escalam com o volume (60 créditos viram 600; 100 GB viram 1.000 GB) | o tamanho XS, sem limite de memória ou de armazenamento lido; o [gatilho de 120 créditos](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#gatilho-custo-120-creditos) dispara antes, com o volume dobrado, e o de latência cobre a falta de capacidade do XS | R$ 10.453,00 |
| Réplicas de leitura | degrau por banco (cada banco soma uma réplica de R$ 1.345), e não por volume analítico | o tamanho do banco do core, que nenhum documento do projeto traz; o disco de 200 GB por réplica é premissa da ADR 0006 | R$ 2.690,00 |
| Tarefas em contêiner | escalam com as horas de execução (90 h viram 900 h) | nenhum | R$ 1.980,00 |
| Airflow, plano de controle e banco de metadados | degrau: ficam fixos até o escalonador não dar conta das tarefas simultâneas | o escalonador de 1 vCPU, sem medição | R$ 842,00 (R$ 681,00 e R$ 161,00) |
| Secrets Manager, ECR e Grafana | fixos | nenhum | R$ 206,30 (R$ 30,80, R$ 5,50 e R$ 170,00) |
| CloudWatch | o log escala com o volume (20 GB viram 200 GB), e os 20 alarmes ficam fixos | nenhum | R$ 1.050,00 |
| Rede e acesso (NAT, balanceador e endereços) | os componentes são fixos; só o tráfego do NAT escala com o volume (30 GB viram 300 GB) | nenhum | R$ 767,00 (R$ 614,00 fixos e R$ 153,00 de tráfego) |
| **Total** | | | **R$ 21.068,30** |

O total do ×10 é ~7,0% do teto base e ~22,2% do conservador, ou seja, a sensibilidade cabe nos dois tetos, sem contar o degrau do escalonador do Airflow, que ainda não tem número.

**Capacidade do warehouse XS.** O limite de colunas por tabela do Snowflake não tem número oficial lido, e o esquema real de contratos e parcelas (19 e 7 colunas na source, [dicionário](../lld/sources/dicionario-das-sources.md#dicionario-source-1)) segue no [ponto de XS e esquema da ADR 0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-26-xs-e-esquema), que registra o teste de 2026-11-18 no XS com um esquema menor (14 e 8 colunas, sem as colunas do `int`), a refazer quando o `int` existir. O gatilho de latência da ADR 0017 cobre a falta de capacidade do XS, e ela só se mede no uso real.

### 3.5 Gestão do custo ao longo do tempo

<a name="gestao-do-custo"></a>
A gestão do custo tem quatro peças, e nenhuma delas é alocação por tag nem chargeback, porque o cliente é um só.

- **Orçamento.** Os dois tetos do [contexto de negócio](../../intention/business-context.md#orcamento-teto-plataforma) são o orçamento. A leitura do mês compara a fatura com os dois.
- **Previsão por estágio.** O v1 é o estágio medido em [3.2](#custo-mensal). Os estágios 1 e 2 não têm multiplicador ([A1](../../intention/business-context.md#14-pontos-em-aberto)), então a previsão deles só existe depois que o gatilho do estágio ocorrer e o volume for definido, aplicando o método do [×10](#crescimento-x10) ao volume novo.
- **Alarme de anomalia.** O AWS Cost Anomaly Detection, com um monitor sobre os serviços da conta e uma assinatura que envia o alerta por e-mail ou por SNS (serviço de notificação da AWS) ao time de dados. Ele cobre os serviços que não têm gatilho próprio (NAT, réplicas e S3). Segundo a [documentação da AWS](https://docs.aws.amazon.com/cost-management/latest/userguide/getting-started-ad.html), um serviço novo precisa de 10 dias de histórico antes de gerar alerta, e o SNS é cobrado à parte. O gatilho de 120 créditos do Snowflake continua valendo e tem como dono a ADR 0017.
- **Custo por contrato ativo.** O valor derivado e o do pessimista estão no [bloco da seção 3.3](#custo-por-contrato-ativo). A gestão só define o acompanhamento: no fechamento do mês, a fatura do mês dividida pelos contratos ativos do mês entra ao lado do valor derivado, e uma divergência persistente é motivo de revisão.

<a name="revisao-do-custo"></a>
**Regra de revisão.** O custo é revisado todo mês, com a fatura do mês anterior, e fora de data sempre que uma premissa mudar (preço, volume ou componente), como o [mapa de restrições do HLD](../system-design-hld.md#6-como-o-design-atende-as-cinco-restrições) já exige. A revisão atualiza as tabelas de [3.2](#custo-mensal) e [3.3](#custo-pessimista), e o gatilho de 120 créditos e o alarme de anomalia ficam como estão.

### 3.6 Pontos em aberto do custo

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| <a name="ti-20-precos-sao-paulo"></a>**Preços não conferidos em São Paulo:** o preço do Snowflake (crédito e armazenamento) está conferido na Service Consumption Table de 2026-11-09, e só muda se a edição for reaberta ([ADR 0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md)). Os endpoints de interface têm preço conferido e não entram no pessimista: não substituem o NAT para as APIs das sources 3 e 4 ([seção 7.3](./rede-e-chegada-dos-arquivos.md#saida-de-rede)). O preço de São Paulo da VPN, do PrivateLink e do Transfer Family não foi achado nas páginas da AWS 🧭, e só importa se a premissa da [seção 7.1](./rede-e-chegada-dos-arquivos.md#ligacao-core-aws) ou a da [seção 8.1](./rede-e-chegada-dos-arquivos.md#bucket-de-entrada) mudar. O PrivateLink do Snowflake, caminho descartado na [seção 7.5](./rede-e-chegada-dos-arquivos.md#power-bi-workgroup-publico), tem o mesmo ponto em aberto. | desenvolvedor | a edição do Snowflake ser reaberta, ou a premissa da seção 7.1, da 7.5 ou da 8.1 mudar |
| **Alarme de anomalia:** a [FAQ da AWS](https://aws.amazon.com/aws-cost-management/aws-cost-anomaly-detection/faqs/) diz que o recurso vale para todas as regiões comerciais, exige o Cost Explorer ativo e precisa de 10 dias de histórico por monitor, e nenhuma página lida cita São Paulo nem o preço. A lista de preços do Cost Explorer (2026-09-11) só tem produtos na Virgínia do Norte (API, armazenamento de dado granular) e nenhum item do alarme, então não há preço regional a cotar 🧭. Se ele não couber, o fallback é o AWS Budgets com limite fixo, sem decisão tomada. | desenvolvedor | o alarme não caber no orçamento (fallback: AWS Budgets) |
| **Linhas do pessimista:** o balanceador e o NAT estão confirmados e entram no v1 com o uso das [seções 7.3 e 7.4](./rede-e-chegada-dos-arquivos.md#rede-e-acesso). O KMS depende do security design e entra na tabela de componentes se for confirmado. | desenvolvedor | o security design confirmar o KMS |
| **Ambientes não produtivos:** a linha está calculada na [seção 4.4](./ambientes-operacao-e-recuperacao.md#custo-nao-producao). O valor de N e o dimensionamento da homologação são 🧮, e se medem na implementação. | desenvolvedor | a implementação medir N e a homologação reduzida |
| **Premissas do ×10:** o ponto de mudança de cada componente é 🧮 e a medir; o fator ×10 não tem origem em documento lido. | desenvolvedor | a implementação medir o ponto de mudança de cada componente |
| <a name="ti-19-capacidade-redshift-64gb"></a>**Capacidade da base do Redshift:** substituído pelo [`ti-26` da ADR 0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-26-xs-e-esquema) (XS e esquema). | desenvolvedor | ver o `ti-26` da ADR 0017 |
| **Número de bancos da source 1:** são dois, premissa de projeto ([contexto, seção 3](../../intention/business-context.md#premissa-bancos-source-1)), e cada banco a mais soma uma réplica. | desenvolvedor | o número de bancos mudar |
| **Gateway do Power BI:** o caminho de partida é o endpoint público do Snowflake com network policy ([seção 7.5](./rede-e-chegada-dos-arquivos.md#power-bi-workgroup-publico)). Se o teste do refresh mostrar que o gateway é necessário, o host entra no custo ([ADR 0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-30-gateway-do-power-bi)). O teste está no [`ti-37`](./pontos-em-aberto.md#ti-37-power-bi-refresh-snowflake). | desenvolvedor | ver [`ti-37`](./pontos-em-aberto.md#ti-37-power-bi-refresh-snowflake) |
| **Medições reais:** créditos de uso do Snowflake, duração da carga e do batch, e latência são premissas até a implementação, e viram issue de implementação. Os valores de RPO, RTO e N estão na [medição real](./pontos-em-aberto.md#ti-18-medicao-rpo-rto-n). | desenvolvedor | ver [TI-18](./pontos-em-aberto.md#ti-18-medicao-rpo-rto-n) |
| **Estágios 1 e 2:** sem multiplicador de volume ([A1](../../intention/business-context.md#14-pontos-em-aberto)). | desenvolvedor | o gatilho de cada estágio ocorrer (contrato com varejista grande ou marketplace; lançamento de conta digital e cartão) |
| **MWAA ou Airflow em contêiner:** o custo em São Paulo é conhecido (R$ 3.383 contra R$ 1.066) e não decide (ADR 0008); o ponto fica a reconfirmar pelo desenvolvedor. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Horas de fechamento manual (P12):** 600 h/mês, premissa 🧮 sem dado público que ligue esforço a volume ([contexto, seção 3](../../intention/business-context.md#premissas-numeradas)). | desenvolvedor | sem gatilho, revisar se aparecer caso real |

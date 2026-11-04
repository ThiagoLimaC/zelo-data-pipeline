---
Status: Em vigor
Versão: 1.1
Atualizado em: 2026-11-04
---

# Infrastructure design doc do pipeline v1

> **Escopo:** detalha a infraestrutura do v1 abaixo da visão geral da [implantação no HLD](./system-design-hld.md#4-implantação): quais componentes existem e por quê, quanto custam por mês contra os dois tetos do [orçamento](../intention/business-context.md#orcamento-teto-plataforma), até onde a infraestrutura cresce e como o custo é acompanhado. Descreve também os ambientes e o que roda em cada um, a operação (papéis, deploy, rollback e backfill) e a falha e recuperação, com a matriz de falhas e as metas de RPO e RTO. Absorve o custo que antes morava no documento de matriz de custo, que deixa de existir. Não decide nenhuma escolha de ferramenta: cada uma está na ADR citada, e este documento reúne a evidência. Rede e chegada dos arquivos entram em versão seguinte deste documento. A terminologia segue o [glossário](../glossario.md).

## 1. Como ler este documento

### 1.1 Como ler

- **Teto base:** ~R$ 301 mil por mês. Dimensiona o design.
- **Teto conservador:** ~R$ 95 mil por mês. Testa a sensibilidade do mesmo design, reduzindo parâmetros ajustáveis, sem exigir outra stack ([contexto, seção 9](../intention/business-context.md#orcamento-teto-plataforma)).
- **Volume do v1:** 1,5 mi de contratos ativos e carteira de R$ 4,5 bi (P1 e P3, [contexto, seção 3](../intention/business-context.md#premissas-numeradas)). Os tetos refletem essa carteira. Os estágios 1 e 2 não têm volume definido e não entram nas tabelas ([A1](../intention/business-context.md#14-pontos-em-aberto)). As ADRs 0004 e 0007 não têm custo próprio a somar, e a 0007 só compara o Spark.
- **Marcas de origem:** o preço sem marca foi conferido na tabela oficial da AWS para São Paulo (`sa-east-1`) em 2026-10-11, e os do cenário pessimista, em 2026-11-03. O preço dos Estados Unidos multiplicado por fator (× 1,8 nas versões anteriores) foi aposentado: nenhuma linha do total o usa. 🧮 é premissa com a derivação na ADR que a usa, ou neste documento quando a linha é nova. 🧭 é inferência ou ponto ainda não verificado.
- **Produção e teste:** as linhas por componente da [seção 3.2](#custo-mensal) cobrem o ambiente de produção. O ambiente de teste entra em uma linha própria, com a conta na [seção 4.4](#custo-nao-producao).

### 1.2 Donos dos fatos

<a name="donos-dos-fatos"></a>
Os fatos abaixo aparecem em outros documentos. O dono de cada um é a linha indicada na segunda coluna. Só os documentos da terceira coluna repetem o valor, e nas ADRs ele é o valor da data da decisão, sempre ao lado do link para o dono. Os demais apontam para o dono sem repetir o número (regra da [política de referências cruzadas](../referencias-cruzadas.md#4-dono-do-fato)). Esta tabela é a única dos donos: o gatilho de 120 horas tem como dono a [ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#gatilho-custo-120-horas), porque o gatilho é decisão e este documento não decide nada.

| Fato | Dono | Cópias permitidas |
| --- | --- | --- |
| Câmbio de R$ 5,50 por US$ | [linha do câmbio](#premissa-cambio) | ADRs [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0007](../decisions/0007-processar-em-batch-diario-com-sql-serverless.md), [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md), [0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), [0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) e [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md), onde a frase faz conta ou comparação; a [ADR 0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md) aponta sem o número |
| Percentual do custo total sobre os tetos (1,8% e 5,8%) | [linha do percentual do total](#custo-total-pct-teto) | o percentual de cada linha, nas ADRs 0005, 0006, 0008, 0010, 0011 e 0012, é o da data da decisão, com a frase "os tetos são os da data desta decisão" |
| Gatilho de custo de 120 horas de uso do Redshift Serverless por mês | [linha de custo da tabela de gatilhos da ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#gatilho-custo-120-horas) | este documento e o [HLD](./system-design-hld.md), sempre com link |
| Uso do Redshift Serverless de 60 horas por mês | [linha do uso do Redshift](#premissa-uso-redshift) | ADRs 0007 e 0010, onde a frase faz conta ou comparação |
| Base de 4 RPU (unidades de processamento do Redshift Serverless) | [linha do uso do Redshift](#premissa-uso-redshift) | ADRs 0007 e 0010, onde a frase faz conta ou comparação; o [HLD](./system-design-hld.md) aponta sem o número |
| Custo por contrato ativo (v1 e pessimista) | [bloco do custo por contrato ativo](#custo-por-contrato-ativo) | nenhuma; a gestão do custo aponta para o bloco |
| Periodicidade de revisão do custo | [regra de revisão](#revisao-do-custo) | nenhuma; o [mapa de restrições do HLD](./system-design-hld.md#6-como-o-design-atende-as-cinco-restrições) aponta sem repetir |
| Horas de teste por mês (N) e dimensionamento do teste reduzido | [conta do custo do teste](#custo-nao-producao) | nenhuma; as tabelas de [3.2](#custo-mensal) e [3.3](#custo-pessimista) só somam o resultado |
| Metas de RPO e RTO por camada | [tabela de metas](#metas-rpo-rto) | nenhuma; o [HLD](./system-design-hld.md#54-falha-e-recuperação) aponta sem repetir os valores |

## 2. Componentes e justificativa

<a name="componentes"></a>
A tabela lista os componentes que o [HLD](./system-design-hld.md#3-contêineres) já tem, cada um com a ADR ou a seção do HLD que o justifica. "Operado" segue o HLD: **time** é o que o time mantém, e **gerenciado** é serviço da AWS que o time só configura.

| Componente | O que faz | ADR ou seção do HLD | Operado |
| --- | --- | --- | --- |
| Função de extração | lê o lote das sources, valida o contrato, troca o CPF pelo identificador substituto e grava a partição | [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0013](../decisions/0013-manipular-o-lote-da-extracao-em-polars.md) | time |
| Réplica de leitura (source 1) | recebe a leitura do snapshot noturno, para a extração nunca tocar o banco primário | [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [HLD, implantação](./system-design-hld.md#4-implantação) | gerenciado |
| Mapa de identificadores | guarda a correspondência entre o CPF e o identificador substituto, com acesso restrito; o local está em aberto 🧭 | [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [security design](./security-design.md#identificador-substituto-e-mapeamento) | time 🧭 |
| Camada bruta (S3) | Parquet já mascarado, nunca reescrito, guardado por pelo menos 5 anos | [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) | gerenciado |
| Glue Data Catalog | cataloga as tabelas externas sobre a camada bruta 🧭 | [HLD, contêineres](./system-design-hld.md#3-contêineres) | gerenciado |
| Verificação de qualidade (Soda Core) | mede volume, frescor, validade e reconciliação | [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | time |
| Quarentena | tabela só com inserção, com o registro mascarado e a regra violada | [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | time |
| Transformação (dbt Core) | histórico SCD Type 2 e marts, em SQL, com versão fixada | [0009](../decisions/0009-transformar-com-dbt-core-no-redshift.md) | time |
| Redshift Serverless | camada tratada em tabelas nativas e marts por nível de acesso | [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md) | gerenciado |
| Mês fechado (S3) | cópia em Parquet, por mês e versão, com Object Lock | [0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) | gerenciado |
| Airflow (plano de controle) | agenda, repete e passa a data de processamento | [0007](../decisions/0007-processar-em-batch-diario-com-sql-serverless.md), [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | time |
| Banco de metadados do Airflow | guarda o estado do orquestrador | [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | gerenciado |
| Tarefas em contêiner | rodam o dlt, o dbt e os testes sob o Airflow | [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | time |
| Secrets Manager | guarda os segredos de conexão | [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | gerenciado |
| CloudWatch | logs, métricas e alarmes, e o estado de cada source | [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | gerenciado |
| Grafana | painel de operação por papel, lendo o CloudWatch | [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | time |
| Power BI e Excel | consumo em modo de importação; o gateway, se o refresh exigir, está em aberto 🧭 | [0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), [HLD, implantação](./system-design-hld.md#4-implantação) | gateway 🧭 |

<a name="candidatos"></a>
Três itens podem entrar na tabela, e ainda não entram porque a decisão não é deste documento. Cada um tem o dono que decide e aparece no [cenário pessimista](#custo-pessimista).

| Candidato | Para que serviria | Quem decide |
| --- | --- | --- |
| Balanceador | acesso à API do Airflow e ao Grafana | a rede e o acesso, tratados em versão seguinte deste documento |
| NAT (tradução de endereço de rede) ou endpoints de rede | saída de rede dos contêineres | a rede e o acesso, tratados em versão seguinte deste documento |
| KMS (serviço de gerenciamento de chaves) | chaves de criptografia gerenciadas pelo cliente | o [security design](./security-design.md) |

## 3. Custo, capacidade e crescimento

### 3.1 Premissas de custo

| Premissa | Valor | Origem |
| --- | --- | --- |
| <a name="premissa-cambio"></a>Câmbio | R$ 5,50 por US$ | premissa de projeto 🧮; esta linha é a dona do valor, e as ADRs guardam o da data de cada decisão |
| Região | São Paulo (`sa-east-1`) | [ADR 0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md) |
| Volume bruto em 12 meses | 269,0 GB (v1) | [contexto, seção 10](../intention/business-context.md#trajetoria-crescimento) |
| <a name="premissa-uso-redshift"></a>Uso do Redshift Serverless por mês | 60 h a 4 RPU e 100 GB armazenados (v1) | 🧮: cerca de 2 h por dia de batch e consulta; 100 GB é a camada tratada em 12 meses ([ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md)) |
| Usuários de consumo | 12 nominais e 3 simultâneos (v1) | P29 e P30, [contexto, seção 3](../intention/business-context.md#premissas-numeradas) |
| Licença de Power BI e de Excel | do cliente, fora do teto da plataforma | premissa de projeto |

Preços de São Paulo conferidos nas ADRs: Athena US$ 9 por TB lido; Athena Spark US$ 0,35 por DPU-hora (unidade de processamento de dados, a unidade de cobrança do Spark no Athena); Redshift Serverless US$ 0,5976 por RPU-hora; S3 Standard US$ 0,0405 por GB por mês; Fargate US$ 0,0696 por vCPU-hora e US$ 0,0076 por GB-hora (x86), US$ 0,0557 e US$ 0,00612 (ARM); Secrets Manager US$ 0,40 por segredo e US$ 0,000005 por chamada; CloudWatch US$ 0,135 por alarme padrão, US$ 0,90 por GB de log ingerido e US$ 0,0408 por GB armazenado. RDS (banco relacional gerenciado) para PostgreSQL, sob demanda, instância única: db.t4g.large US$ 0,275 por hora, db.t4g.micro US$ 0,034 por hora e disco de uso geral US$ 0,219 por GB por mês. O Amazon Managed Grafana não existe em São Paulo.

Preços de São Paulo conferidos em 2026-11-03 na lista de preços pública da AWS (publicada entre 2026-09-11 e 2026-11-03), páginas de [VPC e NAT Gateway](https://aws.amazon.com/vpc/pricing/), [Elastic Load Balancing](https://aws.amazon.com/elasticloadbalancing/pricing/), [KMS](https://aws.amazon.com/kms/pricing/), [Glue](https://aws.amazon.com/glue/pricing/), [MWAA](https://aws.amazon.com/managed-workflows-for-apache-airflow/pricing/) e [Redshift](https://aws.amazon.com/redshift/pricing/):

| Item | Preço em São Paulo |
| --- | --- |
| NAT Gateway | US$ 0,093 por hora e US$ 0,093 por GB processado |
| Application Load Balancer | US$ 0,034 por hora e US$ 0,011 por LCU-hora (unidade de capacidade do balanceador) |
| KMS, chave gerenciada pelo cliente | US$ 1 por chave por mês e US$ 0,03 por 10 mil requisições |
| Endereço IPv4 público | US$ 0,005 por endereço por hora |
| Endpoint de rede (interface) | US$ 0,021 por hora e US$ 0,01 por GB processado |
| Glue Data Catalog | US$ 1 por 100 mil objetos por mês e US$ 1 por 1 mi de requisições |
| Amazon Managed Workflows for Apache Airflow (MWAA), ambiente pequeno | US$ 0,84249 por hora (micro: US$ 0,498617); nós de trabalho e servidor web adicionais à parte |
| Redshift Serverless, armazenamento gerenciado | US$ 0,043 por GB por mês |
| Redshift Serverless, snapshot | US$ 0,0405 por GB por mês |

O armazenamento gerenciado de US$ 0,043 por GB confere com a linha do Redshift Serverless da ADR 0010 (100 GB, R$ 24 dos R$ 812). O Glue Data Catalog segue desprezível: poucas tabelas externas ficam muito abaixo de 100 mil objetos. O preço do Snowflake não está na lista da AWS e não foi lido.

### 3.2 Custo mensal por componente

<a name="custo-mensal"></a>
Em R$ por mês, câmbio de R$ 5,50, no volume do v1. As linhas de componente são de produção e vêm do bloco "Custo mensal" da ADR indicada. A linha de ambientes não produtivos vem da [seção 4.4](#custo-nao-producao).

| ADR | Componente | Premissa | v1 (R$ por mês) |
| --- | --- | --- | --- |
| [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) | Camada bruta (S3) | 5 anos ([security design](./security-design.md#retencao-camada-bruta)), 1.345 GB 🧮 | R$ 300,00 |
| [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md) | Réplicas de leitura | duas, db.t4g.large, 200 GB cada 🧮 | R$ 2.690,00 |
| [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | Airflow, plano de controle | 2 vCPU e 4 GB no Fargate (contêineres sem servidor da AWS), 730 h 🧮 | R$ 681,00 |
| [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | Banco de metadados do Airflow | db.t4g.micro e 20 GB 🧮 | R$ 161,00 |
| [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | Tarefas em contêiner | 4 vCPU e 16 GB por 90 h 🧮 | R$ 198,00 |
| [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | Secrets Manager | 10 segredos 🧮 | R$ 22,00 |
| [0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md) | Redshift Serverless | [uso do Redshift](#premissa-uso-redshift): 4 RPU, 60 h, 100 GB | R$ 812,00 |
| [0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) | Mês fechado (S3) | 5 anos ([security design](./security-design.md#55-donos-dos-prazos-copiados)), até 2 versões por mês, 36 GB 🧮 | R$ 8,00 |
| [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | CloudWatch | 20 alarmes e 20 GB de log 🧮 | R$ 118,00 |
| [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | Grafana | 0,5 vCPU e 1 GB no Fargate, 730 h 🧮 | R$ 170,00 |
| 0007 e 0009 | sem linha própria (computação e leitura contadas acima) | | R$ 0,00 |
| | Ambientes não produtivos | teste reduzido ligado N = 20 h por mês 🧮, conta em [4.4](#custo-nao-producao) | R$ 383,00 |
| | **Total** | | **R$ 5.543,00** |
| | <a name="custo-total-pct-teto"></a>% do teto base (~R$ 301 mil) | | 1,8% |
| | % do teto conservador (~R$ 95 mil) | | 5,8% |

O total soma abaixo do teto base. Os candidatos da [seção 2](#candidatos) não estão no total, e o [cenário pessimista](#custo-pessimista) os cobre, com o teste ligado o mês inteiro.

### 3.3 Custo lido contra os dois tetos

**Folga.** O v1 cabe nos dois tetos com folga. A [restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto) deixou de ser a que decide a escolha de ferramenta: ela continua exigindo previsibilidade, garantida pela computação cobrada só enquanto roda e pelo [gatilho de custo](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#gatilho-custo-120-horas) de 120 horas de uso por mês do Redshift Serverless.

| | Teto base | Teto conservador |
| --- | --- | --- |
| Teto mensal | R$ 301.000,00 | R$ 95.000,00 |
| Folga no v1 (R$ 5.543,00) | R$ 295.457,00 (o teto é 54 vezes o custo) | R$ 89.457,00 (o teto é 17 vezes o custo) |
| Folga no pessimista (R$ 8.798,00) | R$ 292.202,00 (o teto é 34 vezes) | R$ 86.202,00 (o teto é 11 vezes) |

**Teste do teto conservador.** O v1 e o pessimista cabem no conservador sem mudar parâmetro nenhum, com 5,8% e 9,3% dele. Os parâmetros que o teste reduziria, se o teto apertasse, são a frequência da carga (que corta horas de Redshift e de tarefas em contêiner), a retenção da camada tratada e as horas N do ambiente de teste ([seção 4.4](#custo-nao-producao)). A retenção da camada bruta e a do mês fechado são de 5 anos pela trilha e não entram como alavanca.

<a name="custo-pessimista"></a>
**Cenário pessimista.** Soma ao custo de produção do v1 (R$ 5.160) as linhas ainda não calculadas e os 5 anos da camada tratada, e troca o teste de N horas pelo teste ligado o mês inteiro. Cada uso é o máximo plausível, premissa 🧮 deste documento, e o preço é o de São Paulo da [seção 3.1](#31-premissas-de-custo).

| Linha | Premissa de uso máximo 🧮 | Conta | R$ por mês |
| --- | --- | --- | --- |
| NAT, horas | 2 gateways (2 zonas), 730 h | 2 × 0,093 × 730 × 5,50 | R$ 747,00 |
| NAT, tráfego | 540 GB, o dobro do volume bruto de 12 meses passando em um mês | 540 × 0,093 × 5,50 | R$ 276,00 |
| Balanceador | 2 (Airflow e Grafana), 730 h, 2 LCU cada | 2 × (0,034 × 730 + 0,011 × 2 × 730) × 5,50 | R$ 450,00 |
| KMS | 10 chaves e 1 mi de requisições por mês | (10 × 1 + 100 × 0,03) × 5,50 | R$ 72,00 |
| Endereço IPv4 público | 6 endereços: 1 por gateway NAT e 1 por zona de cada balanceador, 730 h | 6 × 0,005 × 730 × 5,50 | R$ 120,00 |
| Camada tratada em 5 anos | 511 GB (100 GB em 12 meses, [ADR 0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md)); os 100 GB do v1 já estão na linha do Redshift, o acréscimo é de 411 GB, no armazenamento gerenciado do Redshift | 411 × 0,043 × 5,50 | R$ 97,00 |
| Ambientes não produtivos | teste reduzido ligado o mês inteiro, [conta em 4.4](#custo-nao-producao) | soma da coluna "ligado o mês inteiro" | R$ 1.876,00 |
| **Acréscimo** | | | **R$ 3.638,00** |
| **Total pessimista** (5.160 + 3.638) | | | **R$ 8.798,00** |
| % do teto base / do conservador | | | 2,9% / 9,3% |

Os 511 GB inteiros custariam R$ 121 por mês no mesmo preço. O snapshot do Redshift (US$ 0,0405 por GB) não entra: a camada tratada não tem snapshot agendado ([seção 6.2](#protecao-do-que-nao-se-refaz)), e uma cópia completa de 100 GB custaria R$ 22 por mês.

<a name="custo-por-contrato-ativo"></a>
**Custo por contrato ativo.** É o custo total dividido pelos 1,5 mi de contratos ativos do v1 (P1).

| | Custo total | Por contrato ativo por mês |
| --- | --- | --- |
| v1 | R$ 5.543,00 | R$ 0,0037 |
| Pessimista | R$ 8.798,00 | R$ 0,0059 |
| Teto base | R$ 301.000,00 | R$ 0,2007 |
| Teto conservador | R$ 95.000,00 | R$ 0,0633 |

**Leitura das linhas.**

- As duas maiores linhas são as réplicas de leitura (R$ 2.690) e o Airflow (R$ 1.062, a soma das quatro linhas dele), juntas ~68% do total.
- O motor é a terceira maior linha (R$ 812), e o Redshift Serverless custa R$ 317 por mês a mais que o Athena (R$ 495 na premissa de 10 TB lidos). O Snowflake Standard no mesmo uso custaria ~R$ 1.045 e levaria o total a ~R$ 5.776, e o Enterprise, ~R$ 1.557, a ~R$ 6.288. Os preços do Snowflake não foram conferidos em São Paulo.
- O custo também não exclui o MWAA, o Airflow gerenciado da AWS (o ambiente pequeno custa R$ 3.383 por mês em São Paulo, só o ambiente, contra R$ 1.062 do Airflow em contêiner; o micro, R$ 2.002). A [ADR 0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) mantém o Airflow em contêiner e registra o ponto a reconfirmar.
- O Redshift Serverless a 60 horas por mês (R$ 812) fica abaixo do [gatilho de custo](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#gatilho-custo-120-horas) de 120 horas (~R$ 1.578 de computação a 4 RPU), com folga de duas vezes na premissa.
- O benefício das horas (R$ 453,6 mil por ano, P12 em 600 h) cobre o engenheiro (R$ 216 mil por ano) sozinho, então o teto é positivo mesmo sem captura de vazamento (~R$ 20 mil/mês, dos quais o total usa ~28%). O vazamento (P17), a premissa mais incerta, define os tetos acima desse piso ([contexto, seção 9](../intention/business-context.md#orcamento-teto-plataforma)).

**Alavancas de custo, sem necessidade hoje.** O processador ARM (arquitetura de menor custo da AWS) no Fargate leva o plano de controle do Airflow de R$ 681 a R$ 546 e o Grafana de R$ 170 a R$ 136. O painel no Power BI em vez do Grafana (ADR 0012) corta mais R$ 136. A réplica de leitura restaurada por noite numa instância temporária também reduziria a maior linha, e não foi avaliada (ADR 0006).

### 3.4 Capacidade e crescimento

O dimensionamento do design usa o volume do v1 (P28). O volume em linhas e GB por entidade está na [seção 10 do contexto de negócio](../intention/business-context.md#trajetoria-crescimento). Os snapshots diários de contratos, de parcelas e de pagamentos são cerca de 98% do volume bruto, então a decisão de manter snapshot completo ([ADR 0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md)) é a que mais pesa no armazenamento e na leitura.

<a name="crescimento-x10"></a>
**Leitura do ×10.** O ×10 é uma sensibilidade sobre o volume do v1 (269,0 GB em 12 meses), e não a previsão dos estágios 1 e 2, que seguem sem multiplicador ([A1](../intention/business-context.md#14-pontos-em-aberto)). O fator vem da definição do escopo e não tem origem em documento lido. A tabela diz, por componente, o que escala com o volume e o que muda de degrau, e soma só a produção: o teste reduzido da [seção 4.4](#custo-nao-producao) fica fixo, porque roda sobre dado sintético pequeno. O ponto de mudança de cada degrau é premissa 🧮, sem medição até a implementação.

| Componente | Comportamento no ×10 | Ponto de mudança 🧮 | R$ por mês no ×10 |
| --- | --- | --- | --- |
| Camada bruta e mês fechado (S3) | escala com o volume | nenhum, o S3 não muda de degrau | R$ 3.080,00 (R$ 300,00 e R$ 8,00 viram R$ 3.000,00 e R$ 80,00) |
| Redshift Serverless | horas e armazenamento escalam com o volume (60 h viram 600 h; 100 GB viram 1.000 GB) | a base de 4 RPU, que suporta até 32 TB de armazenamento e 64 GB de memória (16 GB por RPU), longe dos 1.000 GB do ×10; o [gatilho de 120 horas](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#gatilho-custo-120-horas) dispara antes, com o volume dobrado | R$ 8.125,00 |
| Réplicas de leitura | degrau por banco (cada banco soma uma réplica de R$ 1.345), e não por volume analítico | o tamanho do banco do core, que nenhum documento do projeto traz; o disco de 200 GB por réplica é premissa da ADR 0006 | R$ 2.690,00 |
| Tarefas em contêiner | escalam com as horas de execução (90 h viram 900 h) | nenhum | R$ 1.980,00 |
| Airflow, plano de controle e banco de metadados | degrau: ficam fixos até o escalonador não dar conta das tarefas simultâneas | o escalonador de 1 vCPU, sem medição | R$ 842,00 (R$ 681,00 e R$ 161,00) |
| Secrets Manager e Grafana | fixos | nenhum | R$ 192,00 (R$ 22,00 e R$ 170,00) |
| CloudWatch | o log escala com o volume (20 GB viram 200 GB), e os 20 alarmes ficam fixos | nenhum | R$ 1.050,00 |
| **Total** | | | **R$ 17.959,00** |

O total do ×10 é ~6,0% do teto base e ~18,9% do conservador, ou seja, a sensibilidade cabe nos dois tetos, sem contar os degraus da base do Redshift e do escalonador do Airflow, que ainda não têm número.

**Capacidade da base do Redshift.** O limite de 100 colunas por tabela está conferido contra o [dicionário](./lld/sources/dicionario-das-sources.md#dicionario-source-1) (contratos tem 19 e parcelas 7 na source, longe de 100). Os 64 GB da base de 4 RPU são de memória (16 GB por RPU), e não de armazenamento: a mesma página da [documentação da AWS](https://docs.aws.amazon.com/redshift/latest/mgmt/serverless-capacity.html) diz que a base suporta até 32 TB de armazenamento gerenciado, e acima de 32 TB a base não pode ficar abaixo de 8 RPU. O armazenamento de 511 GB em 5 anos e de 1.000 GB no ×10 cabe com folga. O gatilho de capacidade da [ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md) (uso de memória acima de 64 GB) continua valendo e só se mede no workgroup real.

### 3.5 Gestão do custo ao longo do tempo

<a name="gestao-do-custo"></a>
A gestão do custo tem quatro peças, e nenhuma delas é alocação por tag nem chargeback, porque o cliente é um só.

- **Orçamento.** Os dois tetos do [contexto de negócio](../intention/business-context.md#orcamento-teto-plataforma) são o orçamento. A leitura do mês compara a fatura com os dois.
- **Previsão por estágio.** O v1 é o estágio medido em [3.2](#custo-mensal). Os estágios 1 e 2 não têm multiplicador ([A1](../intention/business-context.md#14-pontos-em-aberto)), então a previsão deles só existe depois que o volume for definido, aplicando o método do [×10](#crescimento-x10) ao volume novo.
- **Alarme de anomalia.** O AWS Cost Anomaly Detection, com um monitor sobre os serviços da conta e uma assinatura que envia o alerta por e-mail ou por SNS (serviço de notificação da AWS) ao time de dados. Ele cobre os serviços que não têm gatilho próprio (NAT, réplicas e S3). Segundo a [documentação da AWS](https://docs.aws.amazon.com/cost-management/latest/userguide/getting-started-ad.html), um serviço novo precisa de 10 dias de histórico antes de gerar alerta, e o SNS é cobrado à parte. O gatilho de 120 horas do Redshift Serverless continua valendo e tem como dono a ADR 0010.
- **Custo por contrato ativo.** O valor derivado e o do pessimista estão no [bloco da seção 3.3](#custo-por-contrato-ativo). A gestão só define o acompanhamento: no fechamento do mês, a fatura do mês dividida pelos contratos ativos do mês entra ao lado do valor derivado, e uma divergência persistente é motivo de revisão.

<a name="revisao-do-custo"></a>
**Regra de revisão.** O custo é revisado todo mês, com a fatura do mês anterior, e fora de data sempre que uma premissa mudar (preço, volume ou componente), como o [mapa de restrições do HLD](./system-design-hld.md#6-como-o-design-atende-as-cinco-restrições) já exige. A revisão atualiza as tabelas de [3.2](#custo-mensal) e [3.3](#custo-pessimista), e o gatilho de 120 horas e o alarme de anomalia ficam como estão.

### 3.6 Pontos em aberto do custo

- **Preços não conferidos em São Paulo:** o Snowflake, que não está na lista da AWS e só importa se a ADR 0010 for reaberta. Os endpoints de rede têm preço conferido e não entram no pessimista, porque são alternativa ao NAT e a escolha é da rede.
- **Alarme de anomalia:** a [FAQ da AWS](https://aws.amazon.com/aws-cost-management/aws-cost-anomaly-detection/faqs/) diz que o recurso vale para todas as regiões comerciais, exige o Cost Explorer ativo e precisa de 10 dias de histórico por monitor, e nenhuma página lida cita São Paulo nem o preço. A lista de preços do Cost Explorer (2026-09-11) só tem produtos na Virgínia do Norte (API, armazenamento de dado granular) e nenhum item do alarme, então não há preço regional a cotar 🧭. Se ele não couber, o fallback é o AWS Budgets com limite fixo, sem decisão tomada.
- **Linhas do pessimista:** o balanceador e o NAT dependem da decisão de rede, e o KMS, do security design. Entram na tabela de componentes se forem confirmados.
- **Ambientes não produtivos:** a linha está calculada na [seção 4.4](#custo-nao-producao). O valor de N e o dimensionamento do teste são 🧮, e se medem na implementação.
- **Premissas do ×10:** o ponto de mudança de cada componente é 🧮 e a medir; o fator ×10 não tem origem em documento lido.
- **Capacidade da base do Redshift:** o espaço está conferido na documentação (32 TB). A memória de 64 GB só se confirma no workgroup real. A página de capacidade lista as regiões com 4 RPU sem incluir São Paulo, e a ADR 0010 cita um anúncio de 2026-05-29 que a inclui 🧭.
- **Número de bancos da source 1:** são dois, premissa de projeto ([contexto, seção 3](../intention/business-context.md#premissa-bancos-source-1)), e cada banco a mais soma uma réplica.
- **Gateway do Power BI:** o conector para Redshift existe, e a necessidade de gateway no refresh agendado não foi verificada. Se o gateway for necessário, o host entra no custo ([ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md) e [HLD](./system-design-hld.md#4-implantação)).
- **Medições reais:** horas de uso do Redshift Serverless, duração do snapshot e do batch, e latência são premissas até a implementação, e viram issue de implementação.
- **Estágios 1 e 2:** sem multiplicador de volume ([A1](../intention/business-context.md#14-pontos-em-aberto)).
- **MWAA ou Airflow em contêiner:** o custo em São Paulo é conhecido (R$ 3.383 contra R$ 1.062) e não decide (ADR 0008); o ponto fica a reconfirmar pelo desenvolvedor.
- **Horas de fechamento manual (P12):** 600 h/mês, premissa 🧮 sem dado público que ligue esforço a volume ([contexto, seção 3](../intention/business-context.md#premissas-numeradas)).
- **Pontos de teste que não são de custo:** a transação entre contrato e parcelas, o prazo do Object Lock e os adaptadores de qualidade estão nas ADRs 0005, 0009, 0011 e 0012 e nos [pontos em aberto do HLD](./system-design-hld.md#7-pontos-em-aberto).
- **Normas:** fechado. Os arts. 15 a 17 da Res. CMN 4.893 e a Res. CD/ANPD nº 19/2024 foram conferidos nos portais oficiais em 2026-11-03 ([normas citadas](../normas.md)). Resta a Compliance dizer se o serviço de nuvem é "relevante" e se a comunicação do art. 15 se aplica a uma contratação no Brasil ([ADR 0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md)).

## 4. Ambientes e implantação por ambiente

<a name="ambientes"></a>
### 4.1 Dois ambientes em uma conta

O v1 tem dois ambientes, produção e teste, na mesma conta AWS e na região de São Paulo (é um projeto de portfólio). A AWS recomenda uma conta por ambiente, porque a conta é a fronteira de isolamento mais forte ([AWS, benefícios de várias contas](https://docs.aws.amazon.com/whitepapers/latest/organizing-your-aws-environment/benefits-of-using-multiple-aws-accounts.html)). A conta única custa menos operação para um engenheiro ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)), e o isolamento mais fraco é compensado por política. O Data Analytics Lens da AWS não traz orientação de ambientes de desenvolvimento e de homologação, então as alternativas desta seção são inferência 🧭.

| Recurso | Produção | Teste | Como se separa |
| --- | --- | --- | --- |
| Camada bruta e mês fechado (S3) | buckets de produção, com Object Lock | bucket de teste, sem Object Lock | bucket próprio: a retenção padrão do Object Lock vale para o bucket inteiro, e o teste não pode herdar os 5 anos ([seção 6.2](#protecao-do-que-nao-se-refaz)) |
| Camada tratada e marts (Redshift Serverless) | namespace e workgroup de produção | namespace e workgroup de teste, com limite de RPU | namespace e workgroup distintos ([AWS, namespace e workgroup](https://docs.aws.amazon.com/redshift/latest/mgmt/serverless-workgroup-namespace.html)) |
| Computação | Airflow, tarefas em contêiner e Grafana | Airflow e tarefas em contêiner (as tarefas reduzidas), mais o gerador-de-dados; sem Grafana | recursos nomeados com prefixo de ambiente (`prod-` e `teste-`) |
| Banco de metadados do Airflow | RDS | RDS micro | instâncias distintas |
| Banco da source 1 | réplicas de leitura do core | banco sintético em RDS micro | o teste nunca aponta para o core |

A mitigação do isolamento fraco tem três partes, e a implementação as confere:

- **Política de IAM por prefixo de nome e por recurso.** O papel de execução de teste só alcança o bucket e o workgroup de teste e os recursos `teste-`. O de produção só alcança os de produção. Os segredos seguem a mesma divisão, e a regra de segredos e credenciais está no [security design](./security-design.md#81-segredos-e-credenciais), sem repetir valor aqui.
- **Limite de RPU no workgroup de teste.** Um teste que fuja do controle não consome o orçamento de produção.
- **Papel da CI restrito por recurso e por prefixo.** O papel de teste não alcança produção, e o de produção só é assumido depois da aprovação ([seção 5.2](#deploy-e-promocao)).

Duas alternativas ficam fora: uma conta por ambiente, que a AWS recomenda e que custa mais operação, e o teste efêmero sob demanda, que exige um procedimento repetível de criação e remoção, tarefa da infraestrutura como código prevista para a v2.

<a name="origem-do-dado-do-teste"></a>
### 4.2 Origem do dado do teste

O gerador-de-dados roda como tarefa em contêiner (Fargate) no ambiente de teste, com semente fixa. Ele semeia um banco pequeno no papel da réplica da source 1 e grava os arquivos das sources 5, 7 e 8 no bucket de teste. O dado é sintético e reproduzível, no padrão do [LLD de consistência do mês fechado](./lld/consistencia-mes-fechado.md), e o gerador é versionado junto do pipeline. O teste roda no ambiente real, com o contrato e a carga de produção.

O ddf não roda em ambiente nenhum: continua ferramenta do desenvolvedor, e rodá-lo no pipeline depende de um fato do contexto ([cargas](./lld/sources/cargas.md)). No bucket de teste convivem os arquivos de entrada, que o gerador grava, e a camada bruta, que o Airflow grava a partir deles e da réplica sintética, como em produção. Onde exatamente os arquivos de entrada caem no bucket é decisão da rede e da chegada dos arquivos, em versão seguinte deste documento. Se o gerador demorar demais, um snapshot sintético pré-gerado vira otimização, sem mudar o desenho.

<a name="diagrama-de-implantacao"></a>
### 4.3 Diagrama de implantação por ambiente

![Implantação por ambiente: o core de empréstimos (externo) alimenta a produção pela réplica de leitura. A produção tem Grafana, CloudWatch, Airflow e tarefas, buckets com Object Lock, banco de metadados e Redshift Serverless. O teste tem banco sintético, gerador-de-dados, Airflow e tarefas reduzidos, bucket sem Object Lock, banco de metadados e Redshift Serverless com limite de RPU. A CI com acesso por OIDC faz o deploy automático no teste e, com aprovação, em produção](../assets/svg/infra-implantacao-ambientes.svg)

*Figura 1. Implantação por ambiente. Verde é dado, azul é computação, amarelo é o core externo e roxo é a CI. A borda tracejada marca o que o teste liga por N horas. A rede entre o core e a AWS e a chegada dos arquivos não estão desenhadas, porque entram em versão seguinte. O Secrets Manager e o CloudWatch existem nos dois ambientes (o do teste custa pouco, conforme a conta abaixo) e só o CloudWatch de produção está desenhado. Fonte editável: [`infra-implantacao-ambientes.drawio`](../assets/drawio/infra-implantacao-ambientes.drawio).*

<a name="custo-nao-producao"></a>
### 4.4 Custo dos ambientes não produtivos

O teste do v1 é reduzido (RDS micro, tarefas em Fargate mínimo, Airflow no tamanho de produção, Redshift na base) e fica ligado N horas por mês. O valor de N é premissa 🧮: 20 horas, uma hora de execução por dia útil. O cenário pessimista liga tudo o mês inteiro. O Redshift Serverless cobra só pelo uso, então "ligado o mês inteiro" vale, para ele, o mesmo uso de produção (60 h, [uso do Redshift](#premissa-uso-redshift)). As tarefas em contêiner do teste vão a 90 h, como as de produção. Em R$ por mês, com os preços da [seção 3.1](#31-premissas-de-custo) e o câmbio de R$ 5,50:

| Linha | Premissa 🧮 | Conta | N = 20 h | Ligado o mês inteiro |
| --- | --- | --- | --- | --- |
| Redshift Serverless, computação | 4 RPU na base; 20 h, ou 60 h | 4 × 0,5976 × h × 5,50 | R$ 263,00 | R$ 789,00 |
| Redshift Serverless, armazenamento | 10 GB | 10 × 0,043 × 5,50 | R$ 2,00 | R$ 2,00 |
| Airflow, plano de controle | 2 vCPU e 4 GB; 20 h, ou 730 h | (2 × 0,0696 + 4 × 0,0076) × h × 5,50 | R$ 19,00 | R$ 681,00 |
| Banco de metadados do Airflow | db.t4g.micro e 20 GB; 20 h, ou 730 h | (0,034 × h + 20 × 0,219) × 5,50 | R$ 28,00 | R$ 161,00 |
| Banco sintético (papel da réplica) | db.t4g.micro e 20 GB; 20 h, ou 730 h | (0,034 × h + 20 × 0,219) × 5,50 | R$ 28,00 | R$ 161,00 |
| Tarefas em contêiner e gerador-de-dados | 1 vCPU e 4 GB; 20 h, ou 90 h | (0,0696 + 4 × 0,0076) × h × 5,50 | R$ 11,00 | R$ 50,00 |
| Secrets Manager | 10 segredos | 10 × 0,40 × 5,50 | R$ 22,00 | R$ 22,00 |
| Bucket de teste (S3) | 5 GB | 5 × 0,0405 × 5,50 | R$ 1,00 | R$ 1,00 |
| CloudWatch | 5 alarmes e 1 GB de log | (5 × 0,135 + 1 × 0,90) × 5,50 | R$ 9,00 | R$ 9,00 |
| **Total** | | | **R$ 383,00** | **R$ 1.876,00** |

O primeiro total entra na [tabela 3.2](#custo-mensal), e o segundo, no [cenário pessimista](#custo-pessimista). O teste não roda Grafana: a conferência do painel é feita em produção ([seção 5.1](#papeis-e-rotinas)). O disco dos bancos conta o mês inteiro nas duas colunas. Como ligar e desligar o teste (parar o banco, subir a tarefa sob demanda) é detalhe de implementação.

## 5. Operação

<a name="operacao"></a>
<a name="papeis-e-rotinas"></a>
### 5.1 Papéis e rotinas

A [restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro) pede operação por um engenheiro de dados mais o time atual. O modelo tem três papéis, sem plantão. O que se espera do time de dados e da Controladoria descreve a expectativa do desenho, e não um compromisso das duas áreas.

| Papel | O que faz | Quando |
| --- | --- | --- |
| Engenheiro de dados | age nos alarmes, aprova o deploy em produção e faz o backfill | no alarme, no deploy e quando o painel mostra um período a refazer |
| Time de dados | recebe o alerta de source atrasada e consulta o painel de estado | diariamente, depois da carga |
| Controladoria | consome o estado do fechamento no painel | entre D+1 e D+5 |

Duas rotinas dão dono a cada alarme:

- **Conferência diária.** Depois da carga, o time de dados confere no Grafana o estado de cada source e do lote do dia. Uma carga falha ou uma source atrasada vira ação do engenheiro de dados.
- **Revisão mensal.** Acontece junto da [revisão de custo](#revisao-do-custo) e registra as horas gastas operando o Airflow. Essas horas medem o gatilho de revisão da [ADR 0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) (o time gastar mais horas operando o Airflow do que o ganho de custo sobre o MWAA justifica).

O monitoramento em si (alarmes, métricas e o painel por papel) é o da [ADR 0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) e do fluxo de alerta de atraso do [HLD](./system-design-hld.md#53-alerta-de-atraso). Segredos e acesso seguem o [security design](./security-design.md#81-segredos-e-credenciais), que é o dono do que cada papel alcança.

<a name="deploy-e-promocao"></a>
### 5.2 Deploy e promoção

A CI faz o deploy no teste e, com a aprovação do desenvolvedor, em produção. O ambiente de produção na CI exige aprovação manual, e o acesso à AWS é por OIDC, sem chave guardada: a CI assume um papel de vida curta, e o papel de cada ambiente está restrito por recurso e por prefixo ([seção 4.1](#ambientes)). O papel OIDC aparece no [security design](./security-design.md#81-segredos-e-credenciais). A implementação do workflow é issue própria, e este documento descreve o procedimento e o desenho da CI sem escolher ferramenta de infraestrutura como código.

O procedimento de base, para cada alteração:

1. A CI constrói a imagem e a registra com o digest fixo, o identificador imutável da imagem (a tag pode mudar de alvo, o digest não).
2. A CI cria uma revisão nova da task definition do teste, apontando para esse digest, e faz o deploy no teste.
3. O gerador-de-dados semeia o teste, a carga roda e os testes de dados conferem o resultado.
4. Com a aprovação do desenvolvedor, a CI promove a mesma imagem: cria uma revisão nova da task definition de produção, com o mesmo digest, e faz o deploy. Nada é reconstruído entre os dois ambientes, então o que foi testado é o que vai para produção.

Ficam descartadas a promoção manual por comando como procedimento final e o checklist no console com tag mutável, que perdem a reprodutibilidade (o aprendizado e a prática de mercado da CI pesaram na escolha). A escolha de empacotar o Airflow e as tarefas em contêiner é da [ADR 0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md).

<a name="rollback"></a>
### 5.3 Rollback

O rollback volta à revisão anterior da task definition, que a CI deixa ativa. Vale por tipo de componente:

- **Serviços do ECS (Airflow e Grafana).** O circuit breaker de deploy fica ligado: se o deploy não estabiliza, o ECS reverte sozinho para a última versão estável ([AWS, circuit breaker](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/deployment-circuit-breaker.html)). O rollback manual aponta o serviço de volta para a revisão anterior. Isso vale só para serviços.
- **Tarefas avulsas (dlt e dbt).** Não são serviços e não têm circuit breaker. O rollback é rodar de novo a tarefa na revisão anterior. A revisão anterior precisa continuar ativa, porque uma revisão desregistrada passa a INACTIVE e não roda tarefa nova ([AWS, estado da task definition](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-definition-state.html)), então a CI nunca desregistra a revisão anterior. Não há página da AWS que use o termo "rollback" para tarefa avulsa, e o procedimento em si é inferência 🧭 a confirmar na implementação.

O rollback de código não desfaz o dado que a versão ruim gravou. Para isso, o engenheiro de dados reexecuta o período pelo [backfill](#backfill), seguro de repetir porque a carga é idempotente por data ([regra 1](./engineering-guidelines.md#regra-determinismo-idempotencia)).

<a name="backfill"></a>
### 5.4 Backfill

O `catchup` fica desligado em todas as DAGs, então o Airflow nunca reprocessa período por conta própria. O backfill é explícito, feito pelo engenheiro de dados com o comando do Airflow `airflow backfill create`, com `--from-date`, `--to-date` e `--reprocess-behavior`, ou pela interface do Airflow ([Airflow, DAG runs](https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/dag-run.html) e [referência da linha de comando](https://airflow.apache.org/docs/apache-airflow/stable/cli-and-env-variables-ref.html)). O `--reprocess-behavior` aceita `none` (padrão), `completed` e `failed`, e diz o que fazer quando já existe execução para a data.

1. Defina o período e o `--reprocess-behavior`. Apagar os DAG runs e depois fazer backfill reexecuta tudo, então apague só o que for refazer.
2. Rode o backfill. O caminho é o mesmo da carga e do fechamento, com o período como parâmetro ([LLD](./lld/consistencia-mes-fechado.md#reexecucao-e-backfill)).
3. Confira a contagem e a soma de verificação por unidade de consistência, com diferença zero ([guidelines](./engineering-guidelines.md#reprodutibilidade-mes-fechado)).

Um período que toca um mês fechado nunca sobrescreve a versão fechada: gera uma versão nova, como a [revisão de mês fechado](./lld/consistencia-mes-fechado.md#revisao) do LLD. Fica descartada, por ora, uma DAG de reprocesso própria. O gatilho de revisão dela é a validação do período virar fonte de erro.

## 6. Falha e recuperação

<a name="metas-rpo-rto"></a>
### 6.1 Metas de RPO e RTO

O RPO (recovery point objective) é a quantidade de dado que se aceita perder, medida em tempo. O RTO (recovery time objective) é o tempo máximo para voltar a operar ([AWS, REL13-BP01](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/rel_planning_for_recovery_objective_defined_recovery.html)). O Data Analytics Lens pede o mesmo caminho para análise: combinar RPO e RTO com o negócio e desenhar a recuperação por camada ([AWS, BP 6.5](https://docs.aws.amazon.com/wellarchitected/latest/analytics-lens/best-practice-6.5---build-a-disaster-recovery-dr-plan-for-the-analytics-infrastructure-and-the-data..html)). A [ADR 0003](../decisions/0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md) só admite meta com fato no contexto de negócio. O fato é a [janela tolerada de indisponibilidade](../intention/business-context.md#janela-indisponibilidade-regua): o prazo da régua (prévia gerencial em D+1 e mês fechado em D+5) é o tempo que o negócio tolera esperar. As metas são por camada, porque só a camada bruta guarda o histórico diário.

| Camada | RPO | RTO | Como se cumpre |
| --- | --- | --- | --- |
| Bruta | 0 | 1 dia útil | dado já gravado, imutável e com Object Lock, depois que a retenção por versão cobrir os objetos já gravados ([6.2](#protecao-do-que-nao-se-refaz)) |
| Tratada | 1 dia | 1 dia útil | recovery points de 24 h do Redshift Serverless e reexecução do período sobre a bruta; sem snapshot agendado |
| Mês fechado | 0 | 1 dia útil | cópia versionada com Object Lock ([ADR 0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)) |
| Orquestrador (Airflow) | cerca de 5 minutos no banco de metadados | 1 dia útil | recriado do código; o RDS envia os logs de transação a cada 5 minutos, e sem o backup o histórico de execuções se perde |

Dentro de D+1 a D+5, o RTO é o que cabe antes do prazo da régua. Todos os valores são premissa 🧮 até medir o tempo real do reprocesso na implementação, e o RPO do orquestrador vale enquanto o backup em ponto no tempo estiver ligado. Ficam descartadas uma meta única do pipeline, que esconderia a diferença entre as camadas, e um RTO de 4 horas úteis, que exigiria snapshot agendado e ensaio de restauração.

<a name="protecao-do-que-nao-se-refaz"></a>
### 6.2 Proteção do que não se refaz

Duas coisas não se refazem do código: o dado já gravado na camada bruta e no mês fechado, e o estado do orquestrador. A proteção é:

- **Object Lock na camada bruta**, em modo governança com retenção de 5 anos, o mesmo modo da [ADR 0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md). Ele impede a exclusão permanente de uma versão protegida, e só uma permissão específica contorna o bloqueio ([AWS, S3 Object Lock](https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock-overview.html)). A retenção padrão do bucket vale para as versões novas. Os objetos já gravados recebem retenção por versão (`PutObjectRetention`) pelo procedimento de ativação. A cópia em outro bucket (replicação na mesma região, SRR) é evolução, sem gatilho definido.
- **Backup automático do RDS** do banco de metadados do Airflow, com recuperação em ponto no tempo dentro do período de retenção ([AWS, backups do RDS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.html)). O RDS envia os logs de transação ao S3 a cada 5 minutos ([AWS, recuperação em ponto no tempo](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html)). O período de retenção é parâmetro registrado: o padrão da API é 1 dia, com faixa de 0 a 35 ([AWS, CreateDBInstance](https://docs.aws.amazon.com/AmazonRDS/latest/APIReference/API_CreateDBInstance.html)).
- **Camada tratada sem snapshot agendado.** Valem os recovery points de 24 horas e a reexecução sobre a bruta ([AWS, recovery points e snapshots](https://docs.aws.amazon.com/redshift/latest/mgmt/serverless-snapshots-recovery-points.html)), como a [ADR 0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) já aponta.

O RDS cria a réplica a partir de um snapshot da origem ([AWS, réplicas de leitura](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.html)), então a réplica se recria e a documentação lida não precisa dizer nada sobre o backup dela. O mapa de identificadores segue com o [security design](./security-design.md#identificador-substituto-e-mapeamento), inclusive o backup dele e a reaplicação das eliminações ([seção 6.4](./security-design.md#64-quarentena-e-backup)).

<a name="matriz-de-falhas"></a>
### 6.3 Matriz de falhas

Uma linha por cenário de ponta a ponta. A coluna "Meta" aponta para a camada atingida na [tabela de metas](#metas-rpo-rto), sem repetir o número. A detecção, a notificação e a recuperação de cada linha seguem as práticas de monitorar, notificar e automatizar a recuperação das falhas de ETL do Data Analytics Lens ([AWS, princípio 6](https://docs.aws.amazon.com/wellarchitected/latest/analytics-lens/design-principle-6.html), BP 6.2 a 6.4). O formato das colunas é proposta do projeto, sem fonte. A [seção 5.4 do HLD](./system-design-hld.md#54-falha-e-recuperação) aponta para esta matriz.

| Cenário | Afetados | Detecção | Ação | Dono | Meta |
| --- | --- | --- | --- | --- | --- |
| Source atrasada (5, 7 ou 8) | prévia gerencial e mês fechado | alarme de atraso até o fim do dia útil e painel ([HLD, alerta de atraso](./system-design-hld.md#53-alerta-de-atraso)) | a prévia sai com a source estimada; o time de dados cobra o responsável pela source | time de dados | nenhuma camada perde dado; vale o prazo da régua |
| Carga que falha no meio | lote do dia (bruta e tratada) | falha da tarefa no Airflow e alarme no CloudWatch | o Airflow repete com espera exponencial ([regra 13](./engineering-guidelines.md#regra-retry-so-com-idempotencia)); persistindo, backfill do dia ([5.4](#backfill)) | engenheiro de dados | tratada |
| Réplica de leitura da source 1 indisponível | extração da source 1 | falha da tarefa de extração | recriar a réplica do snapshot da origem e reexecutar o dia; o core não é tocado | engenheiro de dados | bruta (dado já gravado segue intacto) |
| Redshift Serverless indisponível ou com dado perdido | camada tratada, marts e consumo no Power BI; o painel segue de pé | falha da tarefa do dbt e alarme | esperar o serviço; se houver perda, restaurar o recovery point de 24 h e refazer o período sobre a bruta | engenheiro de dados | tratada |
| Banco de metadados do Airflow perdido | agenda e histórico de execuções; o dado não | scheduler fora do ar e alarme | restaurar do backup em ponto no tempo; sem ele, recriar o Airflow do código e aceitar perder o histórico | engenheiro de dados | orquestrador |
| Camada bruta apagada ou corrompida | reprodutibilidade e backfill | conferência de contagem e soma de verificação na reexecução do período | o Object Lock mantém a versão protegida; restaurar a versão anterior do objeto. Sem cópia fora do bucket, o dado de uma versão não protegida se perde | engenheiro de dados, com a Controladoria informada | bruta |
| Mês fechado apagado ou trocado | mês fechado | conferência de contagem e soma de verificação no fechamento | o Object Lock mantém a versão publicada; restaurar a versão, ou reexecutar o período sobre a bruta | engenheiro de dados, com a Controladoria informada | mês fechado |
| Deploy ruim | Airflow, Grafana ou tarefas avulsas | circuit breaker nos serviços; falha de tarefa e alarme nas avulsas | rollback à revisão anterior ([5.3](#rollback)) e, se houve dado ruim, backfill | engenheiro de dados | orquestrador |
| Grafana fora do ar | painel por papel | conferência diária do painel pelo time de dados | rollback ou redeploy do serviço; os alarmes seguem pelo CloudWatch | engenheiro de dados | nenhuma camada perde dado |

## 7. Pontos em aberto de ambientes, operação e recuperação

- **Object Lock e a exclusão por titular:** o repositório diz que a bruta guarda só dado mascarado e que a exclusão remove o elo, mas a validação é de Compliance. O [ponto 24 do security design](./security-design.md#pontos-em-aberto) cobre só o prazo de guarda da bruta, e esta compatibilidade não tem ponto escrito lá.
- **Medição real:** os valores de RPO e RTO, o valor de N (20 h) e o dimensionamento do teste reduzido são 🧮 até a implementação medir o reprocesso e o uso.
- **Rollback de tarefa avulsa:** a exigência de manter a revisão anterior ativa tem fonte. Voltar a ela como procedimento é inferência, sem página da AWS que use o termo "rollback" para tarefa avulsa.
- **Backup da réplica de leitura:** a documentação lida diz só que a réplica nasce de um snapshot da origem e não descreve backup dela. Sem efeito, porque ela se recria.
- **Retenção do RDS e RTO do orquestrador:** o período de retenção é parâmetro registrado (faixa de 0 a 35 dias na API), e o RTO de 1 dia útil do orquestrador segue premissa 🧮. O padrão de 7 dias do console não foi confirmado em página lida.
- **Fonte da matriz de falhas:** não foi localizada uma página da AWS sobre análise de modos de falha (REL12-BP04 trata de engenharia do caos). A matriz se apoia nas práticas 6.2 a 6.4 do Data Analytics Lens, e o formato das colunas é proposta do projeto.
- **Ensaio de restauração:** o Data Analytics Lens recomenda testar o backup restaurando-o periodicamente (BP 6.5, sugestão 6.5.3). O v1 não tem ensaio agendado, que foi descartado junto com o RTO de 4 horas úteis.
- **Evolução registrada:** a cópia SRR da bruta, a DAG de reprocesso própria e a infraestrutura como código da v2 ficam como gatilhos de revisão, sem decisão tomada.

---
Status: Em vigor
Versão: 1.3
Atualizado em: 2026-11-04
---

# Infrastructure design doc do pipeline v1

> **Escopo:** detalha a infraestrutura do v1 abaixo da visão geral da [implantação no HLD](./system-design-hld.md#4-implantação): quais componentes existem e por quê, quanto custam por mês contra os dois tetos do [orçamento](../intention/business-context.md#orcamento-teto-plataforma), até onde a infraestrutura cresce e como o custo é acompanhado. Descreve também os ambientes e o que roda em cada um, a operação (papéis, deploy, rollback e backfill), a falha e recuperação, com a matriz de falhas e as metas de RPO e RTO, a rede e o acesso (ligação com o core, saída de rede, Grafana, Airflow e Power BI) e a chegada dos arquivos das sources 5, 7 e 8. Absorve o custo que antes morava no documento de matriz de custo, que deixa de existir. Não decide nenhuma escolha de ferramenta: cada uma está na ADR citada, e este documento reúne a evidência. A terminologia segue o [glossário](../glossario.md).

## 1. Como ler este documento

### 1.1 Como ler

- **Teto base:** ~R$ 301 mil por mês. Dimensiona o design.
- **Teto conservador:** ~R$ 95 mil por mês. Testa a sensibilidade do mesmo design, reduzindo parâmetros ajustáveis, sem exigir outra stack ([contexto, seção 9](../intention/business-context.md#orcamento-teto-plataforma)).
- **Volume do v1:** 1,5 mi de contratos ativos e carteira de R$ 4,5 bi (P1 e P3, [contexto, seção 3](../intention/business-context.md#premissas-numeradas)). Os tetos refletem essa carteira. Os estágios 1 e 2 não têm volume definido e não entram nas tabelas ([A1](../intention/business-context.md#14-pontos-em-aberto)). As ADRs 0004 e 0007 não têm custo próprio a somar, e a 0007 só compara o Spark.
- **Marcas de origem:** o preço sem marca foi conferido na tabela oficial da AWS para São Paulo (`sa-east-1`) em 2026-10-11, e os do cenário pessimista, em 2026-11-03. O preço dos Estados Unidos multiplicado por fator (× 1,8 nas versões anteriores) foi aposentado: nenhuma linha do total o usa. 🧮 é premissa com a derivação na ADR que a usa, ou neste documento quando a linha é nova. 🧭 é inferência ou ponto ainda não verificado.
- **Produção e teste:** as linhas por componente da [seção 3.2](#custo-mensal) cobrem o ambiente de produção. O ambiente de teste entra em uma linha própria, com a conta na [seção 4.4](#custo-nao-producao). As linhas de rede e acesso de produção (NAT, IPv4, balanceador e endereço do Redshift) vêm das seções [7](#rede-e-acesso) e [8](#chegada-dos-arquivos).

### 1.2 Donos dos fatos

<a name="donos-dos-fatos"></a>
Os fatos abaixo aparecem em outros documentos. O dono de cada um é a linha indicada na segunda coluna. Só os documentos da terceira coluna repetem o valor, e nas ADRs ele é o valor da data da decisão, sempre ao lado do link para o dono. Os demais apontam para o dono sem repetir o número (regra da [política de referências cruzadas](../referencias-cruzadas.md#4-dono-do-fato)). Esta tabela é a única dos donos: o gatilho de 120 horas tem como dono a [ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#gatilho-custo-120-horas), porque o gatilho é decisão e este documento não decide nada.

| Fato | Dono | Cópias permitidas |
| --- | --- | --- |
| Câmbio de R$ 5,50 por US$ | [linha do câmbio](#premissa-cambio) | ADRs [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0007](../decisions/0007-processar-em-batch-diario-com-sql-serverless.md), [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md), [0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), [0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) e [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md), onde a frase faz conta ou comparação; a [ADR 0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md) aponta sem o número |
| Percentual do custo total sobre os tetos (2,1% e 6,5%) | [linha do percentual do total](#custo-total-pct-teto) | o percentual de cada linha, nas ADRs 0005, 0006, 0008, 0010, 0011 e 0012, é o da data da decisão, com a frase "os tetos são os da data desta decisão" |
| Gatilho de custo de 120 horas de uso do Redshift Serverless por mês | [linha de custo da tabela de gatilhos da ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#gatilho-custo-120-horas) | este documento e o [HLD](./system-design-hld.md), sempre com link |
| Uso do Redshift Serverless de 60 horas por mês | [linha do uso do Redshift](#premissa-uso-redshift) | ADRs 0007 e 0010, onde a frase faz conta ou comparação |
| Base de 4 RPU (unidades de processamento do Redshift Serverless) | [linha do uso do Redshift](#premissa-uso-redshift) | ADRs 0007 e 0010, onde a frase faz conta ou comparação; o [HLD](./system-design-hld.md) aponta sem o número |
| Custo por contrato ativo (v1 e pessimista) | [bloco do custo por contrato ativo](#custo-por-contrato-ativo) | nenhuma; a gestão do custo aponta para o bloco |
| Periodicidade de revisão do custo | [regra de revisão](#revisao-do-custo) | nenhuma; o [mapa de restrições do HLD](./system-design-hld.md#6-como-o-design-atende-as-cinco-restrições) aponta sem repetir |
| Horas de teste por mês (N) e dimensionamento do teste reduzido | [conta do custo do teste](#custo-nao-producao) | nenhuma; as tabelas de [3.2](#custo-mensal) e [3.3](#custo-pessimista) só somam o resultado |
| Metas de RPO e RTO por camada | [tabela de metas](#metas-rpo-rto) | nenhuma; o [HLD](./system-design-hld.md#54-falha-e-recuperação) aponta sem repetir os valores |
| Lista de permissão do Power BI (service tag regional) e a rotina semanal que a atualiza | [Power BI e workgroup público](#power-bi-workgroup-publico) | o rótulo da tag nas Figuras 1 e 3 e no [glossário](../glossario.md); o [HLD](./system-design-hld.md#4-implantação) e o [security design](./security-design.md#81-segredos-e-credenciais) apontam sem repetir |
| Bucket de entrada e papel de escrita por prefixo de source | [onde caem e quem os grava](#bucket-de-entrada) | nenhuma; o [HLD](./system-design-hld.md#21-limites-do-v1) e o [security design](./security-design.md#81-segredos-e-credenciais) apontam sem repetir |
| Data de chegada do arquivo das sources 5, 7 e 8 | [detecção da chegada](#deteccao-da-chegada) | nenhuma; o [LLD de cargas](./lld/sources/cargas.md) aponta sem repetir |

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
| Power BI e Excel | consumo em modo de importação, pelo workgroup público com lista de permissão; o gateway é o plano B 🧭 | [0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), [seção 7.5](#power-bi-workgroup-publico) | cliente |
| NAT (tradução de endereço de rede) | dá a saída de rede e o IP fixo das tarefas em contêiner para as APIs das sources 3 e 4 | [seção 7.3](#saida-de-rede) | gerenciado |
| Balanceador (ALB) | acesso das pessoas ao Grafana; o Airflow não é exposto | [seção 7.4](#acesso-grafana-airflow) | gerenciado |
| Bucket de entrada (S3) | recebe os arquivos das sources 5, 7 e 8 antes do mascaramento, sem Object Lock | [seção 8.1](#bucket-de-entrada) | gerenciado |

<a name="candidatos"></a>
Um item pode entrar na tabela, e ainda não entra porque a decisão não é deste documento. Ele tem o dono que decide e aparece no [cenário pessimista](#custo-pessimista).

| Candidato | Para que serviria | Quem decide |
| --- | --- | --- |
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
| Rede de saída (v1) | 1 NAT em 1 zona, 730 h, com 1 endereço IPv4 público | 🧮 [seção 7.3](#saida-de-rede); o pessimista usa 2 NAT |
| Tráfego pelo NAT por mês (v1) | 30 GB | 🧮: 10 GB das respostas das APIs das sources 3 e 4 (as duas somam cerca de 1,4 GB por ano em Parquet, [contexto, seção 10](../intention/business-context.md#trajetoria-crescimento), com folga para o JSON de origem) mais os 20 GB de log da linha do CloudWatch. O tráfego de imagens e de chamadas a serviços da AWS não está contado 🧭 |
| Balanceador do Grafana (v1) | 1 balanceador em 2 zonas, 730 h, 1 LCU | 🧮 [seção 7.4](#acesso-grafana-airflow); o pessimista usa 2 balanceadores com 2 LCU cada |
| Endereço do Redshift Serverless | 1 endereço IPv4 público, 730 h | o Redshift cria o endereço ao ligar o acesso público ([seção 7.5](#power-bi-workgroup-publico)) |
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
Em R$ por mês, câmbio de R$ 5,50, no volume do v1. As linhas de componente são de produção e vêm do bloco "Custo mensal" da ADR indicada. As linhas de rede vêm das seções [7.3](#saida-de-rede), [7.4](#acesso-grafana-airflow) e [7.5](#power-bi-workgroup-publico), e a de ambientes não produtivos, da [seção 4.4](#custo-nao-producao).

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
| [7.3](#saida-de-rede) | NAT, horas | 1 gateway, 730 h 🧮 | R$ 373,00 |
| [7.3](#saida-de-rede) | NAT, endereço IPv4 público | 1 endereço, 730 h 🧮 | R$ 20,00 |
| [7.3](#saida-de-rede) | NAT, tráfego | 30 GB por mês 🧮 | R$ 15,00 |
| [7.5](#power-bi-workgroup-publico) | Endereço do Redshift Serverless | 1 endereço IPv4 público, 730 h | R$ 20,00 |
| [7.4](#acesso-grafana-airflow) | Balanceador do Grafana | 1 balanceador, 730 h, 1 LCU 🧮 | R$ 181,00 |
| [7.4](#acesso-grafana-airflow) | Endereços IPv4 do balanceador | 2 endereços (2 zonas), 730 h 🧮 | R$ 40,00 |
| | Ambientes não produtivos | teste reduzido ligado N = 20 h por mês 🧮, conta em [4.4](#custo-nao-producao) | R$ 383,00 |
| | **Total** | | **R$ 6.192,00** |
| | <a name="custo-total-pct-teto"></a>% do teto base (~R$ 301 mil) | | 2,1% |
| | % do teto conservador (~R$ 95 mil) | | 6,5% |

As linhas de rede somam R$ 649,00 (NAT R$ 408,00, Redshift R$ 20,00 e balanceador R$ 221,00), e a produção, sem o teste, soma R$ 5.809,00. Contas: NAT, 0,093 × 730 × 5,50; IPv4, 0,005 × 730 × 5,50 por endereço; tráfego, 30 × 0,093 × 5,50; balanceador, (0,034 × 730 + 0,011 × 1 × 730) × 5,50, tudo com os preços da [seção 3.1](#31-premissas-de-custo). O total soma abaixo do teto base. O KMS, o único candidato da [seção 2](#candidatos), não está no total, e o [cenário pessimista](#custo-pessimista) o cobre, com o teste ligado o mês inteiro.

### 3.3 Custo lido contra os dois tetos

**Folga.** O v1 cabe nos dois tetos com folga. A [restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto) deixou de ser a que decide a escolha de ferramenta: ela continua exigindo previsibilidade, garantida pela computação cobrada só enquanto roda e pelo [gatilho de custo](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#gatilho-custo-120-horas) de 120 horas de uso por mês do Redshift Serverless.

| | Teto base | Teto conservador |
| --- | --- | --- |
| Teto mensal | R$ 301.000,00 | R$ 95.000,00 |
| Folga no v1 (R$ 6.192,00) | R$ 294.808,00 (o teto é 49 vezes o custo) | R$ 88.808,00 (o teto é 15 vezes o custo) |
| Folga no pessimista (R$ 8.818,00) | R$ 292.182,00 (o teto é 34 vezes) | R$ 86.182,00 (o teto é 11 vezes) |

**Teste do teto conservador.** O v1 e o pessimista cabem no conservador sem mudar parâmetro nenhum, com 6,5% e 9,3% dele. Os parâmetros que o teste reduziria, se o teto apertasse, são a frequência da carga (que corta horas de Redshift e de tarefas em contêiner), a retenção da camada tratada e as horas N do ambiente de teste ([seção 4.4](#custo-nao-producao)). A retenção da camada bruta e a do mês fechado são de 5 anos pela trilha e não entram como alavanca.

<a name="custo-pessimista"></a>
**Cenário pessimista.** Soma ao custo de produção do v1 sem as linhas de rede (R$ 5.160) as linhas de rede no uso máximo, o KMS, que ainda não está na tabela, e os 5 anos da camada tratada, e troca o teste de N horas pelo teste ligado o mês inteiro. Cada uso é o máximo plausível, premissa 🧮 deste documento, e o preço é o de São Paulo da [seção 3.1](#31-premissas-de-custo). As linhas de rede do v1 (R$ 649) não se somam a estas: o pessimista as substitui pelo máximo.

| Linha | Premissa de uso máximo 🧮 | Conta | R$ por mês |
| --- | --- | --- | --- |
| NAT, horas | 2 gateways (2 zonas), 730 h | 2 × 0,093 × 730 × 5,50 | R$ 747,00 |
| NAT, tráfego | 540 GB, o dobro do volume bruto de 12 meses passando em um mês | 540 × 0,093 × 5,50 | R$ 276,00 |
| Balanceador | 2 (Airflow e Grafana), 730 h, 2 LCU cada | 2 × (0,034 × 730 + 0,011 × 2 × 730) × 5,50 | R$ 450,00 |
| KMS | 10 chaves e 1 mi de requisições por mês | (10 × 1 + 100 × 0,03) × 5,50 | R$ 72,00 |
| Endereço IPv4 público | 6 endereços: 1 por gateway NAT e 1 por zona de cada balanceador, 730 h | 6 × 0,005 × 730 × 5,50 | R$ 120,00 |
| Endereço do Redshift Serverless | 1 endereço IPv4 público, 730 h | 1 × 0,005 × 730 × 5,50 | R$ 20,00 |
| Camada tratada em 5 anos | 511 GB (100 GB em 12 meses, [ADR 0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md)); os 100 GB do v1 já estão na linha do Redshift, o acréscimo é de 411 GB, no armazenamento gerenciado do Redshift | 411 × 0,043 × 5,50 | R$ 97,00 |
| Ambientes não produtivos | teste reduzido ligado o mês inteiro, [conta em 4.4](#custo-nao-producao) | soma da coluna "ligado o mês inteiro" | R$ 1.876,00 |
| **Acréscimo** | | | **R$ 3.658,00** |
| **Total pessimista** (5.160 + 3.658) | | | **R$ 8.818,00** |
| % do teto base / do conservador | | | 2,9% / 9,3% |

Os 511 GB inteiros custariam R$ 121 por mês no mesmo preço. O snapshot do Redshift (US$ 0,0405 por GB) não entra: a camada tratada não tem snapshot agendado ([seção 6.2](#protecao-do-que-nao-se-refaz)), e uma cópia completa de 100 GB custaria R$ 22 por mês.

<a name="custo-por-contrato-ativo"></a>
**Custo por contrato ativo.** É o custo total dividido pelos 1,5 mi de contratos ativos do v1 (P1).

| | Custo total | Por contrato ativo por mês |
| --- | --- | --- |
| v1 | R$ 6.192,00 | R$ 0,0041 |
| Pessimista | R$ 8.818,00 | R$ 0,0059 |
| Teto base | R$ 301.000,00 | R$ 0,2007 |
| Teto conservador | R$ 95.000,00 | R$ 0,0633 |

**Leitura das linhas.**

- As duas maiores linhas são as réplicas de leitura (R$ 2.690) e o Airflow (R$ 1.062, a soma das quatro linhas dele), juntas ~61% do total.
- O motor é a terceira maior linha (R$ 812), e o Redshift Serverless custa R$ 317 por mês a mais que o Athena (R$ 495 na premissa de 10 TB lidos). O Snowflake Standard no mesmo uso custaria ~R$ 1.045 e levaria o total a ~R$ 6.425, e o Enterprise, ~R$ 1.557, a ~R$ 6.937. Os preços do Snowflake não foram conferidos em São Paulo.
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
| Rede e acesso (NAT, balanceador e endereços) | os componentes são fixos; só o tráfego do NAT escala com o volume (30 GB viram 300 GB) | nenhum | R$ 787,00 (R$ 634,00 fixos e R$ 153,00 de tráfego) |
| **Total** | | | **R$ 18.746,00** |

O total do ×10 é ~6,2% do teto base e ~19,7% do conservador, ou seja, a sensibilidade cabe nos dois tetos, sem contar os degraus da base do Redshift e do escalonador do Airflow, que ainda não têm número.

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

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| <a name="ti-20-precos-sao-paulo"></a>**Preços não conferidos em São Paulo:** o Snowflake, que não está na lista da AWS e só importa se a ADR 0010 for reaberta. Os endpoints de interface têm preço conferido e não entram no pessimista: não substituem o NAT para as APIs das sources 3 e 4 ([seção 7.3](#saida-de-rede)). O preço de São Paulo da VPN, do PrivateLink e do Transfer Family não foi achado nas páginas da AWS, e só importa se a premissa da [seção 7.1](#ligacao-core-aws) ou a da [seção 8.1](#bucket-de-entrada) mudar. | desenvolvedor | a ADR 0010 ser reaberta, ou a premissa da seção 7.1 ou da 8.1 mudar |
| **Alarme de anomalia:** a [FAQ da AWS](https://aws.amazon.com/aws-cost-management/aws-cost-anomaly-detection/faqs/) diz que o recurso vale para todas as regiões comerciais, exige o Cost Explorer ativo e precisa de 10 dias de histórico por monitor, e nenhuma página lida cita São Paulo nem o preço. A lista de preços do Cost Explorer (2026-09-11) só tem produtos na Virgínia do Norte (API, armazenamento de dado granular) e nenhum item do alarme, então não há preço regional a cotar 🧭. Se ele não couber, o fallback é o AWS Budgets com limite fixo, sem decisão tomada. | desenvolvedor | o alarme não caber no orçamento (fallback: AWS Budgets) |
| **Linhas do pessimista:** o balanceador e o NAT estão confirmados e entram no v1 com o uso das [seções 7.3 e 7.4](#rede-e-acesso). O KMS depende do security design e entra na tabela de componentes se for confirmado. | desenvolvedor | o security design confirmar o KMS |
| **Ambientes não produtivos:** a linha está calculada na [seção 4.4](#custo-nao-producao). O valor de N e o dimensionamento do teste são 🧮, e se medem na implementação. | desenvolvedor | a implementação medir N e o teste reduzido |
| **Premissas do ×10:** o ponto de mudança de cada componente é 🧮 e a medir; o fator ×10 não tem origem em documento lido. | desenvolvedor | a implementação medir o ponto de mudança de cada componente |
| <a name="ti-19-capacidade-redshift-64gb"></a>**Capacidade da base do Redshift:** o espaço está conferido na documentação (32 TB). A memória de 64 GB só se confirma no workgroup real. A página de capacidade lista as regiões com 4 RPU sem incluir São Paulo, e a ADR 0010 cita um anúncio de 2026-05-29 que a inclui 🧭. | desenvolvedor | o workgroup real existir |
| **Número de bancos da source 1:** são dois, premissa de projeto ([contexto, seção 3](../intention/business-context.md#premissa-bancos-source-1)), e cada banco a mais soma uma réplica. | desenvolvedor | o número de bancos mudar |
| **Gateway do Power BI:** o caminho de partida é o workgroup público com lista de permissão ([seção 7.5](#power-bi-workgroup-publico)). Se o teste do refresh mostrar que o gateway é necessário, o host entra no custo ([ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md)). O teste está no [ponto de teste do refresh](#ti-05-power-bi-refresh-gateway). | desenvolvedor | ver [TI-05](#ti-05-power-bi-refresh-gateway) |
| **Medições reais:** horas de uso do Redshift Serverless, duração do snapshot e do batch, e latência são premissas até a implementação, e viram issue de implementação. Os valores de RPO, RTO e N estão na [medição real](#ti-18-medicao-rpo-rto-n). | desenvolvedor | ver [TI-18](#ti-18-medicao-rpo-rto-n) |
| **Estágios 1 e 2:** sem multiplicador de volume ([A1](../intention/business-context.md#14-pontos-em-aberto)). | desenvolvedor | o volume dos estágios ser definido |
| **MWAA ou Airflow em contêiner:** o custo em São Paulo é conhecido (R$ 3.383 contra R$ 1.062) e não decide (ADR 0008); o ponto fica a reconfirmar pelo desenvolvedor. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Horas de fechamento manual (P12):** 600 h/mês, premissa 🧮 sem dado público que ligue esforço a volume ([contexto, seção 3](../intention/business-context.md#premissas-numeradas)). | desenvolvedor | sem gatilho, revisar se aparecer caso real |

## 4. Ambientes e implantação por ambiente

<a name="ambientes"></a>
### 4.1 Dois ambientes em uma conta

O v1 tem dois ambientes, produção e teste, na mesma conta AWS e na região de São Paulo (é um projeto de portfólio). A AWS recomenda uma conta por ambiente, porque a conta é a fronteira de isolamento mais forte ([AWS, benefícios de várias contas](https://docs.aws.amazon.com/whitepapers/latest/organizing-your-aws-environment/benefits-of-using-multiple-aws-accounts.html)). A conta única custa menos operação para um engenheiro ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)), e o isolamento mais fraco é compensado por política. O Data Analytics Lens da AWS não traz orientação de ambientes de desenvolvimento e de homologação, então as alternativas desta seção são inferência 🧭.

| Recurso | Produção | Teste | Como se separa |
| --- | --- | --- | --- |
| Camada bruta e mês fechado (S3) | buckets de produção, com Object Lock | bucket de teste, sem Object Lock | bucket próprio: a retenção padrão do Object Lock vale para o bucket inteiro, e o teste não pode herdar os 5 anos ([seção 6.2](#protecao-do-que-nao-se-refaz)) |
| Arquivos de entrada (S3) | bucket de entrada de produção, sem Object Lock | bucket de entrada de teste, sem Object Lock | bucket próprio por ambiente, com a mesma política por prefixo de source e a mesma expiração ([seção 8.1](#bucket-de-entrada)) |
| Camada tratada e marts (Redshift Serverless) | namespace e workgroup de produção, públicos com lista de permissão para o Power BI ([seção 7.5](#power-bi-workgroup-publico)) | namespace e workgroup de teste, privados, com limite de RPU | namespace e workgroup distintos ([AWS, namespace e workgroup](https://docs.aws.amazon.com/redshift/latest/mgmt/serverless-workgroup-namespace.html)) |
| Rede | sub-redes de produção, o NAT e o balanceador do Grafana | sub-redes de teste, que usam o NAT da produção | uma VPC compartilhada, com sub-redes e security groups por ambiente ([seção 7.3](#saida-de-rede)) |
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

O ddf não roda em ambiente nenhum: continua ferramenta do desenvolvedor, e rodá-lo no pipeline depende de um fato do contexto ([cargas](./lld/sources/cargas.md)). O bucket de entrada de teste recebe os arquivos que o gerador grava, e o bucket de teste guarda a camada bruta, que o Airflow grava a partir deles e da réplica sintética, como em produção. Os dois buckets de entrada, o de teste e o de produção, têm a mesma política por prefixo de source e a mesma expiração ([seção 8.1](#bucket-de-entrada)), então o teste exercita o desenho de produção. Se o gerador demorar demais, um snapshot sintético pré-gerado vira otimização, sem mudar o desenho.

<a name="diagrama-de-implantacao"></a>
### 4.3 Diagrama de implantação por ambiente

![Implantação por ambiente: na mesma VPC, o core de empréstimos com a réplica de leitura. A produção tem Grafana atrás de um balanceador, CloudWatch, Airflow e tarefas, buckets com Object Lock, bucket de entrada, NAT, banco de metadados e Redshift Serverless público com lista de permissão para o Power BI. O teste tem banco sintético, gerador-de-dados, Airflow e tarefas reduzidos, bucket sem Object Lock, bucket de entrada de teste, banco de metadados e Redshift Serverless privado com limite de RPU. O NAT é compartilhado. A CI com acesso por OIDC faz o deploy automático no teste e, com aprovação, em produção](../assets/svg/design/infra-implantacao-ambientes.svg)

*Figura 1. Implantação por ambiente. Verde é dado, azul é computação, amarelo é o core, cinza é o que fica fora da AWS e roxo é a CI. A borda tracejada marca o que o teste liga por N horas. A figura mostra só o que roda em cada ambiente, sem setas de fluxo. Os caminhos de rede estão na Figura 3 do [HLD](./system-design-hld.md#4-implantação), e o fluxo do dado, na Figura 4 e na seção 5 do HLD. O core fica na mesma VPC ([seção 7.1](#ligacao-core-aws)). O Secrets Manager e o CloudWatch existem nos dois ambientes (o do teste custa pouco, conforme a conta abaixo) e só o CloudWatch de produção está desenhado. Fonte editável: [`infra-implantacao-ambientes.drawio`](../assets/drawio/design/infra-implantacao-ambientes.drawio).*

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

O primeiro total entra na [tabela 3.2](#custo-mensal), e o segundo, no [cenário pessimista](#custo-pessimista). O teste não roda Grafana: a conferência do painel é feita em produção ([seção 5.1](#papeis-e-rotinas)). O disco dos bancos conta o mês inteiro nas duas colunas. O teste usa o NAT da produção, sem linha de custo própria ([seção 7.3](#saida-de-rede)), e o bucket de entrada de teste cabe nos 5 GB do bucket de teste. Como ligar e desligar o teste (parar o banco, subir a tarefa sob demanda) é detalhe de implementação.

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

O `catchup` fica desligado em todas as DAGs, então o Airflow nunca reprocessa período por conta própria. O backfill é explícito, feito pelo engenheiro de dados com o comando do Airflow `airflow backfill create`, com `--from-date`, `--to-date` e `--reprocess-behavior`. Como a interface do Airflow não é exposta, o comando roda por ECS Exec dentro do contêiner do Airflow, como descreve a [seção 7.4](#acesso-grafana-airflow) ([Airflow, DAG runs](https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/dag-run.html) e [referência da linha de comando](https://airflow.apache.org/docs/apache-airflow/stable/cli-and-env-variables-ref.html)). O `--reprocess-behavior` aceita `none` (padrão), `completed` e `failed`, e diz o que fazer quando já existe execução para a data.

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
| Saída de rede (NAT) indisponível | extração das sources 3 e 4 e tarefas que usam a internet | falha da tarefa e alarme | esperar a zona voltar e executar o backfill do dia ([7.3](#saida-de-rede)) | engenheiro de dados | tratada |
| Grafana fora do ar | painel por papel | conferência diária do painel pelo time de dados | rollback ou redeploy do serviço; os alarmes seguem pelo CloudWatch | engenheiro de dados | nenhuma camada perde dado |

<a name="rede-e-acesso"></a>
## 7. Rede e acesso

Toda a plataforma roda numa VPC (rede virtual privada da AWS) única, na conta única da [seção 4.1](#ambientes), em São Paulo. As subseções seguem o caminho do dado: a ligação com o core (7.1), a credencial da extração (7.2), a saída de rede das tarefas (7.3), o acesso das pessoas (7.4) e o caminho do Power BI (7.5). Quem pode fazer o quê segue o [security design](./security-design.md#81-segredos-e-credenciais), sem repetir valor aqui.

<a name="ligacao-core-aws"></a>
### 7.1 Ligação entre o core e a AWS

A premissa de projeto é que o core roda na mesma conta AWS e na mesma VPC do pipeline: a [ADR 0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md) supõe Postgres gerenciado "na nuvem do projeto", e a conta é única. A réplica de leitura nasce ao lado do primário, uma por banco, e a extração a alcança por rede privada. Não há componente de ligação nem linha de custo própria: as réplicas já estão na [tabela 3.2](#custo-mensal).

Ficam descartadas duas alternativas, que valem como caminho se a premissa mudar:

- **VPC peering**, para um core em outra conta ou VPC. Criar o peering não custa nada, e o tráfego dentro da mesma zona é gratuito. Ele não aceita CIDR (faixa de endereços) sobreposto nem roteamento transitivo, e exige rotas nos dois lados ([AWS, VPC peering](https://docs.aws.amazon.com/vpc/latest/peering/vpc-peering-basics.html)).
- **VPN ou PrivateLink**, para um core fora da AWS ou com CIDR sobreposto. O PrivateLink conecta a VPC a serviços e recursos entre VPCs e contas ([AWS, PrivateLink](https://docs.aws.amazon.com/vpc/latest/privatelink/what-is-privatelink.html)). Os dois têm custo fixo por hora, e o preço de São Paulo não foi achado nas páginas de preço da AWS (seção [3.6](#36-pontos-em-aberto-do-custo)).

A documentação lida de réplica do RDS trata de réplica na mesma conta e entre regiões e não diz nada sobre réplica entre contas, o que reforça a premissa de conta única.

<a name="credencial-da-extracao"></a>
### 7.2 Credencial da extração

A [restrição 3](../intention/business-context.md#restricao-extracao-nao-degrada-core) exige que a extração da source 1 nunca toque o banco primário. A credencial é um usuário somente leitura, com `SELECT` só nas tabelas do [dicionário](./lld/sources/dicionario-das-sources.md#dicionario-source-1). A senha fica no Secrets Manager e é rotacionada, como pede o item 2 da [seção 8.1 do security design](./security-design.md#81-segredos-e-credenciais).

A restrição à réplica vem da rede, e não do usuário. A réplica é uma cópia física do primário. O PostgreSQL diz que os papéis são globais ao cluster ([PostgreSQL, papéis](https://www.postgresql.org/docs/current/database-roles.html)) e que os comandos administrativos se executam no primário e chegam à réplica por propagação ([PostgreSQL, hot standby](https://www.postgresql.org/docs/current/hot-standby.html)). O usuário é então criado no primário, pelo dono do core, e vale nos dois bancos. Que `CREATE ROLE` seja barrado na réplica é inferência 🧭, e a documentação do RDS não confirma a propagação dos papéis. Por isso o security group faz o corte:

- o security group da réplica aceita conexão só da tarefa de extração;
- o security group do primário não aceita a tarefa de extração.

Esta é a proposta de cumprir a [restrição 3](../intention/business-context.md#restricao-extracao-nao-degrada-core), a confirmar na implementação: a extração só aponta para a réplica porque só alcança a rede dela. Fica descartada a autenticação IAM do RDS, que troca a senha por um token de 15 minutos. Ela pede de 300 a 1000 MiB de memória extra no banco, não aceita condição de IP, e a documentação lida não diz se vale em réplica de leitura ([AWS, autenticação IAM do RDS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/UsingWithRDS.IAMDBAuth.html)).

<a name="saida-de-rede"></a>
### 7.3 Saída de rede e VPC

As tarefas em contêiner ficam em sub-redes privadas. As sources 3 e 4 são APIs de terceiros ([HLD, contexto](./system-design-hld.md#2-contexto-do-sistema)), então as tarefas precisam de saída para a internet, e endpoints de rede só alcançam serviços da AWS. A saída é um NAT (tradução de endereço de rede) em uma zona, com um endereço IPv4 público fixo. O IP fixo serve se uma API exigir lista de permissão do lado dela. Nenhum documento do projeto diz se alguma exige 🧭, e a resposta depende do fornecedor. O tráfego para o S3 não passa pelo NAT: o endpoint de gateway do S3 não tem cobrança adicional ([AWS, endpoints de gateway](https://docs.aws.amazon.com/vpc/latest/privatelink/vpce-gateway.html)).

O custo está na [tabela 3.2](#custo-mensal): R$ 373 de horas, R$ 20 do endereço e R$ 15 de tráfego. Se a zona do NAT cair, as cargas falham até ela voltar, e o [backfill](#backfill) cobre o dia, dentro do RTO de 1 dia útil ([seção 6.1](#metas-rpo-rto)).

O teste divide a VPC com a produção, em sub-redes e security groups próprios, e usa o NAT da produção, sem custo adicional. O isolamento fica na política, no security group e no prefixo `teste-`, como na [seção 4.1](#ambientes).

Ficam descartadas quatro alternativas:

- **Dois NAT, um por zona.** É o máximo plausível do [cenário pessimista](#custo-pessimista), com R$ 747 por mês só de horas. A alta disponibilidade não paga, porque o RTO de 1 dia útil já aceita a queda de uma zona.
- **Tarefas em sub-rede pública, com IP público por tarefa e sem NAT.** O IP muda a cada execução, o que fecha a porta da lista de permissão, e o isolamento é mais fraco.
- **VPC própria do teste, com endpoints de interface e sem NAT.** Quatro endpoints (ECR API, ECR de imagens, Secrets Manager e CloudWatch Logs) custariam cerca de R$ 340 por mês, cobrados com o teste desligado. Os quatro serviços são premissa 🧮.
- **VPC própria do teste, com NAT ligado só nas N horas.** Custaria cerca de R$ 11 por mês, mas exige criar e remover o NAT a cada ciclo do teste, um procedimento que a [seção 4.4](#custo-nao-producao) deixa para a implementação. É o próximo passo se o isolamento de rede virar exigência.

<a name="acesso-grafana-airflow"></a>
### 7.4 Acesso ao Grafana e ao Airflow

A Controladoria e o time de dados precisam ver o estado das sources e do fechamento sem acesso ao console da nuvem ([contexto, seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources)). Um balanceador de aplicação (ALB) com HTTPS fica na frente do Grafana, em duas zonas, e custa R$ 181 por mês, mais R$ 40 dos dois endereços IPv4 (tabela [3.2](#custo-mensal)). O login do Grafana e o certificado seguem pontos em aberto da [seção 9.2](#pontos-em-aberto-rede-e-chegada).

O Airflow não é exposto. O engenheiro de dados entra no contêiner por ECS Exec e roda o comando do [backfill](#backfill) (`airflow backfill create`, com `--dag-id`, `--from-date`, `--to-date` e `--reprocess-behavior`, na [referência do Airflow](https://airflow.apache.org/docs/apache-airflow/stable/cli-and-env-variables-ref.html)). O ECS Exec abre um shell ou roda comando em contêiner Fargate ([AWS, ECS Exec](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/ecs-exec.html)), com estes requisitos de implementação:

- ser habilitado ao criar ou atualizar o serviço, e não vale para tarefa já em execução;
- a tarefa ter um papel com as permissões do Session Manager, e um endpoint de `ssmmessages` se houver endpoints de interface;
- a sessão ociosa expira em 20 minutos, e o comando roda como `root`.

A documentação lida não lista o custo do ECS Exec nem a versão mínima da plataforma do Fargate. Ficam descartados um ALB para os dois serviços, que expõe a interface do Airflow à internet com restrição só por IP, e dois ALB no v1, que dobram o custo sem ganho de acesso. O pessimista mantém dois ALB como máximo plausível.

<a name="power-bi-workgroup-publico"></a>
### 7.5 Power BI e workgroup público

O Power BI Service precisa alcançar o workgroup de produção do Redshift Serverless para o refresh agendado, e nenhuma página oficial lida diz se o gateway é obrigatório. O caminho de partida é o workgroup de produção público, com lista de permissão no security group. É o único caminho sem host novo a operar ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)). Ele exige um internet gateway na tabela de rotas e o acesso público ligado, e o Redshift cria um endereço IP estático ao ligá-lo (R$ 20 por mês, na [tabela 3.2](#custo-mensal)) ([AWS, acesso público ao Redshift](https://docs.aws.amazon.com/redshift/latest/mgmt/rs-security-group-public-private.html)).

A lista de permissão usa a service tag regional `PowerBI.BrazilSouth` ([Microsoft, service tags](https://learn.microsoft.com/en-us/fabric/security/security-service-tags)). No arquivo de service tags publicado em 2026-11-03 (versão 2026.11.02), ela tem 19 faixas IPv4 e 4 IPv6. A tag global `PowerBI` tem 939 faixas, 726 delas IPv4, passa da cota padrão de 60 regras de entrada por security group e muda toda semana. A cota é ajustável, mas o produto entre as regras por grupo e os grupos por interface de rede não pode passar de 1.000 ([AWS, cotas da VPC](https://docs.aws.amazon.com/vpc/latest/userguide/amazon-vpc-limits.html)). A Microsoft atualiza o arquivo toda semana ([Microsoft, arquivo de service tags](https://www.microsoft.com/download/details.aspx?id=56519)), então uma rotina semanal do engenheiro de dados atualiza as regras. As mitigações do endpoint público são:

- `require_ssl` ligado, porque por padrão o workgroup aceita conexão com e sem SSL ([AWS, conexão ao Redshift Serverless](https://docs.aws.amazon.com/redshift/latest/mgmt/serverless-connecting.html));
- um usuário de leitura que alcança só os marts;
- o workgroup de teste privado.

Que a tag regional cubra a origem do refresh do conector Redshift é inferência 🧭: a única página lida que cita a tag usa o caso de um Azure SQL Managed Instance ([Microsoft, service tags do Power BI](https://learn.microsoft.com/en-us/fabric/enterprise/powerbi/service-premium-service-tags)). O teste do refresh agendado decide, e fica como ponto em aberto da [seção 9.2](#pontos-em-aberto-rede-e-chegada). Se a tag regional não cobrir a origem ou se o gateway for exigido, o caminho passa a ser o **gateway de dados padrão**, um host em contêiner na VPC com o workgroup privado, que cria uma linha nova de custo e de operação.

Fica descartado o gateway de dados de VNet. A Microsoft lista o Redshift entre as fontes dele, mas exige VPN ou ExpressRoute até a AWS e capacidade Premium ou Fabric, que a licença do cliente pode não ter ([Microsoft, gateway de VNet](https://learn.microsoft.com/en-us/data-integration/vnet/use-data-gateways-sources-power-bi)).

<a name="chegada-dos-arquivos"></a>
## 8. Chegada dos arquivos

As sources 5, 7 e 8 chegam como arquivos, nas datas esperadas do [contexto de negócio](../intention/business-context.md#calendario-entrega-esperado-sources): source 5 até D+1, source 7 até D+3 e source 8 até D+4. A entrega é feita por pessoas ou por um terceiro, sem horário controlado.

<a name="bucket-de-entrada"></a>
### 8.1 Onde caem e quem os grava

Os arquivos caem num **bucket de entrada** próprio, sem Object Lock. Eles chegam antes de a função de extração validar o contrato e descartar a coluna não declarada, então não podem cair na camada bruta, que guarda Parquet já mascarado e tem Object Lock de 5 anos no bucket inteiro ([seção 6.2](#protecao-do-que-nao-se-refaz)). Cada source tem um prefixo, e um papel do IAM restringe a escrita ao prefixo da sua source. Quem grava é quem entrega:

| Source | Quem grava | Observação |
| --- | --- | --- |
| 5 (cobrança) | Cobrança | recebe o arquivo semanal da assessoria e o sobe |
| 7 (funding e cessão) | Tesouraria | recebe a planilha mensal do administrador do fundo e a sobe |
| 8 (financeiro e contábil) | Controladoria | sobe o arquivo do fechamento |

Cada remetente grava com um usuário federado ou um papel assumido. A forma de autenticar cada um é do [security design](./security-design.md#81-segredos-e-credenciais). O ambiente de teste tem o seu bucket de entrada, com a mesma política por prefixo e a mesma expiração, e o gerador-de-dados grava nele ([seção 4.2](#origem-do-dado-do-teste)). O [contrato por source](./lld/sources/contrato-por-source.md#dado-pessoal-e-dono-do-fato) não declara dado pessoal nas sources 5, 7 e 8, mas o arquivo pode trazer coluna de identificação que a função descarta em memória, e até lá ela fica em repouso no bucket. Por isso o bucket é separado da camada bruta e tem expiração por ciclo de vida, sem versionamento, de modo que a remoção é permanente ([ADR 0014](../decisions/0014-receber-arquivos-das-sources-5-7-8-em-bucket-de-pouso-com-expiracao.md)). O número de dias é ponto em aberto do security design, com a Compliance. A camada bruta só recebe o que passou pelo contrato ([ADR 0015](../decisions/0015-validar-o-dado-antes-da-camada-bruta.md)).

Ficam descartadas duas alternativas:

- **SFTP gerenciado (AWS Transfer Family).** A assessoria e o administrador do fundo gravariam direto, com um cliente SFTP comum ([AWS, Transfer Family](https://docs.aws.amazon.com/transfer/latest/userguide/what-is-aws-transfer-family.html)). Cobra por hora o mês inteiro: US$ 0,30 por hora na Virgínia do Norte, cerca de R$ 1.200 por mês ([AWS, preços](https://aws.amazon.com/aws-transfer-family/pricing/)). O preço de São Paulo não foi achado. É uma evolução possível se a assessoria precisar gravar direto.
- **URL pré-assinada de PUT, emitida pelo time de dados a cada entrega.** O remetente não precisa de credencial AWS, mas a URL vale como senha até expirar, e sobrescreve objeto de mesma chave ([AWS, URL pré-assinada](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html)). Cada entrega vira um passo manual do time de dados.

<a name="deteccao-da-chegada"></a>
### 8.2 Detecção da chegada

A verificação diária de atraso do [HLD](./system-design-hld.md#53-alerta-de-atraso) lista o prefixo da source no bucket de entrada e usa a data de modificação do objeto como data de chegada. Ela compara essa data com a data esperada e grava o estado na tabela de controle de sources. O objeto tem a data de criação ou a da última modificação, a mais recente ([AWS, metadados do S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingMetadata.html)). Que uma sobrescrita atualize essa data é inferência 🧭, a testar na implementação. Como o objeto expira, o prazo de expiração precisa ser maior que a maior janela de atraso (D+4). Se a Compliance fixar um prazo menor, a função registra a chegada (nome e data, sem dado de negócio) nos metadados antes da expiração 🧭 ([ADR 0014](../decisions/0014-receber-arquivos-das-sources-5-7-8-em-bucket-de-pouso-com-expiracao.md)).

Os prazos são em dias (D+1, D+3 e D+4) e o alerta sai até o fim do dia útil, então a resolução diária é suficiente e não cria componente novo. Fica descartado o evento do S3 com EventBridge e uma função que grava o estado: a entrega é "at least once" e pode levar um minuto ou mais ([AWS, eventos do S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/EventNotifications.html)), e é um componente a mais. Vira evolução se o prazo passar a ser em horas.

<a name="pontos-em-aberto"></a>
## 9. Pontos em aberto

<a name="pontos-em-aberto-ambientes-operacao-recuperacao"></a>
### 9.1 Ambientes, operação e recuperação

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| **Object Lock e a exclusão por titular:** o repositório diz que a bruta guarda só dado mascarado e que a exclusão remove o elo, mas a validação é de Compliance. O [ponto 24 do security design](./security-design.md#pontos-em-aberto) cobre só o prazo de guarda da bruta, e esta compatibilidade não tem ponto escrito lá. | Compliance | Compliance validar a compatibilidade |
| <a name="ti-18-medicao-rpo-rto-n"></a>**Medição real:** os valores de RPO e RTO, o valor de N (20 h) e o dimensionamento do teste reduzido são 🧮 até a implementação medir o reprocesso e o uso. | desenvolvedor | a implementação medir o reprocesso e o uso |
| **Rollback de tarefa avulsa:** a exigência de manter a revisão anterior ativa tem fonte. Voltar a ela como procedimento é inferência, sem página da AWS que use o termo "rollback" para tarefa avulsa. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Backup da réplica de leitura:** a documentação lida diz só que a réplica nasce de um snapshot da origem e não descreve backup dela. Sem efeito, porque ela se recria. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Retenção do RDS e RTO do orquestrador:** o período de retenção é parâmetro registrado (faixa de 0 a 35 dias na API), e o RTO de 1 dia útil do orquestrador segue premissa 🧮. O padrão de 7 dias do console não foi confirmado em página lida. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Fonte da matriz de falhas:** não foi localizada uma página da AWS sobre análise de modos de falha (REL12-BP04 trata de engenharia do caos). A matriz se apoia nas práticas 6.2 a 6.4 do Data Analytics Lens, e o formato das colunas é proposta do projeto. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Ensaio de restauração:** o Data Analytics Lens recomenda testar o backup restaurando-o periodicamente (BP 6.5, sugestão 6.5.3). O v1 não tem ensaio agendado, que foi descartado junto com o RTO de 4 horas úteis. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Evolução registrada:** a cópia SRR da bruta, a DAG de reprocesso própria e a infraestrutura como código da v2 ficam como gatilhos de revisão, sem decisão tomada. | desenvolvedor | sem gatilho, revisar se aparecer caso real |

<a name="pontos-em-aberto-rede-e-chegada"></a>
### 9.2 Rede e chegada dos arquivos

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| <a name="ti-05-power-bi-refresh-gateway"></a>**Teste do refresh agendado do Power BI:** só o teste real diz se a tag regional `PowerBI.BrazilSouth` cobre a origem do refresh do conector Redshift e se o gateway é exigido. Resolve na implementação, e o plano B é o gateway de dados padrão ([seção 7.5](#power-bi-workgroup-publico)). | desenvolvedor | a implementação executar o teste ou a medição |
| **Lista de IPs das sources 3 e 4:** nenhum documento diz se as APIs exigem lista de permissão do lado delas, e depende do fornecedor. O NAT dá o IP fixo, caso exijam ([seção 7.3](#saida-de-rede)). | fornecedor da API | o contrato com o fornecedor dizer se exige lista de permissão |
| **Prazo de expiração do bucket de entrada:** o número de dias e a base legal da guarda são do security design ([ponto 25](./security-design.md#pontos-em-aberto)). A verificação de que nenhum objeto passou do prazo, por inventário do S3, é a implementar 🧭. | Compliance | ver o [ponto 25 do security design](./security-design.md#pontos-em-aberto) |
| **Login do Grafana:** do security design ([ponto 26](./security-design.md#pontos-em-aberto)). | desenvolvedor | ver o [ponto 26 do security design](./security-design.md#pontos-em-aberto) |
| **Domínio e certificado TLS do balanceador:** decisão do desenvolvedor, que a documentação não fecha. | desenvolvedor | sem gatilho, revisar se aparecer caso real |
| **Autenticação dos remetentes:** do security design ([ponto 27](./security-design.md#pontos-em-aberto)). Os remetentes estão na [seção 8.1](#bucket-de-entrada). | desenvolvedor | ver o [ponto 27 do security design](./security-design.md#pontos-em-aberto) |
| <a name="ti-07-papeis-replica"></a>**Propagação de papéis do primário para a réplica:** apoiada na documentação do PostgreSQL, sem confirmação na do RDS 🧭 ([seção 7.2](#credencial-da-extracao)). | desenvolvedor | a implementação executar o teste ou a medição |
| **Cobertura da service tag no refresh do conector Redshift:** inferência 🧭 ([seção 7.5](#power-bi-workgroup-publico)). | desenvolvedor | ver [TI-05](#ti-05-power-bi-refresh-gateway) |
| <a name="ti-08-sobrescrita-data-modificacao"></a>**Sobrescrita e data de modificação:** que um novo envio atualize a data de modificação do objeto é inferência 🧭, a testar na implementação ([seção 8.2](#deteccao-da-chegada)). | desenvolvedor | a implementação executar o teste ou a medição |
| <a name="ti-09-ecs-exec"></a>**ECS Exec:** o custo e a versão mínima da plataforma do Fargate não constam na documentação lida ([seção 7.4](#acesso-grafana-airflow)). | desenvolvedor | a implementação executar o teste ou a medição |
| <a name="ti-10-trafego-nat"></a>**Tráfego do NAT:** o v1 conta 30 GB por mês (APIs mais log). O tráfego de imagens e de chamadas a serviços da AWS pelo NAT não está contado 🧭, e se mede na implementação. | desenvolvedor | a implementação executar o teste ou a medição |

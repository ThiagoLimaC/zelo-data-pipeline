---
Status: Em vigor
Versão: 1.2
Atualizado em: 2026-10-13
---

# Matriz de restrições e custo da arquitetura do v1

> **Escopo:** mostra como a arquitetura escolhida nas ADRs 0004 a 0012 cumpre cada uma das cinco restrições inegociáveis do [contexto de negócio, seção 12](../intention/business-context.md), e consolida o custo mensal de cada escolha contra os dois tetos da seção 9 do contexto. Não decide nada novo: cada decisão está na ADR citada, e este documento reúne a evidência. A terminologia segue o [glossário](../glossario.md).

## 1. Como ler este documento

- **Teto base:** ~R$ 301 mil por mês. Dimensiona o design.
- **Teto conservador:** ~R$ 95 mil por mês. Testa a sensibilidade do mesmo design, reduzindo parâmetros ajustáveis, sem exigir outra stack ([contexto, seção 9](../intention/business-context.md)).
- **Volume do v1:** 1,5 mi de contratos ativos e carteira de R$ 4,5 bi (P1 e P3, [contexto, seção 3](../intention/business-context.md)). Os tetos acima refletem essa carteira ([seção 9](../intention/business-context.md)). Os estágios 1 e 2 não têm volume definido e não entram nas tabelas. As ADRs 0004 e 0007 não têm custo próprio a somar, e a 0007 só compara o Spark.
- **Marcas de origem:** o preço sem marca foi conferido na tabela oficial da AWS para São Paulo (`sa-east-1`) em 2026-10-11. 🧮 é premissa com a derivação na ADR que a usa.

## 2. Premissas de custo

| Premissa | Valor | Origem |
| --- | --- | --- |
| Câmbio | R$ 5,50 por US$ | premissa de projeto 🧮, fixa em todas as ADRs |
| Região | São Paulo (`sa-east-1`) | [ADR 0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md) |
| Fator para preço não conferido | preço dos Estados Unidos × 1,8 | 🧮: referência dos fatores observados em São Paulo (Athena ×1,8; Redshift Serverless ×1,59; alarme do CloudWatch ×1,35; Secrets Manager ×1,0; RDS para PostgreSQL ×2,13 na instância e ×1,90 no disco). Nenhuma linha do total usa mais o fator, depois da conferência do Postgres gerenciado |
| Volume bruto em 12 meses | 204,4 GB (v1) | [contexto, seção 10](../intention/business-context.md) |
| Uso do Redshift Serverless por mês | 60 h a 4 RPU e 100 GB armazenados (v1) | 🧮: cerca de 2 h por dia de batch e consulta; 100 GB é a camada tratada em 12 meses ([ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md)) |
| Usuários de consumo | 12 nominais e 3 simultâneos (v1) | P29 e P30, [contexto, seção 3](../intention/business-context.md) |
| Licença de Power BI e de Excel | do cliente, fora do teto da plataforma | premissa de projeto |

Preços de São Paulo conferidos: Athena US$ 9 por TB lido; Athena Spark US$ 0,35 por DPU-hora; Redshift Serverless US$ 0,5976 por RPU-hora; S3 Standard US$ 0,0405 por GB por mês; Fargate US$ 0,0696 por vCPU-hora e US$ 0,0076 por GB-hora (x86), US$ 0,0557 e US$ 0,00612 (ARM); Secrets Manager US$ 0,40 por segredo e US$ 0,000005 por chamada; CloudWatch US$ 0,135 por alarme padrão, US$ 0,90 por GB de log ingerido e US$ 0,0408 por GB armazenado. RDS para PostgreSQL, sob demanda, instância única: db.t4g.large US$ 0,275 por hora, db.t4g.micro US$ 0,034 por hora e disco de uso geral US$ 0,219 por GB por mês. O Amazon Managed Grafana não existe em São Paulo. Os preços do Glue Data Catalog, do Snowflake e do MWAA em São Paulo não foram conferidos.

## 3. Matriz das cinco restrições

Cada linha diz como a arquitetura cumpre a restrição, em que ADR está a decisão e como se verifica.

| Restrição | Como a arquitetura cumpre | ADRs | Como se verifica |
| --- | --- | --- | --- |
| 1. Um mês fechado é sempre reproduzível | camada bruta imutável em Parquet e camada tratada em tabelas nativas do Redshift Serverless; batch diário determinístico com a data como parâmetro; dbt com versão fixada; mês fechado como cópia imutável e versionada, com trava de exclusão e o commit do código nos metadados; regras de qualidade e quarentena com versão | [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [0007](../decisions/0007-processar-em-batch-diario-com-sql-serverless.md), [0009](../decisions/0009-transformar-com-dbt-core-no-redshift.md), [0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md), [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | reexecutar o período sobre a camada bruta e comparar contagem e soma de verificação por unidade de consistência, com diferença zero ([guidelines, seção 4.5](./engineering-guidelines.md#45-fixtures-e-reprodutibilidade-de-mês-fechado)) |
| 2. Dado pessoal de bureau é minimizado e mascarado | dado e processamento no Brasil; troca do CPF pelo identificador substituto dentro da função de extração, antes de o dlt receber a linha; camada bruta já mascarada; exclusão pela tabela de mapeamento; segredos no Secrets Manager; marts N0 e N1 por esquema; contrato que barra identificador direto no N1; validação de borda; log sem dado pessoal | [0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md), [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md), [0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | teste de log sem dado pessoal (gate de merge); teste de que o N1 não tem coluna de identificador direto; teste de soma N0 igual a N1 ([security design, seção 7](./security-design.md#7-acesso-por-papel)) |
| 3. A extração nunca degrada o core | extração só da réplica de leitura, nunca do primário; snapshot noturno; captura de mudança só por gatilho | [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0007](../decisions/0007-processar-em-batch-diario-com-sql-serverless.md) | a identidade de extração só tem credencial da réplica; o snapshot termina antes do horário comercial do core (gatilho da ADR 0006) |
| 4. O custo mensal cabe no teto | preço de São Paulo conferido onde há tabela oficial (réplica e banco de metadados são 🧮); computação cobrada só enquanto roda (Redshift Serverless e Fargate por hora), com gatilho de custo de 120 horas de uso por mês; sem licença paga nas ferramentas; base de 4 RPU | [0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md) a [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | tabela de custo da seção 4, conferida a cada mudança de premissa |
| 5. O sistema é operável por um engenheiro de dados mais o time atual | SQL como linguagem de transformação; Redshift Serverless sem cluster para dimensionar, com um motor e um formato na camada tratada; dlt no lugar de código próprio de extração; tarefas em contêiner portáveis; componentes listados abaixo | [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md), [0009](../decisions/0009-transformar-com-dbt-core-no-redshift.md), [0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | a lista de componentes operados abaixo e o gatilho de revisão da ADR 0008 (horas de operação por mês) |

**Componentes que o time opera.** É a evidência honesta da restrição 5, e não um argumento a favor dela. O time opera o scheduler, o API server, o processador de DAG e o banco de metadados do Airflow; a réplica de leitura de cada banco da source 1; o Grafana de código aberto; a função de extração das sources 1 e 4; o conversor do ODCS; e o gateway do Power BI, se o refresh agendado exigir. Serviços gerenciados (S3, Redshift Serverless, Secrets Manager, CloudWatch) não entram na lista. A capacidade base do Redshift e a política de backup da camada tratada são configuração a acompanhar ([ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md)). A lista é o principal risco da restrição 5, e é o motivo de o MWAA continuar em aberto: o custo não o exclui, e a [ADR 0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) registra o ponto a reconfirmar.

**Forças e restrições citadas por ADR.** Cada ADR cita, na seção "Forças da decisão", ao menos uma restrição ou um fato do contexto:

| ADR | Restrições e fatos do contexto que a sustentam |
| --- | --- |
| 0004 | restrições 2, 4 e 5; Res. CMN 4.893 e LGPD art. 33 |
| 0005 | restrições 1, 4 e 5; SCD Type 2 (contrato reescrito, status retroativo); unidade de consistência |
| 0006 | restrições 2, 3, 4 e 5; defeitos da source 1 (seção 7.2); frescor diário (seção 8.3) |
| 0007 | restrições 3, 4 e 5; frescor por decisão (seções 8.2 e 8.3) |
| 0008 | restrições 1, 4 e 5; K8 e US10 (alerta até o fim do dia útil) |
| 0009 | restrições 1, 4 e 5; SCD Type 2 e junções temporais |
| 0010 | restrições 2, 4 e 5; contrato e parcelas fecham juntos (guidelines, seção 4.2); P29 e P30 (consumo); níveis N0 e N1 |
| 0011 | restrições 1, 4 e 5; US3; Res. CMN 4.966, art. 68 |
| 0012 | restrições 1, 2, 4 e 5; K8, US10 e o painel da seção 8.3; contrato de dados (schema que muda sem aviso) |

## 4. Custo consolidado

Em R$ por mês, câmbio de R$ 5,50, no volume do v1. Cada linha vem do bloco "Custo mensal" da ADR indicada.

| ADR | Linha | v1 |
| --- | --- | --- |
| [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) | S3 (camada bruta de 5 anos) | 228 |
| [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md) | réplica de leitura de um banco | 1.345 |
| [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | Airflow (plano de controle, banco de metadados, tarefas, segredos) | 1.062 |
| [0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md) | Redshift Serverless (4 RPU, 60 h por mês, 100 GB da camada tratada) | 812 |
| [0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) | mês fechado, 5 anos e até 2 versões por mês | 8 |
| [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | CloudWatch e Grafana | 288 |
| 0007 e 0009 | sem linha própria (computação e leitura contadas acima) | 0 |
| | **Total** | **3.743** |
| | % do teto base (~R$ 301 mil) | 1,2% |
| | % do teto conservador (~R$ 95 mil) | 3,9% |

**Leitura.**

- O v1 cabe nos dois tetos com folga. A restrição 4 deixou de ser a que decide a escolha de ferramenta: ela continua exigindo previsibilidade, garantida pela computação cobrada só enquanto roda e pelo gatilho de custo de 120 horas de uso por mês do Redshift Serverless ([ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md)).
- As duas maiores linhas são a réplica de leitura (R$ 1.345) e o Airflow (R$ 1.062), juntas ~64% do total.
- O motor é a terceira maior linha (R$ 812), e o Redshift Serverless custa R$ 317 por mês a mais que o Athena (R$ 495 na premissa de 10 TB lidos). O Snowflake Standard no mesmo uso custaria ~R$ 1.045 e levaria o total a ~R$ 3.976, e o Enterprise, ~R$ 1.557, a ~R$ 4.488. Os preços do Snowflake não foram conferidos em São Paulo.
- O custo também não exclui o MWAA (cerca de R$ 1.970 nos preços dos Estados Unidos, não conferido em São Paulo). A [ADR 0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) mantém o Airflow em contêiner e registra o ponto a reconfirmar.
- O Redshift Serverless a 60 horas por mês (R$ 812) fica abaixo do gatilho de custo de 120 horas (~R$ 1.578 de computação a 4 RPU), com folga de duas vezes na premissa.
- O benefício das horas (R$ 453,6 mil por ano, P12 em 600 h) cobre o engenheiro (R$ 216 mil por ano) sozinho, então o teto é positivo mesmo sem captura de vazamento (~R$ 20 mil/mês, dos quais o total usa ~18%). O vazamento (P17), a premissa mais incerta, define os tetos acima desse piso ([contexto, seção 9](../intention/business-context.md)).

**Alavancas de custo, sem necessidade hoje.** O processador ARM no Fargate leva o plano de controle do Airflow de R$ 681 a R$ 546 e o Grafana de R$ 170 a R$ 136. O painel no Power BI em vez do Grafana (ADR 0012) corta mais R$ 136. A réplica de leitura restaurada por noite numa instância temporária também reduziria a maior linha, e não foi avaliada (ADR 0006).

## 5. Dimensionamento

O dimensionamento do design usa o volume do v1 (P28). O volume em linhas e GB por entidade está na [seção 10 do contexto de negócio](../intention/business-context.md). Os snapshots diários de contratos e de parcelas são cerca de 97% do volume bruto, então a decisão de manter snapshot completo ([ADR 0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md)) é a que mais pesa no armazenamento e na leitura.

## 6. Pontos em aberto

- **Preços não conferidos em São Paulo:** Glue Data Catalog, Snowflake, MWAA e o armazenamento gerenciado e o snapshot do Redshift Serverless (lidos por resumo da lista de preços). O Glue Data Catalog foi tratado como custo desprezível, sem fator, e o MWAA está só nos preços dos Estados Unidos.
- **Linhas de custo não calculadas:** acesso à API do Airflow e ao Grafana (balanceador ou equivalente), saída de rede dos contêineres (NAT ou endpoints) e chaves de criptografia (KMS) podem somar ao v1, que usa 3,9% do teto conservador.
- **Transação entre contrato e parcelas e snapshot do dbt em tabela nativa, prazo do Object Lock e pontos de verificação da ADR 0012:** pré-requisitos da restrição 1 e da qualidade, listados nas ADRs 0005, 0009, 0011 e 0012.
- **Capacidade da base do Redshift:** limite de 100 colunas por tabela e de 64 GB na base de 4 RPU, a verificar contra o esquema real de contratos e parcelas ([ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md)). O armazenamento da camada tratada em 5 anos (~511 GB) não foi dimensionado e somaria cerca de R$ 120 por mês.
- **Adaptador de qualidade:** o equivalente do `soda-athena` para Redshift não foi verificado ([ADR 0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md)).
- **Número de bancos da source 1:** a réplica soma uma linha por banco.
- **Conector e gateway do Power BI:** o conector para Redshift e a necessidade de gateway no refresh agendado não foram verificados. Se o gateway for necessário, o host entra no custo (ADR 0010).
- **Medições reais:** horas de uso do Redshift Serverless, duração do snapshot e do batch, e latência são premissas até a implementação, e viram issue de implementação.
- **Estágios 1 e 2:** sem multiplicador de volume (ponto A1 do contexto, seção 14).
- **MWAA ou Airflow em contêiner:** o custo não decide mais (ADR 0008), e o ponto fica a reconfirmar pelo desenvolvedor.
- **Horas de fechamento manual (P12):** 600 h/mês, premissa 🧮 sem dado público que ligue esforço a volume (contexto, seção 3).
- **Normas:** os arts. 15 a 17 da Res. CMN 4.893 foram lidos em cópia não oficial, e a Res. CD/ANPD nº 19/2024, em resumo ([ADR 0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md)).

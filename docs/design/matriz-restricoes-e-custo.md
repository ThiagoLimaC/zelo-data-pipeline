---
Status: Em vigor
Versão: 1.8
Atualizado em: 2026-10-30
---

# Custo da arquitetura do v1

> **Escopo:** consolida o custo mensal de cada escolha das ADRs 0004 a 0012 contra os dois tetos da seção 9 do [contexto de negócio](../intention/business-context.md#orcamento-teto-plataforma), com as premissas e o dimensionamento. O mapa das cinco restrições inegociáveis e dos componentes está no [HLD](./system-design-hld.md). Não decide nada novo: cada decisão está na ADR citada, e este documento reúne a evidência. O nome do arquivo ainda diz "matriz", e a renomeação fica para a issue 9. A terminologia segue o [glossário](../glossario.md).

## 1. Como ler este documento

- **Teto base:** ~R$ 301 mil por mês. Dimensiona o design.
- **Teto conservador:** ~R$ 95 mil por mês. Testa a sensibilidade do mesmo design, reduzindo parâmetros ajustáveis, sem exigir outra stack ([contexto, seção 9](../intention/business-context.md#orcamento-teto-plataforma)).
- **Volume do v1:** 1,5 mi de contratos ativos e carteira de R$ 4,5 bi (P1 e P3, [contexto, seção 3](../intention/business-context.md#premissas-numeradas)). Os tetos acima refletem essa carteira ([seção 9](../intention/business-context.md#orcamento-teto-plataforma)). Os estágios 1 e 2 não têm volume definido e não entram nas tabelas. As ADRs 0004 e 0007 não têm custo próprio a somar, e a 0007 só compara o Spark.
- **Marcas de origem:** o preço sem marca foi conferido na tabela oficial da AWS para São Paulo (`sa-east-1`) em 2026-10-11. 🧮 é premissa com a derivação na ADR que a usa.

## 2. Premissas de custo

| Premissa | Valor | Origem |
| --- | --- | --- |
| <a name="premissa-cambio"></a>Câmbio | R$ 5,50 por US$ | premissa de projeto 🧮; esta linha é a dona do valor, e as ADRs guardam o da data de cada decisão |
| Região | São Paulo (`sa-east-1`) | [ADR 0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md) |
| Fator para preço não conferido | preço dos Estados Unidos × 1,8 | 🧮: referência dos fatores observados em São Paulo (Athena ×1,8; Redshift Serverless ×1,59; alarme do CloudWatch ×1,35; Secrets Manager ×1,0; RDS para PostgreSQL ×2,13 na instância e ×1,90 no disco). Nenhuma linha do total usa mais o fator, depois da conferência do Postgres gerenciado |
| Volume bruto em 12 meses | 269,0 GB (v1) | [contexto, seção 10](../intention/business-context.md#trajetoria-crescimento) |
| <a name="premissa-uso-redshift"></a>Uso do Redshift Serverless por mês | 60 h a 4 RPU e 100 GB armazenados (v1) | 🧮: cerca de 2 h por dia de batch e consulta; 100 GB é a camada tratada em 12 meses ([ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md)) |
| Usuários de consumo | 12 nominais e 3 simultâneos (v1) | P29 e P30, [contexto, seção 3](../intention/business-context.md#premissas-numeradas) |
| Licença de Power BI e de Excel | do cliente, fora do teto da plataforma | premissa de projeto |

Preços de São Paulo conferidos: Athena US$ 9 por TB lido; Athena Spark US$ 0,35 por DPU-hora; Redshift Serverless US$ 0,5976 por RPU-hora; S3 Standard US$ 0,0405 por GB por mês; Fargate US$ 0,0696 por vCPU-hora e US$ 0,0076 por GB-hora (x86), US$ 0,0557 e US$ 0,00612 (ARM); Secrets Manager US$ 0,40 por segredo e US$ 0,000005 por chamada; CloudWatch US$ 0,135 por alarme padrão, US$ 0,90 por GB de log ingerido e US$ 0,0408 por GB armazenado. RDS para PostgreSQL, sob demanda, instância única: db.t4g.large US$ 0,275 por hora, db.t4g.micro US$ 0,034 por hora e disco de uso geral US$ 0,219 por GB por mês. O Amazon Managed Grafana não existe em São Paulo. Os preços do Glue Data Catalog, do Snowflake e do MWAA em São Paulo não foram conferidos.

### 2.1 Donos dos fatos

Os fatos abaixo aparecem em outros documentos. O dono de cada um é a linha indicada na segunda coluna. Só os documentos da terceira coluna repetem o valor, e nas ADRs ele é o valor da data da decisão, sempre ao lado do link para o dono. Os demais apontam para o dono sem repetir o número (regra da [política de referências cruzadas](../referencias-cruzadas.md#4-dono-do-fato)). Esta tabela é a única dos donos: o gatilho de 120 horas tem como dono a [ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#gatilho-custo-120-horas), porque o gatilho é decisão e este documento não decide nada.

| Fato | Dono | Cópias permitidas |
| --- | --- | --- |
| Câmbio de R$ 5,50 por US$ | [linha do câmbio](#premissa-cambio) | ADRs [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0007](../decisions/0007-processar-em-batch-diario-com-sql-serverless.md), [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md), [0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), [0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) e [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md), onde a frase faz conta ou comparação; a [ADR 0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md) aponta sem o número |
| Percentual do custo total sobre os tetos (1,7% e 5,4%) | [linha do percentual do total](#custo-total-pct-teto) | o percentual de cada linha, nas ADRs 0005, 0006, 0008, 0010, 0011 e 0012, é o da data da decisão, com a frase "os tetos são os da data desta decisão" |
| Gatilho de custo de 120 horas de uso do Redshift Serverless por mês | [linha de custo da tabela de gatilhos da ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#gatilho-custo-120-horas) | esta matriz e o [HLD](./system-design-hld.md), sempre com link |
| Uso do Redshift Serverless de 60 horas por mês | [linha do uso do Redshift](#premissa-uso-redshift) | ADRs 0007 e 0010, onde a frase faz conta ou comparação |
| Base de 4 RPU do Redshift Serverless | [linha do uso do Redshift](#premissa-uso-redshift) | ADRs 0007 e 0010, onde a frase faz conta ou comparação; o [HLD](./system-design-hld.md) aponta sem o número |

## 3. Custo consolidado

Em R$ por mês, câmbio de R$ 5,50, no volume do v1. Cada linha vem do bloco "Custo mensal" da ADR indicada.

| ADR | Linha | v1 |
| --- | --- | --- |
| [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) | S3 (camada bruta de [5 anos](./security-design.md#retencao-camada-bruta)) | 300 |
| [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md) | réplicas de leitura de dois bancos | 2.690 |
| [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | Airflow (plano de controle, banco de metadados, tarefas, segredos) | 1.062 |
| [0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md) | Redshift Serverless (4 RPU, 60 h por mês, 100 GB da camada tratada) | 812 |
| [0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) | mês fechado, [5 anos](./security-design.md#55-donos-dos-prazos-copiados) e até 2 versões por mês | 8 |
| [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | CloudWatch e Grafana | 288 |
| 0007 e 0009 | sem linha própria (computação e leitura contadas acima) | 0 |
| | **Total** | **5.160** |
| | <a name="custo-total-pct-teto"></a>% do teto base (~R$ 301 mil) | 1,7% |
| | % do teto conservador (~R$ 95 mil) | 5,4% |

**Leitura.**

- O v1 cabe nos dois tetos com folga. A [restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto) deixou de ser a que decide a escolha de ferramenta: ela continua exigindo previsibilidade, garantida pela computação cobrada só enquanto roda e pelo [gatilho de custo](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#gatilho-custo-120-horas) de 120 horas de uso por mês do Redshift Serverless.
- As duas maiores linhas são as réplicas de leitura (R$ 2.690) e o Airflow (R$ 1.062), juntas ~73% do total.
- O motor é a terceira maior linha (R$ 812), e o Redshift Serverless custa R$ 317 por mês a mais que o Athena (R$ 495 na premissa de 10 TB lidos). O Snowflake Standard no mesmo uso custaria ~R$ 1.045 e levaria o total a ~R$ 5.393, e o Enterprise, ~R$ 1.557, a ~R$ 5.905. Os preços do Snowflake não foram conferidos em São Paulo.
- O custo também não exclui o MWAA (cerca de R$ 1.970 nos preços dos Estados Unidos, não conferido em São Paulo). A [ADR 0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) mantém o Airflow em contêiner e registra o ponto a reconfirmar.
- O Redshift Serverless a 60 horas por mês (R$ 812) fica abaixo do [gatilho de custo](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#gatilho-custo-120-horas) de 120 horas (~R$ 1.578 de computação a 4 RPU), com folga de duas vezes na premissa.
- O benefício das horas (R$ 453,6 mil por ano, P12 em 600 h) cobre o engenheiro (R$ 216 mil por ano) sozinho, então o teto é positivo mesmo sem captura de vazamento (~R$ 20 mil/mês, dos quais o total usa ~18%). O vazamento (P17), a premissa mais incerta, define os tetos acima desse piso ([contexto, seção 9](../intention/business-context.md#orcamento-teto-plataforma)).

**Alavancas de custo, sem necessidade hoje.** O processador ARM no Fargate leva o plano de controle do Airflow de R$ 681 a R$ 546 e o Grafana de R$ 170 a R$ 136. O painel no Power BI em vez do Grafana (ADR 0012) corta mais R$ 136. A réplica de leitura restaurada por noite numa instância temporária também reduziria a maior linha, e não foi avaliada (ADR 0006).

## 4. Dimensionamento

O dimensionamento do design usa o volume do v1 (P28). O volume em linhas e GB por entidade está na [seção 10 do contexto de negócio](../intention/business-context.md#trajetoria-crescimento). Os snapshots diários de contratos, de parcelas e de pagamentos são cerca de 98% do volume bruto, então a decisão de manter snapshot completo ([ADR 0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md)) é a que mais pesa no armazenamento e na leitura.

## 5. Pontos em aberto

- **Preços não conferidos em São Paulo:** Glue Data Catalog, Snowflake, MWAA e o armazenamento gerenciado e o snapshot do Redshift Serverless (lidos por resumo da lista de preços). O Glue Data Catalog foi tratado como custo desprezível, sem fator, e o MWAA está só nos preços dos Estados Unidos.
- **Linhas de custo não calculadas:** acesso à API do Airflow e ao Grafana (balanceador ou equivalente), saída de rede dos contêineres (NAT ou endpoints) e chaves de criptografia (KMS) podem somar ao v1, que usa 5,4% do teto conservador.
- **Pontos de teste que não são de custo:** a transação entre contrato e parcelas, o prazo do Object Lock e os adaptadores de qualidade estão nas ADRs 0005, 0009, 0011 e 0012 e nos [pontos em aberto do HLD](./system-design-hld.md#7-pontos-em-aberto).
- **Capacidade da base do Redshift:** limite de 100 colunas por tabela e de 64 GB na base de 4 RPU, conferido contra o [dicionário](./lld/sources/dicionario-das-sources.md#dicionario-source-1) quanto às colunas (contratos tem 19 e parcelas 7 na source, longe de 100) e ainda a verificar quanto ao espaço ([ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md)). O armazenamento da camada tratada em 5 anos (~511 GB) não foi dimensionado e somaria cerca de R$ 120 por mês.
- **Número de bancos da source 1:** são dois, premissa de projeto ([contexto, seção 3](../intention/business-context.md#premissa-bancos-source-1)), e cada banco a mais soma uma réplica.
- **Gateway do Power BI:** o conector para Redshift existe, e a necessidade de gateway no refresh agendado não foi verificada. Se o gateway for necessário, o host entra no custo ([ADR 0010](../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md) e [HLD](./system-design-hld.md)).
- **Medições reais:** horas de uso do Redshift Serverless, duração do snapshot e do batch, e latência são premissas até a implementação, e viram issue de implementação.
- **Estágios 1 e 2:** sem multiplicador de volume (ponto A1 do [contexto, seção 14](../intention/business-context.md#14-pontos-em-aberto)).
- **MWAA ou Airflow em contêiner:** o custo não decide mais (ADR 0008), e o ponto fica a reconfirmar pelo desenvolvedor.
- **Horas de fechamento manual (P12):** 600 h/mês, premissa 🧮 sem dado público que ligue esforço a volume (contexto, seção 3).
- **Normas:** os arts. 15 a 17 da Res. CMN 4.893 foram lidos em cópia não oficial, e a Res. CD/ANPD nº 19/2024, em resumo ([ADR 0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md)).

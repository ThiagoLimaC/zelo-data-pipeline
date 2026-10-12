# 0010. Escolher o motor de consulta e organizar os marts por nível de acesso

## Status

Em vigor

## Data

2026-10-11

## Contexto e problema

O resultado do pipeline é consumido por pessoas em Power BI e em planilha. Duas coisas precisam ser decididas: com que motor as tabelas tratadas são consultadas, e como as tabelas de consumo (marts) respeitam os níveis de acesso a dado pessoal. A pergunta é: o contexto exige um warehouse dedicado já no v1, ou o motor que lê a camada tratada basta, e com que gatilho a resposta muda?

O consumo é pequeno e é premissa de negócio escrita antes da escolha: 12 usuários nominais no v1, com 25% ativos no pico, ou seja, 3 simultâneos (P29 e P30, [contexto de negócio, seção 3](../intention/business-context.md)). O time de dados é ativo no consumo: acessa o conteúdo, e o engenheiro de dados contratado entrega o sistema confiável e escalável.

## Forças da decisão

- O custo cabe no teto (restrição 4, [seção 12](../intention/business-context.md)). O teto base é de ~R$ 301 mil por mês e o conservador, de ~R$ 95 mil, no total da plataforma, e o motor de consulta é a linha que mais varia com o uso.
- Dado pessoal é minimizado e mascarado (restrição 2), e o acesso é por nível: N0 (agregado) para CFO, Parcerias e Compliance, e N1 (por contrato, com identificador substituto) para Risco, Controladoria, Cobrança e Time de dados ([security design, seções 7.1 e 7.2](../design/security-design.md#71-níveis-de-acesso)).
- Operável por um engenheiro de dados mais o time atual (restrição 5): o consumidor usa Power BI e Excel, e o engenheiro de dados provisiona só o mínimo para isso funcionar.
- A camada tratada é Iceberg no S3 ([ADR 0005](./0005-armazenar-em-s3-com-parquet-e-iceberg-so-na-camada-tratada.md)), a transformação é dbt no Athena ([ADR 0009](./0009-transformar-com-dbt-core-no-athena.md)), e o processamento é batch diário ([ADR 0007](./0007-processar-em-batch-diario-com-sql-serverless.md)).
- Nenhuma decisão do v1 exige frescor menor que um dia ([seção 8.3](../intention/business-context.md)), então o consumo não pede consulta interativa em tempo real.
- Um contrato e suas parcelas fecham juntos, e o commit do Iceberg é por tabela (ADR 0005). É um fato candidato a gatilho.
- A regra da [ADR 0003](./0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md): nenhum fato do contexto exige um warehouse dedicado hoje.

## Opções consideradas

Preços de São Paulo conferidos na tabela oficial da AWS, exceto onde marcado. Câmbio de R$ 5,50. O Athena cobra por dado lido, e o Redshift e o Snowflake cobram por hora de uso, então os custos vêm em duas tabelas.

| Athena (US$ 9 por TB lido, sem custo parado) | v1 |
| --- | --- |
| Dado lido por mês 🧮 | 10 TB |
| Custo por mês | R$ 495 |

| Warehouse, custo por horas de uso por mês | 60 h | 240 h | 720 h |
| --- | --- | --- | --- |
| **Redshift Serverless**, base de 4 RPU (US$ 0,5976 por RPU-hora, só enquanto roda) | R$ 789 | R$ 3.155 | R$ 9.466 |
| **Snowflake**, X-Small, Standard em São Paulo (US$ 3,10 por crédito, 1 crédito por hora, porte assumido, não reconferido 🧮) | R$ 1.023 | R$ 4.092 | R$ 12.276 |

- **Opção 1: Athena no v1, com gatilho escrito para um warehouse dedicado.** Sem custo parado e sem componente a operar. Os limites são a cota de consultas simultâneas e a latência de uma consulta sobre Iceberg.
- **Opção 2: Redshift Serverless desde o v1.** Resolve concorrência e transação entre tabelas. A 60 horas por mês custa R$ 789, e o total do v1 sobe para ~R$ 3.632 por mês, ainda dentro dos dois tetos (abaixo).
- **Opção 3: Snowflake em São Paulo desde o v1.** Mesmo argumento do Redshift, com custo maior no porte assumido, e mais uma plataforma para o time conhecer.

## Decisão

Opção escolhida: "Opção 1", porque nenhum fato do contexto exige um warehouse dedicado hoje. O custo não decide, porque as três opções cabem nos dois tetos: com o Redshift de 60 horas no lugar do Athena, o total do v1 passa de ~R$ 3.338 para ~R$ 3.632 por mês (1,2% do teto base e 3,8% do conservador), e com o Snowflake, para ~R$ 3.866 (1,3% e 4,1%). O total consolidado está no [documento de matriz e custo](../design/matriz-restricoes-e-custo.md). A escolha vem da regra da ADR 0003 e da ausência de fato que peça um warehouse.

**Motor atrás de porta.** O motor é o adaptador de uma porta "consultar a camada tratada e publicar o mart". Redshift Serverless e Snowflake em São Paulo são os candidatos nomeados se um gatilho disparar, e o Athena fica com limites por workgroup (limite de dado lido por consulta e por grupo) enquanto for o motor.

**Gatilhos para reabrir a escolha** (valores escritos antes da medição, avaliados na escala do v1):

- **Concorrência:** 16 ou mais consultas simultâneas, 80% da cota de 20 consultas DML ativas do Athena em `sa-east-1` (ajustável), em três picos seguidos. É o gatilho menos provável: com Power BI em modo de importação, a carga vem dos refreshes escalonados e não dos 3 a 6 usuários simultâneos.
- **Latência:** p95 acima de 20 segundos nos painéis da prévia gerencial, em três dias seguidos, depois de checar a compactação do Iceberg ([ADR 0005](./0005-armazenar-em-s3-com-parquet-e-iceberg-so-na-camada-tratada.md)).
- **Custo:** o Athena passar de R$ 500 por mês, cerca de 10,1 TB lidos a US$ 9 por TB, o que equivale a cerca de 38 horas por mês do Redshift Serverless de 4 RPU. A premissa do v1 (10 TB, R$ 495) fica na linha desse gatilho, e portanto ele pode disparar já no v1. É um gatilho que pode disparar, e não uma guarda que nunca tocaria.
- **Governança e consistência (fatos candidatos):** (a) a necessidade de uma única tabela com restrição por linha ou coluna, em vez de dois marts; o suporte do Athena e do Lake Formation a isso em tabelas Iceberg não foi verificado; (b) o teste de invariante da unidade de consistência por entidade falhar mesmo com o registro de controle da ADR 0005, o que pede transação entre tabelas.

Esta decisão só registra a escolha e os gatilhos. A medição real (leitura, latência, concorrência) vira issue de implementação.

**Marts N0 e N1 como convenção.**

- Há dois marts: N0 (agregado, sem dado pessoal) e N1 (por contrato, com identificador substituto e quase-identificadores generalizados). O N0 é derivado do N1.
- Teste de dados: a soma do N0 é igual à soma do N1 por unidade de consistência. O contrato de dados do N1 barra qualquer coluna de identificador direto.
- A permissão é por esquema (um para cada nível), e o papel humano recebe só o nível da matriz do security design. O mecanismo (políticas de IAM ou Lake Formation) fica para a implementação 🧭.

**Consumo.**

- Power BI em modo de importação por padrão, com refresh diário escalonado, um modelo e um workspace por nível. Excel consome o modelo do Power BI ("Analisar no Excel", não verificado 🧭).
- O modo DirectQuery só entra se surgir uma decisão com frescor menor que um dia.
- O conector do Athena do Power BI está disponível de forma geral, é fornecido pela Amazon e aceita importação e DirectQuery, e exige o driver ODBC. O Power Query Online exige um gateway local com DSN de sistema. Se o refresh agendado no serviço também exigir um gateway, o custo e a operação do host dele entram nas medições (a confirmar). A capacidade compartilhada do Power BI Pro permite 8 refreshes por dia, com limite de 2 horas cada, e dois modelos com um refresh diário cada ficam bem abaixo disso.
- Licença do Power BI e do Excel é do cliente e está fora do teto da plataforma (premissa).

## Consequências

### Positivas

- Custo próximo de zero parado: o Athena cobra por dado lido, e a plataforma do v1 usa ~3,5% do teto conservador.
- Dois marts por nível dão a separação do security design sem política por linha ou por atributo, que o security design descartou para o time pequeno.
- A porta mantém aberta a troca de motor, e os gatilhos têm número escrito antes da medição.
- O Power BI em importação tira a carga de consulta dos usuários e a põe num refresh previsível.

### Negativas

- A latência de uma consulta Athena sobre Iceberg é maior que a de um warehouse, e a compactação do Iceberg passa a ser parte do desempenho.
- A atomicidade entre contrato e parcelas depende da regra do registro de controle (ADR 0005), e não do motor.
- O Athena tem cota de consultas simultâneas, ajustável mas limitada.
- O custo do Athena cresce com o dado lido, e o v1 chega à linha do gatilho de custo na premissa de 10 TB.
- Dois marts duplicam o dado derivado e exigem o teste de soma para não divergirem.
- O refresh agendado do Power BI pode exigir um gateway com um host a operar, ainda não confirmado.

## Custo mensal

| | v1 |
| --- | --- |
| Athena (US$ 9 por TB; 10 TB lidos por mês 🧮) | **R$ 495** |
| Gateway do Power BI, se necessário | não calculado |

No v1 são ~0,16% do teto base e ~0,5% do conservador. A premissa de leitura mensal (10 TB) vem de 30 execuções diárias sobre a camada tratada mais o refresh do Power BI e consultas avulsas, e é premissa 🧮 a medir.

## Mais informações

- Fontes: página de preços do Athena (US$ 5 e US$ 9 por TB, Estados Unidos e São Paulo) e a tabela oficial de preços da AWS para Redshift Serverless e Athena Spark, lidas em 2026-10-11; documentação do conector Athena do Power BI e dos limites de refresh da capacidade compartilhada, lidas durante a avaliação desta decisão.
- O preço do Snowflake vem da pesquisa desta avaliação e não foi reconferido na calculadora. As horas de uso do warehouse (60, 240 e 720) são premissas 🧮 de dimensionamento: 60 h é cerca de 2 h por dia de batch e consulta, e as outras duas são sensibilidade.
- Gatilho de revisão desta ADR: qualquer um dos gatilhos acima.

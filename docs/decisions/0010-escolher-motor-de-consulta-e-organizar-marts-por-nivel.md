---
Status: Depreciada
Versão: 1.5
Atualizado em: 2026-11-12
---

# 0010. Escolher o motor de consulta e organizar os marts por nível de acesso

## Contexto e problema

O resultado do pipeline é consumido por pessoas em Power BI e em planilha. Duas coisas precisam ser decididas: com que motor a camada tratada é consultada, e como as tabelas de consumo (marts) respeitam os níveis de acesso a dado pessoal. A pergunta é: que warehouse entra no fluxo principal, e o que o Athena passa a ser?

Ao montar o diagrama de visão geral do HLD (High-Level Design, #7), decidiu-se colocar um warehouse dedicado no fluxo principal, para o HLD nascer com o fluxo que vai valer. A [ADR 0003](./0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md) exige um fato do contexto para admitir o padrão.

O consumo é pequeno e é premissa de negócio escrita antes da escolha: 12 usuários nominais no v1, com 25% ativos no pico, ou seja, 3 simultâneos (P29 e P30, [contexto de negócio, seção 3](../intention/business-context.md#premissas-numeradas)). O time de dados é ativo no consumo: acessa o conteúdo, e o engenheiro de dados contratado entrega o sistema confiável e escalável.

## Forças da decisão

- Um contrato e suas parcelas fecham juntos ([engineering guidelines, seção 4.2](../design/engineering-guidelines.md#unidade-de-consistencia)). É o fato do contexto que a regra da ADR 0003 pede: a garantia entre as duas tabelas é transação, e o commit do Iceberg é por tabela.
- O custo cabe no teto ([restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto), [seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis)). O teto base é de ~R$ 301 mil por mês e o conservador, de ~R$ 95 mil, no total da plataforma (valores da data desta decisão; os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma)).
- Dado pessoal é minimizado e mascarado ([restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado)), e o acesso é por nível: N0 (agregado) para CFO, Parcerias e Compliance, e N1 (por contrato, com identificador substituto) para Risco, Controladoria, Cobrança e Time de dados ([security design, seções 7.1 e 7.2](../design/security-design/acesso-segredos-e-logs.md#71-níveis-de-acesso)).
- Operável por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)): um motor reduz a lista de componentes que o time opera e deixa o acesso por nível numa superfície só. O consumidor usa Power BI e Excel.
- A camada tratada é tabela nativa do motor ([ADR 0005](./0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md)), a transformação é dbt ([ADR 0009](./0009-transformar-com-dbt-core-no-redshift.md)), e o processamento é batch diário ([ADR 0007](./0007-processar-em-batch-diario-com-sql-serverless.md)).
- Nenhuma decisão do v1 exige frescor menor que um dia ([seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources)), então o consumo não pede consulta interativa em tempo real.
- Dado e processamento ficam no Brasil por padrão ([ADR 0004](./0004-manter-dado-e-processamento-no-brasil-por-padrao.md)), e a ferramenta fica atrás de porta, com troca barata ([guidelines, seção 1.3](../design/engineering-guidelines.md#agnosticismo-de-ferramenta)).

## Opções consideradas

Preços em dólar, câmbio de R$ 5,50, para o mesmo uso: 60 horas por mês de computação e 100 GB armazenados, a premissa de 12 meses do v1 🧮 (valores da data desta decisão; os vigentes estão na [linha do câmbio](../design/infrastructure-design/componentes-e-custo.md#premissa-cambio) e na [linha do uso do Redshift](../design/infrastructure-design/componentes-e-custo.md#premissa-uso-redshift) do documento de infraestrutura).

| Opção | US$ por mês | R$ por mês |
| --- | --- | --- |
| Redshift Serverless, 4 RPU (US$ 0,5976 por RPU-hora em São Paulo, conferido) | 147,72 | 812 |
| Snowflake Standard (preço não conferido em São Paulo 🧮) | 190,05 | 1.045 |
| Snowflake Enterprise (preço não conferido em São Paulo 🧮) | 283,05 | 1.557 |
| Athena (US$ 9 por TB lido, 10 TB por mês 🧮) | 90,00 | 495 |

O Athena é a opção mais barata e é a única das quatro sem transação entre tabelas.

- **Opção 1: Redshift Serverless.** Um motor só, na mesma plataforma AWS do resto do pipeline. A transação entre tabelas vem do motor, e a base do dimensionamento (ver a [linha do uso do Redshift](../design/infrastructure-design/componentes-e-custo.md#premissa-uso-redshift) do documento de infraestrutura) está disponível em São Paulo (anúncio da AWS de 2026-05-29). Custa um componente gerenciado novo e um limite de capacidade (abaixo).
- **Opção 2: Snowflake em São Paulo.** Mais caro para o mesmo uso e fornecedor fora da AWS, com autenticação nova. A residência dos metadados e da telemetria em `sa-east-1` não foi confirmada. O que ele tem a mais (viagem no tempo longa e política por linha) o desenho não exige.
- **Opção 3: manter o Athena e o warehouse só por gatilho (a decisão anterior desta ADR).** Não custa nada parado, mas deixa a atomicidade entre contrato e parcelas numa regra do projeto, e o HLD já decidiu colocar o warehouse no fluxo.

Outros warehouses não foram pesquisados.

## Decisão

Opção escolhida: "Opção 1", o **Redshift Serverless** como warehouse do fluxo principal, com a camada tratada e os marts N0 e N1 em tabelas nativas dele. Ela cumpre o fato "contrato e parcelas fecham juntos" com transação do motor e sem formato intermediário, na mesma plataforma AWS do resto do pipeline, e custa menos que o Snowflake no mesmo uso.

**Papel do Athena.** Sai do fluxo. Um motor reduz a lista de componentes operados e deixa o acesso por nível numa única superfície. O Athena como consulta ad hoc somente leitura sobre a camada tratada fica descartado por ora: seria um segundo motor e um caminho de acesso à camada tratada fora dos esquemas N0 e N1. A reabertura dele está ligada ao gatilho de custo.

**Motor atrás de porta.** O motor é o adaptador de uma porta "consultar a camada tratada e publicar o mart". Trocar de motor é trocar de adaptador do dbt e rever o dialeto, e a camada bruta em Parquet mais o SQL do dbt preservam a portabilidade.

**Fato justificador.** A regra da ADR 0003 é cumprida sem exceção: o fato é "contrato e parcelas fecham juntos" (guidelines, seção 4.2). A decisão é preventiva: o teste de invariante entre as duas tabelas nunca falhou, e o projeto ainda não tem medição que o contradiga. A [restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro) entra como reforço, e não como motivo principal.

**Gatilhos para reabrir a escolha** (valores escritos antes da medição, avaliados na escala do v1 🧮). Cada gatilho da versão anterior desta ADR aparece com o destino dele:

| Gatilho anterior | Destino | Motivo |
| --- | --- | --- |
| <a name="gatilho-custo-120-horas"></a>Custo: Athena acima de R$ 500 por mês | Reescrito | Passa a ser mais de 120 horas de uso do Redshift por mês, o dobro da [premissa de uso](../design/infrastructure-design/componentes-e-custo.md#premissa-uso-redshift), o que dá ~R$ 1.578 de computação a 4 RPU (valor da data desta decisão; o vigente está no [documento de infraestrutura](../design/infrastructure-design/componentes-e-custo.md#premissa-uso-redshift)). Ao disparar, reabre também o Athena como leitura ad hoc |
| Latência: p95 acima de 20 s | Mantido | Mesmo valor, nos painéis da prévia gerencial, em três dias seguidos. Sai a checagem da compactação do Iceberg, que deixa de existir |
| Concorrência: 16 consultas DML simultâneas | Removido | Dependia da cota de consultas DML ativas do Athena, que sai do fluxo |
| Governança: política por linha em uma tabela só | Resolvido pela revisão | Com o warehouse no fluxo, deixa de ser gatilho. A convenção de um mart por nível continua, e a política por linha segue descartada pelo security design |
| Consistência: teste de invariante falhar | Resolvido pela revisão | A transação entre tabelas passa a vir do motor 🧭. O mecanismo no dbt é ponto em aberto, e o teste de invariante segue valendo na implementação |
| (novo) Capacidade da base | Criado | Tabela com mais de 100 colunas ou uso de memória acima de 64 GB, o que pede 8 RPU e dobra o custo por hora |

Esta decisão só registra a escolha e os gatilhos. A medição real (uso, latência) vira issue de implementação.

**Marts N0 e N1 como convenção.**

- Há dois marts: N0 (agregado, sem dado pessoal) e N1 (por contrato, com identificador substituto e quase-identificadores generalizados). O N0 é derivado do N1.
- Teste de dados: a soma do N0 é igual à soma do N1 por unidade de consistência. O contrato de dados do N1 barra qualquer coluna de identificador direto.
- A permissão é por esquema (um para cada nível), com `GRANT` para o papel humano que a matriz do security design autoriza. O papel IAM da conexão do dbt (`GetCredentials`, método `iam_role` do `dbt-redshift`) é a direção e fica a confirmar na implementação 🧭.

**Consumo.**

- Power BI em modo de importação por padrão, com refresh diário escalonado, um modelo e um workspace por nível. Excel consome o modelo do Power BI ("Analisar no Excel", não verificado 🧭).
- O modo DirectQuery só entra se surgir uma decisão com frescor menor que um dia.
- O conector do Power BI para Redshift existe e aceita Importação e DirectQuery, segundo a documentação da Microsoft. A necessidade de gateway no refresh agendado não foi verificada, porque a documentação não afirma se ele é obrigatório, e fica como premissa 🧭. Se o gateway for necessário, o custo e a operação do host dele entram nas medições. A capacidade compartilhada do Power BI Pro permite 8 refreshes por dia, com limite de 2 horas cada, e dois modelos com um refresh diário cada ficam bem abaixo disso.
- Licença do Power BI e do Excel é do cliente e está fora do teto da plataforma (premissa).

## Consequências

### Positivas

- Contrato e parcelas ficam no mesmo motor, e a atomicidade entre elas deixa de ser regra do projeto.
- Um motor e uma superfície de acesso por nível, sem compactação de Iceberg nem consulta paralela para o time operar.
- Dois marts por nível dão a separação do security design sem política por linha ou por atributo, que o security design descartou para o time pequeno.
- O Power BI em importação tira a carga de consulta dos usuários e a põe num refresh previsível.
- O custo continua dentro dos dois tetos.

### Negativas

- O custo parado deixa de ser zero: há um componente que cobra por hora de uso e por armazenamento, e a linha do motor sobe de R$ 495 (Athena) para R$ 812 no v1.
- Limite de capacidade conhecido: 100 colunas por tabela e 64 GB de memória na base do Redshift Serverless dimensionada na [linha do uso do Redshift](../design/infrastructure-design/componentes-e-custo.md#premissa-uso-redshift) do documento de infraestrutura, a verificar contra o esquema real de contratos e parcelas.
- O histórico e o merge ficam presos ao Redshift. A portabilidade depende de a camada bruta em Parquet estar íntegra e de o SQL do dbt ser reexecutável em outro dialeto.
- Dois marts duplicam o dado derivado e exigem o teste de soma para não divergirem.
- O refresh agendado do Power BI pode exigir um gateway com um host a operar, ainda não confirmado.

## Custo mensal

Preço do Redshift Serverless conferido na tabela oficial da AWS para São Paulo em 2026-10-11 (US$ 0,5976 por RPU-hora). O armazenamento gerenciado e o snapshot em São Paulo vêm da lista de preços da AWS lida por resumo, e são premissa 🧮.

| | v1 |
| --- | --- |
| Redshift Serverless (4 RPU, 60 h por mês, 100 GB da camada tratada em 12 meses 🧮) | **R$ 812** |
| Gateway do Power BI, se necessário | não calculado |

No v1 são ~0,27% do teto base e ~0,9% do conservador. Os tetos e os valores de uso (4 RPU, 60 horas e 100 GB) são os da data desta decisão, e os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma) e na [linha do uso do Redshift](../design/infrastructure-design/componentes-e-custo.md#premissa-uso-redshift) do documento de infraestrutura. As 60 horas são cerca de 2 horas por dia de batch e consulta, e as 120 horas do gatilho de custo são a sensibilidade. O total consolidado está no [documento de infraestrutura](../design/infrastructure-design/README.md).

## Mais informações

- Fontes lidas na avaliação desta revisão (sem link anexado nesta versão): anúncio da AWS de 2026-05-29 (capacidade base de 4 RPU em São Paulo, AWS What's New); documentação da AWS sobre semântica transacional e capacidade do Redshift Serverless; Service Consumption Table da Snowflake de 2026-10-12; documentação dos limites de refresh da capacidade compartilhada do Power BI.
- Gatilho de revisão desta ADR: qualquer um dos gatilhos acima.
- Pontos em aberto, a verificar na implementação:
  - **Isolamento padrão do Redshift Serverless:** ponto de teste do [LLD de consistência e mês fechado](../design/lld/consistencia-mes-fechado.md#ti-01-isolamento-redshift).
  - **Capacidade:** limite de 100 colunas e de 64 GB de memória, contra o esquema real.
  - **Preços:** RPU-hora, armazenamento gerenciado e snapshot em São Paulo, conferidos em São Paulo no [documento de infraestrutura](../design/infrastructure-design/componentes-e-custo.md#31-premissas-de-custo).
  - **Segredo de conexão (ADR 0008):** a passagem do segredo do warehouse para a role IAM, a confirmar.
  - **Power BI:** o conector existe, e o gateway segue em aberto, descrito acima.
  - **Snowflake:** metadados e telemetria em `sa-east-1` não confirmados. Só importa se o Snowflake for reaberto.
- Revisão de 2026-10-13 (issue #26): a versão anterior escolhia o Athena e deixava o warehouse como gatilho. Está no histórico do git.

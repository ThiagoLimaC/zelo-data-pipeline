# 0009. Transformar com dbt Core no Athena

## Status

Em vigor

## Data

2026-10-11

## Contexto e problema

A camada tratada guarda o histórico de contratos e de parcelas (SCD Type 2) e alimenta as tabelas que o negócio consome. A transformação é a parte do pipeline com a regra de negócio: rentabilidade por safra, produto e parceiro, junções temporais, conciliação. A pergunta é: com que ferramenta se escreve, se versiona e se testa essa transformação, de modo que o time a sustente e o mês fechado seja reproduzível?

## Forças da decisão

- Um mês fechado é sempre reproduzível (restrição 1, [contexto de negócio, seção 12](../intention/business-context.md)): a mesma versão do código, sobre a mesma entrada e a mesma data de processamento, dá o mesmo resultado ([engineering guidelines, regras 1 e 10](../design/engineering-guidelines.md#21-regras-gerais)).
- Operável por um engenheiro de dados mais o time atual (restrição 5). O time de dados faz BI e análise (seção 2), e SQL é a linguagem que ele já escreve.
- O histórico exige SCD Type 2 e junções temporais, porque a renegociação reescreve o contrato mantendo o ID e o status muda retroativamente ([ADR 0003](./0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md)).
- Um contrato e suas parcelas fecham juntos, e as invariantes entre elas são testadas em conjunto ([guidelines, seção 4.2](../design/engineering-guidelines.md#42-unidade-de-consistência)).
- A camada tratada é Iceberg no S3 ([ADR 0005](./0005-armazenar-em-s3-com-parquet-e-iceberg-so-na-camada-tratada.md)), o processamento é batch diário em SQL serverless ([ADR 0007](./0007-processar-em-batch-diario-com-sql-serverless.md)), e a execução é uma tarefa em contêiner ([ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)).
- O custo cabe no teto (restrição 4). A ferramenta de transformação não cobra licença, e o custo é a leitura do motor.

## Opções consideradas

- **Opção 1: dbt Core 1.x com o adaptador Athena, com a versão fixada.** O adaptador suporta modelos incrementais com a estratégia `merge` em tabelas Iceberg (exige o motor Athena 3 e `unique_key`) e a materialização de snapshots, com as estratégias de data e de checagem de colunas, e a invalidação de exclusões físicas. Os limites documentados: nomes de tabela, esquema e banco em minúsculas; snapshot não suporta remover coluna da origem; snapshots em Python não são suportados. A documentação não diz que o snapshot foi validado em tabela Iceberg, e essa combinação precisa de teste antes de ser contada como certa.
- **Opção 2: SQLMesh.** Projeto sob a Linux Foundation desde 2026-03-25. Não tem reprocessamento parcial em SCD Type 2, que é a tabela que mais muda no contexto.
- **Opção 3: SQL próprio, versionado no repositório e executado por código.** Controle total e nenhuma dependência de ferramenta. O time passa a manter o grafo de dependência, a ordem de execução, os testes e a documentação que o dbt já entrega.

O dbt Labs foi incorporada à Fivetran em 2026-06-01, e o dbt v2 (mecanismo Fusion) está em transição. A decisão fixa a versão 1.x do Core e trata a mudança como risco, abaixo.

## Decisão

Opção escolhida: "Opção 1", porque entrega o que a restrição 5 pede (SQL para um time de BI, grafo de dependência, testes e documentação prontos) sem licença, e o adaptador cobre `merge` e snapshots em Iceberg.

- **Versão:** dbt Core 1.x com versão fixada, num contêiner que a tarefa de transformação executa ([ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)). A fixação cumpre a regra 10 das guidelines.
- **SCD Type 2:** a camada tratada usa snapshots do dbt sobre os snapshots diários da camada bruta. A estratégia de checagem de colunas é a candidata para o status retroativo, porque ela não depende de uma data de atualização que a renegociação possa deixar de mover. Isso é intenção de projeto a validar no teste da combinação snapshot e Iceberg.
- **Unidade de consistência:** o contrato e as parcelas são construídos na mesma execução, e o registro de controle de publicação da ADR 0005 só é gravado depois dos testes de invariante entre as duas tabelas.
- **Troca barata:** o SQL e o grafo ficam no projeto dbt, e a regra de negócio não importa o adaptador. Mudar de motor (Redshift, Snowflake) é trocar de adaptador do dbt e rever o dialeto, e não reescrever o modelo (desempate pela facilidade de troca, depois do filtro de custo).
- **Contrato de dados:** os modelos publicados usam `contract: enforced` do dbt, e o formato do contrato é decidido na ADR de qualidade.

## Consequências

### Positivas

- O time escreve a regra em SQL, a ferramenta que o time de dados já domina.
- O grafo de dependência, os testes e a documentação saem do projeto dbt.
- A fixação de versão garante a mesma saída para a mesma entrada.
- Sem licença: o custo é só a leitura do motor.

### Negativas

- O `merge` do dbt-athena só existe em Iceberg e exige o motor Athena 3. Se o motor mudar, o adaptador muda.
- A combinação snapshot e Iceberg não está documentada como validada, e o teste dela é pré-requisito do SCD Type 2.
- A transição do dbt para a versão 2 e a incorporação da dbt Labs pela Fivetran trazem risco de licença e de caminho de atualização. A fixação da 1.x só adia o problema.
- O snapshot do dbt não suporta remover coluna da origem. A evolução de esquema da source precisa de procedimento próprio.
- Nomes em minúsculas, uma restrição do adaptador, afetam o glossário e as convenções de nome ([guidelines, regra 4](../design/engineering-guidelines.md#21-regras-gerais)).

## Custo mensal

Sem licença: o dbt Core é de código aberto. A computação da tarefa de transformação está na [ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md), e a leitura do Athena está na decisão de consulta. Esta decisão tem linha própria de R$ 0, no v1, contra os tetos de ~R$ 301 mil e ~R$ 95 mil.

## Mais informações

- Fontes: [dbt, configurações do Athena](https://docs.getdbt.com/reference/resource-configs/athena-configs) e, para SQLMesh e para a transição do dbt, a pesquisa desta avaliação.
- Gatilhos de revisão: o teste de snapshot em Iceberg falhar (o SCD Type 2 passa a ser modelo incremental próprio); a licença ou o caminho de atualização do dbt mudar de forma que a fixação da 1.x deixe de ser sustentável; ou o motor de consulta mudar.

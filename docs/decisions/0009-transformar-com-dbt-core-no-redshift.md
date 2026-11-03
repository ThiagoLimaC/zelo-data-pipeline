---
Status: Em vigor
Versão: 1.4
Atualizado em: 2026-10-29
---

# 0009. Transformar com dbt Core no Redshift

## Contexto e problema

A camada tratada guarda o histórico de contratos e de parcelas (SCD Type 2) e alimenta as tabelas que o negócio consome. A transformação é a parte do pipeline com a regra de negócio: rentabilidade por safra, produto e parceiro, junções temporais, conciliação. A pergunta é: com que ferramenta se escreve, se versiona e se testa essa transformação, de modo que o time a sustente e o mês fechado seja reproduzível?

## Forças da decisão

- Um mês fechado é sempre reproduzível ([restrição 1](../intention/business-context.md#restricao-mes-fechado-reproduzivel), [contexto de negócio, seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis)): a mesma versão do código, sobre a mesma entrada e a mesma data de processamento, dá o mesmo resultado ([engineering guidelines, regras 1](../design/engineering-guidelines.md#regra-determinismo-idempotencia) e [10](../design/engineering-guidelines.md#regra-dependencias-versao-fixada)).
- Operável por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)). O time de dados faz BI e análise ([seção 2](../intention/business-context.md#2-empresa-fictícia)), e SQL é a linguagem que ele já escreve.
- O histórico exige SCD Type 2 e junções temporais, porque a renegociação reescreve o contrato mantendo o ID e o status muda retroativamente ([ADR 0003](./0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md)).
- Um contrato e suas parcelas fecham juntos, e as invariantes entre elas são testadas em conjunto ([guidelines, seção 4.2](../design/engineering-guidelines.md#unidade-de-consistencia)).
- A camada tratada é tabela nativa do Redshift Serverless ([ADR 0005](./0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) e [ADR 0010](./0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md)), o processamento é batch diário em SQL serverless ([ADR 0007](./0007-processar-em-batch-diario-com-sql-serverless.md)), e a execução é uma tarefa em contêiner ([ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)).
- O custo cabe no teto ([restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto)). A ferramenta de transformação não cobra licença, e o custo é a computação do motor.

## Opções consideradas

- **Opção 1: dbt Core 1.x com o adaptador `dbt-redshift`, com a versão fixada.** O dbt entrega o grafo de dependência, os testes, a documentação e a materialização de modelos em tabela nativa, onde o SCD Type 2 é um modelo derivado ([LLD](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#scd2-derivado)). O adaptador é da dbt Labs. A documentação do dbt registra que o histórico do snapshot vive só na tabela do snapshot e não se reconstrói a partir da fonte, que `check_cols` é suportado no snapshot, que `contract: enforced` vale só para modelos (com `not_null` aplicada) e que o `autocommit` é o padrão desde o dbt-redshift 1.5.
- **Opção 2: SQLMesh.** Projeto sob a Linux Foundation desde 2026-03-25. Não tem reprocessamento parcial em SCD Type 2, que é a tabela que mais muda no contexto.
- **Opção 3: SQL próprio, versionado no repositório e executado por código.** Controle total e nenhuma dependência de ferramenta. O time passa a manter o grafo de dependência, a ordem de execução, os testes e a documentação que o dbt já entrega.

O dbt Labs foi incorporada à Fivetran em 2026-06-01, e o dbt v2 (mecanismo Fusion) é a geração atual: os adaptadores v1 só recebem correção, e o dbt Core 1.11 só recebe correção crítica até 2026-12-18, enquanto o 1.12 é ativo até 2027-07-15. A decisão fixa a versão 1.x do Core e trata a mudança como risco, abaixo.

## Decisão

Opção escolhida: "Opção 1", porque entrega o que a [restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro) pede (SQL para um time de BI, grafo de dependência, testes e documentação prontos) sem licença, com o adaptador do motor escolhido.

- **Versão:** dbt Core 1.12 com versão fixada, num contêiner que a tarefa de transformação executa ([ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)). A fixação cumpre a [regra 10 das guidelines](../design/engineering-guidelines.md#regra-dependencias-versao-fixada).
- **SCD Type 2:** o histórico de contratos e parcelas é um modelo do dbt, em tabela nativa, derivado dos snapshots diários da camada bruta, que fecha os intervalos pela diferença entre dias. A tabela é descartável e se reconstrói da bruta com o mesmo resultado, porque o snapshot do dbt guarda o histórico só na própria tabela e isso conflita com a reconstrução de um mês fechado. As colunas que abrem versão, o `processamento_origem` e a junção temporal estão no [LLD](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#modelo-temporal). O teste do snapshot do dbt com `check_cols` em tabela nativa continua, como comparação e plano de volta à opção descartada ([roteiro no LLD](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#roteiro-check-cols)).
- **Unidade de consistência:** o contrato e as parcelas são construídos na mesma execução e fecham juntos por transação do motor 🧭. O dbt não abre uma transação que cubra dois modelos, e o `TRUNCATE` faz commit. O leitor externo passa por um ponto único, a versão publicada no registro de versões, o que vale com qualquer mecanismo de escrita. O mecanismo de gravação do par é **provisório**, com esta ordem de tentativa: procedimento armazenado, depois macro com `BEGIN` e `COMMIT` via `run-operation`, depois post-hook do modelo do contrato gravando as parcelas. A troca de esquema com `RENAME` foi descartada, e a escolha final é do teste no Redshift real ([LLD](../design/lld/consistencia-mes-fechado.md#gravacao-atomica)). Os testes de invariante entre as duas tabelas rodam sobre o par gravado.
- **Troca barata:** o SQL e o grafo ficam no projeto dbt, e a regra de negócio não importa o adaptador. Mudar de motor é trocar de adaptador do dbt e rever o dialeto, e não reescrever o modelo.
- **Contrato de dados:** os modelos publicados usam `contract: enforced` do dbt, e o formato do contrato é decidido na ADR de qualidade ([ADR 0012](./0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md)).

## Consequências

### Positivas

- O time escreve a regra em SQL, a ferramenta que o time de dados já domina.
- O grafo de dependência, os testes e a documentação saem do projeto dbt.
- A fixação de versão garante a mesma saída para a mesma entrada.
- Sem licença: o custo é só a computação do motor.

### Negativas

- O modelo derivado lê a camada bruta por tabela externa a cada derivação, e o custo e a viabilidade dessa leitura ainda não foram medidos. A releitura precisa ser incremental por partição ([LLD](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#pontos-em-aberto)).
- O time mantém a lógica de fechar intervalos que o snapshot do dbt entregaria pronta, e o teste de `check_cols` em tabela nativa ainda está por rodar.
- A atomicidade entre contrato e parcelas depende de um padrão de transação no dbt que as fontes lidas não descrevem, e o mecanismo só se confirma no teste em ambiente real. Até lá, o ponto único de leitura protege o leitor ([LLD](../design/lld/consistencia-mes-fechado.md#ponto-unico-de-leitura)).
- A transição do dbt para a versão 2, o adaptador v1 só com correção e a incorporação da dbt Labs pela Fivetran trazem risco de licença e de caminho de atualização. A fixação da 1.x só adia o problema.
- O dbt Core 1.12 é ativo só até 2027-07-15, e a atualização de versão é tarefa recorrente.
- Se o motor mudar, o adaptador muda e o dialeto precisa de revisão.

## Custo mensal

Sem licença: o dbt Core é de código aberto. A computação da tarefa de transformação está na [ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md), e a computação do SQL está no motor, na [ADR 0010](./0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md). Esta decisão tem linha própria de R$ 0, no v1, contra os tetos de ~R$ 301 mil e ~R$ 95 mil (valores da data desta decisão; os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma)).

## Mais informações

- Fontes: documentação do dbt sobre snapshots, sobre as versões do dbt Core e sobre o `dbt-redshift` (sem link anexado nesta versão) e, para SQLMesh e para a transição do dbt, a pesquisa da avaliação original.
- Gatilhos de revisão: o modelo derivado não reconstruir a camada bruta com o mesmo resultado no teste do LLD (o SCD Type 2 volta ao snapshot do dbt); a licença ou o caminho de atualização do dbt mudar de forma que a fixação da 1.x deixe de ser sustentável; ou o motor de consulta mudar.
- Revisão de 2026-10-13 (issue #26): a versão anterior usava o adaptador do Athena, com `merge` e snapshot sobre Iceberg. Está no histórico do git.
- Revisão de 2026-10-23 (escrita do LLD de dados): o SCD Type 2 deixa de ser o snapshot do dbt e passa a ser um modelo derivado dos snapshots diários da bruta. Está no histórico do git.

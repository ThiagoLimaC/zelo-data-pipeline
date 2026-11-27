---
Status: Em vigor
Versão: 1.6
Atualizado em: 2026-11-25
---

# 0009. Transformar com dbt Core

## Contexto e problema

A camada tratada guarda o histórico de contratos e de parcelas (SCD Type 2) e alimenta as tabelas que o negócio consome. A transformação é a parte do pipeline com a regra de negócio: rentabilidade por safra, produto e parceiro, junções temporais, conciliação. A pergunta é: com que ferramenta se escreve, se versiona e se testa essa transformação, de modo que o time a sustente e o mês fechado seja reproduzível?

## Forças da decisão

- Um mês fechado é sempre reproduzível ([restrição 1](../intention/business-context.md#restricao-mes-fechado-reproduzivel), [contexto de negócio, seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis)): a mesma versão do código, sobre a mesma entrada e a mesma data de processamento, dá o mesmo resultado ([engineering guidelines, regras 1](../design/engineering-guidelines.md#regra-determinismo-idempotencia) e [10](../design/engineering-guidelines.md#regra-dependencias-versao-fixada)).
- Operável por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)). O time de dados faz BI e análise ([seção 2](../intention/business-context.md#2-empresa-fictícia)), e SQL é a linguagem que ele já escreve.
- O histórico exige SCD Type 2 e junções temporais, porque a renegociação reescreve o contrato mantendo o ID e o status muda retroativamente ([ADR 0003](./0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md)).
- Um contrato e suas parcelas fecham juntos, e as invariantes entre elas são testadas em conjunto ([guidelines, seção 4.2](../design/engineering-guidelines.md#unidade-de-consistencia)).
- A camada tratada é tabela nativa do Snowflake ([ADR 0005](./0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) e [ADR 0017](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md)), o processamento é batch diário em SQL serverless ([ADR 0007](./0007-processar-em-batch-diario-com-sql-serverless.md)), e a execução é uma tarefa em contêiner ([ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)).
- O custo cabe no teto ([restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto)). A ferramenta de transformação não cobra licença, e o custo é a computação do motor.

## Opções consideradas

- **Opção 1: dbt Core 1.x com o adaptador `dbt-snowflake`, com a versão fixada.** O dbt entrega o grafo de dependência, os testes, a documentação e a materialização de modelos em tabela nativa, onde o SCD Type 2 é um modelo derivado ([LLD](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#scd2-derivado)). O adaptador é da dbt Labs. A documentação do dbt registra que o histórico do snapshot vive só na tabela do snapshot e não se reconstrói a partir da fonte, que `check_cols` é suportado no snapshot, que `contract: enforced` vale só para modelos (com `not_null` aplicada) e que a estratégia incremental `delete+insert` exige `unique_key` para substituir linhas.
- **Opção 2: SQLMesh.** Projeto sob a Linux Foundation desde 2026-03-25. Não tem reprocessamento parcial em SCD Type 2, que é a tabela que mais muda no contexto.
- **Opção 3: SQL próprio, versionado no repositório e executado por código.** Controle total e nenhuma dependência de ferramenta. O time passa a manter o grafo de dependência, a ordem de execução, os testes e a documentação que o dbt já entrega.

O dbt Labs foi incorporada à Fivetran em 2026-06-01, e o dbt v2 (mecanismo Fusion) é a geração atual: os adaptadores v1 só recebem correção, e o dbt Core 1.11 só recebe correção crítica até 2026-12-18, enquanto o 1.12 é ativo até 2027-07-15. A decisão fixa a versão 1.x do Core e trata a mudança como risco, abaixo.

## Decisão

Opção escolhida: "Opção 1", porque entrega o que a [restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro) pede (SQL para um time de BI, grafo de dependência, testes e documentação prontos) sem licença, com o adaptador do motor escolhido.

- **Versão:** dbt Core 1.12 com versão fixada, num contêiner que a tarefa de transformação executa ([ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)). A fixação cumpre a [regra 10 das guidelines](../design/engineering-guidelines.md#regra-dependencias-versao-fixada).
- **SCD Type 2:** o histórico de contratos e parcelas é um modelo do dbt, em tabela nativa, derivado dos snapshots diários da camada bruta, que fecha os intervalos pela diferença entre dias. A tabela é descartável e se reconstrói da bruta com o mesmo resultado, porque o snapshot do dbt guarda o histórico só na própria tabela e isso conflita com a reconstrução de um mês fechado. As colunas que abrem versão, o `processamento_origem` e a junção temporal estão no [LLD](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#modelo-temporal). O teste do snapshot do dbt com `check_cols` em tabela nativa continua, como comparação e plano de volta à opção descartada ([roteiro no LLD](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#roteiro-check-cols)).
- **Sobrescrita por partição:** os modelos incrementais usam a estratégia `delete+insert` por `unique_key`, que é obrigatória. Sem ela a estratégia só insere e duplica as linhas na reexecução, o que fere a [regra 1](../design/engineering-guidelines.md#regra-determinismo-idempotencia). Ficam descartadas `merge` (não apaga a linha que sumiu e falha com chave não única), `insert_overwrite` (trunca a tabela inteira) e `microbatch` (a documentação e o código lidos não mostram o embrulho em transação, e o pedido de correção está aberto em [dbt-adapters#1931](https://github.com/dbt-labs/dbt-adapters/pull/1931)). Pelo código do adaptador, o `delete+insert` vai entre `begin;` e `commit;` quando o banco não é catalog-linked, e o projeto usa tabela nativa. O caminho é o do [LLD, seção 3](../design/lld/consistencia-mes-fechado.md#reexecucao-e-backfill).
- **Unidade de consistência:** o contrato e as parcelas são construídos na mesma execução e fecham juntos por transação do motor 🧭. O dbt não abre uma transação que cubra dois modelos, e o adaptador roda cada modelo em autocommit. O leitor externo passa por um ponto único, a versão publicada no registro de versões, o que vale com qualquer mecanismo de escrita. O mecanismo de gravação do par é **provisório**, com esta ordem de tentativa: um procedimento armazenado que abre a transação, grava os dois modelos e faz `COMMIT`, com `ROLLBACK` na exceção, e, se ele falhar no teste, uma macro com script único `begin;` … `commit;` (o adaptador já usa esse padrão em volta de um DML). Ficam descartados o `SWAP` de esquema, porque nenhuma documentação lida descreve o efeito dele sobre o leitor, e o post-hook, porque o dbt não tem transação própria no Snowflake e o hook roda em autocommit. A escolha final é do teste no Snowflake real ([LLD](../design/lld/consistencia-mes-fechado.md#gravacao-atomica), [`ti-34`](../design/lld/consistencia-mes-fechado.md#ti-34-gravacao-atomica-do-par)). Os testes de invariante entre as duas tabelas rodam sobre o par gravado.
- **Autenticação:** o dbt entra no Snowflake como um usuário de serviço próprio, com par de chaves (chave privada PKCS#8), porque a documentação do dbt avisa que a autenticação só por senha está sendo descontinuada. O Soda e o Great Expectations da [ADR 0012](./0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) reaproveitam o desenho, cada um com o seu usuário de serviço. A passagem do segredo está no [`ti-36`](#ti-36-segredo-do-par-de-chaves).
- **Troca barata:** o SQL e o grafo ficam no projeto dbt, e a regra de negócio não importa o adaptador. Mudar de motor é trocar de adaptador do dbt e rever o dialeto, e não reescrever o modelo.
- **Contrato de dados:** os modelos publicados usam `contract: enforced` do dbt, e o formato do contrato é decidido na ADR de qualidade ([ADR 0012](./0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md)). O contrato do `stg` e do `int` sai do ODCS da borda. O do mart sintético do fluxo de teste fica em ODCS próprio, fora do da borda, para o Terraform, o Soda e o Pandera não o tratarem como tabela de borda. Esse mart agrega por mês de origem e status e não é o N0 do LLD, que sai do N1.
- **Um esquema por camada:** a macro `generate_schema_name` dá a cada modelo o esquema da camada dele (`TRATADA` para o `stg`, `INT` e um esquema por nível de mart), sem prefixo do alvo, porque o Terraform cria esses esquemas e o papel do dbt só escreve neles ([nomes dos esquemas](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#nomes-dos-esquemas)).
- **Registro rejeitado fora do `int`:** a carga incremental publica os registros bons ([guidelines, seção 2.3](../design/engineering-guidelines.md#limite-rejeitados-e-fechamento-mensal)), e a bruta guarda também os rejeitados. O `int` tira o registro que a quarentena rejeitou por um anti-join (`NOT EXISTS`) sobre as visões de chave dela, sem o HMAC. Isso fixa uma ordem: o Soda roda antes do dbt, porque sem a quarentena atualizada o dbt publica o dado ruim sem erro ([LLD, reexecução](../design/lld/consistencia-mes-fechado.md#reexecucao-e-backfill)).

## Consequências

### Positivas

- O time escreve a regra em SQL, a ferramenta que o time de dados já domina.
- O grafo de dependência, os testes e a documentação saem do projeto dbt.
- A fixação de versão garante a mesma saída para a mesma entrada.
- Sem licença: o custo é só a computação do motor.

### Negativas

- O modelo derivado lê a camada bruta por tabela externa a cada derivação, e o custo e a viabilidade dessa leitura ainda não foram medidos. A releitura precisa ser incremental por partição ([ADR 0005, `ti-32`](./0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#ti-32-leitura-da-bruta) e [LLD](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#pontos-em-aberto)).
- O `delete+insert` por data não apaga a partição que esvazia: o `delete` só alcança as chaves presentes no resultado novo, então uma reexecução cujo resultado vem vazio deixa as linhas antigas. O gerador sintético não produz esse caso, e o tratamento ainda não foi decidido 🧭.
- O anti-join do `int` com a quarentena depende da ordem Soda antes do dbt, que a orquestração precisa garantir. Contrato sem parcela publicada e parcela sem contrato publicado saem do `int` sem registro, e um teste do dbt só avisa a contagem.
- O time mantém a lógica de fechar intervalos que o snapshot do dbt entregaria pronta, e o teste de `check_cols` em tabela nativa ainda está por rodar.
- A atomicidade entre contrato e parcelas depende de um procedimento armazenado cujo comportamento dentro de transação (direitos do dono ou de quem chama, e DDL dentro do bloco) as fontes lidas não descrevem. O mecanismo só se confirma no teste em ambiente real. Até lá, o ponto único de leitura protege o leitor ([LLD](../design/lld/consistencia-mes-fechado.md#ponto-unico-de-leitura)).
- A transição do dbt para a versão 2, o adaptador v1 só com correção e a incorporação da dbt Labs pela Fivetran trazem risco de licença e de caminho de atualização. A fixação da 1.x só adia o problema.
- O dbt Core 1.12 é ativo só até 2027-07-15, e a atualização de versão é tarefa recorrente.
- Se o motor mudar, o adaptador muda e o dialeto precisa de revisão.
- O dialeto do Snowflake difere do que o time usaria em outro motor, e os pontos abaixo ainda não foram conferidos no texto das documentações.

## Custo mensal

Sem licença: o dbt Core é de código aberto. A computação da tarefa de transformação está na [ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md), e a computação do SQL está no motor, nos 60 créditos por mês da [ADR 0017](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#custo-mensal), sem linha nova. Esta decisão tem linha própria de R$ 0, no v1, contra os tetos de ~R$ 301 mil e ~R$ 95 mil (valores da data desta decisão; os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma)).

## Mais informações

- Fontes: documentação do dbt sobre snapshots, sobre as versões do dbt Core, sobre as [configurações do Snowflake](https://docs.getdbt.com/reference/resource-configs/snowflake-configs) e sobre as [estratégias incrementais](https://docs.getdbt.com/docs/build/incremental-strategy) (lidas); documentação do Snowflake sobre [transações](https://docs.snowflake.com/en/sql-reference/transactions) e sobre o [uso de procedimentos armazenados](https://docs.snowflake.com/en/developer-guide/stored-procedure/stored-procedures-usage) (lidas); o código `connections.py` do `dbt-snowflake` (lido); as issues [dbt-adapters#388](https://github.com/dbt-labs/dbt-adapters/issues/388) e o PR [dbt-adapters#887](https://github.com/dbt-labs/dbt-adapters/pull/887) (relatos, não documentação oficial). O embrulho `begin;` … `commit;` do `delete+insert` vem do código do dbt-adapters, devolvido por um modelo menor, sem garantia byte a byte. Para SQLMesh e para a transição do dbt, vale a pesquisa da avaliação original.
- Pontos em aberto, a verificar na implementação:
  - <a name="ti-36-segredo-do-par-de-chaves"></a>**Segredo do par de chaves (`ti-36`) 🧭:** definir onde guardar a chave privada e a passphrase, a rotação do par e a entrega ao contêiner, pelo canal do Secrets Manager já decidido na [ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md). O par soma pelo menos 1 segredo (R$ 2,20) à tabela de 10 segredos (R$ 22) dessa ADR.
  - **Dialeto do Snowflake 🧭:** conferir no texto cru das documentações (a) o fuso da sessão, cujo padrão é `America/Los_Angeles`; (b) o `LAST_VALUE` sem frame, que olha a partição inteira; (c) o `TIMESTAMP`, que é NTZ, contra o `CURRENT_TIMESTAMP`, que é LTZ; (d) o identificador sem aspas, que vira maiúsculo; (e) o `REAL`, que vira dupla precisão; (f) o `VARCHAR`, que passa de bytes a caracteres. O [LLD de consistência](../design/lld/consistencia-mes-fechado.md#ti-34-gravacao-atomica-do-par) e o teste 6 dependem de (a) e (c).
- Gatilhos de revisão: o modelo derivado não reconstruir a camada bruta com o mesmo resultado no teste do LLD (o SCD Type 2 volta ao snapshot do dbt); a licença ou o caminho de atualização do dbt mudar de forma que a fixação da 1.x deixe de ser sustentável; ou o motor de consulta mudar.
- Revisão de 2026-10-23 (escrita do LLD de dados): o SCD Type 2 deixa de ser o snapshot do dbt e passa a ser um modelo derivado dos snapshots diários da bruta. Está no histórico do git.
- Revisão de 2026-11-12 (migração para o Snowflake): o adaptador passa de `dbt-redshift` a `dbt-snowflake`, o mecanismo do par e a sobrescrita por partição seguem o Snowflake, e entra a autenticação por par de chaves. O arquivo foi renomeado para tirar o motor do nome. Está no histórico do git.
- Revisão de 2026-11-25 (dbt do fluxo sintético): entram o esquema por camada (`generate_schema_name`), o contrato do mart sintético em ODCS próprio, o anti-join do `int` com a quarentena e a ordem Soda antes do dbt, e o limite do `delete+insert` com a partição que esvazia. Está no histórico do git.

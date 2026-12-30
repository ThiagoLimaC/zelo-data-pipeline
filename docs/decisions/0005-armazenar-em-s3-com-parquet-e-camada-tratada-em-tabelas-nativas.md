---
Status: Em vigor
Versão: 2.2
Atualizado em: 2026-12-29
---

# 0005. Armazenar em S3 com Parquet e a camada tratada em tabelas nativas do Snowflake

## Contexto e problema

O pipeline precisa guardar o dado que chega das sources, o dado tratado com histórico e o mês fechado, e o time só pode sustentar poucos componentes. A pergunta é: onde e em que formato cada camada fica, de modo que o mês fechado seja reproduzível, o histórico de contrato e parcela seja consultável e o custo e a operação caibam no time?

O volume dimensiona a decisão: ~269 GB brutos em 12 meses no v1 (P28, [contexto de negócio, seção 10](../intention/business-context.md#trajetoria-crescimento)), dos quais os snapshots diários de contratos, parcelas e pagamentos são cerca de 98%.

## Forças da decisão

- Um mês fechado é sempre reproduzível ([restrição 1](../intention/business-context.md#restricao-mes-fechado-reproduzivel), [contexto, seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis)): a camada que alimenta o fechamento não pode ser reescrita nem perder versões.
- O custo cabe no teto ([restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto)): armazenamento de objeto é a linha mais barata do pipeline, e o volume é de dezenas de GB, não de TB.
- Operável por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)): cada formato de tabela com manutenção própria é uma tarefa a mais.
- Renegociação reescreve o contrato mantendo o ID, e o status muda retroativamente. Esses são os fatos que exigem histórico do tipo SCD Type 2 ([ADR 0003](./0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md), tabela de padrões).
- Dado e processamento ficam no Brasil por padrão ([ADR 0004](./0004-manter-dado-e-processamento-no-brasil-por-padrao.md)).
- Um contrato e suas parcelas precisam fechar juntos: é a unidade de consistência por entidade ([engineering guidelines, seção 4.2](../design/engineering-guidelines.md#unidade-de-consistencia)), e a garantia entre as duas tabelas é transação.
- O motor de consulta é o Snowflake ([ADR 0017](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md)). A camada bruta é a única cópia do dado de origem e fica no bucket com versionamento e Object Lock ([ADR 0011](./0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) e [ADR 0014](./0014-receber-arquivos-das-sources-5-7-8-em-bucket-de-pouso-com-expiracao.md)).

## Opções consideradas

- **Opção 1: Parquet puro em todas as camadas, com tabelas registradas no catálogo.** O formato mais simples e portável. O SCD Type 2 e a correção de registro viram reescrita de partição feita por código nosso, e uma partição reescrita perde a garantia de leitura consistente.
- **Opção 2: Iceberg em todas as camadas.** Dá transação por tabela, evolução de esquema e viagem no tempo em qualquer camada. A camada bruta e o mês fechado deixam de ser arquivos imutáveis e passam a depender de manutenção do formato (expiração de snapshots, compactação), que pode apagar o que o mês fechado precisa guardar. Não dá transação entre tabelas. O uso do Iceberg com catálogo do Snowflake não foi pesquisado 🧭, e a escolha de tabela nativa abaixo dispensa a comparação.
- **Opção 3: Parquet puro na camada bruta e no mês fechado, Iceberg só na camada tratada.** A camada bruta e o mês fechado são arquivos imutáveis, e o Iceberg fica onde a mudança acontece. É a decisão anterior desta ADR. O commit do Iceberg é por tabela, então contrato e parcelas dependem de um registro de controle de publicação, e o projeto opera dois formatos e a compactação do Iceberg.
- **Opção 4: Parquet puro na camada bruta e no mês fechado, camada tratada e marts em tabelas nativas do warehouse.** A camada bruta e o mês fechado são arquivos imutáveis, e a camada tratada fica no motor, com transação entre tabelas. O valor do Iceberg era o formato aberto entre motores, e com um motor só ele deixa de ser necessário.

O Delta Lake e o Hudi não foram comparados: o motor escolhido na [ADR 0017](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md) é um warehouse com tabela nativa, e a comparação reabre se o motor mudar.

## Decisão

Opção escolhida: "Opção 4", porque a [restrição 1](../intention/business-context.md#restricao-mes-fechado-reproduzivel) pede arquivo imutável nas camadas que alimentam o fechamento, e o fato de contrato e parcelas fecharem juntos pede transação entre tabelas, que a tabela nativa do motor dá e o Iceberg não dá. É também a opção de menor operação: some o registro de controle e a compactação do Iceberg.

- **Camada bruta:** Parquet no S3, já mascarada (o payload só existe em memória até o mascaramento, [security design, seção 2](../design/security-design/README.md#2-princípios)), particionada pela data de processamento e nunca reescrita, guardada por pelo menos 5 anos (piso de guarda da trilha, [security design, linha da camada bruta](../design/security-design/retencao-e-exclusao.md#retencao-camada-bruta) e [seção 5.5](../design/security-design/retencao-e-exclusao.md#55-donos-dos-prazos-copiados)).
- **Camada tratada:** tabelas nativas do Snowflake, com SCD Type 2 para contratos e parcelas, derivado dos snapshots diários da camada bruta por um modelo do dbt ([ADR 0009](./0009-transformar-com-dbt-core.md) e [LLD](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#scd2-derivado)).
- **Leitura da bruta pelo motor:** o dbt e o Soda Core leem o Parquet por tabela externa do Snowflake direto sobre o S3, sem catálogo e sem copiar a camada bruta para dentro do Snowflake 🧭. A escolha mantém uma só cópia da bruta, imutável no S3. Três passos a fixam:
  - **Criação:** a definição (DDL) da tabela externa fica no repositório e se cria uma vez. O dbt a lê como `source()` comum 🧭.
  - **Partições:** depois da carga de cada data, uma task do DAG roda `ALTER EXTERNAL TABLE ... REFRESH` sobre o subcaminho da data de processamento. O registro vira passo explícito antes do dbt, e reexecutar uma data repete o mesmo passo ([regra 1 das guidelines](../design/engineering-guidelines.md#regra-determinismo-idempotencia)).
  - **Plano de volta:** se o teste do [ponto em aberto de leitura da bruta](#ti-32-leitura-da-bruta) falhar, a camada bruta é copiada com `COPY INTO` para tabela nativa do Snowflake, ao custo de uma segunda cópia da bruta.
  - **Acesso ao S3:** o Snowflake alcança a bruta e os rejeitados por um stage externo com a chave de acesso de um usuário IAM de leitura, restrita às pastas `dlt/` e `source1/` em lista fixa, e não por integração de storage ([ADR 0020](./0020-acessar-o-s3-do-snowflake-por-chave-de-acesso.md#pastas-de-leitura)).
- **Mês fechado:** Parquet imutável e versionado. O mecanismo de imutabilidade e de versão é objeto de decisão própria ([ADR 0011](./0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)).
- **Exclusão LGPD:** a eliminação de um titular remove a linha da tabela de mapeamento e não reescreve arquivo bruto nem mês fechado ([security design, seção 6.3](../design/security-design/retencao-e-exclusao.md#63-mês-fechado)).
- **Unidade de consistência por entidade:** contrato e parcelas fecham juntos. O motor dá a transação entre tabelas, e o pipeline não a usa para o par: a ordem do dbt e um teste em `error` barram o par incompleto antes dos marts, e cada modelo grava na própria transação. O teste de invariante entre as tabelas roda sobre o par gravado ([guidelines, seção 4.2](../design/engineering-guidelines.md#unidade-de-consistencia)). A escolha está no [LLD de consistência e mês fechado](../design/lld/consistencia-mes-fechado.md#ti-34-gravacao-atomica-do-par).

## Consequências

### Positivas

- A camada que sustenta a reprodutibilidade (bruta e mês fechado) é arquivo simples, fora do alcance de qualquer manutenção de formato.
- O histórico e o merge ficam numa tabela com transação, sem código próprio de reescrita de partição.
- O motor passa a oferecer a atomicidade entre contrato e parcelas. O pipeline não a usa hoje, e a proteção do par é regra do projeto ([LLD](../design/lld/consistencia-mes-fechado.md#gravacao-atomica)).
- O armazenamento bruto é a linha mais barata da plataforma.

### Negativas

- Dois locais para operar e testar, com fronteira entre eles: arquivo no S3 e tabela no Snowflake.
- A camada tratada fica presa ao formato do Snowflake. A portabilidade depende da camada bruta em Parquet e do SQL do dbt.
- O armazenamento da camada tratada em 5 anos no Snowflake não foi dimensionado.
- A tabela externa não tem a transação do motor nem suporte documentado a bucket versionado, e a camada bruta é guardada com versionamento. O custo do refresh e da leitura por volume não foi conferido em São Paulo. Os dois entram no [ponto em aberto de leitura da bruta](#ti-32-leitura-da-bruta) 🧭.

## Custo mensal

Preço conferido na tabela oficial da AWS para São Paulo: S3 Standard US$ 0,0405 por GB por mês (primeiros 50 TB), PUT US$ 0,000007 por requisição e GET US$ 0,00000056 por requisição. Câmbio de R$ 5,50 (valor da data desta decisão; o vigente está na [linha do câmbio](../design/infrastructure-design/componentes-e-custo.md#premissa-cambio) do documento de infraestrutura).

| | Premissa de volume 🧮 | v1 |
| --- | --- | --- |
| Armazenamento da camada bruta | 5 anos (piso de guarda da trilha), 1.345 GB | **R$ 300** |

O v1 usa ~0,1% do teto base (~R$ 301 mil) e ~0,3% do conservador (~R$ 95 mil). Os tetos são os da data desta decisão, e os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma). O armazenamento da camada tratada no Snowflake (100 GB em 12 meses) está na linha do motor, na [ADR 0017](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md). As requisições ficam fora da linha por serem desprezíveis na premissa, e a medição as confirma. O custo do refresh e da leitura da tabela externa não foi calculado e vai para a medição ([ponto em aberto de leitura da bruta](#ti-32-leitura-da-bruta)).

## Mais informações

- Fontes: documentação do Snowflake sobre [tabelas externas](https://docs.snowflake.com/en/user-guide/tables-external-intro), [tabelas externas no S3](https://docs.snowflake.com/en/user-guide/tables-external-s3) e [`CREATE EXTERNAL TABLE`](https://docs.snowflake.com/en/sql-reference/sql/create-external-table) (lidas em texto bruto; a página de introdução diz que tabela externa não suporta versionamento de armazenamento, como o versionamento do S3). Documentação do dbt sobre snapshots. A decisão anterior usava [dbt-athena, configurações](https://docs.getdbt.com/reference/resource-configs/athena-configs) e [AWS, conflitos de escrita no Iceberg com o Glue](https://aws.amazon.com/blogs/big-data/manage-concurrent-write-conflicts-in-apache-iceberg-on-the-aws-glue-data-catalog) (concorrência otimista por tabela).
- Alternativas registradas para a tabela externa, não adotadas: o pacote `dbt-external-tables` (README lido direto), que cria e atualiza a tabela pelo dbt e acrescenta uma dependência; o `AUTO_REFRESH` por notificação SQS, que o Snowflake cobra como Snowpipe e limita a 100 notificações por bucket, e cujo registro assíncrono não garante a ordem antes do dbt 🧭; e a partição `USER_SPECIFIED` com `ADD PARTITION`, que fixa o modo na criação. O Parquet Direct, em preview na nota de 2026-10-16, fica fora por não ser estável.
- Gatilhos de revisão: os da [ADR 0017](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md), e o teste do ponto em aberto de leitura da bruta, se ele falhar.
- Pontos em aberto, a verificar na implementação:
  - <a name="ti-32-leitura-da-bruta"></a>**Leitura da bruta por tabela externa:** testar no ambiente real (a) o comportamento da tabela externa sobre bucket com versionamento, que a documentação não descreve 🧭; (b) o custo e o tempo do `REFRESH` por data de processamento e da leitura por volume em São Paulo; (c) a poda de partição pelo subcaminho da data; (d) a leitura da tabela externa pelo dbt como `source()` comum 🧭, já que a página de sources do dbt não menciona tabela externa. Substitui o `ti-06` do [LLD de camadas e modelo temporal](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#ti-06-reler-bruta-tabela-externa). Verificado em 2026-11-25: a tabela externa lê os Parquet da bruta pelo stage com chave de acesso (o Soda leu 30 contratos e 90 parcelas), e o `dbt build` do fluxo sintético passou (21 passes e 1 aviso). Em aberto, com gatilho na etapa 1: (a) se a tabela externa lê só a versão atual quando o arquivo é regravado, porque a reexecução da partição não foi exercitada; (b) o custo e o tempo do `REFRESH` e da leitura por volume, que não foram medidos; (c) a poda de partição pelo subcaminho da data; (d) a leitura pelo dbt como `source()` comum, que não foi conferida isoladamente.
  - **Backup:** a política de backup da camada tratada é a do [documento de infraestrutura](../design/infrastructure-design/ambientes-operacao-e-recuperacao.md#protecao-do-que-nao-se-refaz). Como Time Travel e fail-safe do Snowflake protegem a tabela nativa, o que eles cobrem e por quanto tempo não foi pesquisado nesta revisão 🧭. A reexecução sobre a camada bruta segue como recuperação.
  - **Armazenamento da tratada em 5 anos:** não dimensionado. A 100 GB em 12 meses, a tratada em 5 anos seria ~511 GB.
- Revisão de 2026-12-29 (versão 2.2): o par contrato e parcelas passa a ser protegido pela ordem do dbt e por teste, sem transação sobre os dois modelos. A decisão de armazenamento não mudou.
- Revisão de 2026-12-23 (versão 2.1): o usuário de leitura do Snowflake passa a ler também `source1/`. A decisão de armazenamento não mudou.
- Revisão de 2026-12-06 (versão 2.0): o `ti-32` ganha o resultado da etapa 0, dividido entre o que foi verificado e o que segue em aberto. A decisão de armazenamento não mudou.
- Revisão de 2026-11-27 (versão 1.9): o Snowflake lê a bruta por stage com chave de acesso de usuário IAM, e não por integração de storage, pelo motivo e com o escopo da [ADR 0020](./0020-acessar-o-s3-do-snowflake-por-chave-de-acesso.md). A decisão de armazenamento não mudou.
- Revisão de 2026-11-12 (troca do Redshift pelo Snowflake): a versão 1.7 mantinha a camada tratada em tabelas nativas do Redshift e lia a bruta por tabelas externas do Redshift com o Glue Data Catalog. Está no histórico do git.
- Revisão de 2026-10-13 (troca do Iceberg pela tabela nativa): a versão anterior mantinha a camada tratada em Iceberg com um registro de controle de publicação. Está no histórico do git.

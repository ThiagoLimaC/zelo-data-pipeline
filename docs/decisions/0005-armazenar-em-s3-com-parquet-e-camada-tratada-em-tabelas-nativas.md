---
Status: Em vigor
Versão: 1.7
Atualizado em: 2026-11-04
---

# 0005. Armazenar em S3 com Parquet e a camada tratada em tabelas nativas do Redshift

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
- O motor de consulta é o Redshift Serverless ([ADR 0010](./0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md)).

## Opções consideradas

- **Opção 1: Parquet puro em todas as camadas, com tabelas registradas no catálogo.** O formato mais simples e portável. O SCD Type 2 e a correção de registro viram reescrita de partição feita por código nosso, e uma partição reescrita perde a garantia de leitura consistente.
- **Opção 2: Iceberg em todas as camadas.** Dá transação por tabela, evolução de esquema e viagem no tempo em qualquer camada. A camada bruta e o mês fechado deixam de ser arquivos imutáveis e passam a depender de manutenção do formato (expiração de snapshots, compactação), que pode apagar o que o mês fechado precisa guardar. Não dá transação entre tabelas, o `dbt-redshift` não documenta o uso com Iceberg e o Redshift não oferece viagem no tempo sobre tabela Iceberg.
- **Opção 3: Parquet puro na camada bruta e no mês fechado, Iceberg só na camada tratada.** A camada bruta e o mês fechado são arquivos imutáveis, e o Iceberg fica onde a mudança acontece. É a decisão anterior desta ADR. O commit do Iceberg é por tabela, então contrato e parcelas dependem de um registro de controle de publicação, e o projeto opera dois formatos e a compactação do Iceberg.
- **Opção 4: Parquet puro na camada bruta e no mês fechado, camada tratada e marts em tabelas nativas do warehouse.** A camada bruta e o mês fechado são arquivos imutáveis, e a camada tratada fica no motor, com transação entre tabelas. O valor do Iceberg era o formato aberto entre motores, e com um motor só ele deixa de ser necessário.

O Delta Lake e o Hudi não foram comparados: o motor escolhido na [ADR 0010](./0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md) é um warehouse com tabela nativa, e a comparação reabre se o motor mudar.

## Decisão

Opção escolhida: "Opção 4", porque a [restrição 1](../intention/business-context.md#restricao-mes-fechado-reproduzivel) pede arquivo imutável nas camadas que alimentam o fechamento, e o fato de contrato e parcelas fecharem juntos pede transação entre tabelas, que a tabela nativa do motor dá e o Iceberg não dá. É também a opção de menor operação: some o registro de controle e a compactação do Iceberg.

- **Camada bruta:** Parquet no S3, já mascarada (o payload só existe em memória até o mascaramento, [security design, seção 2](../design/security-design/README.md#2-princípios)), particionada pela data de processamento e nunca reescrita, guardada por pelo menos 5 anos (piso de guarda da trilha, [security design, linha da camada bruta](../design/security-design/retencao-e-exclusao.md#retencao-camada-bruta) e [seção 5.5](../design/security-design/retencao-e-exclusao.md#55-donos-dos-prazos-copiados)).
- **Camada tratada:** tabelas nativas do Redshift Serverless, com SCD Type 2 para contratos e parcelas, derivado dos snapshots diários da camada bruta por um modelo do dbt ([ADR 0009](./0009-transformar-com-dbt-core-no-redshift.md) e [LLD](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#scd2-derivado)).
- **Leitura da bruta pelo motor:** o dbt e o Soda Core leem o Parquet por tabelas externas do Redshift sobre o S3, catalogadas no Glue Data Catalog, sem copiar a camada bruta para dentro do Redshift 🧭. A escolha mantém uma só cópia da bruta, imutável no S3, e troca a duplicação por um catálogo a operar.
- **Mês fechado:** Parquet imutável e versionado. O mecanismo de imutabilidade e de versão é objeto de decisão própria ([ADR 0011](./0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)).
- **Exclusão LGPD:** a eliminação de um titular remove a linha da tabela de mapeamento e não reescreve arquivo bruto nem mês fechado ([security design, seção 6.3](../design/security-design/retencao-e-exclusao.md#63-mês-fechado)).
- **Unidade de consistência por entidade:** contrato e parcelas fecham juntos por transação do motor 🧭. O teste de invariante entre as tabelas roda sobre o par gravado ([guidelines, seção 4.2](../design/engineering-guidelines.md#unidade-de-consistencia)). O mecanismo no dbt (o dbt não abre transação que cubra dois modelos, e o `TRUNCATE` faz commit) é ponto em aberto.

## Consequências

### Positivas

- A camada que sustenta a reprodutibilidade (bruta e mês fechado) é arquivo simples, fora do alcance de qualquer manutenção de formato.
- O histórico e o merge ficam numa tabela com transação, sem código próprio de reescrita de partição.
- A atomicidade entre contrato e parcelas deixa de ser regra do projeto e passa a ser do motor.
- O armazenamento bruto é a linha mais barata da plataforma.

### Negativas

- Dois locais para operar e testar, com fronteira entre eles: arquivo no S3 e tabela no Redshift.
- A camada tratada fica presa ao formato do Redshift. A portabilidade depende da camada bruta em Parquet e do SQL do dbt.
- O armazenamento da camada tratada em 5 anos no Redshift não foi dimensionado.
- O custo do Glue Data Catalog foi conferido em São Paulo no [documento de infraestrutura](../design/infrastructure-design/componentes-e-custo.md#31-premissas-de-custo) e é desprezível para o volume do v1.

## Custo mensal

Preço conferido na tabela oficial da AWS para São Paulo: S3 Standard US$ 0,0405 por GB por mês (primeiros 50 TB), PUT US$ 0,000007 por requisição e GET US$ 0,00000056 por requisição. Câmbio de R$ 5,50 (valor da data desta decisão; o vigente está na [linha do câmbio](../design/infrastructure-design/componentes-e-custo.md#premissa-cambio) do documento de infraestrutura).

| | Premissa de volume 🧮 | v1 |
| --- | --- | --- |
| Armazenamento da camada bruta | 5 anos (piso de guarda da trilha), 1.345 GB | **R$ 300** |

O v1 usa ~0,1% do teto base (~R$ 301 mil) e ~0,3% do conservador (~R$ 95 mil). Os tetos são os da data desta decisão, e os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma). O armazenamento da camada tratada no Redshift (100 GB em 12 meses) está na linha do motor, na [ADR 0010](./0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md). As requisições e o Glue Data Catalog ficam fora da linha por serem desprezíveis na premissa, e a medição os confirma.

## Mais informações

- Fontes: documentação do dbt sobre snapshots e documentação da AWS sobre consulta e escrita em Iceberg no Redshift e sobre semântica transacional (sem link anexado nesta versão). A decisão anterior usava [dbt-athena, configurações](https://docs.getdbt.com/reference/resource-configs/athena-configs) e [AWS, conflitos de escrita no Iceberg com o Glue](https://aws.amazon.com/blogs/big-data/manage-concurrent-write-conflicts-in-apache-iceberg-on-the-aws-glue-data-catalog) (concorrência otimista por tabela).
- Gatilho de revisão: o limite de capacidade da base (ADR 0010).
- Pontos em aberto, a verificar na implementação:
  - **Tabelas externas sobre a bruta:** o registro de partições a cada data de processamento, o suporte do dbt a source em tabela externa no Redshift e o custo da leitura por volume (não conferido em São Paulo) não foram verificados 🧭. A leitura por tabela externa não tem a transação do motor, então o contrato e as parcelas continuam fechando na camada tratada.
  - **Backup:** recovery points guardam 24 horas e snapshots manuais, de 1 a 3.653 dias. O agendamento do snapshot por cron não foi lido. A política de backup da camada tratada passou a ser a do [documento de infraestrutura](../design/infrastructure-design/ambientes-operacao-e-recuperacao.md#protecao-do-que-nao-se-refaz): sem snapshot agendado, valem os recovery points de 24 horas e a reexecução sobre a camada bruta (revisão de 2026-11-04).
  - **Armazenamento da tratada em 5 anos:** não dimensionado. A 100 GB em 12 meses, a tratada em 5 anos seria ~511 GB.
- Revisão de 2026-10-13 (issue #26): a versão anterior mantinha a camada tratada em Iceberg com um registro de controle de publicação. Está no histórico do git.

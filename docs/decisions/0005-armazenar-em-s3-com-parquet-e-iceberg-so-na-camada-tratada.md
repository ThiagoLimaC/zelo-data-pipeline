# 0005. Armazenar em S3, com Parquet e Iceberg só na camada tratada

## Status

Em vigor

## Data

2026-10-11

## Contexto e problema

O pipeline precisa guardar o dado que chega das sources, o dado tratado com histórico e o mês fechado, e o time só pode sustentar poucos componentes. A pergunta é: onde e em que formato cada camada fica, de modo que o mês fechado seja reproduzível, o histórico de contrato e parcela seja consultável e o custo e a operação caibam no time?

O volume dimensiona a decisão: ~204 GB brutos em 12 meses no v1 (P28, [contexto de negócio, seção 10](../intention/business-context.md)), dos quais os snapshots diários de contratos e parcelas são cerca de 97%.

## Forças da decisão

- Um mês fechado é sempre reproduzível (restrição 1, [contexto, seção 12](../intention/business-context.md)): a camada que alimenta o fechamento não pode ser reescrita nem perder versões.
- O custo cabe no teto (restrição 4): armazenamento de objeto é a linha mais barata do pipeline, e o volume é de dezenas de GB, não de TB.
- Operável por um engenheiro de dados mais o time atual (restrição 5): cada formato de tabela com manutenção própria é uma tarefa a mais.
- Renegociação reescreve o contrato mantendo o ID, e o status muda retroativamente. Esses são os fatos que exigem histórico do tipo SCD Type 2 ([ADR 0003](./0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md), tabela de padrões).
- Dado e processamento ficam no Brasil por padrão ([ADR 0004](./0004-manter-dado-e-processamento-no-brasil-por-padrao.md)).
- Um contrato e suas parcelas precisam fechar juntos: é a unidade de consistência por entidade ([engineering guidelines, seção 4.2](../design/engineering-guidelines.md#42-unidade-de-consistência)).

## Opções consideradas

- **Opção 1: Parquet puro em todas as camadas, com tabelas registradas no catálogo.** O formato mais simples e portável. O SCD Type 2 e a correção de registro viram reescrita de partição feita por código nosso, e uma partição reescrita perde a garantia de leitura consistente.
- **Opção 2: Iceberg em todas as camadas.** Dá transação por tabela, evolução de esquema e viagem no tempo em qualquer camada. A camada bruta e o mês fechado deixam de ser arquivos imutáveis e passam a depender de manutenção do formato (expiração de snapshots, compactação), que pode apagar o que o mês fechado precisa guardar.
- **Opção 3: Parquet puro na camada bruta e no mês fechado, Iceberg só na camada tratada.** A camada bruta e o mês fechado são arquivos imutáveis, e o Iceberg fica onde a mudança acontece (histórico e merge).
- **Opção 4: warehouse gerenciado como armazenamento primário.** Tira a manutenção de formato, mas coloca o dado num formato fechado desde o início, antes de um fato do contexto o exigir, e cobra a computação do motor mesmo nas camadas que só guardam arquivo. A escolha do motor de consulta é outra decisão, e esta deixa o armazenamento independente dela.

O Delta Lake e o Hudi não foram comparados. O Athena grava em Iceberg e o adaptador de transformação já exige Iceberg para o merge (abaixo), e a comparação reabre se o motor mudar.

## Decisão

Opção escolhida: "Opção 3", porque a restrição 1 pede arquivo imutável nas camadas que alimentam o fechamento, e o fato de contrato reescrito e status retroativo pede histórico transacional só na camada tratada. É também a opção de menor operação: a manutenção do Iceberg (compactação e expiração de snapshots) fica restrita a uma camada.

- **Camada bruta:** Parquet no S3, já mascarada (o payload só existe em memória até o mascaramento, [security design, seção 2](../design/security-design.md#2-princípios)), particionada pela data de processamento e nunca reescrita.
- **Camada tratada:** tabelas Iceberg no S3, catalogadas no Glue Data Catalog, com SCD Type 2 para contratos e parcelas.
- **Mês fechado:** Parquet imutável e versionado. O mecanismo de imutabilidade e de versão é objeto de decisão própria.
- **Exclusão LGPD:** a eliminação de um titular remove a linha da tabela de mapeamento e não reescreve arquivo bruto nem mês fechado ([security design, seção 6.3](../design/security-design.md#63-mês-fechado)).
- **Unidade de consistência por entidade:** o commit do Iceberg é por tabela (a documentação da AWS descreve o ponteiro de metadados e o conflito de commit por tabela, e a atomicidade entre tabelas é opcional no catálogo REST e não está documentada para o Glue). Por isso contrato e parcelas fecham juntos por regra do projeto: a execução grava as duas tabelas e só então grava, por último, um registro de controle de publicação por unidade e por execução, e os consumidores leem o par de versões que esse registro aponta. O teste de invariante entre as tabelas roda sobre esse par ([guidelines, seção 4.2](../design/engineering-guidelines.md#42-unidade-de-consistência)).

## Consequências

### Positivas

- A camada que sustenta a reprodutibilidade (bruta e mês fechado) é arquivo simples, fora do alcance da manutenção do Iceberg.
- O histórico e o merge ficam numa tabela com transação, sem código próprio de reescrita de partição.
- O armazenamento é a linha mais barata da plataforma.

### Negativas

- Dois formatos para operar e testar, com fronteira entre eles.
- A atomicidade entre tabelas da mesma entidade não vem do formato: é regra do projeto, com um registro de controle que o código precisa respeitar e testar.
- A compactação e a expiração de snapshots do Iceberg são rotina operacional a desenhar. Compactação mal feita degrada a latência de leitura, e é a primeira coisa a checar antes de culpar o motor de consulta.
- O custo do Glue Data Catalog não foi conferido e é premissa 🧮 de custo desprezível, a medir na implementação.

## Custo mensal

Preço conferido na tabela oficial da AWS para São Paulo: S3 Standard US$ 0,0405 por GB por mês (primeiros 50 TB), PUT US$ 0,000007 por requisição e GET US$ 0,00000056 por requisição. Câmbio de R$ 5,50.

| | Premissa de volume 🧮 | v1 |
| --- | --- | --- |
| Armazenamento | camada bruta de 5 anos (piso de guarda da trilha, [security design, seção 5.2](../design/security-design.md#52-prazos-por-classe-de-dado)) mais a camada tratada em 50% do bruto | 1.533 GB: **R$ 341** |

O v1 usa ~0,11% do teto base (~R$ 301 mil) e ~0,4% do conservador (~R$ 95 mil). As requisições e o Glue Data Catalog ficam fora da linha por serem desprezíveis na premissa, e a medição os confirma.

## Mais informações

- Fontes: [dbt-athena, configurações](https://docs.getdbt.com/reference/resource-configs/athena-configs) (merge só em Iceberg, exige motor Athena 3 e `unique_key`) e [AWS, conflitos de escrita no Iceberg com o Glue](https://aws.amazon.com/blogs/big-data/manage-concurrent-write-conflicts-in-apache-iceberg-on-the-aws-glue-data-catalog) (concorrência otimista por tabela). A leitura do Iceberg sobre transação entre tabelas veio de um artigo de terceiro, que diz que a atomicidade entre tabelas depende de um endpoint opcional do catálogo REST.
- Gatilho de revisão: o teste de invariante da unidade de consistência falhar por leitura de par inconsistente, mesmo com o registro de controle. Isso aponta para um motor com transação entre tabelas, a avaliar na escolha do motor de consulta.

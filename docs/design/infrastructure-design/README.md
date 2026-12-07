---
Status: Em vigor
Versão: 1.8
Atualizado em: 2026-12-07
---

# Infrastructure design doc do pipeline v1

> **Escopo:** detalha a infraestrutura do v1 abaixo da visão geral da [implantação no HLD](../system-design-hld.md#4-implantação): quais componentes existem e por quê, quanto custam por mês contra os dois tetos do [orçamento](../../intention/business-context.md#orcamento-teto-plataforma), até onde a infraestrutura cresce e como o custo é acompanhado. Descreve também os ambientes e o que roda em cada um, a operação (papéis, deploy, rollback e backfill), a falha e recuperação, com a matriz de falhas, as metas de RPO e RTO e as [camadas de retry na escrita no S3](./ambientes-operacao-e-recuperacao.md#retry-escrita-s3), a rede e o acesso (ligação com o core, saída de rede, Grafana, Airflow e Power BI) e a chegada dos arquivos das sources 5, 7 e 8. Absorve o custo que antes morava no documento de matriz de custo, que deixa de existir. Não decide nenhuma escolha de ferramenta: cada uma está na ADR citada, e este documento reúne a evidência. A terminologia segue o [glossário](../../glossario.md).

## Índice dos arquivos

| Arquivo | Seções | Conteúdo |
|---|---|---|
| [`README.md`](./README.md) | 1 | Cabeçalho, escopo, índice dos arquivos e a seção 1, com a tabela dos donos dos fatos. |
| [`componentes-e-custo.md`](./componentes-e-custo.md) | 2 e 3 | Os componentes e sua justificativa e o custo, a capacidade e o crescimento. |
| [`ambientes-operacao-e-recuperacao.md`](./ambientes-operacao-e-recuperacao.md) | 4, 5 e 6 | Os ambientes e a implantação, a operação, a falha e recuperação e as camadas de retry na escrita no S3. |
| [`rede-e-chegada-dos-arquivos.md`](./rede-e-chegada-dos-arquivos.md) | 7 e 8 | A rede e o acesso e a chegada dos arquivos das sources 5, 7 e 8. |
| [`pontos-em-aberto.md`](./pontos-em-aberto.md) | 9 | Os pontos em aberto de ambientes, operação, recuperação, rede e chegada dos arquivos. É o dono único deles. |

## 1. Como ler este documento

### 1.1 Como ler

- **Teto base:** ~R$ 301 mil por mês. Dimensiona o design.
- **Teto conservador:** ~R$ 95 mil por mês. Testa a sensibilidade do mesmo design, reduzindo parâmetros ajustáveis, sem exigir outra stack ([contexto, seção 9](../../intention/business-context.md#orcamento-teto-plataforma)).
- **Volume do v1:** 1,5 mi de contratos ativos e carteira de R$ 4,5 bi (P1 e P3, [contexto, seção 3](../../intention/business-context.md#premissas-numeradas)). Os tetos refletem essa carteira. Os estágios 1 e 2 não têm volume definido e não entram nas tabelas ([A1](../../intention/business-context.md#14-pontos-em-aberto)). As ADRs 0004 e 0007 não têm custo próprio a somar, e a 0007 só compara o Spark.
- **Marcas de origem:** o preço sem marca foi conferido na tabela oficial da AWS para São Paulo (`sa-east-1`) em 2026-10-11, e os do cenário pessimista, em 2026-11-03. O preço do Snowflake (crédito e armazenamento) vem da Service Consumption Table da Snowflake de 2026-11-09, lida direto, e não da tabela da AWS. O preço dos Estados Unidos multiplicado por fator (× 1,8 nas versões anteriores) foi aposentado: nenhuma linha do total o usa. 🧮 é premissa com a derivação na ADR que a usa, ou neste documento quando a linha é nova. 🧭 é inferência ou ponto ainda não verificado.
- **Produção e homologação:** as linhas por componente da [seção 3.2](./componentes-e-custo.md#custo-mensal) cobrem o ambiente de produção. O ambiente de homologação entra em uma linha própria, com a conta na [seção 4.4](./ambientes-operacao-e-recuperacao.md#custo-nao-producao). As linhas de rede e acesso de produção (NAT, IPv4 e balanceador) vêm das seções [7](./rede-e-chegada-dos-arquivos.md#rede-e-acesso) e [8](./rede-e-chegada-dos-arquivos.md#chegada-dos-arquivos).

### 1.2 Donos dos fatos

<a name="donos-dos-fatos"></a>
Os fatos abaixo aparecem em outros documentos. O dono de cada um é a linha indicada na segunda coluna. Só os documentos da terceira coluna repetem o valor, e nas ADRs ele é o valor da data da decisão, sempre ao lado do link para o dono. Os demais apontam para o dono sem repetir o número (regra da [política de referências cruzadas](../../referencias-cruzadas.md#4-dono-do-fato)). Esta tabela é a única dos donos: o gatilho de 120 créditos tem como dono a [ADR 0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#gatilho-custo-120-creditos), porque o gatilho é decisão e este documento não decide nada.

| Fato | Dono | Cópias permitidas |
| --- | --- | --- |
| Câmbio de R$ 5,50 por US$ | [linha do câmbio](./componentes-e-custo.md#premissa-cambio) | ADRs [0005](../../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [0006](../../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0007](../../decisions/0007-processar-em-batch-diario-com-sql-serverless.md), [0008](../../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md), [0010](../../decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), [0011](../../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) e [0012](../../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md), onde a frase faz conta ou comparação; a [ADR 0004](../../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md) aponta sem o número |
| Percentual do custo total sobre os tetos (2,2% e 6,8%) | [linha do percentual do total](./componentes-e-custo.md#custo-total-pct-teto) | o percentual de cada linha, nas ADRs 0005, 0006, 0008, 0010, 0011 e 0012, é o da data da decisão, com a frase "os tetos são os da data desta decisão" |
| Gatilho de custo de 120 créditos de computação do Snowflake por mês | [linha de custo da tabela de gatilhos da ADR 0017](../../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#gatilho-custo-120-creditos) | este documento e o [HLD](../system-design-hld.md), sempre com link |
| Uso do Snowflake de 60 horas em XS por mês (60 créditos) e 100 GB armazenados | [linha do uso do Snowflake](./componentes-e-custo.md#premissa-uso-snowflake) | ADRs 0007, 0010 e 0017, onde a frase faz conta ou comparação; o [HLD](../system-design-hld.md) aponta sem o número |
| Custo por contrato ativo (v1 e pessimista) | [bloco do custo por contrato ativo](./componentes-e-custo.md#custo-por-contrato-ativo) | nenhuma; a gestão do custo aponta para o bloco |
| Periodicidade de revisão do custo | [regra de revisão](./componentes-e-custo.md#revisao-do-custo) | nenhuma; o [mapa de restrições do HLD](../system-design-hld.md#6-como-o-design-atende-as-cinco-restrições) aponta sem repetir |
| Horas de homologação por mês (N) e dimensionamento da homologação reduzida | [conta do custo da homologação](./ambientes-operacao-e-recuperacao.md#custo-nao-producao) | nenhuma; as tabelas de [3.2](./componentes-e-custo.md#custo-mensal) e [3.3](./componentes-e-custo.md#custo-pessimista) só somam o resultado |
| Metas de RPO e RTO por camada | [tabela de metas](./ambientes-operacao-e-recuperacao.md#metas-rpo-rto) | nenhuma; o [HLD](../system-design-hld.md#54-falha-e-recuperação) aponta sem repetir os valores |
| Network policy do Power BI (service tag regional mais o IP do NAT) e a rotina semanal que a atualiza | [Power BI e endpoint público do Snowflake](./rede-e-chegada-dos-arquivos.md#power-bi-workgroup-publico) | o rótulo da tag nas Figuras 1 e 4 e no [glossário](../../glossario.md); o [HLD](../system-design-hld.md#4-implantação) e o [security design](../security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais) apontam sem repetir |
| Bucket de entrada e papel de escrita por prefixo de source | [onde caem e quem os grava](./rede-e-chegada-dos-arquivos.md#bucket-de-entrada) | nenhuma; o [HLD](../system-design-hld.md#21-limites-do-v1) e o [security design](../security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais) apontam sem repetir |
| Data de chegada do arquivo das sources 5, 7 e 8 | [detecção da chegada](./rede-e-chegada-dos-arquivos.md#deteccao-da-chegada) | nenhuma; o [LLD de cargas](../lld/sources/cargas.md) aponta sem repetir |

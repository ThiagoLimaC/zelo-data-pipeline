---
Status: Em vigor
Versão: 1.22
Atualizado em: 2026-12-29
---

# System design doc (HLD) do pipeline v1

> **Escopo:** mostra como as peças escolhidas nas ADRs 0004 a 0013 se encaixam, das sources ao consumo, e como o desenho atende as cinco restrições inegociáveis do [contexto de negócio, seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis). É um documento de explicação e não substitui as ADRs: cada decisão está na ADR citada, e este documento mostra como as peças se encaixam e o que segue em aberto. O custo mensal está no [documento de infraestrutura](./infrastructure-design/README.md), e a política de dado pessoal, no [security design](./security-design/README.md). A terminologia segue o [glossário](../glossario.md).

## 1. Como ler este documento

Os diagramas seguem o modelo C4 em três vistas [1]. O contexto e os fluxos são escritos em Mermaid (`flowchart` e `sequenceDiagram`), que o GitHub renderiza e que fica como texto no diff [2] [3]. Os contêineres, as camadas do código e a implantação são desenhados no draw.io, para controlar posição e ícones, e exportados em SVG. O fonte `.drawio` (com o `.svg` exportado) fica em [`docs/assets/`](../assets/). "Contêiner" aqui é o do C4, uma parte que roda ou guarda dado, e não o contêiner Docker; "tarefa em contêiner" usa o sentido Docker ([glossário](../glossario.md)):

- **Contexto (nível 1):** o sistema, as pessoas e as sources (seção 2).
- **Contêineres (nível 2):** as partes que rodam e guardam dado (seção 3).
- **Implantação:** onde cada parte roda e por onde o dado passa (seção 4). É a única vista que desenha a réplica de leitura ([restrição 3](../intention/business-context.md#restricao-extracao-nao-degrada-core)) e o endpoint público do Snowflake.

A seção 3.1 e a Figura 3 não são uma vista do C4: mostram as camadas do código, e não as partes que rodam. O nível 3 (componentes por contêiner) não entra: ele repetiria o que as ADRs 0006, 0009 e 0012 já descrevem. Os tipos `C4Context` e `C4Container` do Mermaid não foram usados porque o próprio Mermaid os marca como experimentais [2], então os diagramas em Mermaid usam `flowchart` com `subgraph` e os nomes do C4 (Pessoa, Sistema, Contêiner).

Marcas: 🧮 é premissa de projeto com a derivação na ADR que a usa, e 🧭 é inferência ou ponto ainda não verificado. As ADRs que justificam cada caixa estão nas tabelas das seções 2 e 3, e não nos diagramas.

## 2. Contexto do sistema

```mermaid
flowchart LR
  subgraph fontes["Sources do v1"]
    s1["<b>Source 1</b><br/><i>Core de empréstimos</i><br/><i>banco transacional crítico</i>"]
    s3["<b>Source 3</b><br/><i>Parceiros de originação</i><br/><i>API de terceiros</i>"]
    s4["<b>Source 4</b><br/><i>Bureaus e bases externas</i><br/><i>API com custo por consulta</i>"]
    s5["<b>Source 5</b><br/><i>Cobrança</i><br/><i>arquivo semanal</i>"]
    s7["<b>Source 7</b><br/><i>Funding e cessão</i><br/><i>planilha mensal</i>"]
    s8["<b>Source 8</b><br/><i>Financeiro e contábil</i><br/><i>fechamento mensal</i>"]
  end
  plataforma["<b>Plataforma de dados do zelo</b><br/><i>rentabilidade, prévia gerencial e mês fechado</i>"]
  subgraph pessoas["Pessoas"]
    cfo["<b>CFO</b>"]
    ctrl["<b>Controladoria</b>"]
    risco["<b>Risco</b>"]
    cobr["<b>Cobrança</b>"]
    parc["<b>Parcerias</b>"]
    comp["<b>Compliance</b>"]
    dados["<b>Time de dados</b>"]
  end
  s1 -->|"só da réplica de leitura,<br/>snapshot noturno"| plataforma
  s3 -->|"API com limite de chamadas<br/>e indisponibilidades"| plataforma
  s4 -->|"custo por chamada,<br/>só o necessário"| plataforma
  s5 -->|"arquivo sem horário controlado"| plataforma
  s7 -->|"entrega manual e irregular"| plataforma
  s8 -->|"estável só depois da conciliação"| plataforma
  plataforma -->|"página HTML da carteira (N0)"| cfo
  plataforma -->|"mês fechado e conciliação"| ctrl
  plataforma -->|"consultas de bureau e safra"| risco
  plataforma -->|"acompanhamento de cobrança"| cobr
  plataforma -->|"rentabilidade por parceiro"| parc
  plataforma -->|"agregado sem dado<br/>pessoal (N0)"| comp
  plataforma -->|"painel de estado das sources"| dados
```

As seis sources são as do v1 ([contexto, seção 7.1](../intention/business-context.md#71-universo-de-sources)). A tabela mostra a restrição de acesso de cada uma ([contexto, seção 7.2](../intention/business-context.md#72-comportamento-das-sources-do-v1-)) e como o desenho a respeita.

| Source | Restrição de acesso | Como o desenho a respeita | ADR |
| --- | --- | --- | --- |
| 1 Core de empréstimos | sistema crítico: a extração não compete com o atendimento em horário comercial | lê só da réplica de leitura, nunca do primário, em snapshot noturno que termina antes do horário comercial | [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0007](../decisions/0007-processar-em-batch-diario-com-sql-serverless.md) |
| 3 Parceiros de originação | API com limite de chamadas e indisponibilidades | carga diária por tarefa que o orquestrador repete, com espera exponencial e a data de processamento como parâmetro ([regra 1](./engineering-guidelines.md#regra-determinismo-idempotencia) e [regra 13](./engineering-guidelines.md#regra-retry-so-com-idempotencia) das guidelines) | [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) |
| 4 Bureaus | custo por chamada e guarda só do necessário | a função de extração troca o CPF pelo identificador substituto antes de o dlt receber a linha | [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md) |
| 5 Cobrança | arquivo entregue por terceiro, sem controle de horário | vale o último arquivo recebido, com data de referência, e o alerta de atraso cobre a data esperada | [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md), [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) |
| 7 Funding e cessão | entrega manual e irregular | entra estimada na prévia gerencial, e o alerta de atraso cobre D+3 | [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) |
| 8 Financeiro e contábil | dado estável só depois da conciliação | entra estimada na prévia gerencial, e o alerta de atraso cobre D+4, que deixa um dia útil para a conciliação | [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) |

### 2.1 Limites do v1

Cada linha diz onde está o fato, sem copiar valor. O que o v1 não cobre e o que ainda não tem dono estão marcados.

| Tema | Linha do HLD | Dono do fato |
| --- | --- | --- |
| Não-metas e estratégia | o v1 entrega rentabilidade, prévia gerencial e mês fechado; o que fica para depois está no backlog | [contexto, seção 4](<../intention/business-context.md#4-a-dor>) e [seção 11](<../intention/business-context.md#11-user-stories>) |
| Capacidade | o volume dimensionado (P28) sustenta o gatilho de custo da [restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto) e o horário do snapshot da [restrição 3](../intention/business-context.md#restricao-extracao-nao-degrada-core) | [contexto, seção 10](<../intention/business-context.md#trajetoria-crescimento>) |
| Ambientes | fora do HLD do v1: os ambientes e o que roda em cada um estão no documento de infraestrutura | [documento de infraestrutura, ambientes](./infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes) |
| Entrada das sources 5, 7 e 8 | vale o calendário de entrega esperado; os arquivos caem num bucket de entrada próprio, gravado por quem entrega, e a verificação de atraso detecta a chegada | [contexto, seção 8.3](<../intention/business-context.md#calendario-entrega-esperado-sources>) e [documento de infraestrutura, chegada dos arquivos](./infrastructure-design/rede-e-chegada-dos-arquivos.md#chegada-dos-arquivos) |
| Dado pessoal | categorias, identificador substituto e zona de acesso restrito do mapa; o mês fechado guarda o substituto, e a exclusão remove só o elo, o que resolve a tensão com o Object Lock | [security design, 3.1](./security-design/classificacao-e-mascaramento.md#31-categorias), [4.1](./security-design/classificacao-e-mascaramento.md#identificador-substituto-e-mapeamento) e [6.3](./security-design/retencao-e-exclusao.md#63-mês-fechado) |

## 3. Contêineres

![Diagrama de contêineres: três sistemas externos (sources 1, 3, 4 e 5; sources 7 e 8; leitores do N0) e, dentro da plataforma, o Airflow, a função de extração (em Polars, com o dlt que só grava a partição), o mapa de identificadores, a camada bruta, a verificação de qualidade, a quarentena, a transformação com dbt, o Snowflake, a página da carteira (HTML estático no S3), o mês fechado, o CloudWatch e o Grafana](../assets/svg/design/hld-conteineres.svg)

*Figura 2. Contêineres do v1: só o que roda ou guarda dado, com a tecnologia entre colchetes. Seta cheia é o caminho do dado, tracejada azul é o Airflow disparando a tarefa e tracejada verde é a verificação de qualidade. Região, ECS ou EC2 e banco de metadados do Airflow estão na Figura 4. Fonte editável: [`hld-conteineres.drawio`](../assets/drawio/design/hld-conteineres.drawio).*

A tabela dá, por elemento do diagrama, a responsabilidade, a ADR que o justifica e quem o opera. O mapa das restrições a mecanismos está na seção 6, e não se repete aqui. "Operado pelo time" é a evidência honesta da [restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro), e não um argumento a favor dela. Dois valores: **time** é o que o time mantém (código, imagem, versão fixada ou configuração, mesmo quando roda em tarefa em contêiner); **gerenciado** é serviço da AWS que o time só configura (S3, CloudWatch); o serviço gerenciado de terceiro leva o qualificador "fora da AWS" (o Snowflake).

| Elemento | Responsabilidade | ADR | Operado pelo time |
| --- | --- | --- | --- |
| Função de extração | lê o lote de todas as sources do v1 (1, 3, 4, 5, 7 e 8), valida o contrato, descarta em memória a coluna não declarada, troca o CPF pelo identificador substituto, quando ele vem ([contrato por source, dado pessoal](./lld/sources/contrato-por-source.md#dado-pessoal-e-dono-do-fato)), e entrega só linha mascarada ao dlt, atrás da porta "ler um lote e gravar a partição"; manipula o lote em Polars | [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0013](../decisions/0013-manipular-o-lote-da-extracao-em-polars.md) | time |
| Mapa de identificadores | guarda a correspondência entre o CPF e o identificador substituto, no bucket `mapa` do S3, sem Object Lock e sem expiração, que só o papel da tarefa de extração grava ([security design, seção 4.1](./security-design/classificacao-e-mascaramento.md#identificador-substituto-e-mapeamento)) | [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md) | time 🧭 |
| Camada bruta | Parquet já mascarado, particionado pela data de processamento, nunca reescrito, guardado por pelo menos 5 anos ([security design, camada bruta](./security-design/retencao-e-exclusao.md#retencao-camada-bruta)), lido pelo Snowflake por tabelas externas diretamente sobre o S3, sem catálogo no Glue 🧭 | [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md) | gerenciado (S3) |
| Verificação de qualidade (Soda Core) | mede volume, frescor, validade e reconciliação atrás da porta "medir a qualidade", com o Great Expectations como segundo adaptador | [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | time (regras e versão) [6] |
| Quarentena | tabela própria, que acompanha a partição regravada na reexecução (`INSERT`, `DELETE` e `SELECT` do papel de qualidade), com o registro mascarado, a regra violada e a versão da regra; a tabela `QUARENTENA.MEDICOES` registra, na mesma transação, cada partição medida, e o fechamento a exige ([LLD](./lld/consistencia-mes-fechado.md#medicao-exigida)) | [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | time (esquema e regras) |
| Transformação (dbt Core) | transforma em SQL, com versão fixada, em tarefa em contêiner: histórico SCD Type 2 derivado dos snapshots diários da bruta ([LLD](./lld/modelo-dimensional/camadas-e-modelo-temporal.md#scd2-derivado)), marts e testes de estrutura | [0009](../decisions/0009-transformar-com-dbt-core.md) | time (projeto e versão fixada) [5] |
| Snowflake | camada tratada em tabelas nativas, com SCD Type 2 para contratos e parcelas, e os marts: um esquema por nível de acesso, N0 agregado e N1 por contrato com identificador substituto | [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [0017](../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md) | gerenciado, fora da AWS |
| Página da carteira | tarefa do DAG que lê o `MART_N0` pelo papel de leitura do N0 e grava uma página HTML estática no S3; só o N0, e o N1 fica fora do consumo em arquivo 🧭 | [0021](../decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md), [documento de infraestrutura](./infrastructure-design/rede-e-chegada-dos-arquivos.md#endpoint-publico-do-snowflake) | time (a tarefa e o código da página); gerenciado (o S3) |
| Mês fechado | cópia em Parquet, por mês e versão, com Object Lock e o commit do código nos metadados | [0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) | gerenciado (S3) |
| Airflow | agenda, repete e passa a data de processamento; scheduler, API server, processador de DAG e banco de metadados | [0007](../decisions/0007-processar-em-batch-diario-com-sql-serverless.md), [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) | time |
| CloudWatch | logs, métricas e alarmes; o log usa o `logging` do Python, com o destino configurado na tarefa; e o estado de cada source | [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | gerenciado |
| Grafana | painel de operação por papel, lendo o CloudWatch, que continua de pé se o consumo ou o Snowflake falharem | [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | time |

Ficam fora do diagrama, cada um no lugar indicado:

| Item | Onde está |
| --- | --- |
| Réplica de leitura (source 1) | Figura 4, e dentro do sistema externo "Sources 1, 3, 4 e 5" |
| Conversor do ODCS | rótulo da função de extração e da transformação; [ADR 0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) |
| Verificação de atraso | componente do Airflow; fluxo 5.3 |
| Secrets Manager | Figura 4 |
| Bucket de entrada (S3), NAT e balanceador do Grafana | Figura 4; [documento de infraestrutura](./infrastructure-design/rede-e-chegada-dos-arquivos.md#rede-e-acesso) |
| Great Expectations | segundo adaptador da porta de qualidade, fora do v1; [ADR 0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) |

Duas ressalvas sobre o desenho:

- **Quarentena no Snowflake:** a ADR 0012 fixa a tabela em um esquema transitório próprio do Snowflake, por ser o único motor de dados do fluxo. O [LLD](./lld/modelo-dimensional/camadas-e-modelo-temporal.md#camadas) mostra a camada.
- **Verificação de qualidade:** o diagrama mostra o que o Soda Core lê (a camada bruta) e para onde manda os reprovados (a quarentena). A ordem contrato, mascaramento e qualidade está no [security design, seção 4.4](./security-design/classificacao-e-mascaramento.md#quarentena-registro-mascarado) e no fluxo 5.1, e o ponto exato em que o Soda Core roda no dia é leitura do desenho 🧭.

<a name="camadas-do-codigo"></a>
### 3.1 Camadas do código

![Diagrama das camadas do código: no centro, o domínio, com as regras de contrato, qualidade e mascaramento; em volta, as portas (ler um lote e gravar a partição, medir a qualidade e publicar o mart); por fora, os adaptadores (dlt e Polars, Soda Core e Snowflake); acima, a tarefa em contêiner, que escolhe os adaptadores e os entrega ao domínio](../assets/svg/design/hld-camadas.svg)

*Figura 3. Camadas do código. A seta cheia vai do domínio à porta de que ele depende, e a seta vazada vai do adaptador à porta que ele implementa. A seta tracejada é a tarefa em contêiner entregando os adaptadores ao domínio. Fonte editável: [`hld-camadas.drawio`](../assets/drawio/design/hld-camadas.drawio).*

O código se organiza em três camadas, e a [ADR 0019](../decisions/0019-organizar-o-codigo-em-dominio-portas-e-adaptadores.md) é a dona dessa decisão e da regra de dependência. O **domínio** guarda a regra de negócio e declara as portas de que precisa, sem conhecer ferramenta. Os **adaptadores** implementam cada porta com a ferramenta que a ADR do componente escolheu. A tarefa em contêiner é a raiz de composição: monta os adaptadores e os entrega ao domínio.

A ligação com os contêineres da tabela acima é direta. A função de extração, a verificação de qualidade e o Snowflake aparecem lá como a ferramenta de cada caixa, e aqui como o adaptador de uma porta. A regra de contrato, de qualidade e de mascaramento fica no domínio, e por isso roda sem AWS nem Snowflake. Trocar uma ferramenta é trocar o adaptador da porta, e o domínio não muda.

## 4. Implantação

![Diagrama de implantação: na AWS Cloud, uma VPC com a sub-rede pública (balanceador do Grafana, NAT) e a sub-rede privada (Grafana, Airflow e tarefas, banco de metadados e o core de empréstimos com a réplica de leitura), e os serviços regionais fora da VPC (bucket de entrada, S3, bucket da página, Secrets Manager, CloudWatch); fora da AWS, o time de dados e a Controladoria, os leitores do N0, o Snowflake (com setas do NAT e do S3), as APIs das sources 3 e 4 e os remetentes das sources 5, 7 e 8](../assets/svg/design/hld-implantacao.svg)

*Figura 4. Implantação do v1, só com os caminhos de rede que cruzam uma fronteira, aninhados por VPC e sub-rede. O que o Airflow dispara e o fluxo do dado estão na Figura 5 e na seção 5. As sources 3 e 4 entram por chamada de API, pelo NAT. Os arquivos das sources 5, 7 e 8 caem no bucket de entrada, gravados por quem entrega. O Snowflake fica fora da AWS. O dbt, o Soda Core e a tarefa da página o alcançam pelo endpoint público, pelo NAT, cujo IP é o único da network policy. Os leitores do N0 abrem a página gravada no bucket da página, e a forma desse acesso está em aberto. O S3 e o Snowflake trocam dado nos dois sentidos: a tabela externa lê a camada bruta, e o `COPY INTO` grava o mês fechado. Fonte editável: [`hld-implantacao.drawio`](../assets/drawio/design/hld-implantacao.drawio).*

- **Região:** dado e processamento ficam em São Paulo (`sa-east-1`), por padrão ([ADR 0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md)).
- **Réplica:** a extração da source 1 lê só da réplica, nunca do banco primário ([ADR 0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md)). O core roda na mesma conta e VPC do pipeline, então a réplica nasce ao lado do primário e não há ligação de rede a desenhar ([documento de infraestrutura](./infrastructure-design/rede-e-chegada-dos-arquivos.md#ligacao-core-aws)).
- **Contêineres:** o Airflow roda em contêiner próprio na AWS, em ECS com Fargate ou em EC2, e a escolha fica para a implementação ([ADR 0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)).
- **Endpoint do Snowflake:** o Snowflake é um serviço fora da AWS e já tem endpoint público. O caminho é esse endpoint, com uma network policy que admite só o IP fixo do NAT, origem do dbt e da tarefa que gera a página da carteira, que lê o N0 com um usuário de serviço de par de chaves. O consumo é a página HTML da [ADR 0021](../decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md), sem Power BI nem gateway, e a rede está no [documento de infraestrutura](./infrastructure-design/rede-e-chegada-dos-arquivos.md#endpoint-publico-do-snowflake) e no [security design](./security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais).
- **Rede de saída e acesso:** as tarefas saem para as APIs das sources 3 e 4 por um NAT, e o Grafana fica atrás de um balanceador. O Airflow não é exposto ([documento de infraestrutura](./infrastructure-design/rede-e-chegada-dos-arquivos.md#rede-e-acesso)).

## 5. Fluxos

![Fluxo da Zelo: as seis sources (originação, decisão de crédito, concessão, cessão a fundos, cobrança e contabilidade) passam pela borda de extração, que valida o contrato, mascara o CPF e descarta coluna não declarada. Da borda, o dado segue para a camada bruta, a camada tratada, os marts N1 e N0, a prévia gerencial (D+1, com as sources 7 e 8 estimadas) e o mês fechado (até D+5, com as fontes reais). O registro rejeitado da camada tratada vai para a quarentena, e a prévia e o mês fechado alimentam as decisões](../assets/svg/design/hld-fluxo-zelo.svg)

*Figura 5. Fluxo do v1 das sources ao número fechado. Azul é a etapa do negócio, laranja é o externo (fundo), roxo é a borda, verde é o dado e as saídas, amarelo é o consumo e vermelho é a quarentena. Fonte editável: [`hld-fluxo-zelo.drawio`](../assets/drawio/design/hld-fluxo-zelo.drawio).*

### 5.1 Carga diária

Cobre a extração sem degradar o core e o frescor D-1. A ordem contrato, mascaramento e qualidade vem do [security design, seção 4.4](./security-design/classificacao-e-mascaramento.md#quarentena-registro-mascarado): a violação de contrato aborta o lote, e a violação de qualidade manda o registro para a quarentena enquanto o lote segue.

```mermaid
sequenceDiagram
  autonumber
  participant AF as Airflow
  participant EX as Função de extração
  participant RP as Réplica de leitura
  participant S3 as Camada bruta (S3)
  participant QA as Soda Core
  participant DBT as dbt Core
  participant SF as Snowflake
  participant PG as Tarefa da página
  participant PS as Página da carteira (S3)
  participant CW as CloudWatch
  AF->>EX: inicia a tarefa com a data de processamento
  EX->>RP: lê o snapshot noturno (nunca o primário)
  RP-->>EX: linhas do lote
  EX->>EX: valida o contrato (viola: aborta o lote)
  EX->>EX: mascara o CPF (identificador substituto)
  EX->>S3: grava Parquet já mascarado (CPF malformado e HMAC só em rejeitados/)
  AF->>QA: inicia a verificação de qualidade
  QA->>SF: lê o lote e os rejeitados pela tabela externa 🧭
  QA->>SF: registros reprovados, rejeitados e a medição da partição vão para a quarentena
  AF->>DBT: inicia a transformação
  DBT->>SF: histórico SCD Type 2 e marts N0 e N1
  AF->>PG: inicia a geração da página
  PG->>SF: lê o mart N0
  PG->>PS: grava a página HTML do N0
  AF->>CW: grava o estado de cada source e do lote
```

O CPF malformado e o HMAC dele vão só para os rejeitados em S3, e a camada bruta nunca recebe HMAC nem CPF. O HMAC chega à quarentena do Snowflake pela tabela externa e é eliminado lá no fechamento ([seção 5.2](#52-fechamento-mensal)). A cópia em `rejeitados/` expira em 60 dias. A carga incremental publica os registros bons, e o dado fica provisório até o fechamento mensal, o que a página da carteira mostra junto da data de processamento ([guidelines, seção 2.3](./engineering-guidelines.md#limite-rejeitados-e-fechamento-mensal)). Reexecutar com a mesma data de processamento dá o mesmo resultado ([regra 1 das guidelines](./engineering-guidelines.md#regra-determinismo-idempotencia)).

### 5.2 Fechamento mensal

Cobre o mês fechado reproduzível. Só o fechamento mensal aborta pelo limite de rejeitados, e a versão 1 é a publicada quando a comparação dá diferença zero.

```mermaid
sequenceDiagram
  autonumber
  participant TD as Time de dados
  participant AF as Airflow
  participant DBT as dbt Core
  participant SF as Snowflake
  participant S3 as Mês fechado (S3)
  TD->>AF: dispara o fechamento do mês
  AF->>DBT: constrói contrato e parcelas na mesma execução
  DBT->>SF: grava o par por unidade de consistência
  AF->>AF: aplica o limite de rejeitados do fechamento (guidelines 2.3)
  Note over AF: acima do limite aborta, salvo exceção justificada pelo desenvolvedor
  AF->>SF: elimina o HMAC da quarentena do mês
  AF->>SF: copia a camada tratada e a quarentena em Parquet 🧭
  SF->>S3: grava a versão por mês, sem trava ainda
  AF->>AF: reexecuta o período sobre a camada bruta, na tabela viva
  AF->>SF: elimina o HMAC da quarentena de novo
  AF->>S3: compara contagem e soma de verificação (diferença zero)
  AF->>S3: trava cada objeto e grava os metadados
```

A ordem é: aplicar o limite de rejeitados, eliminar o HMAC, copiar sem trava, reexecutar, eliminar o HMAC de novo, comparar e só então travar. Uma falha antes da trava apaga a cópia. O objeto fica sem proteção até a trava, durante a reexecução e a comparação ([ADR 0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)).

O disparo e o limite de rejeitados, o conteúdo da cópia e a revisão de um mês já fechado estão no [LLD de consistência e mês fechado](./lld/consistencia-mes-fechado.md). A forma de copiar a camada tratada para o Parquet é inferência a testar 🧭. Ela, o modo de Object Lock (governança no v1) e a decisão da Controladoria sobre o modo conformidade estão na [ADR 0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md).

### 5.3 Alerta de atraso

Reflete o atraso das sources 5, 7 e 8, com as datas esperadas do [contexto, seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources): source 5 até D+1, source 7 até D+3 e source 8 até D+4. O alerta é uma verificação própria da data esperada de cada source (P26), e não o SLA do Airflow ([ADR 0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)).

```mermaid
sequenceDiagram
  autonumber
  participant AF as Airflow
  participant VA as Verificação de atraso
  participant CW as CloudWatch
  participant GF as Grafana
  participant TD as Time de dados e Controladoria
  AF->>VA: dispara a verificação diária por source
  VA->>VA: compara a entrega com a data esperada (sources 5, 7 e 8)
  VA->>VA: grava o estado na tabela de controle de sources
  VA->>CW: gera a métrica de cada source a partir da tabela
  CW-->>TD: alarme até o fim do dia útil do atraso
  CW->>GF: expõe o estado de cada source e do fechamento
  TD->>GF: consulta o que falta para o mês fechar
```

A tabela de controle de sources é a fonte de verdade do estado, e a prévia e o fechamento a leem ([LLD](./lld/consistencia-mes-fechado.md#fonte-faltante)).

A exclusão por titular não tem fluxo neste documento: ela está na [seção 6 do security design](./security-design/retencao-e-exclusao.md#6-direito-de-exclusão).

### 5.4 Falha e recuperação

O que o desenho já faz quando algo falha, com o dono de cada mecanismo. A matriz de falhas por cenário está no [documento de infraestrutura](./infrastructure-design/ambientes-operacao-e-recuperacao.md#matriz-de-falhas), e as metas de RPO e RTO, no mesmo documento ([metas](./infrastructure-design/ambientes-operacao-e-recuperacao.md#metas-rpo-rto)), com a [janela tolerada de indisponibilidade](../intention/business-context.md#janela-indisponibilidade-regua) do contexto como origem. Este documento não repete o número.

| Mecanismo | O que cobre | Dono |
| --- | --- | --- |
| Camada bruta imutável e reexecução do período sobre ela | refazer a camada tratada e conferir contagem e soma de verificação | [ADR 0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [guidelines, seção 4.5](./engineering-guidelines.md#reprodutibilidade-mes-fechado) |
| Carga idempotente por data de processamento, com repetição e espera exponencial | falha de tarefa ou de source sem duplicar dado | [ADR 0007](../decisions/0007-processar-em-batch-diario-com-sql-serverless.md), [ADR 0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) |
| Mês fechado com Object Lock | perda ou troca do mês já fechado | [ADR 0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md) |
| Grafana lendo o CloudWatch | o painel de operação segue de pé se o Snowflake ou o consumo falharem | [ADR 0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) |

O backfill (reprocessar um intervalo fora do fechamento) usa o mesmo caminho do fechamento, com o período como parâmetro, e um período que toca mês fechado gera uma versão nova ([LLD](./lld/consistencia-mes-fechado.md#reexecucao-e-backfill)).

## 6. Como o design atende as cinco restrições

Cada linha diz como a arquitetura cumpre a restrição, em que ADR está a decisão e como se verifica.

| Restrição | Como a arquitetura cumpre | ADRs | Como se verifica |
| --- | --- | --- | --- |
| 1. Um mês fechado é sempre reproduzível | camada bruta imutável em Parquet e camada tratada em tabelas nativas do Snowflake; batch diário determinístico com a data como parâmetro; dbt com versão fixada; mês fechado como cópia imutável e versionada, com trava de exclusão e o commit do código nos metadados; regras de qualidade e quarentena com versão; contrato e parcelas fecham juntos por unidade de consistência ([guidelines, seção 4.2](./engineering-guidelines.md#unidade-de-consistencia)), com leitura pelo ponto único da versão publicada, ainda não implementado, e o par protegido pela ordem do dbt e por teste, sem transação sobre os dois modelos ([LLD](./lld/consistencia-mes-fechado.md#unidade-de-consistencia)) | [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [0007](../decisions/0007-processar-em-batch-diario-com-sql-serverless.md), [0009](../decisions/0009-transformar-com-dbt-core.md), [0011](../decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md), [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | reexecutar o período sobre a camada bruta e comparar contagem e soma de verificação por unidade de consistência, com diferença zero ([guidelines, seção 4.5](./engineering-guidelines.md#reprodutibilidade-mes-fechado)) |
| 2. Dado pessoal de bureau é minimizado e mascarado | dado e processamento no Brasil, com o dado de negócio no Snowflake em `sa-east-1` por premissa da ADR 0017, sem dado pessoal em nome de objeto, comentário, literal de consulta ou política, e com metadados e telemetria a confirmar ([`ti-29`](../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-29-metadados-e-telemetria)) 🧭; troca do CPF pelo identificador substituto dentro da função de extração, antes de o dlt receber a linha; camada bruta já mascarada; exclusão pela tabela de mapeamento; segredos no Secrets Manager; marts N0 e N1 por esquema; contrato que barra identificador direto no N1; validação de borda; log sem dado pessoal | [0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md), [0005](../decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md), [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md), [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md), [0017](../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md) | teste de log sem dado pessoal (gate de merge); teste de que o N1 não tem coluna de identificador direto; teste de soma N0 igual a N1 ([security design, seção 7](./security-design/acesso-segredos-e-logs.md#7-acesso-por-papel)) |
| 3. A extração nunca degrada o core | extração só da réplica de leitura, nunca do primário; snapshot noturno; captura de mudança só por gatilho | [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0007](../decisions/0007-processar-em-batch-diario-com-sql-serverless.md) | a extração da source 1 só aponta para a réplica, e o snapshot termina antes do horário comercial do core (gatilho da ADR 0006); a credencial da extração é de leitura e o security group só alcança a réplica ([documento de infraestrutura](./infrastructure-design/rede-e-chegada-dos-arquivos.md#credencial-da-extracao)), proposta a confirmar na implementação 🧭 |
| 4. O custo mensal cabe no teto | preço de São Paulo conferido onde há tabela oficial (réplica e banco de metadados são premissa 🧮); computação cobrada só enquanto roda (Snowflake por crédito e Fargate por hora), com [gatilho de custo](../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#gatilho-custo-120-creditos) de 120 créditos de uso do Snowflake por mês; sem licença paga nas ferramentas; base do Snowflake dimensionada na [linha do uso do Snowflake](./infrastructure-design/componentes-e-custo.md#premissa-uso-snowflake) do [documento de infraestrutura](./infrastructure-design/README.md) | [0004](../decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md) a [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md) | tabela de custo consolidado no [documento de infraestrutura](./infrastructure-design/README.md), conferida pela [regra de revisão do custo](./infrastructure-design/componentes-e-custo.md#revisao-do-custo) |
| 5. O sistema é operável por um engenheiro de dados mais o time atual | SQL como linguagem de transformação; Snowflake com um só warehouse XS para dimensionar, com um motor e um formato na camada tratada; dlt no lugar de código próprio de extração; tarefas em contêiner portáveis; componentes operados listados na seção 3 | [0006](../decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), [0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md), [0009](../decisions/0009-transformar-com-dbt-core.md), [0012](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md), [0017](../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md) | a coluna "Operado pelo time" da seção 3 e o gatilho de revisão da ADR 0008 (horas de operação por mês) |

A coluna "Operado pelo time" é o principal risco da [restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro). É o motivo de o MWAA continuar em aberto: o custo não o exclui, e a [ADR 0008](../decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) registra o ponto a reconfirmar.

## 7. Pontos em aberto

Só decisões de design. O que é detalhe de implementação fica fora deste documento.

- **Rede e chegada dos arquivos:** o acesso de leitura da página da carteira e os demais pontos de rede estão nos [pontos em aberto do documento de infraestrutura](./infrastructure-design/pontos-em-aberto.md#pontos-em-aberto-rede-e-chegada).
- **Consistência e mês fechado:** a gravação do par, sem transação sobre os dois modelos, está decidida no [`ti-34`](./lld/consistencia-mes-fechado.md#ti-34-gravacao-atomica-do-par), e o isolamento e a transação entre tabelas do Snowflake, no [`ti-25` da ADR 0017](../decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-25-isolamento-e-transacao). O prazo mínimo de uma revisão e a leitura do prefixo do N1 são premissas 🧭 nos [pontos em aberto do LLD](./lld/consistencia-mes-fechado.md#pontos-em-aberto).

## 8. Fontes

1. C4 model, [Diagrams](https://c4model.com/diagrams): níveis de diagrama (contexto, contêineres, componentes e código) e o diagrama de implantação. Site do autor do modelo.
2. Mermaid, [diagrama C4](https://mermaid.js.org/syntax/c4.html) e [sequenceDiagram](https://mermaid.js.org/syntax/sequenceDiagram.html): documentação oficial. O diagrama C4 é marcado como experimental, e o `sequenceDiagram` é a sintaxe usada nos fluxos.
3. GitHub Docs, [Creating diagrams](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/creating-diagrams): documentação oficial. Mermaid em bloco de código renderiza no GitHub.
4. Fonte retirada na versão 1.20, com a troca do Power BI pela página HTML ([ADR 0021](../decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md)). O número fica para a lista não ser renumerada.
5. dbt Docs, [configurações do Snowflake](https://docs.getdbt.com/reference/resource-configs/snowflake-configs), [estratégias incrementais](https://docs.getdbt.com/docs/build/incremental-strategy) e snapshots: documentação oficial, lida. Base da transformação no Snowflake, detalhada na [ADR 0009](../decisions/0009-transformar-com-dbt-core.md).
6. Soda Docs, v4, fonte de dados do Snowflake: pacote `soda-snowflake`. Great Expectations Docs, [`connect_to_data/sql_data`](https://docs.greatexpectations.io/docs/core/connect_to_data/sql_data/): Snowflake listado no Core 1.x, com a conexão pelo SQLAlchemy. A instalação vigente do Soda é o [`ti-35`](../decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-35-soda-snowflake-instalacao).

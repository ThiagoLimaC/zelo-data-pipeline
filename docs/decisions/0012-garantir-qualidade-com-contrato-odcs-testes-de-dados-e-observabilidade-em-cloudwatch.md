---
Status: Em vigor
Versão: 1.9
Atualizado em: 2026-12-06
---

# 0012. Garantir qualidade com contrato ODCS, testes de dados e observabilidade em CloudWatch

## Contexto e problema

A qualidade do dado e a saúde da execução têm três peças ligadas: o contrato de dados (o acordo sobre estrutura, semântica e dono), os testes de dados que rodam a cada carga (com quarentena e nível de aviso e de erro) e a observabilidade (logs, métricas, alertas e o painel que o time vê). As engineering guidelines descrevem o que cada uma garante e deixam o formato e as ferramentas para uma ADR ([guidelines, seção 4.4](../design/engineering-guidelines.md#44-contrato-teste-de-dados-e-teste-de-código)). A pergunta é: com que formato de contrato, que ferramentas de teste e que observabilidade o time sustenta isso?

## Forças da decisão

- Um mês fechado é sempre reproduzível ([restrição 1](../intention/business-context.md#restricao-mes-fechado-reproduzivel), [contexto de negócio, seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis)). A quarentena entra no que se reproduz ([guidelines, regra 12](../design/engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena)), e a regra de qualidade tem versão.
- Dado pessoal de bureau é minimizado e mascarado ([restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado)). A ordem é contrato, mascaramento e qualidade, e nenhum dado pessoal entra em log ([regras 6](../design/engineering-guidelines.md#regra-dado-pessoal-mascarado-na-borda) e [17](../design/engineering-guidelines.md#regra-log-sem-dado-pessoal)).
- Operável por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)), e custo dentro do teto ([restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto)).
- O time de dados é alertado até o fim do dia útil em que a source falha ou passa da data esperada (K8 e US10, [seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources)), e precisa ver, entre D+1 e D+5, o estado de cada source e do fechamento num painel de acesso por papel, sem acesso ao console da nuvem ([seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources)). A falha ou o atraso de source só era percebido no fechamento, e essa é a base da observabilidade na [ADR 0003](./0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md). Os prazos D+1 e D+5 são os da data desta decisão, e os vigentes estão na [seção 8.1](../intention/business-context.md#previa-gerencial-e-mes-fechado).
- O schema de parceiro muda sem aviso e a planilha do fundo muda de formato, o que justifica o contrato de dados (ADR 0003).
- Dado e processamento ficam no Brasil por padrão, e uma exceção exige ADR com trilha regulatória ([ADR 0004](./0004-manter-dado-e-processamento-no-brasil-por-padrao.md)).
- A transformação é dbt no Snowflake ([ADR 0009](./0009-transformar-com-dbt-core.md) e [ADR 0017](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md)), e a orquestração é Airflow, sem alerta de atraso nativo confiável ([ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)).
- As ferramentas ficam atrás de portas e adaptadores ([guidelines, seção 1.3](../design/engineering-guidelines.md#agnosticismo-de-ferramenta)).

## Opções consideradas

**Testes de dados.**

- **Opção 1: só os testes do dbt.** Os testes `unique`, `not_null`, `accepted_values` e `relationships`, com severidade de aviso e de erro (`warn_if` e `error_if`). O `store_failures` substitui as falhas a cada execução, então a quarentena precisa ser uma tabela própria, com inserção. Sem verificação de frescor, volume e reconciliação além do que o SQL de teste expressar.
- **Opção 2: testes do dbt mais Soda Core v4.** Licença Elastic License 2.0, que permite usar, copiar, modificar e criar derivados, e proíbe oferecer o software a terceiros como serviço hospedado, contornar chave de licença e remover avisos (o uso interno do projeto está dentro). A documentação da v4 traz contratos em YAML e uma fonte de dados para o Snowflake, pelo pacote `soda-snowflake`. O comando de instalação vigente e a versão atual da v4 ficam a conferir ([`ti-35`](#ti-35-soda-snowflake-instalacao)), porque outras páginas da v4 usam índices de pacote próprios. Os limiares usam `must_be` e variantes, com nível `fail` por padrão e `warn` como alternativa, e um segundo limiar (`additional`) permite os dois níveis na mesma métrica (a página registra a exigência de uma versão mínima do Soda Runner, a verificar para o Core). Não há quarentena nativa, e o histórico de resultados fica no Soda Cloud, pago.
- **Opção 3: testes do dbt mais Great Expectations Core.** Licença Apache-2.0, repositório sob a organização Fivetran. A documentação do GX Core 1.x lista o Snowflake entre as fontes SQL, e a conexão passa pelo SQLAlchemy: o `snowflake-sqlalchemy` 2.x pede SQLAlchemy 2.0.44 ou mais e Python 3.11 ou mais ([Snowflake, migração do SQLAlchemy](https://docs.snowflake.com/en/developer-guide/sqlalchemy/sqlalchemy-migrate)). Qual SQLAlchemy o GX oficial instala fica a conferir ([`ti-13`](#ti-13-gx-sqlalchemy2)).
- **Opção 4: pacotes do dbt (dbt-expectations, Elementary).** O dbt-expectations está sem manutenção, e o Elementary lista o Athena só nas integrações do plano de nuvem.

**Formato do contrato.**

- **Opção A: ODCS v3 (Open Data Contract Standard, da Bitol, YAML) como fonte única.** Padrão aberto (repositório sob Apache-2.0), cobre estrutura, qualidade, nível de serviço e dono. Nenhuma das ferramentas acima o importa de forma documentada, então o conversor é nosso.
- **Opção B: contrato definido só no código (esquema do dbt e esquema da validação de borda).** Sem conversor, mas o contrato fica espalhado em dois lugares e sem um formato que o produtor da source possa ler.

**Observabilidade e painel.**

- **Opção X: CloudWatch atrás de uma porta, mais Grafana de código aberto em contêiner em São Paulo.**
- **Opção Y: Power BI sobre as métricas.** Sem custo novo. O painel passa a depender do refresh agendado (8 por dia na capacidade compartilhada), dos modelos de BI e do Snowflake, que são justamente o que ele observa.
- **Opção Z: painéis nativos do CloudWatch.** O acesso passa pelo console da nuvem, que o fato da [seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources) exclui.
- **Opção W: Amazon Managed Grafana.** Não existe em São Paulo (a tabela oficial de preços lista só Estados Unidos, Europa e Ásia). Usá-lo exige uma exceção da ADR 0004 e a trilha regulatória, e nenhum fato do contexto a justifica.
- **Opção V: só alarmes, sem painel.** Não cumpre o fato da [seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources).

## Decisão

Opção escolhida: "Opção 2, Opção A e Opção X", com a Opção 3 admitida como segundo adaptador. Os dois serviços de teste ficam atrás da mesma porta "medir a qualidade". O Soda Core v4, com o pacote `soda-snowflake`, é o adaptador inicial sobre o Snowflake, o Great Expectations é admitido como segundo, e a escolha de qual roda em produção é confirmada na implementação do primeiro contrato, com medição.

- **Divisão dos testes:** os testes do dbt cobrem a estrutura dos modelos (unicidade, não nulo, valores aceitos, relações). O Soda Core v4 cobre volume, frescor, validade e reconciliação. O Great Expectations Core entra como adaptador alternativo da mesma porta se o Soda falhar nos pontos em aberto abaixo, ou se o time quiser comparar os dois.
- **Quarentena:** tabelas num esquema `TRANSIENT` próprio do Snowflake, com retenção de Time Travel 0, que guardam o registro já mascarado, a regra violada e a versão da regra ([guidelines, regra 12](../design/engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena)). O papel `ZELO_<ambiente>_QUALIDADE`, que o Soda usa, tem `INSERT`, `DELETE` e `SELECT` nas tabelas da quarentena: reexecutar a data refaz a partição, e o `DELETE` com `WHERE` e o `INSERT ... SELECT` pedem `SELECT`. Um papel separado, `ZELO_<ambiente>_ELIMINA_HMAC`, usado só no fechamento do mês e no reprocessamento, elimina o HMAC do campo omitido com `UPDATE` e `SELECT` ([security design, quarentena](../design/security-design/classificacao-e-mascaramento.md#quarentena-registro-mascarado)). O `UPDATE` vale para a tabela inteira, porque o Snowflake não tem `UPDATE` por coluna, e restringir o que ele altera ao HMAC fica com a tarefa que usa o papel. O limite de escrita vale por permissão, e não por imutabilidade física, porque a partição é regravada e o HMAC precisa ser eliminado. Nem o dbt nem o Soda fornecem isso. O esquema transitório existe por causa dessa eliminação: numa tabela permanente, o `UPDATE` que elimina o HMAC o deixaria no Time Travel (1 dia na edição Standard) e no fail-safe (7 dias, recuperável só pela Snowflake), o que deixaria o HMAC recuperável depois de eliminado, contra a intenção da eliminação no fechamento (o teto de 60 dias do security design não é o que decide, porque 37 dias mais 8 dias de recuperação ainda cabem nele). A tabela transitória não tem fail-safe e aceita retenção 0 ([Snowflake, tabelas temporárias e transitórias](https://docs.snowflake.com/en/user-guide/tables-temp-transient)). O custo é que uma exclusão por engano na quarentena não se desfaz pela Snowflake. A quarentena não se reconstrói, ela só se reprocessa, como o security design descreve: o registro com defeito de qualidade reprocessa a partir do próprio registro mascarado, e o campo omitido exige nova extração da source. A conferência da retenção está no [`ti-35`](#ti-35-soda-snowflake-instalacao) 🧭.
- **Autenticação:** o Soda e o Great Expectations entram no Snowflake pelo desenho de par de chaves de um usuário de serviço, decidido na [ADR 0009](./0009-transformar-com-dbt-core.md), com a passagem do segredo no [`ti-36`](./0009-transformar-com-dbt-core.md#ti-36-segredo-do-par-de-chaves) dela.
- **Contrato:** o ODCS v3 em YAML é a fonte única (subconjunto: estrutura, qualidade, nível de serviço e dono). Dele derivam a validação de borda (Pandera, licença MIT, sobre Polars, [ADR 0013](./0013-manipular-o-lote-da-extracao-em-polars.md); a coerção de tipo não está implementada para PyArrow) e o `contract: enforced` dos modelos do dbt (que vale para modelos, e não para sources, seeds ou snapshots, e só impõe `not_null`). O conversor do ODCS para os dois é código nosso. A versão do ODCS é fixada na implementação (o repositório indica a v3.1.0 e o site, a v3.2.0).
- **Observabilidade:** logs, métricas e alarmes passam por uma porta, com o CloudWatch como adaptador. O alerta de atraso é uma verificação própria da data esperada de cada source (P26), e não o SLA do Airflow. A verificação grava o estado de cada source na tabela de controle de sources, e a métrica de cada source e do fechamento é gerada a partir dessa tabela ([LLD](../design/lld/consistencia-mes-fechado.md#fonte-faltante)).
- **Painel:** Grafana de código aberto em contêiner em São Paulo, lendo o CloudWatch, com acesso por papel. A decisão não depende do Power BI, para que o painel de operação continue de pé quando o consumo ou o Snowflake falharem.
- **Desempate:** pela facilidade de troca, depois do filtro de custo e de operação. Os testes e o contrato ficam em YAML e SQL portáveis, e as portas isolam as ferramentas.

## Consequências

### Positivas

- O contrato é um arquivo que o dono da source consegue ler, e nele nascem as regras da validação de borda, do dbt e do Soda.
- Os testes cobrem estrutura (dbt) e dado vivo (Soda) sem exigir o Soda Cloud nem o GX.
- O alerta de atraso depende da data esperada do contexto, e não de um recurso do orquestrador que só avalia no fim da DAG.
- O painel atende o fato da [seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources) sem acesso ao console e sem exceção de residência.
- A porta de qualidade deixa o GX entrar sem mexer na regra de negócio.

### Negativas

- O conversor do ODCS é código nosso a manter: ele só existe porque nenhuma ferramenta lida o importa, e se o conversor falhar o contrato volta a ficar no código (opção B).
- O Soda Core v4 usa a licença Elastic 2.0, que não é de código aberto no sentido da OSI. O uso interno é permitido, e o risco é uma mudança futura de licença.
- A quarentena e o histórico de resultados dos testes são desenho nosso: o Soda mantém o histórico no serviço pago, e o `store_failures` do dbt sobrescreve.
- O Grafana de código aberto é mais um serviço que o time opera ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)), com autenticação por papel a configurar.
- Dois serviços de teste admitidos aumentam a superfície a manter, se os dois forem usados.
- O painel em Grafana custa mais que reaproveitar o Power BI. Se o teto apertar, o painel é a primeira linha a cortar, e o Power BI sobre as métricas é o recuo.

## Custo mensal

Preços conferidos na tabela oficial da AWS para São Paulo: alarme padrão do CloudWatch US$ 0,135 por mês, ingestão de log US$ 0,90 por GB, armazenamento de log US$ 0,0408 por GB; Fargate US$ 0,0696 por vCPU-hora e US$ 0,0076 por GB-hora. Câmbio de R$ 5,50 (valor da data desta decisão; o vigente está na [linha do câmbio](../design/infrastructure-design/componentes-e-custo.md#premissa-cambio) do documento de infraestrutura). Soda Core, dbt, Pandera e ODCS não têm licença paga, e a computação do Soda e do dbt no Snowflake entra nos 60 créditos por mês da [ADR 0017](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#custo-mensal), sem linha nova.

| Linha | Premissa 🧮 | v1 |
| --- | --- | --- |
| CloudWatch (alarmes, logs e armazenamento) | 20 alarmes e 20 GB de log por mês | R$ 118 |
| Grafana de código aberto no Fargate | 0,5 vCPU e 1 GB, 730 h | R$ 170 |
| **Total** | | **R$ 288** |

No v1 são ~0,10% do teto base e ~0,3% do conservador. Os tetos são os da data desta decisão, e os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma). O processador ARM leva o Grafana de R$ 170 a R$ 136. O prazo de retenção do log operacional não é fixado aqui: é de 5 anos (1827 dias), premissa 🧭 do security design ([ponto 13 da seção 9](../design/security-design/pontos-em-aberto.md#pontos-em-aberto)).

## Mais informações

- Fontes: [Soda, referência da linguagem de contratos](https://docs.soda.io/soda-v4/reference/contract-language-reference), o `LICENSE` do repositório do Soda Core, a documentação do dbt sobre testes e `store_failures`, a página do Open Data Contract Standard, e a página de preços do CloudWatch e do Managed Grafana, lidos durante a avaliação desta decisão. Para o Snowflake: a referência de contrato e de fonte Snowflake em [docs.soda.io](https://docs.soda.io), a página de [dados SQL do GX Core](https://docs.greatexpectations.io/docs/core/connect_to_data/sql_data/), a [migração do SQLAlchemy do Snowflake](https://docs.snowflake.com/en/developer-guide/sqlalchemy/sqlalchemy-migrate) e as páginas de [tabelas temporárias e transitórias](https://docs.snowflake.com/en/user-guide/tables-temp-transient), [fail-safe](https://docs.snowflake.com/en/user-guide/data-failsafe), [Time Travel](https://docs.snowflake.com/en/user-guide/data-time-travel) e [privilégios](https://docs.snowflake.com/en/user-guide/security-access-control-privileges), lidas no texto. A seção de tabelas dos privilégios veio em resumo 🧭.
- Pontos em aberto, a verificar na implementação do primeiro contrato: <a name="ti-11-soda-aviso-erro"></a>(1) o nível de aviso e de erro do Soda v4 no Core, e não só no Runner (parcial, verificado em 2026-11-25: o `failed_rows` usa o limiar padrão e falha com qualquer registro; em aberto, com gatilho no fechamento mensal, o aviso e o erro por limite); <a name="ti-12-odcs-para-soda"></a>(2) a conversão do ODCS para o contrato do Soda (verificado em 2026-11-25: o conversor passa no analisador do Soda, e o Soda leu `BRUTA_CONTRATOS` e `BRUTA_PARCELAS` no Snowflake real, com 4 de 4 regras nos contratos e uma regra reprovada em 1 linha das parcelas); <a name="ti-13-gx-sqlalchemy2"></a>(3) o GX 1.x com o SQLAlchemy 2 no Snowflake: conferir qual SQLAlchemy o GX oficial instala, contra o que o `snowflake-sqlalchemy` 2.x exige (SQLAlchemy 2.0.44 ou mais e Python 3.11 ou mais) (não medido na etapa 0, que usou só o Soda; o gatilho é a adoção do Great Expectations, na etapa 1); (4) a autenticação por papel do Grafana de código aberto, que é o [ponto 26 do security design](../design/security-design/pontos-em-aberto.md#pontos-em-aberto); <a name="ti-14-soda-redshift-instalacao"></a>(5) substituído pelo [`ti-35`](#ti-35-soda-snowflake-instalacao); <a name="ti-35-soda-snowflake-instalacao"></a>(6) `ti-35` 🧭: o comando de instalação vigente do `soda-snowflake` e o teste dele contra o Snowflake real, os `FUTURE GRANTS` no esquema transitório e a retenção 0 das tabelas dele. Parcial em 2026-11-25: o `soda-snowflake` leu as tabelas externas da bruta no Snowflake real, e o papel da quarentena passou a ter `INSERT`, `DELETE` e `SELECT`, e não só `INSERT`, porque reexecutar a data refaz a partição numa transação. Em aberto, com gatilho na etapa 1: os `FUTURE GRANTS` no esquema transitório e a retenção 0 das tabelas dele não foram conferidos. Fica também em aberto 🧭 se o mês corrente aceita o custo de a quarentena transitória não ter recuperação pela Snowflake: o registro com defeito de qualidade se refaz derivando de novo da bruta, caminho que o security design não descreve, e o campo omitido só se refaz extraindo de novo da source, com a consulta paga outra vez no bureau (K4).
- Gatilhos de revisão: o conversor do ODCS custar mais manutenção que o ganho (recuo para a opção B); a licença do Soda mudar; nenhum dos dois adaptadores (Soda e Great Expectations) funcionar contra o Snowflake real no teste do primeiro contrato, caso em que os testes do dbt (opção 1) cobrem a qualidade até a verificação; ou o teto apertar (corte do painel).
- Revisão de 2026-11-12 (migração para o Snowflake): o Soda Core v4 passa a usar o `soda-snowflake`, o Great Expectations segue como segundo adaptador, a quarentena vira esquema transitório com retenção 0, e entram os pontos `ti-35` e a nova redação do `ti-13`. Está no histórico do git.
- Revisão de 2026-12-06 (versão 1.9): os pontos `ti-11`, `ti-12`, `ti-13` e `ti-35` ganham o resultado da etapa 0, o que foi verificado e o que segue em aberto. A decisão sobre a qualidade não mudou.

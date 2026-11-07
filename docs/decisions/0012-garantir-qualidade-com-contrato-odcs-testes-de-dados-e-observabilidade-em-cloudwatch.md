---
Status: Em vigor
Versão: 1.7
Atualizado em: 2026-10-29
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
- A transformação é dbt no Redshift Serverless, e a orquestração é Airflow, sem alerta de atraso nativo confiável ([ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md)).
- As ferramentas ficam atrás de portas e adaptadores ([guidelines, seção 1.3](../design/engineering-guidelines.md#agnosticismo-de-ferramenta)).

## Opções consideradas

**Testes de dados.**

- **Opção 1: só os testes do dbt.** Os testes `unique`, `not_null`, `accepted_values` e `relationships`, com severidade de aviso e de erro (`warn_if` e `error_if`). O `store_failures` substitui as falhas a cada execução, então a quarentena precisa ser uma tabela própria, com inserção. Sem verificação de frescor, volume e reconciliação além do que o SQL de teste expressar.
- **Opção 2: testes do dbt mais Soda Core v4.** Licença Elastic License 2.0, que permite usar, copiar, modificar e criar derivados, e proíbe oferecer o software a terceiros como serviço hospedado, contornar chave de licença e remover avisos (o uso interno do projeto está dentro). O repositório traz o pacote `soda-athena` e contratos em YAML, e a documentação da v4 lista o pacote `soda-redshift` para o Redshift. O comando de instalação vigente fica a conferir, porque outras páginas da v4 usam índices de pacote próprios. Os limiares usam `must_be` e variantes, com nível `fail` por padrão e `warn` como alternativa, e um segundo limiar (`additional`) permite os dois níveis na mesma métrica (a página registra a exigência de uma versão mínima do Soda Runner, a verificar para o Core). Não há quarentena nativa, e o histórico de resultados fica no Soda Cloud, pago.
- **Opção 3: testes do dbt mais Great Expectations Core.** Licença Apache-2.0, repositório sob a organização Fivetran. A documentação atual (GX 1.24.0) não menciona Athena, e só a documentação legada 0.x o faz, então o suporte atual não está confirmado. A documentação do GX Core 1.x lista o Redshift entre as fontes SQL, e a compatibilidade com o SQLAlchemy 2 fica a conferir.
- **Opção 4: pacotes do dbt (dbt-expectations, Elementary).** O dbt-expectations está sem manutenção, e o Elementary lista o Athena só nas integrações do plano de nuvem.

**Formato do contrato.**

- **Opção A: ODCS v3 (Open Data Contract Standard, da Bitol, YAML) como fonte única.** Padrão aberto (repositório sob Apache-2.0), cobre estrutura, qualidade, nível de serviço e dono. Nenhuma das ferramentas acima o importa de forma documentada, então o conversor é nosso.
- **Opção B: contrato definido só no código (esquema do dbt e esquema da validação de borda).** Sem conversor, mas o contrato fica espalhado em dois lugares e sem um formato que o produtor da source possa ler.

**Observabilidade e painel.**

- **Opção X: CloudWatch atrás de uma porta, mais Grafana de código aberto em contêiner em São Paulo.**
- **Opção Y: Power BI sobre as métricas.** Sem custo novo. O painel passa a depender do refresh agendado (8 por dia na capacidade compartilhada), dos modelos de BI e do Redshift Serverless, que são justamente o que ele observa.
- **Opção Z: painéis nativos do CloudWatch.** O acesso passa pelo console da nuvem, que o fato da [seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources) exclui.
- **Opção W: Amazon Managed Grafana.** Não existe em São Paulo (a tabela oficial de preços lista só Estados Unidos, Europa e Ásia). Usá-lo exige uma exceção da ADR 0004 e a trilha regulatória, e nenhum fato do contexto a justifica.
- **Opção V: só alarmes, sem painel.** Não cumpre o fato da [seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources).

## Decisão

Opção escolhida: "Opção 2, Opção A e Opção X", com a Opção 3 admitida como segundo adaptador. Os dois serviços de teste ficam atrás da mesma porta "medir a qualidade". O Soda Core é o adaptador inicial, o Great Expectations é admitido como segundo, e a escolha de qual roda em produção é confirmada na implementação do primeiro contrato, com medição.

- **Divisão dos testes:** os testes do dbt cobrem a estrutura dos modelos (unicidade, não nulo, valores aceitos, relações). O Soda Core v4 cobre volume, frescor, validade e reconciliação. O Great Expectations Core entra como adaptador alternativo da mesma porta se o Soda falhar nos pontos em aberto abaixo, ou se o time quiser comparar os dois.
- **Quarentena:** tabelas num esquema próprio do Redshift, que guardam o registro já mascarado, a regra violada e a versão da regra ([guidelines, regra 12](../design/engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena)). O Soda tem só a permissão de inserção no esquema. Um papel separado, usado só no fechamento do mês e no reprocessamento, elimina o HMAC do campo omitido ([security design, quarentena](../design/security-design/classificacao-e-mascaramento.md#quarentena-registro-mascarado)). A inserção única vale por permissão, e não por imutabilidade física, porque o HMAC precisa ser eliminado. Nem o dbt nem o Soda fornecem isso.
- **Contrato:** o ODCS v3 em YAML é a fonte única (subconjunto: estrutura, qualidade, nível de serviço e dono). Dele derivam a validação de borda (Pandera, licença MIT, sobre Polars, [ADR 0013](./0013-manipular-o-lote-da-extracao-em-polars.md); a coerção de tipo não está implementada para PyArrow) e o `contract: enforced` dos modelos do dbt (que vale para modelos, e não para sources, seeds ou snapshots, e só impõe `not_null`). O conversor do ODCS para os dois é código nosso. A versão do ODCS é fixada na implementação (o repositório indica a v3.1.0 e o site, a v3.2.0).
- **Observabilidade:** logs, métricas e alarmes passam por uma porta, com o CloudWatch como adaptador. O alerta de atraso é uma verificação própria da data esperada de cada source (P26), e não o SLA do Airflow. A verificação grava o estado de cada source na tabela de controle de sources, e a métrica de cada source e do fechamento é gerada a partir dessa tabela ([LLD](../design/lld/consistencia-mes-fechado.md#fonte-faltante)).
- **Painel:** Grafana de código aberto em contêiner em São Paulo, lendo o CloudWatch, com acesso por papel. A decisão não depende do Power BI, para que o painel de operação continue de pé quando o consumo ou o Redshift falharem.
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

Preços conferidos na tabela oficial da AWS para São Paulo: alarme padrão do CloudWatch US$ 0,135 por mês, ingestão de log US$ 0,90 por GB, armazenamento de log US$ 0,0408 por GB; Fargate US$ 0,0696 por vCPU-hora e US$ 0,0076 por GB-hora. Câmbio de R$ 5,50 (valor da data desta decisão; o vigente está na [linha do câmbio](../design/infrastructure-design/componentes-e-custo.md#premissa-cambio) do documento de infraestrutura). Soda Core, dbt, Pandera e ODCS não têm licença paga.

| Linha | Premissa 🧮 | v1 |
| --- | --- | --- |
| CloudWatch (alarmes, logs e armazenamento) | 20 alarmes e 20 GB de log por mês | R$ 118 |
| Grafana de código aberto no Fargate | 0,5 vCPU e 1 GB, 730 h | R$ 170 |
| **Total** | | **R$ 288** |

No v1 são ~0,10% do teto base e ~0,3% do conservador. Os tetos são os da data desta decisão, e os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma). O processador ARM leva o Grafana de R$ 170 a R$ 136. O prazo de retenção do log operacional não é fixado aqui: é de 5 anos (1827 dias), premissa 🧭 do security design ([ponto 13 da seção 9](../design/security-design/pontos-em-aberto.md#pontos-em-aberto)).

## Mais informações

- Fontes: [Soda, referência da linguagem de contratos](https://docs.soda.io/soda-v4/reference/contract-language-reference), o `LICENSE` do repositório do Soda Core, a documentação do dbt sobre testes e `store_failures`, a página do Open Data Contract Standard, e a página de preços do CloudWatch e do Managed Grafana, lidos durante a avaliação desta decisão.
- Pontos em aberto, a verificar na implementação do primeiro contrato: <a name="ti-11-soda-aviso-erro"></a>(1) o nível de aviso e de erro do Soda v4 no Core, e não só no Runner; <a name="ti-12-odcs-para-soda"></a>(2) a conversão do ODCS para o contrato do Soda; <a name="ti-13-gx-sqlalchemy2"></a>(3) a compatibilidade do GX 1.x com o SQLAlchemy 2, já que o Redshift consta na documentação; (4) a autenticação por papel do Grafana de código aberto, que é o [ponto 26 do security design](../design/security-design/pontos-em-aberto.md#pontos-em-aberto); <a name="ti-14-soda-redshift-instalacao"></a>(5) o comando de instalação vigente do `soda-redshift` e o teste dele contra o Redshift real.
- Gatilhos de revisão: o conversor do ODCS custar mais manutenção que o ganho (recuo para a opção B); a licença do Soda mudar; nenhum dos dois adaptadores (Soda e Great Expectations) funcionar contra o Redshift real no teste do primeiro contrato, caso em que os testes do dbt (opção 1) cobrem a qualidade até a verificação; ou o teto apertar (corte do painel).

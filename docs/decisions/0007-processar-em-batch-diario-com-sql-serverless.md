---
Status: Em vigor
Versão: 1.4
Atualizado em: 2026-11-13
---

# 0007. Processar em batch diário, com SQL serverless

## Contexto e problema

O pipeline precisa decidir com que cadência o dado é processado e com que tipo de motor. A pergunta é: o contexto exige tempo real ou micro-batch, e o volume exige um cluster de processamento distribuído?

## Forças da decisão

- Nenhuma decisão do v1 exige frescor menor que um dia ([contexto de negócio, seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources), "Leitura"). A prévia gerencial sai em D+1, e o dado mais fresco pedido é "até o dia anterior" ([seção 8.2](../intention/business-context.md#82-frescor-por-decisão)). O prazo D+1 e as sources citadas nesta ADR são os da data desta decisão, e os vigentes estão na [seção 8.1](../intention/business-context.md#previa-gerencial-e-mes-fechado) e na [seção 7.1](../intention/business-context.md#71-universo-de-sources).
- Frescor de minutos só aparece no estágio 2, com fraude em conta e cartão (🧭), e é o argumento de negócio para um v2 de tempo real.
- A extração nunca degrada o core ([restrição 3](../intention/business-context.md#restricao-extracao-nao-degrada-core), [seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis)). Uma captura contínua do core é um componente a mais sobre um sistema que a restrição protege ([ADR 0006](./0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md)).
- Operável por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)) e custo dentro do teto ([restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto)): um cluster ou um job contínuo soma operação e custo fixo.
- O volume: ~269 GB brutos em 12 meses no v1 (P28, [seção 10](../intention/business-context.md#trajetoria-crescimento)). A camada tratada lida por execução é uma fração disso.
- A regra da [ADR 0003](./0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md): um padrão só entra se um fato do contexto o exige. Nenhum fato exige streaming nem processamento distribuído no v1.

## Opções consideradas

- **Opção 1: batch diário, com a transformação em SQL no motor serverless da camada tratada.** Uma execução por dia, depois da carga noturna. Sem cluster nem processo contínuo. A transformação escala com o motor de consulta, que cobra por crédito só enquanto o warehouse roda.
- **Opção 2: micro-batch (horário).** Dá dado mais fresco que o pedido por qualquer decisão, ao custo de 24 execuções por dia, mais leituras de snapshot e mais alertas a tratar.
- **Opção 3: streaming com captura de mudança do core.** A resposta ao frescor de minutos do estágio 2. Exige replicação lógica no core, um componente contínuo e o tratamento de ordem e de reprocessamento, sem fato do v1 que a peça.
- **Opção 4: batch diário com Spark (Glue, EMR ou Databricks).** Cobre volumes bem maiores. No Athena, o Apache Spark custa US$ 0,35 por DPU-hora em São Paulo (preço conferido), e um job só vale quando a transformação em SQL não cabe, o que nenhum número do v1 indica.

## Decisão

Opção escolhida: "Opção 1", porque o contexto não exige frescor menor que um dia, e a regra da ADR 0003 não admite streaming nem cluster sem fato que os peça.

- **Cadência:** uma execução diária depois da carga noturna das sources 1, 3 e 4, mais a carga semanal da source 5 e as mensais das sources 7 e 8, conforme o [calendário da seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources).
- **Motor:** SQL serverless sobre a camada tratada. A escolha do motor e da ferramenta de transformação fica nas decisões seguintes.
- **Evolução:** a captura de mudança (opção 3) e o micro-batch (opção 2) são caminhos de evolução, com os gatilhos abaixo, e não requisitos do v1.

## Consequências

### Positivas

- Uma execução por dia: um alerta, um log e uma reexecução por mês fechado a testar, sem processo contínuo.
- Não há cluster para dimensionar nem patchear, e a computação não é cobrada com o warehouse parado.
- O teste de reprodutibilidade de mês fechado reexecuta um batch determinístico, com a data de processamento como parâmetro ([guidelines, regra 1](../design/engineering-guidelines.md#regra-determinismo-idempotencia)).

### Negativas

- O dado nunca é mais fresco que o fechamento da noite anterior. Um fato novo que peça menos que um dia obriga a troca de modelo.
- Uma falha da execução noturna só é percebida depois dela, e a recuperação é a reexecução do dia, dentro da janela da prévia gerencial (D+1).
- A transformação em SQL fica presa ao motor (dialeto e limites), e a troca de motor tem custo.

## Custo mensal

Esta decisão não tem linha própria. A computação da execução diária está nas decisões de orquestração e de consulta, e o armazenamento está na decisão de plataforma. Se o Apache Spark do Athena substituísse a transformação em SQL, uma execução de 20 DPU por 1 hora por dia custaria 20 × 1 × 30 × US$ 0,35 = US$ 210, ou R$ 1.155 por mês (preço conferido de São Paulo, câmbio de R$ 5,50, premissa 🧮 de DPU e de duração), contra o SQL no Snowflake Standard de ~R$ 1.045 por mês (premissa 🧮 de 60 horas em XS, 60 créditos e 100 GB, da [ADR 0017](./0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md)). Câmbio, créditos e armazenamento são os da data desta revisão, e os vigentes estão na [linha do câmbio](../design/infrastructure-design/componentes-e-custo.md#premissa-cambio) e na [linha do uso do Snowflake](../design/infrastructure-design/componentes-e-custo.md#premissa-uso-snowflake) do documento de infraestrutura. Esse é o motivo de a opção 4 não entrar sem um fato que a peça.

## Mais informações

- Gatilhos de revisão: (1) uma decisão de negócio com frescor menor que um dia (hoje só o estágio 2, com fraude em tempo real); (2) o snapshot noturno da source 1 não terminar antes do horário comercial do core, o que aponta para a captura de mudança ([ADR 0006](./0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md), opção C); (3) a transformação em SQL não caber na janela entre a carga noturna e a prévia, caso em que o Spark volta à mesa.
- A duração real da execução diária no v1 não foi medida e vira issue de implementação.
- Revisão de 2026-11-13: a comparação de custo do SQL passa a usar o Snowflake, com o uso lido na linha do documento de infraestrutura. A decisão não muda.

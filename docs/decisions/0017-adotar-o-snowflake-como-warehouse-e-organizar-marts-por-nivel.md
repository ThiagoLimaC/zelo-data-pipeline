---
Status: Em vigor
Versão: 1.6
Atualizado em: 2026-12-29
---

# 0017. Adotar o Snowflake como warehouse e organizar os marts por nível de acesso

## Contexto e problema

Esta ADR substitui a [ADR 0010](./0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md), que escolheu o Redshift Serverless e fica Depreciada. A 0010 continua sendo a fonte dos valores datados do Redshift e do Athena citados abaixo. Esta ADR herda por inteiro o que a 0010 decidia (o motor, os marts N0 e N1 e o consumo) e não depende de ler a antiga.

O que mudou é a conta em que o pipeline roda. A conta de portfólio não tem o Redshift, e o pipeline roda uma vez, sobre dado sintético, em uma janela de até 2 horas. A pergunta é: que warehouse entra no fluxo principal nessa conta, e como os marts respeitam os níveis de acesso a dado pessoal?

A [ADR 0003](./0003-admitir-padrao-de-arquitetura-so-com-fato-do-contexto.md) exige um fato do contexto para admitir o padrão. O consumo é pequeno e é premissa de negócio escrita antes da escolha: 12 usuários nominais no v1, com 25% ativos no pico, ou seja, 3 simultâneos (P29 e P30, [premissas numeradas do contexto de negócio](../intention/business-context.md#premissas-numeradas)).

## Forças da decisão

- Um contrato e suas parcelas fecham juntos ([engineering guidelines, unidade de consistência](../design/engineering-guidelines.md#unidade-de-consistencia)). É o fato do contexto que a regra da ADR 0003 pede: a garantia entre as duas tabelas é transação, e o commit do Iceberg é por tabela.
- A conta de portfólio não tem o Redshift (premissa do desenvolvedor), então o motor precisa existir fora dela e ficar atrás de porta.
- O custo cabe no teto ([restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto)). O teto base é de ~R$ 301 mil por mês e o conservador, de ~R$ 95 mil, no total da plataforma (valores da data desta decisão; os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma)).
- Dado pessoal é minimizado e mascarado ([restrição 2](../intention/business-context.md#restricao-dado-bureau-minimizado-mascarado)), e o acesso é por nível: N0 (agregado) para CFO, Parcerias e Compliance, e N1 (por contrato, com identificador substituto) para Risco, Controladoria, Cobrança e Time de dados ([níveis de acesso do security design](../design/security-design/acesso-segredos-e-logs.md#71-níveis-de-acesso)).
- Operável por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)): um motor reduz a lista de componentes que o time opera e deixa o acesso por nível numa superfície só. O consumo é a página HTML estática do N0, decidida na [ADR 0021](./0021-consumir-a-carteira-em-pagina-html-estatica.md).
- A camada tratada é tabela nativa do motor ([ADR 0005](./0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md)), a transformação é dbt ([ADR 0009](./0009-transformar-com-dbt-core.md)), e o processamento é batch diário ([ADR 0007](./0007-processar-em-batch-diario-com-sql-serverless.md)).
- Nenhuma decisão do v1 exige frescor menor que um dia ([calendário de entrega esperado](../intention/business-context.md#calendario-entrega-esperado-sources)), então o consumo não pede consulta interativa em tempo real.
- Dado e processamento ficam no Brasil por padrão ([ADR 0004](./0004-manter-dado-e-processamento-no-brasil-por-padrao.md)), e a ferramenta fica atrás de porta, com troca barata ([guidelines, agnosticismo de ferramenta](../design/engineering-guidelines.md#agnosticismo-de-ferramenta)).

## Opções consideradas

Preços em dólar, câmbio de R$ 5,50, para o mesmo uso: 60 horas por mês de computação e 100 GB armazenados, a premissa de 12 meses do v1 🧮 (a [linha do câmbio](../design/infrastructure-design/componentes-e-custo.md#premissa-cambio) do documento de infraestrutura é a dona do câmbio). O Snowflake usa o tamanho XS, que consome 1 crédito por hora (tabela de créditos por tamanho da geração 1), ou seja, 60 créditos por mês.

| Opção | US$ por mês | R$ por mês |
| --- | --- | --- |
| Snowflake Standard (US$ 3,10 por crédito, 60 créditos, 100 GB a US$ 40,50 por TB, conferido em São Paulo) | 190,05 | 1.045 |
| Snowflake Enterprise (US$ 4,65 por crédito, 60 créditos, 100 GB a US$ 40,50 por TB, conferido em São Paulo) | 283,05 | 1.557 |
| Redshift Serverless (valor datado da ADR 0010: 4 RPU a US$ 0,5976 por RPU-hora em São Paulo) | 147,72 | 812 |
| Athena (valor datado da ADR 0010: US$ 9 por TB lido, 10 TB por mês 🧮) | 90,00 | 495 |

O preço do crédito e o do armazenamento do Snowflake vêm da Service Consumption Table de 2026-11-09, lida direto. Os valores do Redshift e do Athena são os da data da ADR 0010 e não são atualizados aqui.

- **Opção 1: Snowflake Standard em São Paulo, XS.** Warehouse gerenciado, com transação entre tabelas nativas e preço por crédito. Custa um fornecedor fora da AWS, com autenticação nova, e depende de a residência dos metadados e da telemetria ser aceitável (premissa abaixo). Não traz política por linha nem viagem no tempo longa, que o desenho não exige.
- **Opção 2: Snowflake Enterprise.** Acrescenta política por linha e viagem no tempo longa, por R$ 512 a mais por mês no mesmo uso. O desenho usa `GRANT` por esquema, descartou a política por linha ([security design](../design/security-design/acesso-segredos-e-logs.md#71-níveis-de-acesso)) e congela o mês fechado como cópia imutável ([ADR 0011](./0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md)), então não paga o que não usa. O mapa de edições foi lido por resumo da [página de edições](https://docs.snowflake.com/en/user-guide/intro-editions) 🧭.
- **Opção 3: Redshift Serverless.** Era a escolha da ADR 0010, com a transação entre tabelas vinda do motor. Fica descartado porque a conta de portfólio não o tem.
- **Opção 4: manter o Athena e o warehouse só por gatilho.** Custa menos e não cobra parado, mas não tem transação entre tabelas e deixa a atomicidade entre contrato e parcelas numa regra do projeto, e o HLD já decidiu colocar o warehouse no fluxo.

Outros warehouses não foram pesquisados.

## Decisão

Opção escolhida: "Opção 1", o **Snowflake na edição Standard, em São Paulo, com um warehouse XS**, como warehouse do fluxo principal, com a camada tratada e os marts N0 e N1 em tabelas nativas dele. Ela cumpre o fato "contrato e parcelas fecham juntos" com transação do motor numa conta sem Redshift (o que o Athena não faz), e custa menos que a Enterprise sem perder nada que o desenho use.

**Fato justificador, em dois níveis.** O padrão "warehouse no fluxo" segue pelo fato "contrato e parcelas fecham juntos" ([unidade de consistência](../design/engineering-guidelines.md#unidade-de-consistencia)), que o Snowflake cumpre com transação em tabelas nativas, em isolamento READ COMMITTED segundo a [documentação de transações](https://docs.snowflake.com/en/sql-reference/transactions) (verificado em 2026-11-18, no [ponto de isolamento](#ti-25-isolamento-e-transacao)). O motor é escolhido pela restrição da conta de portfólio, sem Redshift. A decisão é preventiva: o teste de invariante entre as duas tabelas nunca falhou, e o projeto ainda não tem medição que o contradiga. A [restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro) entra como reforço, e não como motivo principal. O formato Iceberg com catálogo do Snowflake fica com a revisão da ADR 0005.

**Papel do Athena.** Sai do fluxo, como na ADR 0010. Um motor reduz a lista de componentes operados e deixa o acesso por nível numa única superfície. O Athena como consulta ad hoc somente leitura sobre a camada tratada fica descartado por ora: seria um segundo motor e um caminho de acesso à camada tratada fora dos esquemas N0 e N1. A reabertura dele está ligada ao gatilho de custo.

**Motor atrás de porta.** O motor é o adaptador de uma porta "consultar a camada tratada e publicar o mart". Trocar de motor é trocar de adaptador do dbt e rever o dialeto, e a camada bruta em Parquet mais o SQL do dbt preservam a portabilidade. A leitura da camada bruta pelo Snowflake é por tabela externa direto sobre o S3, sem catálogo do Glue, e a pesquisa de partição por data fica com a revisão das ADRs 0005 e 0009 🧭.

**Residência, premissa sem exceção da ADR 0004.** O dado de negócio fica no S3 e no Snowflake em `sa-east-1`, e nenhum dado pessoal entra em nome de objeto, comentário, literal de consulta ou definição de política, porque a [documentação de metadados](https://docs.snowflake.com/en/sql-reference/metadata) diz que esses campos podem ser processados fora da região. A [lista de regiões](https://docs.snowflake.com/en/user-guide/intro-regions) foi lida direto. A telemetria global do Snowflake só foi achada em blog e em página institucional (busca), e a confirmação com a Snowflake e com Compliance está no [ponto em aberto de metadados e telemetria](#ti-29-metadados-e-telemetria). A ADR 0004 não muda. Fica descartada a exceção já carregada com a trilha regulatória ([Res. CMN 4.893](../normas.md#resolução-cmn-4893-res-cmn-4893) e art. 33 da [LGPD](../normas.md#lei-geral-de-proteção-de-dados-lgpd)), porque ninguém confirmou transferência de dado para fora do Brasil. Se a confirmação disser o contrário, abre-se a exceção por uma ADR própria.

**Gatilhos para reabrir a escolha** (valores escritos antes da medição, avaliados na escala do v1 🧮). Cada gatilho da ADR 0010 aparece com o destino dele:

| Gatilho anterior (ADR 0010) | Destino | Motivo |
| --- | --- | --- |
| <a name="gatilho-custo-120-creditos"></a>Custo: mais de 120 horas de uso do Redshift por mês | Reescrito | Passa a ser mais de 120 créditos de computação por mês, o dobro dos 60 créditos da base, o que dá R$ 2.046 de computação (120 créditos a US$ 3,10, câmbio de R$ 5,50), valor da data desta decisão. Ao disparar, reabre também o Athena como leitura ad hoc |
| Latência: p95 acima de 20 s | Mantido | Mesmo valor, na consulta da tarefa que gera a página da prévia gerencial, em três dias seguidos. Cobre também a falta de capacidade do warehouse XS |
| Concorrência: 16 consultas DML simultâneas | Removido | Dependia da cota do Athena, que sai do fluxo |
| Governança: política por linha em uma tabela só | Resolvido | Segue descartada pelo security design. A convenção de um mart por nível continua |
| Consistência: teste de invariante falhar | Resolvido | O motor tem a transação entre tabelas, e o pipeline não a usa para o par: a ordem do dbt e um teste em `error` o protegem antes dos marts ([LLD](../design/lld/consistencia-mes-fechado.md#gravacao-atomica)) |
| Capacidade da base: mais de 100 colunas ou 64 GB de memória | Removido | Era do Redshift de 4 RPU. O gatilho de latência cobre a falta de capacidade, e a conferência do esquema real contra os limites do Snowflake é o [ponto em aberto do XS e do esquema](#ti-26-xs-e-esquema) |
| (novo) Edição | Criado | Política por linha ou viagem no tempo longa virar exigência reabre a escolha da edição Enterprise |

Esta decisão só registra a escolha e os gatilhos. Não há gatilho de dimensionamento (XS para Small), porque ele repetiria o de latência sem medida nova. A medição real (uso, latência, créditos) vira issue de implementação.

**Marts N0 e N1 como convenção.**

- Há dois marts: N0 (agregado, sem dado pessoal) e N1 (por contrato, com identificador substituto e quase-identificadores generalizados). O N0 é derivado do N1.
- Teste de dados: a soma do N0 é igual à soma do N1 por unidade de consistência. O contrato de dados do N1 barra qualquer coluna de identificador direto.
- A permissão é por esquema (um para cada nível), com `GRANT` para o papel humano que a matriz do security design autoriza. Os nomes dos [esquemas](../design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#nomes-dos-esquemas) e dos [papéis do Snowflake](../design/security-design/acesso-segredos-e-logs.md#papeis-e-usuario-do-snowflake) estão nos documentos donos. A autenticação do dbt no Snowflake (par de chaves) e o segredo dela tocam as [ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md) e ADR 0009, e ficam no [ponto em aberto de autenticação](#ti-31-autenticacao-do-dbt-e-segredo) 🧭.

**Consumo.** A [ADR 0021](./0021-consumir-a-carteira-em-pagina-html-estatica.md) é a dona do consumo e substitui o que esta ADR dizia até a versão 1.4 (Power BI em modo de importação, com o Excel sobre o modelo dele). Em resumo, uma tarefa do DAG gera uma página HTML estática só do N0 e a grava no S3, e o N1 segue por `GRANT` no próprio Snowflake. O modo DirectQuery, o gateway e a licença de Power BI e de Excel saem, e o `ti-30` fecha como não necessário.

## Consequências

### Positivas

- Contrato e parcelas ficam no mesmo motor, e o motor oferece a atomicidade entre elas. O pipeline não a usa hoje, e a proteção do par é regra do projeto ([LLD](../design/lld/consistencia-mes-fechado.md#gravacao-atomica)).
- Um motor e uma superfície de acesso por nível, sem compactação de Iceberg nem consulta paralela para o time operar.
- A conta de portfólio não precisa do Redshift, e a computação cobra por crédito só enquanto o warehouse roda.
- Dois marts por nível dão a separação do security design sem política por linha ou por atributo, que o security design descartou para o time pequeno.
- O consumo em página estática tira a carga de consulta dos usuários e a põe numa tarefa do batch, sem host novo ([ADR 0021](./0021-consumir-a-carteira-em-pagina-html-estatica.md)).
- O custo continua dentro dos dois tetos.

### Negativas

- Fornecedor fora da AWS, com autenticação nova, e a residência de metadados e telemetria depende de uma premissa que ainda não foi confirmada.
- O custo parado deixa de ser zero: há armazenamento cobrado por TB, e a linha do motor sobe de R$ 812 (Redshift, valor da ADR 0010) para R$ 1.045 no v1.
- A edição Standard não tem política por linha nem viagem no tempo longa. Se uma delas virar exigência, o custo sobe para o da Enterprise (R$ 1.557).
- O histórico e o merge ficam presos ao Snowflake. A portabilidade depende de a camada bruta em Parquet estar íntegra e de o SQL do dbt ser reexecutável em outro dialeto.
- Dois marts duplicam o dado derivado e exigem o teste de soma para não divergirem.

## Custo mensal

Preço do crédito (US$ 3,10) e do armazenamento (US$ 40,50 por TB) conferidos na Service Consumption Table da Snowflake de 2026-11-09 para São Paulo. A tabela de créditos por tamanho lida é a da geração 1.

| | v1 |
| --- | --- |
| Snowflake Standard (XS, 60 créditos por mês, 100 GB da camada tratada em 12 meses 🧮) | **R$ 1.045** |
| Snowflake Enterprise, se a edição for reaberta | R$ 1.557 |

No v1 são ~0,35% do teto base e ~1,1% do conservador. Os tetos e os valores de uso são os da data desta decisão, e os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma) e no [documento de infraestrutura](../design/infrastructure-design/README.md). As 60 horas são cerca de 2 horas por dia de batch e consulta, e os 120 créditos do gatilho de custo são a sensibilidade.

## Mais informações

- Fontes: Service Consumption Table da Snowflake de 2026-11-09 (PDF, lido direto); documentação do Snowflake sobre [metadados](https://docs.snowflake.com/en/sql-reference/metadata), [regiões](https://docs.snowflake.com/en/user-guide/intro-regions) e [transações](https://docs.snowflake.com/en/sql-reference/transactions) (lidas direto); mapa de [edições](https://docs.snowflake.com/en/user-guide/intro-editions) (lido por resumo da página 🧭).
- Gatilho de revisão desta ADR: qualquer um dos gatilhos acima.
- Pontos em aberto, a verificar na implementação:
  - <a name="ti-25-isolamento-e-transacao"></a>**Isolamento e transação entre tabelas:** confirmar READ COMMITTED e a transação de contrato e parcelas em tabelas nativas, no ponto de teste do [LLD de consistência e mês fechado](../design/lld/consistencia-mes-fechado.md#ti-34-gravacao-atomica-do-par) (`ti-34`). Verificado em 2026-11-18, em duas sessões na conta real: o leitor não vê o par antes do `COMMIT` (0 contratos e 0 parcelas, depois 1 e 2), o `ROLLBACK` desfaz o par inteiro, e dois `SELECT` separados na mesma transação de leitura veem estados diferentes (contratos 1, depois parcelas 3), enquanto um `JOIN` numa só query vê estado consistente. O par se lê numa query só. O pipeline não usa essa transação para gravar o par ([`ti-34`](../design/lld/consistencia-mes-fechado.md#ti-34-gravacao-atomica-do-par)).
  - <a name="ti-26-xs-e-esquema"></a>**XS e esquema:** conferir o tamanho XS e o esquema real de contratos e parcelas contra os limites do Snowflake. Verificado em 2026-11-18: o warehouse é X-Small, de 1 cluster, com `auto_suspend` de 60 s; as tabelas de contratos (14 colunas) e de parcelas (8) são criadas sem erro; a carga de 1,5 milhão de contratos e 9 milhões de parcelas levou 1,23 s e 4,2 s; o `JOIN` com agregação sobre as 9 milhões de parcelas levou 523 ms, sem spill local nem remoto. O spill se mediu por `SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY`, porque a coluna não existe no `INFORMATION_SCHEMA`. O limite de colunas não tem número oficial lido: o teste só mostra que a criação não falha. O esquema do teste não tinha o identificador substituto nem as colunas de versão do `int`, e o teste se refaz quando o `int` existir.
  - <a name="ti-27-edicoes-em-sao-paulo"></a>**Edições em São Paulo:** confirmar que a edição Standard está disponível na região, já que o mapa de edições foi lido por resumo. Informado pelo desenvolvedor em 2026-11-25: a conta em `AWS_SA_EAST_1` usa a edição Standard, e SQL, tabelas e dbt funcionam nela. Não foi conferido na página de edições do Snowflake nem no console. A conta trial nova, aberta em 2026-12-15, manteve a região `AWS_SA_EAST_1` e a edição Standard, também sem conferência no console.
  - <a name="ti-28-trial"></a>**Trial:** conferir região, crédito e edição do trial de 30 dias. Verificado em 2026-11-25: a região das contas usadas no fluxo é `AWS_SA_EAST_1`, como mostra o teste real do fluxo sintético. Fechado como não necessário em 2026-12-16, por decisão do desenvolvedor: o crédito e a edição do trial não serão medidos. O primeiro trial venceu, e a conta nova, aberta em 2026-12-15, manteve a região `AWS_SA_EAST_1` e a edição Standard.
  - <a name="ti-29-metadados-e-telemetria"></a>**Metadados e telemetria:** confirmar com a Snowflake e com Compliance que metadados e telemetria ficam em `sa-east-1`, ou que a premissa de residência basta. Não medido na etapa 0: a confirmação com a Snowflake e com Compliance não aconteceu. O gatilho é o primeiro dado real, na etapa 1.
  - <a name="ti-30-gateway-do-power-bi"></a>**Gateway do Power BI:** confirmar se o refresh agendado do conector do Snowflake exige gateway. Fechado como não necessário em 2026-12-16, por decisão do desenvolvedor: o consumo trocou o Power BI pela página HTML da [ADR 0021](./0021-consumir-a-carteira-em-pagina-html-estatica.md), então não há refresh nem gateway.
  - <a name="ti-31-autenticacao-do-dbt-e-segredo"></a>**Autenticação do dbt e segredo:** a [ADR 0009](./0009-transformar-com-dbt-core.md) decide o par de chaves de um usuário de serviço do dbt, e a passagem do segredo (guarda, rotação e entrega ao contêiner) está no [`ti-36`](./0009-transformar-com-dbt-core.md#ti-36-segredo-do-par-de-chaves) dela, com ponteiro à [ADR 0008](./0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md). Verificado em 2026-11-18 e 2026-11-25: a tarefa do Airflow autenticou no Snowflake com a chave do bloco `secrets` do ECS e o dbt rodou com o par de chaves; o que sobra em aberto é a rotação, no `ti-36`.
- Substituição da ADR 0010: a [ADR 0010](./0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md) escolhia o Redshift Serverless. Está no histórico do git.
- Revisão de 2026-11-12 (adaptação das ADRs 0009 e 0012): os pontos `ti-25` e `ti-31` passam a apontar as decisões que os fecham.
- Revisão de 2026-12-06 (versão 1.3): os pontos `ti-25`, `ti-26`, `ti-27`, `ti-28`, `ti-29` e `ti-31` ganham o resultado da etapa 0, o que foi verificado e o que não foi medido. A decisão sobre o warehouse não mudou.
- Revisão de 2026-12-16 (versão 1.4): o ponto `ti-28` fecha como não necessário, e o `ti-27` registra que a conta trial nova manteve a região e a edição. A decisão sobre o warehouse não mudou.
- Revisão de 2026-12-16 (versão 1.5): o trecho "Consumo" passa para a [ADR 0021](./0021-consumir-a-carteira-em-pagina-html-estatica.md), a página HTML estática no lugar do Power BI e do Excel, e o `ti-30` fecha como não necessário. A decisão sobre o warehouse não mudou.
- Revisão de 2026-12-29 (versão 1.6): o par contrato e parcelas passa a ser protegido pela ordem do dbt e por teste, sem transação sobre os dois modelos. A decisão sobre o warehouse não mudou.

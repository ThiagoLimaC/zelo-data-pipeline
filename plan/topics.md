---
Status: Em vigor
Versão: 1.3
Atualizado em: 2026-12-16
---

# Tópicos: ficha de cada etapa

> **Escopo:** guarda a ficha de cada etapa do [plano global](./plano-global.md), uma seção por etapa, e a tabela resumida das tarefas dela. O detalhe de cada tarefa (escopo, pronto e rastro) está em [`tarefas.md`](./tarefas.md). O método (níveis, pronto, tarefa errada) está na [metodologia](./metodologia.md), e os termos seguem o [glossário](../docs/glossario.md). Este arquivo não decide design: cada seção aponta para o dono. Tem as seções das etapas 0 e 1: a de cada etapa seguinte nasce quando a anterior fecha.

## Regras do arquivo

- **Uma seção por etapa.** Cada seção é a ficha de uma etapa e nasce quando a etapa anterior fecha, junto com a milestone do GitHub (etapa, tópico e milestone são 1 para 1 para 1).
- **Sem estado.** Este arquivo não diz se uma etapa ou uma tarefa está aberta, em andamento ou concluída. O estado de cada épico mora no diário dele, em [`registry-plan/`](./registry-plan/TEMPLATE.md), e a visão da etapa vem da milestone.
- **Só o fato de planejamento.** A ficha guarda o que a etapa promete. O que mudou depois fica nos "Desvios" do diário, e mudar o "Pronto da etapa" para o trabalho e abre uma sessão curta de design ([disjuntor](./metodologia.md#tarefa-errada)).
- **Citação.** A ficha cita `docs/` por link com âncora, e `docs/` não cita este arquivo ([política de referências cruzadas](../docs/referencias-cruzadas.md#3-como-citar)).
- **Tarefa é épico.** A tabela resumida lista as tarefas da etapa, e o detalhe de cada uma fica em `tarefas.md`. Etapas de source 1, 2 e 3 trazem cinco tarefas, uma por camada ([molde de cinco épicos](./metodologia.md#molde-de-cinco-epicos)).

## Molde da ficha de uma etapa

Copie o bloco abaixo ao abrir a etapa. A seção "Pontos de medição" traz a medida e o roteiro dos pontos `ti-` que o [plano global](./plano-global.md#pontos-ti) atribui à etapa, e o "Pronto da etapa" inclui o consumível e, numa etapa de source, o [pronto de uma fatia](./plano-global.md#pronto-de-uma-fatia).

```markdown
## Etapa <N>: <nome>

**Milestone:** <nome da milestone e prazo, ou "prazo definido ao abrir a etapa">.
**Tempo gasto:** <preenchido quando a etapa fecha>.

### Objetivo e fatia
<o que a etapa constrói e a fatia vertical que ela entrega>

### Componentes
<componentes do HLD que a etapa toca, com link com âncora>

### Contratos e dados
<contratos de dados e dados usados, com link com âncora>

### Pontos de medição
<para cada ponto `ti-` da etapa: o link com âncora, o que medir e como>

### Pronto da etapa
<critérios verificáveis por comando, teste ou gate, o consumível e, numa etapa de source, o pronto de uma fatia>

### Fora de escopo
<o que a etapa não faz e quando entra>

### Tarefas

| Tarefa | Título | Épico | Camada |
| --- | --- | --- | --- |
| T<n> | <título curto> | <link da issue-mãe> | <fonte e contrato, extração, qualidade, dbt, DAG e prova da fatia> |
```

<a name="etapa-0"></a>
## Etapa 0: base e esqueleto

**Milestone:** uma só para a etapa (tópico, etapa e milestone são 1 para 1 para 1), de 2026-11-09 a 2026-11-20, valor inicial a revisar quando a T9 abrir ([prazo e justificativa](./plano-global.md#milestones)).
**Tempo gasto:** de 2026-11-09 a 2026-12-06, 28 dias de calendário, contra 12 dias planejados (os dois períodos contam os extremos); as horas de trabalho não foram medidas.

<a name="etapa-0-objetivo-e-fatia"></a>
### Objetivo e fatia

Montar a base que todas as etapas usam e provar, na AWS e no Snowflake, um fluxo sintético completo: a borda, a camada bruta, a tratada, um mart e o mês fechado, com reexecução que dá diferença zero. A fatia é vertical e usa dado sintético de semente fixa, sem source real. A etapa não atende user story: entrega a base e o esqueleto, e o que o negócio confere é o resultado do fluxo sintético.

Por que o fluxo vai à AWS e ao Snowflake desde já: o design marca vários pontos como a confirmar em ambiente real, e só o esqueleto na AWS e no Snowflake os exercita cedo. A IA escreve o código e os testes, e age na nuvem do projeto só nos termos da [matriz de ação por ambiente](../docs/design/engineering-guidelines.md#limites-da-ia).

A camada de prompt (o [`prompt.md`](./prompt.md), a linha do fluxo no `CLAUDE.md`, os hooks e as permissões) é preparada com o plano global. O desenvolvedor instala os hooks e o `settings.json` antes da primeira tarefa, e a camada não é tarefa desta etapa. Os dois subagentes ficam para depois de definidos ([itens adiados](./plano-global.md#itens-adiados)).

<a name="etapa-0-componentes"></a>
### Componentes

Todos em versão mínima, a ampliar nas etapas seguintes. O dono do desenho é o [HLD](../docs/design/system-design-hld.md#3-contêineres) e o [documento de infraestrutura](../docs/design/infrastructure-design/componentes-e-custo.md#componentes).

| Componente | O que a etapa constrói |
| --- | --- |
| Rede e região | VPC única em us-east-2 (Ohio, [ADR 0018](../docs/decisions/0018-fixar-us-east-2-como-regiao-da-etapa-0-no-portfolio.md#decisão)), sub-redes pública e privada, NAT ([ambientes](../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes)) |
| Armazenamento | buckets de entrada (pouso, sem Object Lock), da camada bruta e do mês fechado (estes com Object Lock) ([ADR 0005](../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#decisão), [ADR 0014](../docs/decisions/0014-receber-arquivos-das-sources-5-7-8-em-bucket-de-pouso-com-expiracao.md#decisão)) |
| Segredos e observabilidade | Secrets Manager e CloudWatch com o log estruturado ([ADR 0008](../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão), [ADR 0012](../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#decisão)) |
| Orquestração | Airflow em contêiner próprio, com o banco de metadados, passando a data de processamento ([ADR 0007](../docs/decisions/0007-processar-em-batch-diario-com-sql-serverless.md#decisão), [ADR 0008](../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão)) |
| Camada tratada e marts | Snowflake (warehouse XS), um esquema por nível de acesso ([ADR 0017](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#decisão)) |
| Transformação | dbt Core com versão fixada ([ADR 0009](../docs/decisions/0009-transformar-com-dbt-core.md#decisão)) |
| Mapa de identificadores | guarda a correspondência entre o identificador e o original mascarado, com acesso restrito, no bucket `mapa` do S3 ([HLD](../docs/design/system-design-hld.md#3-contêineres)) |
| Extração e validação | função de extração em Polars, validação do contrato antes da bruta e mascaramento ([ADR 0013](../docs/decisions/0013-manipular-o-lote-da-extracao-em-polars.md#decisão), [ADR 0015](../docs/decisions/0015-validar-o-dado-antes-da-camada-bruta.md#decisão)) |
| Qualidade | verificação de qualidade e quarentena ([ADR 0012](../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#decisão)) |
| Mês fechado | cópia em Parquet por mês e versão ([ADR 0011](../docs/decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#decisão)) |
| CI e gates | os gates de código da CI, ao lado dos de links e de citações que já existem ([gates](../docs/design/engineering-guidelines.md#gates)) |
| Acesso da CI e deploy | papel de acesso à AWS por OIDC, de vida curta e restrito por recurso e por prefixo, e o workflow de deploy na homologação e em produção com aprovação manual ([deploy e promoção](../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao), [segredos e credenciais](../docs/design/security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais)) |

A ferramenta de infraestrutura como código (IaC) é o Terraform, em escopo mínimo, decidido na [ADR 0016](../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md). O design tratava a IaC como evolução da v2 ([ambientes e recuperação](../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes), [pontos em aberto](../docs/design/infrastructure-design/pontos-em-aberto.md#pontos-em-aberto)), e a T1 corrigiu esses trechos para apontar para a ADR.

<a name="etapa-0-conta-aws"></a>
#### Conta AWS e custo da janela

Os 19 componentes da [tabela de componentes do documento de infraestrutura](../docs/design/infrastructure-design/componentes-e-custo.md#componentes), na ordem dela, contra o crédito e o plano gratuito da conta AWS de portfólio e o custo estimado da execução da etapa 0. A conferência saiu do console da conta, aberto pelo desenvolvedor e lido em 2026-11-14 só para leitura ([limite de ação sobre dado real](../docs/design/engineering-guidelines.md#limites-da-ia)).

O que a conta tem: crédito "AWS Free Tier" de US$ 100,00, com US$ 0,00 usados, de 2026-11-11 a 2027-11-11, sobre 265 serviços aplicáveis. A conta tem acesso só a us-east-2 (Ohio), e São Paulo exige recursos avançados, um upgrade que não foi ativado. A conta está vazia em Ohio (S3 em todas as regiões, NAT, ECS, RDS, balanceadores e Secrets Manager), e o CloudWatch não carregou na conferência. A lista de serviços cobertos pelo crédito foi conferida no console para S3, RDS, Secrets Manager, CloudWatch, ECS, VPC, Lambda, ECR e Elastic Load Balancing. A documentação oficial do plano gratuito diz que ele termina após seis meses ou quando os créditos acabam, o que vier primeiro, e que a conta fecha e os dados são guardados por 90 dias ([planos gratuitos da AWS](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html)). Com a conta aberta em 2026-11-11, a janela útil tende a acabar em torno de maio de 2027, antes da data do crédito; o que isso significa para as etapas seguintes se discute na adaptação, como diz a [seção 10 do plano global](./plano-global.md#execucao-do-portfolio). A página lida não traz lista de serviços bloqueados nem de regiões acessíveis 🧭.

Premissas da conta, todas 🧮: a janela é de 2 h, premissa do desenvolvedor, e o resto do mês fica desligado; os componentes e os tamanhos são os da [tabela de custo mensal](../docs/design/infrastructure-design/componentes-e-custo.md#custo-mensal); o dado é sintético e pequeno; a região é Ohio. Preços em US$ por hora: NAT 0,045 mais 0,045 por GB e endereço IPv4 público 0,005 (lidos em 2026-11-15 na [página de preços da VPC](https://aws.amazon.com/vpc/pricing/), exemplo de Ohio); Fargate x86 0,0405 por vCPU e 0,00445 por GB (convertidos de exemplos por segundo de N. Virginia, Ohio não lido 🧭); RDS `db.t4g.micro` 0,016 (valor de N. Virginia, não lido 🧭); Secrets Manager US$ 0,40 por segredo por mês e CloudWatch US$ 0,50 por GB de log (valores de resumo, Ohio não confirmado 🧭).

| Componente | Coberto pelo crédito | Custo estimado na janela de 2 h (US$) 🧮 | Observação |
| --- | --- | --- | --- |
| Função de extração | sim (ECS) | incluído nas tarefas em contêiner | roda como tarefa; Lambda e ECS sem recursos hoje |
| Réplica de leitura (source 1) | não se aplica | 0,00 | a etapa 0 usa dado sintético, sem source real; RDS sem bancos hoje |
| Mapa de identificadores | sim (S3, bucket `mapa`) | menos de 0,01 | local decidido: bucket `mapa` no S3 |
| Camada bruta (S3) | sim (S3) | menos de 0,01 | dado sintético pequeno; S3 sem buckets hoje |
| Verificação de qualidade (Soda Core) | sim (ECS) | incluído nas tarefas em contêiner | software em tarefa em contêiner |
| Quarentena | não se aplica | incluído no Snowflake | tabela do Snowflake |
| Transformação (dbt Core) | sim (ECS) | incluído nas tarefas em contêiner | software em tarefa em contêiner |
| Snowflake (warehouse XS) | não | até 2 créditos | fora do crédito AWS; o trial de 30 dias teve a região medida, e o crédito e a edição dele não serão medidos, porque o ponto fechou como não necessário; a conta é a do segundo trial, aberto em 2026-12-15 ([`ti-28`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-28-trial)); a US$ 3,10 por crédito, o preço de São Paulo da ADR 0017, seriam US$ 6,20 |
| Mês fechado (S3) | sim (S3) | menos de 0,01 | S3 sem buckets hoje |
| Airflow (plano de controle) | sim (ECS) | 0,20 | 2 vCPU e 4 GB no Fargate por 2 h |
| Banco de metadados do Airflow | sim (RDS) | 0,04 | `db.t4g.micro` e 20 GB por 2 h; RDS sem bancos hoje |
| Tarefas em contêiner | sim (ECS) | 0,47 | 4 vCPU e 16 GB no Fargate por 2 h |
| Secrets Manager | sim (Secrets Manager) | 0,01 | 12 segredos cobrados por hora; sem segredos hoje |
| CloudWatch | sim (CloudWatch) | 0,04 | 20 GB de log por mês (cerca de 0,055 GB em 2 h, 0,03) e 20 alarmes por hora (menos de 0,01); a página de grupos de log não carregou na conferência de existência |
| Grafana | não se aplica | 0,00 | fora de escopo da etapa 0 |
| Power BI e Excel | não se aplica | 0,00 | cliente, fora de escopo da etapa 0 |
| NAT (tradução de endereço de rede) | sim (VPC) | 0,19 | 2 h de gateway (0,09), endereço IPv4 (0,01) e 2 GB de tráfego (0,09); sem NAT hoje |
| Balanceador (ALB) | não se aplica | 0,00 | só serve ao Grafana, fora da etapa 0 |
| Bucket de entrada (S3) | sim (S3) | menos de 0,01 | S3 sem buckets hoje |
| **Total na AWS** | | **cerca de 1,00** | cerca de 1% dos US$ 100; o Snowflake fica fora da soma |

Os US$ 100 pagam a execução de 2 h com folga, desde que o ambiente seja desligado depois dela. Ligado 24 h por dia, só o Airflow, o NAT e o banco de metadados somam cerca de US$ 120 por mês, acima do crédito 🧮. Esta seção é estimativa: nenhum valor de custo foi medido, e os preços marcados 🧭 não foram lidos para Ohio.

<a name="etapa-0-contratos-e-dados"></a>
### Contratos e dados

- **Dado sintético de semente fixa**, sem dado pessoal real. O fluxo inclui, de propósito, um campo pessoal fictício para provar o mascaramento, um registro que viola a qualidade (para a quarentena) e um lote que viola o contrato (para o aborto) ([origem do dado da homologação](../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#origem-do-dado-da-homologacao)).
- **Contrato mínimo** de uma entidade sintética, com esquema, tipos e chaves explícitos ([regra do esquema](../docs/design/engineering-guidelines.md#regra-esquema-tipos-explicitos)). O formato do contrato é o da ADR 0012.
- **Mês fechado** de um período sintético, gravado como cópia com versão, e reexecução do mesmo período comparada com a versão fechada ([reprodutibilidade de mês fechado](../docs/design/engineering-guidelines.md#reprodutibilidade-mes-fechado)).

<a name="etapa-0-pontos-de-medicao"></a>
### Pontos de medição

Pontos `ti-` que o fluxo sintético exercita 🧭. O resultado de cada um entra no documento dono pelo fluxo normal de documentação, e nenhum é critério de pronto ([metodologia](./metodologia.md#pronto)).

| Ponto | O que mede | Onde o roteiro está |
| --- | --- | --- |
| [`ti-25`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-25-isolamento-e-transacao) | isolamento `READ COMMITTED` e transação entre tabelas nativas do Snowflake | consulta da T9 e teste 1 do [roteiro em ambiente real](../docs/design/lld/consistencia-mes-fechado.md#roteiro-ambiente-real) |
| [`ti-26`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-26-xs-e-esquema) | tamanho XS e esquema real de contratos e parcelas contra os limites do Snowflake | consulta da T9 |
| [`ti-27`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-27-edicoes-em-sao-paulo), [`ti-28`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-28-trial) e [`ti-29`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-29-metadados-e-telemetria) | edição Standard em São Paulo, região e edição do trial (o `ti-28` fechou como não necessário), e metadados e telemetria em `sa-east-1` 🧭 | abertura da conta, na T9 |
| [`ti-31`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-31-autenticacao-do-dbt-e-segredo) e [`ti-36`](../docs/decisions/0009-transformar-com-dbt-core.md#ti-36-segredo-do-par-de-chaves) | autenticação do dbt por par de chaves e o segredo no Secrets Manager 🧭 | conexão do dbt, na T9 |
| [`ti-32`](../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#ti-32-leitura-da-bruta) | custo e viabilidade de ler a bruta por tabela externa, com poda por partição de data | transformação do fluxo |
| [`ti-33`](../docs/decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#ti-33-saida-do-mes-fechado) | saída do mês fechado: `COPY INTO <location>` com Object Lock | teste 5 do roteiro |
| [`ti-34`](../docs/design/lld/consistencia-mes-fechado.md#ti-34-gravacao-atomica-do-par) | mecanismo de gravação atômica do par no Snowflake | testes 2, 3 e 7 a 9 do roteiro |
| [`ti-08`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-08-sobrescrita-data-modificacao) | novo envio atualiza a data de modificação do objeto no bucket de entrada | teste no bucket de entrada |
| [`ti-09`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-09-ecs-exec) | custo e versão mínima do ECS Exec no Fargate | teste no contêiner do Airflow |
| [`ti-10`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-10-trafego-nat) | tráfego do NAT por imagens e chamadas a serviços da AWS | medição durante o fluxo |
| [`ti-11`](../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-11-soda-aviso-erro), [`ti-12`](../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-12-odcs-para-soda), [`ti-13`](../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-13-gx-sqlalchemy2) e [`ti-35`](../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-35-soda-snowflake-instalacao) | verificação de qualidade contra o Snowflake no primeiro contrato | primeiro contrato do fluxo |

Os pontos antigos que o Snowflake substituiu não entram: o [plano global](./plano-global.md#pontos-ti) diz quais foram e por quais.

<a name="etapa-0-pronto-da-etapa"></a>
### Pronto da etapa

Todos os critérios se verificam por comando, teste ou gate. A etapa termina com algo consumível: o fluxo sintético reexecutável por um comando e conferível pelo desenvolvedor.

- A infraestrutura da etapa é reproduzível a partir do repositório (código ou roteiro versionado, conforme a ADR da primeira tarefa), e o plano de aplicação roda sem erro.
- A CI roda os gates de código e bloqueia o merge quando um falha.
- O deploy da CI dispara sozinho no ambiente de homologação e termina com o run verde, e o de produção para na aprovação manual, sem ser aprovado ([deploy e promoção](../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao)).
- O fluxo sintético percorre borda, bruta, tratada, mart e mês fechado na AWS e no Snowflake.
- O lote que viola o contrato aborta e lista todas as violações; o registro que viola a qualidade vai para a quarentena e o lote segue.
- O campo pessoal fictício sai mascarado da borda, e nenhum log contém seu valor ([regra do log sem dado pessoal](../docs/design/engineering-guidelines.md#regra-log-sem-dado-pessoal)).
- Reexecutar o período dá diferença zero contra o mês fechado, incluindo a quarentena ([igual na reprodução](../docs/design/lld/consistencia-mes-fechado.md#igual-na-reproducao)).

<a name="etapa-0-fora-de-escopo"></a>
### Fora de escopo

- Qualquer source real e qualquer dado pessoal real.
- Grafana, Power BI e o Excel: o consumo entra com a etapa 1.
- Os dois subagentes (banca de revisão e implementador).
- Ambiente de homologação efêmero e o resto da IaC da v2.
- Otimização de custo e de desempenho: a medição vem antes ([regra de medir antes de otimizar](../docs/design/engineering-guidelines.md#regra-medir-antes-de-otimizar)).

<a name="etapa-0-tarefas"></a>
### Tarefas

O detalhe de cada tarefa (escopo, pronto e rastro) está em [`tarefas.md`](./tarefas.md#etapa-0), e o diário de cada uma, em [`registry-plan/etapa-00/`](./registry-plan/TEMPLATE.md). A IA escreve código, testes e documentação, e age na nuvem do projeto só nos termos da [matriz de ação por ambiente](../docs/design/engineering-guidelines.md#limites-da-ia).

| Tarefa | Título | Épico | Camada |
| --- | --- | --- | --- |
| T1 | Decidir a IaC mínima da v1 | nenhum, etapa fechada antes do formato novo | infraestrutura (decisão) |
| T2 | Infraestrutura mínima de rede, armazenamento e segredos | nenhum, etapa fechada antes do formato novo | infraestrutura |
| T4 | CI e gates de código | nenhum, etapa fechada antes do formato novo | CI |
| T5 | Fluxo sintético, da borda ao mês fechado | nenhum, etapa fechada antes do formato novo | fonte e contrato, extração, qualidade, dbt e DAG |
| T6 | Reexecução com diferença zero | nenhum, etapa fechada antes do formato novo | prova da fatia |
| T7 | Registrar o resultado dos pontos `ti-` e o tempo da etapa | nenhum, etapa fechada antes do formato novo | documentação |
| T8 | Papel OIDC e workflow de deploy da CI | nenhum, etapa fechada antes do formato novo | CI e acesso à AWS |
| T9 | Snowflake e orquestração | nenhum, etapa fechada antes do formato novo | warehouse e orquestração |

<a name="etapa-1"></a>
## Etapa 1: core de empréstimos

**Milestone:** "Etapa 1: core de empréstimos" (tópico, etapa e milestone são 1 para 1 para 1), com prazo em 2026-12-20, 4 dias decididos pelo desenvolvedor, sem medição que os justifique ([prazo](./plano-global.md#milestones)).
**Tempo gasto:** a registrar quando a etapa fechar.

<a name="etapa-1-objetivo-e-fatia"></a>
### Objetivo e fatia

Construir a primeira fatia real: a carteira da source 1, o core de empréstimos, da fonte à página consumível, com mês fechado reproduzível. A etapa atende a US3, a US8, a US10 e a base da US4, a carteira por safra e produto ([user stories](../docs/intention/user-stories.md#2-user-stories-v1)).

Não há core real no portfólio, então a fonte é simulada e faz o papel da réplica de leitura: um RDS Postgres de fonte com os dois bancos da source 1, crédito e pagamentos, uma por ambiente. Ele fica na VPC do ambiente, criado e destruído com o ambiente pelo `ops/ambiente.sh`, e o gerador de semente fixa o semeia à parte, pelo `ops/semear-source1.sh`. O consumível é a página HTML estática do N0, gerada por uma tarefa do DAG ([ADR 0021](../docs/decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md#decisão)). Ela é o último passo da T5, com o design feito no Claude Design, em seções independentes que as etapas seguintes ampliam. A etapa abre o [molde de cinco épicos](./metodologia.md#molde-de-cinco-epicos), mas não é modelo para outra source: a source 1 é a única réplica, e o que vale para todos os tipos já sai dos cinco épicos.

<a name="etapa-1-componentes"></a>
### Componentes

O dono do desenho é o [HLD](../docs/design/system-design-hld.md#3-contêineres) e o [documento de infraestrutura](../docs/design/infrastructure-design/componentes-e-custo.md#componentes).

| Componente | O que a etapa constrói |
| --- | --- |
| Fonte simulada | o RDS Postgres de fonte com os dois bancos, um por ambiente, e o gerador de semente fixa; faz o papel da réplica de leitura ([ADR 0006](../docs/decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md#decisão), [credencial da extração](../docs/design/infrastructure-design/rede-e-chegada-dos-arquivos.md#credencial-da-extracao)) |
| Extração e camada bruta | adaptador da réplica Postgres atrás da porta de leitura, em Polars, com snapshot completo de cada banco, e a partição em Parquet já mascarada ([ADR 0006](../docs/decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md#decisão), [ADR 0013](../docs/decisions/0013-manipular-o-lote-da-extracao-em-polars.md#decisão), [ADR 0005](../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#decisão)) |
| Mapa de identificadores | a correspondência entre o CPF e o identificador substituto, com acesso restrito, no bucket `mapa` ([HLD](../docs/design/system-design-hld.md#3-contêineres)) |
| Qualidade | verificação de qualidade, quarentena e limite de rejeitados ([ADR 0012](../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#decisão), [limite de rejeitados](../docs/design/engineering-guidelines.md#limite-rejeitados-e-fechamento-mensal)) |
| Transformação | dbt Core com `stg`, `int` e `mart`, histórico SCD Type 2 derivado da bruta, testes unitários e contrato dbt ([ADR 0009](../docs/decisions/0009-transformar-com-dbt-core.md#decisão), [SCD2 derivado](../docs/design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#scd2-derivado)) |
| Snowflake | os marts N0 e N1, com o mart da carteira por safra e produto no N0 ([ADR 0017](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#decisão), [N0](../docs/design/lld/modelo-dimensional/modelo-dimensional-marts.md#n0)) |
| Mês fechado | cópia em Parquet por mês e versão, reexecutada com diferença zero ([ADR 0011](../docs/decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#decisão)) |
| Orquestração | a DAG da source 1 no Airflow, com a data de processamento como parâmetro ([ADR 0007](../docs/decisions/0007-processar-em-batch-diario-com-sql-serverless.md#decisão), [ADR 0008](../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão)) |
| Página da carteira | a tarefa que lê o N0 e grava a página HTML estática no S3 ([ADR 0021](../docs/decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md#decisão), [endpoint público do Snowflake](../docs/design/infrastructure-design/rede-e-chegada-dos-arquivos.md#endpoint-publico-do-snowflake)) |

<a name="etapa-1-contratos-e-dados"></a>
### Contratos e dados

- **Source 1:** o [contrato](../docs/design/lld/sources/contrato-por-source.md#contrato-source-1), a [ficha de carga](../docs/design/lld/sources/cargas.md#ficha-source-1) e o [dicionário de dados](../docs/design/lld/sources/dicionario-das-sources.md#forma-do-dicionario) são os do design. O contrato ODCS da source 1 mora em `contracts/`, com a chave `(banco, ID)`.
- **Dado sintético de semente fixa**, gerado na forma do dicionário da source 1, sem dado pessoal real. O gerador dá a mesma saída para a mesma semente.
- **Mascaramento na borda:** o CPF vira o identificador substituto, o estado que a source entrega é convertido em UF e o contato é descartado ([regra do dado pessoal](../docs/design/engineering-guidelines.md#regra-dado-pessoal-mascarado-na-borda)).
- **Mês fechado** de um período sintético, comparado com a reexecução ([reprodutibilidade de mês fechado](../docs/design/engineering-guidelines.md#reprodutibilidade-mes-fechado)).

<a name="etapa-1-pontos-de-medicao"></a>
### Pontos de medição

Pontos `ti-` que a fatia exercita 🧭. O resultado de cada um entra no diário do épico e no documento dono pelo fluxo normal de documentação, e nenhum é critério de pronto ([metodologia](./metodologia.md#pronto)).

| Ponto | O que mede | Onde o roteiro está |
| --- | --- | --- |
| [`ti-15`](../docs/decisions/0013-manipular-o-lote-da-extracao-em-polars.md#ti-15-polars-coluna-nula) e [`ti-16`](../docs/decisions/0013-manipular-o-lote-da-extracao-em-polars.md#ti-16-tamanho-tarefa-extracao) | o lote com coluna 100% nula e o tamanho da tarefa de extração pela largura real das colunas | o adaptador da réplica, no T2 |
| [`ti-24`](../docs/design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#ti-24-check-cols-corte-anterior) | a mudança retroativa e o corte anterior do histórico | o [roteiro do `check_cols`](../docs/design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#roteiro-check-cols), no T4 |
| [`ti-18`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-18-medicao-rpo-rto-n) | RPO, RTO, o valor de N e a homologação reduzida | a execução da fatia, no T5 |

Os pontos `ti-30` e `ti-37` fecharam como não necessários, com a troca do Power BI pela página HTML, e o `ti-07`, porque a fonte simulada não tem primário e réplica. Nenhum dos três entra.

<a name="etapa-1-pronto-da-etapa"></a>
### Pronto da etapa

Todos os critérios se verificam por comando, teste ou gate. A etapa termina com algo consumível: a página HTML da carteira por safra e produto, que o negócio confere sem ler código.

- O gerador de semente fixa dá a mesma saída para a mesma semente, e o `terraform plan` da réplica de cada ambiente roda sem erro.
- O contrato da source 1 valida, e o lote que o viola aborta e lista todas as violações.
- Nenhum CPF nem contato sai da borda, e nenhum log contém o valor de um campo pessoal ([regra do log sem dado pessoal](../docs/design/engineering-guidelines.md#regra-log-sem-dado-pessoal)).
- A extração grava na homologação a partição dos dois bancos, e reexecutar a mesma data de processamento grava a mesma partição.
- O registro que viola a qualidade vai para a quarentena e o lote segue; a carga incremental publica os registros bons, e o fechamento aborta acima do limite.
- O `dbt build` passa na homologação, e o mart da carteira por safra e produto existe com o contrato dbt imposto.
- A DAG roda a fatia de ponta a ponta na homologação.
- Reexecutar o mês dá diferença zero contra o mês fechado.
- O [pronto de uma fatia](./plano-global.md#pronto-de-uma-fatia) vale por inteiro: uma source faltante marca a prévia, e uma falha gera alerta.
- Um comando gera a página HTML, e ela mostra a carteira por safra e produto, a data de processamento e o estado do mês.

<a name="etapa-1-fora-de-escopo"></a>
### Fora de escopo

- A [revisão de mês fechado com versão e motivo](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/259) e a [aprovação de produção por environment](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/216), que seguem em issues próprias.
- A US4 completa: só a base por safra e produto entra, e o restante da rentabilidade por safra e produto fica para as etapas seguintes.
- O Grafana e o paralelismo entre sources ([itens adiados](./plano-global.md#itens-adiados)).
- O consumo do N1, a planilha e qualquer página além do N0 ([ADR 0021](../docs/decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md#decisão)).
- As pendências herdadas da etapa 0, que ficam fechadas, sem issue: os testes de `tests/ambiente_real` sem dado, os roteiros da IA e as checagens de produção.

<a name="etapa-1-tarefas"></a>
### Tarefas

O detalhe de cada tarefa (escopo, pronto e rastro) está em [`tarefas.md`](./tarefas.md#etapa-1), e o diário de cada uma, em `registry-plan/etapa-01/`, que nasce quando o épico abre. A IA escreve código, testes e documentação, e age na nuvem do projeto só nos termos da [matriz de ação por ambiente](../docs/design/engineering-guidelines.md#limites-da-ia).

| Tarefa | Título | Épico | Camada |
| --- | --- | --- | --- |
| T1 | Fonte simulada e contrato da source 1 | [#297](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/297) | fonte e contrato |
| T2 | Extração da source 1 para a camada bruta | [#298](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/298) | extração |
| T3 | Qualidade e quarentena da source 1 | [#299](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/299) | qualidade |
| T4 | Modelos dbt da carteira do core | [#300](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/300) | dbt |
| T5 | DAG, prova da fatia e página HTML da carteira | [#301](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/301) | DAG e prova da fatia |

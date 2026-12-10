---
Status: Em vigor
Versão: 1.4
Atualizado em: 2026-12-06
---

# Etapa 0: base compartilhada e esqueleto

> **Escopo:** plano de tópico da etapa 0. Quebra a etapa em componentes, contratos e dados, pontos de medição e pronto, e lista as tarefas que viram issues. A sequência e o ritmo estão no [plano global](../plano-global.md), e o método está na [metodologia](../metodologia.md). Os termos seguem o [glossário](../../docs/glossario.md).

**Estado:** a executar. Quando a etapa fechar, esta linha passa a "concluída em `<data>`, PR `<link>`" e o arquivo fica congelado.
**Milestone:** uma só para a etapa (tópico, etapa e milestone são 1 para 1 para 1), de 2026-11-09 a 2026-11-20, valor inicial a revisar quando a T9 abrir ([prazo e justificativa](../plano-global.md#milestones)).
**Tempo gasto:** de 2026-11-09 a 2026-12-06, 28 dias de calendário, contra 12 dias planejados (os dois períodos contam os extremos); as horas de trabalho não foram medidas.

<a name="objetivo-e-fatia"></a>
## 1. Objetivo e fatia

Montar a base que todas as etapas usam e provar, na AWS e no Snowflake, um fluxo sintético completo: a borda, a camada bruta, a tratada, um mart e o mês fechado, com reexecução que dá diferença zero. A fatia é vertical e usa dado sintético de semente fixa, sem source real. A etapa não atende user story: entrega a base e o esqueleto, e o que o negócio confere é o resultado do fluxo sintético.

Por que o fluxo vai à AWS e ao Snowflake desde já: o design marca vários pontos como a confirmar em ambiente real, e só o esqueleto na AWS e no Snowflake os exercita cedo. A IA escreve o código e os testes, e o desenvolvedor aplica e executa, conforme o [limite de ação sobre destino real](../../docs/design/engineering-guidelines.md#limites-da-ia).

A camada de prompt (o [`prompt.md`](../prompt.md), a linha do fluxo no `CLAUDE.md`, os hooks e as permissões) é preparada com o plano global. O desenvolvedor instala os hooks e o `settings.json` antes da primeira tarefa, e a camada não é tarefa desta etapa. Os dois subagentes ficam para depois de definidos ([itens adiados](../plano-global.md#itens-adiados)).

<a name="componentes"></a>
## 2. Componentes

Todos em versão mínima, a ampliar nas etapas seguintes. O dono do desenho é o [HLD](../../docs/design/system-design-hld.md#3-contêineres) e o [documento de infraestrutura](../../docs/design/infrastructure-design/componentes-e-custo.md#componentes).

| Componente | O que a etapa constrói |
| --- | --- |
| Rede e região | VPC única em us-east-2 (Ohio, [ADR 0018](../../docs/decisions/0018-fixar-us-east-2-como-regiao-da-etapa-0-no-portfolio.md#decisão)), sub-redes pública e privada, NAT ([ambientes](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes)) |
| Armazenamento | buckets de entrada (pouso, sem Object Lock), da camada bruta e do mês fechado (estes com Object Lock) ([ADR 0005](../../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#decisão), [ADR 0014](../../docs/decisions/0014-receber-arquivos-das-sources-5-7-8-em-bucket-de-pouso-com-expiracao.md#decisão)) |
| Segredos e observabilidade | Secrets Manager e CloudWatch com o log estruturado ([ADR 0008](../../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão), [ADR 0012](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#decisão)) |
| Orquestração | Airflow em contêiner próprio, com o banco de metadados, passando a data de processamento ([ADR 0007](../../docs/decisions/0007-processar-em-batch-diario-com-sql-serverless.md#decisão), [ADR 0008](../../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão)) |
| Camada tratada e marts | Snowflake (warehouse XS), um esquema por nível de acesso ([ADR 0017](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#decisão)) |
| Transformação | dbt Core com versão fixada ([ADR 0009](../../docs/decisions/0009-transformar-com-dbt-core.md#decisão)) |
| Mapa de identificadores | guarda a correspondência entre o identificador e o original mascarado, com acesso restrito; o local está em aberto no design 🧭 ([HLD](../../docs/design/system-design-hld.md#3-contêineres)) |
| Extração e validação | função de extração em Polars, validação do contrato antes da bruta e mascaramento ([ADR 0013](../../docs/decisions/0013-manipular-o-lote-da-extracao-em-polars.md#decisão), [ADR 0015](../../docs/decisions/0015-validar-o-dado-antes-da-camada-bruta.md#decisão)) |
| Qualidade | verificação de qualidade e quarentena ([ADR 0012](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#decisão)) |
| Mês fechado | cópia em Parquet por mês e versão ([ADR 0011](../../docs/decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#decisão)) |
| CI e gates | os gates de código da CI, ao lado dos de links e de citações que já existem ([gates](../../docs/design/engineering-guidelines.md#gates)) |
| Acesso da CI e deploy | papel de acesso à AWS por OIDC, de vida curta e restrito por recurso e por prefixo, e o workflow de deploy na homologação e em produção com aprovação manual ([deploy e promoção](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao), [segredos e credenciais](../../docs/design/security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais)) |

A ferramenta de infraestrutura como código (IaC) é o Terraform, em escopo mínimo, decidido na [ADR 0016](../../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md). O design tratava a IaC como evolução da v2 ([ambientes e recuperação](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes), [pontos em aberto](../../docs/design/infrastructure-design/pontos-em-aberto.md#pontos-em-aberto)), e a T1 corrigiu esses trechos para apontar para a ADR.

<a name="conta-aws"></a>
### 2.1 Conta AWS e custo da janela

Os 19 componentes da [tabela de componentes do documento de infraestrutura](../../docs/design/infrastructure-design/componentes-e-custo.md#componentes), na ordem dela, contra o crédito e o plano gratuito da conta AWS de portfólio e o custo estimado da execução da etapa 0. A conferência saiu do console da conta, aberto pelo desenvolvedor e lido em 2026-11-14 só para leitura ([limite de ação sobre dado real](../../docs/design/engineering-guidelines.md#limites-da-ia)).

O que a conta tem: crédito "AWS Free Tier" de US$ 100,00, com US$ 0,00 usados, de 2026-11-11 a 2027-11-11, sobre 265 serviços aplicáveis. A conta tem acesso só a us-east-2 (Ohio), e São Paulo exige recursos avançados, um upgrade que não foi ativado. A conta está vazia em Ohio (S3 em todas as regiões, NAT, ECS, RDS, balanceadores e Secrets Manager), e o CloudWatch não carregou na conferência. A lista de serviços cobertos pelo crédito foi conferida no console para S3, RDS, Secrets Manager, CloudWatch, ECS, VPC, Lambda, ECR e Elastic Load Balancing. A documentação oficial do plano gratuito diz que ele termina após seis meses ou quando os créditos acabam, o que vier primeiro, e que a conta fecha e os dados são guardados por 90 dias ([planos gratuitos da AWS](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html)). Com a conta aberta em 2026-11-11, a janela útil tende a acabar em torno de maio de 2027, antes da data do crédito; o que isso significa para as etapas seguintes se discute na adaptação, como diz a [seção 10 do plano global](../plano-global.md#execucao-do-portfolio). A página lida não traz lista de serviços bloqueados nem de regiões acessíveis 🧭.

Premissas da conta, todas 🧮: a janela é de 2 h, premissa do desenvolvedor, e o resto do mês fica desligado; os componentes e os tamanhos são os da [tabela de custo mensal](../../docs/design/infrastructure-design/componentes-e-custo.md#custo-mensal); o dado é sintético e pequeno; a região é Ohio. Preços em US$ por hora: NAT 0,045 mais 0,045 por GB e endereço IPv4 público 0,005 (lidos em 2026-11-15 na [página de preços da VPC](https://aws.amazon.com/vpc/pricing/), exemplo de Ohio); Fargate x86 0,0405 por vCPU e 0,00445 por GB (convertidos de exemplos por segundo de N. Virginia, Ohio não lido 🧭); RDS `db.t4g.micro` 0,016 (valor de N. Virginia, não lido 🧭); Secrets Manager US$ 0,40 por segredo por mês e CloudWatch US$ 0,50 por GB de log (valores de resumo, Ohio não confirmado 🧭).

| Componente | Coberto pelo crédito | Custo estimado na janela de 2 h (US$) 🧮 | Observação |
| --- | --- | --- | --- |
| Função de extração | sim (ECS) | incluído nas tarefas em contêiner | roda como tarefa; Lambda e ECS sem recursos hoje |
| Réplica de leitura (source 1) | não se aplica | 0,00 | a etapa 0 usa dado sintético, sem source real; RDS sem bancos hoje |
| Mapa de identificadores | sim (S3, se for o local) | menos de 0,01 | o local está em aberto no design 🧭 |
| Camada bruta (S3) | sim (S3) | menos de 0,01 | dado sintético pequeno; S3 sem buckets hoje |
| Verificação de qualidade (Soda Core) | sim (ECS) | incluído nas tarefas em contêiner | software em tarefa em contêiner |
| Quarentena | não se aplica | incluído no Snowflake | tabela do Snowflake |
| Transformação (dbt Core) | sim (ECS) | incluído nas tarefas em contêiner | software em tarefa em contêiner |
| Snowflake (warehouse XS) | não | até 2 créditos | fora do crédito AWS; o trial de 30 dias teve a região medida, e o crédito e a edição dele não foram verificados ([`ti-28`](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-28-trial)); a US$ 3,10 por crédito, o preço de São Paulo da ADR 0017, seriam US$ 6,20 |
| Mês fechado (S3) | sim (S3) | menos de 0,01 | S3 sem buckets hoje |
| Airflow (plano de controle) | sim (ECS) | 0,20 | 2 vCPU e 4 GB no Fargate por 2 h |
| Banco de metadados do Airflow | sim (RDS) | 0,04 | `db.t4g.micro` e 20 GB por 2 h; RDS sem bancos hoje |
| Tarefas em contêiner | sim (ECS) | 0,47 | 4 vCPU e 16 GB no Fargate por 2 h |
| Secrets Manager | sim (Secrets Manager) | 0,01 | 12 segredos cobrados por hora; sem segredos hoje |
| CloudWatch | sim (CloudWatch) | 0,04 | 20 GB de log por mês (cerca de 0,055 GB em 2 h, 0,03) e 20 alarmes por hora (menos de 0,01); a página de grupos de log não carregou na conferência de existência |
| Grafana | não se aplica | 0,00 | fora de escopo da etapa 0 (seção 6) |
| Power BI e Excel | não se aplica | 0,00 | cliente, fora de escopo da etapa 0 (seção 6) |
| NAT (tradução de endereço de rede) | sim (VPC) | 0,19 | 2 h de gateway (0,09), endereço IPv4 (0,01) e 2 GB de tráfego (0,09); sem NAT hoje |
| Balanceador (ALB) | não se aplica | 0,00 | só serve ao Grafana, fora da etapa 0 |
| Bucket de entrada (S3) | sim (S3) | menos de 0,01 | S3 sem buckets hoje |
| **Total na AWS** | | **cerca de 1,00** | cerca de 1% dos US$ 100; o Snowflake fica fora da soma |

Os US$ 100 pagam a execução de 2 h com folga, desde que o ambiente seja desligado depois dela. Ligado 24 h por dia, só o Airflow, o NAT e o banco de metadados somam cerca de US$ 120 por mês, acima do crédito 🧮. Esta seção é estimativa: nenhum valor de custo foi medido, e os preços marcados 🧭 não foram lidos para Ohio.

<a name="contratos-e-dados"></a>
## 3. Contratos e dados

- **Dado sintético de semente fixa**, sem dado pessoal real. O fluxo inclui, de propósito, um campo pessoal fictício para provar o mascaramento, um registro que viola a qualidade (para a quarentena) e um lote que viola o contrato (para o aborto) ([origem do dado da homologação](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#origem-do-dado-da-homologacao)).
- **Contrato mínimo** de uma entidade sintética, com esquema, tipos e chaves explícitos ([regra do esquema](../../docs/design/engineering-guidelines.md#regra-esquema-tipos-explicitos)). O formato do contrato é o da ADR 0012.
- **Mês fechado** de um período sintético, gravado como cópia com versão, e reexecução do mesmo período comparada com a versão fechada ([reprodutibilidade de mês fechado](../../docs/design/engineering-guidelines.md#reprodutibilidade-mes-fechado)).

<a name="pontos-de-medicao"></a>
## 4. Pontos de medição

Pontos `ti-` que o fluxo sintético exercita 🧭. O resultado de cada um entra no documento dono pelo fluxo normal de documentação, e nenhum é critério de pronto ([metodologia](../metodologia.md#pronto)).

| Ponto | O que mede | Onde o roteiro está |
| --- | --- | --- |
| [`ti-25`](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-25-isolamento-e-transacao) | isolamento `READ COMMITTED` e transação entre tabelas nativas do Snowflake | consulta da T9 e teste 1 do [roteiro em ambiente real](../../docs/design/lld/consistencia-mes-fechado.md#roteiro-ambiente-real) |
| [`ti-26`](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-26-xs-e-esquema) | tamanho XS e esquema real de contratos e parcelas contra os limites do Snowflake | consulta da T9 |
| [`ti-27`](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-27-edicoes-em-sao-paulo), [`ti-28`](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-28-trial) e [`ti-29`](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-29-metadados-e-telemetria) | edição Standard em São Paulo, região, crédito e edição do trial, e metadados e telemetria em `sa-east-1` 🧭 | abertura da conta, na T9 |
| [`ti-31`](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-31-autenticacao-do-dbt-e-segredo) e [`ti-36`](../../docs/decisions/0009-transformar-com-dbt-core.md#ti-36-segredo-do-par-de-chaves) | autenticação do dbt por par de chaves e o segredo no Secrets Manager 🧭 | conexão do dbt, na T9 |
| [`ti-32`](../../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#ti-32-leitura-da-bruta) | custo e viabilidade de ler a bruta por tabela externa, com poda por partição de data | transformação do fluxo |
| [`ti-33`](../../docs/decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#ti-33-saida-do-mes-fechado) | saída do mês fechado: `COPY INTO <location>` com Object Lock | teste 5 do roteiro |
| [`ti-34`](../../docs/design/lld/consistencia-mes-fechado.md#ti-34-gravacao-atomica-do-par) | mecanismo de gravação atômica do par no Snowflake | testes 2, 3 e 7 a 9 do roteiro |
| [`ti-08`](../../docs/design/infrastructure-design/pontos-em-aberto.md#ti-08-sobrescrita-data-modificacao) | novo envio atualiza a data de modificação do objeto no bucket de entrada | teste no bucket de entrada |
| [`ti-09`](../../docs/design/infrastructure-design/pontos-em-aberto.md#ti-09-ecs-exec) | custo e versão mínima do ECS Exec no Fargate | teste no contêiner do Airflow |
| [`ti-10`](../../docs/design/infrastructure-design/pontos-em-aberto.md#ti-10-trafego-nat) | tráfego do NAT por imagens e chamadas a serviços da AWS | medição durante o fluxo |
| [`ti-11`](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-11-soda-aviso-erro), [`ti-12`](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-12-odcs-para-soda), [`ti-13`](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-13-gx-sqlalchemy2) e [`ti-35`](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-35-soda-snowflake-instalacao) | verificação de qualidade contra o Snowflake no primeiro contrato | primeiro contrato do fluxo |

Os pontos antigos que o Snowflake substituiu não entram: o [plano global](../plano-global.md#pontos-ti) diz quais foram e por quais.

<a name="pronto-da-etapa"></a>
## 5. Pronto da etapa

Todos os critérios se verificam por comando, teste ou gate. A etapa termina com algo consumível: o fluxo sintético reexecutável por um comando e conferível pelo desenvolvedor.

- A infraestrutura da etapa é reproduzível a partir do repositório (código ou roteiro versionado, conforme a ADR da primeira tarefa), e o plano de aplicação roda sem erro.
- A CI roda os gates de código e bloqueia o merge quando um falha.
- O deploy da CI dispara sozinho no ambiente de homologação e termina com o run verde, e o de produção para na aprovação manual, sem ser aprovado ([deploy e promoção](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao)).
- O fluxo sintético percorre borda, bruta, tratada, mart e mês fechado na AWS e no Snowflake.
- O lote que viola o contrato aborta e lista todas as violações; o registro que viola a qualidade vai para a quarentena e o lote segue.
- O campo pessoal fictício sai mascarado da borda, e nenhum log contém seu valor ([regra do log sem dado pessoal](../../docs/design/engineering-guidelines.md#regra-log-sem-dado-pessoal)).
- Reexecutar o período dá diferença zero contra o mês fechado, incluindo a quarentena ([igual na reprodução](../../docs/design/lld/consistencia-mes-fechado.md#igual-na-reproducao)).

<a name="fora-de-escopo"></a>
## 6. Fora de escopo

- Qualquer source real e qualquer dado pessoal real.
- Grafana, Power BI e o Excel: o consumo entra com a etapa 1.
- Os dois subagentes (banca de revisão e implementador).
- Ambiente de homologação efêmero e o resto da IaC da v2.
- Otimização de custo e de desempenho: a medição vem antes ([regra de medir antes de otimizar](../../docs/design/engineering-guidelines.md#regra-medir-antes-de-otimizar)).

<a name="tarefas"></a>
## 7. Tarefas

Cada tarefa é uma issue pequena, com uma branch e um PR com squash, e o PR que a implementa marca a caixa `[x]`. A lista é imutável depois de aprovada: uma tarefa errada é marcada como substituída por outra, e o desvio é registrado no [diário da issue](../registry-plan/TEMPLATE.md) ([tarefa errada](../metodologia.md#tarefa-errada)). O como-fazer sai da rodada curta de design da própria issue ([modo de trabalho](../metodologia.md#modo-de-trabalho)). A IA escreve código, testes e documentação, e o desenvolvedor aplica a infraestrutura e executa o que toca a AWS ([limite de ação sobre destino real](../../docs/design/engineering-guidelines.md#limites-da-ia)).

- [X] **T1. Decidir a IaC mínima da v1.** Rodada de design curta e ADR nova que decide a ferramenta de infraestrutura como código, em escopo mínimo (só o que a etapa 0 precisa, sem ambiente de homologação efêmero nem o resto da IaC da v2), com as opções descartadas e a estrutura do código. A ADR corrige os três trechos do design que tratam a IaC como v2 (a evolução registrada em [pontos em aberto](../../docs/design/infrastructure-design/pontos-em-aberto.md#pontos-em-aberto), a homologação efêmera em [ambientes](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes) e o deploy por CI em [deploy e promoção](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao)), no PR da T1. Nada é criado na AWS.
  Pronto: a ADR existe em `docs/decisions/` no padrão do `TEMPLATE.md`, `python3 .github/checks/tools/impacto.py` sobre os trechos corrigidos não deixa dependente desatualizado, `grep -rn <alvo> plan/` não acha dependente desatualizado (o `impacto.py` não lê `plan/`), e os gates de links e de citações passam.
  Rastro: [implantação no HLD](../../docs/design/system-design-hld.md#4-implantação), [ambientes](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes), [pontos em aberto da infraestrutura](../../docs/design/infrastructure-design/pontos-em-aberto.md#pontos-em-aberto), [ADR 0008](../../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão), [ADR 0016](../../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md#decisão).

- [x] **T2. Infraestrutura mínima de rede, armazenamento e segredos.** Código da VPC com as sub-redes e o NAT, dos buckets de entrada (sem Object Lock), bruta e mês fechado (estes com Object Lock), do Secrets Manager e do CloudWatch. A IA escreve; o desenvolvedor aplica.
  Pronto: o `terraform plan` roda sem erro (rodado e lido pelo desenvolvedor), e o `terraform test` com `mock_provider` confere que os buckets da bruta e do mês fechado têm Object Lock e o de entrada não.
  Rastro: [implantação no HLD](../../docs/design/system-design-hld.md#4-implantação), [rede e acesso](../../docs/design/infrastructure-design/rede-e-chegada-dos-arquivos.md#rede-e-acesso), [ADR 0005](../../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#decisão), [ADR 0014](../../docs/decisions/0014-receber-arquivos-das-sources-5-7-8-em-bucket-de-pouso-com-expiracao.md#decisão), [`ti-08`](../../docs/design/infrastructure-design/pontos-em-aberto.md#ti-08-sobrescrita-data-modificacao), [`ti-10`](../../docs/design/infrastructure-design/pontos-em-aberto.md#ti-10-trafego-nat).

- [ ] **T3. Redshift Serverless e orquestração.** Substituída pela T9. Código do workgroup do Redshift com esquemas por nível de acesso, e do Airflow em contêiner com o banco de metadados. Inclui o acesso por ECS Exec ao contêiner.
  Pronto: o Airflow dispara uma tarefa de teste que passa a data de processamento, e a consulta de isolamento e de capacidade do workgroup roda.
  Rastro: [contêineres no HLD](../../docs/design/system-design-hld.md#3-contêineres), [ADR 0007](../../docs/decisions/0007-processar-em-batch-diario-com-sql-serverless.md#decisão), [ADR 0008](../../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão), [ADR 0010](../../docs/decisions/0010-escolher-motor-de-consulta-e-organizar-marts-por-nivel.md#decisão), [`ti-01`](../../docs/design/lld/consistencia-mes-fechado.md#ti-01-isolamento-redshift), [`ti-09`](../../docs/design/infrastructure-design/pontos-em-aberto.md#ti-09-ecs-exec), [`ti-19`](../../docs/design/infrastructure-design/componentes-e-custo.md#ti-19-capacidade-redshift-64gb).

- [x] **T4. CI e gates de código.** Esqueleto do projeto de código com dependências de versão fixada, e workflow da CI com testes, varredura de segredo, formato de commit e de título de PR e teste de log sem dado pessoal. Os gates de links e de citações já existem e seguem.
  Pronto: o PR da tarefa mostra cada gate novo falhando em um caso proposital e passando no caso correto.
  Rastro: [gates](../../docs/design/engineering-guidelines.md#gates), [onde os gates rodam](../../docs/design/engineering-guidelines.md#onde-os-gates-rodam), [regra de versão fixada](../../docs/design/engineering-guidelines.md#regra-dependencias-versao-fixada), [regra do log sem dado pessoal](../../docs/design/engineering-guidelines.md#regra-log-sem-dado-pessoal).

- [x] **T5. Fluxo sintético, da borda ao mês fechado.** Gerador de dado sintético de semente fixa, extração com validação do contrato e mascaramento, camada bruta, verificação de qualidade com quarentena, transformação em dbt até um mart e a cópia do mês fechado. Tudo atrás das portas do design.
  Pronto: um comando dispara o fluxo na AWS e no Snowflake, e os testes de unidade da regra de contrato e de qualidade passam sobre fixtures, sem AWS.
  Rastro: [fluxo de carga diária no HLD](../../docs/design/system-design-hld.md#51-carga-diária), [ADR 0009](../../docs/decisions/0009-transformar-com-dbt-core.md#decisão), [ADR 0011](../../docs/decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#decisão), [ADR 0012](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#decisão), [ADR 0013](../../docs/decisions/0013-manipular-o-lote-da-extracao-em-polars.md#decisão), [ADR 0015](../../docs/decisions/0015-validar-o-dado-antes-da-camada-bruta.md#decisão), [`ti-32`](../../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#ti-32-leitura-da-bruta), [`ti-11` a `ti-13`](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-11-soda-aviso-erro), [`ti-35`](../../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-35-soda-snowflake-instalacao).

- [x] **T6. Reexecução com diferença zero.** Roteiro de reexecução do período sintético e da comparação com o mês fechado (contagem e soma de hash, incluindo a quarentena), e os testes em ambiente real do roteiro de consistência.
  Pronto: o desenvolvedor roda o roteiro na AWS e no Snowflake e a reexecução dá diferença zero; um caso em que a reprodução falha para o fechamento.
  Rastro: [fluxo de fechamento mensal no HLD](../../docs/design/system-design-hld.md#52-fechamento-mensal), [roteiro em ambiente real](../../docs/design/lld/consistencia-mes-fechado.md#roteiro-ambiente-real), [`ti-34`](../../docs/design/lld/consistencia-mes-fechado.md#ti-34-gravacao-atomica-do-par), [`ti-33`](../../docs/decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#ti-33-saida-do-mes-fechado).

- [x] **T7. Registrar o resultado dos pontos `ti-` e o tempo da etapa.** Resultado de cada ponto da etapa nos documentos donos, pelo fluxo normal de documentação com `impacto.py`, e o tempo real informado pelo desenvolvedor, na linha "Tempo gasto" do tópico.
  Pronto: `python3 .github/checks/tools/impacto.py` sobre os alvos alterados não deixa dependente desatualizado, `grep -rn <alvo> plan/` também não, os gates de links e de citações passam, e a linha "Tempo gasto" do tópico não contém mais "a registrar".
  Rastro: [pontos de medição](#pontos-de-medicao), [pontos em aberto da consistência](../../docs/design/lld/consistencia-mes-fechado.md#pontos-em-aberto), [dono dos fatos da infraestrutura](../../docs/design/infrastructure-design/README.md#donos-dos-fatos).

- [x] **T8. Papel OIDC e workflow de deploy da CI.** Executa depois da T4, que cria a CI, e fica ao fim da lista porque a lista é imutável. Código do papel de acesso à AWS por OIDC, de vida curta e restrito por recurso e por prefixo, e do workflow de deploy na homologação e em produção com aprovação manual. O desenho do papel e do workflow sai da rodada curta de design da própria issue. A IA escreve; o desenvolvedor aplica. Ponto em aberto 🧭: o repositório é privado, e revisor obrigatório em ambiente de repositório privado pode não existir no plano da conta (a documentação do GitHub sobre ambientes e deployments diverge por plano, e a API não expõe o plano); a rodada de design confere e, se faltar, decide como a produção para na aprovação.
  Pronto: o deploy dispara sozinho no ambiente de homologação e termina com o run verde, e o de produção para na aprovação manual, sem ser aprovado. O comando que prova a parada na aprovação sai da rodada de design.
  Rastro: [deploy e promoção](../../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao), [segredos e credenciais](../../docs/design/security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais), [ADR 0016](../../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md#decisão), [onde os gates rodam](../../docs/design/engineering-guidelines.md#onde-os-gates-rodam).

- [x] **T9. Snowflake e orquestração.** Substitui a T3. Executa depois da T2, e fica ao fim da lista porque a lista é imutável. Código do warehouse XS do Snowflake com esquemas por nível de acesso e da autenticação do dbt por par de chaves, com o segredo no Secrets Manager, e do Airflow em contêiner com o banco de metadados. Inclui o acesso por ECS Exec ao contêiner. O trial de 30 dias do Snowflake abre nesta tarefa, e não antes. A IA escreve; o desenvolvedor aplica e abre a conta. O desenho do código sai da rodada curta de design da própria issue.
  Pronto: o Airflow dispara uma tarefa de teste que passa a data de processamento e conecta ao Snowflake, e as consultas de isolamento e transação (`ti-25`) e de tamanho XS e esquema (`ti-26`) rodam na conta.
  Rastro: [contêineres no HLD](../../docs/design/system-design-hld.md#3-contêineres), [ADR 0007](../../docs/decisions/0007-processar-em-batch-diario-com-sql-serverless.md#decisão), [ADR 0008](../../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão), [ADR 0017](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#decisão), [`ti-09`](../../docs/design/infrastructure-design/pontos-em-aberto.md#ti-09-ecs-exec), [`ti-25`](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-25-isolamento-e-transacao), [`ti-26`](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-26-xs-e-esquema), [`ti-27`](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-27-edicoes-em-sao-paulo), [`ti-28`](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-28-trial), [`ti-29`](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-29-metadados-e-telemetria), [`ti-31`](../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-31-autenticacao-do-dbt-e-segredo), [`ti-36`](../../docs/decisions/0009-transformar-com-dbt-core.md#ti-36-segredo-do-par-de-chaves).


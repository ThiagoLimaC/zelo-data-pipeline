---
Status: Em vigor
Versão: 1.2
Atualizado em: 2026-12-16
---

# Tarefas: detalhe de cada tarefa

> **Escopo:** guarda o detalhe de cada tarefa do plano (escopo, pronto e rastro), em uma seção por tópico, isto é, por etapa. A ficha da etapa e a tabela resumida das tarefas estão em [`topics.md`](./topics.md). O método está na [metodologia](./metodologia.md), e os termos seguem o [glossário](../docs/glossario.md). Tem as tarefas das etapas 0 e 1: a seção de cada etapa seguinte nasce junto com a ficha dela, quando a etapa anterior fecha.

## Regras do arquivo

- **Tarefa e épico são o mesmo conceito.** Cada tarefa é um épico no GitHub, e o `T<n>` é o nome dela no plano. O trabalho se divide em issues filhas pequenas, cada uma com um PR, e o registro delas fica no diário do épico, em [`registry-plan/`](./registry-plan/TEMPLATE.md).
- **Uma seção por tópico.** Cada etapa tem uma seção `## Etapa <N>`, e dentro dela uma subseção por tarefa.
- **Sem estado.** Este arquivo não marca tarefa como feita. O estado vive numa linha "Estado" no topo do diário do épico.
- **Editável, com registro.** A tarefa muda no lugar, e cada mudança vira uma linha datada em "Desvios" do diário. Mudar o "Pronto" da tarefa para o trabalho e abre uma sessão curta de design ([disjuntor](./metodologia.md#tarefa-errada)).
- **Pronto técnico.** O "Pronto" da tarefa se verifica por comando, teste ou gate. O consumível é da etapa e fica na ficha, em `topics.md`.
- **Rastro com link.** A linha "Rastro:" cita `docs/` por link com âncora ([citação e rastro](./metodologia.md#citacao-e-rastro)). Ao mudar um alvo de `docs/`, rode `grep -rn <alvo> plan/` para achar o Rastro afetado.

## Molde de uma tarefa

Copie o bloco abaixo dentro da seção da etapa.

```markdown
### T<n>: <título>

**Épico:** <link da issue-mãe no GitHub>.
**Escopo:** <o que a tarefa entrega e o que fica de fora>.
**Pronto:**
- <critério verificável por comando, teste ou gate>

**Rastro:** <user story>, <componente do HLD>, <ADR> e <ponto `ti-`>, cada um por link com âncora.
```

<a name="etapa-0"></a>
## Etapa 0

### T1: Decidir a IaC mínima da v1

**Épico:** nenhuma, etapa fechada antes do formato novo.
**Escopo:** Rodada de design curta e ADR nova que decide a ferramenta de infraestrutura como código, em escopo mínimo (só o que a etapa 0 precisa, sem ambiente de homologação efêmero nem o resto da IaC da v2), com as opções descartadas e a estrutura do código. A ADR corrige os três trechos do design que tratam a IaC como v2 (a evolução registrada em [pontos em aberto](../docs/design/infrastructure-design/pontos-em-aberto.md#pontos-em-aberto), a homologação efêmera em [ambientes](../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes) e o deploy por CI em [deploy e promoção](../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao)), no PR da T1. Nada é criado na AWS.
**Pronto:**
- a ADR existe em `docs/decisions/` no padrão do `TEMPLATE.md`, `python3 .github/checks/tools/impacto.py` sobre os trechos corrigidos não deixa dependente desatualizado, `grep -rn <alvo> plan/` não acha dependente desatualizado (o `impacto.py` não lê `plan/`), e os gates de links e de citações passam.

**Rastro:** [implantação no HLD](../docs/design/system-design-hld.md#4-implantação), [ambientes](../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#ambientes), [pontos em aberto da infraestrutura](../docs/design/infrastructure-design/pontos-em-aberto.md#pontos-em-aberto), [ADR 0008](../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão), [ADR 0016](../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md#decisão).

### T2: Infraestrutura mínima de rede, armazenamento e segredos

**Épico:** nenhuma, etapa fechada antes do formato novo.
**Escopo:** Código da VPC com as sub-redes e o NAT, dos buckets de entrada (sem Object Lock), bruta e mês fechado (estes com Object Lock), do Secrets Manager e do CloudWatch. A IA escreve; o desenvolvedor aplica.
**Pronto:**
- o `terraform plan` roda sem erro (rodado e lido pelo desenvolvedor), e o `terraform test` com `mock_provider` confere que os buckets da bruta e do mês fechado têm Object Lock e o de entrada não.

**Rastro:** [implantação no HLD](../docs/design/system-design-hld.md#4-implantação), [rede e acesso](../docs/design/infrastructure-design/rede-e-chegada-dos-arquivos.md#rede-e-acesso), [ADR 0005](../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#decisão), [ADR 0014](../docs/decisions/0014-receber-arquivos-das-sources-5-7-8-em-bucket-de-pouso-com-expiracao.md#decisão), [`ti-08`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-08-sobrescrita-data-modificacao), [`ti-10`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-10-trafego-nat).

### T4: CI e gates de código

**Épico:** nenhuma, etapa fechada antes do formato novo.
**Escopo:** Esqueleto do projeto de código com dependências de versão fixada, e workflow da CI com testes, varredura de segredo, formato de commit e de título de PR e teste de log sem dado pessoal. Os gates de links e de citações já existem e seguem.
**Pronto:**
- o PR da tarefa mostra cada gate novo falhando em um caso proposital e passando no caso correto.

**Rastro:** [gates](../docs/design/engineering-guidelines.md#gates), [onde os gates rodam](../docs/design/engineering-guidelines.md#onde-os-gates-rodam), [regra de versão fixada](../docs/design/engineering-guidelines.md#regra-dependencias-versao-fixada), [regra do log sem dado pessoal](../docs/design/engineering-guidelines.md#regra-log-sem-dado-pessoal).

### T5: Fluxo sintético, da borda ao mês fechado

**Épico:** nenhuma, etapa fechada antes do formato novo.
**Escopo:** Gerador de dado sintético de semente fixa, extração com validação do contrato e mascaramento, camada bruta, verificação de qualidade com quarentena, transformação em dbt até um mart e a cópia do mês fechado. Tudo atrás das portas do design.
**Pronto:**
- um comando dispara o fluxo na AWS e no Snowflake, e os testes de unidade da regra de contrato e de qualidade passam sobre fixtures, sem AWS.

**Rastro:** [fluxo de carga diária no HLD](../docs/design/system-design-hld.md#51-carga-diária), [ADR 0009](../docs/decisions/0009-transformar-com-dbt-core.md#decisão), [ADR 0011](../docs/decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#decisão), [ADR 0012](../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#decisão), [ADR 0013](../docs/decisions/0013-manipular-o-lote-da-extracao-em-polars.md#decisão), [ADR 0015](../docs/decisions/0015-validar-o-dado-antes-da-camada-bruta.md#decisão), [`ti-32`](../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#ti-32-leitura-da-bruta), [`ti-11` a `ti-13`](../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-11-soda-aviso-erro), [`ti-35`](../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-35-soda-snowflake-instalacao).

### T6: Reexecução com diferença zero

**Épico:** nenhuma, etapa fechada antes do formato novo.
**Escopo:** Roteiro de reexecução do período sintético e da comparação com o mês fechado (contagem e soma de hash, incluindo a quarentena), e os testes em ambiente real do roteiro de consistência.
**Pronto:**
- o desenvolvedor roda o roteiro na AWS e no Snowflake e a reexecução dá diferença zero; um caso em que a reprodução falha para o fechamento.

**Rastro:** [fluxo de fechamento mensal no HLD](../docs/design/system-design-hld.md#52-fechamento-mensal), [roteiro em ambiente real](../docs/design/lld/consistencia-mes-fechado.md#roteiro-ambiente-real), [`ti-34`](../docs/design/lld/consistencia-mes-fechado.md#ti-34-gravacao-atomica-do-par), [`ti-33`](../docs/decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#ti-33-saida-do-mes-fechado).

### T7: Registrar o resultado dos pontos `ti-` e o tempo da etapa

**Épico:** nenhuma, etapa fechada antes do formato novo.
**Escopo:** Resultado de cada ponto da etapa nos documentos donos, pelo fluxo normal de documentação com `impacto.py`, e o tempo real informado pelo desenvolvedor, na linha "Tempo gasto" do tópico.
**Pronto:**
- `python3 .github/checks/tools/impacto.py` sobre os alvos alterados não deixa dependente desatualizado, `grep -rn <alvo> plan/` também não, os gates de links e de citações passam, e a linha "Tempo gasto" do tópico não contém mais "a registrar".

**Rastro:** [pontos de medição](./topics.md#etapa-0-pontos-de-medicao), [pontos em aberto da consistência](../docs/design/lld/consistencia-mes-fechado.md#pontos-em-aberto), [dono dos fatos da infraestrutura](../docs/design/infrastructure-design/README.md#donos-dos-fatos).

### T8: Papel OIDC e workflow de deploy da CI

**Épico:** nenhuma, etapa fechada antes do formato novo.
**Escopo:** Executa depois da T4, que cria a CI. Código do papel de acesso à AWS por OIDC, de vida curta e restrito por recurso e por prefixo, e do workflow de deploy na homologação e em produção com aprovação manual. O desenho do papel e do workflow sai da rodada curta de design da própria issue. A IA escreve; o desenvolvedor aplica. Ponto em aberto 🧭: o repositório é privado, e revisor obrigatório em ambiente de repositório privado pode não existir no plano da conta (a documentação do GitHub sobre ambientes e deployments diverge por plano, e a API não expõe o plano); a rodada de design confere e, se faltar, decide como a produção para na aprovação.
**Pronto:**
- o deploy dispara sozinho no ambiente de homologação e termina com o run verde, e o de produção para na aprovação manual, sem ser aprovado.
- O comando que prova a parada na aprovação sai da rodada de design.

**Rastro:** [deploy e promoção](../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#deploy-e-promocao), [segredos e credenciais](../docs/design/security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais), [ADR 0016](../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md#decisão), [onde os gates rodam](../docs/design/engineering-guidelines.md#onde-os-gates-rodam).

### T9: Snowflake e orquestração

**Épico:** nenhuma, etapa fechada antes do formato novo.
**Escopo:** Substitui a T3, que o plano antigo trazia (ver os desvios no diário do épico). Executa depois da T2. Código do warehouse XS do Snowflake com esquemas por nível de acesso e da autenticação do dbt por par de chaves, com o segredo no Secrets Manager, e do Airflow em contêiner com o banco de metadados. Inclui o acesso por ECS Exec ao contêiner. O trial de 30 dias do Snowflake abre nesta tarefa, e não antes. A IA escreve; o desenvolvedor aplica e abre a conta. O desenho do código sai da rodada curta de design da própria issue.
**Pronto:**
- o Airflow dispara uma tarefa de teste que passa a data de processamento e conecta ao Snowflake, e as consultas de isolamento e transação (`ti-25`) e de tamanho XS e esquema (`ti-26`) rodam na conta.

**Rastro:** [contêineres no HLD](../docs/design/system-design-hld.md#3-contêineres), [ADR 0007](../docs/decisions/0007-processar-em-batch-diario-com-sql-serverless.md#decisão), [ADR 0008](../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#decisão), [ADR 0017](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#decisão), [`ti-09`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-09-ecs-exec), [`ti-25`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-25-isolamento-e-transacao), [`ti-26`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-26-xs-e-esquema), [`ti-27`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-27-edicoes-em-sao-paulo), [`ti-28`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-28-trial), [`ti-29`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-29-metadados-e-telemetria), [`ti-31`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-31-autenticacao-do-dbt-e-segredo), [`ti-36`](../docs/decisions/0009-transformar-com-dbt-core.md#ti-36-segredo-do-par-de-chaves).

<a name="etapa-1"></a>
## Etapa 1

### T1: Fonte simulada e contrato da source 1

**Épico:** [#297](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/297).
**Escopo:** Um RDS Postgres de fonte com os dois bancos, crédito e pagamentos, compartilhado pela homologação e pela produção, numa pilha própria de fonte, criado e destruído pelo `ops/ambiente.sh`, com o gerador de semente fixa (na forma do dicionário da source 1) semeando ao ligar. O tratamento do RDS no ligar e no desligar e o lugar da pilha no Terraform saem da rodada de design. O contrato ODCS da source 1 em `contracts/`, com a chave `(banco, ID)`, e o mascaramento na borda: o CPF vira o substituto, o estado é derivado do CEP e o contato é descartado. O T1 também atualiza, no documento dono, a [origem do dado da homologação](../docs/design/infrastructure-design/ambientes-operacao-e-recuperacao.md#origem-do-dado-da-homologacao) e a figura de implantação por ambiente, que ainda mostram o banco sintético só na homologação. Fica de fora a extração, que é o T2.
**Pronto:**
- o gerador dá a mesma saída para a mesma semente (teste);
- o contrato valida, e um teste de violação aborta o lote;
- um teste de unidade confere que nenhum CPF nem contato sai da borda;
- o `terraform plan` da pilha de fonte roda sem erro.

**Rastro:** [US8](../docs/intention/user-stories.md#2-user-stories-v1), [réplica de leitura no HLD](../docs/design/system-design-hld.md#3-contêineres), [contrato da source 1](../docs/design/lld/sources/contrato-por-source.md#contrato-source-1), [ficha de carga](../docs/design/lld/sources/cargas.md#ficha-source-1), [dicionário](../docs/design/lld/sources/dicionario-das-sources.md#forma-do-dicionario), [credencial da extração](../docs/design/infrastructure-design/rede-e-chegada-dos-arquivos.md#credencial-da-extracao), [ADR 0006](../docs/decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md#decisão).

### T2: Extração da source 1 para a camada bruta

**Épico:** [#298](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/298).
**Escopo:** O adaptador da réplica Postgres na porta de leitura, com snapshot completo de cada banco, em Polars, e a gravação da partição em Parquet na camada bruta. Entram os pontos `ti-15` e `ti-16`. Fica de fora a qualidade, que é o T3.
**Pronto:**
- o teste do adaptador com fixture passa sem AWS;
- reexecutar a mesma data de processamento grava a mesma partição (teste);
- o lote com coluna 100% nula é tratado (teste);
- a extração roda na homologação e grava a partição dos dois bancos.

**Rastro:** [US8](../docs/intention/user-stories.md#2-user-stories-v1), [carga diária no HLD](../docs/design/system-design-hld.md#51-carga-diária), [ADR 0005](../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#decisão), [ADR 0006](../docs/decisions/0006-ingerir-por-snapshot-de-replica-com-dlt-atras-de-porta.md#decisão), [ADR 0013](../docs/decisions/0013-manipular-o-lote-da-extracao-em-polars.md#decisão), [`ti-15`](../docs/decisions/0013-manipular-o-lote-da-extracao-em-polars.md#ti-15-polars-coluna-nula), [`ti-16`](../docs/decisions/0013-manipular-o-lote-da-extracao-em-polars.md#ti-16-tamanho-tarefa-extracao).

### T3: Qualidade e quarentena da source 1

**Épico:** [#299](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/299).
**Escopo:** Os checks do Soda sobre a bruta da source 1, a quarentena dos registros que violam a qualidade e o limite de rejeitados no fechamento ([regra do erro de registro](../docs/design/engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena)).
**Pronto:**
- um registro que viola a qualidade vai para a quarentena, e o lote segue;
- a carga incremental publica os registros bons, e o fechamento aborta acima do limite;
- os checks rodam contra o Snowflake na homologação.

**Rastro:** [US8](../docs/intention/user-stories.md#2-user-stories-v1), [limite de rejeitados e fechamento mensal](../docs/design/engineering-guidelines.md#limite-rejeitados-e-fechamento-mensal), [carga diária no HLD](../docs/design/system-design-hld.md#51-carga-diária), [ADR 0012](../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#decisão).

### T4: Modelos dbt da carteira do core

**Épico:** [#300](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/300).
**Escopo:** Os modelos `stg`, `int` e `mart` de contratos, parcelas e pagamentos, com o histórico SCD Type 2 derivado e o ponto `ti-24`, os testes unitários e o contrato dbt. O mart da carteira por safra e produto é a base da US4.
**Pronto:**
- o `dbt build` passa na homologação;
- os testes unitários com entradas e saídas mockadas passam;
- o mart da carteira por safra e produto existe com o contrato dbt imposto;
- o `ti-24` tem resultado registrado no diário.

**Rastro:** [US4](../docs/intention/user-stories.md#2-user-stories-v1), [camadas e modelo temporal](../docs/design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#scd2-derivado), [N0 dos marts](../docs/design/lld/modelo-dimensional/modelo-dimensional-marts.md#n0), [ADR 0009](../docs/decisions/0009-transformar-com-dbt-core.md#decisão), [ADR 0017](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#decisão), [`ti-24`](../docs/design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#ti-24-check-cols-corte-anterior).

### T5: DAG, prova da fatia e página HTML da carteira

**Épico:** [#301](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/301).
**Escopo:** A DAG da source 1 no Airflow, com a data de processamento como parâmetro, o mês fechado reproduzível, a fonte faltante sinalizada e o alerta de falha (US10), e a página HTML estática da carteira, gerada do mart N0 por uma tarefa do DAG. Entra o ponto `ti-18`. A página é o último passo do épico, depois da DAG e da prova da fatia, e entra como duas filhas: uma de design da página, feita numa sessão no Claude Design, e a de implementação, bloqueada pela de design. O design sai em seções independentes, um cartão por tema com título, número ou mini-tabela e selo de estado (provisório ou estimado), para as etapas seguintes só acrescentarem blocos. O desenho do bucket e do acesso de leitura da página sai da rodada de design.
**Pronto:**
- a DAG roda a fatia de ponta a ponta na homologação;
- reexecutar o mês dá diferença zero contra o mês fechado;
- uma source faltante marca a prévia, e uma falha gera alerta;
- um comando gera a página HTML, e um teste sobre um mart de fixture confere que ela traz a safra e o produto.

**Rastro:** [US3 e US10](../docs/intention/user-stories.md#2-user-stories-v1), [fechamento mensal no HLD](../docs/design/system-design-hld.md#52-fechamento-mensal), [alerta de atraso no HLD](../docs/design/system-design-hld.md#53-alerta-de-atraso), [igual na reprodução](../docs/design/lld/consistencia-mes-fechado.md#igual-na-reproducao), [fonte faltante](../docs/design/lld/consistencia-mes-fechado.md#fonte-faltante), [pronto de uma fatia](./plano-global.md#pronto-de-uma-fatia), [ADR 0021](../docs/decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md#decisão), [`ti-18`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-18-medicao-rpo-rto-n).

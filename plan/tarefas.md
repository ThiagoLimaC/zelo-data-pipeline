---
Status: Em vigor
Versão: 1.1
Atualizado em: 2026-12-10
---

# Tarefas: detalhe de cada tarefa

> **Escopo:** guarda o detalhe de cada tarefa do plano (escopo, pronto e rastro), em uma seção por tópico, isto é, por etapa. A ficha da etapa e a tabela resumida das tarefas estão em [`topics.md`](./topics.md). O método está na [metodologia](./metodologia.md), e os termos seguem o [glossário](../docs/glossario.md). Tem só as tarefas da etapa 0: a seção da etapa 1 nasce junto com a ficha dela, quando a etapa 0 fecha.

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

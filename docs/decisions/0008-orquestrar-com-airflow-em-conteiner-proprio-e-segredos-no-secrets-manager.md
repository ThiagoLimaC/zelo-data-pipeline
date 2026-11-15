---
Status: Em vigor
Versão: 1.4
Atualizado em: 2026-11-13
---

# 0008. Orquestrar com Airflow em contêiner próprio e guardar segredos no Secrets Manager

## Contexto e problema

O pipeline tem tarefas com dependência entre si (extrair, transformar, testar, fechar o mês), calendário por source e reexecução com data como parâmetro. Alguém precisa agendar, repetir com segurança e avisar. A pergunta é: com que orquestrador, rodando onde, e onde as credenciais das sources ficam guardadas?

## Forças da decisão

- O custo mensal cabe no teto ([restrição 4](../intention/business-context.md#restricao-custo-previsivel-dentro-do-teto), [contexto de negócio, seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis)). O teto base é de ~R$ 301 mil por mês e o conservador, de ~R$ 95 mil, no total da plataforma ([seção 9](../intention/business-context.md#orcamento-teto-plataforma)). Os tetos são os da data desta decisão. Com esses tetos, o custo deixa de ser o fator que mais pesa na escolha do orquestrador.
- Operável por um engenheiro de dados mais o time atual ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)): cada componente do orquestrador é algo que esse time derruba, atualiza e depura.
- Um mês fechado é sempre reproduzível ([restrição 1](../intention/business-context.md#restricao-mes-fechado-reproduzivel)): a execução recebe a data de processamento como parâmetro e a reexecução dá o mesmo resultado ([engineering guidelines, regra 1](../design/engineering-guidelines.md#regra-determinismo-idempotencia)).
- O time de dados é alertado até o fim do dia útil em que a source falha ou passa da data esperada (K8 e US10, [seção 8.3](../intention/business-context.md#calendario-entrega-esperado-sources)). O alerta não pode depender de um recurso do orquestrador que só avalia no fim da execução.
- Credenciais chegam à execução por injeção do ambiente, a partir de um gerenciador de segredos ([security design, seção 8.1](../design/security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais)).
- Dado e processamento ficam no Brasil por padrão ([ADR 0004](./0004-manter-dado-e-processamento-no-brasil-por-padrao.md)), e o processamento é um batch diário ([ADR 0007](./0007-processar-em-batch-diario-com-sql-serverless.md)).
- A ferramenta fica atrás de portas e adaptadores, e a troca precisa ser barata ([guidelines, seção 1.3](../design/engineering-guidelines.md#agnosticismo-de-ferramenta)).

## Opções consideradas

**Orquestrador.**

- **Opção 1: Airflow gerenciado (MWAA).** Menos operação. O ambiente pequeno custa cerca de US$ 358 por mês nos Estados Unidos (≈ R$ 1.970 🧮, preço de lista levantado na avaliação desta decisão), o que é ~2,1% do teto conservador de ~R$ 95 mil e ~0,7% do teto base (tetos da data desta decisão). O preço de São Paulo não foi conferido e tende a ser maior.
- **Opção 2: Airflow em contêiner próprio (ECS ou EC2).** O time opera o scheduler, o API server, o processador de DAG e o banco de metadados. O custo é computação de contêiner e uma instância de banco, sem o adicional do serviço gerenciado.
- **Opção 3: AWS Step Functions.** Sem servidor para operar e cobrança por transição (US$ 0,000025 nos Estados Unidos, com 4.000 transições grátis por mês). A definição é na linguagem ASL, que é específica da AWS, e os limites do fluxo padrão são de 1 ano por execução, 25.000 eventos de histórico, 256 KiB por entrada ou saída e 1 MB de definição, com histórico de 90 dias. A execução de uma tarefa em contêiner usa `ecs:runTask.sync`, e Retry, Catch e TimeoutSeconds cobrem repetição e tempo. Uma falha de topo não é tratável dentro do próprio fluxo, e eventos como `TIMED_OUT` saem pelo EventBridge. Não há SLA nativo.
- **Opção 4: Dagster de código aberto.** Webserver, daemon (sem réplicas) e servidores de code location, com Postgres opcional. É um orquestrador por ativos, com um modelo diferente do de DAG por tarefa, e traz curva de aprendizado e componentes próprios.

**Como rodar o dbt dentro do Airflow.**

- **Opção A: uma tarefa que executa o dbt em contêiner próprio.** O projeto dbt e a imagem ficam independentes do orquestrador.
- **Opção B: Cosmos, que transforma o projeto dbt em tarefas do Airflow.** Pacote de código aberto para o Airflow, com quatro modos de execução: local (o dbt roda no ambiente do próprio worker do Airflow, e as dependências do dbt passam a conviver com as do Airflow), ambiente virtual (isola as dependências e é mais lento), Docker e Kubernetes (exigem uma imagem do dbt e um daemon de Docker ou um cluster). Dá ao Airflow uma tarefa por modelo, com repetição e falha por modelo. A leitura da documentação não verificou o mapeamento de modelos para tarefas nem o comportamento com o adaptador do Snowflake. Por inferência, e não por teste: o modo Docker pede acesso a um daemon, que o Fargate não oferece, e o modo local prende o dbt à imagem do Airflow, o oposto de tarefas portáveis.

**Segredos.**

- **Opção X: AWS Secrets Manager.** US$ 0,40 por segredo por mês e US$ 0,000005 por chamada de API em São Paulo (preço conferido), com rotação e registro de acesso.
- **Opção Y: variável de ambiente sem gerenciador.** Excluída pelo [security design](../design/security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais) (item 3 da seção de segredos e credenciais): só vale se a origem for um gerenciador de segredos.
- **Opção Z: HashiCorp Vault.** Mais recursos que o necessário, e mais um serviço a operar contra a [restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro).
- **Opção W: Parameter Store do Systems Manager.** O parâmetro padrão é gratuito (até 4 KB e 10.000 parâmetros), e o avançado custa US$ 0,05 por parâmetro por mês (até 8 KB e 100.000 parâmetros), com políticas de parâmetro; a chamada de API tem custo só no avançado e na vazão maior. Cabe como gerenciador de segredos do security design (valor cifrado). As páginas lidas não mencionam rotação gerenciada, que é recurso do Secrets Manager, e a diferença de registro de acesso por segredo não foi verificada. Para 10 segredos a diferença de custo é de R$ 22 por mês.

## Decisão

Opção escolhida: "Opção 2, Opção A e Opção X", porque o Step Functions prende a definição do fluxo à AWS e não tem alerta de atraso nativo, e o Airflow em contêiner é o menor formato que cumpre os fatos, com tarefas portáveis. **Ponto a reconfirmar:** o custo não exclui o MWAA (cerca de R$ 1.970 contra ~R$ 842 do plano de controle e do banco de metadados, uma diferença de ~R$ 1.130 por mês, ~0,4% do teto base da data desta decisão, com o preço de São Paulo do MWAA ainda sem conferir), e o MWAA reduz a operação da [restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro). O que sustenta hoje a opção 2 é a portabilidade das tarefas e a verificação do preço; se a [restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro) pesar mais, a opção 1 volta à mesa sem mudar as tarefas em contêiner.

- **Airflow:** versão estável 3.3.2 no momento da avaliação, em contêiner próprio na AWS (ECS com Fargate, ou EC2, a escolha fica na implementação). O time opera scheduler, API server, processador de DAG e banco de metadados.
- **Tarefas portáveis:** cada etapa (extração com dlt, transformação com dbt, testes de qualidade) roda como tarefa em contêiner, com a data de processamento como parâmetro. O orquestrador agenda e repete, e não contém regra de negócio. Trocar o orquestrador é reescrever o agendamento, e não as etapas. É o desempate pela facilidade de troca, depois do filtro de custo e de operação.
- **Alerta de atraso:** o SLA clássico do Airflow só é avaliado no fim da execução da DAG, e os Deadline Alerts ainda são experimentais. O alerta de K8 e US10 é, por isso, uma verificação própria da data esperada de cada source (P26), tratada na decisão de observabilidade, e não depende do orquestrador.
- **Dbt no Airflow:** uma tarefa que executa o dbt em contêiner próprio, e não o Cosmos. O Cosmos devolve a visão por modelo, mas no modo que cabe no Fargate (local) prende o dbt à imagem do Airflow, e os demais modos pedem daemon de Docker ou cluster.
- **Segredos:** AWS Secrets Manager, injetado na execução da tarefa. Nenhum segredo entra no repositório. O Parameter Store é alternativa viável e custa menos (R$ 22 por mês a menos para 10 segredos), mas o Secrets Manager traz a rotação gerenciada e o registro de acesso por segredo que o security design pede, e a diferença de custo é desprezível diante dos tetos.

## Consequências

### Positivas

- O custo é computação de contêiner e uma instância de banco, abaixo do MWAA (cerca de R$ 1.130 por mês a menos só no plano de controle e no banco, com o preço do MWAA em São Paulo ainda sem conferir).
- As tarefas são contêineres: o mesmo dbt e o mesmo dlt rodam fora do Airflow, e o orquestrador pode ser trocado.
- A reexecução com data como parâmetro cabe no modelo de DAG com data lógica.
- O Secrets Manager registra cada acesso a segredo, como o security design pede.

### Negativas

- O time opera três componentes do Airflow e o banco de metadados: patch, atualização de versão, backup e monitoramento são trabalho do time ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)).
- O Airflow roda o dia inteiro mesmo com uma execução de poucas horas, e o custo fixo é a maior linha do orquestrador.
- Executar o dbt como uma tarefa só dá ao Airflow uma visão grossa: a falha de um modelo aparece no log do dbt e não como tarefa própria. O Cosmos devolveria esse detalhe e fica como evolução, com o gatilho descrito em Mais informações.
- Os segredos do Secrets Manager custam por segredo, e o número de segredos cresce com as sources.

## Custo mensal

Preços conferidos na tabela oficial da AWS para São Paulo: Fargate US$ 0,0696 por vCPU-hora e US$ 0,0076 por GB-hora (x86); Secrets Manager US$ 0,40 por segredo; RDS para PostgreSQL db.t4g.micro US$ 0,034 por hora e disco US$ 0,219 por GB por mês. Câmbio de R$ 5,50 (valor da data desta decisão; o vigente está na [linha do câmbio](../design/infrastructure-design/componentes-e-custo.md#premissa-cambio) do documento de infraestrutura).

| Linha | Premissa 🧮 | v1 |
| --- | --- | --- |
| Plano de controle do Airflow no Fargate | scheduler 1 vCPU e 2 GB, API server e processador de DAG de 0,5 vCPU e 1 GB cada (2 vCPU e 4 GB), 730 h | R$ 681 |
| Banco de metadados | Postgres gerenciado db.t4g.micro (US$ 0,034 por hora, 730 h) e 20 GB de disco (US$ 0,219 por GB por mês), porte assumido | R$ 161 |
| Tarefas em contêiner (dlt, dbt, testes) | 4 vCPU e 16 GB por 90 h por mês | R$ 198 |
| Secrets Manager | 10 segredos | R$ 22 |
| **Total** | | **R$ 1.062** |

No v1 são ~0,35% do teto base e ~1,1% do conservador. Os tetos são os da data desta decisão, e os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma). Usar processador ARM no Fargate (US$ 0,0557 por vCPU-hora e US$ 0,00612 por GB-hora, preço conferido) leva o plano de controle de R$ 681 a R$ 546, um corte de R$ 135 por mês, ao custo de imagens ARM. Para comparação, o MWAA pequeno custaria cerca de R$ 1.970 por mês só no preço dos Estados Unidos, maior que toda esta tabela.

## Mais informações

- Fontes: documentação de limites e preço do Step Functions, de arquitetura do Dagster e de SLA e Deadline Alerts do Airflow 3, página de preço do Secrets Manager, documentação de limites e preço do Parameter Store, modos de execução do Cosmos e tabela de preço do RDS para PostgreSQL em São Paulo, lidos durante a avaliação desta decisão.
- Gatilhos de revisão: o time gastar mais horas por mês operando o Airflow do que o ganho de custo sobre o MWAA justifica (medir na implementação); a diferença de custo para o MWAA deixar de compensar a operação ([restrição 5](../intention/business-context.md#restricao-operavel-por-um-engenheiro)), ponto a reconfirmar já na implementação; ou o Airflow 3 trazer alerta de atraso estável, caso em que a verificação própria pode ser reavaliada.
- <a name="ti-17-cosmos-mapeamento"></a>Gatilho do Cosmos: o time precisar de repetição ou de falha por modelo dbt no Airflow, ou o dbt passar a rodar no mesmo ambiente do Airflow por outra razão. A verificação pendente é o mapeamento de modelos para tarefas e o comportamento com o adaptador do Snowflake, a testar na implementação.
- Gatilho do Parameter Store: o número de segredos crescer a ponto de a cobrança por segredo pesar, ou a rotação gerenciada se mostrar desnecessária. A rotação e o registro de acesso do Parameter Store ficam a verificar na implementação.
- Revisão de 2026-11-13: o adaptador do dbt citado na Opção B e no gatilho do Cosmos passa a ser o do Snowflake. A decisão e os valores datados desta ADR não mudam. O par de chaves do dbt no Snowflake soma segredos à tabela acima (ver o [security design](../design/security-design/acesso-segredos-e-logs.md#81-segredos-e-credenciais)).

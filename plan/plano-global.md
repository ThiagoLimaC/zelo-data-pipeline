---
Status: Em vigor
Versão: 1.9
Atualizado em: 2026-12-16
---

# Plano global de implementação do pipeline v1

> **Escopo:** a sequência macro em que o pipeline é construído: as etapas, as dependências entre elas, o pronto de uma fatia, as milestones, os pontos de medição e os itens adiados. É a parte do plano que muda a cada etapa. Os níveis de planejamento, o ritmo e as regras de pronto estão na [metodologia](./metodologia.md), e o fluxo de trabalho da IA, no [`prompt.md`](./prompt.md). Os termos seguem o [glossário](../docs/glossario.md). Este plano não decide design: cada etapa aponta para o design que a sustenta.
>
> **Convenção:** a marca 🧭 indica proposta do plano sem fonte direta, a confirmar na rodada curta de design da etapa. A ligação de uma etapa às user stories é essa proposta, porque nenhum documento de design atribui user stories a sources.

<a name="principio-de-sequencia"></a>
## 1. Princípio de sequência

- **Fatias verticais.** Cada etapa constrói uma fatia de ponta a ponta (fonte, bruta, tratada, mart e consumo), e não uma camada por vez. Uma fatia termina com algo consumível que o negócio consegue conferir.
- **Uma etapa por source.** Uma source é um processo de negócio, e é essa a unidade da etapa. As user stories consolidadas (US1, US2 e US11) dependem de várias sources e vêm depois das sources de que dependem.
- **Primeiro o maior risco.** A source 1 (core de empréstimos) vem primeiro como a fatia de maior risco técnico. As demais seguem por valor e viabilidade. A ordem decidida é: sources 8, 3, 5, 7 e 4.
- **Esqueleto antes das fatias.** A etapa 0 monta a base compartilhada e prova, na AWS e no Snowflake, um fluxo sintético completo. Assim os pontos que o design marca como "a confirmar em ambiente real" são exercitados cedo.

O fundamento é a prática de fatiamento vertical, de processo de negócio como unidade (modelagem dimensional) e de esqueleto e tracer bullet (desenvolvimento incremental). A aplicação ao Zelo é leitura do projeto 🧭, e o material de pesquisa não vive neste repositório.

<a name="etapas"></a>
## 2. Etapas

| Etapa | Escopo | User stories 🧭 | Componentes do HLD | Depende de | Termina com |
| --- | --- | --- | --- | --- | --- |
| 0 | Base compartilhada e esqueleto: infraestrutura mínima, integração contínua (CI), gates e fluxo sintético | nenhuma | [contêineres da base, em versão mínima, sem Grafana, Power BI e Excel](../docs/design/system-design-hld.md#3-contêineres) | nenhuma | fluxo sintético na AWS e no Snowflake, da borda ao mês fechado, com reexecução de diferença zero |
| 1 | Source 1, core de empréstimos | US3, US8, US10 e a base da US4 (carteira por safra e produto) | função de extração, camada bruta, mapa de identificadores, transformação, Snowflake, quarentena, mês fechado e a [página da carteira](../docs/decisions/0021-consumir-a-carteira-em-pagina-html-estatica.md#decisão) | 0 | a carteira do core consumível em página HTML, só o N0, com mês fechado reproduzível |
| 2 | Source 8, financeiro e contábil | US7 e alimenta a US2 (core contra o contábil) | bucket de entrada, camada bruta, transformação e mês fechado | 1 | a conciliação do core com o contábil conferível pela Controladoria |
| 3 | Source 3, parceiros de originação | US5 | função de extração (API), NAT, camada bruta e transformação | 1 | a rentabilidade-base por parceiro, conferível por Parcerias |
| 4 | Source 5, cobrança | US9 | bucket de entrada, camada bruta e transformação | 1 | o custo de cobrança por real recuperado, conferível por Cobrança |
| 5 | Source 7, funding e cessão | alimenta a US1 | bucket de entrada, camada bruta e transformação | 1 | a visão de funding e cessão conferível pela Tesouraria |
| 6 | Source 4, bureaus | US6 | função de extração (API), NAT, camada bruta e transformação | 1 | o custo de bureau por contrato aprovado, conferível por Risco |
| 7 | Consolidação | US1, US2 (completa) e US11 | transformação, Snowflake, mês fechado e a página da carteira | 2, 3, 4, 5 e 6 | a rentabilidade líquida do mês e o resumo em texto das causas da variação |

As user stories estão na [tabela do produto](../docs/intention/user-stories.md#2-user-stories-v1), e os contêineres estão no [HLD](../docs/design/system-design-hld.md#3-contêineres). A etapa 0 não tem user story: ela entrega a base que todas as outras usam.

**Dependências.** As etapas de 2 a 6 dependem só da etapa 1 e podem trocar de ordem entre si sem quebrar o plano. A etapa 7 depende de todas as sources de que as consolidadas precisam.

**Experimento de paralelismo.** A partir da etapa 3 (numeração deste plano) e depois de uma source fechada, o desenvolvedor pode testar um implementador por source, com uma cópia de trabalho (worktree) por agente. A métrica é o tempo ganho contra os conflitos resolvidos.

<a name="pronto-de-uma-fatia"></a>
## 3. Pronto de uma fatia

Uma etapa de source só fecha quando a fatia atende as quatro condições, todas verificáveis por comando, teste ou gate:

- **Mês fechado reproduzível:** reexecutar o período dá o mesmo resultado ([consistência do mês fechado](../docs/design/lld/consistencia-mes-fechado.md#igual-na-reproducao)).
- **Gate de qualidade:** o contrato aborta o lote e a qualidade vai para a quarentena ([regra do erro de registro](../docs/design/engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena)).
- **Dado pessoal mascarado:** o mascaramento vale na borda de entrada ([regra do dado pessoal](../docs/design/engineering-guidelines.md#regra-dado-pessoal-mascarado-na-borda)).
- **Fonte faltante sinalizada:** a prévia sai marcada onde falta dado ([fonte faltante](../docs/design/lld/consistencia-mes-fechado.md#fonte-faltante)).

A etapa 0 tem pronto próprio, no seu tópico, porque o fluxo dela é sintético.

<a name="etapas-em-topics"></a>
## 4. Etapas em `topics.md`

A ficha de cada etapa e a tabela resumida das tarefas dela moram em [`topics.md`](./topics.md), uma seção por etapa, e o detalhe das tarefas mora em [`tarefas.md`](./tarefas.md). A seção de uma etapa nasce quando a etapa anterior fecha, do aprendizado dela, e por isso não é escrita antes. A etapa 1 já tem a seção, e os nomes das etapas 2 a 7 são provisórios e entram quando cada seção nasce. A etapa de source 1 abre o [molde de cinco épicos](./metodologia.md#molde-de-cinco-epicos), e as etapas 2 e 3 o seguem como os modelos de arquivo e de API. A etapa 0, a primeira, já está nesse formato.

<a name="milestones"></a>
## 5. Milestones

Cada etapa é uma milestone do GitHub (tópico, etapa e milestone, 1 para 1 para 1), e a milestone dá a visão do andamento da etapa, e o prazo acompanha a etapa, conforme a [metodologia](./metodologia.md#ritmo). Só a primeira tem prazo justificado.

| Milestone | Etapa | Período | Prazo e justificativa |
| --- | --- | --- | --- |
| Etapa 0, base e esqueleto | 0 | 2026-11-09 a 2026-11-20 (valor inicial, a revisar quando a T9 abrir) | ver abaixo |
| Etapa 1, core de empréstimos | 1 | prazo 2026-12-20 | prazo de 4 dias decidido pelo desenvolvedor, sem medição que o justifique 🧭 |
| Etapas 2 a 7 | 2 a 7 | definido ao abrir cada etapa | sem medição de tempo de implementação, qualquer prazo seria um palpite sem base |

**Justificativa do prazo da etapa 0 🧭.** A etapa 0 tem oito tarefas (a lista está na [ficha dela](./topics.md#etapa-0-tarefas)), com a T9 no lugar da T3, e a folga é nula. O período inicial dava nove dias úteis, porque 2026-11-20 é feriado nacional (Consciência Negra), mas restam quatro (de 2026-11-16 a 2026-11-19) e nenhuma tarefa está marcada como feita, então o prazo de 2026-11-20 não se cumpre. O prazo fica a revisar quando a T9 abrir, sem data nova, porque este plano recusa prazo sem medição. A meta de trabalho é um PR por dia 🧭 (issues pequenas, [engineering guidelines](../docs/design/engineering-guidelines.md#62-issue-pequena)). O prazo é hipótese a medir: o tempo real de cada tarefa entra na ficha da etapa e calibra o prazo da etapa 1. O milestone no GitHub é ajuste do desenvolvedor.

**Plano da etapa 0.** Primeiro a rodada de design da ferramenta de infraestrutura como código (IaC, em escopo mínimo), que a T1 resolveu com a [ADR 0016](../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md#decisão), depois a infraestrutura, a CI e os gates, o papel de acesso por OIDC e o deploy da CI (a T8, que executa depois da CI mas fica ao fim da lista), o fluxo sintético, a reexecução com diferença zero e a medição dos pontos `ti-`. O Snowflake e o Airflow (a T9, que tomou o lugar da T3) executam depois da infraestrutura e antes do fluxo sintético, e ficam ao fim da lista porque a T9 entrou depois da lista aprovada. A ordem exata está nas [tarefas da etapa 0](./tarefas.md#etapa-0).

**Critério de saída da fase de planejamento.** O plano global está aprovado, a ficha da etapa 0 está escrita e o `CLAUDE.md` aponta para o [`prompt.md`](./prompt.md), de modo que a primeira tarefa pode ser aberta sem decisão de planejamento pendente.

<a name="pontos-ti"></a>
## 6. Pontos de medição por etapa

Os 38 pontos `ti-` não geram issue. Cada um mora na âncora do documento dono. Esta seção atribui cada ponto a uma etapa, e a ficha da etapa em `topics.md` traz a medida e o roteiro dos pontos que lhe cabem, em "Pontos de medição". A tabela mostra em que etapa cada ponto é exercitado 🧭, e a rodada curta de design da etapa pode mudar a atribuição. Os pontos `ti-01`, `ti-02`, `ti-03`, `ti-04`, `ti-05`, `ti-06`, `ti-14` e `ti-19` foram substituídos pelos pontos novos na troca do warehouse, e a tabela lista só os vigentes (a [ADR 0017](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md) tem o histórico). O ponto [`ti-07`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-07-papeis-replica) fechou como não necessário em 2026-12-16, porque a fonte simulada da etapa 1 não tem primário e réplica, e sai da lista da etapa 1. Os pontos [`ti-30`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-30-gateway-do-power-bi) e [`ti-37`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-37-power-bi-refresh-snowflake) fecharam como não necessários em 2026-12-16, com a troca do Power BI pela página HTML, e saem da lista da etapa 1. Os pontos de `ti-25` em diante são dos documentos donos, e a atribuição deles à etapa 0 ou à 1 é proposta do plano 🧭.

| Etapa | Pontos |
| --- | --- |
| 0 | [`ti-25`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-25-isolamento-e-transacao), [`ti-26`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-26-xs-e-esquema), [`ti-27`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-27-edicoes-em-sao-paulo), [`ti-28`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-28-trial), [`ti-29`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-29-metadados-e-telemetria), [`ti-31`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-31-autenticacao-do-dbt-e-segredo), [`ti-32`](../docs/decisions/0005-armazenar-em-s3-com-parquet-e-camada-tratada-em-tabelas-nativas.md#ti-32-leitura-da-bruta), [`ti-33`](../docs/decisions/0011-congelar-o-mes-fechado-como-copia-imutavel-versionada.md#ti-33-saida-do-mes-fechado), [`ti-34`](../docs/design/lld/consistencia-mes-fechado.md#ti-34-gravacao-atomica-do-par), [`ti-36`](../docs/decisions/0009-transformar-com-dbt-core.md#ti-36-segredo-do-par-de-chaves), [`ti-08`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-08-sobrescrita-data-modificacao), [`ti-09`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-09-ecs-exec), [`ti-10`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-10-trafego-nat), [`ti-11`, `ti-12` e `ti-13`](../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-11-soda-aviso-erro), [`ti-35`](../docs/decisions/0012-garantir-qualidade-com-contrato-odcs-testes-de-dados-e-observabilidade-em-cloudwatch.md#ti-35-soda-snowflake-instalacao) |
| 1 | [`ti-15` e `ti-16`](../docs/decisions/0013-manipular-o-lote-da-extracao-em-polars.md#ti-15-polars-coluna-nula), [`ti-18`](../docs/design/infrastructure-design/pontos-em-aberto.md#ti-18-medicao-rpo-rto-n), [`ti-24`](../docs/design/lld/modelo-dimensional/camadas-e-modelo-temporal.md#ti-24-check-cols-corte-anterior) |
| Quando houver gatilho | [`ti-17`](../docs/decisions/0008-orquestrar-com-airflow-em-conteiner-proprio-e-segredos-no-secrets-manager.md#ti-17-cosmos-mapeamento) (o time precisar de repetição por modelo dbt), [`ti-20`](../docs/design/infrastructure-design/componentes-e-custo.md#ti-20-precos-sao-paulo) (a ADR do motor de consulta ser reaberta), [`ti-21`](../docs/design/engineering-guidelines.md#ti-21-retarget-pr-empilhado) (primeira pilha real de PR), [`ti-22`](../docs/design/engineering-guidelines.md#ti-22-botao-revert) (primeiro revert) e [`ti-23`](../docs/design/engineering-guidelines.md#ti-23-gh-stack) (o GitHub documentar o comportamento sob squash) |

<a name="itens-adiados"></a>
## 7. Itens adiados

Cada item adiado tem a pré-condição que o libera. As pré-condições são propostas do plano 🧭, a confirmar quando o item for aberto.

| Item | Pré-condição |
| --- | --- |
| Banca de revisão antes do PR (lentes distintas, somente leitura) e implementador por tarefa (sem commit, sem push, dentro da [matriz de ação por ambiente](../docs/design/engineering-guidelines.md#limites-da-ia)) | a etapa 0 pronta e a definição de escopo, lentes, permissões e formato de relatório de cada um. Entram como experimento, com a justificativa escrita da [regra de entrada](./metodologia.md#multiagente) |
| Paralelismo entre sources, com um implementador por source | a etapa 3 em andamento e uma source fechada; métrica de tempo ganho contra conflitos resolvidos |
| `impacto.py` listar também os dependentes em `plan/`, só para listagem, sem mudar a lista do gate de citações | issue própria, com revisão por subagente porque altera um script que o gate reaproveita. Enquanto não existe, vale o `grep -rn <alvo> plan/` da [metodologia](./metodologia.md#citacao-e-rastro) |
| Runbook | a etapa 1 fechada, quando houver uma operação real a registrar |
| Playbook de incidente | o primeiro fechamento mensal real executado |
| Enforcement automático das guidelines além dos hooks da etapa 0 | a CI da etapa 0 rodando os gates e duas etapas medidas |
| Acesso a metadados da transformação | o primeiro projeto de transformação existir e a necessidade aparecer em medição |
| Revisão automática de PR | a banca de revisão definida |
| Workflow de criação de componentes | dois componentes do mesmo tipo criados à mão, com o padrão repetido |
| ID estável por user story e por contêiner do HLD | as tarefas apontam hoje para a tabela ou para o título da seção. A issue própria muda alvo citado e roda o `impacto.py` antes |
| Critério de tamanho das issues de implementação | a etapa 0 medida: o tempo por tarefa mostra se o tamanho cabe em um PR de um dia |

<a name="pontos-em-aberto"></a>
## 8. Pontos em aberto

- **Hooks adicionais.** Além do hook mínimo que guarda os limites, outros hooks podem entrar depois, conforme o uso mostrar a necessidade.
- **Testes de formato.** Os critérios de avaliação dos três testes de formato estão na [metodologia](./metodologia.md#testes-de-formato) e se aplicam ao fechar a etapa 1.

<a name="hipotese-e-tempo"></a>
## 9. Hipótese e tempo real

A hipótese de que um design longo acelera a implementação é provada pelo tempo real de cada etapa, registrado na ficha da etapa. A etapa 0 é a primeira medida, e o registro começa nela.

<a name="execucao-do-portfolio"></a>
## 10. Execução do portfólio

O projeto é a adaptação de um cenário real para um portfólio. O design nasceu como simulação o mais próxima possível do real, sem medir antes as consequências de rodá-lo numa conta de portfólio. Por isso o que a documentação da AWS ou do Snowflake diz (região, duração do plano gratuito, crédito, serviços cobertos) não entra neste plano ao pé da letra: cada ponto é discutido contra a adaptação, e a resposta vira decisão de design, não regra do plano. A etapa 0 existe também para isso: monta a infraestrutura inicial e, ao mesmo tempo, avalia o que a conta de portfólio permite 🧭.

Esta seção vale só para a etapa 0. O projeto é de portfólio: a conta AWS não tem o warehouse anterior, e o pipeline roda uma vez, não em carga contínua. O custo da empresa, que segue dimensionado em 60 horas de uso por mês, é outro assunto e está na [linha do uso do Snowflake](../docs/design/infrastructure-design/componentes-e-custo.md#premissa-uso-snowflake).

- **Região.** A conta de portfólio só acessa us-east-2 (Ohio), e São Paulo exige um upgrade que não foi ativado ([conta AWS e custo da janela](./topics.md#etapa-0-conta-aws)). A etapa 0 fixa us-east-2 como adaptação, no código da infraestrutura e nos recursos que ela abre, pela [ADR 0018](../docs/decisions/0018-fixar-us-east-2-como-regiao-da-etapa-0-no-portfolio.md#decisão). Isso desvia da [ADR 0004](../docs/decisions/0004-manter-dado-e-processamento-no-brasil-por-padrao.md#decisão) (dado e processamento em `sa-east-1`) só enquanto o projeto for de portfólio, com dado sintético e sem dado pessoal real. O design de produção segue em São Paulo, e voltar a ele é trocar a região no código 🧭.
- **Janela.** A execução cabe em uma janela de até 2 horas, premissa do desenvolvedor 🧮.
- **Dado.** Só dado sintético de semente fixa, sem dado pessoal real ([contratos e dados](./topics.md#etapa-0-contratos-e-dados) da etapa 0).
- **Trial.** O trial do Snowflake dura 30 dias, informado pelo desenvolvedor, a região foi medida (`AWS_SA_EAST_1`), e o crédito e a edição não serão medidos, porque o ponto fechou como não necessário 🧭 ([`ti-28`](../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#ti-28-trial)). Ele abre na T9, e não antes, e as tarefas T5 a T7 ficam dentro dos 30 dias. O primeiro trial venceu, e o segundo abriu em 2026-12-15, com a mesma região e a mesma edição: a janela de 30 dias dele cobre a etapa 1.
- **Desligamento.** Ao fim da etapa, o desenvolvedor desliga o que ela abriu na AWS e no Snowflake 🧭. A IA não apaga nada na nuvem do projeto ([matriz de ação por ambiente](../docs/design/engineering-guidelines.md#limites-da-ia)).

As etapas de 1 a 7 decidem a execução na ficha de cada uma 🧭, porque 30 dias de trial não cobrem a sequência inteira e este plano recusa palpite sem medição.


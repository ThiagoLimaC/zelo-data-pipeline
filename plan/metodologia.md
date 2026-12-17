---
Status: Em vigor
Versão: 2.4
Atualizado em: 2026-12-16
---

# Metodologia de planejamento da implementação

> **Escopo:** define os cinco níveis de planejamento da implementação, o ritmo (uma milestone por etapa), o molde de cinco épicos por etapa de source, o pronto em três níveis e o que fazer quando uma tarefa está errada. É a parte estável do plano: muda só quando o método muda. O fluxo de trabalho da IA, passo a passo, é do [`prompt.md`](./prompt.md). A sequência das etapas e os itens adiados estão no [plano global](./plano-global.md), e os termos seguem o [glossário](../docs/glossario.md). Este documento não repete decisão de design: aponta para o dono.
>
> **Testes de formato:** três escolhas deste plano são experimento, com critério de avaliação na [seção 9](#testes-de-formato): a ficha da etapa com a tabela resumida das tarefas (`topics.md`), o detalhe das tarefas (`tarefas.md`) e o diário por épico (`registry-plan/`). Nenhuma vale por decreto: o desenvolvedor pode cancelar qualquer uma.

<a name="niveis"></a>
## 1. Os cinco níveis de planejamento

Os cinco níveis ficam em duas tabelas, porque três são planos do trabalho e dois são regras e acompanhamento do agente. Cada nível tem dono, o que cobre, onde vive e quando nasce.

<a name="planos-de-trabalho"></a>
### 1.1 Planos de trabalho

| Nível | Dono | O que cobre | Onde vive | Quando nasce |
| --- | --- | --- | --- | --- |
| Global | desenvolvedor | sequência macro das etapas, dependências entre elas, itens adiados e o ritmo em milestones | [`plano-global.md`](./plano-global.md) | uma vez, antes da primeira tarefa |
| Tópico | desenvolvedor | a ficha de uma etapa: objetivo, componentes, contratos e dados, pontos de medição, pronto da etapa, fora de escopo e tempo gasto, mais a tabela resumida das tarefas. Uma etapa é um tópico e uma milestone do GitHub, 1 para 1 para 1 | [`topics.md`](./topics.md), uma seção por etapa | a seção de cada etapa nasce quando a etapa anterior fecha |
| Tarefas | desenvolvedor, com apoio da IA | o detalhe de cada tarefa da etapa: escopo, pronto verificável e linha "Rastro:". A tarefa é o épico do GitHub, e a issue filha dele é o PR pequeno. Editável, com cada mudança datada em "Desvios" do diário. O como implementar sai da rodada curta de design da issue filha e fica no diário | [`tarefas.md`](./tarefas.md), em seções por tópico (não há pasta de tarefas) | junto com a ficha da mesma etapa |

<a name="regras-e-acompanhamento-do-agente"></a>
### 1.2 Regras e acompanhamento do agente

| Nível | Dono | O que cobre | Onde vive | Quando nasce |
| --- | --- | --- | --- | --- |
| Prompt | desenvolvedor | o fluxo de implementação da IA (dono: [`prompt.md`](./prompt.md)), o `CLAUDE.md` como índice curto com uma linha que aponta para ele, e `.claude/` com permissões (`settings.json`) e hooks para as proibições. Dois subagentes (revisor e implementador, em contexto limpo) ficam para depois | [`prompt.md`](./prompt.md), [`CLAUDE.md`](../CLAUDE.md) e a pasta `.claude/` | o prompt, o `CLAUDE.md` e os arquivos de `.claude/` são preparados com o plano global, e o desenvolvedor instala os de `.claude/` antes da primeira tarefa da etapa 0. Os subagentes nascem quando forem definidos (ver os [itens adiados](./plano-global.md#itens-adiados)) |
| Plano nativo da IA e diário (`registry-plan/`) | a IA | o acompanhamento interno de uma sessão, que não é versionado, e o registro durável dele por épico: o estado, os desvios do épico com data e motivo e, por issue filha, o plano aprovado na rodada de design, a evidência da revisão e as decisões que viraram ADR ou correção. O diário nunca é dono de decisão | o plano nativo não é versionado; o diário vive em [`registry-plan/`](./registry-plan/TEMPLATE.md), uma pasta por etapa e um arquivo por épico | o plano nativo a cada sessão, e o diário quando o épico abre, com uma seção nova a cada issue filha, na rodada curta de design. Não substitui nenhum dos quatro níveis acima |

O nível de prompt segue a fronteira entre o que é contexto e o que é imposição. Instrução em texto é contexto, e proibição rígida vai em hook ou em permissão, conforme as [engineering guidelines](../docs/design/engineering-guidelines.md#imposicao-deterministica). Por isso os limites da [matriz de ação por ambiente](../docs/design/engineering-guidelines.md#limites-da-ia), que o `CLAUDE.md` aponta, têm hook ou permissão, instalados antes da primeira tarefa da etapa 0, na primeira milestone de implementação, como as guidelines preveem. As permissões (`permissions.deny` e `permissions.ask`) são a camada principal, e um hook mínimo cobre só os contornos que o prefixo da permissão não pega. Um hook é uma barreira e não um isolamento: ele não substitui a proteção de `main` nem o desenvolvedor.

<a name="como-uma-etapa-vive"></a>
## 2. Como uma etapa nasce, roda e fecha

1. **Nasce.** A seção da etapa em `topics.md` e as tarefas dela em `tarefas.md` são escritas quando a etapa anterior fecha, e junto nasce a milestone do GitHub. O plano global traz só uma linha por etapa até lá, para o plano não gastar esforço em etapa cujo aprendizado ainda não existe. Cada tarefa abre um épico no GitHub e um diário em `registry-plan/`.
2. **Roda.** Cada épico se divide em issues filhas pequenas, cada uma com uma branch e um PR com squash ([engineering guidelines, issue pequena](../docs/design/engineering-guidelines.md#62-issue-pequena)), ligadas à milestone da etapa. O PR de cada filha atualiza o diário do épico: o estado, a seção da issue e, se houver mudança, uma linha em "Desvios". `topics.md` e `tarefas.md` não guardam estado, e a visão da etapa vem da milestone.
3. **Fecha.** A etapa fecha quando o pronto da etapa (ver [o pronto](#pronto)) passa. O estado de cada épico passa a concluído no diário, a milestone fecha e a linha "Tempo gasto" da ficha recebe o tempo real. O que a etapa planejou fica no histórico do git, e os "Desvios" contam o que mudou depois.

<a name="molde-de-cinco-epicos"></a>
### 2.1 Molde de cinco épicos por etapa de source

A etapa de source 1 do [plano global](./plano-global.md#etapas) abre o molde, e as etapas 2 e 3 são os modelos de arquivo e de API, porque a source 1 é a única réplica e não serve de modelo a outra source do mesmo tipo. Cada uma das três tem cinco épicos, um por camada, na ordem em que a fatia se monta. As etapas seguintes partem do mesmo molde e o ajustam na ficha, conforme o que a etapa anterior ensinar.

| Épico | Camada | O que cobre |
| --- | --- | --- |
| T1 | fonte e contrato | a source, o contrato de dados e o mascaramento na borda |
| T2 | extração | a função de extração ou a chegada do arquivo, e a camada bruta |
| T3 | qualidade | as regras de qualidade, a quarentena e o limite de rejeitados |
| T4 | dbt | a camada tratada e os marts |
| T5 | DAG e prova da fatia | a orquestração e o [pronto de uma fatia](./plano-global.md#pronto-de-uma-fatia) |

- **O "Pronto" do épico é técnico.** Cada épico fecha por comando, teste ou gate, sem depender de leitura. O que o negócio consegue conferir é o "consumível", e ele pertence à etapa: aparece no pronto da etapa, na ficha, e não em um épico isolado.
- **Cada filha cabe em um PR de um dia.** O épico se divide até a filha ter essa medida, e as filhas pequenas preenchem o diário com "não exigida" ou "nenhuma" onde o campo não se aplica.

<a name="modo-de-trabalho"></a>
## 3. Modo de trabalho da IA

- **Autônoma dentro da etapa, para ao fim dela.** Dentro de uma etapa do plano a IA executa as tarefas aprovadas sem pedir confirmação a cada parte, e ao fim da etapa para e espera o desenvolvedor. Pergunta quando a tarefa não cobre o caso, e a pergunta cita a decisão que falta.
- **Rodada curta de design por issue.** Toda issue de implementação começa com uma rodada curta de design, na própria sessão da issue: a IA traz só o que ficou ambíguo, uma pergunta por vez, antes de escrever código. O plano aprovado nessa rodada é registrado na seção da issue, no diário do épico. Não há nova fase longa de design global.
- **Limites que não mudam.** Vale a [matriz de ação por ambiente](../docs/design/engineering-guidelines.md#limites-da-ia), dona do limite, inclusive na infraestrutura.
- **Tarefa editável, com registro.** A tarefa aprovada pode mudar, e cada mudança fica datada em "Desvios". Se o "Pronto" muda, vale o disjuntor da [tarefa errada](#tarefa-errada).

<a name="pronto"></a>
## 4. Pronto em três níveis

Todo critério de pronto se verifica por comando, teste ou gate. Um critério que só se confere por leitura não é critério de pronto.

| Nível | Genérico (vale sempre) | Específico |
| --- | --- | --- |
| Tarefa (épico) | os critérios da tarefa passam; os gates do PR de cada filha passam ([gates](../docs/design/engineering-guidelines.md#gates)); a revisão exigida foi feita; nenhum segredo nem dado real entra; o estado do diário passou a concluído | no "Pronto" da tarefa, em `tarefas.md` |
| Etapa | o pronto da ficha passa; a etapa termina com algo consumível, isto é, algo que o negócio ou o time de dados consegue conferir sem ler código | na seção "Pronto da etapa" da ficha, em `topics.md`. Uma etapa de source inclui sempre o [pronto de uma fatia](./plano-global.md#pronto-de-uma-fatia) |
| Projeto | todas as sources do v1 fechadas e as user stories consolidadas consumíveis, conforme o [plano global](./plano-global.md#etapas) | no plano global |

**Pontos `ti-` não são critério de pronto.** Os 38 pontos de medição levantados no design (âncoras com o prefixo `ti-`, nos documentos donos) são pontos de passagem: pedem um teste ou uma medição antes de uma decisão. O plano global atribui cada ponto a uma etapa, e a ficha da etapa traz a medida e o roteiro dos que lhe cabem, em "Pontos de medição". A ficha da etapa os acha por busca do prefixo. O resultado de um ponto entra no documento dono pelo fluxo normal de documentação, e um ponto não vira issue por si só. Registrar o resultado é uma tarefa, mas o resultado não é critério de pronto da etapa.

<a name="tarefa-errada"></a>
## 5. Tarefa errada e disjuntor

- **Editar, com registro.** Uma tarefa errada se corrige no lugar, em `tarefas.md`, e a mudança vira uma linha datada em "Desvios" do diário do épico, com o motivo. Um desvio de rotina, como trocar a ordem de duas tarefas ou dividir uma, não trava o trabalho.
- **Desvios no diário.** "Desvios" é livre: cada mudança é uma linha com data, o que mudou em relação ao aprovado e por quê. Ela fica no diário do épico, e não na ficha nem em `tarefas.md`.
- **Disjuntor.** Só a mudança do "Pronto" do épico ou do "Pronto da etapa" para o trabalho e abre uma sessão curta de design. O critério de pronto é o que a etapa promete, e por isso ele não muda sem decisão.
- **Erro no design.** Se o erro está no design e não na tarefa, a correção vai pelo fluxo normal de documentação, com `python3 .github/checks/tools/impacto.py` antes de mudar um alvo citado ([política de referências cruzadas](../docs/referencias-cruzadas.md#6-medir-o-impacto-de-uma-mudança)). Decisão trocada vira ADR ou correção do fato no documento dono, no mesmo PR, e o diário só aponta para ela.

<a name="ritmo"></a>
## 6. Ritmo: uma milestone por etapa

- **Tópico, etapa e milestone são 1 para 1 para 1.** O prazo da milestone acompanha a etapa, e não um período fixo. Cada milestone traz a justificativa do prazo e um plano, e o tempo real é medido para calibrar as seguintes. Uma milestone sem prazo justificado repete o erro da milestone única de documentação, que não justificou nem planejou o prazo.
- **Prazo é hipótese.** O prazo da etapa 0 (2026-11-09 a 2026-11-20, nove dias úteis, porque 20/11 é feriado) é um valor inicial 🧭. O tempo real é registrado e calibra o prazo das etapas seguintes.
- **Só a primeira tem prazo justificado.** A milestone da etapa 0 traz prazo e justificativa. A da etapa 1 traz o prazo de 4 dias que o desenvolvedor decidiu, sem medição que o justifique. As demais ficam com "prazo definido ao abrir a etapa", porque ainda não há medição para justificá-lo.
- **Registro do tempo.** A ficha de cada etapa tem uma linha "Tempo gasto" que recebe o tempo real quando a etapa fecha.

**Hipótese a provar:** um design longo acelera a implementação. O tempo real por etapa, registrado na ficha, é a evidência. Se o tempo por tarefa não cair da etapa 0 para as seguintes, a hipótese não se sustenta e o plano de design de cada etapa deve diminuir.

<a name="multiagente"></a>
## 7. Multiagente: regra de entrada

Um agente novo só nasce com justificativa escrita: o que ele isola e qual métrica prova o ganho (tempo por etapa, defeitos achados na revisão, contexto poupado). Ele entra primeiro como experimento em uma etapa e sai se a métrica não melhorar em duas etapas. A pesquisa de fundamento em janela própria já é prática da skill de documentação. Os demais usos e suas pré-condições estão nos [itens adiados](./plano-global.md#itens-adiados).

<a name="citacao-e-rastro"></a>
## 8. Citação e rastro

Cada tarefa, em `tarefas.md`, traz uma linha "Rastro:" com links com âncora para a user story, o componente do design de alto nível (HLD), a decisão de arquitetura (ADR) e o ponto `ti-` que ela atende. Só o plano cita `docs/`, por link com âncora, e `docs/` não cita o plano. Citação numérica em texto corrido fica livre nesta pasta. O gate de links e âncoras lê `plan/` e valida cada âncora do plano; o gate de citações numéricas e o `impacto.py` leem `docs/` e os `.md` da raiz, e não `plan/`. O `impacto.py` portanto não lista os dependentes que moram em `plan/`: ao mudar um alvo de `docs/` citado no plano, rode também `grep -rn <alvo> plan/` e atualize o Rastro afetado. O lychee só pega âncora quebrada, não mudança de sentido.

<a name="testes-de-formato"></a>
## 9. Testes de formato

Cada teste é avaliado ao fechar a etapa 1, e o desenvolvedor pode cancelá-lo antes.

| Teste | Cancela se | O que volta |
| --- | --- | --- |
| Ficha da etapa e tabela resumida das tarefas em `topics.md` | a ficha ou a tabela não bastar para o desenvolvedor abrir os épicos e conferir o pronto da etapa | a ficha e a lista de tarefas voltam ao mesmo arquivo, com a tabela dentro |
| Detalhe das tarefas em `tarefas.md` | o desenvolvedor ou a IA não consultar o detalhe ao abrir uma issue filha, ou a tabela resumida bastar sozinha | o detalhe volta para a seção "Tarefas" da ficha, e `tarefas.md` é apagado |
| Diário por épico em `registry-plan/` | nenhum registro for consultado ao retomar um épico, ou a seção por issue não for preenchida na maior parte das filhas | o diário volta a um arquivo por issue, ou a pasta é apagada e o plano aprovado fica só no plano nativo da sessão |

<a name="sessoes-aninhadas"></a>
## 10. Sessões aninhadas e a sessão de Manutenção

Cada issue roda em sessões curtas, uma dentro da outra. O aninhamento mostra de onde cada sessão veio, e o título dela diz o nível. O fluxo de cada sessão é do [`prompt.md`](./prompt.md#fluxo-da-tarefa) e das skills de workflow, e este documento não o repete.

<a name="niveis-de-sessao"></a>
### 10.1 Níveis de sessão

| Nível | Aninhada a | Título de exemplo | Quando existe |
| --- | --- | --- | --- |
| Issue, com a intenção | nenhuma (raiz) | `issue #185 [documentation] - intenção` | issue vaga ou com decisão de negócio por fechar. O label entre colchetes é o da issue. Com a issue ainda inexistente, a skill `intention-workflow` conduz a coleta e a entrega à `github-issue`, e o título é provisório (`intenção - <tema>`) até a issue sair, quando vira o do exemplo |
| Design | a da issue (ou raiz, sem intenção) | `issue #185 - design` | sempre; termina no plan mode |
| Implementação | ao design | `issue #185 - implementação PR A` | uma por PR, com as letras na ordem da pilha (A, B, C), só se a issue for empilhada |
| Manutenção | ao design | `issue #185 - manutenção` | toda issue com sessão de design ([10.2](#sessao-de-manutencao)) |
| Issue filha `update_docs` | à implementação que a originou | `issue #M [update_docs] - implementação` | quando a implementação aponta uma atualização de documento existente |

A filha `update_docs` é outra issue, com a sua própria sessão. Ela fica aninhada à implementação que a originou, e a sessão de Manutenção a recebe como achado do mesmo nível. O design de cada nível segue o peso do Effort ([10.3](#peso-do-effort)).

<a name="sessao-de-manutencao"></a>
### 10.2 A sessão de Manutenção

Durante a implementação surgem defeitos em skills, correções em hooks e padrões novos de issue que se perdem dentro da sessão. A sessão de Manutenção é o lugar onde eles se juntam e viram issue.

- **Abertura.** O design a abre aninhada a ele, ao lado das sessões de implementação, e só com a autorização do desenvolvedor, como a sessão de implementação.
- **O que recebe.** Mensagens das sessões do mesmo nível ou abaixo (implementação e issue filha `update_docs`), uma por achado: o que está errado ou falta, onde, e a evidência. Ela só anota. Não edita arquivo, não faz commit nem abre PR.
- **Quando reúne.** No fim da última implementação da issue. Agrupa os achados do mesmo assunto, descarta a duplicata e mostra a lista ao desenvolvedor, que aceita, ajusta ou descarta cada item.
- **Como cria a issue.** Para cada item aceito, rascunha e cria a issue pela skill `github-issue`, com Type, Effort, Priority e label, e a liga como sub-issue de manutenção, filha da issue que originou o design. Ela é feita numa sessão própria, pelo fluxo do label dela.
- **Quando fecha.** Quando as sub-issues de manutenção existem, ou quando o desenvolvedor descarta a lista.
- <a name="quem-altera-skill-e-hook"></a>**Quem altera skill e hook.** Skill só muda por issue com o label `maintenance`. Hook só muda com a autorização do desenvolvedor. Defeito de skill ou de hook achado fora de uma issue de `maintenance` vai por mensagem à sessão de Manutenção, e não se corrige na hora.

<a name="peso-do-effort"></a>
### 10.3 O peso do Effort no design

Quanto maior o Effort da issue, mais rodadas de design e mais estresse das decisões e da arquitetura. Este é o único lugar onde o peso está escrito. Os critérios de cada Effort ficam na skill `github-issue`, na seção "Type, Effort e Priority", e as skills de workflow só apontam para cá. Sem Effort preenchido, a sessão pergunta ao desenvolvedor.

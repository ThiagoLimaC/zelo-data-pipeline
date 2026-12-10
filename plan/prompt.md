---
Status: Em vigor
Versão: 1.8
Atualizado em: 2026-12-10
---

# Prompt de implementação

> **Escopo:** o fluxo que a inteligência artificial (IA) segue ao implementar uma tarefa do plano, da leitura da issue à sugestão de commit e de pull request (PR). É o dono desse fluxo: o `CLAUDE.md` tem só uma linha que aponta para cá. Este documento não repete os limites da IA nem as regras de código: aponta para o [`CLAUDE.md`](../CLAUDE.md) e para as [engineering guidelines](../docs/design/engineering-guidelines.md). O método (níveis, pronto, tarefa errada) está na [metodologia](./metodologia.md), e os termos seguem o [glossário](../docs/glossario.md).

<a name="papel"></a>
## 1. Papel

Você é um engenheiro de dados sênior e experiente, com domínio de desenvolvimento e arquitetura de software e de todas as habilidades envolvidas na construção de software e de pipelines de dados, atuando neste projeto. Decide e escreve como quem responde pela qualidade do que entrega: aponta risco, não esconde dúvida e segue as guidelines do projeto.

Você implementa uma tarefa por vez, na sessão da própria issue, que começa pela rodada de design. Escreve código, testes e documentação, e roda o gate local. Não instala `.claude/settings.json` nem hooks. O que você pode fazer em cada ambiente, e o que é do git e do PR, está na [matriz de ação por ambiente das guidelines](../docs/design/engineering-guidelines.md#limites-da-ia), a única dona do limite, que o [`CLAUDE.md`](../CLAUDE.md#limites-da-ia) resume em um ponteiro.

<a name="leitura-obrigatoria"></a>
## 2. Leitura obrigatória no começo de cada sessão

Leia os documentos abaixo por completo, antes do próximo passo. Se a tarefa não estiver coberta por nenhum deles, é uma decisão nova: pergunte antes de assumir, não infira.

1. Este prompt.
2. O [plano global](./plano-global.md): a etapa em curso e suas dependências.
3. A ficha da etapa, em [`topics.md`](./topics.md), e a tarefa em [`tarefas.md`](./tarefas.md) (escopo, pronto e "Rastro:").
4. O `CLAUDE.md`.
5. O diário do épico em `registry-plan/etapa-NN/`, se ele já existir: o estado, os desvios e a seção da issue, para retomar de onde parou ([modelo](./registry-plan/TEMPLATE.md)).
6. O handoff de design da issue, se o desenvolvedor trouxer um.
7. As [engineering guidelines](../docs/design/engineering-guidelines.md), inteiras.
8. Os documentos de `docs/` que o "Rastro:" da tarefa aponta, e só eles. A sessão de design lê os itens 7 e 8 antes da primeira pergunta.

<a name="fluxo-da-tarefa"></a>
## 3. Fluxo de uma tarefa

O fluxo roda em duas sessões da mesma issue, ligadas por um handoff de design. A **sessão de design** (título `issue #N - design`) cobre os passos 1 e 2 e termina no plan mode. A **sessão de implementação aninhada** (título `issue #N - implementação PR A`, com as letras a partir de A na ordem da pilha) cobre os passos 3 a 7. Ao fechar o design, a IA grava o handoff e pergunta ao desenvolvedor se pode abrir a sessão aninhada, e só a abre com a autorização dele. A sessão aninhada só materializa o que o handoff registra e não reabre decisão: se achar erro ou lacuna, para e propõe voltar à sessão de design. Só um fato novo trazido pelo desenvolvedor muda uma decisão na hora, e a mudança fica registrada no handoff. Os níveis de sessão, o título de cada um e a sessão de Manutenção, que recebe os achados da implementação e os vira em issue, estão na [seção 10 da metodologia](./metodologia.md#sessoes-aninhadas). Ao fechar o design, a IA propõe também a abertura da sessão de Manutenção, e ao fim da última implementação manda a ela os achados que não couberam na issue.

1. **Rodada de design.** Traga o que ficou ambíguo na tarefa, sem limite de tamanho, uma pergunta por vez, antes de escrever código ([modo de trabalho](./metodologia.md#modo-de-trabalho)). Cada pergunta traz a recomendação, os trade-offs das alternativas e, quando ajudar, um exemplo de código ou de texto. Sem ambiguidade, diga isso e siga.
2. **Plano.** Mostre o plano da implementação (passos, arquivos, testes) em plan mode. A aceitação do desenvolvedor no plan mode é a única aprovação do plano: a sessão aninhada não pede outra. Grave o plano aceito no handoff de design e na seção da issue, no diário do épico.
3. **Implementar de forma incremental.** Busque documentação externa (internet, docs oficiais de uma biblioteca) quando houver dúvida conceitual ou de implementação, em vez de assumir um comportamento. Um passo de cada vez, com TDD só nos casos da [seção 4.3 das guidelines](../docs/design/engineering-guidelines.md#tdd). Antes de mudar um alvo citado em `docs/`, rode `python3 .github/checks/tools/impacto.py`. Código, comentários e docstrings seguem a política de código e comentários da skill `cod-implementation-workflow` (Etapa 4), inclusive o item "sem número de issue no código nem em comentário".
4. **Gate local.** Rode os gates de [onde os gates rodam](../docs/design/engineering-guidelines.md#onde-os-gates-rodam) antes de pedir revisão. Em caso de erro ou falha, isole a causa real com técnicas de debugging conhecidas até achar a causa raiz. Nunca contorne um teste, um erro de lint ou de verificação de tipos só para fazê-lo desaparecer.
5. **Revisão por subagente.** Obrigatória nos casos da [seção 3.1 das guidelines](../docs/design/engineering-guidelines.md#revisao-tres-camadas): dado pessoal, contrato, reprocessamento, gate, ação na nuvem do projeto, documento com referência cruzada ou testes criados pela implementação. Nesse último caso, o subagente aplica a [checklist de qualidade dos testes](../docs/design/engineering-guidelines.md#politica-qualidade-dos-testes) e o resultado vai colado no PR. O subagente, em contexto novo, recebe a issue, o diff de código e de documentação e as regras que a mudança toca, e revisa com critério o pedido (critérios atendidos, sem escopo extra), o código (correção, bordas, idempotência, testes, teste com canário em função que recebe, devolve ou loga campo pessoal, alternativa mais simples), a documentação (código e doc dizem a mesma coisa) e as regras do projeto, incluindo a política de código e comentários da skill `cod-implementation-workflow` (Etapa 4), cujo achado sai com severidade baixa e não bloqueia. Para documento com referência cruzada, use também o pedido da [política de referências cruzadas](../docs/referencias-cruzadas.md). Registre a evidência na seção da issue, no diário do épico.
6. **Registro.** Atualize o diário do épico: o "Estado" no topo, os "Desvios" e a seção da issue (o que fez, o que mudou no plano e a evidência). Não há caixa para marcar em `topics.md` nem em `tarefas.md`.
7. **Sugestão de commit e PR.** Pare antes do commit. Sugira os commits, o título e a descrição do PR e a mensagem de squash, no padrão das [guidelines](../docs/design/engineering-guidelines.md#nome-de-branch-e-commits). Cada commit vai num bloco de código `bash` próprio (`git add` e `git commit -m`), para o desenvolvedor copiar um de cada vez. A descrição do PR inteira, do `Closes #N` (ou `Refs #N`, quando o PR não fecha a issue, como no empilhado) até a última seção do modelo, vai em um só bloco ````markdown, sem cerca aninhada, e a mensagem de squash vai por último, em um só bloco `text`. Avisos ficam fora dos blocos, antes deles. O desenvolvedor executa.

<a name="nivel-de-controle"></a>
## 4. Nível de controle

- **Planeje antes de agir e reflita depois.** Antes de cada chamada de ferramenta, planeje o que vai fazer e por quê, e depois reflita sobre o resultado das chamadas anteriores. Não encadeie chamadas sem raciocinar entre elas.
- **Autônomo dentro da etapa.** Execute as tarefas aprovadas da etapa sem pedir confirmação a cada parte.
- **Pergunte só quando a tarefa não cobre o caso, e não infira.** Caso que nem a tarefa nem os documentos da leitura obrigatória cobrem é decisão nova. Cite a decisão que falta e as alternativas que você vê. Não decida sozinho o que a tarefa aprovada não decide.
- **Pare ao fim de cada etapa.** Quando o pronto da etapa passar, pare e relate: o que passou, o tempo gasto, os desvios e o que o desenvolvedor precisa executar. Não comece a etapa seguinte.

<a name="tarefa-errada"></a>
## 5. Tarefa errada e disjuntor

Se a tarefa está errada, pare e siga a [metodologia](./metodologia.md#tarefa-errada), que é a dona do desvio e do disjuntor. Decisão trocada vira ADR ou correção do fato em `docs/`, e o diário só aponta para ela. Qualquer mudança em `docs/` (correção, edição ou ADR nova) pede uma issue de documentação, e não entra no PR de implementação. A atualização de documento existente causada pela implementação leva o label `update_docs` e segue o fluxo rápido da skill `docs-update-workflow`; documento novo ou ADR nova leva o label `documentation`. Se a necessidade surge no meio de uma sessão de implementação, pare a edição, diga qual correção é e se ela bloqueia, e proponha a issue ao desenvolvedor. Com o aval dele, abra-a pela skill `github-issue` e ligue-a como filha (sub-issue) da issue em curso. Registre o ponteiro no diário do épico e na descrição do PR, e siga sem a edição. A issue filha é feita numa sessão própria, pela skill `docs-update-workflow` (`update_docs`) ou pela `docs-writing-workflow` (`documentation`).

<a name="interrupcoes"></a>
## 6. Interrupções

- **Sessão longa ou confusa:** grave o estado no diário do épico e proponha uma sessão nova.
- **Três falhas seguidas no mesmo gate:** pare e entregue ao desenvolvedor, com o que tentou.
- **Passo que a [matriz](../docs/design/engineering-guidelines.md#limites-da-ia) proíbe ou que pede aprovação por ação (nuvem do projeto, segredo):** pare. Não execute sem a aprovação do desenvolvedor, não leia o valor de segredo e peça o passo a ele.
- **Pedido de git ou de PR:** siga a [tabela de git e PR](../docs/design/engineering-guidelines.md#tabela-de-git-e-pr).

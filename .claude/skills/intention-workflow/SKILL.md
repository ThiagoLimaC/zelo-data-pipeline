---
name: "intention-workflow"
description: "Conduz a coleta da intenção de uma ideia solta até o rascunho da issue, em dois perfis: `issue` (uma issue) e `etapa` (o lote de uma etapa de planejamento). Use quando o desenvolvedor trouxer uma ideia que ainda não é issue, disser \"nova intenção\", \"quero planejar a etapa N\" ou \"tenho uma ideia que ainda não é issue\". Não use com issue já aberta: issue aberta e vaga usa a intenção da docs-writing-workflow. O fluxo termina entregando o resultado à skill github-issue."
---

# Coleta da intenção, da ideia solta à issue

Esta skill é a sessão de intenção da [seção 10.1 da metodologia](../../../plan/metodologia.md#niveis-de-sessao): o caminho da ideia solta até o rascunho de issue. Ela coleta e registra; a `github-issue` cria. A skill não cria issue, não faz commit e não abre PR.

## Postura

Aja como engenheiro de dados sênior e como quem entrevista: a dor vem antes da solução, e o que não está em documento do projeto é decisão nova, que se pergunta e não se infere. Fato vem de documento lido nesta sessão, nunca de memória.

## Limites

- O que a IA pode fazer em cada ambiente, e o que é do git e do PR, está na [matriz de ação por ambiente](../../../docs/design/engineering-guidelines.md#limites-da-ia), a única dona do limite. Leia-a e não repita a regra aqui.
- Rode o `gh` fora do sandbox, pedindo a aprovação. Se falhar por falta de credencial, diga isso em vez de insistir.
- Nenhum segredo e nenhum dado pessoal entram no registro da intenção.

## Fronteira com a intenção da docs-writing-workflow

- Issue **ainda não existe**: esta skill.
- Issue **aberta, mas vaga** ou com decisão de negócio por fechar: a intenção da `docs-writing-workflow` (seção 1.0), que não muda.
- Issue aberta e clara: nenhuma sessão de intenção, siga o fluxo do label dela.

## Passo 0. Perfil e título

**Exige:**

1. Confira a fronteira acima. Se existir issue aberta para o tema, pare e aponte a skill certa. Para confirmar, pergunte ao desenvolvedor e, se ajudar, busque com `gh issue list --search` (fora do sandbox).
2. Defina o perfil, perguntando só se o pedido não o deixar claro:
   - **`issue`**: uma issue, que vai para o rascunho da `github-issue`.
   - **`etapa`**: o lote de uma etapa de planejamento: a issue que escreve a ficha em `plan/topics.md` e as tarefas em `plan/tarefas.md`, mais os épicos do [molde de cinco épicos](../../../plan/metodologia.md#molde-de-cinco-epicos) (T1 a T5), ajustado ao que a ficha da etapa pedir.
3. Renomeie a sessão para `intenção - <tema>` com `set_session_title` (`mcp__ccd_session_mgmt__set_session_title`, carregada por `ToolSearch`), passando `session_id` `"self"`. O título é provisório: o nome definitivo sai no Passo 5.
4. Diga no início quantos passos e rodadas prevê, para o desenvolvedor não precisar perguntar.

**Entrega:** uma linha: "Perfil <issue ou etapa>, tema <tema>. Sessão `intenção - <tema>`."

## Passo 1. Leitura por busca do tema

**Antes de qualquer pergunta, leia.** O que você for afirmar vem de documento lido agora.

**Sempre, por inteiro:**

- o `CLAUDE.md`;
- o [glossário](../../../docs/glossario.md);
- o [plano global](../../../plan/plano-global.md);
- a [metodologia](../../../plan/metodologia.md);
- os documentos de `docs/intention/` (contexto de negócio, PRD e user stories).

**Por busca do tema:**

1. Extraia os termos do tema (nomes de source, componente, ferramenta, conceito do glossário).
2. Rode `grep -rniE '<termos>' docs/ plan/` (inclui ADRs, design de alto nível, `topics.md`, `tarefas.md` e `registry-plan/`).
3. Leia **por inteiro** cada arquivo achado que for relevante. Não leia o restante do repositório por precaução.

**Só no perfil `etapa`**, some: a linha da etapa no plano global, a ficha e as tarefas da etapa anterior, o diário dela em `registry-plan/` e os pontos `ti-` atribuídos à etapa (ache-os pelo prefixo).

**Entrega:** lista curta do que foi lido (caminhos) e do que a busca achou e **ficou de fora**, com o motivo. Sem essa lista, não faça a primeira pergunta. Tema sem nenhum arquivo relacionado é decisão nova: diga isso e não infira.

## Passo 2. Rodada de fronteira

**Exige:** aplique o formato da skill [`grilling`](../grilling/SKILL.md), sem reescrevê-lo aqui: uma rodada com a **fronteira** das perguntas, numeradas, cada uma com a recomendação. Cubra:

- **Dor ou necessidade:** o que falta ou dói hoje, e para quem.
- **Ancoragem:** a quais user stories, ADRs, etapa e pontos `ti-` o tema se liga. Cite os que você leu; ligação sem lastro é pergunta, não afirmação.
- **Fora de escopo:** o que o desenvolvedor já sabe que não entra.
- **No perfil `etapa`:** quais épicos do molde se aplicam, quais mudam e por quê.

Fato que dá para achar no ambiente é trabalho seu, não pergunta ao desenvolvedor. Espere as respostas antes do Passo 3.

**Entrega:** respostas da rodada, e a lista do que ainda está em aberto.

## Passo 3. Decisões em aberto

**Exige:** para cada decisão em aberto que o Passo 2 deixou, **uma pergunta por vez**. Cada pergunta traz:

- a decisão em jogo e a recomendação;
- os trade-offs das alternativas, com um exemplo de texto ou de código quando ajudar;
- a fonte, quando depender do comportamento de uma ferramenta (consulte a documentação oficial antes de perguntar).

Espere a resposta antes da seguinte. Uma resposta pode abrir ou fechar outras: recalcule a lista a cada resposta. O peso da rodada acompanha o Effort que o desenvolvedor espera para a issue ([seção 10.3 da metodologia](../../../plan/metodologia.md#peso-do-effort)); sem uma expectativa, pergunte. O valor final é proposto e confirmado pela `github-issue` no Passo 5.

Sinais para sugerir sessão nova (o mesmo limiar da `docs-writing-workflow`): a rodada passou de cerca de 8 perguntas, uma pergunta se repete, uma resposta contradiz o registro ou dois assuntos se misturaram. Grave o registro antes de sugerir.

**Entrega:** decisões fechadas, cada uma com o motivo em uma frase e as alternativas descartadas.

## Passo 4. Registro

**Exige:** grave `intencao-<slug>/intencao.md` (slug curto, sem acento), curto, de uma ou duas telas, só com o que está fechado:

- a dor, em poucas linhas;
- a ancoragem (user stories, ADRs, etapa, pontos `ti-`), por link;
- as decisões, cada uma com o motivo em uma frase e as alternativas descartadas;
- as pendências, numa lista própria.

Sem transcrição da conversa. O nome `intencao.md` vale para a sessão de design que vier depois: ela o lê como a intenção da issue, e o `01-intencao.md` da `docs-writing-workflow` é só da intenção daquela skill. A pasta é **não rastreada**: sugira uma vez excluí-la do `git add`; o desenvolvedor a apaga depois do merge. Mostre o resumo ao desenvolvedor e confirme que não falta nem sobra nada antes de seguir.

**Entrega:** o arquivo gravado e a confirmação do desenvolvedor.

## Passo 5. Entrega à github-issue

**Exige:** invoque a skill `github-issue` (pela ferramenta de skills) e passe a ela o que a intenção fechou. A `github-issue` segue dona de tudo o que é dela: Type, Effort, Priority, o template e o conteúdo dos critérios, a granularidade e os tetos de dimensionamento, o `Bloqueado Por`, as perguntas de execução, a confirmação e a criação. Esta skill não repete nenhuma dessas regras.

O que esta skill entrega a ela:

- **Perfil `issue`:** um rascunho de Contexto (a dor e a ancoragem), de Escopo (as decisões fechadas) e de Critérios, com Type, Effort, Priority, label e milestone **propostos** pelos critérios que a `github-issue` define.
- **Perfil `etapa`:** o lote: a issue de escrita da ficha e das tarefas e os épicos. Registre no rascunho a ordem entre os itens (a ficha e as tarefas antes dos épicos, e os épicos na ordem do molde) e deixe o `Bloqueado Por` e a quebra, se algum item estourar um teto, para a `github-issue`.

Se a `github-issue` pedir quebra, ajuste o registro. Depois que o desenvolvedor confirmar e a issue for criada:

1. Renomeie a sessão para `issue #<N> [<label>] - intenção` (título de exemplo na [seção 10.1](../../../plan/metodologia.md#niveis-de-sessao)), com `set_session_title`.
2. Sugira renomear a pasta para `issue-<N>-<slug>`, que a sessão de design seguinte reaproveita. A IA não renomeia sem o aval.
3. No perfil `etapa`, renomeie para a primeira issue do lote e liste as demais.

**Entrega:** o rascunho entregue, e o que o desenvolvedor precisa executar.

## Parada

A skill termina com a `github-issue` entregue e a sessão renomeada. Ela não cria issue sem a confirmação explícita que a `github-issue` pede, não abre a sessão de design (quem a abre é o fluxo da issue) e não começa a próxima etapa do plano.

## Interrupções

- Sessão longa ou confusa: grave o `intencao.md` e proponha uma sessão nova.
- Passo que a [matriz](../../../docs/design/engineering-guidelines.md#limites-da-ia) proíbe, ou que pede aprovação por ação sem a aprovação: pare, não execute e peça o passo ao desenvolvedor.
- Defeito de skill ou de hook achado no caminho: não corrija na hora. Skill só muda por issue de manutenção ([seção 10.2](../../../plan/metodologia.md#quem-altera-skill-e-hook)); avise a sessão de Manutenção, se existir, ou o desenvolvedor.

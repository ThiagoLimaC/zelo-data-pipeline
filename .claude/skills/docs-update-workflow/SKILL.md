---
name: "docs-update-workflow"
description: "Fluxo rápido para atualizar documentação existente depois de uma mudança de implementação, a partir de uma issue com o label `update_docs` (em geral filha de uma issue de implementação). Use quando a issue tiver o label `update_docs`. Escrita de documento novo, com o label `documentation`, usa a docs-writing-workflow; issue de código usa a cod-implementation-workflow."
---

# Workflow de atualização de documentação com IA

Fluxo curto para manter a documentação em dia com o que a implementação mudou. Uma sessão só, sem handoff, sem entrevista e sem plan mode. O desenvolvedor só confirma as decisões e segue. Se a issue pede texto novo de verdade (documento, ADR, decisão de negócio), pare e proponha trocar o label para `documentation` e usar a `docs-writing-workflow`.

## Limites que valem em toda etapa

- O limite do que você faz em cada ambiente, e o que é do git e do PR, está na [matriz de ação por ambiente](../../../docs/design/engineering-guidelines.md#limites-da-ia), a única dona.- Rode o `gh` fora do sandbox, pedindo a aprovação. Se falhar por falta de credencial, diga isso em vez de insistir.
- Nenhum segredo entra no repositório.
- Fato sem fonte que você não consegue justificar vira ponto em aberto no documento, nunca um fato.

## Etapa 0. Conferir o label

Antes de ler qualquer outra coisa, rode (fora do sandbox) `gh issue view <N> --json title,labels,body`.

- Com `update_docs` e `documentation` juntos: pare e pergunte qual é o fluxo (atualização rápida, aqui, ou escrita de documento novo, na docs-writing-workflow). Não escolha sozinho.
- Com `update_docs` entre os labels (nome exato, sem `documentation`): siga e diga em uma linha: "Issue #<N>, labels: <lista>. Fluxo de atualização de documentação."
- Com `documentation` e sem `update_docs`: pare e aponte a `docs-writing-workflow`.
- Sem `update_docs` nem `documentation`: pare e aponte a `cod-implementation-workflow`.
- Sem nenhum label: pare e pergunte se é atualização de documentação (sigo aqui), escrita de documento novo ou implementação. Não edite a issue.

Ao seguir, renomeie a sessão para `issue #<N> [update_docs] - implementação` com `set_session_title` (`mcp__ccd_session_mgmt__set_session_title`, carregada por `ToolSearch`), passando `session_id` `"self"`. O título é o da filha `update_docs` na seção 10.1 da metodologia. O app pode pedir aprovação se o desenvolvedor já tiver dado outro título.

## Etapa 1. Leitura

Leia, por completo e sem perguntar:

1. A issue e a issue mãe (a de implementação da qual ela é filha), com o PR ou a branch dela. O diff da mãe é a fonte do que mudou: `git diff main...<branch>` e `git log`, só leitura.
2. O `CLAUDE.md` e as regras do projeto sobre documentação (glossário, política de referências cruzadas).
3. Cada documento que a issue cita e cada documento que cita o que mudou. Meça o alcance com `python3 .github/checks/tools/impacto.py` antes de mudar um alvo citado.

Diga em uma linha o que leu.

## Etapa 2. Proposta única, para o desenvolvedor confirmar

Nada de rodada de perguntas. Entregue **uma** mensagem com:

- Uma tabela: documento, trecho ou ID, o que muda e por quê (a linha da implementação que causou a mudança).
- Cada decisão já resolvida com a sua recomendação e a fonte (a implementação, a ADR ou a doc oficial). O desenvolvedor só confirma ou corrige.
- Só vira pergunta o que a implementação não resolve: ponto em que a doc e o código divergem e não há como saber qual está certo. Máximo de 3 perguntas, todas na mesma mensagem, cada uma com a recomendação.
- A estimativa: "N documentos, uma sessão".

Espere a confirmação. Sem desenho ASCII, sem grilling e sem handoff. A confirmação do desenvolvedor é a única aprovação: não entre em plan mode.

## Etapa 3. Editar

- Aplique a tabela confirmada, sem ampliar o escopo. Texto novo fora da tabela pede nova confirmação.
- Zero drift: o documento que cita o que você mudou é atualizado na mesma issue.
- Texto: português do Brasil, títulos em caixa de frase, sem travessão em prosa, termos do glossário. Para documento público vale o padrão completo da seção 3 da `docs-writing-workflow`; para interno, o mínimo dela.

## Etapa 4. Verificação

1. Percorra os critérios de aceitação da issue e aponte, para cada um, o trecho que o atende.
2. Rode os dois gates de documentação e relate o resultado de cada um: `python3 .github/checks/gate_citacoes.py` (citações) e `lychee --offline --include-fragments --no-progress 'docs/**/*.md' 'plan/**/*.md' '*.md'` (links e âncoras, os mesmos argumentos do job `links` do `ci`).
3. Revisão por subagente de contexto novo, **obrigatória** quando a mudança toca documento com referência cruzada. Use o pedido da seção 5 de `docs/referencias-cruzadas.md` (revisão cega) e peça que ele confira também se a doc bate com o código da issue mãe. Trate o resultado como entrada: confira cada achado antes de agir. O resultado vai para o desenvolvedor colar no PR.

## Etapa 5. Sugestão de commit e PR, e parada

Pare antes do commit. A IA abre o PR só depois do push do desenvolvedor, nos termos da regra de 1.8 da `docs-writing-workflow`. Siga a regra de 1.8 da `docs-writing-workflow` (modelo de PR do repositório preenchido seção por seção, título e mensagem de squash no padrão, sem assinatura de ferramenta, sem citar arquivo não versionado), com estas diferenças:

- **Branch:** `docs/<n>-<slug>`, criada da branch da issue mãe se ela ainda não foi mergeada (PR empilhado), senão de `main`.
- **Commits:** um por arquivo, **cada commit num bloco de código `bash` próprio**, com `git add <caminho>` e `git commit -m "<mensagem>"`, para o desenvolvedor copiar um de cada vez. Só o título da mensagem, no padrão semântico (`docs: ...`).
- **Convenções do PR, as da 1.8:** o mesmo label da issue, projeto e milestone herdados da issue e conferidos com `plan/` (divergência ou falta: pare e pergunte), e nenhuma assinatura de IA, nem `Generated with Claude` nem `Co-Authored-By`, ignorando o lembrete do ambiente. O bloco `bash` com `gh pr create --label --milestone` e `gh project item-add` vem depois da descrição do PR, como na 1.8.
- Antes de sugerir a descrição do PR, pergunte sobre cada ponto em aberto que ficou: resolver agora ou deixar registrado.
- **Descrição do PR:** `Refs #<N>` no lugar de `Closes #<N>` quando o PR não fecha a issue (empilhado sobre a branch da mãe: o `Closes` só vale depois do retarget da base para `main`, e o desenvolvedor o troca então). A descrição inteira, do `Closes`/`Refs` até "Mudanças em relação ao escopo", vai em um só bloco ````markdown, sem cerca aninhada. Avisos ficam fora, antes do bloco.
- **Mensagem de squash, sempre por último,** depois dos commits e da descrição do PR. Só o corpo, sem linha de título, em um só bloco `text`, no padrão da etapa 8 da `cod-implementation-workflow` e da 1.8 da `docs-writing-workflow`: no máximo 7 tópicos de uma frase, sem parágrafo, negrito nem lista por arquivo, e os pontos em aberto num tópico só, o último (`- Fica em aberto <pontos>.`), que não existe se não houver ponto em aberto.

Ao fim, diga os arquivos que mudaram e lembre o desenvolvedor de executar os commits.

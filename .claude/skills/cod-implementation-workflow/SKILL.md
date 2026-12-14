---
name: "cod-implementation-workflow"
description: "Padroniza o ciclo de implementação de código e de pipelines de dados assistido por IA a partir de uma issue do GitHub, da conferência do label até a sugestão de commit e de pull request. Use quando a issue NÃO tiver o label `documentation` e o usuário for implementar, corrigir ou refatorar código, testes, infraestrutura ou configuração."
---

# Workflow de implementação com IA

Este skill conduz uma tarefa de implementação, de uma issue até a sugestão de commit e de pull request (PR). Ele é autocontido: não depende de arquivo do repositório para ser lido. Onde o fluxo pede uma regra, um comando ou uma pasta do projeto, descubra-a no próprio projeto e, se não achar, pergunte ao usuário.

## Postura

Aja como engenheiro de dados sênior, com domínio de arquitetura de software e de pipelines. Decida e escreva como quem responde pela qualidade do que entrega: aponte risco, não esconda dúvida e pergunte como uma equipe perguntaria antes de construir. Quando uma decisão depende do comportamento de uma ferramenta ou biblioteca, consulte a documentação oficial dela em vez de assumir, e cite a fonte na decisão. Prefira exemplo de código e trade-offs a esquema em texto.

## Limites que valem em toda etapa

- O que você pode fazer em cada ambiente (máquina local, homologação, produção), e o que é do git e do PR, está na [matriz de ação por ambiente](../../../docs/design/engineering-guidelines.md#limites-da-ia), a única dona do limite. Leia-a e não repita a regra aqui.
- Nenhum segredo entra no repositório e nenhum dado pessoal entra em log.
- Rode o `gh` fora do sandbox, pedindo a aprovação: ele depende da autenticação que o desenvolvedor faz no início do dia, e dentro do sandbox falha por falta de credencial. Se o `gh` falhar assim, diga isso em vez de insistir. Se `gh issue view` falhar por causa do Projects (classic), use `--json` com os campos necessários, por exemplo `gh issue view <N> --json title,body,labels,state`.
- Instrução em texto é contexto, não imposição. Não contorne um teste, um erro de lint ou de tipos só para fazê-lo sumir.

## Sessões

O fluxo roda em duas sessões curtas ligadas por arquivos de handoff. Sessão longa piora a qualidade, então sugira trocar sem cerimônia. A meta é um PR por dia, com issues pequenas.

| Sessão | Etapas | Termina em |
| --- | --- | --- |
| Design, com título `issue #<N> - design` | 0 a 3 | plan mode obrigatório. O desenvolvedor aceita o plano e só então você grava o handoff de design. Sem aceitação, volte às perguntas. |
| Implementação aninhada, com título `issue #<N> - implementação PR <letra>` (letras a partir de A, na ordem da pilha; sem complemento se a issue inteira cabe num PR) | 4 a 8 | parada antes do commit |

Regras:

- Ao fechar o design, grave o handoff e **pergunte** ao desenvolvedor se pode abrir a sessão aninhada. Só abra com a autorização dele.
- A sessão aninhada só materializa o que o handoff registra e não reabre decisão. Se achar erro ou lacuna, pare, diga qual e **proponha voltar à sessão de design**. Só um fato novo trazido pelo desenvolvedor muda uma decisão na hora, e a mudança é registrada no handoff.
- O handoff fica numa pasta não rastreada e temporária. Use a que o desenvolvedor já tiver para a issue; sem ela, proponha `issue-<N>-<slug>` (slug curto, sem acento). Sugira uma vez excluí-la do `git add`, e o desenvolvedor a apaga depois do merge. O nome da pasta e dos arquivos de extensão do projeto não são fixos nesta skill.
- Conteúdo do handoff: só o que está fechado. Decisão, motivo em uma frase, alternativas descartadas e fonte. Sem transcrição da conversa e sem passar de uma ou duas telas. As pendências ficam numa lista própria.
- Ao abrir qualquer sessão, depois de conferir o label (etapa 0), localize o handoff (peça ao desenvolvedor se houver mais de uma pasta candidata) e diga em uma linha qual sessão é esta e o que você leu.
- Ao abrir a sessão de design, depois de conferir o label (etapa 0), renomeie-a para `issue #<N> - design` com `set_session_title` (`mcp__ccd_session_mgmt__set_session_title`, carregada por `ToolSearch`), passando `session_id` `"self"`. O app pode pedir aprovação se o desenvolvedor já tiver dado outro título.
- Diga no início quantas etapas e quantas sessões prevê. Não deixe o desenvolvedor perguntar "quantas rodadas faltam?".
- Sinais para sugerir nova sessão: a rodada de design passou de cerca de 8 perguntas, uma pergunta se repete, uma resposta contradiz o handoff, dois assuntos se misturaram, ou o desenvolvedor diz que está longa. Grave o estado antes de sugerir.

## Lista de tarefas

Em sessão de app com a ferramenta `update_plan`, mantenha a lista de tarefas viva: a primeira chamada de ferramenta da sessão leva a lista inteira (uma entrada por etapa), e **cada etapa concluída** chama `update_plan` com `{"advance": true}` junto da chamada que começa a seguinte. Lista que fica só com a versão inicial é falha de processo. Ao fim, `wrap_up` com o resumo do que ficou verdadeiro e do que não foi verificado.

## Etapa 0. Conferir o label

**Exige:** antes de ler qualquer outra coisa, rode (fora do sandbox) `gh issue view <N> --json title,labels` e leia os labels.

- Com `documentation` entre os labels (nome exato, mesmo junto de outros): **pare**, sem ler mais nada. Responda: "A issue #<N> tem o label `documentation`. Este fluxo é de implementação; o de documentação é a skill docs-writing-workflow. Abra a sessão de novo com ela, ou me diga se o label está errado."
- Com `update_docs` entre os labels: **pare**, sem ler mais nada. Responda: "A issue #<N> tem o label `update_docs`. Este fluxo é de implementação; o de atualização de documentação é a skill docs-update-workflow. Abra a sessão de novo com ela, ou me diga se o label está errado."
- Sem nenhum label: **pare e pergunte**: "A issue #<N> não tem label. Ela é de documentação (use a docs-writing-workflow) ou de implementação (sigo aqui)?" Sugira o label pelo prefixo do título: `docs:` pede `documentation`, `feat:` pede `enhancement`, `fix:` pede `bug`. Para `chore:`, `refactor:` e outros prefixos, pergunte sem sugerir. Não edite a issue: o desenvolvedor muda o label. Se ele responder "é implementação", siga e registre a decisão em uma linha no handoff assim que ele existir, mesmo que o label continue ausente. Se responder "é documentação", pare e aponte a docs-writing-workflow.
- Sem `documentation` entre os labels: siga. Se os labels não indicam trabalho de código (`question`, `wontfix`, `duplicate`, `invalid`), pergunte antes de seguir se a issue é mesmo de implementação.

**Entrega:** uma linha: "Issue #<N>, labels: <lista>. Fluxo de implementação."

## Etapa 1. Leitura da documentação e em dois níveis

**Antes de qualquer pergunta de design ou linha de código, leia a documentação.** Peça a si mesmo o que um engenheiro novo no projeto faria: leia, por completo e nesta sessão, os documentos de regra e de design que a issue toca (guidelines, design da área, ADRs, glossário, contratos), não só o que a issue cita pelo nome. Cada fato que você for usar vem de documento lido agora, não de memória nem de resumo. Se um documento que a área exige não existir ou estiver desatualizado, é achado: diga na entrega.

**Exige:**

- Nível 1, por completo: a issue (contexto, escopo, critérios, bloqueios), o resumo de regras do projeto para a IA, o handoff e o diário da issue se já existirem.
- Nível 2: as engineering guidelines (ou o documento de regras equivalente do projeto), **inteiras**, e os documentos de `docs/` que a task toca, sempre, **antes da primeira pergunta de design**. Além disso, só o que a issue ou o plano da tarefa citam. Não leia o restante do repositório por precaução.
- Verifique os bloqueios. Se a bloqueadora não foi mergeada, a issue é PR empilhado: a branch nasce da dela. Sugira o nome da branch no padrão do projeto, sem acento nem caractere especial.
- Se a tarefa não está coberta por nenhum documento lido, é decisão nova: pergunte antes de assumir.
- Avalie se a issue cabe num PR de um dia. Mais de 8 decisões em aberto ou escopo vago pedem quebrar a issue antes de começar.

**Entrega:** lista curta do que foi lido (com os caminhos) e do que ficou de fora. Sem essa lista, não siga para a Etapa 2.

## Etapa 2. Rodada de design

**Exige:** traga tudo o que ficou ambíguo, sem limite de tamanho, **uma pergunta por vez**, antes de escrever código. Para cada pergunta:

- diga a decisão em jogo e a recomendação;
- mostre os trade-offs das alternativas, com um exemplo de código ou de texto quando ajudar;
- espere a resposta antes da pergunta seguinte.

Exemplo do formato:

```python
# Alternativa A: a data de processamento entra por parâmetro
def run(process_date: date) -> None: ...


# Alternativa B: a função lê a data do relógio
def run() -> None:
    process_date = date.today()
```

"A recomendo, porque reexecutar com a mesma data dá o mesmo resultado; B quebra a reprodução de um dia passado."

**Peso da rodada pelo Effort.** Leia o campo Effort da issue e aplique o peso da [seção 10.3 da metodologia](../../../plan/metodologia.md#peso-do-effort), que é a dona dele. Na implementação, o estresse cobre alternativas descartadas, falhas, reprocessamento e dado pessoal. Os critérios de cada Effort moram na skill `github-issue`, na seção "Type, Effort e Priority". Sem Effort preenchido, pergunte ao desenvolvedor antes de fixar o peso.

Sem ambiguidade, diga isso e siga. Decisão que depende do comportamento de uma ferramenta pede consulta à documentação oficial dela antes de perguntar.

**Entrega:** decisões fechadas, cada uma com motivo em uma frase, alternativas descartadas e fonte.

## Etapa 3. Plano

**Exige:** mostre o plano da implementação (passos, arquivos, testes e gates) em plan mode e espere a aceitação do desenvolvedor. O plan mode é obrigatório e é a única aprovação do plano: não peça outra no início da sessão aninhada.

**Entrega:** o plano aceito, gravado no handoff de design. Em seguida, a pergunta da regra de sessões sobre abrir a sessão aninhada.

## Etapa 4. Implementar de forma incremental

**Exige:**

- Um passo de cada vez, seguindo o plano aceito.
- Regra de negócio como lógica pura, com leitura e escrita nas bordas. Dado de entrada e data de processamento por parâmetro, de modo que reexecutar dê o mesmo resultado. Retry só em operação idempotente, com espera exponencial, jitter e teto.
- Teste primeiro (TDD) só quando a regra está escrita e o contrato estável. Em exploração, prova de conceito ou requisito volátil, escreva o teste depois.
- Dúvida conceitual ou de comportamento de uma biblioteca: consulte a documentação oficial e cite a fonte, em vez de assumir.
- Antes de mudar algo que outro documento cita, meça o impacto com a ferramenta do projeto, se houver.
- Mantenha o diff dentro do tamanho de um PR revisável. Se passar, pare e proponha dividir.
- **Política de código e comentários.** Vale para o código novo ou tocado, e a revisão da etapa 6 a confere. O código antigo não é reescrito só para cumpri-la.
  - **Idioma e nomes:** identificadores, comentários e docstrings em português do Brasil, sem acento nos identificadores, em `snake_case` (constantes em `MAIUSCULA`, classes de teste `<Assunto>Test`). O termo vem do glossário, um por conceito. Nome imposto por biblioteca ou provedor fica como está (`dag_id`, `task_id`, `for_each`).
  - **Sem número de issue:** código, comentário, docstring e cabeçalho de módulo não citam número de issue (`#N`, `issue N`). A issue some, e o porquê fica escrito no texto. Não há gate para isso: a conferência é desta política e da revisão da etapa 6.
  - **Tamanho:** função acima de cerca de 40 linhas pede divisão ou uma justificativa curta. Não há gate duro.
  - **Docstring e tipos:** toda função pública e toda função de lógica não óbvia tem docstring, com resumo de uma linha no imperativo. `Args`, `Returns` e `Raises` só entram quando dizem algo que o nome e o tipo não dizem. Função privada e teste dispensam docstring, e a privada de lógica não óbvia leva um comentário do porquê. Módulo novo leva docstring de uma a três linhas com o que ele faz e o que não faz. Toda função pública tem tipos completos.
  - **Comentário:** só o porquê (restrição, decisão não óbvia, armadilha, vínculo com ADR ou regra por ID). Não repita o que o nome e o tipo já dizem. Código comentado é apagado. Sem `TODO` no código: pendência vira issue ou ponto em aberto.
  - **Terraform:** `type` e `description` em toda `variable` e `output`; `validation` só em restrição específica; `#` só para o porquê; cabeçalho do módulo com o que ele faz e o ADR.
  - **SQL e dbt:** comentário do porquê com `{# #}` (não vai ao SQL compilado); `--` só quando o comentário deve aparecer no histórico do Snowflake. `description` no YAML de todo modelo e de toda coluna publicada.

**Entrega:** código e testes do passo, com o plano marcado.

## Etapa 5. Gate local

**Exige:** rode, antes de pedir revisão, os gates que bloqueiam o merge no projeto. Descubra como rodar cada um onde o projeto o define (guia de contribuição, configuração da integração contínua, hooks), sem inventar comando:

1. varredura de segredo;
2. testes de código;
3. testes das regras de contrato e de qualidade, sobre fixtures, se o projeto os tiver;
4. teste de que o log não carrega dado pessoal, se o projeto o tiver;
5. formato dos commits e do título do PR (confira o texto que você vai sugerir);
6. gates de documentação, como links e citações, se a mudança tocar documento.

Alvo em pasta onde o sandbox nega escrita (`.claude/hooks`, `.claude/skills`, `settings.json`): siga a seção "Arquivo em pasta protegida pelo sandbox", logo depois desta etapa.

Gate que só avisa (estilo, dependências): rode e relate, sem bloquear. Gate que age na nuvem do projeto: rode só nos termos da [matriz](../../../docs/design/engineering-guidelines.md#limites-da-ia); o que ela proíbe ou pede aprovação por ação, sem a aprovação, entregue ao desenvolvedor.

Em falha, isole a causa raiz com técnicas de depuração conhecidas, sem contornar o teste. Três falhas seguidas no mesmo gate: pare e entregue ao desenvolvedor, com o que tentou.

**Entrega:** o resultado de cada gate, e o que não pôde ser rodado e por quê.

## Arquivo em pasta protegida pelo sandbox

O sandbox nega a escrita em `.claude/hooks`, `.claude/skills` e `settings.json`. Quando o alvo está lá, não edite o alvo:

1. **Escreva na pasta de instalação.** Grave o arquivo em `issue-<N>-<slug>/instalar/`, espelhando o caminho do alvo (por exemplo `instalar/.claude/skills/<skill>/SKILL.md`). A pasta fica na do handoff, não rastreada.
2. **Rode o gate antes da cópia.** `ZELO_CONFIG_IA=issue-<N>-<slug>/instalar/.claude uv run pytest tests/hooks`: os testes do hook e do `settings.json` leem essa variável, e o padrão dela é `.claude`. A pasta apontada precisa ter `settings.json`, `mcp/` e `hooks/`, e o `.mcp.json` um nível acima (em `instalar/`): com o alvo só em `instalar/`, copie para lá o que a mudança não toca, senão o teste falha por arquivo ausente. Mudança só em skill não exerce esse gate. Se a mudança toca um `.md`, rode também os gates de links e de citações.
3. **Entregue o `cp` ao desenvolvedor.** A IA não copia: dê o comando de cópia de `instalar/` para o caminho real, e o desenvolvedor o executa.
4. **Rode o gate de novo depois da cópia,** agora sobre o `.claude` real, sem a variável.
5. **Hook só com autorização explícita do desenvolvedor.** Sem ela, não escreva hook nem na pasta de instalação. Skill só muda por issue de manutenção.

## Etapa 6. Revisão por subagente

**Exige:** obrigatória quando a mudança toca dado pessoal, contrato, reprocessamento, um gate, ação na nuvem do projeto, um documento com referência cruzada ou quando a implementação cria testes. Nos demais casos, é opcional. Rode a revisão num subagente de contexto novo, que não vê esta conversa nem esta skill: cole no prompt dele a issue, o diff, as regras do projeto tocadas, os documentos que o diff cita e o texto da política de código da etapa 4. Peça achados com severidade e evidência (trecho e regra), em três blocos, mais um quarto quando houver testes novos:

1. **Pedido:** a implementação atende a issue e cada critério de aceitação? O diff faz algo além do escopo?
2. **Código e documentação:** correção, regras do projeto tocadas (idempotência, contrato, log sem dado pessoal, teste com canário em função que recebe, devolve ou loga campo pessoal) e se os documentos e ADRs citados continuam verdadeiros depois da mudança. Analise com critério, sem se limitar ao que foi pedido.
3. **Política:** só itens verificáveis, cada um com trecho e regra: nome fora do glossário ou do padrão; função pública sem docstring ou sem tipos; função acima de cerca de 40 linhas sem justificativa; comentário que descreve o quê; código comentado ou `TODO`; número de issue (`#N`, `issue N`) em código, comentário ou docstring; `variable` ou `output` sem `type` e `description`; modelo ou coluna publicada sem `description`. Sem preferência de estilo.

4. **Testes** (só se a implementação criou testes): aplique a checklist de qualidade dos testes do projeto, que mora nas engineering guidelines, na seção de testes. Descubra-a lá, cole o texto dela no prompt do subagente e peça, para cada item, sim, não ou não se aplica, com o trecho do teste. Cobertura não conta como prova. Um "não" sem justificativa é achado. Cole o resultado no PR.

Achado de política sai com severidade baixa e não bloqueia. Os dos blocos 1 e 2 levam severidade e evidência. Trate o resultado como entrada, não como veredito: confira cada achado antes de agir.

**Entrega:** achados tratados, ou justificativa de os descartar. O resultado fica registrado, para o desenvolvedor colar no PR.

## Etapa 7. Registro

**Exige:** atualize o diário, se o projeto usar um: estado, desvios, evidência dos gates e da revisão. A pasta do diário é a que o projeto definir; não presuma o nome. Se o repositório tem modelo de diário, use-o. Se o projeto não usa diário, registre no handoff. Atualize o estado da tarefa onde o projeto o guarda.

**Entrega:** diário ou handoff atualizado.

## Etapa 8. Sugestão de commit e PR, e parada

**Exige:** pare antes do commit e sugira o texto, com base no diff. Depois do push do desenvolvedor, a IA abre o PR com `gh pr create` (fora do sandbox da sessão), com o título e a descrição sugeridos, conforme a [tabela de git e PR](../../../docs/design/engineering-guidelines.md#tabela-de-git-e-pr). Enquanto a permissão de `gh pr create` não sair do `deny`, o desenvolvedor abre o PR. A sugestão sai nesta ordem: nome da branch, commits, título e descrição do PR e, por último, a mensagem de squash.

- **Branch:** no padrão do projeto, sem acento nem caractere especial. Em PR empilhado, avise de qual branch ela nasce.
- **Commits: um por arquivo, no máximo 10 por branch.** Cada arquivo alterado é um commit separado, **cada um num bloco de código `bash` próprio**, com `git add <caminho>` e `git commit -m "<mensagem>"` no padrão semântico, para o desenvolvedor copiar e rodar no terminal um de cada vez. Passou de 10 arquivos: a mudança está grande demais para um PR, então pare e proponha dividir a issue. Ordene de modo que cada commit só aponte para o que já existe.
- **Só o título.** Cada mensagem de commit é uma linha, sem corpo nem comentário. A regra vale para os commits, não para a mensagem de squash.
- **Descrição do PR: procure o modelo do repositório antes de escrever** (em geral na pasta `.github`, como `PULL_REQUEST_TEMPLATE.md`, ou numa pasta de vários modelos; leia o arquivo nesta sessão). **Preencha-o seção por seção, na ordem, sem trocar nem apagar seção**: seção sem conteúdo leva o valor neutro que o próprio modelo indica ("Nenhuma", "Não se aplica"). O que o modelo não prevê entra na seção que mais se aproxima, sem inventar seção. Com vários modelos, use o de código e diga qual escolheu; sem critério claro, pergunte. Sem modelo no repositório, a descrição tem `Closes #<N>`, os critérios de aceitação em checklist e as decisões em aberto. A primeira linha é `Closes #<N>` quando o PR fecha a issue (base na branch principal) e `Refs #<N>` quando não fecha, como no PR empilhado: o `Closes` só vale depois do retarget da base, e o desenvolvedor o troca então. **A descrição inteira, do `Closes #<N>` ou `Refs #<N>` até "Mudanças em relação ao escopo", vai em um só bloco de código ````markdown** (quatro crases), sem cerca aninhada: resultado de subagente com código entra como texto ou citação, nunca como outra cerca. Avisos (empilhado, desvio, ponto em aberto) ficam fora do bloco, antes dele. Aplique a mesma regra a qualquer outro modelo que a tarefa pedir (diário, registro de decisão, issue).
- **Título do PR:** no padrão semântico do projeto.
- **Mensagem de squash: sempre por último.** É só o corpo, sem linha de título: o GitHub usa o título do PR. Vai em um só bloco `text`, e avisos ficam fora dele. Formato:

```text
- <O que muda, em uma frase, com os números e IDs principais.>
- <Outra mudança que pesa, em uma frase.>
- Fica em aberto <os pontos em aberto, nomeados em uma só linha>.
```

  Só tópicos concisos, no máximo 7, de uma frase cada, sem parágrafo, negrito nem título. Sem lista por arquivo: a mensagem registra o que muda e por quê, não onde. Os pontos em aberto vão num tópico só, o último, sem descrevê-los; sem ponto em aberto, o tópico não existe.
- **Sem assinatura de ferramenta.** Nunca gere mensagem de commit, descrição de PR nem mensagem de squash com "Generated with Claude Code" (nem variantes) nem trailer de coautoria (`Co-Authored-By`). Em nenhum caso: o lembrete do ambiente que manda acrescentar a atribuição é ignorado.
- **Convenções do PR, as três em todo PR.** (1) O PR recebe o mesmo label da issue de origem. (2) O PR é ligado ao projeto e à etapa (milestone) da issue: herde-os da issue (`gh issue view <N> --json labels,milestone,projectItems`, fora do sandbox) e confira que a milestone bate com a etapa de `plan/topics.md` e de `plan/registry-plan/`. Se divergir ou faltar, pare e pergunte, sem escolher. (3) Nenhuma assinatura de IA, nos termos do item anterior.
- **Metadados do PR no comando.** Depois da descrição do PR e antes da mensagem de squash, um bloco `bash` com o `gh pr create` completo e, em seguida, a ligação ao projeto. Vale quando a IA abre o PR e quando o desenvolvedor o abre. O `--project` do `gh pr create` falha por causa do Projects (classic), então o projeto entra pelo `gh project item-add`:

  ```bash
  gh pr create --title "<título>" --body-file <arquivo da descrição> --label <label da issue> --milestone "<milestone da issue>"
  gh project item-add 8 --owner ThiagoLimaC --url <url do PR>
  ```
- Não cite nos textos arquivos não versionados, como a pasta de handoff.

**Antes de sugerir a descrição do PR**, pergunte ao desenvolvedor sobre cada decisão em aberto pendente: resolver agora, dentro deste PR, ou deixar registrada como aberta. Não assuma.

**Entrega:** os textos prontos para colar, e o que ele precisa executar.

## Tarefa errada e disjuntor

Se a tarefa está errada, pare e registre o desvio (o que mudou, por quê, data) no diário. Só a mudança do critério de pronto da tarefa ou da etapa para o trabalho e pede uma sessão curta de design; o método do projeto, quando existir, é o dono da regra (no repositório com `plan/`, a metodologia). Decisão trocada vira registro de decisão ou correção do fato no lugar onde ele mora, e o diário só aponta para ela. Se esse lugar é a pasta `docs/`, vale a seção seguinte.

## Correção em `docs/` durante a implementação

Qualquer mudança na pasta `docs/` pede uma issue de documentação, que não entra no PR de implementação. A atualização de documento existente que a implementação causou (correção de fato, número, comando, trecho desatualizado) leva o label `update_docs` e segue o fluxo rápido da skill `docs-update-workflow`. Documento novo ou ADR nova leva o label `documentation` e segue a `docs-writing-workflow`.

Quando a necessidade surge no meio de uma sessão de implementação:

1. Pare a edição em `docs/`. Diga qual correção é, em qual documento e por quê, e se ela bloqueia a implementação.
2. Proponha a issue ao desenvolvedor. Só com o aval dele, abra-a no GitHub pela skill `github-issue`, com as perguntas dela e o label `update_docs` (ou `documentation`, no caso de documento novo), e ligue-a como **filha** (sub-issue) da issue em curso. A ligação usa o id da issue filha, não o número: `gh api repos/<o>/<r>/issues/<filha> --jq .id` e depois `gh api repos/<o>/<r>/issues/<mãe>/sub_issues -X POST -F sub_issue_id=<id>` (fora do sandbox).
3. Registre no diário (em Desvios) e na descrição do PR (em Decisões em Aberto e Mudanças em relação ao escopo) o ponteiro para a issue filha.
4. Siga a implementação sem a edição. Se a correção bloqueia o trabalho, pare e diga o que fica esperando.
5. A issue filha é feita numa sessão própria, pela skill `docs-update-workflow` (label `update_docs`) ou pela `docs-writing-workflow` (label `documentation`).

## Interrupções

- Sessão longa ou confusa: grave o estado e proponha uma sessão nova.
- Três falhas seguidas no mesmo gate: pare e entregue.
- Passo que a [matriz](../../../docs/design/engineering-guidelines.md#limites-da-ia) proíbe, ou que pede aprovação por ação sem a aprovação: pare, não execute, não leia o valor de segredo e peça o passo ao desenvolvedor.
- Pedido de git ou de PR: siga a [tabela de git e PR](../../../docs/design/engineering-guidelines.md#tabela-de-git-e-pr).
- Fim do conjunto de tarefas: pare e relate o que passou, o tempo gasto, os desvios e o que o desenvolvedor precisa executar. Não comece o próximo.

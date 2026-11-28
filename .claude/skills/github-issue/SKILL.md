---
name: "github-issue"
description: Rascunhar e criar issues no GitHub seguindo o template pessoal do Thiago (Título/Contexto/Escopo/Critérios de Aceitação/Bloqueado Por), com título em padrão de commit semântico, ancoragem no contexto do projeto, e perguntas sobre Project/label/milestone/assignee antes de criar. Use sempre que o usuário pedir para criar, abrir, rascunhar ou "transformar isso" numa issue do GitHub, mencionar "abrir issue", "issue pra esse projeto", registrar uma tarefa/bug/feature no tracker — mesmo que ele não peça explicitamente "o template".
---

# Criação de Issues no GitHub (template pessoal)

## Quando usar

- Pedido direto para criar/abrir/rascunhar uma issue no GitHub.
- Pedido para "transformar isso em uma issue", "registrar essa tarefa no board", "isso vira uma issue".
- O usuário fornece só parte do conteúdo (ex.: só título e escopo) e espera que o resto seja
  preenchido a partir do contexto da conversa/projeto.

## Princípios (não negociáveis)

1. **Ancoragem no contexto** — antes de escrever qualquer campo, procure no histórico da conversa
   e nos documentos do projeto (arquivos do Project, memória, ADRs, docs de contexto) elementos que
   sustentem a issue. Não invente contexto sem lastro.
2. **Concisão obrigatória** — Contexto e Escopo são curtos e diretos, no nível de intenção/design de
   software. Nada de prosa longa. Se está difícil resumir em poucas linhas, o escopo provavelmente
   está grande demais para uma issue só — sinalize isso ao usuário em vez de forçar um texto longo.
   A meta é uma issue concluída por dia: respeite os tetos de "Dimensionamento".
3. **Nunca adivinhar o ambíguo** — qualquer campo com dúvida real (não apenas estilo) vira pergunta
   objetiva ao usuário. Suposições de estilo podem ser feitas e sinalizadas; suposições de conteúdo,
   não.
4. **Criação é ação pública e não é trivialmente reversível** — sempre mostre o rascunho completo
   da issue (todos os campos + project + labels + milestone + assignee) e peça confirmação explícita
   do usuário antes de rodar o comando de criação. Nunca crie a issue direto.

## Granularidade da issue: PR revisável é a unidade

Antes de preencher qualquer campo, decida a granularidade certa. O critério de corte **não** é
"cada fase (Intenção/Design/Implementação) sempre vira uma issue" — é **"isso vira um PR revisável
separado?"**:

- Se o pedido cabe inteiro numa fase pequena e autocontida (ex.: uma ADR curta que só formaliza uma
  decisão de Intenção já fechada em outro documento), uma issue só é suficiente — não fragmente por
  fragmentar (não compensa abrir PR separado pra dois arquivos de doc).
- Se o pedido cruza fronteiras de fase de forma "cara" (ex.: uma feature que envolve escrever
  PRD/user stories **e** implementar código), ou se uma fase sozinha já é grande o bastante para
  virar mais de um PR (ex.: cada model dbt tem seu próprio ciclo Red/Green — "1 model = 1
  issue/PR", não "a feature inteira = 1 issue de Implementação"), proponha quebrar em N issues e
  peça confirmação antes de criar qualquer uma delas.
- **PRs empilhados (stacked PRs)** são um resultado aceitável e esperado de dividir por
  fase/sub-fase: branches subsequentes podem nascer uma da outra sem esperar merge em `main`. Ao
  propor a quebra, deixe isso explícito quando fizer sentido ("issue N pode virar PR empilhado
  sobre o PR da issue N-1") em vez de assumir que cada issue precisa esperar a anterior mergear.

### Dimensionamento: cabe em uma sessão?

Meta do projeto: **pelo menos uma issue concluída por dia**, em sessões curtas e objetivas. Issue
longa vira discussão longa, e é aí que a IA se perde e o desenvolvedor também. O que alonga uma
issue é o número de **decisões em aberto**, não o número de arquivos: escrever com as decisões já
tomadas é rápido; decidir e escrever ao mesmo tempo estoura.

Antes de rascunhar, conte e compare com os tetos iniciais (valores de partida, ajustáveis com os
dados reais do Project):

| Medida | Teto | Se estourar |
| --- | --- | --- |
| Decisões em aberto | 2 a 3 | separar uma sessão de decisão (entrevista) da issue de escrita, ou quebrar |
| Critérios de Aceitação | até 5 | quebrar em issues menores |
| Itens de Escopo (primeiro nível) | até 4 | quebrar em issues menores |
| Esforço estimado | cabe em 1 sessão de cerca de 4h, com PR pronto para revisão | quebrar |

Regras de aplicação:

1. **Contar de verdade.** Liste as decisões em aberto que a issue exigiria (ferramenta a escolher,
   formato a definir, ponto do documento a rever). Decisão já registrada em documento do projeto
   não conta como em aberto.
2. **Separar decidir de escrever.** Se há decisões demais, proponha primeiro a sessão de decisão e
   deixe a issue de escrita para depois, com as decisões já fechadas e citadas no Contexto.
3. **Um ADR por issue**, ou dois a três quando forem acoplados. Consolidações (ex.: matriz de
   custo) ficam em issue própria, bloqueada pelos ADRs que consolidam.
4. **Dúvida vira quebra.** Se a resposta para "fecha em uma sessão?" for "talvez", quebre.
5. **Regra de sobra.** Se a sessão acabar e a issue não fechar, o que está pronto vira PR e o resto
   vira uma nova issue; a original não se estende.
6. **Fila pronta.** Mantenha 2 ou 3 issues à frente com decisões resolvidas e critérios escritos,
   para a sessão do dia seguinte não começar do zero. Sugira isso ao quebrar uma demanda em N issues.
7. **Issue mãe.** Para demandas grandes com PRs empilhados, crie as filhas desde o início (cada
   filha é uma issue diária) e deixe a mãe só como agregadora.

Ao propor uma quebra, mostre a contagem que a motivou (ex.: "5 decisões em aberto, teto 3") e peça
confirmação, como já previsto na granularidade. Se o usuário quiser manter uma issue acima dos
tetos, registre a exceção no rascunho em vez de recusar.

**Calibração:** os tetos são de partida. Quando o Project tiver data de início por issue, compare
tempo de ciclo com número de decisões e critérios e ajuste a tabela.

### Bloqueado Por — primeira tentativa automática pela cadeia de fase

Quando a demanda foi quebrada em mais de uma issue por fase, preencha "Bloqueado Por" **assumindo
como primeira tentativa** a cadeia natural, sem perguntar de novo o que já é óbvio pela própria
quebra que você acabou de propor:

- issue de Design é bloqueada pela issue de Intenção correspondente (se existir separada);
- issue de Implementação é bloqueada pela issue de Design correspondente (ou pela sub-issue de
  Design mais específica, no caso de granularidade fina tipo "1 model = 1 issue").

Só pergunte quando: (a) a issue "mãe" da fase anterior ainda não existe no repositório — não dá
pra referenciar o que não existe; nesse caso pergunte se ela deve ser criada antes ou se a issue
fica sem essa dependência por enquanto; ou (b) houver dependência adicional que a cadeia de fase
não cobre (ex.: depende de outra feature não relacionada). Fora dessas duas situações, não é
necessário confirmar a cadeia de fase com o usuário — ela já foi implicitamente aprovada quando ele
aceitou a quebra em N issues.



## Mecanismo de criação

Detecte o que está disponível nesta sessão, nesta ordem de preferência:

1. **Conector MCP do GitHub já carregado** (tools com prefixo relacionado a github/issues/projects)
   → use-o para listar labels/milestones/projects/issues e para criar a issue.
2. **`gh` CLI autenticado** (`gh auth status` via bash) → use `gh issue create`, `gh label list`,
   `gh milestone list`, `gh project list`, `gh issue list --search` conforme necessário.
3. **Nenhum dos dois disponível** → use o **Modo script** (seção abaixo). Não tente criar issues de
   verdade no sandbox: ele não tem credenciais do GitHub, e a criação real só acontece na máquina do
   usuário.

Se ambos estiverem disponíveis, prefira o conector MCP (mais estruturado); use o `gh` CLI como
fallback ou quando o usuário pedir explicitamente.

O **repositório-alvo nunca é assumido** — pergunte explicitamente qual repositório (`owner/repo`)
antes de prosseguir, mesmo que pareça haver só uma opção óbvia no contexto.

### Modo script (fallback)

- **`issues.md`**: cada issue começa com `## #N · <título semântico>`. O corpo é exatamente o
  esqueleto de `assets/template.md` (Contexto, Escopo, Critérios de Aceitação, Bloqueado Por), sem o
  título. N = 1, 2, 3… na ordem de criação, em ordem de dependência.
- **Bloqueado Por**: para issues do mesmo lote, use `#N` (a chave do arquivo) e referencie só
  chaves anteriores. Para issues que já existem no repositório, use `dono/repo#123`, nunca `#123`
  puro, que colidiria com as chaves do lote e seria reescrito.
- Nenhuma linha do corpo pode começar com `## #<número>`.
- **Validação antes de entregar**: rode no sandbox
  `bash scripts/criar-issues.sh -r dono/repo -f issues.md -n`. O dry-run não usa `gh` e pega chave
  duplicada, referência para frente e corpo vazio. Corrija e revalide até passar.
- **Entrega**: entregue o `issues.md` e o comando pronto, montado com as respostas das perguntas de
  execução: `bash criar-issues.sh -r <dono/repo> -f issues.md -m "<milestone>" -p "<project>"
  -a <assignee> -l <label>` (omita as flags que não se aplicam). Entregue o `.sh` só se o usuário
  ainda não o tiver.
- **Instruções ao usuário**: (1) `gh auth login`, e `gh auth refresh -s project` se for usar `-p`;
  (2) rodar primeiro com `-n` e revisar; (3) rodar sem `-n` e confirmar `[s/N]`; (4) se falhar no
  meio, rodar de novo com o `--resume '...'` que o script imprime.
- **Avisos**: labels, milestone e Project precisam existir, e sem `gh` no sandbox não dá para
  verificá-los, então avise. `-p` é o título exato de um Project v2; se o Project for de uma
  organização ou outro dono, usar `-o`.
- A confirmação explícita do princípio 4 continua valendo: mostre os rascunhos completos no chat e
  só gere o `issues.md` e o comando depois do "sim". A confirmação `[s/N]` do script é uma segunda
  camada de segurança, não a substitui.

## Mapeamento com Intenção → Design → Implementação

Este template segue o mesmo framework de 3 fases cognitivas usado no resto do projeto: **Intenção →
Design → Implementação**. Cada campo da issue corresponde a uma fase — mantenha isso explícito ao
preencher, não dilua as fases umas nas outras:

| Campo da issue | Fase | O que captura |
| --- | --- | --- |
| Contexto | **Intenção** | por que a issue existe — a dor/necessidade, ancorada em decisão já tomada no projeto |
| Escopo | **Design** | o que será feito, em nível de arquitetura/design — não como codar linha a linha |
| Critérios de Aceitação | referência ao nível de **Implementação** | condições concretas e verificáveis que a implementação precisa satisfazer para a issue ser considerada pronta |
| Bloqueado Por | — | dependência de outra issue/decisão, não é uma das 3 fases |

Se o Contexto estiver descrevendo *o que fazer* em vez de *por que*, ele vazou pra fase de Design.
Se o Escopo estiver descrevendo *como codar* (nomes de função, SQL literal, etc.), ele vazou pra
fase de Implementação. Se um Critério de Aceitação for vago demais para virar um teste/verificação
concreta, ele ainda não desceu ao nível de Implementação — reescreva-o.

## Estrutura da issue

Esqueleto exato em `assets/template.md`. O rascunho mostrado ao usuário traz, além do corpo, os
campos da issue. Modelo, com um exemplo:

```text
Título:    docs: registrar Type, Effort e Priority na skill github-issue
Type:      Task
Effort:    Medium
Priority:  High
Labels:    documentation
Project:   zelo-data-pipeline-manager
Milestone: <milestone>
Assignee:  <usuário>

## Contexto
## Escopo
## Critérios de Aceitação
## Bloqueado Por
```

Campos:

### Título

- Uma linha só, padrão de commit semântico: `tipo: descrição breve` — tipos aceitos: `feat`, `fix`,
  `docs`, `chore`, `refactor`, `test`, `perf`, `build`, `ci`.
- Esse título também define o nome da branch (ex.: `feat: adicionar gerador sintético de dados` →
  branch `feat/adicionar-gerador-sintetico-de-dados`: minúsculo, espaços viram `-`, sem acentos).
- Se o tipo semântico não for óbvio a partir do pedido, pergunte antes de decidir.

### Contexto — fase de Intenção

- Captura a **Intenção**: por que a issue existe, qual dor/necessidade ela ataca, ancorada no que
  já existe de decisão/discussão no projeto (ex.: decisões registradas nos documentos de contexto
  de negócio, ADRs, ou na conversa atual). Nível de software, não de negócio genérico.
- Curto: 2–4 frases. Não repita o histórico inteiro do projeto — só o necessário para alguém
  entender *por que* a issue existe. Se o texto começar a descrever *o que* fazer, isso é Escopo,
  não Contexto — mova para lá.

### Escopo — fase de Design

- Captura o **Design**: o que vai ser feito, em nível de arquitetura/design — não como implementar
  linha a linha (isso é Implementação, e não cabe aqui).
- Mesma regra de concisão do Contexto: direto, sem prosa longa.
- Pode (e deve, quando ajudar a legibilidade) usar bullet points em vez de parágrafo corrido —
  inclusive subdividindo um bullet em sub-tópicos quando um item do escopo tiver partes distintas.
  Use texto corrido só quando o escopo for realmente simples e não ganhar nada em ser quebrado.

### Critérios de Aceitação — referência ao nível de Implementação

- Cada critério precisa ser concreto e verificável o suficiente para funcionar como checagem de
  **Implementação** pronta (equivalente a um teste/assert, não uma intenção vaga).
- Formate cada critério como checkbox do GitHub — `- [ ]` — nunca como bullet simples (`-`). O
  GitHub renderiza `- [ ]` como caixa marcável na issue; é isso que permite acompanhar o progresso
  item a item.
- Primeiro, procure critérios já implícitos em documentação/contexto do projeto (indicadores, ADRs,
  requisitos já fechados). Se existirem, priorize-os e cite de onde vieram.
- Se não houver nada explícito, sugira no mínimo 4 critérios objetivos e deixe claro que são
  sugestões para o usuário validar/ajustar — nunca preencha como se fosse fato fechado.

### Bloqueado Por

- Busque em issues existentes do repositório (via MCP ou `gh issue list`) e em qualquer
  plano/roadmap documentado no projeto uma dependência real.
- Se a issue nasceu de uma quebra por fase (ver "Granularidade da issue" acima), aplique a cadeia
  de fase como primeira tentativa antes de procurar em outro lugar.
- Se nada for encontrado, pergunte ao usuário se há dependência conhecida — não deixe o campo vazio
  por padrão nem invente uma dependência.

## Type, Effort e Priority

Campos nativos da issue, preenchidos em toda issue. Esta seção é a única dona dos critérios: as skills `cod-implementation-workflow` e `docs-writing-workflow` só apontam para cá.

**Type** (mapeado pelo prefixo do título):

| Prefixo | Type |
| --- | --- |
| `feat` | Feature |
| `fix` | Bug |
| `docs`, `chore`, `refactor`, `test`, `perf`, `build`, `ci` | Task |

**Effort** (quanto custa decidir e acertar, não quanto custa digitar). O peso do Effort no design está na [seção 10.3 da metodologia](../../../plan/metodologia.md#peso-do-effort). A sub-issue de manutenção que a sessão de Manutenção cria ([seção 10.2](../../../plan/metodologia.md#sessao-de-manutencao)) segue esta mesma skill.

| Effort | Critério |
| --- | --- |
| Low | `update_docs` e refactor em geral |
| Medium | documentação que cria ADR ou muda escopo |
| High | implementação com contrato, dado pessoal, reprocessamento ou arquitetura nova |

**Priority** (ordem de entrada):

| Priority | Critério |
| --- | --- |
| Urgent | bloqueia a pilha atual |
| High | entra neste tópico |
| Medium | vai para o próximo tópico |
| Low | fica no backlog |

Se o critério não decidir o valor, pergunte ao usuário. Não adivinhe.

**Como gravar.** Type grava pela API (`-f type=<valor>` no `gh api .../issues`). Priority e Effort são campos em preview que a API não alcança: preencha-os pelo navegador embutido, nos dropdowns da issue, e confira por screenshot. O hook barra `gh api graphql`, então não tente por esse caminho.

## Perguntas de execução (sempre fazer, antes de criar)

Agrupe em uma única rodada de perguntas objetivas sempre que possível:

1. **Repositório**: qual repositório (`owner/repo`)?
2. **Project (GitHub Projects)**: o padrão deste repositório é o Project `zelo-data-pipeline-manager`
   (nº 8, dono `ThiagoLimaC`). Use-o sem perguntar, só confirmando no rascunho. Pergunte só se o
   usuário falar de outro Project. Detalhes de execução com o `gh`: `gh issue create --project`
   falha por causa do Projects (classic), então crie a issue sem a flag e adicione depois com
   `gh project item-add 8 --owner ThiagoLimaC --url <url da issue>`. O token precisa do escopo
   `project` (`gh auth refresh -s project`).
3. **Label**: dê prioridade ao conjunto padrão de labels pré-cadastradas no repositório (as labels
   default do GitHub) antes de propor qualquer coisa nova:
   - `accessibility` — barreira que afeta pessoas com deficiência
   - `bug` — algo não está funcionando
   - `documentation` — melhorias ou adições à documentação
   - `duplicate` — issue/PR já existe
   - `enhancement` — nova feature ou pedido
   - `good first issue` — boa para quem está começando
   - `help wanted` — atenção extra necessária
   - `invalid` — isso não parece certo
   - `question` — mais informação é necessária
   - `wontfix` — não será trabalhada

   Sempre confirme via MCP/`gh label list` quais labels o repo realmente tem (esse conjunto pode
   não ser exatamente esse, ou o repo pode ter outras além dessas) — a lista acima é só a
   referência de prioridade quando bater. Mapeamento de referência a partir do tipo semântico do
   título: `fix` → `bug`; `docs` → `documentation`; `feat` → `enhancement`; demais tipos
   (`chore`, `refactor`, `test`, `perf`, `build`, `ci`) não têm correspondência direta — avalie pelo
   conteúdo, não só pelo tipo.
   **O label decide o fluxo de trabalho da issue.** `documentation` entre os labels manda a sessão
   usar a skill `docs-writing-workflow`; `update_docs` manda usar a `docs-update-workflow` (fluxo
   rápido para atualizar documento existente depois de uma implementação, em geral issue filha da
   de implementação; o label precisa existir no repositório, senão crie com
   `gh label create update_docs`); sem nenhum dos dois, manda usar a `cod-implementation-workflow`. Por
   isso o label é decisivo, não decorativo: escolha-o pelo que a issue entrega (documentação ou
   código/configuração), não só pelo prefixo do título. Issue de `chore`, `refactor`, `test`, `ci`
   ou `build` que muda código ou configuração não leva `documentation`. Issue de `docs` que só
   escreve ou atualiza documento leva `documentation`. Uma issue sem label cai numa pergunta no
   início da sessão, então nunca a crie sem label.

   Só proponha uma label nova quando o tema da issue for claramente diferente de tudo isso **e**
   a nova label for reutilizável (não específica de uma única issue) — nesse caso, proponha um nome
   coerente com o padrão já usado no repo e sinalize que é uma label nova, não existente.
4. **Milestone**: mesma lógica das labels — busque milestones existentes e abertas; se nenhuma
   bater com a issue, sugira criar uma nova com nome coerente com o estágio atual do projeto.
5. **Assignee**: padrão é o próprio usuário (projeto pessoal) — **confirme**, não assuma
   silenciosamente (pode haver exceção).
6. **Type, Effort e Priority**: proponha os três pelos critérios da seção "Type, Effort e
   Priority" (Type pelo prefixo do título) e confirme no rascunho.

## Fluxo resumido

1. Reunir o que já foi dito pelo usuário + contexto do projeto (busca ativa, não passiva).
2. Avaliar granularidade e dimensionamento: uma issue basta, ou o pedido cruza fronteiras de
   fase/PR e deveria virar N issues encadeadas? E cabe em uma sessão, dentro dos tetos de decisões
   em aberto, critérios e escopo (ver "Granularidade da issue" e "Dimensionamento" acima)? Se propor
   quebra, mostrar a contagem que a motivou e aguardar confirmação antes de seguir.
3. Preencher os 5 campos do template para cada issue, sinalizando qualquer suposição de conteúdo
   feita — incluindo "Bloqueado Por" pela cadeia de fase quando aplicável.
4. Fazer as demais perguntas de execução (repositório, project, label, milestone, assignee, Type,
   Effort e Priority) — agrupadas numa única rodada quando possível.
5. Mostrar o rascunho completo de cada issue (título, corpo com os 4 blocos, project, labels,
   milestone, assignee, Type, Effort e Priority) para revisão.
6. Só depois da confirmação explícita do usuário: no mecanismo MCP/`gh`, criar as issues e devolver
   link/número de cada uma; no **Modo script**, gerar o `issues.md`, validar com `-n` (dry-run),
   entregar o `issues.md` + o comando pronto — deixando claro que as issues **ainda não foram
   criadas**, e só serão quando o usuário rodar o comando na própria máquina.

---
name: "docs-writing-workflow"
description: "Padroniza o workflow de escrita/atualização de documentação técnica assistida por IA a partir de uma issue do GitHub, do levantamento de decisões até o PR revisado. Use quando o usuário for escrever ou atualizar documentação ligada a uma issue com o label `documentation`. Issue sem esse label usa a cod-implementation-workflow."
---

# Workflow de escrita de documentação com IA

Este skill padroniza o processo de escrita de documentação técnica usando IA. Foi pensado para escalar entre ambientes: a seção **1. Claude.ai** traz o fluxo completo, a seção **2. Claude Code** herda esse fluxo e lista só as diferenças, e a seção **3. Qualidade textual** é compartilhada entre os ambientes. Nos dois ambientes, o fluxo roda em sessões curtas ligadas por arquivos de handoff (1.0).

**Princípio geral — dimensionamento de etapas:** sempre que você for iniciar qualquer trecho do fluxo com múltiplas etapas ou rodadas (o fluxo como um todo, a entrevista da Etapa 2, uma revisão iterativa etc.), diga ao usuário, antes de começar, uma dimensão aproximada de quantas etapas/rodadas estão previstas — mesmo sabendo que o número pode variar. Nunca deixe o usuário perguntar "quantas rodadas faltam?" no meio do processo; isso significa que a dimensão não foi dada quando devia.

## 0. Conferir o label da issue (antes de qualquer outra coisa)

Esta skill é só para issues com o label `documentation`. Ao abrir, antes de ler a issue por completo, rode (fora do sandbox, pedindo a aprovação) `gh issue view <N> --json title,labels` e leia os labels.

- Com `documentation` e `update_docs` juntos: **pare e pergunte** qual é o fluxo (escrita de documento novo, aqui, ou atualização rápida, na docs-update-workflow). Não escolha sozinho.
- Com `documentation` entre os labels (nome exato, mesmo junto de outros, menos `update_docs`): siga, e diga em uma linha: "Issue #<N>, labels: <lista>. Fluxo de documentação."
- Com `update_docs`, sem `documentation`: **pare**, sem ler mais nada. Responda: "A issue #<N> tem o label `update_docs`. Este fluxo é de escrita de documento novo; o de atualização de documentação é a skill docs-update-workflow. Abra a sessão de novo com ela, ou me diga se o label está errado."
- Com outro label, sem `documentation`: **pare**, sem ler mais nada. Responda: "A issue #<N> não tem o label `documentation`. Este fluxo é de documentação; o de implementação é a skill cod-implementation-workflow. Abra a sessão de novo com ela, ou me diga se o label está errado."
- Sem nenhum label: **pare e pergunte** se a issue é de documentação (sigo aqui) ou de implementação (use a cod-implementation-workflow). Sugira o label pelo prefixo do título: `docs:` pede `documentation`, `feat:` pede `enhancement`, `fix:` pede `bug`; para os demais prefixos, pergunte sem sugerir. Não edite a issue: o desenvolvedor muda o label. Se ele responder "é documentação", siga e registre a decisão em uma linha no handoff assim que ele existir. Se responder "é implementação", pare e aponte a cod-implementation-workflow.

## 1. Claude.ai

### 1.0 Sessões e arquivos de handoff (vale para Claude.ai e Claude Code)
Sessão longa piora a qualidade: o modelo perde o fio e o desenvolvedor também. Por isso o fluxo roda em sessões curtas e objetivas, ligadas por arquivos de handoff, e você sugere trocar de sessão sem cerimônia. A meta é pelo menos um PR por dia, com issues pequenas e incrementais.

**Sessões de uma issue.** Até três, usando só as que a issue precisar. Todas são da mesma issue, e o PR sai no fim da última. O desenho do fluxo está em [fluxo-de-sessoes.drawio](fluxo-de-sessoes.drawio). Cada sessão tem um ambiente e uma fronteira:
- **Intenção (Claude.ai):** o que o documento precisa dizer e por quê (escopo, premissas, fatos de negócio, critérios de aceitação). Só roda quando a issue está vaga ou tem decisão de negócio por fechar. Quando uma decisão pede fundamento, traga-o para a mesa (ver "Fundamento na discussão", em 1.3). Termina gravando `01-intencao.md`.
- **Design (Claude Code):** Etapas 1 e 2 do prompt base (perguntas de design e de estrutura). Quando uma decisão pede fundamento, traga-o para a mesa (ver "Fundamento na discussão", em 1.3). Termina no plan mode, que é obrigatório no fim desta sessão: o desenvolvedor aceita o plano e só então você grava `02-design.md`. Sem aceitação, volte às perguntas.
- **Implementação aninhada (Claude Code):** sessão aberta a partir da de design, que só materializa o que os arquivos de handoff registram. Em documentação, é a escrita: da Etapa 3 em diante (1.4 a 1.8), incluindo as correções incrementais que o desenvolvedor pedir depois de ler o diff (1.7). Em código, é a implementação, que segue o fluxo do dono dele (`plan/prompt.md`, quando o repositório tiver), sem duplicá-lo aqui.

**Quantas sessões** (valores iniciais, a calibrar com o uso):
- Até 3 decisões em aberto: uma sessão só, e o fluxo corre sem troca.
- De 4 a 8: duas sessões, design e escrita.
- Mais de 8: proponha quebrar a issue (1.2).
- Escopo vago ou decisão de negócio por fechar: sessão de intenção antes do design, qualquer que seja o número de decisões.

**Peso do design pelo Effort.** Leia o campo Effort da issue e aplique o peso da [seção 10.3 da metodologia](../../../plan/metodologia.md#peso-do-effort), que é a dona dele. Os critérios de cada Effort moram na skill `github-issue`, na seção "Type, Effort e Priority". Sem Effort preenchido, pergunte ao desenvolvedor.

O número de decisões se confirma ao fim da Etapa 1. Até lá, é estimativa a partir da issue. Diga ao usuário quantas sessões você prevê, junto com o dimensionamento de 1.1.

**Arquivos de handoff.** Ficam na pasta `issue-<N>-<slug>/`, na raiz do repositório, não rastreada e temporária (o slug é o nome curto da issue, sem acento). Se o usuário já tiver uma pasta com o nome da issue, use essa. Regras de conteúdo:
- Só o que está fechado: decisão, motivo em uma frase, alternativas descartadas e fonte (ou a marca de premissa). Sem transcrição da conversa.
- Curto: uma ou duas telas. Se passar disso, a issue provavelmente está grande demais.
- Português do Brasil, títulos em caixa de frase e sem travessão (padrão mínimo da seção 3 para documentação interna).
- As pendências ficam numa lista própria e viram "ponto em aberto" no documento (1.10).

Molde de `01-intencao.md`:

```markdown
# Issue #<N>: <título> (intenção → design)

Repositório: <owner>/<repo>. Base do PR: <main ou branch bloqueadora>. Data: <AAAA-MM-DD>.

## Escopo fechado
- Entra: <...>
- Fica de fora: <...>

## Critérios de aceitação, como entendidos
- <...>

## Premissas e fatos
- <fato ou premissa> (<fonte ou "premissa do desenvolvedor">)
```

Molde de `02-design.md`:

```markdown
# Issue #<N>: <título> (design → escrita)

Repositório: <owner>/<repo>. Base do PR: <main ou branch bloqueadora>. Data: <AAAA-MM-DD>.

## Decisões
- Q<n> <título>: <decisão>. Motivo: <uma frase>. Descartadas: <alternativas>. Fonte: <link ou documento>.

## Pendências em aberto
- <...>

## Documentos afetados
- <caminho>: <o que muda> (zero drift, 1.9)

## Critério → decisão
- <critério de aceitação>: <decisões que o atendem>
```

**Não comitar.** A pasta é local. A IA nunca comita (1.8), e você sugere uma vez ao usuário adicionar `issue-*/` a `.git/info/exclude`, para que um `git add .` não a leve para o PR. O desenvolvedor apaga a pasta depois do merge (1.14).

**Gravar.** Com a pasta do repositório acessível (1.11), grave os arquivos ali. Sem acesso, entregue o conteúdo no chat, em bloco de código, para o usuário salvar.

**Localizar ao iniciar a sessão.**
1. Se o usuário colou ou anexou o arquivo, use esse e não procure.
2. Senão, com a issue definida (1.1), procure uma pasta não rastreada cujo nome contenha o número ou o slug da issue: `git ls-files --others` filtrado pelo número (isso enxerga também pastas ignoradas por `.git/info/exclude`), ou `Glob` e listagem da pasta conectada.
3. Achou mais de uma: pergunte qual. Não achou: diga que não encontrou e pergunte se segue só pela issue ou se falta trazer o arquivo.
4. Diga em uma linha qual sessão é esta e o que leu. Trate os arquivos como a fonte das decisões, e releia do repositório qualquer trecho de documento que for citar.

**Regra da sessão de escrita.** Não reabra decisão registrada em `02-design.md`. Se achar erro ou lacuna, pare, diga qual e proponha uma sessão curta de design para resolver. Só um fato novo trazido pelo usuário muda uma decisão na hora, e a mudança é registrada no arquivo.

**Trocar de sessão.**
- Ao fechar uma etapa (fim da intenção, fim da entrevista), grave o arquivo, avise que a sessão acabou e entregue a frase de abertura da próxima, por exemplo: "Sessão de escrita da issue #<N> no repositório <repo>. Leia a pasta `issue-<N>-<slug>` e siga a skill docs-writing-workflow a partir da Etapa 3."
- No meio da sessão, sugira a troca, depois de gravar o estado no arquivo, quando houver sinal de desgaste: a entrevista passou de cerca de 8 perguntas, uma pergunta se repete, uma resposta contradiz o arquivo, dois assuntos se misturaram ou o usuário diz que a sessão está longa. Não espere o erro aparecer. O usuário decide, e se ele preferir seguir, siga.

**Nome da sessão de design.** Assim que a issue for definida (1.1), a sessão de design leva o título `issue #<N> - design`, para o usuário achá-la na barra lateral. Se o design cobre só uma fatia da issue, acrescente o complemento entre parênteses: `(PR <letra>)` quando a fatia corresponde a um PR da pilha (A, B, C na ordem da pilha, sempre começando em A) ou `(fatia <nome curto>)` quando ainda não há PR definido. Issue inteira, sem complemento. A frase de abertura de uma sessão de design (sessão nova) manda nomeá-la assim.

### 1.1 Abertura
Pergunte ao usuário, em uma única pergunta objetiva:
- Qual **issue** (número)
- Qual **projeto** (GitHub Project, se houver)
- Qual **repositório**

Owner padrão dos repositórios: `ThiagoLimaC` (só pergunte o owner se o usuário mencionar outro).

Com a issue definida, localize o arquivo de handoff (1.0) e diga em uma linha qual sessão é esta.

Em seguida, abra a issue no navegador embutido (browser pane / "container lateral") na URL da issue, para o usuário acompanhar visualmente enquanto a IA lê o conteúdo.

Já nesta abertura, adiante ao usuário o desenho geral do fluxo que vem pela frente e uma dimensão aproximada de quantas etapas ele vai ter (leitura → 3 etapas do prompt base → plan mode → escrita → verificação de critérios → revisão cruzada → sugestão de commit/PR) e quantas sessões prevê (1.0), para que ele tenha noção de escopo antes de começar.

### 1.2 Leitura da issue e bloqueios
Leia a issue **por completo**: contexto, escopo, critérios de aceitação e bloqueios ("Bloqueado por").

Se houver bloqueios:
- Verifique se as issues/PRs bloqueadores já foram mergeados.
- Se não: esta issue será um **PR empilhado** sobre o PR da bloqueadora — a branch nasce do branch dela, não de `main`.

Sugira o nome de branch ideal (padrão semântico, ex.: `docs/nome-da-issue`, evitando acentos/caracteres especiais no nome — eles já causaram falsos alarmes em hooks de git), indicando explicitamente se ela deve nascer de `main` ou da branch da bloqueadora.

**Dimensionamento da issue.** Depois de ler a issue, avalie se ela cabe em um PR de um dia. Sinais de que não cabe: mais de 8 decisões em aberto, escopo vago, vários documentos grandes por reescrever. Se não couber, proponha quebrá-la antes de começar, em issues menores, cada uma com o seu ciclo completo (decidir e escrever) e o seu PR, já pensando na ordem dos PRs empilhados pela dependência entre elas. Ofereça rascunhar as issues com a skill `github-issue`. O usuário decide, e se ele preferir seguir com a issue inteira, divida em sessões conforme 1.0. Não abra issue só de decisão: a decisão fica registrada no arquivo de handoff e vira texto no PR da própria issue.

### 1.3 Prompt base (execução por etapas, com confirmação)
Rode as três etapas abaixo **uma de cada vez**, aguardando confirmação explícita do usuário entre elas — nunca encadeie sem pausa:

**Etapa 1 — Decisões em aberto**
> Leia a issue #N e os documentos que a bloqueiam. Não escreva nada ainda. Liste as decisões em aberto que esta issue exige e as alternativas de cada uma, com fontes.

Apresente a lista em bullet points, com um padrão de emoji para diferenciar o tipo de item (🔓 decisão em aberto, ⚖️ alternativa, 📎 fonte). Regras de conteúdo, não só de formato:
- **Fontes**: busque sempre em documentação oficial, blogs oficiais de projeto/ferramenta, ou sites reconhecidos pela seriedade do conteúdo (nada de fontes genéricas ou de credibilidade duvidosa). Não entregue só o link nu — diga em uma frase por que aquela fonte é relevante/confiável para a decisão (ex.: "documentação oficial do projeto X, cobre Y").
- **Alternativas**: cada alternativa listada precisa de uma descrição real (o que é, principal trade-off), não só o nome. Uma alternativa reduzida a uma linha sem contexto não cumpre esta etapa — o usuário precisa conseguir decidir só lendo a lista.

Pesquisas longas (documentação oficial de ferramentas, normas técnicas) devem ser delegadas a um subagente (Task/Agent), para não encher o contexto da sessão principal — mas a síntese que volta para o usuário precisa manter o nível de detalhe acima, não só uma lista compacta de links.

Pare e pergunte se pode avançar para a etapa 2. Antes, conte as decisões em aberto e confirme o número de sessões (1.0): até 3, tudo segue nesta sessão; de 4 a 8, avise que a escrita fica para outra sessão; acima de 8, pare e proponha quebrar a issue (1.2).

**Etapa 2 — Entrevista (skill `grilling`)**
> Me entreviste sobre elas utilizando a skill grilling, indo às partes difíceis, sem perguntas óbvias.

Antes de começar, diga ao usuário uma dimensão aproximada de quantas perguntas você espera fazer (mesmo que o número real varie e você precise ajustar depois). Invoque a skill `grilling` e conduza a entrevista **uma pergunta por vez**, sem rodadas de 3. Depois de cada pergunta, pare e espere a resposta: o usuário pode tirar dúvidas, pedir mais contexto ou discordar das opções, e isso é discutido antes de seguir. Só passe à próxima pergunta quando ele fechar a decisão da atual, e ao fechar registre a decisão em uma linha. Quando as decisões previstas se esgotarem, avise e pergunte se o usuário quer levantar mais algum ponto ou encerrar a entrevista e avançar de etapa. Ao encerrar, grave `02-design.md` (1.0) e, se a escrita for em outra sessão, entregue a frase de abertura dela.

#### Formato visual de cada pergunta

Vale para a Etapa 2 inteira e complementa o formato da skill `grilling`. Onde houver conflito, vale esta subseção. O design tree e a pergunta final de "seguir ou encerrar" continuam como estão. A seção 3 (qualidade textual) não se aplica a este formato de chat, só ao texto dos documentos.

Motivo: as perguntas citam trechos dos documentos do projeto (K1, K8, US10, §8, P19) e o desenvolvedor não lembra o texto exato de cada um. Sem o texto à vista, ele decide com preguiça de abrir o documento. O desenho existe para que ele bata o olho e lembre.

Há dois tipos de pergunta, e o tipo decide o desenho de cada opção:
- **Pergunta documental:** a decisão muda o texto de um documento do projeto (um ID, uma seção, uma linha de tabela). Cada opção traz o desenho de mudança.
- **Pergunta técnica:** a decisão é sobre arquitetura ou tecnologia, como as de uma ADR (onde fica a deduplicação, qual camada guarda o dado, qual serviço faz a captura). Cada opção traz o desenho de arquitetura, no lugar do desenho de mudança.

Ordem fixa para CADA pergunta:
1. `❓ **Qn** - **<título>**:` e um corpo curto. Não repita nele o que o desenho já mostra.
2. Desenho "Citadas na pergunta", logo abaixo, quando a pergunta cita trecho.
3. Para cada opção: letra e nome em negrito, 1 ou 2 frases (o que é e o principal trade-off). Imediatamente abaixo, o desenho dessa opção (de mudança, na pergunta documental; de arquitetura, na técnica).
4. Depois da última opção: `➡️ **<letra>.**` com a recomendação e o porquê, em 1 ou 2 frases.

##### Desenho "Citadas na pergunta"
- Um bloco de código em texto simples (ASCII puro, sem imagem, SVG nem ferramenta de desenho) por pergunta, com a primeira linha `Citadas na pergunta`.
- Uma caixa `+---+` e `|` por trecho que a pergunta cita. Na borda de cima, o nome do arquivo e o ID do trecho. Dentro, o texto LITERAL do arquivo, sem parafrasear. Para linha de tabela markdown, a linha inteira com os pipes `|`. Cortar com "…" só se passar de 4 linhas.
- Vale também nas perguntas técnicas: o trecho citado pode ser de uma ADR, de um documento, de uma configuração ou de código, com a mesma regra do texto literal.
- O texto vem do arquivo do repositório, lido nesta sessão (pasta conectada, 1.11). Nunca de memória nem de resumo anterior. Se não leu o arquivo, leia antes de desenhar.
- Linhas de texto de no máximo ~74 caracteres, para a caixa caber em 80 colunas. A borda direita `|` fica alinhada.
- Só cite o que a pergunta realmente menciona. Se a pergunta não aponta para trecho de arquivo, não desenhe.
- Sem legenda, sem ligações entre as caixas e sem texto explicativo dentro do desenho.

Molde:

```text
Citadas na pergunta
+-- contratos.md, forma do contrato ------------------------------------+
| Cada source tem um contrato, e cada contrato traz o catálogo por       |
| coluna.                                                                |
+------------------------------------------------------------------------+
```

##### Desenho de mudança (um por opção, na pergunta documental)
- Um bloco de código ASCII por opção. Caixa "<ID> hoje" à esquerda com o texto atual resumido, `--->`, caixa "<ID> passa a" à direita, mais larga, com como o texto fica nessa opção.
- O ID é o mesmo nas duas caixas (K8 e K8). Se a opção muda dois itens, dois pares, no máximo.
- No máximo 3 linhas por caixa: ~26 caracteres na da esquerda e ~40 na da direita. Sem legenda nem caption.

Molde:

```text
+-- K8 hoje ------------+       +-- K8 passa a -------------------------+
| texto atual resumido  | --->  | como o texto fica nessa opção         |
|                       |       |                                       |
+-----------------------+       +---------------------------------------+
```

##### Desenho de arquitetura (um por opção, na pergunta técnica)
- Um bloco de código ASCII por opção, no lugar do desenho de mudança. Nunca os dois na mesma opção. Mostra como o sistema fica se a opção for escolhida: componentes (fontes, jobs, tabelas, serviços, camadas) entre colchetes e o fluxo entre eles com `--->`, da esquerda para a direita.
- O `*` antes do nome marca o que a opção introduz ou muda. O que já existe ou não muda fica sem marca. Sem legenda: o que a opção introduz já está dito no texto dela.
- Os nomes são os reais do projeto, tirados dos documentos lidos nesta sessão, com até ~24 caracteres. Nada de "Serviço A" ou nome inventado.
- No máximo ~6 componentes e ~7 setas, em até duas linhas. As opções da mesma pergunta usam o mesmo layout (mesma ordem e posição para os mesmos componentes), de modo que só mude o que a opção muda e o desenvolvedor compare batendo o olho.
- Sem texto explicativo, cabeçalho nem caption dentro do desenho.

Molde:

```text
[ componente_existente ] ---> [ *componente_novo ] ---> [ destino ]
```

##### Mecânica (só ASCII)
- A entrevista usa só texto e blocos de código ASCII. Não use `show_widget`, `read_me`, SVG, imagem nem outra ferramenta de desenho, e não carregue essas ferramentas.
- A pergunta inteira vai em uma mensagem, na ordem fixa acima: título e corpo, bloco das citadas, cada opção seguida do seu bloco, e a recomendação por último.
- Um bloco por citação e um por opção, cada um logo abaixo do texto que ilustra. Os blocos têm no máximo 80 colunas.

##### O que NÃO fazer (erros da sessão que originou esta regra)
- Legenda com vários símbolos e significados. Cansa e anula o "bati o olho".
- Grafo em zigue-zague com círculos e ligações, estilo session-graph.
- Imagem, SVG ou `show_widget` no lugar do bloco ASCII.
- Parafrasear o documento nas caixas em vez de copiar o texto.
- Repetir o texto completo da pergunta em outra mensagem só para encaixar o desenho.
- Pôr todos os desenhos no fim da pergunta. Cada desenho fica logo abaixo do que ele ilustra.
- Desenho de arquitetura com nomes genéricos inventados, ou diferente de uma opção para outra além do que a opção muda.
- Desenho de mudança e de arquitetura na mesma opção.
- Fazer a próxima pergunta antes de o usuário fechar a decisão da atual.

#### Fundamento na discussão

Vale no Claude.ai e no Claude Code, nas sessões de intenção e de design (1.0).

Quando uma decisão depende de uma prática, de um padrão ou do consenso de uma área (como fatiar um projeto, onde guardar um dado, qual critério de pronto), traga o fundamento para a mesa antes de pedir a decisão, em vez de decidir só com a opinião da sessão. Há dois gatilhos: o usuário pede ("pesquise antes", "qual a base disso") ou você percebe que a opção que recomenda não tem fonte. Nos dois casos, pesquise e volte com uma síntese curta.

- **Fontes de peso primeiro:** documentação oficial, livros e guias de referência da área, playbooks de empresas reconhecidas. Marque cada fonte como lida direto ou como resumo de terceiro, e diga o que não conseguiu ler.
- **A síntese diz três coisas:** o que as fontes sustentam, onde elas divergem e o que isso faz com cada opção da pergunta, incluindo a sua recomendação anterior. Se a pesquisa a enfraquecer, diga isso com todas as letras.
- **Confronto com a experiência:** depois da síntese, abra espaço para o usuário confrontar o fundamento com a vivência dele. Fundamento e experiência entram na decisão juntos, e nenhum dos dois fecha a decisão sozinho.
- **Pesquisa longa** vai para subagente (como em 1.3), mas a síntese que volta mantém o nível de detalhe acima.

Ao fim, quando o conhecimento tiver valor além da issue, ofereça em uma frase transformá-lo em artefato: documento do Project no Claude para consulta e reflexão, ou arquivo no repositório se virar fato com documento dono. A sugestão pode vir do usuário ou de você. Não crie nada sem ele aceitar, e o que entra no repositório segue o fluxo da issue.

**Etapa 3 — Estrutura do documento**
> Proponha a estrutura do documento e mapeie cada critério de aceitação a uma seção.

Mapeie (1:1 ou N:1) cada critério de aceitação da issue a uma seção da estrutura proposta. Pare e peça aprovação antes de escrever qualquer conteúdo do documento. Quando a escrita é uma sessão própria, ela começa por esta etapa, depois de ler os arquivos de handoff (1.0).

### 1.4 Simulação de plan mode
Antes de começar a escrever o documento, apresente um plano do que será feito (equivalente a um "plan mode"): seções a escrever, ordem, o que cada uma vai conter, e quais decisões em aberto ficam registradas como tal. Só escreva depois da aprovação do usuário.

Se o documento for público, o plano também declara o tipo Diátaxis (3.1) e, quando o projeto ainda não tem glossário, propõe o glossário inicial para aprovação (3.6).

### 1.5 Verificação de critérios de aceitação
Depois de escrever, percorra a issue **critério a critério** e mostre onde cada um foi atendido (seção, trecho ou comando específico) — não basta dizer "atendido", aponte o local exato.

### 1.5-B Verificação de qualidade textual
Depois da verificação de critérios (1.5), releia o texto contra a seção 3, no escopo definido em 3.1 para o tipo de documento. Liste os achados com trecho e correção sugerida, aplique as correções que não mudam o significado e pergunte ao usuário antes de aplicar as demais.

### 1.6 Revisão cruzada (subagente)
Use um subagente em **contexto novo** (que não viu a redação sendo feita) para revisar o diff:

> Use um subagente para revisar o diff contra a issue #N. Cada critério de aceitação foi atendido? Há contradição com os documentos existentes? Reporte só lacunas que afetam critérios ou consistência, não preferências de estilo.

O subagente compara o diff com a issue e com os documentos existentes (números, siglas, restrições, decisões já tomadas). Para este subagente de consistência, reporte só o que afeta critérios de aceitação ou gera inconsistência factual, nunca preferência de estilo.

Se o repositório tiver `docs/referencias-cruzadas.md`, use o pedido padrão da seção 5 dele (revisão cega, com passos e formato de relato) no lugar do prompt acima, e cole o resultado, ou "sem achados", na evidência do PR. Sem esse documento, vale o prompt acima.

A revisão de texto depende do tipo de documento:
- **Documento público:** rode também um segundo subagente, em contexto novo, com escopo restrito à seção 3 e limitado a achados objetivos (trecho, regra violada, correção). Ele não avalia consistência factual nem critérios de aceitação. Como o subagente não tem esta skill carregada, cole no prompt dele o texto da seção 3 e o glossário do projeto. Prompt base:

> Use um subagente para revisar o texto do diff apenas contra a seção 3 (qualidade textual) colada abaixo e contra o glossário do projeto. Reporte só achados objetivos: trecho, regra violada e correção sugerida. Não avalie consistência factual nem critérios de aceitação, e não reporte o que a seção 3.5 manda não sinalizar.

- **Documento interno:** só a verificação 1.5-B, sem segundo subagente.

### 1.7 Revisão humana e merge
O desenvolvedor lê o diff inteiro. O merge é **sempre** aprovação humana — a IA nunca aprova nem faz merge. As correções que o desenvolvedor pedir depois de ler o diff entram na sessão de escrita (1.0).

### 1.8 Sugestão de commit e PR (a IA nunca executa)
A [tabela de git e PR](../../../docs/design/engineering-guidelines.md#tabela-de-git-e-pr) das guidelines é a dona da regra, e ela vale também em clone próprio ou temporário: não clone o repositório para agir por conta própria. O papel da IA aqui é **sugerir o texto**, com base na necessidade visível através do diff. Depois de o desenvolvedor dar o push da branch, a IA pode abrir o PR com `gh pr create` (fora do sandbox da sessão), com o título e a descrição sugeridos. Enquanto a permissão de `gh pr create` não sair do `deny`, o desenvolvedor abre o PR. A sugestão sai nesta ordem: commits, descrição do PR e, por último, a mensagem de squash.
- **Commits: um por arquivo.** Pense cada arquivo alterado como um commit separado, incluindo os documentos atualizados por zero drift (1.9). Cada commit vai **num bloco de código `bash` próprio**, com `git add <caminho>` e `git commit -m "<mensagem>"` no padrão semântico (`docs: ...`), para o desenvolvedor copiar e rodar no terminal um de cada vez.
- **Só o título.** Cada mensagem de commit é uma única linha de título, sem corpo nem comentário de commit. O desenvolvedor não trabalha com isso. A regra vale para os commits por arquivo, não para a mensagem de squash.
- **Template do PR: procure sempre, antes de escrever a descrição.** Procure o template no repositório e leia o arquivo nesta sessão. Locais possíveis: `.github/pull_request_template.md` e `.github/PULL_REQUEST_TEMPLATE.md`; `pull_request_template.md` e `PULL_REQUEST_TEMPLATE.md` na raiz; os mesmos nomes em `docs/`; e a pasta `.github/PULL_REQUEST_TEMPLATE/` (vários templates). Com a pasta local acessível (1.11), procure ali. Sem ela, consulte o remoto, por exemplo `gh api repos/<owner>/<repo>/contents/.github`. Se houver vários templates, use o de documentação, se existir, e diga qual escolheu; sem critério claro, pergunte. Se nenhum template existir, diga que não encontrou e use a estrutura padrão do próximo item.
- Sugira o título do PR no padrão semântico (`docs: ...`) e a descrição do PR (para `main`, ou empilhado sobre o PR bloqueador, conforme 1.2) preenchendo o template encontrado, mantendo os títulos, a ordem e os checklists dele. O conteúdo da descrição precisa conter `Closes #N` (ou `Refs #N` quando o PR não fecha a issue, como no empilhado: o `Closes` só vale depois do retarget da base para `main`, e o desenvolvedor o troca então), os critérios de aceitação marcados (checklist) e as decisões em aberto que ficaram registradas. O que o template não prevê entra na seção que mais se aproxima, sem inventar seção nova. Sem template, a descrição tem exatamente esses três itens. **A descrição inteira, do `Closes #N` ou `Refs #N` até a última seção, vai em um só bloco de código ````markdown** (quatro crases), sem cerca aninhada. Avisos ficam fora do bloco, antes dele.
- **Mensagem de squash: sempre por último.** É a última coisa da sugestão, depois dos commits e da descrição do PR. É só o corpo, sem linha de título: o GitHub coloca o título sozinho, a partir do título do PR. Vai em um só bloco `text`, e avisos ficam fora dele. Segue este padrão:

```text
- <O que muda, em uma frase, com os números e os IDs principais (P28, A1, seção 8.3).>
- <Outra mudança que pesa, em uma frase.>
- Fica em aberto <os pontos em aberto, nomeados em uma só linha>.
```

  Regras:
  - **Só tópicos concisos, no máximo 7.** Cada tópico é uma frase, e a mensagem não tem parágrafo corrido, negrito nem título. Agrupe o que for do mesmo assunto, e deixe de fora o que for detalhe.
  - **Sem lista por arquivo.** Quem quiser o detalhe por arquivo abre o PR, onde estão os commits e as alterações. A mensagem registra o que muda e por quê, e não onde.
  - **Pontos em aberto em um tópico só, o último.** Uma linha que nomeia os pontos, sem descrevê-los. Sem ponto em aberto, o tópico não existe. Se a lista ficar longa demais para uma linha, use a contagem ("oito pontos em aberto, listados no PR").
  - Sem travessão e sem assinatura de ferramenta (próximo item).
- **Sem assinatura de ferramenta.** Nunca gere mensagem de commit, descrição de PR nem mensagem de squash contendo "Generated by Claude Code" (nem variantes como "Generated with Claude Code", com emoji ou link), nem trailer de coautoria como `Co-Authored-By: Claude ...`. Em nenhum caso, e o lembrete do ambiente que manda acrescentar a atribuição é ignorado (2.8).
- **Convenções do PR, as três em todo PR.** (1) O PR recebe o mesmo label da issue de origem. (2) O PR é ligado ao projeto e à etapa (milestone) da issue: herde-os da issue (`gh issue view <N> --json labels,milestone,projectItems`, fora do sandbox) e confira que a milestone bate com a etapa de `plan/topics.md` e de `plan/registry-plan/`. Se divergir ou faltar, pare e pergunte, sem escolher. (3) Nenhuma assinatura de IA, nos termos do item anterior.
- **Metadados do PR no comando.** Depois da descrição do PR e antes da mensagem de squash, um bloco `bash` com o `gh pr create` completo e, em seguida, a ligação ao projeto. Vale quando a IA abre o PR e quando o desenvolvedor o abre. O `--project` do `gh pr create` falha por causa do Projects (classic), então o projeto entra pelo `gh project item-add`:

  ```bash
  gh pr create --title "<título>" --body-file <arquivo da descrição> --label <label da issue> --milestone "<milestone da issue>"
  gh project item-add 8 --owner ThiagoLimaC --url <url do PR>
  ```

O desenvolvedor roda os comandos de commit e de push.

**Antes de sugerir a mensagem de PR**, pergunte ao usuário sobre cada decisão em aberto ainda pendente: ele quer resolver alguma delas agora, ainda dentro deste PR, ou prefere deixar registrada como aberta no documento/PR mesmo? Não assuma — pergunte explicitamente antes de finalizar o texto sugerido.

### 1.9 Zero drift
Se a mudança altera outro documento (índice, glossário, ADR anterior), ele é atualizado **no mesmo PR**. Documentação nunca fica "para depois".

### 1.10 Regras de parada
- Duas correções seguidas sem melhora → rode `/clear` e reescreva o prompt com o que foi aprendido.
- Três falhas seguidas na mesma verificação → pare. O desenvolvedor assume a redação daquele trecho.
- Três achados textuais reincidentes na mesma seção após correção → o desenvolvedor reescreve o trecho.
- Informação sem fonte que a IA não consegue justificar → vira ponto em aberto no documento, nunca um fato.
- Sessão longa e confusa, ou dois assuntos misturados → grave o estado no arquivo de handoff (1.0) e abra uma sessão nova. A IA não commita (1.8).

### 1.11 Acesso ao repositório local
Se a pasta do repositório do usuário estiver conectada (device bridge), edite os arquivos **ali**, diretamente, usando as ferramentas de arquivo remoto — nunca crie um clone paralelo para escrever, commitar ou dar push (ver 1.8).

Se você genuinamente não conseguir analisar o repositório local do usuário (device bridge indisponível, pasta não conectada etc.) e precisar de uma cópia só para consulta/leitura, aí sim pode clonar o repositório remoto — mas somente como referência de leitura e para **monitorar o remoto**: fique de olho se o usuário subiu alguma atualização (novo commit/push) na branch, e avise-o quando isso acontecer. Esse clone nunca deve ser origem de commit/push feito pela IA.

### 1.12 Transparência de processamento (modo Cowork)
Quando a sessão estiver em um modo que exibe a lista de tarefas (task list) — mostrando as tarefas em andamento, saídas geradas e entradas de arquivo processadas — utilize esse recurso durante o fluxo (especialmente nas etapas mais longas: pesquisa via subagente, entrevista, revisão cruzada) para manter o usuário a par do progresso sem precisar narrar cada passo em texto. Durante a entrevista, os desenhos substituem a narração textual de qual trecho está sendo discutido; a lista de tarefas continua sendo o meio de mostrar progresso.

### 1.13 Definição de pronto (DoD) de uma issue
- Todos os critérios de aceitação atendidos, com evidência.
- Nenhuma contradição com os documentos existentes (revisão cruzada feita).
- Toda afirmação factual nova tem fonte (oficial/reconhecida) ou marcação de premissa/projeção.
- Decisões em aberto registradas como abertas, no próprio documento — e o usuário foi consultado sobre resolvê-las antes do PR (1.8).
- Documentos dependentes atualizados no mesmo PR.
- Texto conferido contra a seção 3, no escopo do tipo de documento; glossário atualizado; nenhum achado objetivo pendente.
- Diff lido por inteiro pelo desenvolvedor; commit e push executados por ele, e o PR aberto depois do push (por ele ou pela IA), com base no texto sugerido pela IA.

### 1.14 Ao concluir a issue
Registre um plano de tópicos (follow-ups, dívidas, próximas issues sugeridas) para o usuário — ele decide se descarta ou aproveita. Se houve pesquisa de fundamento na sessão e ela ainda não virou artefato, ofereça isso agora (ver "Fundamento na discussão", em 1.3). Cada follow-up que mereça trabalho vira sugestão de issue pequena, que caiba em um PR de um dia (1.2). Lembre o usuário de apagar a pasta `issue-<N>-<slug>/` depois do merge.

## 2. Claude Code

Cobre o Claude Code em **sessão local**, aberta pelo app na pasta do repositório do usuário (não a extensão do VS Code). O fluxo é o da seção 1. Esta seção lista só o que muda: onde nada é dito, vale a seção 1 como está, inclusive 1.8 (a IA abre o PR só depois do push do desenvolvedor) e a seção 3.

Sessão na nuvem (repositório clonado num container) não é coberta aqui. Se a sessão for assim, avise o usuário no início e peça para abrir uma sessão local na pasta do repositório, porque as edições feitas num clone não chegam ao disco dele.

### 2.1 Abertura e leitura da issue
Mesmas perguntas e mesmo dimensionamento de 1.1. Para ler a issue:
- Com o navegador embutido disponível, abra a URL da issue nele, como em 1.1.
- Sem ele, leia a issue completa (corpo, comentários e bloqueios) pelo cliente do GitHub da sessão, por exemplo `gh api repos/<owner>/<repo>/issues/<N>`, e avise que o painel não foi aberto.

A verificação de bloqueios e a sugestão de branch seguem 1.2.

### 2.2 Ferramentas diferidas
Ferramentas como as de plan mode e a de título da sessão podem aparecer como diferidas e só funcionam depois de carregadas com `ToolSearch`. Carregue de uma vez todas as que o fluxo vai usar. As de desenho (`show_widget`, `read_me`) não entram: a entrevista é só ASCII (1.3).

### 2.3 Etapa 2 (entrevista)
O conteúdo da Etapa 2 não muda: skill `grilling`, perguntas sobre as decisões em aberto, dimensionamento prévio e uma pergunta por vez, como em 1.3. O formato é o de 1.3, só em ASCII: blocos de código com as citadas, o desenho de mudança nas perguntas documentais e o de arquitetura nas técnicas. O texto das caixas vem de arquivo lido com `Read` nesta sessão. Espere a resposta antes da pergunta seguinte e diga no início quantas perguntas espera fazer. O fundamento de 1.3 ("Fundamento na discussão") se traz com `WebSearch` e `WebFetch` (2.9) e, se a pesquisa for longa, com subagente (2.6). O artefato oferecido no fim vai para o repositório só se virar fato com documento dono; se a sessão estiver ligada a um Project do Claude, o documento de consulta vai para lá.

### 2.4 Plan mode
Na sessão de design, o plan mode é obrigatório no fim (1.0): a aceitação do plano pelo desenvolvedor é o que libera a sessão aninhada de implementação. No lugar de simular o plan mode (1.4), entre nele de verdade quando as ferramentas `EnterPlanMode` e `ExitPlanMode` estiverem disponíveis. O plano tem o mesmo conteúdo de 1.4 (seções, ordem, decisões que ficam em aberto e, em documento público, tipo Diátaxis e glossário), e a saída do plan mode só acontece com a aprovação do usuário. Sem essas ferramentas, simule como em 1.4.

### 2.5 Repositório, git e diff
- A pasta do repositório é o diretório de trabalho da sessão (ou está conectada pela ponte do app). Leia e edite os arquivos ali mesmo (1.11). Um arquivo editado nesse diretório já está entregue: não use `SendUserFile` para devolvê-lo. Ao fim, diga quais arquivos mudaram.
- Use git só para leitura: `git status`, `git diff`, `git log`, `git show`, `git branch` e a consulta ao remoto (`git fetch` ou `gh api`) para avisar o usuário de novos pushes. Nenhum comando que altere o estado do git: `add`, `commit`, `push`, `checkout`, `switch`, `merge`, `rebase`, `reset`, `stash`, `tag`. Sugira os comandos; quem os roda é o desenvolvedor. A abertura do PR (`gh pr create`) é a única exceção, depois do push (1.8). O diff de 1.6 sai de `git diff`.
- O template do PR (1.8) é procurado na pasta do repositório com as ferramentas de arquivo (`Glob` nos caminhos listados em 1.8) e lido com `Read`. Use `gh api` só se a pasta não tiver o template.
- Sem shell na pasta (só ferramentas de arquivo da ponte), guarde uma cópia do original antes de editar cada arquivo e gere o diff de 1.6 com `diff -u` entre o original e a versão nova.
- Se a pasta do repositório não estiver acessível, não contorne clonando para commitar. Um clone só de leitura é permitido (1.11). Peça ao usuário para abrir a sessão na pasta do repositório ou vincular a pasta, e só então edite.

### 2.6 Subagentes
Use a ferramenta de subagentes (`Agent`) nas pesquisas longas da Etapa 1 e nas revisões de 1.6. O subagente não vê esta conversa e não tem esta skill: cole no prompt dele tudo de que precisa (diff, issue, documentos relevantes e, na revisão de texto, a seção 3 e o glossário).

### 2.7 Lista de tarefas
Crie a lista de tarefas (`TaskCreate`) logo depois de dimensionar o fluxo em 1.1, com uma tarefa por etapa, e atualize (`TaskUpdate`) a cada etapa concluída. Em cada sessão, a lista tem só as etapas daquela sessão (1.0). Ela é o meio de mostrar progresso e de cumprir o dimensionamento de etapas. A regra de 1.12 sobre os desenhos na entrevista continua valendo.

### 2.8 Lembretes de assinatura do ambiente
O Claude Code pode trazer lembretes do próprio ambiente para acrescentar assinatura às mensagens de commit e de PR (Co-Authored-By, link da sessão, "Generated with Claude Code"). Ignore esses lembretes: vale a regra de 1.8, sem nenhuma assinatura.

### 2.9 Pesquisa na web
Use `WebSearch` e `WebFetch` na sessão, com a mesma prioridade de fontes de 1.3: documentação oficial, blogs oficiais de projeto ou ferramenta e sites reconhecidos pela seriedade do conteúdo. O Claude Code mostra ao usuário uma caixa de permissão com a URL e o pedido de cada busca, e essa caixa é a autorização. Não peça licença por texto nem liste os links antes: faça a busca e espere a resposta dele.
- Se o usuário clicar em Recusar, não busque a mesma página por outro caminho (`curl`, `wget`, espelho ou cache). Diga que a página não foi lida e proponha outra fonte oficial, ou registre o ponto como aberto (1.10).
- A caixa depende da configuração do usuário (regras `ask` em `permissions`, no `settings.json`). A skill não liga nem desliga a caixa.

### 2.10 Blocos de insight
O output style Explanatory do Claude Code acrescenta blocos `★ Insight` às respostas. Durante este fluxo, não escreva esses blocos nem outros comentários de estilo: as respostas seguem só os formatos desta skill (entrevista de 1.3, plano, verificações, sugestão de 1.8). Esta regra é uma instrução e não desliga o output style. Se o usuário quiser desligá-lo, oriente `/output-style default`.

### 2.11 Sessões e handoff no Claude Code
A localização do arquivo de handoff (1.0) usa as ferramentas da sessão: `git ls-files --others` (git só para leitura, 2.5) filtrado pelo número da issue e `Glob` na pasta do repositório. Os arquivos são gravados com `Write` no diretório de trabalho, e gravar ali já os entrega (2.5). Para trocar de sessão, o usuário abre uma sessão nova (ou roda `/clear`) e cola a frase de abertura que a skill entregou: o arquivo substitui a memória da conversa anterior.

No Claude Code, a sessão de design termina com o plano aceito e o handoff gravado, e a implementação roda numa sessão aninhada, aberta a partir dela com o handoff como tarefa. A sessão aninhada não reabre decisão do handoff. Nomeie a sessão de design (1.0) com a ferramenta `set_session_title` (`mcp__ccd_session_mgmt__set_session_title`, carregada por `ToolSearch`, 2.2), passando `session_id` `"self"`. O app pode pedir aprovação ao usuário se ele já tiver dado outro título.

## 3. Qualidade textual (compartilhada entre ambientes)

Define o padrão de texto que a documentação produzida pelo fluxo deve cumprir, seja em Claude.ai ou em Claude Code. Vale para todo trecho escrito ou reescrito pela IA. É aplicado na verificação 1.5-B e serve de critério de leitura para o desenvolvedor em 1.7.

**Princípio:** cada regra precisa ser verificável apontando para um trecho concreto. "Está fraco" não é achado; "esta frase tem 41 palavras e duas orações encaixadas" é.

### 3.1 Escopo por tipo de documento

- **Documentação pública** (por exemplo, `site_docs/` do ddf): padrão completo, seções 3.2 a 3.6.
- **Documentação interna** (escrita para agentes ou para o próprio desenvolvedor): padrão mínimo, que é:
  - correção gramatical (3.2, item 9);
  - consistência terminológica (3.2, item 6, 3.3 e 3.6);
  - caixa de frase nos títulos (3.2, item 7);
  - proibição de travessão (3.4);
  - sem trecho truncado ou oração colada sem conector.

  Didática, escaneabilidade e o restante do catálogo de 3.4 não se aplicam.
- Antes de escrever qualquer documento público, declare o tipo segundo o Diátaxis: tutorial, guia prático, referência ou explicação. Texto que mistura tipos deve ser dividido, não polido.

### 3.2 Norma culta e clareza

1. **Norma padrão sem rebuscamento.** Português do Brasil, ordem direta, vocabulário corrente.
2. **Frases curtas, uma ideia por frase.** Referência de cerca de 25 palavras. Não é limite duro: frase mais longa passa se for lida sem reler. Sinal de alerta: mais de duas orações encaixadas, ou vírgula separando sujeito de verbo.
3. **Voz ativa** quando importa quem executa a ação. Passiva é aceitável quando o agente é irrelevante.
4. **Presente do indicativo** para descrever comportamento e dar instruções.
5. **Segunda pessoa ("você")** em tutoriais e guias práticos. Em explicação e referência, descreva o sistema de forma impessoal.
6. **Um termo por conceito.** Se o texto chama algo de "Porta", não alterna com "Port" ou "interface" no mesmo documento. Termo novo entra com definição na primeira ocorrência; sigla, por extenso na primeira vez.
7. **Títulos em caixa de frase.** Só a primeira palavra e os nomes próprios em maiúscula.
8. **Conclusão primeiro.** O que o leitor procura vem no início do parágrafo e da seção. Sem palavras de facilitação em procedimentos ("basta", "simplesmente", "facilmente").
9. **Correção gramatical.** Pontuação, concordância, regência, crase e ortografia pós-Acordo seguem a gramática normativa (referência: Cunha & Cintra, *Nova gramática do português contemporâneo*) e o VOLP da ABL. Releia cada frase longa procurando regência quebrada e orações coladas, sintoma típico de edição que juntou duas versões do mesmo trecho.
10. **Links descritivos**, nunca "clique aqui".

### 3.3 Termos técnicos em inglês

O português técnico convive com muitos termos em inglês, e grifar todos seria inviável. Convenção:

- **Sem itálico** para termos técnicos consagrados no meio (pipeline, backfill, schema, trade-off, fallback, plugin).
- **Fonte de código** para identificadores, comandos, caminhos e nomes de classe ou campo.
- **Consistência acima de tradução.** Uma forma por termo em todo o documento, traduzida ou original. Traduza quando há equivalente corrente e sem perda ("amostragem", "escopo"); mantenha o original quando a tradução soaria artificial.
- **Evite calques** que já viraram vício: "endereçar um problema", "suportar" no sentido de "oferecer suporte a", "performar", "assumir que" no lugar de "supor". Exceção: quando o termo é o nome oficial de algo.
- **Nomes de conceito de arquitetura** (Bounded Context, Port, Adapter) seguem a forma e a capitalização fixadas no glossário (3.6).

### 3.4 Vícios de escrita de IA

Usados na leitura de revisão, com as regras de uso:

- **Um sinal isolado não prova nada.** Humanos também usam esses recursos. O que indica texto genérico é o acúmulo de vários sinais no mesmo trecho.
- **Corrigir, não maquiar.** Trocar a palavra por sinônimo não resolve; se a frase não diz nada específico, corte ou substitua por dado concreto.
- **Nunca inventar fato para dar concretude.** Se falta informação, registre como ponto em aberto (regra 1.10).

**Travessão: proibido em prosa.** Use vírgula, dois-pontos, parênteses ou ponto. Exceções: citação literal e conteúdo de bloco de código. O hífen de palavras compostas não é afetado. Esta é uma regra de estilo do projeto, não uma norma da língua (ver 3.7).

| Padrão | Como reconhecer | Correção | Base |
|---|---|---|---|
| Vocabulário inflado | "robusto", "abrangente", "fundamental", "crucial", "panorama", "cenário", "mergulhar", "desvendar", "evidenciar" concentrados no mesmo trecho. A lista em português é hipótese, não fechada. | Trocar pelo que a coisa faz ou mede | Kobak et al. (2025), em inglês |
| Paralelismo forçado | "não apenas X, mas também Y"; "não é X, é Y" negando algo que ninguém afirmou | Afirmar diretamente o que é | Russell et al. (2025); guias de comunidade |
| Tríades automáticas | Sempre três itens ("rápido, seguro e escalável") sem que haja três | Listar só o que existe | Russell et al. (2025) |
| Texto sem risco e uniforme | Registro formal idêntico em todo o documento, sem nenhum dado específico do projeto | Inserir a informação concreta que só o projeto tem | Russell et al. (2025) |
| Abertura genérica | "No mundo atual...", "Cada vez mais...": serve em qualquer projeto sem mudar uma palavra | Começar pelo problema real do leitor | Guias de comunidade |
| Fechamento e resumo redundante | Último parágrafo que repete o primeiro; "Em resumo", "Em conclusão" | Cortar, ou trocar pelo próximo passo | Manual da Presidência (concisão); guias de comunidade |
| Afirmação vaga sem medida | "melhora o desempenho", "garante escalabilidade" | Dar número, condição ou remover | Guias de comunidade |
| Hedging vazio | "pode ajudar em alguns casos" | Dizer em quais casos, ou remover | Guias de comunidade |
| Gerúndio de consequência | "..., resultando em maior eficiência" | Dividir em duas frases com verbo próprio | Guias de comunidade |
| Excesso de formatação | Negrito em todo parágrafo; bullets que fragmentam raciocínio; título que repete a frase seguinte | Prosa para argumento; lista só para itens paralelos | Google e Microsoft (negrito e listas) |
| Emoji e Title Case em títulos | Emoji decorativo; "Como Funciona O Pipeline" | Caixa de frase, sem emoji (exceção: o padrão da Etapa 1 desta skill) | Google e Microsoft (títulos) |
| Voz de chat | "Claro!", "Espero que ajude", "Vamos lá" dentro do documento | Remover | Guias de comunidade |
| Repetição conceitual | O mesmo conceito reexplicado em seções diferentes com palavras diferentes | Uma verdade em um só lugar, com link | Microsoft (um conceito, um termo) |

### 3.5 O que não sinalizar

- Termos técnicos em inglês que seguem 3.3.
- Frase longa clara e correta.
- Vocabulário que o glossário do projeto já fixou.
- Listas e tabelas em conteúdo realmente enumerável ou comparativo.
- Preferência entre sinônimos equivalentes.

### 3.6 Glossário do projeto

Todo projeto com documentação pública tem um glossário, e ele é a referência de terminologia para a seção 3.

- **Formato:** para cada termo, a forma adotada (com capitalização e, se for o caso, a tradução escolhida), uma definição curta e as formas que ficam de fora. Exemplo: "Porta (não usar Port nem interface)".
- **Quando não existe:** na primeira documentação do projeto, a IA propõe o glossário a partir dos termos que já aparecem no material e o desenvolvedor aprova antes de a redação começar. Ela nunca cria termo por conta própria no meio do texto.
- **Termo novo:** entra no glossário no mesmo PR em que aparece no texto (regra 1.9, zero drift).
- **Divergência:** se o texto usa uma forma diferente da do glossário, é achado objetivo em 1.5-B, em qualquer tipo de documento.
- **Local:** decisão do desenvolvedor (por exemplo, uma página do próprio `site_docs/`).

### 3.7 Base de evidência e confiança

Confiança: **alta** = norma institucional ou estudo revisado por pares; **média-alta** = preprint; **média** = guia de comunidade reconhecido; **baixa** = opinião, blog ou hipótese sem fonte lida.

| Base | Confiança | Ressalva |
|---|---|---|
| Manual de Redação da Presidência, 3ª ed. (clareza, concisão, ordem direta) | Alta | Foco em documento oficial. Sua regra de estrangeirismo em itálico não foi adotada (3.3). |
| Google Developer Documentation Style Guide; Microsoft Writing Style Guide pt-br | Alta | Originalmente em inglês; a transferência ao português é razoável, não testada. |
| Diátaxis (tipos de documento) | Alta | Adotado por várias equipes grandes. |
| Kobak et al., Science Advances, 2025 (vocabulário inflado) | Alta | Resumos biomédicos em inglês; não separa uso direto de IA de adoção do vocabulário por humanos. |
| Russell, Karpinska e Iyyer, 2025 (paralelismo, tríades, texto uniforme) | Média-alta | Preprint em inglês, sem garantia para português. |
| Guia "Signs of AI writing" (Wikipedia) e adaptações de terceiros | Média a baixa | Catálogo apoiado em conhecimento prévio e adaptações; mantido por decisão do desenvolvedor. |
| Listas de vocabulário e de calques em português | Baixa | Hipótese. Tratar como lista viva, revisada com o uso. |
| Proibição de travessão | Sem fonte normativa | Escolha de estilo do projeto; o travessão é sinal fraco isolado. |
| Cunha & Cintra; VOLP da ABL | Alta | Indicados pelo desenvolvedor; nenhuma regra cita página ou seção. |
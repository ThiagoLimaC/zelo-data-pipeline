---
Status: Em vigor
Versão: 1.9
Atualizado em: 2026-12-10
---

# Política de referências cruzadas

> **Escopo:** define como um documento de `docs/` cita outro e quem é o dono de cada fato, para que renumerar uma seção ou mudar um valor não deixe uma citação errada em silêncio. Vale para todas as subpastas de `docs/`. A terminologia segue o [glossário](./glossario.md).
>
> **Convenção:** *referência cruzada* é a citação de um documento a outro, seja por link, seja em texto solto. *ID estável* e *dono do fato* estão definidos na seção 1.

## 1. O problema e as três partes da política

Uma citação por número, como `seção 8.3` ou `restrição 4`, não quebra quando o alvo muda de lugar: ela continua apontando, só que para outra coisa. O gate de links ([seção 5.2 das engineering guidelines](./design/engineering-guidelines.md#gates)) confere link e âncora, mas não enxerga citação em texto solto. O gate de citações ([seção 6](#6-medir-o-impacto-de-uma-mudança)) cobre essa lacuna para seção, regra e restrição.

O script `impacto` (seção 6) mostra o tamanho do problema. Antes da correção dos documentos existentes, a seção 8.3 do [contexto de negócio](./intention/business-context.md#calendario-entrega-esperado-sources) tinha 22 linhas que a citam: 1 com link e âncora, 6 com link sem âncora e 15 em texto solto.

A política tem três partes:

- **ID estável:** nome semântico fixado numa âncora, que não depende do número nem do texto do título. É o que se cita (seções 2 e 3).
- **Dono do fato:** o documento que decide um fato (um valor, um prazo, um limite, uma definição). Os outros documentos apontam para ele (seção 4).
- **Revisão por subagente:** a prova, no PR, de que alguém conferiu os dependentes de um documento alterado (seção 5).

O [contexto de negócio](./intention/business-context.md#91-donos-dos-fatos) já tem IDs e tabela de donos. Os demais documentos ganham os seus em correções próprias. Até lá, a citação nova já segue a política, e o ID que falta é substituído pelo link com a âncora do título.

## 2. ID estável

O ID é uma âncora HTML colocada antes do título:

```markdown
<a name="restricao-mes-fechado-reproduzivel"></a>
### Um mês fechado é sempre reproduzível
```

Uma regra ou uma restrição costuma ser item de lista, não título. Nesse caso a âncora abre a linha do item:

```markdown
1. <a name="restricao-mes-fechado-reproduzivel"></a>Um mês fechado é sempre reproduzível.
```

Regras do ID:

- Escreva em minúsculas, sem acento, com hífen, e diga o que o item afirma. Prefixe com o tipo (`regra-`, `restricao-`) para o ID não colidir com o de uma seção.
- Seja único dentro do documento. O ID só vale junto com o arquivo: `arquivo.md#id`.
- O ID não muda quando o item é renumerado, movido ou renomeado. Se o item passa a dizer outra coisa, crie um ID novo e use o `impacto` (seção 6) para achar quem citava o antigo.
- Toda regra e toda restrição tem ID. Seção só ganha ID se for citada com frequência e o título puder mudar.
- A bibliografia (`[n]` no fim de um documento) não tem ID. Ela é citada pelo número e só recebe item novo no fim da lista, sem renumerar nem reordenar. Dar ID a cada item custaria mais do que o risco que cobre.
- Os pontos em aberto de um documento que declara a numeração estável também são citados pelo número, como a bibliografia. É o caso da seção 9 do [security design](./design/security-design/pontos-em-aberto.md#pontos-em-aberto): a citação é um link para o ID da seção, com o texto "ponto N da seção 9", e a seção nunca renumera um ponto.

A âncora personalizada é descrita na [documentação do GitHub](https://docs.github.com/en/get-started/writing-on-github/getting-started-with-writing-and-formatting-on-github/basic-writing-and-formatting-syntax), na seção de âncoras personalizadas. Ela não aparece no sumário do documento.

## 3. Como citar

Toda citação a outro documento é um link com âncora. O texto do link diz o que o alvo afirma, e o destino é o ID. O número da seção não é identificador.

| Em vez de | Escreva |
|---|---|
| `seção 12, restrição 1` (texto solto) | `[um mês fechado é sempre reproduzível](./intention/business-context.md#restricao-mes-fechado-reproduzivel)` |
| `[seção 8.3](./outro-documento.md)` (link sem âncora) | `[calendário de entrega esperado](./intention/business-context.md#calendario-entrega-esperado-sources)` |
| `regra 17` (texto solto) | `[regra de log sem dado pessoal](./design/engineering-guidelines.md#regra-log-sem-dado-pessoal)` |

Quando a leitura precisa do valor, ele vem ao lado do link, e o dono continua sendo o documento do link: "o teto base de ~R$ 301 mil por mês ([orçamento](./intention/business-context.md#orcamento-teto-plataforma))". Quando não precisa, fica só o link.

Um link com âncora quebrado reprova o gate de links. Uma citação solta de seção, regra ou restrição reprova o gate de citações ([seção 6](#6-medir-o-impacto-de-uma-mudança)). Outras formas de texto solto, como um item da bibliografia ou um ponto em aberto, não reprovam nada, e a política as proíbe do mesmo modo.

**Citação externa.** A norma de terceiros vive em [`normas.md`](./normas.md), o dono do fato. Cite-a pelo nome e pelo dispositivo, com link para esse documento, como em "art. 68 da Res. CMN 4.966" apontando para a [tabela da resolução](./normas.md#resolução-4966-do-conselho-monetário-nacional-res-cmn-4966). O gate de citações não detecta "art.", então esse texto passa sem tratamento. Não escreva "seção N" de norma ou estudo de terceiros: o gate a lê como citação a outro documento e reprova. Reescreva-a como link para `normas.md` ou cite o dispositivo sem "seção N".

## 4. Dono do fato

Todo fato tem um documento dono, e só ele escreve o fato por inteiro. Os outros documentos apontam para o dono (seção 3). A cópia só é permitida quando a tabela de donos a lista. A regra segue a ideia de aceitar alguma repetição, mas com limite explícito: o [Write the Docs](https://www.writethedocs.org/guide/writing/docs-principles/) defende que parte da lógica aparece de novo na documentação, e o [arc42](https://docs.arc42.org/section-8/) recomenda registrar um conceito num lugar central e ligar os demais a ele.

A tabela de donos mora no documento que decide o fato, ao lado de quem decide. Ela tem este formato:

| Fato | Dono | Cópias permitidas |
|---|---|---|
| `<o fato, em uma frase>` | `<link com âncora para o ID ou a seção que o decide>` | `<documentos que podem repetir o valor, ou "nenhuma">` |

Duas exceções valem sem entrar na tabela:

- **Glossário:** repete a definição por natureza, porque é a referência de terminologia.
- **Snapshot histórico de ADR:** uma ADR registra o valor da data da decisão. Esse valor não é atualizado, e o texto da ADR diz que é o valor daquela data.

Mudar um fato é mudar o dono. Antes de mudar, rode o `impacto` (seção 6) para listar as cópias, e atualize todas no mesmo PR.

## 5. Revisão por subagente

A [seção 3.1 das engineering guidelines](./design/engineering-guidelines.md#revisao-tres-camadas) lista sete casos em que a revisão por subagente é obrigatória. O sexto é a **mudança em documento com referência cruzada**, isto é, que cita ou é citado por outro documento, e esta política detalha como provar a revisão desse caso.

Instrução em texto é contexto, não imposição ([imposição determinística](./design/engineering-guidelines.md#imposicao-deterministica)). Como não há agente na CI, a prova vai no PR: o resultado do subagente, ou a frase "sem achados", é colado na seção de evidência do template do PR. O desenvolvedor lê esse resultado na leitura do diff, a terceira camada das [três camadas de revisão](./design/engineering-guidelines.md#revisao-tres-camadas).

O subagente roda em contexto novo, que não viu a escrita, e reporta sem editar nem aprovar. A revisão é cega: ele não recebe a conversa da escrita, só a issue e, se existir, a pasta de handoff `issue-<N>-<slug>/` (as decisões e os casos de borda do PR). O pedido padrão limita o que ele procura, porque um revisor mandado achar lacunas quase sempre encontra alguma. Preencha `<N>`, `<owner>/<repo>`, `<branch>` e `<base>` (`main`, ou a branch da issue bloqueadora numa pilha):

```text
Revise às cegas o PR da issue #<N>, repositório <owner>/<repo>, branch <branch>, base <base>. Você não viu a escrita e não deve supor intenção além do que as fontes abaixo dizem.

FONTES, nesta ordem de autoridade
1. O corpo da issue (gh api repos/<owner>/<repo>/issues/<N>): escopo e critérios de aceitação.
2. A pasta issue-<N>-<slug>/ na raiz, se existir (01-intencao.md e 02-design.md): decisões, "Mudanças em relação ao escopo da issue", "Documentos afetados", "Casos de borda" e "Critério → decisão".
3. Esta política e a seção 3.1 de docs/design/engineering-guidelines.md.

REGRAS
Não edite arquivo. Use git só para leitura (diff, show, log, archive). Não rode add, commit, push, checkout, switch, rebase, merge, reset nem stash. Não use rede, exceto a leitura da issue. Para rodar a branch, extraia-a: mkdir -p "$TMPDIR/pr" && git archive <branch> | tar -x -C "$TMPDIR/pr". Para o código da base: git show <base>:<caminho>.

PASSOS
1. Escopo. Compare git diff --stat <base>...<branch> com "Documentos afetados" do design. Arquivo no diff fora da lista, ou da lista fora do diff, é achado.
2. Critérios. Para cada critério da issue, aponte a evidência no diff. Critério sem evidência é achado.
3. Decisões. Para cada decisão do design, confirme que o diff a cumpre. Contradição é achado. Não reabra a decisão: se ela lhe parecer errada, reporte à parte como "decisão questionável", sem contá-la como defeito do PR.
4. Referências cruzadas. Para cada arquivo, ID ou seção que o diff altera, rode python3 .github/checks/tools/impacto.py <alvo> [seção] e confira os dependentes que o diff não tocou. Âncora ou número renomeado, movido ou removido sem atualizar os dependentes é achado.
4b. Texto ao lado do link. Para cada link cujo alvo o diff mudou, ou cujo alvo teve o conteúdo alterado, leia a frase inteira em que o link aparece e confira se o que ela afirma (valor, unidade, nome do motor, prazo) bate com o que a âncora de destino diz. Texto que ficou com o fato antigo é achado, mesmo que o link seja válido. Se o design da issue marcar o texto como de outra issue, não conte como defeito: liste à parte como "incoerência temporária", com arquivo:linha e a issue dona, para a revisão dessa issue conferir.
5. Gates locais. Descubra pelas guidelines (seções 5.2 e 5.3) os gates que rodam local (testes, links, formato de commit) e rode-os na extração. Falha é achado. Gate que o PR deveria cobrir e não cobre também.
6. Regressão (se o PR muda código ou script). Rode a versão da base e a da branch com os mesmos argumentos, sobre os mesmos documentos, e compare a saída. Diferença que o design não explica é achado.
7. Contagem independente. Onde o design cita números medidos (menções, arquivos, linhas, dependentes), recompute com grep ou com a ferramenta da base, sem usar a ferramenta alterada pelo PR. Divergência é achado.
8. Fatos. Valor, prazo, sigla, ID ou lista novo ou alterado confere com o documento dono (tabela de donos, se existir). Procure também segredo no diff e dado pessoal em log ou exemplo. Se o diff traz função que recebe, devolve ou loga campo pessoal, confira que ela tem teste com canário ([política](./design/engineering-guidelines.md#politica-cobertura-canario)).

COMO REPORTAR
Só achados que afetam critério de aceitação, contrato, requisito ou restrição declarada. Cada um com arquivo:linha, trecho, motivo e como reproduzir. Nada de preferência de estilo, nome ou refatoração. Não aprove. Se não houver achado, responda exatamente "sem achados".
```

Os passos 1 a 8 também servem de lista para a autorrevisão do desenvolvedor.

O caminho do subagente, do diff até o PR, é este:

```mermaid
flowchart TD
    A["Diff altera documento<br/>com referência cruzada"] --> B["Subagente em contexto novo<br/>recebe o pedido padrão"]
    B --> C["Para cada arquivo, ID ou seção alterado:<br/>python3 .github/checks/tools/impacto.py"]
    C --> D["Confere os dependentes<br/>que o diff não tocou"]
    D --> E{"Afeta requisito, contrato<br/>ou restrição declarada?"}
    E -- "Sim" --> F["Reporta arquivo, trecho e motivo"]
    E -- "Não, ou só estilo" --> G["Responde: sem achados"]
    F --> H["Desenvolvedor cola o resultado<br/>na seção de evidência do PR"]
    G --> H
    H --> I["Desenvolvedor lê o diff<br/>e decide o merge"]
```

*Figura 1. Fluxo da revisão por subagente. O subagente só reporta; quem cola o resultado no PR, lê o diff e decide o merge é o desenvolvedor.*

## 6. Medir o impacto de uma mudança

O script `.github/checks/tools/impacto.py` lista quem depende de um alvo. Ele é consultivo e local: não bloqueia nada e não roda na CI.

```bash
python3 .github/checks/tools/impacto.py <arquivo.md|arquivo.md#id|ID> [seção]
```

O alvo pode ser:

- um arquivo (`docs/glossario.md`);
- uma seção de um arquivo (`docs/design/security-design/classificacao-e-mascaramento.md 3.2`);
- uma âncora (`docs/design/security-design/retencao-e-exclusao.md#prazos-por-classe-de-dado`);
- uma notação do projeto, como `K8` ou `US3`, que não é um ID estável.

Além de "seção N", o script reconhece duas citações por número, que um link não cobre:

- **Restrição:** `restrição N`, `restrições N, M e K` e `restrição de negócio #N` apontam para o item N da [lista de restrições do contexto de negócio](./intention/business-context.md#restricoes-negocio-inegociaveis), pela posição do item. O alvo pode ser o arquivo inteiro, a seção (argumento `12`) ou a âncora do item (`business-context.md#restricao-...`). Um item sem `<a name>` só aparece no alvo da seção ou do arquivo.
- **Regra:** `regra N` e `regras N e M` apontam para a regra de número N impresso nas [regras gerais](./design/engineering-guidelines.md#21-regras-gerais) e nos [princípios de ETL](./design/engineering-guidelines.md#22-princípios-de-etl) das engineering guidelines. O alvo pode ser o arquivo inteiro ou a seção (argumento `2.1` ou `2.2`). Os itens numerados da seção de limite de rejeitados não contam como regra. A comparação ignora maiúscula, então `Regra 17` casa.

Uma citação por número só deixa de gerar `texto-solto` quando um link da mesma linha a cobre: o texto do link traz a citação, ou o link leva à seção em que o item mora (sem fragmento ou com a âncora dela). Um link para outra seção do mesmo documento não cobre a citação, que continua listada ao lado do link.

A busca textual ignora o código inline (entre crases), como já ignora o bloco cercado, para que um exemplo como o da seção 3 não conte como citação. Os links da mesma linha continuam sendo lidos.

A saída tem uma linha por dependente, com número, `arquivo:linha`, tipo e trecho. Os tipos são `link-com-ancora`, `link-sem-ancora` e `texto-solto`, e a contagem de cada um sai ao final. Uma citação com vários números (`restrições 1, 4 e 5`) gera uma linha por número. O script termina com código 2 quando o alvo não existe.

O `texto-solto` marcado como "alvo implícito" é uma citação por número ("seção N", "restrição N" ou "regra N") sem o nome do documento, que o script atribui ao alvo. A marca não aparece quando a linha nomeia o documento (basta "guidelines" para as engineering guidelines e "contexto" para o contexto de negócio), nem dentro do próprio alvo; para `regra N`, nem dentro do `CLAUDE.md`.

Use o `impacto` em três momentos: antes de renomear, mover ou mudar um alvo citado; na autorrevisão do desenvolvedor; e no pedido ao subagente (seção 5).

### O gate de citações

O script `.github/checks/gate_citacoes.py` é o gate que bloqueia o merge. Ele roda no job `citacoes` do workflow `ci`, em paralelo ao gate de links, só com a biblioteca padrão e sem rede nem token. Reaproveita a detecção do `impacto`, então reconhece as mesmas citações.

```bash
python3 .github/checks/gate_citacoes.py
```

Ele lê `docs/**/*.md` e os `.md` da raiz, a lista do gate de links sem `plan/` (a pasta `plan/` cita `docs/` por link com âncora, e `docs/` não cita `plan/`). O `impacto` tem a mesma lista e por isso não lista dependente que more em `plan/`: quem muda um alvo citado no plano confere com `grep -rn <alvo> plan/`, e ignora código inline e bloco cercado. Reprova:

- `regra N` e `restrição N` (e `restrição de negócio #N`) sem um link com âncora, na mesma linha, para o documento em que o item mora;
- `seção N` sem link, quando o próprio documento não tem a seção N;
- `seção N` com link sem âncora para um documento que tem a seção N;
- qualquer citação escrita no texto de um link sem âncora, mesmo que outro link da linha tenha âncora.

Passa uma `seção N` sem link quando o próprio documento tem a seção N. Uma lista como `restrições 1, 4 e 5` gera uma falha por número. A saída tem uma linha `arquivo:linha: trecho` por falha e termina com código 1; sem falha, o código é 0. Para corrigir, cite por link com âncora (seção 3).

O gate difere do `impacto` em três pontos: bloqueia em vez de aconselhar, varre toda citação em vez de listar os dependentes de um alvo, e roda na CI. Ele não substitui o `impacto`, que continua sendo a ferramenta para medir uma mudança, nem a revisão por subagente (seção 5). Duas lacunas ficam com o subagente: a citação por número ao próprio documento, que o gate aceita quando a seção existe (seção 7), e as formas que ele não detecta.

Os testes do script rodam sem rede e leem as fixtures de `tests/checks/fixtures`. Rode-os antes de mudar o `.github/checks/tools/impacto.py`:

```bash
uv run pytest tests/checks
```

<a name="gatilho-de-divisao"></a>
## 7. Gatilho de divisão

Todo documento de `docs/` precisa caber numa leitura. Um documento se divide em dois quando uma destas condições se cumpre:

- o arquivo passa de 60 KB;
- um PR toca mais de um terço do arquivo.

A divisão é por tema, em pasta com um `README.md` de índice, como o [LLD](./design/lld/README.md), o [infrastructure design](./design/infrastructure-design/README.md) e o [security design](./design/security-design/README.md). Ao dividir, cada ID estável continua apontando para o tema que o contém, e os documentos que citam o antigo são atualizados no mesmo PR, com o `impacto` (seção 6). O critério vale por revisão: nenhuma verificação automática mede o tamanho do arquivo.

## 8. Pontos em aberto

| Ponto | Dono | Gatilho |
| --- | --- | --- |
| **Item, ponto e Figura por número:** o gate de citações não os barra, porque a bibliografia e os pontos em aberto são citados pelo número (seção 2) e a Figura cita a legenda na mesma página. Revisar quando ganharem ID estável. | desenvolvedor | ganharem ID estável |
| **Isenção de citação externa por arquivo:** a regra de citação externa (seção 3) não tem exceção. Adotar uma isenção por arquivo só se aparecer um caso real que o link para `normas.md` não resolva. | desenvolvedor | aparecer um caso real que o link para `normas.md` não resolva |
| **Citação do próprio documento por número:** o gate aceita "seção N" sem link quando o documento tem a seção N, por exemplo uma citação de seção do contexto de negócio no [security design](./design/security-design/README.md) que coincide com uma seção do próprio security design. Reavaliar quando as seções tiverem ID. | desenvolvedor | as seções terem ID |
| **Escopo de arquivos do gate de citações:** `docs/**/*.md` e `.md` da raiz. Só cresce se surgir `.md` fora desses lugares. | desenvolvedor | surgir `.md` fora desses lugares |

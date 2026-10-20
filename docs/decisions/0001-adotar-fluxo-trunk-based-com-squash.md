# 0001. Adotar fluxo trunk-based com squash em `main`

## Status

Em vigor

## Contexto e problema

As primeiras issues do projeto usaram uma branch de integração de longa duração: a branch de issue ia para `dev` por squash merge, e `dev` ia para `main` por merge commit. Qual estratégia de branch e merge o projeto adota, considerando um desenvolvedor, inteligência artificial (IA) agêntica e a necessidade de rastrear cada mudança até uma issue?

O plano era trocar esse fluxo, depois da milestone de documentação, pelo padrão inverso: merge commit para `dev` e squash para `main`. É o padrão que o autor usou em outro projeto, onde gerou conflitos recorrentes. O motivo é que o squash cria em `main` um commit novo, sem parentesco reconhecido pelo Git com os commits que já existiam em `dev`. Uma reprodução em repositório descartável desse padrão (merge commit em `dev` e squash em `main`) confirmou o efeito: depois de promover uma issue por squash, o segundo squash de `dev` para `main` conflitou quando a issue seguinte alterou linhas já promovidas. Sincronizar `main` de volta em `dev` após cada promoção elimina o conflito, mas exige `dev` sem histórico linear e mantém os dois históricos.

O fluxo inicial (squash em `dev`, merge commit em `main`) não tem esse conflito, mas mantém uma branch intermediária, dois pull requests (PR) por issue e nenhum consumidor que precise de um estado intermediário separado de `main`.

## Forças da decisão

- Cada mudança precisa ser rastreável até uma issue, e o `git blame` deve levar ao PR que a introduziu.
- Reverter uma issue deve ser uma operação única.
- O projeto tem um desenvolvedor e IA agêntica, sem necessidade de manter várias versões em produção ao mesmo tempo.
- Ambiente (desenvolvimento, homologação, produção) é configuração de deploy, não branch.
- Os gates de integração contínua (CI) precisam ser a proteção contra defeito antes de `main`.

## Opções consideradas

- **Opção 1: `dev` e `main`, com squash em `dev` e merge commit em `main`.** É o fluxo das primeiras issues. Mantém uma branch intermediária, ao custo de dois PRs por issue e de dois históricos.
- **Opção 2: `dev` com merge commit e `main` com squash, com merge de `main` em `dev` após cada promoção.** É o padrão do outro projeto e o plano para depois da milestone de documentação. Preserva o histórico detalhado em `dev` e um commit por bloco em `main`. Exige `dev` sem regra de histórico linear, um commit de sincronização por promoção e mantém os dois históricos.
- **Opção 3: trunk-based.** Branch curta de issue criada de `main`, PR direto para `main` com squash merge, `main` protegida e sempre estável.

## Decisão

Opção escolhida: "Opção 3, trunk-based", porque elimina o segundo histórico, que é a causa do conflito, e entrega um commit por issue em `main` com `Closes #N` funcionando.

As regras operacionais estão em [`engineering-guidelines.md`, seção 6](../design/engineering-guidelines.md#6-gitflow). Em resumo:

1. Não existe branch de integração de longa duração. Ambiente é configuração de deploy.
2. `main` é a branch estável e protegida. Toda mudança nasce de uma branch curta criada de `main`, exceto numa pilha, em que nasce da branch da issue bloqueadora.
3. Cada branch corresponde a uma issue pequena e focada. Issue grande é quebrada antes de abrir a branch.
4. O PR vai direto para `main` com squash merge: um commit por issue, com a mensagem igual ao título do PR em padrão semântico. O repositório usa o título do PR como mensagem padrão do squash, já que o padrão do GitHub para um PR de um só commit seria a mensagem desse commit.
5. `main` tem proteção de branch: PR obrigatório, checks de CI obrigatórios com a branch atualizada com `main` antes do merge, sem push direto, sem force push e sem bypass para o administrador. É isso que mantém `main` estável: o merge só acontece com a CI verde sobre o código que de fato vai para `main`.
6. Reverter uma issue é um `git revert` do commit de squash correspondente, entregue por PR com o tipo `revert` (`revert: <título original>`), com CI e squash e sem push direto. O revert tem issue própria. Com `main` quebrada, o PR pode abrir antes da issue, que é aberta logo depois e referenciada ([engineering guidelines, seção 6.1](../design/engineering-guidelines.md#modelo-trunk-based)).
7. Uma tag de versão (`vX.Y`) marca em `main` o fim de um bloco de issues relacionadas, no lugar de uma branch de release.
8. Hotfix segue o mesmo mecanismo: branch curta a partir de `main`, PR e squash.

## Consequências

### Positivas

- Um único histórico: some o conflito entre o squash e os commits que ficaram em `dev`.
- Um commit por issue em `main`, com o número do PR na mensagem, e o `git blame` leva ao PR.
- Reverter uma issue é um comando.
- Acaba o PR duplicado (issue para `dev`, depois `dev` para `main`).
- `Closes #N` fecha a issue no merge, porque o alvo é a branch padrão.

### Negativas

- Deixa de existir a branch intermediária que servia de rede de segurança. Um defeito que passe pelos gates chega a `main`, e a correção é reverter o commit.
- O commit por issue só é fácil de reverter se a issue for pequena, o que passa a ser pré-condição.
- Os commits intermediários da branch ficam no PR, não em `main`. O histórico fino depende de o PR permanecer acessível.
- Um PR empilhado sobre outro precisa de `git rebase --onto` depois do squash da base (exemplo na [seção 6 das engineering guidelines](../design/engineering-guidelines.md#6-gitflow)). Nele, `Closes #N` só vale depois do retarget da base para `main`.

## Mais informações

A branch `dev` do fluxo anterior foi apagada, e no repositório só existe `main`, além das branches de issue. Os commits de squash que já estão em `main`, vindos do fluxo anterior, permanecem como estão, sem tag de arquivamento.

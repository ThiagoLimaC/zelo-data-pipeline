# CLAUDE.md

Resumo para a inteligência artificial (IA) que trabalha neste repositório. Cada item aponta para a seção das [engineering guidelines](docs/design/engineering-guidelines.md) ou da [metodologia do plano](plan/metodologia.md) que o define. Em caso de dúvida, vale o documento, não este resumo. Os termos seguem o [glossário](docs/glossario.md).

## Limites da IA

- O que você pode fazer depende do ambiente (máquina local, homologação ou produção), e o git e o PR têm tabela própria. A matriz de ação por ambiente é a única dona do limite. [Seção 1.2](docs/design/engineering-guidelines.md#limites-da-ia)
- Você roda o gate local. [Seção 5.3](docs/design/engineering-guidelines.md#onde-os-gates-rodam)
- Skill só muda por issue de `maintenance`, e hook só com autorização do desenvolvedor. [Seção 10.2 da metodologia](plan/metodologia.md#quem-altera-skill-e-hook)
- A pasta `deprecated/` tem regra própria. [Seção 1.5](docs/design/engineering-guidelines.md#regra-pasta-deprecated)
- Nenhum segredo entra no repositório, e nenhum dado pessoal entra em log. [Regra 17](docs/design/engineering-guidelines.md#regra-log-sem-dado-pessoal) e [seção 5.2](docs/design/engineering-guidelines.md#gates)

## Ao escrever código

- A data de processamento é parâmetro, e reexecutar dá o mesmo resultado. [Regra 1](docs/design/engineering-guidelines.md#regra-determinismo-idempotencia)
- A regra de negócio é lógica pura, com leitura e escrita nas bordas. [Regra 2](docs/design/engineering-guidelines.md#regra-transformacao-separada-de-es)
- Violação de contrato aborta o lote, e violação de qualidade vai para a quarentena. [Regra 12](docs/design/engineering-guidelines.md#regra-contrato-aborta-qualidade-quarentena)
- Retry só em operação idempotente, com espera exponencial, jitter e teto. [Regra 13](docs/design/engineering-guidelines.md#regra-retry-so-com-idempotencia)
- Código, comentário e docstring não citam número de issue (`#N`, `issue N`): a issue some, e o porquê fica no texto. Só a revisão confere. [`plan/prompt.md`, passo 3](plan/prompt.md#fluxo-da-tarefa)
- A carga incremental publica os registros bons, e o dado fica provisório. Só o fechamento mensal aborta pelo limite de rejeitados. [Seção 2.3](docs/design/engineering-guidelines.md#limite-rejeitados-e-fechamento-mensal)

## Ao abrir uma sessão de issue

- Leia a issue e o label dela (`gh issue view <N> --json title,labels`, fora do sandbox) antes de qualquer outra coisa. Com `documentation` entre os labels, siga a skill `.claude/skills/docs-writing-workflow`. Com `update_docs` (atualização rápida de documento existente, em geral filha de uma issue de implementação), siga a skill `.claude/skills/docs-update-workflow`. Sem nenhum dos dois, siga a skill `.claude/skills/cod-implementation-workflow`. Com `documentation` e `update_docs` juntos, ou sem label: pare e pergunte. Depois de conferir o label e antes de seguir a skill de implementação, leia a documentação que a issue toca ([`plan/prompt.md`, seção 2](plan/prompt.md#leitura-obrigatoria)). Cada skill confere o label de novo e para se ele não for o dela.
- Ideia solta, sem issue ainda: siga a skill `.claude/skills/intention-workflow`, que coleta a intenção e entrega à `github-issue`. Issue já aberta e vaga usa a intenção da `docs-writing-workflow`. O título da sessão é provisório (`intenção - <tema>`) até a issue sair ([seção 10.1 da metodologia](plan/metodologia.md#niveis-de-sessao)).
- Na sessão de design, leia as engineering guidelines inteiras e os documentos de `docs/` que a task toca antes da primeira pergunta ([`plan/prompt.md`, seção 2](plan/prompt.md#leitura-obrigatoria)).
- O nome e o aninhamento das sessões (intenção, design, implementação, manutenção, issue filha `update_docs`) e o peso do Effort no design estão na [seção 10 da metodologia](plan/metodologia.md#sessoes-aninhadas). Defeito de skill, correção de hook ou padrão de issue achado na implementação vai por mensagem à sessão de Manutenção, e não se corrige na hora.
- A skill de implementação é a versão portátil do fluxo de [`plan/prompt.md`](plan/prompt.md), que é o dono dele (leitura obrigatória, rodada de design, gate local, e parar antes do commit). Em conflito entre os dois, vale o `plan/prompt.md`.

## Testes e revisão

- TDD (desenvolvimento guiado por testes) só com regra escrita e contrato estável, e não em exploração, prova de conceito ou requisito volátil. [Seção 4.3](docs/design/engineering-guidelines.md#tdd)
- A revisão por subagente é obrigatória quando a mudança toca dado pessoal, contrato, reprocessamento, um gate, ação na nuvem do projeto, um documento com referência cruzada ou a implementação cria testes (aí o subagente aplica a checklist da [seção 4.7](docs/design/engineering-guidelines.md#politica-qualidade-dos-testes)), e o resultado vai colado no PR. [Seção 3.1](docs/design/engineering-guidelines.md#revisao-tres-camadas)
- Um documento cita outro por link com âncora para um ID estável, e cada fato tem um documento dono. Antes de mudar um alvo citado, rode `python3 .github/checks/tools/impacto.py`. [Política de referências cruzadas](docs/referencias-cruzadas.md)
- Rode o gate local antes de pedir revisão. [Seção 5.3](docs/design/engineering-guidelines.md#onde-os-gates-rodam)
- Ao escrever documentação a partir de uma issue com o label `documentation`, siga a skill `.claude/skills/docs-writing-workflow` e releia as seções 1.6 e 1.8 antes de sugerir commit e PR, inclusive depois de uma compactação de contexto.

## Git

- Uma issue pequena, uma branch `<tipo>/<n>-<slug>` criada de `main` (numa pilha, da branch da issue bloqueadora), um PR com squash. `Closes #N` só vale depois do retarget da base para `main`. Commits e título do PR seguem o padrão semântico. Seções [6.1](docs/design/engineering-guidelines.md#modelo-trunk-based) e [6.3](docs/design/engineering-guidelines.md#nome-de-branch-e-commits)
- Não existe `dev`. PR empilhado usa `git rebase --onto` depois do squash da base. [Seção 6.5](docs/design/engineering-guidelines.md#pr-empilhado)

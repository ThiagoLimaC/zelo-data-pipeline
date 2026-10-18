# CLAUDE.md

Resumo para a inteligência artificial (IA) que trabalha neste repositório. Cada item aponta para a seção das [engineering guidelines](docs/design/engineering-guidelines.md) que o define. Em caso de dúvida, vale o documento, não este resumo. Os termos seguem o [glossário](docs/glossario.md).

## Limites da IA

- Você não faz commit nem push, e não abre nem mergeia pull request (PR). Você roda o gate local. [Seção 1.2](docs/design/engineering-guidelines.md#1-escopo-e-uso-pela-ia)
- Você não age sobre dado real: não executa em source ou destino real e não apaga dado nem partição. [Seção 1.2](docs/design/engineering-guidelines.md#1-escopo-e-uso-pela-ia)
- Nenhum segredo entra no repositório, e nenhum dado pessoal entra em log. [Regra 17](docs/design/engineering-guidelines.md#2-coding-standards) e [seção 5.2](docs/design/engineering-guidelines.md#5-cicd)

## Ao escrever código

- A data de processamento é parâmetro, e reexecutar dá o mesmo resultado. [Regra 1](docs/design/engineering-guidelines.md#2-coding-standards)
- A regra de negócio é lógica pura, com leitura e escrita nas bordas. [Regra 2](docs/design/engineering-guidelines.md#2-coding-standards)
- Violação de contrato aborta o lote, e violação de qualidade vai para a quarentena. [Regra 12](docs/design/engineering-guidelines.md#2-coding-standards)
- Retry só em operação idempotente, com espera exponencial, jitter e teto. [Regra 13](docs/design/engineering-guidelines.md#2-coding-standards)
- A carga incremental publica os registros bons, e o dado fica provisório. Só o fechamento mensal aborta pelo limite de rejeitados. [Seção 2.3](docs/design/engineering-guidelines.md#23-limite-de-rejeitados-e-fechamento-mensal)

## Testes e revisão

- TDD (desenvolvimento guiado por testes) só com regra escrita e contrato estável, e não em exploração, prova de conceito ou requisito volátil. [Seção 4.3](docs/design/engineering-guidelines.md#4-testing)
- A revisão por subagente é obrigatória quando a mudança toca dado pessoal, contrato, reprocessamento, um gate, dado real ou um documento com referência cruzada, e o resultado vai colado no PR. [Seção 3.1](docs/design/engineering-guidelines.md#3-code-review)
- Um documento cita outro por link com âncora para um ID estável, e cada fato tem um documento dono. Antes de mudar um alvo citado, rode `python3 scripts/impacto.py`. [Política de referências cruzadas](docs/referencias-cruzadas.md)
- Rode o gate local antes de pedir revisão. [Seção 5.3](docs/design/engineering-guidelines.md#5-cicd)

## Git

- Uma issue pequena, uma branch `<tipo>/<n>-<slug>` criada de `main` (numa pilha, da branch da issue bloqueadora), um PR com squash. `Closes #N` só vale depois do retarget da base para `main`. Commits e título do PR seguem o padrão semântico. [Seções 6.1 e 6.3](docs/design/engineering-guidelines.md#6-gitflow)
- Não existe `dev`. PR empilhado usa `git rebase --onto` depois do squash da base. [Seção 6.5](docs/design/engineering-guidelines.md#6-gitflow)

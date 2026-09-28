# Documentação — zelo-data-pipeline

Organização da pasta `docs/` e onde cada tipo de documento vive.

## Estrutura

| Pasta | O que vive aqui |
|---|---|
| [`intention/`](./intention/) | Documentos de intenção e contexto de negócio — a fonte de verdade do "porquê" do projeto |
| `design/` | Documentos de design técnico (arquitetura, modelagem)  |
| `plan/` | Documentos de planejamento e roadmap  |
| [`decisions/`](./decisions/) | ADRs (Architecture Decision Records) — decisões de arquitetura registradas com status, contexto, alternativas e consequências. Pool único, numeração sequencial, independente de a decisão ser sobre intenção, design ou plano |

## Documentos existentes

- [`intention/contexto-de-negocio.md`](./intention/contexto-de-negocio.md) — contexto de negócio (v1.0): a dor, os indicadores, os stakeholders e as restrições que a arquitetura do pipeline vai precisar atender. Não decide arquitetura nem ferramentas.
- [`intention/prd.md`](./intention/prd.md) — PRD do pipeline v1 (v1.0): requisitos em alto nível do produto — funcionais (capacidades de negócio), não-funcionais e restrições — para público de negócio. Encaminha para a arquitetura sem decidi-la.
- [`intention/user-stories.md`](./intention/user-stories.md) — user stories do pipeline v1 (v1.0): as 11 histórias do v1 e as 3 do backlog, no formato Connextra, com critério de aceite e frescor tolerável por história, e indicador (K) quando aplicável. Fonte única de verdade dessa granularidade.

## Fluxo de branches

Toda mudança nasce de uma branch de issue, vai por Pull Request para `dev`, e de `dev` para `main` quando estável. As regras completas de proteção de branch e o gitflow detalhado ficam para um guideline de engenharia próprio, ainda não escrito.

**Estratégia de merge:**

- Issue → `dev`: **squash merge** — um commit por PR; o título da PR (em padrão semântico) é a mensagem de commit definitiva.
- `dev` → `main`: **merge commit** (`--no-ff`) — preserva um ponto de integração identificável para cada release.
- Cada merge para `main` recebe uma **tag de versão** (`vX.Y`), no lugar de uma branch `release/` dedicada.

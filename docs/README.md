# Documentação do zelo-data-pipeline

Organização da pasta `docs/` e onde cada tipo de documento vive.

## Estrutura

| Pasta | O que vive aqui |
|---|---|
| [`intention/`](./intention/) | Documentos de intenção e contexto de negócio, a fonte de verdade do "porquê" do projeto |
| `design/` | Documentos de design técnico (arquitetura, modelagem)  |
| `plan/` | Documentos de planejamento e roadmap  |
| [`decisions/`](./decisions/) | ADRs (Architecture Decision Records): decisões de arquitetura registradas com status, contexto, alternativas e consequências. Pool único, numeração sequencial, independentemente de a decisão ser sobre intenção, design ou plano |

## Documentos existentes

- [`intention/contexto-de-negocio.md`](./intention/contexto-de-negocio.md): contexto de negócio (v1.0), com a dor, os indicadores, os stakeholders e as restrições que a arquitetura do pipeline vai precisar atender. Não decide arquitetura nem ferramentas.
- [`intention/prd.md`](./intention/prd.md): PRD (Product Requirements Document) do pipeline v1 (v1.0), com requisitos em alto nível do produto, que incluem os funcionais (capacidades de negócio), os não-funcionais e as restrições, para público de negócio. Encaminha para a arquitetura sem decidi-la.
- [`intention/user-stories.md`](./intention/user-stories.md): user stories do pipeline v1 (v1.0), com as 11 user stories do v1 e as 3 do backlog, no formato Connextra, com critério de aceite e frescor tolerável por user story e indicador (K) quando aplicável. Fonte única de verdade dessa granularidade.
- [`glossario.md`](./glossario.md): forma adotada para cada termo dos documentos, com as siglas de mercado e as notações do projeto (K, US, P, CAP, B, A), a definição curta e as formas que ficam de fora.

## Fluxo de branches

Toda mudança nasce de uma branch de issue, vai por Pull Request para `dev`, e de `dev` para `main` quando estável. As regras completas de proteção de branch e o gitflow detalhado ficam para um guideline de engenharia próprio, ainda não escrito.

**Estratégia de merge:**

- Issue → `dev`: **squash merge**: um commit por PR; o título da PR (em padrão semântico) é a mensagem de commit definitiva.
- `dev` → `main`: **merge commit** (`--no-ff`): preserva um ponto de integração identificável para cada release.
- Cada merge para `main` recebe uma **tag de versão** (`vX.Y`), no lugar de uma branch `release/` dedicada.

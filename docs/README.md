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

## Fluxo de branches

Toda mudança nasce de uma branch de issue, vai por Pull Request para `dev`, e de `dev` para `main` quando estável. As regras completas de proteção de branch e o gitflow detalhado ficam para um guideline de engenharia próprio, ainda não escrito.

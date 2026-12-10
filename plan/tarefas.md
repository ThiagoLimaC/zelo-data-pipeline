---
Status: Em vigor
Versão: 1.0
Atualizado em: 2026-12-09
---

# Tarefas: detalhe de cada tarefa

> **Escopo:** guarda o detalhe de cada tarefa do plano (escopo, pronto e rastro), em uma seção por tópico, isto é, por etapa. A ficha da etapa e a tabela resumida das tarefas estão em [`topics.md`](./topics.md). O método está na [metodologia](./metodologia.md), e os termos seguem o [glossário](../docs/glossario.md). Ainda não tem tarefa: a seção da etapa 1 nasce junto com a ficha dela, quando a etapa 0 fecha.

## Regras do arquivo

- **Tarefa e épico são o mesmo conceito.** Cada tarefa é um épico no GitHub, e o `T<n>` é o nome dela no plano. O trabalho se divide em issues filhas pequenas, cada uma com um PR, e o registro delas fica no diário do épico, em [`registry-plan/`](./registry-plan/TEMPLATE.md).
- **Uma seção por tópico.** Cada etapa tem uma seção `## Etapa <N>`, e dentro dela uma subseção por tarefa.
- **Sem estado.** Este arquivo não marca tarefa como feita. O estado vive numa linha "Estado" no topo do diário do épico.
- **Editável, com registro.** A tarefa muda no lugar, e cada mudança vira uma linha datada em "Desvios" do diário. Mudar o "Pronto" da tarefa para o trabalho e abre uma sessão curta de design ([disjuntor](./metodologia.md#tarefa-errada)).
- **Pronto técnico.** O "Pronto" da tarefa se verifica por comando, teste ou gate. O consumível é da etapa e fica na ficha, em `topics.md`.
- **Rastro com link.** A linha "Rastro:" cita `docs/` por link com âncora ([citação e rastro](./metodologia.md#citacao-e-rastro)). Ao mudar um alvo de `docs/`, rode `grep -rn <alvo> plan/` para achar o Rastro afetado.

## Molde de uma tarefa

Copie o bloco abaixo dentro da seção da etapa.

```markdown
### T<n>: <título>

**Épico:** <link da issue-mãe no GitHub>.
**Escopo:** <o que a tarefa entrega e o que fica de fora>.
**Pronto:**
- <critério verificável por comando, teste ou gate>

**Rastro:** <user story>, <componente do HLD>, <ADR> e <ponto `ti-`>, cada um por link com âncora.
```

---
Status: Em vigor
Versão: 1.0
Atualizado em: 2026-12-09
---

# Tópicos: ficha de cada etapa

> **Escopo:** guarda a ficha de cada etapa do [plano global](./plano-global.md), uma seção por etapa, e a tabela resumida das tarefas dela. O detalhe de cada tarefa (escopo, pronto e rastro) está em [`tarefas.md`](./tarefas.md). O método (níveis, pronto, tarefa errada) está na [metodologia](./metodologia.md), e os termos seguem o [glossário](../docs/glossario.md). Este arquivo não decide design: cada seção aponta para o dono. Ainda não tem etapa: a seção da etapa 1 nasce quando a etapa 0 fecha.

## Regras do arquivo

- **Uma seção por etapa.** Cada seção é a ficha de uma etapa e nasce quando a etapa anterior fecha, junto com a milestone do GitHub (etapa, tópico e milestone são 1 para 1 para 1).
- **Sem estado.** Este arquivo não diz se uma etapa ou uma tarefa está aberta, em andamento ou concluída. O estado de cada épico mora no diário dele, em [`registry-plan/`](./registry-plan/TEMPLATE.md), e a visão da etapa vem da milestone.
- **Só o fato de planejamento.** A ficha guarda o que a etapa promete. O que mudou depois fica nos "Desvios" do diário, e mudar o "Pronto da etapa" para o trabalho e abre uma sessão curta de design ([disjuntor](./metodologia.md#tarefa-errada)).
- **Citação.** A ficha cita `docs/` por link com âncora, e `docs/` não cita este arquivo ([política de referências cruzadas](../docs/referencias-cruzadas.md#3-como-citar)).
- **Tarefa é épico.** A tabela resumida lista as tarefas da etapa, e o detalhe de cada uma fica em `tarefas.md`. Etapas de source 1, 2 e 3 trazem cinco tarefas, uma por camada ([molde de cinco épicos](./metodologia.md#molde-de-cinco-epicos)).

## Molde da ficha de uma etapa

Copie o bloco abaixo ao abrir a etapa. A seção "Pontos de medição" traz a medida e o roteiro dos pontos `ti-` que o [plano global](./plano-global.md#pontos-ti) atribui à etapa, e o "Pronto da etapa" inclui o consumível e, numa etapa de source, o [pronto de uma fatia](./plano-global.md#pronto-de-uma-fatia).

```markdown
## Etapa <N>: <nome>

**Milestone:** <nome da milestone e prazo, ou "prazo definido ao abrir a etapa">.
**Tempo gasto:** <preenchido quando a etapa fecha>.

### Objetivo e fatia
<o que a etapa constrói e a fatia vertical que ela entrega>

### Componentes
<componentes do HLD que a etapa toca, com link com âncora>

### Contratos e dados
<contratos de dados e dados usados, com link com âncora>

### Pontos de medição
<para cada ponto `ti-` da etapa: o link com âncora, o que medir e como>

### Pronto da etapa
<critérios verificáveis por comando, teste ou gate, o consumível e, numa etapa de source, o pronto de uma fatia>

### Fora de escopo
<o que a etapa não faz e quando entra>

### Tarefas

| Tarefa | Título | Épico | Camada |
| --- | --- | --- | --- |
| T<n> | <título curto> | <link da issue-mãe> | <fonte e contrato, extração, qualidade, dbt, DAG e prova da fatia> |
```

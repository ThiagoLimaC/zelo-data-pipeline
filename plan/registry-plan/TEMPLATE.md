---
Status: Em vigor
Versão: 2.0
Atualizado em: 2026-12-09
---

# Modelo do diário da IA por épico

> **Escopo:** modelo do diário que a IA mantém por épico, em `registry-plan/etapa-NN/T<n>-<slug>.md`, com uma seção por issue filha. É um teste de formato ([testes de formato](../metodologia.md#testes-de-formato)). O diário guarda o estado do épico e nunca é dono de decisão: decisão trocada vira ADR ou correção do fato no documento dono, no mesmo PR, e aqui só entra o ponteiro. A tarefa em si está em [`tarefas.md`](../tarefas.md). Fluxo de uso em [`prompt.md`](../prompt.md#fluxo-da-tarefa).

Copie o bloco abaixo ao abrir o épico e acrescente uma seção `## Issue` a cada issue filha, na rodada curta de design dela. Não há tamanho mínimo: a filha pequena preenche o campo sem conteúdo com "não exigida" ou "nenhuma".

```markdown
# Épico T<n>: <título>

Etapa: <NN>. Tarefa: T<n>. Issue-mãe: <link>. Data de abertura: <AAAA-MM-DD>.
Estado: <a abrir, em andamento, ou concluído em AAAA-MM-DD>.

## Desvios
- <AAAA-MM-DD>: <o que mudou em relação ao aprovado>. Motivo: <uma frase>.

## Issue #<N>: <título>
- **Plano aprovado:** <passos, arquivos e testes aprovados na rodada curta de design>
- **O que fez:** <o que a issue entregou>
- **O que mudou no plano:** <mudança em relação ao plano aprovado, ou "nenhuma">
- **Evidência da revisão:** <resultado da revisão por subagente, ou "sem achados", ou "não exigida" com o motivo>
- **Decisões que viraram ADR ou correção:** <decisão e link com âncora para o documento dono em docs/, ou "nenhuma">
```

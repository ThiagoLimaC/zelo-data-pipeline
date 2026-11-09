---
Status: Em vigor
Versão: 1.0
Atualizado em: 2026-11-09
---

# Modelo do diário da IA por issue

> **Escopo:** modelo do diário que a IA mantém por issue de implementação, em `registry-plan/etapa-NN/issue-<N>-<slug>.md`. É um teste de formato ([testes de formato](../metodologia.md#testes-de-formato)). O diário é fixo e curto, e nunca é dono de decisão: decisão trocada vira ADR ou correção do fato no documento dono, no mesmo PR, e aqui só entra o ponteiro. Fluxo de uso em [`prompt.md`](../prompt.md#fluxo-da-tarefa).

Copie o bloco abaixo ao começar a issue.

```markdown
# Issue <N>: <título>

Etapa: <NN>. Tarefa: <T#>. Data de abertura: <AAAA-MM-DD>.

## Plano aprovado
<passos, arquivos e testes aprovados na rodada curta de design>

## Desvios
- <AAAA-MM-DD>: <o que mudou em relação ao aprovado>. Motivo: <uma frase>. Substitui: <tarefa original, se houver>.

## Evidência da revisão
<resultado da revisão por subagente, ou "sem achados", ou "não exigida" com o motivo>

## Decisões que viraram ADR ou correção
- <decisão>: <link com âncora para o documento dono em docs/>
```

---
Status: Em vigor
Versão: 1.1
Atualizado em: 2026-10-13
---

# 0003. Admitir um padrão de arquitetura só quando um fato do contexto o exige

## Contexto e problema

O [contexto de negócio](../intention/business-context.md#contexto-de-negócio-do-pipeline-v1) trazia, em uma seção própria (a antiga seção 13), um mapa de forças de negócio e padrões de arquitetura de referência. Esse mapa vem de pesquisa e observação de mercado, serve como referência de desenho e não é um retrato neutro do mercado. Ele estava no documento de intenção, que por escopo não decide arquitetura nem ferramentas, e o PRD (Product Requirements Document) estabelece que a arquitetura vem depois, na cadeia contexto → PRD → HLD (High-Level Design) e ADRs. Duas perguntas ficaram abertas: onde o mapa vive, e com que regra um padrão entra no projeto?

O projeto tem um time sem engenheiro de dados dedicado e um teto mensal de plataforma. Um catálogo de padrões adotado de uma vez soma complexidade operacional que o time não sustenta.

## Forças da decisão

- O contexto de negócio descreve as forças que a arquitetura terá de atender e não escolhe padrão nem ferramenta.
- O time é pequeno, e a operabilidade por um engenheiro de dados mais o time atual é restrição inegociável ([contexto, seção 12](../intention/business-context.md#restricoes-negocio-inegociaveis)).
- O teto de plataforma pesa contra padrões que exigem mais componentes ([contexto, seção 9](../intention/business-context.md#orcamento-teto-plataforma)).
- Cada padrão adotado precisa de uma justificativa rastreável até um fato do contexto, para a revisão e para a auditoria.

## Opções consideradas

- **Opção 1: manter o mapa no contexto de negócio.** Não muda nada, mas mistura intenção com arquitetura e contraria o escopo declarado do documento.
- **Opção 2: adotar de saída um conjunto de padrões a partir do mapa de mercado.** Dá um desenho mais completo cedo, ao custo de padrões que nenhum fato do contexto exige, o que pesa para um time pequeno e para o teto de plataforma.
- **Opção 3: mover o mapa para um ADR e adotar a regra de que um padrão só entra se um fato do contexto o exigir.** Mantém a ligação entre força e padrão e a deixa registrada junto das decisões de arquitetura.

## Decisão

Opção escolhida: "Opção 3", porque tira a arquitetura do documento de intenção e dá a cada padrão uma justificativa rastreável, o que protege a operabilidade e o teto de plataforma.

A regra: um padrão só entra no projeto se um fato do contexto de negócio o exige. A tabela abaixo é a referência de partida, não uma lista de adoção. A escolha de ferramentas é avaliada contra as forças e restrições do contexto, e não o contrário.

| Padrão de referência | Fato do contexto que o exige |
| --- | --- |
| SCD Type 2 (dimensão que muda devagar, com histórico) e JOINs temporais | renegociação reescreve o contrato mantendo o ID; status muda retroativamente; safra e parceiro mudam de regra |
| Reprodutibilidade de mês fechado | exigência da Controladoria e da Res. CMN 4.966 (K2, [seção 5 do contexto](../intention/business-context.md#5-indicadores); frescor por decisão, [seção 8.2](../intention/business-context.md#82-frescor-por-decisão)) |
| Transação entre tabelas | contrato e parcelas fecham juntos, e o teste de invariante entre as duas tabelas exige leitura de um par consistente ([guidelines, seção 4.2](../design/engineering-guidelines.md#42-unidade-de-consistência)) |
| Dedup e dead-letter | proposta reenviada por parceiro, consulta de bureau repetida, baixa duplicada no core |
| Dado atrasado | arquivo da cobrança e planilha do fundo chegam fora de hora |
| Data contracts | schema de parceiro muda sem aviso; planilha do fundo muda de formato |
| Apagar cliente (LGPD) | dado pessoal de bureau e direito de exclusão ([seção 12 do contexto](../intention/business-context.md#restricoes-negocio-inegociaveis)) |
| Build × Buy × Open Source | time sem engenheiro de dados e teto de plataforma (teto mensal base ~R$ 301 mil, que dimensiona o design; conservador ~R$ 95 mil, como teste de sensibilidade do mesmo design; valores da data desta decisão, e os vigentes estão no [orçamento](../intention/business-context.md#orcamento-teto-plataforma)) |
| Domínios e mesh | só a partir do estágio 2, com conta e cartão |
| Observabilidade operacional (logging, métricas, alertas) | falha ou atraso de source só era percebido no fechamento mensal, não durante a execução (US10, K8) |
| Sumarização / geração de linguagem natural | CFO e Risco precisam da causa da variação de rentabilidade sem interpretar dashboard manualmente (US11) |

## Consequências

### Positivas

- O documento de intenção volta a não decidir arquitetura.
- Cada padrão adotado tem um fato do contexto como justificativa, verificável na revisão.
- O catálogo não vira meta: um padrão sem fato que o exija não entra.

### Negativas

- A ligação entre força e padrão passa a viver em outro arquivo, e uma mudança no contexto (por exemplo, nos indicadores ou nas user stories citadas) exige revisar esta tabela.
- Um padrão útil, mas sem fato do contexto que o exija hoje, só entra depois que o contexto mudar.
- O mapa de padrões vem de pesquisa e observação de mercado sem fonte única citável, por isso é referência de desenho e não evidência.

## Mais informações

O contexto de negócio deixou de ter a antiga seção 13, e este mapa vive só aqui. Os títulos seguintes foram renumerados (a antiga 14 virou 13, a 15 virou 14 e a 16 virou 15), e as referências a eles foram corrigidas na issue #19.

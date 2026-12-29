# Épico T4: Modelos dbt da carteira do core

Etapa: 01. Tarefa: T4. Issue-mãe: [#300](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/300). Data de abertura: 2026-12-28.
Estado: em andamento. PR A (gerador da source 1) e PR B (base do dbt) implementados, à espera de revisão e merge. Faltam C (`int`), D (teste do `ti-24`), E (marts e roteiro) e a prova na homologação, depois do merge da pilha. O SQL do PR B ainda não rodou no Snowflake.

## Desvios
- 2026-12-28: o PR B passa de 10 arquivos (21, com este diário e os quatro modelos sintéticos movidos). Motivo: a troca de nomes das tabelas vai junto com quem as lê; exceção aprovada pelo desenvolvedor, sem dividir o PR.

## Issue #300: feat: T4 modelos dbt da carteira do core
- **Plano aprovado:** (aceito em 2026-12-28) pilha de cinco PRs, e só o E faz o deploy.
  - A, gerador: 360 contratos (seis safras) e `receita_juros_mes` acumulada no mês.
  - B, base do dbt: alias sem a camada, `stg` da source 1 gerado do ODCS e sintético separado por tag.
  - C, `int`: histórico SCD Type 2 refeito do dia informado em diante, fatos, testes de dado e unitários.
  - D, teste do `ti-24`: mini-projeto contra o snapshot do dbt, rodado pelo desenvolvedor.
  - E, marts: dimensões, N1, N0 e `ops/transformar-source1.sh`.
  - Prova na homologação: cinco dias, 27 a 31/05/2026, com reexecução e reconstrução.
- **O que fez:** PR A. O gerador entrega 360 contratos, dois por dia até 29/06/2026, e a receita de juros como a soma, por dia do mês desde a concessão, de `saldo do dia × taxa / 100 / dias do mês`, arredondada no fim. Os contratos C0000 a C0059 seguem iguais fora da receita. Com a semente 42, 31/05 passa de 53 para 292 pagamentos, e 30/11 passa a ter 1 pagamento.
  PR B. `generate_alias_name` tira o prefixo da camada do nome da tabela e aborta se ele não casa com o esquema. Os modelos sintéticos foram para subpastas `sintetico/`, com a tag que as duas DAGs selecionam. `contrato_dbt` passa a gerar também `dbt/models/source1.yml`, e entram os três `stg` da source 1.
- **O que mudou no plano:** só o tamanho do PR B (ver Desvios). Até os PRs C e E, o dbt avisa de três caminhos de configuração sem modelo (`source1` no `int` e nos marts, e `n1`).
- **Evidência da revisão (PR B):** subagente em contexto novo, sem achado alto ou médio. Três baixos, tratados depois da revisão, sem nova rodada: a macro de alias descartava a versão do modelo (voltou a delegar ao padrão do dbt), a docstring de `contrato_dbt` tinha quatro linhas e faltavam testes de `--verificar` em dia, de arquivo ausente, da gravação e do teste com nome de camada (itens 3 e 14). Itens 7 e 8 em não, justificados: os testes leem o SQL e as DAGs pela forma, sem Airflow nem Snowflake.
- **Pendência de documentação:** o LLD de camadas ainda diz que os modelos levam a camada no nome; entra na issue `update_docs` depois da prova.
- **Evidência da revisão (PR A):** subagente em contexto novo, sem achado de correção no gerador nem de escopo. Tratados: faltava um valor calculado à mão com estorno (teste do C0052 acrescentado) e a docstring de `_receita_do_mes` não dizia o porquê. Sem tratamento: a contagem de 292 pagamentos em 31/05 vem do próprio gerador, como retrato de regressão. Na checklist, o item 1 fica em não só pela contagem de 292 e o item 8 pelos laços do resumo de referência e do teste de propriedade, ambos justificados.
- **Decisões que viraram ADR ou correção:** nenhuma.

# Issue 163: feat: espelhar o ambiente de teste no de prod

Etapa: 00. Tarefa: sem tarefa `T#` (feat da pilha da #170). Data de abertura: 2026-11-29.

## Plano aprovado
Três PRs empilhados (máximo de 10 commits cada): A retenção em dias (sem ambiente), B espelho da homologação, C roteiros em `ops/`. Este arquivo nasce no PR A; B e C o atualizam.

PR A:
- `bucket-travado`: variável `retencao_padrao_dias` (padrão nulo), exclusiva com `retencao_padrao_anos` por `validation`; saídas `retencao_padrao_dias`, `modo_retencao` e `versionamento`. Prod não muda. Descartado: converter prod para 1825 dias (diff no plan).
- `fluxo`: variável `retencao_dias` (padrão nulo) e `RETENCAO_DIAS` na tarefa do mês fechado só se não nula. Descartado: `RETENCAO_ANOS=5` explícito (muda a task definition de prod).
- Domínio e borda: `retencao_ate(agora, anos, dias)` em `mes_fechado.py`; `task_mes_fechado.py` lê `RETENCAO_DIAS` na borda.
- Testes: Python (domínio e tarefa) e `terraform test` dos dois módulos, que rodam à mão dentro de cada módulo (a CI não os roda).

## Desvios
- Nenhum no PR A.

## Evidência da revisão
PR A: revisão por subagente (contexto novo, obrigatória: a implementação cria testes e toca a trava do mês fechado), sem achado alto. Tratados: docstring de `retencao_ate` com 122 colunas, comentário dentro do `concat` do `fluxo` e asserção com `&&` no teste de Terraform. Descartados: `modo_retencao` constante (é o modo fixo do módulo), `required_version` (os ambientes já usam `~> 1.17`) e `OverflowError` com dias gigantes (fora de cenário). Checklist 4.7: 14 itens sim e o 15 não se aplica; o esperado do teste da tarefa usa `retencao_ate`, coberto por teste de domínio com data literal.

Gates locais (2026-11-29): `uv run pytest` 335 passaram; `ruff check` e `ruff format --check` sem achado; `terraform fmt` sem diferença nos arquivos tocados; `terraform test` em `prod` (14), `homologacao` (6), `bucket-travado` (4) e `fluxo` (2); `gitleaks dir` sem achado. A IA não rodou `terraform plan`: o desenvolvedor confirma que o de `prod` fica sem alteração.

## Decisões que viraram ADR ou correção
- Nenhuma neste PR. A correção em `docs/` (ADR 0016; ambientes 4.1 e 6.2; custo; desfazer manual) segue para uma filha `update_docs`, só com o aval do desenvolvedor.

# Issue 162: refactor: remover o ENTRYPOINT padrão da imagem das tarefas

Etapa: 00. Tarefa: sem tarefa `T#` (refactor, resíduo da T9). Data de abertura: 2026-12-07.

## Plano aprovado
- `ler_data` e `chave_privada_der` ficam copiadas em `task_qualidade.py`, `task_elimina_hmac.py` e `task_mes_fechado.py` (`task_extracao.py` já tem a própria `ler_data`); `tests/ambiente_real/conftest.py` importa `chave_privada_der` de `task_qualidade`.
- `git mv` da tarefa de teste da T9, do teste dela e da DAG `teste_snowflake` para `deprecated/` (espelhando `tasks/`, `tests/tasks/` e `airflow/dags/`); `exclude = ["deprecated"]` no ruff; o pytest já não coleta (`testpaths`).
- `tasks/Dockerfile` sem `ENTRYPOINT`.
- Terraform, módulo `airflow`: sai a task definition da T9, o papel de execução, o `RunTask` e o `PassRole` dela, `ECS_TAREFA_TESTE`, os outputs `familia_tarefa_teste` e `tarefa_teste_*`, as variáveis `snowflake_*` e a exigência de `dbt-chave`. `envs/{prod,homologacao}` e os testes acompanham. `modules/extracao` ganha o output `entrypoint`, e um `terraform test` por ambiente afirma o `entryPoint` das 5 task definitions da imagem das tarefas (a do Airflow usa a imagem oficial e só tem `command`).

## Desvios
- 2026-12-07: a issue mandava extrair as duas funções para um módulo comum em `tasks/`; o comentário do desenvolvedor na issue trocou isso por uma cópia em cada task. Motivo: decisão do desenvolvedor, que vence o escopo escrito. Substitui: o primeiro item do escopo da issue.
- 2026-12-07: o mock `aws_ecs_task_definition` dos dois `airflow.tftest.hcl` saiu, porque só alimentava o `arn_without_revision` da T9. Os asserts de `tarefa_teste_*` saíram junto; o isolamento da homologação segue coberto pelos asserts do `fluxo`. Motivo: sem a task definition da T9 nada os alimenta. Substitui: nenhuma tarefa.

- 2026-12-07: a pedido do desenvolvedor, `ops/gerar-tag.sh` aceita o hash completo do commit e usa os 12 primeiros. Motivo: pedido fora do plano aceito; o `shellcheck` passa, e a revisão por subagente não viu essa mudança. Substitui: nenhuma tarefa.

## Evidência da revisão
Revisão por subagente (contexto novo, obrigatória: toca teste, gate e infraestrutura): sem achado alto. Pedido atendido nos cinco critérios, sem referência órfã à tarefa de teste e com a policy do IAM do Airflow ainda cobrindo as tarefas do fluxo. Tratados: dois comentários falsos do `pyproject.toml` (`cryptography` e conector do Snowflake ainda diziam "tarefa de teste") e linhas em branco duplas nos dois `airflow.tftest.hcl`. Checklist dos testes: sem "não" que reprove; o literal do `entryPoint` da extração vem da especificação, e o `length == 4` do fluxo obriga a atualizar o teste quando entrar tarefa nova. O isolamento do Snowflake por ambiente, que saía do output removido, segue nos asserts do `fluxo` em `envs/*/tests/airflow.tftest.hcl`.

Gates locais (2026-12-07): `uv run pytest` 413 passaram e 26 pulados (os de `ambiente_real`); `ruff check` e `ruff format --check` sem achado; `lint-imports` 2 contratos mantidos; `terraform fmt -check -recursive` sem diferença; `terraform validate` e `terraform test` passam em `envs/prod` e `envs/homologacao` (15 e 18 testes) e em `modules/fluxo`; grep sem `task_teste_snowflake`, `ECS_TAREFA_TESTE`, `tarefa_teste` nem `familia_teste` fora de `deprecated/` e dos diários. A IA não rodou `terraform apply`, nem `plan` contra a AWS. Do desenvolvedor: `terraform apply` (a task definition da T9 sai), imagem nova pela CI e conferir que a DAG `teste_snowflake` some do Airflow.

## Decisões que viraram ADR ou correção
- Nenhuma neste PR. `docs/` não cita a tarefa de teste pelo nome (só figuras citam "T9"), então não há issue `update_docs`.

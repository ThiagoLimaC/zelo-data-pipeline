# Issue 139: reorganizar scripts/ e testes por tipo de arquivo

Etapa: 00. Tarefa: sem tarefa do tópico (chore de organização do repositório, sem mudança de comportamento). Data de abertura: 2026-11-19.

## Plano aprovado
- Um PR. Os gates e a ferramenta de impacto vão para `.github/checks/` (`gate_citacoes.py`, `gate_commits.py`, `impacto.py`) e os `.sh` para `ops/` (`airflow-ui.sh`, `bootstrap-estado.sh`). A pasta `scripts/` deixa de existir.
- Testes num `tests/` único: `tests/checks/`, `tests/tasks/` e `tests/fixtures/`. O plugin de log e o teste dele ficam na raiz de `tests/`. O `scripts/tests/__init__.py` é apagado e o `FIXTURES` dos testes aponta para `../fixtures`.
- `impacto.py` fica ao lado de `gate_citacoes.py`, então o `import impacto` funciona sem `sys.path.insert` nem `PYTHONPATH`.
- `pyproject.toml` com `testpaths = ["tests"]` e `pythonpath = [".github/checks", "tasks", "tests"]`. Atualizados também o `ci.yml`, os comentários dos `main.tf` e dos `.sh`, o `CLAUDE.md` e `plan/` (menos os diários).
- Fora deste PR: `docs/` (issue `update_docs` filha), `.claude/skills/*` e `.claude/settings.local.json` (o desenvolvedor).
- Gate local: `uv run pytest` com 94 passed, `python3 .github/checks/gate_citacoes.py` sem citação solta, `python3 .github/checks/tools/impacto.py` roda, `grep` de `scripts/` sem sobra fora de `docs/`, diários e `.claude/`.

## Desvios
- 2026-11-19 (3): por pedido do desenvolvedor, a correção dos caminhos em `docs/referencias-cruzadas.md` entrou neste PR, sem issue `update_docs` filha (a #140 está fechada). Só caminhos e o comando de teste (`uv run pytest tests/checks`); a versão do documento não muda, só o "Atualizado em". Os modelos de issue e de PR foram para `.github/templates/`.
- 2026-11-19 (2): o `impacto.py` passou para `.github/checks/tools/`; o `gate_citacoes.py` voltou a fazer `sys.path.insert` de `tools/` (ao lado dele) e o `pythonpath` ganhou `.github/checks/tools`. Adicionado `.git-blame-ignore-revs`, a preencher com o SHA do squash depois do merge.
- 2026-11-19: por pedido do desenvolvedor, depois da revisão, a pasta dos gates passou de `.github/scripts/` para `.github/checks/` e o `impacto.py` saiu de `tools/` para dentro dela (o `sys.path.insert` deixou de existir). Motivo: nome genérico de `scripts/` e uma pasta a menos. Substitui: decisões 1 e 2 do handoff.

## Evidência da revisão
- Gate local: 94 passed, 15 subtests; `gate_citacoes.py` com saída 0; `impacto.py` e `gate_commits.py --help` rodam; sem sobra de `scripts/` nem de `tasks/tests` fora de `docs/`, diários e `.claude/`.
- Revisão por subagente (contexto novo, sobre o layout anterior `.github/scripts/` e `tools/`, antes do desvio acima): sem achados bloqueantes. Confirmou os mesmos 94 testes, testes movidos sem diff (salvo o ajuste do `FIXTURES` em `test_impacto.py` e em `test_gate_citacoes.py`), fixtures só renomeadas, `gate_citacoes.py` rodando de outro diretório e o `ci.yml` sem `paths:` com caminho antigo. Observações de severidade baixa: o comentário do `pyproject.toml` ainda diz "scripts e tarefas" (genérico, mantido); `docs/` e `.claude/skills` seguem com os caminhos antigos, por decisão.

## Decisões que viraram ADR ou correção
- Nenhuma. Os caminhos de `docs/referencias-cruzadas.md` foram corrigidos neste PR (desvio 3).

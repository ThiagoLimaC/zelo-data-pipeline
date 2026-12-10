# Épico T4: CI e gates de código

Etapa: 00. Tarefa: T4. Issue-mãe: nenhuma, etapa fechada antes do formato novo. Data de abertura: 2026-11-18.
Estado: concluído em 2026-12-07.

## Desvios
- Nenhum.

## Issue #100: ci: adicionar esqueleto do projeto e gates de código

Data de abertura: 2026-11-18.

### Plano aprovado
- Um PR, 15 arquivos em 10 commits. Esqueleto: `.python-version` (3.13.5), `pyproject.toml` e `uv.lock` (`uv sync --frozen` na CI), `.gitignore`, `tasks/Dockerfile` em `python:3.13.5-slim`.
- Testes: pytest único, `unittest` mantido, testes ao lado da área (`tests/` para o log, `scripts/tests`, `tasks/tests`), `--import-mode=importlib`.
- Plugin `tests/log_sem_dado_pessoal.py` (regra 17) carregado pelo `conftest.py` da raiz, com teste primeiro (TDD). Substitui o `gates/` do handoff (desvio abaixo).
- `scripts/gate_commits.py` (biblioteca padrão, 8 tipos, reprova `Revert "..."`, lista todas as violações), com teste primeiro (TDD).
- `.github/workflows/ci.yml` com os jobs `links`, `citacoes`, `testes`, `segredos` e `commits`; `docs-links.yml` removido. Gitleaks 8.30.1 por binário com sha256 fixado (`git` sobre o intervalo do PR e `dir`).
- Prova de falha: o desenvolvedor empurra commits propositais numa branch descartável e cola os links dos runs no PR.

### Desvios
- 2026-11-18: a pasta `gates/` e o `-p` em `addopts` (decisão 8 do handoff) saíram por pedido do desenvolvedor: o plugin de log não é um gate de CI (o gate é o job `testes`) e a pasta confundia com `scripts/gate_*.py`. Agora: `tests/log_sem_dado_pessoal.py` (lógica e fixture), `tests/test_log_sem_dado_pessoal.py` e `conftest.py` na raiz com `pytest_plugins`; `pythonpath = ["scripts", "tasks", "tests"]`. Os testes existentes ficam onde estão até a chore de reorganização. São 11 commits (excesso aceito).
- 2026-11-18: `pythonpath` ganhou `scripts` e `tasks`. Motivo: com `importlib` os testes existentes (`import impacto`, `import task_teste_snowflake`) não achariam os módulos. Acrescentado também `python_classes = ["Test*", "*Test"]` (classes de teste `<Assunto>Test` da política de código).
- 2026-11-18: o gate `commits` ignora commits de merge (`--no-merges`) e o evento `edited` entrou em `pull_request`, para o título do PR ser conferido de novo ao ser editado.
- 2026-11-18: `uv sync` só aceita `cryptography` (a tarefa de teste) e `pytest`; o `snowflake-connector-python` do `tasks/Dockerfile` não está no `uv.lock` (importação tardia). A consistência `Dockerfile` × `uv.lock` segue sem issue, como no handoff.
- 2026-11-18: `gitleaks dir` acusou `generic-api-key` em `infra/envs/prod/tests/airflow.tftest.hcl:58` (`secret_string` falso de um `mock_ephemeral`), o que deixaria o job `segredos` vermelho; o handoff não cobria. O desenvolvedor aprovou `# gitleaks:allow` na linha: arquivo fora dos 15, 11º commit (acima do limite de 10; aceito). Depois disso `gitleaks dir` não acha nada.
- Issues filhas abertas em 2026-11-18: #138 (`documentation`, política de cobertura e de teste obrigatório para função que loga dado pessoal) e #139 (`chore`, reorganização de `scripts/` e dos testes por tipo, que substitui a chore do handoff). A `update_docs` de `docs/referencias-cruzadas.md:171` e da seção 5.2 é a #140.
- Pendências do handoff mantidas: issue `update_docs` filha (`docs/referencias-cruzadas.md:171`, workflow `docs-links` para `ci`; o parágrafo da seção 5.2 das guidelines sobre "fase de documentação sem código" também merece revisão); issue `chore:` de reorganização de `scripts/` e `.github/`; sem issue: digest das imagens, `Dockerfile` × `uv.lock`, actions por SHA, gates de estilo e dependências.

### Evidência dos gates
Local, 2026-11-18 (uv 0.11.23, Python 3.13.5, gitleaks 8.30.1 com sha256 `551f6fc8…2470eb` conferido no `checksums.txt` da release):
- `uv sync --frozen`: ok. `uv run pytest`: 94 passed (tests 18, scripts 70 com os gates existentes, tasks 6). O plugin carrega pelo `conftest.py` da raiz e vale também para `scripts/tests` (provado com um teste temporário que loga CPF válido e falha no teardown).
- `python3 scripts/gate_citacoes.py`: sem citação solta. `python3 scripts/impacto.py` com o alvo `docs-links`: só `docs/referencias-cruzadas.md:171` cita o workflow (pendência acima).
- `gitleaks git --log-opts="-1 HEAD"`: sem achado. `gitleaks dir` sobre cópia dos arquivos rastreáveis (sem `.env`): 1 achado (o do `.tftest.hcl`), resolvido com `# gitleaks:allow`; reescaneado, sem achado.
- Não rodado: `lychee` (links) e os runs na CI; a prova de falha é do desenvolvedor.

### Evidência da revisão
Subagente de contexto novo, sem achado alto. Tratados:
- M1: comentário do `Dockerfile` dizia que todas as versões vinham do lock; corrigido. M2: `pytest==9.2.0` fixado e lock regenerado.
- M3: plugin passou a checar `extra=` e `exc_text`; limites (propagate=False, `caplog.clear()`, 11 dígitos sem pontuação) documentados no módulo. B2: leitura do `git log` com `-z` e `%x1f` (título vazio não quebra), com teste. B3: `--titulo-pr=` com `=`. B8: teste de canário e de `extra`/`exc_text`. Política: tipos de `saida` e `erro`, nome `falha_git`, docstring do módulo de teste.
- Não tratados, por decisão: M4 (script local de varredura: o comando é o mesmo da CI e está na evidência; fica para a tarefa que quiser um ponto de entrada), B1 (CPF de 11 dígitos sem pontuação, documentado), B4 (`before` inexistente em force push, raro), B5 (actions por tag, já pendência sem issue), B6 e B7 (custo).
- Item extra do handoff: nenhuma função nova escreve log; `executar` da tarefa de teste tem teste de log; `main` da tarefa só configura o formato.

### Decisões que viraram ADR ou correção
Nenhuma.

## Issue #139: reorganizar scripts/ e testes por tipo de arquivo

Data de abertura: 2026-11-19. Sem tarefa `T#` no plano antigo (chore de organização do repositório, sem mudança de comportamento).

### Plano aprovado
- Um PR. Os gates e a ferramenta de impacto vão para `.github/checks/` (`gate_citacoes.py`, `gate_commits.py`, `impacto.py`) e os `.sh` para `ops/` (`airflow-ui.sh`, `bootstrap-estado.sh`). A pasta `scripts/` deixa de existir.
- Testes num `tests/` único: `tests/checks/`, `tests/tasks/` e `tests/fixtures/`. O plugin de log e o teste dele ficam na raiz de `tests/`. O `scripts/tests/__init__.py` é apagado e o `FIXTURES` dos testes aponta para `../fixtures`.
- `impacto.py` fica ao lado de `gate_citacoes.py`, então o `import impacto` funciona sem `sys.path.insert` nem `PYTHONPATH`.
- `pyproject.toml` com `testpaths = ["tests"]` e `pythonpath = [".github/checks", "tasks", "tests"]`. Atualizados também o `ci.yml`, os comentários dos `main.tf` e dos `.sh`, o `CLAUDE.md` e `plan/` (menos os diários).
- Fora deste PR: `docs/` (issue `update_docs` filha), `.claude/skills/*` e `.claude/settings.local.json` (o desenvolvedor).
- Gate local: `uv run pytest` com 94 passed, `python3 .github/checks/gate_citacoes.py` sem citação solta, `python3 .github/checks/tools/impacto.py` roda, `grep` de `scripts/` sem sobra fora de `docs/`, diários e `.claude/`.

### Desvios
- 2026-11-19 (3): por pedido do desenvolvedor, a correção dos caminhos em `docs/referencias-cruzadas.md` entrou neste PR, sem issue `update_docs` filha (a #140 está fechada). Só caminhos e o comando de teste (`uv run pytest tests/checks`); a versão do documento não muda, só o "Atualizado em". Os modelos de issue e de PR foram para `.github/templates/`.
- 2026-11-19 (2): o `impacto.py` passou para `.github/checks/tools/`; o `gate_citacoes.py` voltou a fazer `sys.path.insert` de `tools/` (ao lado dele) e o `pythonpath` ganhou `.github/checks/tools`. Adicionado `.git-blame-ignore-revs`, a preencher com o SHA do squash depois do merge.
- 2026-11-19: por pedido do desenvolvedor, depois da revisão, a pasta dos gates passou de `.github/scripts/` para `.github/checks/` e o `impacto.py` saiu de `tools/` para dentro dela (o `sys.path.insert` deixou de existir). Motivo: nome genérico de `scripts/` e uma pasta a menos. Substitui: decisões 1 e 2 do handoff.

### Evidência da revisão
- Gate local: 94 passed, 15 subtests; `gate_citacoes.py` com saída 0; `impacto.py` e `gate_commits.py --help` rodam; sem sobra de `scripts/` nem de `tasks/tests` fora de `docs/`, diários e `.claude/`.
- Revisão por subagente (contexto novo, sobre o layout anterior `.github/scripts/` e `tools/`, antes do desvio acima): sem achados bloqueantes. Confirmou os mesmos 94 testes, testes movidos sem diff (salvo o ajuste do `FIXTURES` em `test_impacto.py` e em `test_gate_citacoes.py`), fixtures só renomeadas, `gate_citacoes.py` rodando de outro diretório e o `ci.yml` sem `paths:` com caminho antigo. Observações de severidade baixa: o comentário do `pyproject.toml` ainda diz "scripts e tarefas" (genérico, mantido); `docs/` e `.claude/skills` seguem com os caminhos antigos, por decisão.

### Decisões que viraram ADR ou correção
- Nenhuma. Os caminhos de `docs/referencias-cruzadas.md` foram corrigidos neste PR (desvio 3).

## Issue #151: ci: adicionar gate de regra de importação entre domínio, portas e adaptadores

Data de abertura: 2026-12-07. Sem tarefa `T#` no plano antigo (gate de CI).

### Plano aprovado
Um PR, sem pilha (a #239 já desfez o único import de porta para domínio).
- `pyproject.toml`: `import-linter==2.17` no grupo `dev`; `[tool.importlinter]` com contrato `layers` (adapters > domain > ports, `containers = ["zelo_pipeline"]`) e contrato `forbidden` (boto3, botocore, snowflake, dlt, soda_core, dbt para domain e ports, `include_external_packages = true`); exceções F401, I e D do ruff para as fixtures.
- `uv.lock`: entram `import-linter` e `grimp`.
- `tests/fixtures/importacoes/`: um pacote limpo e cinco com violação (uma delas importa os quatro SDKs além de boto3 e dlt).
- `tests/checks/test_gate_importacoes.py`: roda `lint-imports` em subprocesso contra o `pyproject.toml` real.
- `.github/workflows/ci.yml`: passo `uv run lint-imports` no job `testes`.

### Decisões
- Com `containers`, os nomes em `layers` são relativos ao container (`adapters`, não `zelo_pipeline.adapters`); conferido rodando.
- O `PYTHONPATH` na fixture bastou: o pacote da fixture vence o instalado em modo editável. Sem fallback de `cwd` necessário (o `cwd` na fixture foi mantido por garantia).
- O `lint-imports` sai com 0 quando mantém e 1 quando quebra, e a saída traz `<contrato> BROKEN` e a aresta `a -> b`.
- `--no-cache` no teste: sem isso cada fixture ganha `.import_linter_cache`.

### Desvios
Nenhum.

### Evidência da revisão
Subagente de contexto novo. Sem achado bloqueante; `lint-imports` 2 kept, `pytest` 414 passed, ruff limpo, `uv lock --check` ok.
- Baixa, tratado: comentário do `PYTHONPATH` dizia "na frente" e o código substitui; corrigido. Cache em disco nas fixtures; `--no-cache`.
- Baixa, tratado depois: só boto3 e dlt tinham fixture; entrou `dominio_importa_demais_sdks` com os outros quatro SDKs, num subprocesso só.
- Baixa, não tratado: `lint-imports` vem do PATH (só `uv run pytest`, como na CI). Asserts dependem do texto da saída do import-linter 2.17, versão fixada.
- Checklist 4.7: itens 10 e 11 parciais (fixture de uma linha em outro arquivo; `assertIn` sem mensagem); 6, 13 e 15 não se aplicam.

### Decisões que viraram ADR ou correção
Pendente (issue `update_docs` filha): seção 5.2 das guidelines e linha "Negativas" da ADR 0019.

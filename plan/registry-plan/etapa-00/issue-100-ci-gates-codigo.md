# Issue 100: ci: adicionar esqueleto do projeto e gates de código

Etapa: 00. Tarefa: T4. Data de abertura: 2026-11-18.

## Plano aprovado
- Um PR, 15 arquivos em 10 commits. Esqueleto: `.python-version` (3.13.5), `pyproject.toml` e `uv.lock` (`uv sync --locked` na CI), `.gitignore`, `tasks/Dockerfile` em `python:3.13.5-slim`.
- Testes: pytest único, `unittest` mantido, testes ao lado da área (`tests/` para o log, `scripts/tests`, `tasks/tests`), `--import-mode=importlib`.
- Plugin `tests/log_sem_dado_pessoal.py` (regra 17) carregado pelo `conftest.py` da raiz, com teste primeiro (TDD). Substitui o `gates/` do handoff (desvio abaixo).
- `scripts/gate_commits.py` (biblioteca padrão, 8 tipos, reprova `Revert "..."`, lista todas as violações), com teste primeiro (TDD).
- `.github/workflows/ci.yml` com os jobs `links`, `citacoes`, `testes`, `segredos` e `commits`; `docs-links.yml` removido. Gitleaks 8.30.1 por binário com sha256 fixado (`git` sobre o intervalo do PR e `dir`).
- Prova de falha: o desenvolvedor empurra commits propositais numa branch descartável e cola os links dos runs no PR.

## Desvios
- 2026-11-18: a pasta `gates/` e o `-p` em `addopts` (decisão 8 do handoff) saíram por pedido do desenvolvedor: o plugin de log não é um gate de CI (o gate é o job `testes`) e a pasta confundia com `scripts/gate_*.py`. Agora: `tests/log_sem_dado_pessoal.py` (lógica e fixture), `tests/test_log_sem_dado_pessoal.py` e `conftest.py` na raiz com `pytest_plugins`; `pythonpath = ["scripts", "tasks", "tests"]`. Os testes existentes ficam onde estão até a chore de reorganização. São 11 commits (excesso aceito).
- 2026-11-18: `pythonpath` ganhou `scripts` e `tasks`. Motivo: com `importlib` os testes existentes (`import impacto`, `import task_teste_snowflake`) não achariam os módulos. Acrescentado também `python_classes = ["Test*", "*Test"]` (classes de teste `<Assunto>Test` da política de código).
- 2026-11-18: o gate `commits` ignora commits de merge (`--no-merges`) e o evento `edited` entrou em `pull_request`, para o título do PR ser conferido de novo ao ser editado.
- 2026-11-18: `uv sync` só aceita `cryptography` (a tarefa de teste) e `pytest`; o `snowflake-connector-python` do `tasks/Dockerfile` não está no `uv.lock` (importação tardia). A consistência `Dockerfile` × `uv.lock` segue sem issue, como no handoff.
- 2026-11-18: `gitleaks dir` acusou `generic-api-key` em `infra/envs/prod/tests/airflow.tftest.hcl:58` (`secret_string` falso de um `mock_ephemeral`), o que deixaria o job `segredos` vermelho; o handoff não cobria. O desenvolvedor aprovou `# gitleaks:allow` na linha: arquivo fora dos 15, 11º commit (acima do limite de 10; aceito). Depois disso `gitleaks dir` não acha nada.
- 2026-11-18: a CI usa `uv sync --locked` e não `--frozen` (decisão 1 do handoff). Motivo: testado com o `uv` 0.11.23, `--frozen` instala o lock como está e não reprova quando o `pyproject.toml` diverge dele; só `--locked` reprova. A intenção da decisão (reprovar lock defasado) fica atendida. Achado ao montar a prova de falha do caso do `uv.lock`.
- Issues filhas abertas em 2026-11-18: #138 (`documentation`, política de cobertura e de teste obrigatório para função que loga dado pessoal) e #139 (`chore`, reorganização de `scripts/` e dos testes por tipo, que substitui a chore do handoff). A `update_docs` de `docs/referencias-cruzadas.md:171` e da seção 5.2 é a #140.
- Pendências do handoff mantidas: issue `update_docs` filha (`docs/referencias-cruzadas.md:171`, workflow `docs-links` para `ci`; o parágrafo da seção 5.2 das guidelines sobre "fase de documentação sem código" também merece revisão); issue `chore:` de reorganização de `scripts/` e `.github/`; sem issue: digest das imagens, `Dockerfile` × `uv.lock`, actions por SHA, gates de estilo e dependências.

## Evidência dos gates
Local, 2026-11-18 (uv 0.11.23, Python 3.13.5, gitleaks 8.30.1 com sha256 `551f6fc8…2470eb` conferido no `checksums.txt` da release):
- `uv sync --locked`: ok. `uv run pytest`: 94 passed (tests 18, scripts 70 com os gates existentes, tasks 6). O plugin carrega pelo `conftest.py` da raiz e vale também para `scripts/tests` (provado com um teste temporário que loga CPF válido e falha no teardown).
- `python3 scripts/gate_citacoes.py`: sem citação solta. `python3 scripts/impacto.py` com o alvo `docs-links`: só `docs/referencias-cruzadas.md:171` cita o workflow (pendência acima).
- `gitleaks git --log-opts="-1 HEAD"`: sem achado. `gitleaks dir` sobre cópia dos arquivos rastreáveis (sem `.env`): 1 achado (o do `.tftest.hcl`), resolvido com `# gitleaks:allow`; reescaneado, sem achado.
- Não rodado: `lychee` (links) e os runs na CI; a prova de falha é do desenvolvedor.

## Evidência da revisão
Subagente de contexto novo, sem achado alto. Tratados:
- M1: comentário do `Dockerfile` dizia que todas as versões vinham do lock; corrigido. M2: `pytest==9.2.0` fixado e lock regenerado.
- M3: plugin passou a checar `extra=` e `exc_text`; limites (propagate=False, `caplog.clear()`, 11 dígitos sem pontuação) documentados no módulo. B2: leitura do `git log` com `-z` e `%x1f` (título vazio não quebra), com teste. B3: `--titulo-pr=` com `=`. B8: teste de canário e de `extra`/`exc_text`. Política: tipos de `saida` e `erro`, nome `falha_git`, docstring do módulo de teste.
- Não tratados, por decisão: M4 (script local de varredura: o comando é o mesmo da CI e está na evidência; fica para a tarefa que quiser um ponto de entrada), B1 (CPF de 11 dígitos sem pontuação, documentado), B4 (`before` inexistente em force push, raro), B5 (actions por tag, já pendência sem issue), B6 e B7 (custo).
- Item extra do handoff: nenhuma função nova escreve log; `executar` da tarefa de teste tem teste de log; `main` da tarefa só configura o formato.

## Decisões que viraram ADR ou correção
Nenhuma.

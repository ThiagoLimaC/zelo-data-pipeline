# Issue 151: ci: adicionar gate de regra de importação entre domínio, portas e adaptadores

Etapa: 00. Tarefa: sem tarefa `T#` (gate de CI). Data de abertura: 2026-12-07.

## Plano aprovado
Um PR, sem pilha (a #239 já desfez o único import de porta para domínio).
- `pyproject.toml`: `import-linter==2.17` no grupo `dev`; `[tool.importlinter]` com contrato `layers` (adapters > domain > ports, `containers = ["zelo_pipeline"]`) e contrato `forbidden` (boto3, botocore, snowflake, dlt, soda_core, dbt para domain e ports, `include_external_packages = true`); exceções F401, I e D do ruff para as fixtures.
- `uv.lock`: entram `import-linter` e `grimp`.
- `tests/fixtures/importacoes/`: um pacote limpo e cinco com violação (uma delas importa os quatro SDKs além de boto3 e dlt).
- `tests/checks/test_gate_importacoes.py`: roda `lint-imports` em subprocesso contra o `pyproject.toml` real.
- `.github/workflows/ci.yml`: passo `uv run lint-imports` no job `testes`.

## Decisões
- Com `containers`, os nomes em `layers` são relativos ao container (`adapters`, não `zelo_pipeline.adapters`); conferido rodando.
- O `PYTHONPATH` na fixture bastou: o pacote da fixture vence o instalado em modo editável. Sem fallback de `cwd` necessário (o `cwd` na fixture foi mantido por garantia).
- O `lint-imports` sai com 0 quando mantém e 1 quando quebra, e a saída traz `<contrato> BROKEN` e a aresta `a -> b`.
- `--no-cache` no teste: sem isso cada fixture ganha `.import_linter_cache`.

## Desvios
Nenhum.

## Evidência da revisão
Subagente de contexto novo. Sem achado bloqueante; `lint-imports` 2 kept, `pytest` 414 passed, ruff limpo, `uv lock --check` ok.
- Baixa, tratado: comentário do `PYTHONPATH` dizia "na frente" e o código substitui; corrigido. Cache em disco nas fixtures; `--no-cache`.
- Baixa, tratado depois: só boto3 e dlt tinham fixture; entrou `dominio_importa_demais_sdks` com os outros quatro SDKs, num subprocesso só.
- Baixa, não tratado: `lint-imports` vem do PATH (só `uv run pytest`, como na CI). Asserts dependem do texto da saída do import-linter 2.17, versão fixada.
- Checklist 4.7: itens 10 e 11 parciais (fixture de uma linha em outro arquivo; `assertIn` sem mensagem); 6, 13 e 15 não se aplicam.

## Decisões que viraram ADR ou correção
Pendente (issue `update_docs` filha): seção 5.2 das guidelines e linha "Negativas" da ADR 0019.

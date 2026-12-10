# Issue 150: chore: renomear infra/ para terraform/

Etapa: 00. Tarefa: sem tarefa `T#` (chore da pilha da #170). Data de abertura: 2026-11-27.

## Plano aprovado
- Renomear a pasta `infra/` para `terraform/` com `mv` (leva `.terraform/` e `plano.tfplan`, ignorados pelo git), sem mudança de comportamento: as chaves do estado no S3 não dependem da pasta.
- Trocar o caminho em `ops/ambiente.sh`, `ops/push-imagens.sh`, `ops/bootstrap-estado.sh`, `.dockerignore` e `.env.example`.
- `ci.yml` e os comentários dos `main.tf` não citam o caminho, e os `source` dos módulos são relativos: nada a mudar.
- `docs/` fica fora do PR: a linha 62 do ADR 0020 vai para uma issue filha `update_docs`.

## Desvios
- 2026-11-27: a issue lista `ci.yml` e os comentários dos `main.tf` no escopo, mas nenhum cita `infra/`. Motivo: conferido com `grep`; nada a mudar. Substitui: nenhuma tarefa.
- 2026-11-27: `.env.example` (linhas 18 e 20) não pôde ser editado pela IA (fora das permissões da sessão). Motivo: o desenvolvedor troca as duas linhas. Substitui: nenhuma tarefa.

## Evidência da revisão
Revisão por subagente (contexto novo, pedida pelo desenvolvedor, embora não exigida: a mudança não toca dado pessoal, contrato, reprocessamento, gate, dado real nem `docs/`): sem achado alto nem médio. Pedido atendido; o `grep` do repositório inteiro só deixa `.env.example:18` e `:20` (troca manual) e `docs/decisions/0020-…md:62` (filha `update_docs`), então o critério 1 só fecha com as duas. `.dockerignore` correto (nenhum Dockerfile copia a pasta), `source` dos módulos e `modules.json` relativos seguem válidos, os 22 arquivos versionados são idênticos ao HEAD, e os scripts mantêm o comportamento. Achados baixos, todos já conhecidos: os dois resíduos acima e um diretório vazio `terraform/envs/prod/.claude/.cc-writes/`, que o git ignora. Os gates abaixo o revisor não reexecutou.

Gates locais (2026-11-27): `terraform init -backend=false`, `validate` e `test` passam nos três ambientes (prod: 14 testes, teste: 6, snowflake: 17); `terraform fmt -check` sem diferença nos arquivos versionados; `uv run pytest`: 323 passaram; `gate_citacoes.py` ok; `gitleaks dir` sem achado nos caminhos versionados; `bash -n` ok nos três scripts. Não rodados: `terraform plan` e `apply` (AWS e Snowflake reais), que ficam com o desenvolvedor.

## Decisões que viraram ADR ou correção
- Caminho `infra/modules/...` na linha 62 do ADR 0020: issue filha `update_docs` da #150, aberta como sub-issue (#172), em PR empilhado sobre este.

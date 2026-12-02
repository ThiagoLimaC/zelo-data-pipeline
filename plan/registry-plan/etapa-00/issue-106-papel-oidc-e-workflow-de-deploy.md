# Issue 106: adicionar papel OIDC e workflow de deploy da CI

Etapa: 00. Tarefa: T8. Data de abertura: 2026-12-02.

## Plano aprovado
Plano aceito em plan mode em 2026-12-02, em três PRs a partir de `main`, na ordem A (`terraform/envs/ci` e matriz da CI), B (`deploy-homolog.yml`, `deploy-prod.yml`, `ops/gerar-tag.sh` e o workflow descartável de prova) e C (imagem por digest no módulo `airflow`, `ambiente.sh` interruptor puro). O B exige o A aplicado pelo desenvolvedor. Sem retry nem `timeout-minutes` por ora; `push-imagens.sh` fica como contingência. Decisões:
- Deploy da CI só com ECR: na homologação, a CI constrói as imagens e as envia a `homologacao-airflow` e `homologacao-tarefas`; em produção, depois da aprovação, copia o mesmo digest para `prod-airflow` e `prod-tarefas`, sem reconstruir. O Terraform segue dono das task definitions e dos serviços. Descartadas: a CI escrevendo a task definition com o serviço ligado (conflito com o Terraform e custo do ECS) e `terraform apply` na CI (papel amplo; fica como evolução, com permissions boundary).
- Aprovação de produção por tag `producao-<hash>`: o plano da conta é Free e o repositório é privado, então não há environment com revisor obrigatório. O papel de produção só é assumido por `ref:refs/tags/producao-*`, e o de homologação por `ref:refs/heads/main`. Migra para environment quando o repositório ficar público.
- O `sub` do token leva o prefixo imutável do repositório (`repo:<dono>@<id>/<repo>@<id>`), porque o repositório nasceu depois de 2026-07-15.
- Gatilho do deploy: push em `main` com `paths:` no YAML; tag da imagem `${GITHUB_SHA::12}`; a CI pula o envio quando a tag já existe no ECR.
- O Terraform escolhe a imagem por digest com `data "aws_ecr_image"` (`most_recent`), e a das tarefas pela mesma tag da do Airflow; `tag_imagem` fica como trava opcional. O `ambiente.sh` vira interruptor puro, sem tag nem ECR.
- Raiz nova `envs/ci` (estado `ci/terraform.tfstate`) com o provedor OIDC e os dois papéis, só de ECR por prefixo.
- Promoção por `docker pull`, `tag` e `push` do digest, com conferência de digest igual e idempotência por tag.
- Prova: `terraform test` com `mock_provider`; `simulate-principal-policy` local; workflow descartável de PR que passa só se a AWS negar; depois do merge, nenhum run de promoção e nenhum segredo no repositório.
- Actions só `checkout` e `configure-aws-credentials`, fixadas por sha; build e push em shell.

## Desvios
- Nenhum até agora.

## Evidência da revisão
PR A (2026-12-02), gate local: `terraform test` verde em `envs/ci` (9 runs), `envs/prod` (15), `envs/homologacao` (18), `envs/snowflake` (17), `modules/bucket-travado` (4) e `modules/fluxo` (2); `terraform fmt -check` limpo em `envs/ci` e `modules`; `gate_citacoes.py` sem achado; gitleaks sem vazamento; `uv run pytest` 335 passaram. O `terraform init` rodou offline com `-plugin-dir` do cache de `envs/prod` (o sandbox não abre rede). O `fmt` acusa `envs/snowflake/terraform.tfvars`, que já existia e é ignorado pelo git.
Revisão por subagente (contexto novo, pedido, código e segurança, política, checklist 4.7): trust e escopo de ECR corretos, sem `thumbprint_list` correto no provedor 6.x. Achados médios tratados: o teste só olhava `Statement[0]` e as ações só tinham de começar por `ecr:`; agora cada trust policy exige uma única declaração, `Effect`, `Action`, `Principal` e `Condition` por igualdade, e cada declaração de política é comparada por igualdade com o conjunto fechado de ações e recursos (o mutante `ecr:BatchDeleteImage` cai em 2 runs; `producao-*` virar `*` e `ecs:RunTask` também caem). Achados baixos tratados: `client_id_list` e `url` do provedor testados, default de `sub_prefixo` testado, casos sem id e com curinga na `validation`, lógica de ternário nos testes removida. Não tratado: a mensagem de falha do Terraform não mostra o valor obtido (limite do `error_message`).
Prova que cabe ao desenvolvedor: aplicar `envs/ci`, `simulate-principal-policy` e o workflow de prova de isolamento (PR B).

## Decisões que viraram ADR ou correção
- A registrar: a revisão da ADR 0016 (quarto estado, papel OIDC, evolução para `terraform apply` na CI) e a correção do trecho de deploy do documento de ambientes, que dizem "nova revisão da task definition", vão em issues de documentação próprias.

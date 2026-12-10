# Épico T8: Papel OIDC e workflow de deploy da CI

Etapa: 00. Tarefa: T8. Issue-mãe: nenhuma, etapa fechada antes do formato novo. Data de abertura: 2026-11-09.
Estado: concluído em 2026-12-03.

## Desvios
- 2026-11-09: a T8 entrou na etapa 0 ao fim da lista, que era imutável depois de aprovada. Motivo: a decisão da IaC mínima deixou o papel OIDC e o workflow de deploy para uma tarefa própria, depois da CI (T4). A seção da issue #105, abaixo, registra a inclusão.

## Issue #105: incluir a T8 (OIDC e deploy da CI) na etapa 0

Data de abertura: 2026-11-09. Inclusão da T8 na etapa.

### Plano aprovado
- Tópico da etapa 0 (v1.2): T8 ao fim da lista, com Pronto e Rastro; critério novo em "Pronto da etapa"; linha nova em "Componentes".
- ADR 0016 (v1.1), reescrita no lugar: o papel OIDC e o workflow de deploy passam a ser a T8, sem definir o conteúdo deles; revisão registrada em "Mais informações".
- Ambientes e operação (5.2): "issue própria" vira a T8.
- Plano global: justificativa do prazo com oito tarefas, folga de um dia e hipótese a medir; "Plano da etapa 0" cita a T8. Período mantido, de 2026-11-09 a 2026-11-20.
- Sem mudança: o security design (8.1) e a metodologia.
- Verificação: `python3 scripts/impacto.py` nos alvos alterados, `grep -rn` em `plan/`, gates de links e de citações e revisão cega com o pedido padrão de `docs/referencias-cruzadas.md`.
- Nada é criado na AWS e a IA não faz commit nem PR.

### Desvios
- 2026-11-09: a T8 (papel OIDC e workflow de deploy da CI) entra na lista da etapa 0, que era imutável. Muda o "Pronto da etapa" e aciona o disjuntor da metodologia. Motivo: a etapa 1 fica inviável sem a CI fazer o deploy, e a ADR 0016 deixava o workflow como issue própria. Substitui: nenhuma tarefa (inclusão ao fim da lista; a T8 executa depois da T4). A sessão curta de design exigida é a desta issue.

### Evidência da revisão
Revisão cega por subagente com o pedido padrão de `docs/referencias-cruzadas.md`. Um achado, corrigido: o tópico repetia o motivo do desvio, que a metodologia manda registrar só no diário; o trecho foi removido do tópico. Limite da leitura: o subagente não teve acesso ao corpo da issue (sem autenticação no sandbox) e tomou os critérios do `01-intencao.md` e do `02-design.md`. Decisão questionável, só para registro: a T8 fica depois da T7, que registra o tempo da etapa, e o texto não diz que a T7 espera a T8.

### Decisões que viraram ADR ou correção
- Papel OIDC e workflow de deploy como T8 da etapa 0: [ADR 0016](../../../docs/decisions/0016-adotar-terraform-como-iac-minima-da-v1.md#decisão), na versão 1.1.

## Issue #106: adicionar papel OIDC e workflow de deploy da CI

Data de abertura: 2026-12-02.

### Plano aprovado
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

### Desvios
- Nenhum até agora.

### Evidência da revisão
PR A (2026-12-02), gate local: `terraform test` verde em `envs/ci` (9 runs), `envs/prod` (15), `envs/homologacao` (18), `envs/snowflake` (17), `modules/bucket-travado` (4) e `modules/fluxo` (2); `terraform fmt -check` limpo em `envs/ci` e `modules`; `gate_citacoes.py` sem achado; gitleaks sem vazamento; `uv run pytest` 335 passaram. O `terraform init` rodou offline com `-plugin-dir` do cache de `envs/prod` (o sandbox não abre rede). O `fmt` acusa `envs/snowflake/terraform.tfvars`, que já existia e é ignorado pelo git.
Revisão por subagente (contexto novo, pedido, código e segurança, política, checklist 4.7): trust e escopo de ECR corretos, sem `thumbprint_list` correto no provedor 6.x. Achados médios tratados: o teste só olhava `Statement[0]` e as ações só tinham de começar por `ecr:`; agora cada trust policy exige uma única declaração, `Effect`, `Action`, `Principal` e `Condition` por igualdade, e cada declaração de política é comparada por igualdade com o conjunto fechado de ações e recursos (o mutante `ecr:BatchDeleteImage` cai em 2 runs; `producao-*` virar `*` e `ecs:RunTask` também caem). Achados baixos tratados: `client_id_list` e `url` do provedor testados, default de `sub_prefixo` testado, casos sem id e com curinga na `validation`, lógica de ternário nos testes removida. Não tratado: a mensagem de falha do Terraform não mostra o valor obtido (limite do `error_message`).
Prova feita pelo desenvolvedor (2026-12-02): `envs/ci` aplicado (5 criados) e a trust de `zelo-ci-homologacao` conferida com `get-role` (aud, sub do prefixo imutável com `refs/heads/main`, `StringEquals`, uma declaração). O `simulate-principal-policy` dá `explicitDeny` com `AllowedByOrganizations: false` para os dois papéis e também para o usuário do Terraform, que consegue enviar imagem: o simulador erra a parte da organização nessa conta (a conta-membro não lista as SCPs), então não serve de prova. O isolamento foi provado com `simulate-custom-policy` sobre a política embutida de cada papel, um repositório por vez: homologação `allowed` em `homologacao-*` (`PutImage` e `BatchGetImage`) e `implicitDeny` em `prod-*`; produção `allowed` de `BatchGetImage` em `homologacao-*`, `implicitDeny` de `PutImage` em `homologacao-*` e `allowed` em `prod-*`; `ecs:RunTask` `implicitDeny` nos dois. O `simulate-custom-policy` junta os repositórios numa linha por ação, então a conferência precisa ser por repositório.
PR B (2026-12-02), gate local: `shellcheck` limpo em `ops/gerar-tag.sh` e nos blocos `run` dos três workflows; YAML carregado com `yaml.safe_load` (sem `actionlint` instalado); `gate_citacoes.py` sem achado; gitleaks sem vazamento; `uv run pytest` 335 passaram. Nada rodou contra a AWS nem empurrou tag. Os shas das actions são os commits das tags `v7.0.1` (checkout) e `v6.3.2` (configure-aws-credentials), lidos com `gh api` no GitHub.
Decisão de implementação: a conta da AWS entra pela variável de repositório `AWS_ACCOUNT_ID` (não é segredo, e o repositório não guarda o id); o desenvolvedor a cria antes do primeiro run. A prova de isolamento não usa a action de credenciais: pede o token OIDC e chama `aws sts assume-role-with-web-identity`, para distinguir `AccessDenied` de outro erro.
Revisão por subagente (contexto novo, pedido, código e segurança, política): sem achado alto. Tratados: `gerar-tag.sh` agora confere a tag também no remoto; comentário do porquê em `promover`; o cabeçalho da prova diz o que ela não cobre (só o token de PR; não testa o cruzamento tag/main entre os papéis). Não tratados, para o desenvolvedor saber: (1) o digest preservado por `docker pull`, `tag` e `push` depende do armazenamento de imagens do runner; se divergir no primeiro run, a tag `prod-*` fica ocupada (imutável, e o papel não apaga) e a correção é apagar a imagem fora da CI, com `docker buildx imagetools create` como alternativa a avaliar; (2) o papel de produção é assumido pelo nome da tag, então quem cria tag `producao-*` em qualquer commit controla produção; (3) sem `concurrency`, duas execuções do mesmo hash fazem uma falhar no `PutImage` (falha segura); (4) `AccessDenied` também vem de papel inexistente ou conta errada. Prova R3 feita pelo desenvolvedor (2026-12-02): o `prova-isolamento` rodou verde num PR de teste e os dois papéis (`zelo-ci-homologacao` e `zelo-ci-producao`) responderam `AccessDenied` ao token de pull request. Prova R4 feita depois do merge do PR B (2026-12-03): o `deploy-homolog` rodou verde no push em `main` e enviou as duas imagens `23ab782807a1` a `homologacao-*`; o `deploy-prod` rodou verde na tag `producao-23ab782807a1` (primeiro uso real: o `sub` da tag assumiu `zelo-ci-producao`) e copiou os dois digests a `prod-*` com a conferência de digest igual (airflow `sha256:8238…0328`, tarefas `sha256:289a…f9a5`); `gh secret list` vazio; `gh run list --workflow deploy-prod.yml` com só esse run. O risco do `pull`, `tag` e `push` preservar o digest não se confirmou. Antes: o `sub` da tag `producao-*` só se prova com o teste real (o primeiro `git push` da tag).

PR C (2026-12-03), gate local: `terraform test` verde em `envs/prod` (15 runs), `envs/homologacao` (18), `envs/ci` (9), `modules/fluxo` (2) e `modules/bucket-travado` (4); `terraform fmt -check` limpo e `validate` verde em prod e homologação; `uv run pytest` 335 passaram; `shellcheck ops/*.sh` limpo; `gate_citacoes.py` sem achado; gitleaks sem vazamento. Nada rodou contra a AWS.
Decisões de implementação: o nome do repositório sai da URL (`split("/", url)[1]`), então os testes fixam `repository_url` com `override_resource`; o módulo ganhou o output `tag_das_imagens`, para o teste provar que a trava `tag_imagem` vence a imagem mais recente; a checagem de "uma tag só" é `postcondition` do data do Airflow (a `precondition` das tarefas vinha depois do `one()`). Dois arquivos fora dos sete, só `description` da variável `imagem` em `modules/extracao` e `modules/fluxo` (diziam "repositório e tag").
Revisão por subagente (contexto novo, pedido, código, política, checklist 4.7): sem achado alto. Tratados: precondition que não protegia (virou postcondition no data do Airflow), descrições e comentários desatualizados (`desired_count`, `airflow_servico_ligado`, mensagem de teste, `imagem` de extração e fluxo), cabeçalho do `ambiente.sh` que prometia falha no plano mesmo sem o ECR criado. Não tratados, para o desenvolvedor: (1) o `terraform test` não prova os argumentos dos data (`most_recent` x `image_tag`) nem a postcondition de duas tags, porque `override_data` os substitui e o Terraform não aceita `expect_failures` em data de módulo filho; só o `plan` real prova; (2) sem o pré-voo de imagem, `ligar` com o ECR ainda não criado adia a leitura para o apply, que falha no meio (NAT e RDS de prod já podem ter subido): rode `desligar` antes se o ECR não existir; (3) quem roda o Terraform precisa de `ecr:DescribeImages`; (4) `aws_ecr_image` com repositório vazio não é documentado: confirmar no `plan`. Documento desatualizado, para a issue `update_docs`: `ambientes-operacao-e-recuperacao.md` (trecho "nova revisão da task definition", já listado).

### Decisões que viraram ADR ou correção
- A registrar: a revisão da ADR 0016 (quarto estado, papel OIDC, evolução para `terraform apply` na CI) e a correção do trecho de deploy do documento de ambientes, que dizem "nova revisão da task definition", vão em issues de documentação próprias.

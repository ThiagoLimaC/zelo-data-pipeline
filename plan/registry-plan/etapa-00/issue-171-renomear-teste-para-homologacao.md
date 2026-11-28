# Issue 171: refactor: renomear o ambiente teste para homologacao

Etapa: 00. Tarefa: sem tarefa `T#` (refactor da pilha da #170). Data de abertura: 2026-11-27.

## Plano aprovado
- `mv terraform/envs/teste terraform/envs/homologacao`. A chave do estado vira `homologacao/terraform.tfstate`, `local.nome` e a tag `Ambiente` viram `homologacao`, e os testes `.tftest.hcl` trocam rótulos e mensagens. Nomes de bucket, usuário IAM, segredo e log derivam de `local.nome`.
- Raiz do Snowflake: módulo `teste` vira `homologacao` com `ambiente = "HOMOLOGACAO"`; `for_each` do remote state `["prod", "homologacao"]`; buckets `zelo-homologacao-*`; variáveis `chave_publica_dbt_homologacao` e `chaves_publicas_homologacao`; outputs e `tests/snowflake.tftest.hcl`.
- Módulos e `prod`: só descrições e comentários. `ops/ambiente.sh`: comentários e as chamadas `aplicar homologacao`.
- Destruir o `teste` antes de criar a `homologacao`: os dois usam os CIDRs 10.0.20.0/24 e 10.0.21.0/24 na VPC da produção e não coexistem. Descartado: trocar os CIDRs (muda a rede).
- Fora do escopo: a tarefa de teste da T9 (`tarefa-teste`, `teste_snowflake`, `ECS_TAREFA_TESTE`, `task_teste_snowflake`) e `docs/**` (filha `update_docs`).

## Roteiro da migração (executado pelo desenvolvedor em 2026-11-27)
Um script de execução única, não versionado, rodou os passos com plano e confirmação em cada um. A IA só o escreveu e rodou `bash -n` e `shellcheck`.
1. Antes: trocar à mão, no `terraform/envs/snowflake/terraform.tfvars` (ignorado), `chaves_publicas_teste` por `chaves_publicas_homologacao` e `chave_publica_dbt_teste` por `chave_publica_dbt_homologacao`; conferir o `.env.example`.
2. `destroy` do `teste` na AWS, com o código do commit `d6e170c` (`git archive` de `terraform/envs/teste` e `terraform/modules`, com o `terraform.tfvars` local copiado): 30 recursos destruídos.
3. `apply` da `homologacao` na AWS: 29 recursos criados.
4. `apply` do Snowflake: 88 destruídos (`ZELO_TESTE*`) e 88 criados (`ZELO_HOMOLOGACAO*`), lendo as chaves do estado da `homologacao` (por isso vem depois do passo 3).
5. Depois: regravar o valor do segredo `dbt-chave` da `homologacao`; `terraform plan` de `prod` sem alteração (com `nat_ligado`, `airflow_ligado` e `airflow_servico_ligado` iguais ao estado ligado, conforme `ops/ambiente.sh`).

## Desvios
- 2026-11-27: `terraform fmt -recursive terraform` também reformatou o `terraform/envs/snowflake/terraform.tfvars` local (só alinhamento, ignorado pelo git). Motivo: o `fmt` varre `.tfvars`. Substitui: nenhuma tarefa.

- 2026-11-27: a pedido do desenvolvedor, `ZELO_TESTE` vira `ZELO_HOMOLOGACAO` nas fixtures de `tests/adapters/test_mes_fechado_snowflake.py`, `test_quarentena_snowflake.py`, `test_checks_soda.py` e nos valores de `tests/tasks/test_task_teste_snowflake.py` (só os literais, a tarefa da T9 não muda). O `conftest.py` da raiz vai para `tests/conftest.py` (e o comentário do `pyproject.toml` acompanha). Motivo: pedido do desenvolvedor, fora do plano aceito. Substitui: nenhuma tarefa.

## Evidência da revisão
Revisão por subagente (contexto novo, obrigatória: o script age sobre dado real): sem achado alto nem médio. Pedido atendido, sem sobra de `teste` de ambiente em `terraform`, `ops` e `.github` e sem troca indevida da T9. A ordem destroy do `teste`, apply da `homologacao`, apply do Snowflake confere. Achados baixos tratados: comentário do NAT contraditório (removido), aviso de perda de dado, confirmação sempre exigida no destroy, hash completo do commit fixo, checagem dos nomes `*_teste` no `terraform.tfvars` do Snowflake antes do passo 3, acento da prosa em `ops/ambiente.sh`, comentários que só dizem o quê (cortados). `ZELO_TESTE` nas fixtures Python: tratado depois, a pedido (ver Desvios). O revisor não conseguiu ler o `.env.example` (troca manual do desenvolvedor).

Gates locais (2026-11-27): `terraform init -backend=false`, `validate` e `test` passam nas três raízes (prod: 14 testes, homologacao: 6, snowflake: 17); `terraform fmt -check -recursive` sem diferença; `bash -n` e `shellcheck` sem achado nos scripts de `ops/` e no script de migração; `uv run pytest`: 323 passaram (de novo depois de mover o `conftest.py` e renomear as fixtures); `gate_citacoes.py` ok; `gitleaks dir` sem achado. O `validate` do Snowflake avisa que `chaves_publicas_teste` do `terraform.tfvars` local não é declarada: é o resíduo da troca manual do passo 1. A IA não rodou `terraform plan` nem `apply`: o desenvolvedor aplicou a migração e conferiu `terraform plan` de `prod` ("No changes"). Em um plano de `prod` sem `-var`, o padrão (desligado) mostraria 47 destruições do que o `ops/ambiente.sh ligar` criou: não vem do código.

## Decisões que viraram ADR ou correção
- Nenhuma neste PR. A ADR 0016, o glossário, `docs/design/**` e o tópico da etapa 0 seguem para a filha `update_docs`.

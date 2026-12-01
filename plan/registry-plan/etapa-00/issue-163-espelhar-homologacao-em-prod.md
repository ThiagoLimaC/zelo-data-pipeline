# Issue 163: feat: espelhar o ambiente de teste no de prod

Etapa: 00. Tarefa: sem tarefa `T#` (feat da pilha da #170). Data de abertura: 2026-11-29.

## Plano aprovado
Quatro PRs empilhados (máximo de 10 commits cada): A retenção em dias (sem ambiente), B espelho da homologação, C roteiros em `ops/`, D rodar na CI os `terraform test` dos módulos. Este arquivo nasce no PR A; B, C e D o atualizam.

PR A:
- `bucket-travado`: variável `retencao_padrao_dias` (padrão nulo), exclusiva com `retencao_padrao_anos` por `validation`; saídas `retencao_padrao_dias`, `modo_retencao` e `versionamento`. Prod não muda. Descartado: converter prod para 1825 dias (diff no plan).
- `fluxo`: variável `retencao_dias` (padrão nulo) e `RETENCAO_DIAS` na tarefa do mês fechado só se não nula. Descartado: `RETENCAO_ANOS=5` explícito (muda a task definition de prod).
- Domínio e borda: `retencao_ate(agora, anos, dias)` em `mes_fechado.py`; `task_mes_fechado.py` lê `RETENCAO_DIAS` na borda.
- Testes: Python (domínio e tarefa) e `terraform test` dos dois módulos, que rodam à mão dentro de cada módulo (a CI não os roda).

PR B:
- `envs/homologacao/main.tf`: variáveis `airflow_ligado`, `airflow_servico_ligado`, `snowflake_conta` e `airflow_versao_senha_banco` com as `validation` de prod; os sete segredos de prod; módulos `airflow`, `extracao` e `fluxo` atrás de `airflow_ligado`, com o Snowflake `ZELO_HOMOLOGACAO*`; bruta e mês fechado em `bucket-travado` (bruta com `retencao_padrao_dias = local.retencao_dias`, 7; mês fechado sem retenção padrão); `retencao_dias = local.retencao_dias` no `fluxo`; saídas `airflow`, `fluxo` e `extracao`; cabeçalho atualizado.
- Testes: `object_lock.tftest.hcl` reescrito, `airflow.tftest.hcl` novo e `segredos.tftest.hcl` com os sete segredos.

## Desvios
- Nenhum no PR A.
- PR B: `tests/segredos.tftest.hcl` da homologação também mudou (não estava no escopo escrito): ele afirmava "só `dbt-chave`" e quebraria com os sete segredos.

## Evidência da revisão
PR A: revisão por subagente (contexto novo, obrigatória: a implementação cria testes e toca a trava do mês fechado), sem achado alto. Tratados: docstring de `retencao_ate` com 122 colunas, comentário dentro do `concat` do `fluxo` e asserção com `&&` no teste de Terraform. Descartados: `modo_retencao` constante (é o modo fixo do módulo), `required_version` (os ambientes já usam `~> 1.17`) e `OverflowError` com dias gigantes (fora de cenário). Checklist 4.7: 14 itens sim e o 15 não se aplica; o esperado do teste da tarefa usa `retencao_ate`, coberto por teste de domínio com data literal.

Gates locais (2026-11-29): `uv run pytest` 335 passaram; `ruff check` e `ruff format --check` sem achado; `terraform fmt` sem diferença nos arquivos tocados; `terraform test` em `prod` (14), `homologacao` (6), `bucket-travado` (4) e `fluxo` (2); `gitleaks dir` sem achado. A IA não rodou `terraform plan`: o desenvolvedor confirma que o de `prod` fica sem alteração.

PR B: revisão por subagente (contexto novo; obrigatória: testes novos e isolamento de ambiente), sem achado alto. Tratados: o isolamento não estava provado em `observabilidade` e `extracao` (agora o teste confere os grupos de log e os três buckets da extração), `length` nos `alltrue` sobre mapas, `description` da saída `airflow`, asserções redundantes removidas. Descartados: `modo_retencao` constante (a prova do Object Lock é `object_lock`); isolamento de `segredos`, `leitura_snowflake`, `escrita_snowflake` e `rede` (saídas de ARN vêm do mock e não provam nome; o prefixo vem de `local.nome`, já provado pelo `fluxo`, o `airflow` e os buckets). Fora do PR: `ops/ambiente.sh desligar` e o esvaziamento do ECR da homologação (PR C); `description` "(prod)" nos módulos (herança do PR A).
Gates locais do PR B (2026-11-29): `terraform test` em `homologacao` (17) e `prod` (14) passam; `terraform fmt` sem diferença nos arquivos tocados; `gitleaks dir` sem achado; mutações do revisor (`nome = "prod"`, retenção de 5 anos ou 1825 dias, bucket de prod no `fluxo`) derrubam os testes. A IA não rodou `terraform plan`: o dono confirma que o de `prod` fica sem alteração.

## Pendências de execução do dono (PR B)
- Se a homologação já foi aplicada com `bucket-simples`, trocar bruta e mês fechado para `bucket-travado` troca `object_lock_enabled` de falso para verdadeiro, o que recria o bucket (a conferir no `plan`), e o `prevent_destroy` aborta o plan. Antes do `apply`: esvaziar os dois buckets e removê-los do estado (`terraform state rm`) ou apagá-los à mão, e deixar o Terraform criá-los travados.

## Decisões que viraram ADR ou correção
- Nenhuma neste PR. A correção em `docs/` (ADR 0016; ambientes 4.1 e 6.2; custo; desfazer manual) segue para uma filha `update_docs`, só com o aval do desenvolvedor.

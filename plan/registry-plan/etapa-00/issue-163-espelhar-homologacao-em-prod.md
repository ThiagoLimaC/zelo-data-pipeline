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

PR C:
- `ops/ambiente.sh`: `ligar` mexe nos dois ambientes (prod fase 1, push, prod fase 2, homologação fase 1, push, homologação fase 2); `desligar` aplica a homologação e depois prod, ambos com `nat_ligado`, `airflow_ligado` e `airflow_servico_ligado` em falso; `esvaziar_ecr` recebe o ambiente (`<ambiente>-airflow` e `<ambiente>-tarefas`) e o gancho `ANTES_DO_APPLY` recebe o ambiente do apply. Descartado: escopo por argumento (aplicar um ambiente sem os `-var` derrubaria o Airflow dele).
- `ops/push-imagens.sh [prod|homologacao]` e `ops/airflow-ui.sh [prod|homologacao] [porta]`: ambiente padrão `prod`, saída lida de `terraform/envs/<ambiente>`, cluster `<ambiente>-airflow`; ambiente inválido sai com 2. A porta do `airflow-ui.sh` passou a ser o segundo argumento.
- `ops/rodar-fluxo-sintetico.sh <ambiente> AAAA-MM-DD`: senha em `AIRFLOW_SENHA_PROD` ou `AIRFLOW_SENHA_HOMOLOGACAO` no `.env`, sem reserva em `AIRFLOW_SENHA`; uso inválido sai com 2.

## Desvios
- Nenhum no PR A.
- PR B: `tests/segredos.tftest.hcl` da homologação também mudou (não estava no escopo escrito): ele afirmava "só `dbt-chave`" e quebraria com os sete segredos.
- PR C: nenhum desvio de escopo. Mudou a interface de `airflow-ui.sh` (a porta passou a ser o segundo argumento) e a senha de `rodar-fluxo-sintetico.sh` (sem reserva em `AIRFLOW_SENHA`), ambos previstos na decisão 4.

## Evidência da revisão
PR A: revisão por subagente (contexto novo, obrigatória: a implementação cria testes e toca a trava do mês fechado), sem achado alto. Tratados: docstring de `retencao_ate` com 122 colunas, comentário dentro do `concat` do `fluxo` e asserção com `&&` no teste de Terraform. Descartados: `modo_retencao` constante (é o modo fixo do módulo), `required_version` (os ambientes já usam `~> 1.17`) e `OverflowError` com dias gigantes (fora de cenário). Checklist 4.7: 14 itens sim e o 15 não se aplica; o esperado do teste da tarefa usa `retencao_ate`, coberto por teste de domínio com data literal.

Gates locais (2026-11-29): `uv run pytest` 335 passaram; `ruff check` e `ruff format --check` sem achado; `terraform fmt` sem diferença nos arquivos tocados; `terraform test` em `prod` (14), `homologacao` (6), `bucket-travado` (4) e `fluxo` (2); `gitleaks dir` sem achado. A IA não rodou `terraform plan`: o desenvolvedor confirma que o de `prod` fica sem alteração.

PR B: revisão por subagente (contexto novo; obrigatória: testes novos e isolamento de ambiente), sem achado alto. Tratados: o isolamento não estava provado em `observabilidade` e `extracao` (agora o teste confere os grupos de log e os três buckets da extração), `length` nos `alltrue` sobre mapas, `description` da saída `airflow`, asserções redundantes removidas. Descartados: `modo_retencao` constante (a prova do Object Lock é `object_lock`); isolamento de `segredos`, `leitura_snowflake`, `escrita_snowflake` e `rede` (saídas de ARN vêm do mock e não provam nome; o prefixo vem de `local.nome`, já provado pelo `fluxo`, o `airflow` e os buckets). Fora do PR: `ops/ambiente.sh desligar` e o esvaziamento do ECR da homologação (PR C); `description` "(prod)" nos módulos (herança do PR A).
Gates locais do PR B (2026-11-29): `terraform test` em `homologacao` (17) e `prod` (14) passam; `terraform fmt` sem diferença nos arquivos tocados; `gitleaks dir` sem achado; mutações do revisor (`nome = "prod"`, retenção de 5 anos ou 1825 dias, bucket de prod no `fluxo`) derrubam os testes. A IA não rodou `terraform plan`: o dono confirma que o de `prod` fica sem alteração.

PR C: revisão por subagente (contexto novo; obrigatória: o roteiro apaga imagens do ECR e liga e desliga ambientes), sem achado alto. O revisor só leu os arquivos (o sandbox dele falhou), então não rodou `bash -n` nem `shellcheck`. Confirmou: as fases de prod com os mesmos `-var` de antes; os `-var` da homologação batem com as variáveis dela; a validação do serviço vale nas duas fases; o desligar derruba a homologação antes do NAT de prod; `esvaziar_ecr` monta o nome só do literal do ambiente. Tratados: comentário de `ambiente.sh` que dizia que só prod validava a conta do Snowflake; cabeçalho de `rodar-fluxo-sintetico.sh` com linha longa e que dizia "5 anos" sem citar a homologação; argumento vazio virava `prod` em silêncio (`${1:-prod}` virou `${1-prod}` em `push-imagens.sh` e `airflow-ui.sh`). Descartados: `AIRFLOW_CLUSTER` sobrescreve o cluster (é o override documentado); `source .env` exporta as duas senhas aos processos filhos (já era assim com `AIRFLOW_SENHA`, e não aparece em `ps`); esvaziar o ECR antes do apply deixa o serviço sem imagem se o apply falhar (herdado de prod, e o `ligar` reenvia); seis confirmações no `ligar` (uma por apply, e `--sim` pula). Não verificado pelo revisor e nesta sessão: chamadores da assinatura antiga fora de `ops/` (o sandbox falhou e a busca fora dele foi negada); fica para o dono rodar o `grep` da seção de pendências. Não houve teste novo, então a checklist 4.7 não se aplica.
Gates locais do PR C (2026-11-30): `bash -n` nos quatro roteiros e `shellcheck ops/*.sh` sem achado; uso inválido sai com 2 em `push-imagens.sh`, `airflow-ui.sh` e `rodar-fluxo-sintetico.sh` (ambiente fora da lista, argumento vazio, ordem trocada, data inválida, argumento a menos ou a mais); `gitleaks dir` sem achado. A IA não executou nenhum roteiro contra a AWS nem `terraform plan`. Não há testes de `ops/` no projeto.

## Pendências de execução do dono (PR C)
- Mudança de interface: `ops/airflow-ui.sh 8081` (só a porta) agora sai com 2, porque o primeiro argumento é o ambiente (`ops/airflow-ui.sh prod 8081`); `ops/rodar-fluxo-sintetico.sh <data>` virou `<ambiente> <data>`; o `.env` precisa de `AIRFLOW_SENHA_PROD` e `AIRFLOW_SENHA_HOMOLOGACAO` (a `AIRFLOW_SENHA` solta deixa de valer). Rode o `grep` de chamadores fora de `docs/` e do diário: `grep -rnI -E "push-imagens|airflow-ui|rodar-fluxo-sintetico|AIRFLOW_SENHA|esvaziar_ecr" . --exclude-dir=.git --exclude-dir=docs`.
- Execução real, na ordem: `ops/ambiente.sh ligar` (seis applies, com `TF_VAR_snowflake_conta` no `.env` e os sete segredos de cada ambiente com valor), `ops/rodar-fluxo-sintetico.sh homologacao <último dia de um mês terminado>` até `success`, conferir os cinco objetos travados por 7 dias, apagar a `v1` com `--bypass-governance-retention`, repetir o mesmo mês, e `ops/ambiente.sh desligar`.

## Pendências de execução do dono (PR B)
- Se a homologação já foi aplicada com `bucket-simples`, trocar bruta e mês fechado para `bucket-travado` troca `object_lock_enabled` de falso para verdadeiro, o que recria o bucket (a conferir no `plan`), e o `prevent_destroy` aborta o plan. Antes do `apply`: esvaziar os dois buckets e removê-los do estado (`terraform state rm`) ou apagá-los à mão, e deixar o Terraform criá-los travados.

## Decisões que viraram ADR ou correção
- Nenhuma neste PR. A correção em `docs/` (ADR 0016; ambientes 4.1 e 6.2; custo; desfazer manual) segue para uma filha `update_docs`, só com o aval do desenvolvedor.

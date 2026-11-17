# Issue 129: adicionar Snowflake e orquestração com Airflow

Etapa: 00. Tarefa: T9. Data de abertura: 2026-11-17.

## Plano aprovado
- Dois PRs. PR A (este): Snowflake em Terraform (módulo `snowflake` e raiz `infra/envs/snowflake` com o `.terraform.lock.hcl`), `terraform test` com `mock_provider`, scripts SQL do `ti-25` e do `ti-26`, imagem do Airflow 3.3.2 com a DAG de teste, imagem e script da tarefa de teste com teste de unidade, e este diário. PR B: infraestrutura do Airflow na AWS (um serviço ECS Fargate com três contêineres, ECS Exec, dois ECR, segredos do teste), `terraform test`, checkbox da T9 e diário.
- Decisões: provedor `snowflakedb/snowflake` (2.23.0) em raiz própria, com estado `snowflake/terraform.tfstate` e credencial de bootstrap só por variável de ambiente; `ZELO_PROD` e `ZELO_TESTE` pelo mesmo módulo; warehouse XS por ambiente, `auto_suspend` de 60 s, nasce suspenso; um esquema por nível (`MART_N0`, `MART_N1`), mais `TRATADA` e `VERIFICACAO` (permanentes) e `QUARENTENA` (transiente, Time Travel 0, sem escrita do dbt); usuário de serviço do dbt só com par de chaves (a chave pública entra por variável, a privada e a passphrase ficam no segredo `<ambiente>-dbt-chave`); tarefa de teste em contêiner próprio, com a data pelo parâmetro `data` da DAG e a chave pelo bloco `secrets`.
- Gate local no sandbox, sem credencial: `terraform fmt -check -recursive`, `init -backend=false`, `validate`, `terraform test`, `pytest` e varredura de segredo.
- O desenvolvedor abre a conta do Snowflake, gera as chaves, roda `init -backend-config`, `plan` e `apply`, o build e o push das imagens, e os scripts `ti-25` e `ti-26` em dois casos.

## Desvios
- 2026-11-17: nomes dos esquemas `TRATADA`, `QUARENTENA` e `VERIFICACAO` e dos papéis `ZELO_<ambiente>_DBT`, `_LEITOR_N0` e `_LEITOR_N1` não estavam fechados no handoff nem nas ADRs (só "um esquema por nível" e `TRANSIENT` para a quarentena). Escolhidos na implementação, sem documento dono 🧭: o desenvolvedor confirma ou ajusta, e a issue de documentação filha da ADR 0016 pode fixá-los.
- 2026-11-17: o PR A tem 12 arquivos (12 commits), acima do limite de 10. O desenvolvedor aceitou o excesso em 2026-11-17. O handoff previa 12 arquivos sem contar o teste de unidade da tarefa (`tasks/tests/test_task_teste_snowflake.py`), que é arquivo próprio.
- 2026-11-17: o desenvolvedor vai excluir `infra/snowflake/verificacoes/` e o esquema `VERIFICACAO` (no módulo `snowflake` e no `terraform test`) no PR B, depois de rodar o `ti-25` e o `ti-26`. Eles existem só para essa verificação. Ao excluir, ajustar também as listas de esquemas dos asserts.
- Pendência, fora dos PRs: issue `documentation` filha da #129 para corrigir a ADR 0016 (Snowflake na IaC e raiz própria). Só se abre com o aval do desenvolvedor.

## Evidência dos gates
Terraform 1.17.0, provedor snowflakedb/snowflake 2.23.0, sem credencial, em 2026-11-17:
- `terraform fmt -check -recursive` em `infra/`: sem diferença.
- `init -backend=false`, `validate` em `envs/snowflake`, `envs/prod` e `envs/teste`: válidos. `.terraform.lock.hcl` gerado com `linux_amd64` e `darwin_arm64`.
- `terraform test` em `envs/snowflake`: 7 de 7 (bancos e warehouses, XS com suspensão de 60 s, esquemas por nível, quarentena transiente com retenção 0, usuário e papel do dbt, dbt sem escrita na quarentena, leitores só nos marts).
- `pytest` em `tasks/`: 6 de 6 (data ISO, variável ausente cita só o nome, chave decifrada para DER, só `SELECT CURRENT_VERSION()`, log sem a chave).
- Varredura de segredo (padrões de chave privada, `AKIA`, `password=`, `token=` e textos longos em base64) sobre os arquivos novos: um acerto, o `password=` da chamada `load_pem_private_key`, que é código e não valor.
- Versões conferidas em 2026-11-17: `apache-airflow` 3.3.2 (Python `>=3.10`, `!=3.15`) e `snowflake-connector-python` 5.2.0 no PyPI; atributos do provedor lidos nas páginas de `warehouse`, `schema`, `service_user`, `grant_privileges_to_account_role` e `grant_account_role` (via MCP do Terraform); `EcsRunTaskOperator` na documentação do provedor amazon.

## Evidência da revisão
Revisão cega por subagente de contexto novo, sobre a árvore de trabalho (13 achados, nenhum de segredo ou dado pessoal). Tratados no PR:
- Alto: o papel do dbt tinha escrita na `QUARENTENA`, contra "Quem não escreve" em camadas e modelo temporal. Corrigido: o dbt só escreve nos esquemas com `dbt = true`, e o `terraform test` prova que a quarentena fica de fora.
- Alto: os leitores N0 e N1 só liam tabelas. Corrigido: `SELECT` futuro em tabelas e visões do próprio mart, testado (só os quatro pares `nível-tipo`).
- Médio: o teste 3 do `ti-25` repetia o teste 1. Reescrito: dois `SELECT` separados na mesma transação de leitura, e depois a leitura das duas tabelas numa query só. A `VERIFICACAO` passou a ser permanente, para o `ti-25` usar tabela nativa permanente como o par real.
- Médio: o `ti-26` copiava colunas descartadas na borda, tinha volume abaixo da premissa e `RANDOM` sem semente. Corrigido: sem as colunas descartadas nem o CPF, 1,5 milhão de contratos e 6 parcelas cada, `RANDOM(42)` e datas fixas. O passo do limite de colunas só mostra que a criação não falha, porque o limite não tem número oficial lido.
- Médio: a DAG apontava para produção por padrão e `{{ ds }}` pode não existir em execução manual no Airflow 3. Corrigido: variáveis de ambiente obrigatórias (a DAG falha ao carregar sem elas) e parâmetro `data` obrigatório.
- Baixo: `cryptography` sem versão no Dockerfile. Corrigido com `==50.0.2`. O digest das imagens base fica para o PR B.
- Baixo: o `SYSADMIN` não era pai dos papéis. Corrigido. O `grant ... all` nas tabelas atuais saiu (o esquema nasce vazio, só vale o `future`).
- Baixo: sem asserts das concessões. Corrigido com dois `run` novos (7 de 7 no `terraform test`).
Não tratados, por escopo (pendências abertas):
- Médio: faltam as permissões da camada `stg` (`CREATE STAGE`, `CREATE EXTERNAL TABLE`, integração de armazenamento) e o esquema `int`, que dependem do desenho da leitura da bruta e do `generate_schema_name`. Escopo da T5 e da T6, sem decisão neste PR.
- Médio: o `ti-26` não usa o identificador substituto nem as colunas de versão do `int`, que não existem ainda. Refazer o passo quando o `int` existir (T5 ou T6).
- Baixo: `rsa_public_key_2` (rotação), network policy e resource monitor. Escopo do PR B ou de issue própria.
Decisão questionável, sem contar como defeito: o papel do Soda (só `INSERT` na quarentena) e o papel que elimina o HMAC não foram criados, porque a T9 não inclui o Soda nem a exclusão.

# Épico T9: Snowflake e orquestração

Etapa: 00. Tarefa: T9. Issue-mãe: nenhuma, etapa fechada antes do formato novo. Data de abertura: 2026-11-17.
Estado: concluído em 2026-12-07.

## Desvios
- 2026-11-15: a T3 (Redshift Serverless e orquestração) foi substituída pela T9 (Snowflake e orquestração), que ficou ao fim da lista, porque a lista era imutável depois de aprovada. Motivo: a troca do warehouse decidida na [ADR 0017](../../../docs/decisions/0017-adotar-o-snowflake-como-warehouse-e-organizar-marts-por-nivel.md#decisão).

## Issue #129: adicionar Snowflake e orquestração com Airflow

Data de abertura: 2026-11-17.

### Plano aprovado
- Dois PRs. PR A (este): Snowflake em Terraform (módulo `snowflake` e raiz `infra/envs/snowflake` com o `.terraform.lock.hcl`), `terraform test` com `mock_provider`, scripts SQL do `ti-25` e do `ti-26`, imagem do Airflow 3.3.2 com a DAG de teste, imagem e script da tarefa de teste com teste de unidade, e este diário. PR B: infraestrutura do Airflow na AWS (um serviço ECS Fargate com três contêineres, ECS Exec, dois ECR, segredos do teste), `terraform test`, checkbox da T9 e diário.
- Decisões: provedor `snowflakedb/snowflake` (2.23.0) em raiz própria, com estado `snowflake/terraform.tfstate` e credencial de bootstrap só por variável de ambiente; `ZELO_PROD` e `ZELO_TESTE` pelo mesmo módulo; warehouse XS por ambiente, `auto_suspend` de 60 s, nasce suspenso; um esquema por nível (`MART_N0`, `MART_N1`), mais `TRATADA` e `VERIFICACAO` (permanentes) e `QUARENTENA` (transiente, Time Travel 0, sem escrita do dbt); usuário de serviço do dbt só com par de chaves (a chave pública entra por variável, a privada e a passphrase ficam no segredo `<ambiente>-dbt-chave`); tarefa de teste em contêiner próprio, com a data pelo parâmetro `data` da DAG e a chave pelo bloco `secrets`.
- Gate local no sandbox, sem credencial: `terraform fmt -check -recursive`, `init -backend=false`, `validate`, `terraform test`, `pytest` e varredura de segredo.
- O desenvolvedor abre a conta do Snowflake, gera as chaves, roda `init -backend-config`, `plan` e `apply`, o build e o push das imagens, e os scripts `ti-25` e `ti-26` em dois casos.

### Desvios
- 2026-11-17: nomes dos esquemas `TRATADA`, `QUARENTENA` e `VERIFICACAO` e dos papéis `ZELO_<ambiente>_DBT`, `_LEITOR_N0` e `_LEITOR_N1` não estavam fechados no handoff nem nas ADRs (só "um esquema por nível" e `TRANSIENT` para a quarentena). Escolhidos na implementação, sem documento dono 🧭: o desenvolvedor confirma ou ajusta, e a issue de documentação filha da ADR 0016 pode fixá-los.
- 2026-11-17: o PR A tem 12 arquivos (12 commits), acima do limite de 10. O desenvolvedor aceitou o excesso em 2026-11-17. O handoff previa 12 arquivos sem contar o teste de unidade da tarefa (`tasks/tests/test_task_teste_snowflake.py`), que é arquivo próprio.
- 2026-11-17: o desenvolvedor vai excluir `infra/snowflake/verificacoes/` e o esquema `VERIFICACAO` (no módulo `snowflake` e no `terraform test`) no PR B, depois de rodar o `ti-25` e o `ti-26`. Eles existem só para essa verificação. Ao excluir, ajustar também as listas de esquemas dos asserts.
- Pendência, fora dos PRs: issue `documentation` filha da #129 para corrigir a ADR 0016 (Snowflake na IaC e raiz própria). Só se abre com o aval do desenvolvedor.

### Evidência dos gates
Terraform 1.17.0, provedor snowflakedb/snowflake 2.23.0, sem credencial, em 2026-11-17:
- `terraform fmt -check -recursive` em `infra/`: sem diferença.
- `init -backend=false`, `validate` em `envs/snowflake`, `envs/prod` e `envs/teste`: válidos. `.terraform.lock.hcl` gerado com `linux_amd64` e `darwin_arm64`.
- `terraform test` em `envs/snowflake`: 7 de 7 (bancos e warehouses, XS com suspensão de 60 s, esquemas por nível, quarentena transiente com retenção 0, usuário e papel do dbt, dbt sem escrita na quarentena, leitores só nos marts).
- `pytest` em `tasks/`: 6 de 6 (data ISO, variável ausente cita só o nome, chave decifrada para DER, só `SELECT CURRENT_VERSION()`, log sem a chave).
- Varredura de segredo (padrões de chave privada, `AKIA`, `password=`, `token=` e textos longos em base64) sobre os arquivos novos: um acerto, o `password=` da chamada `load_pem_private_key`, que é código e não valor.
- Versões conferidas em 2026-11-17: `apache-airflow` 3.3.2 (Python `>=3.10`, `!=3.15`) e `snowflake-connector-python` 5.2.0 no PyPI; atributos do provedor lidos nas páginas de `warehouse`, `schema`, `service_user`, `grant_privileges_to_account_role` e `grant_account_role` (via MCP do Terraform); `EcsRunTaskOperator` na documentação do provedor amazon.

### Evidência da revisão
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

### PR B: infraestrutura do Airflow na AWS

PR empilhado sobre o PR A (depende dele para a imagem do Airflow, a DAG e a tarefa de teste). Escopo: módulo `infra/modules/airflow`, módulo ligado em `infra/envs/prod` atrás de `airflow_ligado` (padrão `false`), segredo `dbt-chave` em `infra/envs/teste`, `terraform test` nos dois ambientes e checkbox da T9 no tópico da etapa 0.

#### Desvios do PR B
- 2026-11-17: o Airflow 3.3.2 exige o mesmo `jwt_secret` no scheduler e no API server (referência de configuração do Airflow 3.3.2, seção `[api_auth]`), e o handoff só previa os segredos `dbt-chave` e `airflow-banco-senha`. O desenvolvedor aprovou o terceiro segredo `airflow-jwt` em `envs/prod` (só o nome nasce no código, o valor entra fora dele).
- 2026-11-17: o Airflow 3.4.0 saiu em 2026-11-06 (PyPI), depois da ADR 0008, que fixa 3.3.2. O desenvolvedor manteve a 3.3.2. O provedor AWS 6.73.0 já é o mais recente no registro.
- 2026-11-17: o teste recebe só o segredo `dbt-chave` (o teste não tem Airflow), com janela de recuperação 0. O handoff diz "só os segredos", e li como os segredos que o teste usa 🧭.
- 2026-11-17: duas variáveis além do previsto em `envs/prod`: `airflow_servico_ligado` (o serviço só sobe depois do push das imagens, e exige NAT ligado) e `snowflake_conta` (o desenvolvedor informa depois de abrir a conta).
- Decisões sem documento dono 🧭: banco sem snapshot final nem proteção contra exclusão (os metadados se refazem reexecutando as DAGs); `db.t4g.micro` com 20 GB gp3 e PostgreSQL 17; backup de 1 dia (o primeiro `apply` com 7 dias falhou em 2026-11-17 com `FreeTierRestrictionError`, por limite do plano gratuito da conta; o valor máximo do plano não consta na documentação lida 🧭); imagens do ECR imutáveis, com as dez mais recentes.
- Issue `documentation` filha da #129, aberta em 2026-11-17 com o aval do desenvolvedor ([#131](https://github.com/ThiagoLimaC/zelo-data-pipeline/issues/131)): corrige a ADR 0016 (Snowflake na IaC e raiz própria) e fixa os nomes dos esquemas e papéis (PR A), o `airflow-jwt` e a regra da senha do banco. Falta ligá-la à #129 como sub-issue (o hook de limites bloqueia a escrita na API do GitHub, então é com o desenvolvedor).
- 2026-11-17: por pedido do desenvolvedor, a senha do banco passou a ter validador (`postcondition` no recurso efêmero: só letras e números, 16 caracteres ou mais, sem mostrar o valor) e a rotação foi exposta em `envs/prod` como `airflow_versao_senha_banco`.
- 2026-11-17, achado no primeiro `apply` real: as saídas `comando_do_scheduler` e `healthcheck_do_scheduler` do módulo `airflow` tomavam o contêiner `[0]`, mas depois do `apply` o provedor devolve os contêineres em ordem alfabética (`api-server`, `dag-processor`, `scheduler`), e o `api-server` não tem `healthCheck` (erro "Unsupported attribute"). O `terraform test` não pegou, porque o mock mantém a ordem do `jsonencode`. Corrigido: o scheduler passa a ser achado pelo nome (`local.scheduler`). Os recursos já estavam criados, e as saídas rodam depois do estado salvo. Substitui: a indexação por posição nessas duas saídas. As demais saídas com `[0]` leem o `ambiente`, igual nos três contêineres, ou a task definition de teste, de um contêiner só.
- 2026-11-17, achado no primeiro `apply` real: o RDS com `backup_retention_period = 7` falhou com `FreeTierRestrictionError` (plano gratuito da conta). Ajustado para 1 dia, ver a linha de decisões sem documento dono.

#### Verificações em ambiente real (2026-11-18, rodadas pelo desenvolvedor)
Conta e AWS reais, `ZELO_TESTE_DBT` e `ZELO_TESTE_XS`:
- DAG `teste_snowflake`: execução manual em `success`, cerca de 80 s. Log: "Snowflake respondeu, data de processamento 2026-11-17, versão 10.42.101". `--conf '{"data": ...}'` preenche `params.data`, e a tarefa Fargate autenticou com a chave do bloco `secrets`.
- `ti-09` (ECS Exec): funcionou no serviço `airflow`, `platformVersion` 1.4.0.
- `ti-25` (`ZELO_TESTE.VERIFICACAO`, duas abas), tudo como esperado:
  - Teste 1: com a transação de A aberta, a aba B lê contratos 0 e parcelas 0; depois do `COMMIT` de A, lê 1 e 2.
  - Teste 2: depois do `ROLLBACK` de A (c-2, p-3), a aba B lê 1 e 2; o `ROLLBACK` desfaz o par inteiro.
  - Teste 3: dois `SELECT` separados na mesma transação de leitura veem estados diferentes (contratos 1, depois parcelas 3, porque A commitou p-4 no meio); o risco do LLD seção 2.1 se confirma. O `JOIN` na mesma query vê estado consistente (contratos 2, parcelas 3). Conclusão: ler o par numa query só.
- `ti-26`:
  - Passo 1: X-Small, `STANDARD`, 1 cluster (mínimo e máximo 1), `auto_suspend` 60, `auto_resume` true, dono `ACCOUNTADMIN`, estado `SUSPENDED`.
  - Passo 2: `TI26_CONTRATOS` com 14 colunas e `TI26_PARCELAS` com 8, sem erro.
  - Passo 3: carga de 1.500.000 contratos (1,23 s) e 9.000.000 parcelas (4,2 s).
  - Passo 4: `JOIN` com agregação sobre as 9.000.000 parcelas em 523 ms (query_id `01c87eaa-0001-db62-0001-8092000311e6`), produto p1, 9.000.000 parcelas, devido 38244452861,04. Spill de 0 local e 0 remoto nas 10 últimas consultas do warehouse.
- Desvio: o SQL do passo 4 usa `INFORMATION_SCHEMA.QUERY_HISTORY_BY_SESSION` e falha com "invalid identifier 'BYTES_SPILLED_TO_LOCAL_STORAGE'". O spill foi medido por `SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY` filtrando `warehouse_name = 'ZELO_TESTE_XS'` (latência de até cerca de 45 min, a conferir na documentação). O script não foi corrigido, porque a pasta sai neste PR.
- Limpeza: as tabelas `ti25_*` e `ti26_*` foram apagadas.

Com isso os dois critérios de aceitação da issue estão atendidos. A pasta `infra/snowflake/verificacoes/` (os dois scripts) e o esquema `VERIFICACAO` (módulo `snowflake`, que fica com `TRATADA`, `MART_N0`, `MART_N1` e `QUARENTENA`) saíram neste PR; o `terraform test` de `snowflake` segue em 7 de 7, sem ajuste nos asserts. O docstring de `tasks/task_teste_snowflake.py` deixou de apontar para a pasta.

#### Evidência dos gates do PR B
Terraform 1.17.0, provedor `hashicorp/aws` 6.73.0, sem credencial, em 2026-11-17: `terraform fmt -check -recursive` sem diferença; `init -backend=false` e `validate` válidos em `prod`, `teste` e `snowflake`; `terraform test`: `prod` com `object_lock` e `airflow` (ligado, desligado, validações de `snowflake_conta`, de `airflow_ligado` e de `nat_ligado`, três contêineres, JWT e senha do banco pelo `secrets`, `dependsOn` do scheduler, healthcheck, chave do dbt só pelo `secrets`), `teste` 3 de 3 e `snowflake` 7 de 7; varredura de segredo sem acertos; `gate_citacoes.py` com saída 0; `lychee` offline sem erro; `impacto.py` sobre o tópico sem alvo citado alterado além da âncora da T9.

#### Evidência da revisão do PR B
Revisão cega por subagente de contexto novo, sobre a árvore de trabalho (13 achados, nenhum de segredo no estado). Tratados:
- Alto: o healthcheck do scheduler é processo à parte e não via a URL do banco exportada só no comando, então nunca ficaria saudável e travaria a subida. Corrigido: o healthcheck repete o `export`, e o `terraform test` prova isso. Para a sessão de ECS Exec vale o mesmo: o `export` é repetido na sessão (`airflow backfill create` roda contra o banco só depois dele).
- Médio: o `reattach` da DAG usa `ListTasks`. Concedido com a condição `ecs:cluster`.
- Médio: um papel de execução para o Airflow e para a tarefa de teste. Separado em dois: o do Airflow lê o banco e o JWT, o da tarefa lê só a `dbt-chave`, e o `PassRole` do Airflow cobre só o da tarefa. Quem escreve DAG ainda pode rodar `RunTask` com `containerOverrides` na tarefa de teste, o que é inerente ao desenho 🧭.
- Médio: sem NAT (padrão `false`) a tarefa não baixa a imagem nem lê segredo. `airflow_servico_ligado` passou a exigir `nat_ligado`.
- Médio: asserts fracos. Adicionados: JWT e senha do banco nos três contêineres, `dependsOn` HEALTHY, cinco `ECS_*` nos três contêineres, comando e healthcheck do scheduler, `SNOWFLAKE_*` da tarefa de teste, um papel de execução por task definition. Os mocks dão o mesmo ARN a todos os segredos, então o teste não distingue a troca entre eles (limite do mock).
- Médio: o serviço reiniciava sem fim com imagem ausente. Adicionado `deployment_circuit_breaker` (sem rollback, que exige uma implantação anterior).
- Baixo: `depends_on` do serviço nas políticas e na regra do banco; `runtime_platform` x86_64 explícito.
Não tratados, por escopo (pendências abertas):
- Baixo, tratado depois a pedido do desenvolvedor: a senha do banco precisa ser alfanumérica (vai na URL sem codificação). Validada por `postcondition` no recurso efêmero, e a versão da senha é exposta em `envs/prod`. A prova é parcial: com o mock de 8 caracteres o `terraform test` falhou com "Resource postcondition failed", mas o `terraform test` não aceita `expect_failures` sobre recurso efêmero de módulo, então não há caso de falha permanente no teste. Trocar a senha ainda não reinicia o serviço (reiniciar com `airflow_servico_ligado` em `false` e depois `true`).
- Baixo: o `SimpleAuthManager` do Airflow 3 imprime a senha do admin gerada no log do API server, que o CloudWatch retém por 5 anos. A interface não é exposta, e o gerenciador de autenticação fica para a issue do acesso das pessoas.
- Baixo: `AIRFLOW__CORE__FERNET_KEY` não definida (não há conexão nem variável cifrada hoje); ECR sem `force_delete` bloqueia o `destroy` com imagens; o segredo com janela de 7 dias em produção bloqueia recriar o mesmo nome; o grupo de segurança das tarefas é origem do banco, então outra tarefa futura nele alcança o RDS.

## Issue #199: chore: melhorar o ambiente.sh, o push-imagens.sh e fixar a senha do Airflow

Data de abertura: 2026-12-01. Sem tarefa `T#` no plano antigo (chore de operação do Airflow).

### Plano aprovado
Dois PRs empilhados (máximo de 10 commits cada): A em Terraform e B em `ops/`. Este arquivo nasce no PR A; o B o atualiza.

PR A:
- `terraform/modules/ecr/main.tf` (novo): repositórios `<nome>-airflow` e `<nome>-tarefas`, tags imutáveis, `scan_on_push`, ciclo de vida de 10 imagens e saída `repositorios`. Sempre ligado, fora do `count` do Airflow, para o `desligar` não levar as imagens. Descartado: reenviar a imagem a cada `ligar` e `put-image` entre repositórios.
- `terraform/modules/airflow/main.tf`: sai o ECR; entram `repositorios_ecr` e uma só `tag_imagem` sem default (substitui as duas tags). Segredo `airflow-senha` no papel de execução e só no `api-server`, cujo `command` grava `{"admin": "<senha>"}` em `/tmp` com `json.dumps` e exporta `AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_PASSWORDS_FILE`. Descartados: script na imagem e outro gerenciador de autenticação.
- `terraform/envs/{prod,homologacao}/main.tf`: módulo `ecr` fora do `count`; variável `tag_imagem` (nula, com `validation` exigindo valor com `airflow_ligado`); `segredos` passa de 7 a 8 nomes; a saída `airflow.repositorios` vem do módulo `ecr`.
- Testes (`terraform test`, sem credencial): `envs/*/tests/airflow.tftest.hcl` e `envs/homologacao/tests/segredos.tftest.hcl`.

PR B (ops): `ops/ambiente.sh`, `ops/push-imagens.sh` e `.env.example`, como no handoff de design.

### Desvios
- 2026-12-01: o módulo `airflow` ganha também `AIRFLOW__CORE__SIMPLE_AUTH_MANAGER_USERS=admin:admin` explícito, as saídas `comando_do_api_server` e `imagem_por_conteiner` (para os testes) e a saída `repositorios_ecr` sai do módulo (os ambientes leem do `ecr`). Motivo: tornar o usuário fixo explícito e dar aos testes o que provar, dentro das decisões 1 a 4 do handoff. Substitui: nenhuma tarefa.

### Evidência da revisão
Subagente de contexto novo, com a checklist de 15 critérios da seção 4.7 das guidelines. `terraform test`: prod 15 e homologação 18 passam; `terraform fmt -check` e gitleaks limpos.
- Alta: faltavam blocos `moved` do ECR (state com o Airflow ligado destruiria os repositórios). Tratado: `moved` do repositório e da política nos dois ambientes.
- Média: a asserção `valorficticiodeteste` nunca falharia. Tratado: trocada por asserção de que o comando lê `os.environ["AIRFLOW_SENHA_ADMIN"]` e não traz `AIRFLOW_SENHA_ADMIN=`.
- Média: sem teste de que o papel de execução do Airflow lê `airflow-senha`. Tratado: saída `segredos_por_papel_de_execucao` e asserção nos dois ambientes.
- Baixa: comentários falsos sobre o ECR atrás de interruptor (`main.tf` dos dois ambientes) e `description` nas duas saídas novas. Tratados. Não tratado: cabeçalho do módulo `ecr` cita a issue (comentário de código, não `docs/`).
- Checklist: itens 9 (várias asserções num `run`, justificado pelo custo do plano com o Airflow ligado), 7 e 11 parciais; 13 e 15 não se aplicam a teste de Terraform; os demais sim.
- Fora do PR A, para o B: `ops/push-imagens.sh` (`TAG="v1"` e comentário das tags), `ops/ambiente.sh` (`esvaziar_ecr`, falta `-var=tag_imagem`). Entre o merge do A e o do B o `ligar` antigo falha pela `validation`.

### PR B (ops)
- `ops/ambiente.sh`: interruptor puro (sai `esvaziar_ecr`, o build e a fase 1 com serviço em 0), pré-voo nos dois ambientes (imagem da tag e `airflow-senha` com versão corrente, sem ler o valor), `-var=tag_imagem`, painel, cabeçalho `[n/N]`, texto por ação, resumo do plano por `terraform show -json` e `jq`, aviso de estado parcial se um apply falha depois de outro ter aplicado.
- `ops/push-imagens.sh`: tag pelo hash de 12, aborta com árvore suja, build uma vez e envio a um ou aos dois ambientes, pula o que existe, até 3 tentativas só no push, resumo final.
- `.env.example`: pendente do conteúdo atual do arquivo (a IA não o lê).
- Verificação: `bash -n` e `shellcheck` limpos; `gitleaks` limpo; resumo do plano e retry do push testados com fixtures e dublês de `docker`/`aws`, sem chamar a conta.
- Revisão por subagente de contexto novo (sem testes Python novos). Tratados: retry do push sem conferir o ECR (a tag é imutável; agora confere se a imagem chegou antes de repetir), falso alarme de substituição de task definition e serviço no `ligar` com tag nova, teto da espera depois do jitter, aviso de estado parcial, `umask 077`, cabeçalho do reenvio e da reexecução. Não tratados por decisão: `--sim` não aborta com destruição inesperada (o handoff manda pular só a pergunta), resumo parcial em falha de build, valor vazio no segredo (o pré-voo não lê valor). Fora do PR B: comentário do `terraform/envs/homologacao/main.tf` cita a issue por número (PR A).

### Decisões que viraram ADR ou correção
- Nenhuma neste PR. A atualização dos documentos (ECR mantido no `desligar`, oito segredos, linha de ECR na tabela de custo) vai numa issue `update_docs` filha da 199.

## Issue #207: chore: ajustar as skills e as regras de processo achadas na #199

Data de abertura: 2026-12-01. Sem tarefa `T#` no plano antigo (manutenção de processo).

### Plano aprovado
Um PR, Effort low. Nada em `docs/` muda.
- `.claude/skills/cod-implementation-workflow/SKILL.md`: Etapa 1, nível 2, passa a exigir as engineering guidelines inteiras e os `docs/` da task antes da primeira pergunta; Etapa 4 ganha a política "sem número de issue no código nem em comentário"; Etapa 6, bloco 3, ganha o item verificável equivalente; nova seção de lista de tarefas (`update_plan` com `{"advance": true}` a cada etapa concluída e `wrap_up` ao fim).
- `plan/prompt.md` (1.6): seção 2 inclui guidelines e `docs/` da task; passo 3 aponta para o novo item.
- `CLAUDE.md`: uma linha em "Ao abrir uma sessão de issue" e uma em "Ao escrever código".
- `terraform/envs/{homologacao,prod}/main.tf`: sai `(issue 199)` do comentário do módulo `ecr`.

### Decisões
- **Causa da lista de tarefas parada: a sessão, não a ferramenta.** Nos transcripts da #199, o design só tinha a lista inicial, o PR A teve 1 `advance`, e o PR B teve 1 `advance` e 1 `done`/`start`. A skill passa a exigir `advance` a cada etapa. Sem feedback à Anthropic.
- **Sem gate para número de issue no código.** Um `grep` de `#N` dá falso positivo em URL e em hash, e o gate exigiria uma issue `update_docs` para a tabela da seção 5.2 das engineering guidelines. A regra fica na política da Etapa 4 da skill e no item verificável da revisão.
- **Design lê a documentação antes de perguntar.** Guidelines inteiras e os `docs/` da task, sempre.

### Desvios
Nenhum.

### Evidência da revisão
Subagente de contexto novo. Sem achado de severidade alta. `gate_citacoes`, links (lychee offline), pytest (335), ruff, `terraform test` (prod 15 e homologação 18) e `impacto.py` (âncoras `leitura-obrigatoria` e `fluxo-da-tarefa` intactas) passam. `terraform fmt -check` só aponta `envs/snowflake/terraform.tfvars`, que este PR não toca.
- Média: a linha nova do `CLAUDE.md` citava a skill por link sem âncora. Tratado: passou a apontar `plan/prompt.md#fluxo-da-tarefa`.
- Baixa: o item 7 da seção 2 do `plan/prompt.md` deixava "e só eles" ambíguo. Tratado: dividido em itens 7 (guidelines) e 8 (`docs/` do Rastro).
- Baixa, não tratado: a seção "Lista de tarefas" fica fora da numeração das etapas (vale para a sessão toda, de propósito).

### Decisões que viraram ADR ou correção
Nenhuma.

## Issue #162: refactor: remover o ENTRYPOINT padrão da imagem das tarefas

Data de abertura: 2026-12-07. Sem tarefa `T#` no plano antigo (refactor, resíduo da T9).

### Plano aprovado
- `ler_data` e `chave_privada_der` ficam copiadas em `task_qualidade.py`, `task_elimina_hmac.py` e `task_mes_fechado.py` (`task_extracao.py` já tem a própria `ler_data`); `tests/ambiente_real/conftest.py` importa `chave_privada_der` de `task_qualidade`.
- `git mv` da tarefa de teste da T9, do teste dela e da DAG `teste_snowflake` para `deprecated/` (espelhando `tasks/`, `tests/tasks/` e `airflow/dags/`); `exclude = ["deprecated"]` no ruff; o pytest já não coleta (`testpaths`).
- `tasks/Dockerfile` sem `ENTRYPOINT`.
- Terraform, módulo `airflow`: sai a task definition da T9, o papel de execução, o `RunTask` e o `PassRole` dela, `ECS_TAREFA_TESTE`, os outputs `familia_tarefa_teste` e `tarefa_teste_*`, as variáveis `snowflake_*` e a exigência de `dbt-chave`. `envs/{prod,homologacao}` e os testes acompanham. `modules/extracao` ganha o output `entrypoint`, e um `terraform test` por ambiente afirma o `entryPoint` das 5 task definitions da imagem das tarefas (a do Airflow usa a imagem oficial e só tem `command`).

### Desvios
- 2026-12-07: a issue mandava extrair as duas funções para um módulo comum em `tasks/`; o comentário do desenvolvedor na issue trocou isso por uma cópia em cada task. Motivo: decisão do desenvolvedor, que vence o escopo escrito. Substitui: o primeiro item do escopo da issue.
- 2026-12-07: o mock `aws_ecs_task_definition` dos dois `airflow.tftest.hcl` saiu, porque só alimentava o `arn_without_revision` da T9. Os asserts de `tarefa_teste_*` saíram junto; o isolamento da homologação segue coberto pelos asserts do `fluxo`. Motivo: sem a task definition da T9 nada os alimenta. Substitui: nenhuma tarefa.

- 2026-12-07: a pedido do desenvolvedor, `ops/gerar-tag.sh` aceita o hash completo do commit e usa os 12 primeiros. Motivo: pedido fora do plano aceito; o `shellcheck` passa, e a revisão por subagente não viu essa mudança. Substitui: nenhuma tarefa.

### Evidência da revisão
Revisão por subagente (contexto novo, obrigatória: toca teste, gate e infraestrutura): sem achado alto. Pedido atendido nos cinco critérios, sem referência órfã à tarefa de teste e com a policy do IAM do Airflow ainda cobrindo as tarefas do fluxo. Tratados: dois comentários falsos do `pyproject.toml` (`cryptography` e conector do Snowflake ainda diziam "tarefa de teste") e linhas em branco duplas nos dois `airflow.tftest.hcl`. Checklist dos testes: sem "não" que reprove; o literal do `entryPoint` da extração vem da especificação, e o `length == 4` do fluxo obriga a atualizar o teste quando entrar tarefa nova. O isolamento do Snowflake por ambiente, que saía do output removido, segue nos asserts do `fluxo` em `envs/*/tests/airflow.tftest.hcl`.

Gates locais (2026-12-07): `uv run pytest` 413 passaram e 26 pulados (os de `ambiente_real`); `ruff check` e `ruff format --check` sem achado; `lint-imports` 2 contratos mantidos; `terraform fmt -check -recursive` sem diferença; `terraform validate` e `terraform test` passam em `envs/prod` e `envs/homologacao` (15 e 18 testes) e em `modules/fluxo`; grep sem `task_teste_snowflake`, `ECS_TAREFA_TESTE`, `tarefa_teste` nem `familia_teste` fora de `deprecated/` e dos diários. A IA não rodou `terraform apply`, nem `plan` contra a AWS. Do desenvolvedor: `terraform apply` (a task definition da T9 sai), imagem nova pela CI e conferir que a DAG `teste_snowflake` some do Airflow.

### Decisões que viraram ADR ou correção
- Nenhuma neste PR. `docs/` não cita a tarefa de teste pelo nome (só figuras citam "T9"), então não há issue `update_docs`.

# Issue 101: feat: adicionar fluxo sintético da borda ao mês fechado

Etapa: 00. Tarefa: T5. Data de abertura: 2026-11-21.

## Plano aprovado
Plano aceito em plan mode em 2026-11-21, com 6 PRs empilhados por camada (A a F), merge no fim e `Closes #101` só no F. O desenho completo está no handoff de design da issue (pasta não rastreada `issue-101-fluxo-sintetico/`, fora do `git add`).

- A: ligar e desligar o ambiente pago (`ops/ambiente.sh`, `ops/push-imagens.sh`, este diário).
- B: contrato ODCS, gerador, mascaramento e qualidade (lógica pura).
- C: extração e camada bruta (dlt atrás da porta, Parquet no S3, imagem, bucket do mapa de identificadores).
- D: tabela externa, Soda, quarentena e papéis `_QUALIDADE` e `_ELIMINA_HMAC`.
- E: dbt (`stg`, `int_contrato_parcelas`, `mart_n0_contratos`), sem SCD2.
- F: mês fechado (`COPY INTO`, Object Lock, comparação com diferença zero), DAG completa, `ops/rodar-fluxo-sintetico.sh` e o `[x]` da T5.

### PR A (esta entrega)
- `ops/ambiente.sh ligar|desligar [--sim]`: `ligar` em duas fases (prod com NAT e `airflow_ligado=true`, serviço em 0; push das imagens; serviço em 1; depois `teste` com NAT). `desligar` na ordem inversa. Confirmação `s/N` antes de cada apply, com o plano à vista. O `.env` entra por `source` em tempo de execução, e o bucket do estado vem de `sts`.
- `ops/push-imagens.sh`: login no ECR, build e push de `airflow/Dockerfile` (contexto `airflow/`) e `tasks/Dockerfile` (contexto `tasks/`), tag `v1`, plataforma `linux/amd64`.
- Sem TDD (script de operação). A execução real é do desenvolvedor.

### PR B (lógica pura da borda)
- `contracts/zelo_sintetico.odcs.yaml` (par `contratos` + `parcelas`), `src/zelo_pipeline/` em hexagonal (decisão 13 do handoff): `domain/` (`contrato`, `mascaramento`, `qualidade`), `ports/` (`LeitorDeLote`, `MapaDeIdentificadores`, ABC) e `adapters/` (`gerador_sintetico`, `mapa_em_memoria`), com testes em `tests/domain/`, `tests/adapters/` e `tests/integration/`. `[build-system]` com `uv_build==0.13.9` (PyPI, 2026-11-22) e distribuição `zelo-pipeline`. Dependências no grupo `contrato` (`polars==2.1.0`, `pandera[polars]==0.36.0`, `pyyaml==6.0.4`, lidas no PyPI em 2026-11-21), incluído em `default-groups`.
- TDD em contrato, mascaramento e qualidade/limite; sem TDD no gerador e no canário, que entrou depois do fluxo pronto.

### PR C (extração e camada bruta)
- `src/zelo_pipeline/`: porta `GravadorDeParticao`, adaptadores `extrator_dlt` (dlt, Parquet no S3), `gravador_em_memoria` e `mapa_s3` (mapa em Parquet, cliente `boto3` injetado). `tasks/task_extracao.py` valida o contrato de todas as tabelas, mascara, e grava a bruta e `rejeitados/` por duas instâncias da porta. Qualidade fora da tarefa (Soda, PR D).
- HMAC só em `rejeitados/` (bucket sem Object Lock, expiração de 60 dias), chave no segredo `hmac-chave`. A bruta nunca recebe HMAC nem CPF.
- `tasks/Dockerfile` com contexto na raiz (`uv sync --frozen` do `uv.lock`, grupos `contrato` e `extracao`), `.dockerignore`, e `ops/push-imagens.sh` com `.` no contexto das tarefas. Grupo `extracao`: `dlt[filesystem]==1.32.0`, `boto3==1.43.117` (a versão que o aiobotocore do s3fs aceita), `pyarrow==26.0.1`, lidos no PyPI em 2026-11-23.
- Terraform: `modules/extracao` (task definition, papel de execução com só `hmac-chave`, papel da tarefa com S3 mínimo), buckets `mapa` e `rejeitados` em prod e teste, output `imagem_tarefas` no módulo `airflow`.

### PR D (tabela externa, Soda e quarentena)
- `src/zelo_pipeline/`: portas `MedidorDeQualidade` e `Quarentena`; adaptadores `checks_soda` (conversor ODCS para o `failed_rows` do Soda e o SQL das regras, a partir de `regras_padrao`), `medidor_soda` (Soda Core v4 com `soda-snowflake`) e `quarentena_snowflake` (`DELETE` da partição e `INSERT ... SELECT` sobre as tabelas externas, numa transação). `tasks/task_qualidade.py` atualiza a partição, mede e refaz a quarentena. Funções novas `contrato.colunas` e `mascaramento.colunas_publicadas`.
- Grupo `qualidade`: `soda-core==4.31.0`, `soda-snowflake==4.31.0`, `snowflake-connector-python==5.2.0` (PyPI, 2026-11-23). Sem `[tool.uv] conflicts`: o lock resolve sem conflito. O conector saiu do `pip install` do `tasks/Dockerfile` e entra pelo lock.
- Terraform: `modules/snowflake` ganha integração de storage, dois stages, tabelas externas `BRUTA_<TABELA>` e `REJEITADOS_<TABELA>` na `TRATADA`, tabelas da `QUARENTENA` e os papéis `_QUALIDADE` e `_ELIMINA_HMAC`; colunas lidas do ODCS por `yamldecode`. Módulo novo `modules/leitura-snowflake` (papel IAM) ligado em `envs/prod` e `envs/teste`.

## Desvios
- 2026-11-23 (PR C): o PR passa de 10 arquivos (cerca de 20), aceito pelo desenvolvedor na decisão de design (como em #129 e #100). Substitui: nada.
- 2026-11-23 (PR C): a chave, na bruta e nos rejeitados, é `dlt/<tabela>/data=AAAA-MM-DD/lote.parquet`: o dlt sempre antepõe a pasta do dataset (não dá para tirá-la, testado), e o nome `dlt` evita repetir o do bucket. Ele grava ali `_dlt_loads`, `_dlt_version`, `_dlt_pipeline_state` e `init`, que ficam retidos pelo Object Lock; o Soda do PR D filtra por prefixo de tabela. Substitui: o formato `<tabela>/data=...` da decisão de design.
- 2026-11-23 (PR C): o teste do Terraform da extração entrou em `airflow.tftest.hcl` e `object_lock.tftest.hcl`, e não em arquivo novo, porque o hook de limites barra o literal de segredo do mock do Airflow.
- 2026-11-23 (PR C): o HMAC passa a viver em `rejeitados/` (S3, 60 dias), e não na quarentena do Snowflake como o HLD, o security design 4.4 e o glossário dizem. Fica a issue `update_docs` filha, a propor ao desenvolvedor.
- 2026-11-23 (PR C): o lote vazio não é gravado (o dlt não escreve lote vazio), então reexecutar uma data cuja saída virou vazia deixa a partição antiga. Não ocorre com o gerador de semente fixa.

- 2026-11-23 (PR D): o PR passa de 10 arquivos (cerca de 22), aceito pelo desenvolvedor ("seguir em um PR"), como no PR C. Substitui: a divisão em D1 e D2 proposta pela sessão.
- 2026-11-23 (PR D): as tabelas externas ficam na `TRATADA` (nomes `BRUTA_<TABELA>` e `REJEITADOS_<TABELA>`), porque o `_QUALIDADE` lê a `TRATADA` (decisão 9); o design não dizia o esquema. A sessão assumiu e registra. Substitui: nada.
- 2026-11-23 (PR D): o `_QUALIDADE` recebe `INSERT`, `DELETE` e `SELECT` na quarentena, e não só `INSERT` como a ADR 0012 diz: reexecutar a data apaga a partição da tabela e insere de novo, numa transação, para a quarentena acompanhar a partição regravada. É a pergunta do ti-35 sobre o privilégio. Substitui: a frase "só inserção" da ADR 0012.
- 2026-11-23 (PR D): o `_ELIMINA_HMAC` recebe `UPDATE` e `SELECT` na tabela inteira: o Snowflake não tem `UPDATE` por coluna. Limitar à coluna do HMAC fica com o código do PR F (ou com um procedimento do dono). Substitui: "UPDATE só na coluna do HMAC" da decisão 9.
- 2026-11-23 (PR D): o `_QUALIDADE` é dono das tabelas externas (`GRANT OWNERSHIP`), porque o `ALTER EXTERNAL TABLE ... REFRESH` exige ser dono (documentação do Snowflake). Substitui: nada.
- 2026-11-23 (PR D): o Soda mede só as regras da bruta com `failed_rows` (expressão SQL); a regra `cpf_formato_valido` não entra, porque o CPF malformado nunca chega à bruta e vai direto de `rejeitados/` para a quarentena. Substitui: nada.
- 2026-11-23 (PR D): `snowflake_external_table` e `snowflake_table` são recursos em prévia no provedor 2.23.0 e só criam com `preview_features_enabled` no provedor. O `plan` não acusa, só o `apply` (achado na primeira execução do desenvolvedor). `envs/snowflake` passou a listar os dois. Substitui: nada.
- 2026-11-23 (PR D): o papel IAM de leitura só existe com o usuário IAM e o ID externo da integração, que nascem no Snowflake. Passados por `-var`, o `ambiente.sh` (que não os passa) destruiria o papel no próximo `ligar` ou `desligar`. O script descartável grava `terraform.tfvars` (ignorado pelo git) por ambiente para o papel sobreviver. A persistência definitiva fica para o PR F. Substitui: nada.
- 2026-11-23 (PR D): o usuário de serviço do Soda, o segredo dele e a task definition da tarefa de qualidade não entram: ficam para o PR F, com a DAG. A tarefa lê `QUALIDADE_CHAVE_PEM` e `QUALIDADE_CHAVE_PASSPHRASE` do ambiente.
- 2026-11-23 (PR D): sem `CREATE STAGE` nem `EXTERNAL TABLE` para o `_DBT`: o Terraform (papel de bootstrap) cria a integração, os stages e as tabelas externas. O `SELECT` do dbt nas externas entra no PR E.

## Pontos em aberto do PR D (não verificados)
- ti-32, real: a tabela externa lê só a versão atual sobre bucket com versionamento e Object Lock? Teste do desenvolvedor, não rodado.
- Teste real do PR D, do desenvolvedor, depois dos dois `apply` (Snowflake com `conta_aws`, depois as raízes AWS com o `integracao_s3`) e com uma partição sintética no S3 de teste, rodando `task_qualidade --data`: a tabela externa enxerga o arquivo regravado depois do `REFRESH 'data=AAAA-MM-DD/'`; `COUNT(DISTINCT HASH)` e `::DATE` sobre o `VALUE` do Parquet; `GRANT OWNERSHIP` das externas para o `_QUALIDADE`; reexecutar a data deixa a mesma contagem na quarentena e a partição corrigida a limpa (M1); a contagem por regra no Snowflake bate com a do Polars (M4). Não rodado.
- Nada de Snowflake, Soda nem AWS rodou: o contrato do Soda só foi validado pelo analisador do Soda (sem conexão), e o SQL só contra um cursor falso. Falta confirmar no real: o `COUNT(DISTINCT HASH(...)) OVER` da chave conflitante, o `REFRESH` por subcaminho (`data=AAAA-MM-DD/`), o `::DATE` sobre Parquet em `VALUE`, a retenção 0 das tabelas e o `GRANT OWNERSHIP` das externas.
- Aplicar em duas voltas: o apply de `infra/envs/snowflake` com `conta_aws` cria a integração e devolve `integracao_s3` (usuário IAM e ID externo); o desenvolvedor os passa às raízes `prod` e `teste` (`snowflake_usuario_iam_arn`, `snowflake_id_externo`) para o papel IAM nascer. O refresh só funciona depois disso.
- Os nomes `BRUTA_`, `REJEITADOS_`, `QUARENTENA.<TABELA>` e as colunas existem em Python e em HCL; os testes conferem as colunas (`snowflake.tftest.hcl` e `test_mascaramento.py`), mas nada liga os dois lados.
- ti-11 (níveis de aviso e erro no Core): o `failed_rows` usa o limiar padrão (falha com qualquer registro); aviso e erro por limite ficam para o fechamento mensal (PR F).

## Pontos em aberto do PR C (não verificados)
- O IAM do dlt no S3 (listagem por prefixo, `DeleteObject` em `_dlt_*`) só foi exercitado em pasta local: o primeiro run real pode dar 403 (falha fechada).
- O mapa agora grava com escrita condicional (`IfMatch` no ETag, `IfNoneMatch=*` na criação) e refaz até 5 vezes em conflito; só testado com cliente falso, nunca contra o S3 real.
- O dlt e o s3fs têm retry próprio, além do do `boto3`: a regra 13 pede uma camada só. Pesquisa aberta na #156, que decide se o PR C muda ou não.
- O mapa e `rejeitados` dependem da criptografia padrão do S3 e do IAM de identidade, sem política de bucket. Aberto na #155.
- 2026-11-22 (PR B): o pacote passa de 10 arquivos (cerca de 19, com os quatro `__init__.py` e o teste de integração) pelo layout da decisão 13; a divisão do PR fica para o desenvolvedor.
- 2026-11-21 (PR B): a constante do CPF canário fica em `tests/domain/test_mascaramento.py`, e não em `tests/fixtures/` como a decisão 8 dizia, para não passar de 10 arquivos. Substitui: nada.
- 2026-11-21 (PR B): `qualidade.py` deduplica a duplicata exata e envia a conflitante à quarentena em Python (o handoff só lista o defeito plantado). O `int` do PR E e o Soda do PR D repetem a regra no motor. Substitui: nada.
- 2026-11-21 (PR B): o diretório do contrato passou a `contracts/` na raiz (decisão do desenvolvedor, 2026-11-22).
- 2026-11-21 (PR B): a deduplicação em Python no `qualidade.py` fica em aberto: o desenvolvedor quer analisar se ela fica ou sai antes dos PRs D e E.
- 2026-11-21: o `desligar` esvazia os dois repositórios ECR antes do apply, o que o handoff não previa. Motivo: o `aws_ecr_repository` do módulo `airflow` não tem `force_delete`, e o destroy de repositório com imagem falha; o apagamento fica no script (as imagens se reconstroem no `ligar`). Alternativa fora deste PR: `force_delete = true` no módulo. Substitui: nada (a decisão 10 vale).
- 2026-11-21: as URLs dos repositórios saem de `terraform output -json airflow` com `jq`, e o push pula a imagem cuja tag já está no ECR (repositório IMMUTABLE), para o roteiro poder rodar de novo.

- 2026-11-23: lote vazio segue sem gravar partição (decisão do desenvolvedor). O HMAC fora do lugar nos documentos virou a #154 (`update_docs`).

## Evidência da revisão
- Gate local: `bash -n` e `shellcheck` sem avisos nos dois `.sh`; `gate_citacoes.py` com saída 0; `uv run pytest` com 94 passed.
- Revisão por subagente (contexto novo): sem achados bloqueantes. Nomes de variável, ordem das fases, `validation` de prod, repositórios, tag e contextos de build conferem com o Terraform e os Dockerfiles. Um achado de severidade média e seis baixos, todos tratados no PR: aviso no cabeçalho de que reexecutar `ligar` derruba o serviço entre as fases; `AWS_DEFAULT_REGION` exportada depois do `source .env`; terceiro argumento rejeitado; `ANTES_DO_APPLY` zerado; `describe-images` só trata `ImageNotFoundException` como ausente; buildx e a ausência de leitura do `.env` no `push-imagens.sh` declarados no cabeçalho. Fica registrada a alternativa `force_delete = true` no módulo, fora deste PR (ver desvios).

### PR B
- Segunda revisão (contexto novo, depois do layout hexagonal): sem achado alto. Tratados: chave de HMAC vazia recusada; `SchemaErrors` fora do `__context__` do aborto; canário para quarentena de CPF válido reprovado em outra regra, aborto por nulo e coluna ausente e identificador do mapa; docstring de `resolver` e tipo de `_parcelas`; parâmetro `pessoais` não sombreia mais `colunas_pessoais`. Tratados a pedido do desenvolvedor: `pessoais` obrigatório em `avaliar`; `mascarar` com 38 linhas; aviso mais frouxo que erro recusado em `Regra`; colisão de `gerar_id` recusada; inteiro onde o contrato diz `number` alargado para decimal. `FluxoSinteticoTest` e o canário do fluxo inteiro foram para `tests/integration/test_fluxo_sintetico.py`; `test_mascaramento.py` ficou com um canário só do `mascarar`.
- Gate local: `uv run pytest` com 177 passed, `gate_citacoes.py` com saída 0, gitleaks sem vazamento.
- Revisão por subagente (contexto novo): sem achado alto. Tratados: porta sem substituto devolvia registro "bom" sem titular (agora erro, só com a contagem); `cpf_hmac` seguia em `bons` (agora removido); `avaliar` aceitava lote não mascarado (parâmetro `colunas_pessoais`, recusa); `Limite` sem validação de domínio; falta de canário do HMAC em log; docstrings de módulo acima de 3 linhas e docstrings inexatas. Sem tratamento, por baixa severidade: `quantidade_contratos=0` no gerador, CPF pontuado tratado como malformado (normalização é da source), falta de teste direto do gerador, comentários inline do `Enum Defeito`.

### PR C
- Gate local: `uv run pytest` com 202 passed, `gate_citacoes.py` com saída 0, gitleaks sem vazamento, `terraform fmt`, `validate` e `test` em prod (9) e teste (3), `bash -n` e `shellcheck` no `push-imagens.sh`. Não rodado: `docker build` (sem daemon na sessão; a instalação do `uv sync --frozen` foi simulada fora da imagem e a importação da tarefa passou), `terraform plan` real, run real do dlt no S3.
- Revisão por subagente (contexto novo): sem achado alto. Tratados: citação do arquivo de handoff em `modules/extracao` e `mapa_s3`; validar o contrato de todas as tabelas antes de mascarar (lote abortado não deixa CPF novo no mapa); `.dockerignore` (o `.env` ia ao daemon pelo contexto na raiz); docstring da `main`; nome de teste com acento; interpolação redundante; `description` no output novo de prod; docstring de módulo da tarefa reduzida. Registrados como em aberto ou desvio: IAM do dlt não exercitado, concorrência do mapa, lote vazio, retry em mais de uma camada, política de bucket, arquivos `_dlt_*` na bruta, `docs/` sobre o HMAC. Sem tratamento: `mkdtemp` do estado do dlt (disco efêmero no Fargate).

### PR D
- Gate local: `uv run pytest` com 234 passed, `gate_citacoes.py` com saída 0, gitleaks sem vazamento nos arquivos (o histórico tem 1 achado antigo, um mock em `airflow.tftest.hcl`), `uv lock --check`, `terraform fmt`, `validate` e `test` em snowflake (12), prod (11) e teste (5). Não rodado: `docker build`, Snowflake, Soda real, AWS.
- Revisão por subagente (contexto novo): sem achado alto. Tratados: `s3:GetBucketLocation` na política do papel IAM; check do Soda não avaliado ou excluído agora aborta (antes virava "passou"); escape da barra invertida no literal; identificadores validados dentro do `INSERT`; docstrings no imperativo; cabeçalho do módulo com os recursos novos. Resolvido depois, a seu pedido (M1): a quarentena passou a refazer a partição (`DELETE` e `INSERT` numa transação), então o que deixou de violar sai e a regra de versão nova entra. Registrados como em aberto: a tabela externa enxerga ou não o arquivo regravado (ti-32); a expressão SQL sai do nome da regra, então mudar `regras_padrao` sem mudar o SQL não quebra teste (M4, vai para o teste real: a contagem por regra no Snowflake tem de bater com a do Polars sobre a mesma partição; o DuckDB foi descartado por ser outro dialeto); nenhum usuário de serviço usa os papéis (PR F); o dbt ainda não lê as externas (PR E); `terraform test` só roda `plan`. Documentos que deixam de ser verdadeiros, para a issue `update_docs`: "só inserção" (ADR 0012 e LLD), "UPDATE só na coluna", três papéis no security design. Sem tratamento: `output` do Terraform sem `type` (nenhuma anterior tem), termo "reprovados" fora do glossário, herança dos papéis pelo SYSADMIN.

## Decisões que viraram ADR ou correção
- Nenhuma.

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

## Desvios
- 2026-11-23 (PR C): o PR passa de 10 arquivos (cerca de 20), aceito pelo desenvolvedor na decisão de design (como em #129 e #100). Substitui: nada.
- 2026-11-23 (PR C): a chave, na bruta e nos rejeitados, é `dlt/<tabela>/data=AAAA-MM-DD/lote.parquet`: o dlt sempre antepõe a pasta do dataset (não dá para tirá-la, testado), e o nome `dlt` evita repetir o do bucket. Ele grava ali `_dlt_loads`, `_dlt_version`, `_dlt_pipeline_state` e `init`, que ficam retidos pelo Object Lock; o Soda do PR D filtra por prefixo de tabela. Substitui: o formato `<tabela>/data=...` da decisão de design.
- 2026-11-23 (PR C): o teste do Terraform da extração entrou em `airflow.tftest.hcl` e `object_lock.tftest.hcl`, e não em arquivo novo, porque o hook de limites barra o literal de segredo do mock do Airflow.
- 2026-11-23 (PR C): o HMAC passa a viver em `rejeitados/` (S3, 60 dias), e não na quarentena do Snowflake como o HLD, o security design 4.4 e o glossário dizem. Fica a issue `update_docs` filha, a propor ao desenvolvedor.
- 2026-11-23 (PR C): o lote vazio não é gravado (o dlt não escreve lote vazio), então reexecutar uma data cuja saída virou vazia deixa a partição antiga. Não ocorre com o gerador de semente fixa.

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

## Decisões que viraram ADR ou correção
- Nenhuma.

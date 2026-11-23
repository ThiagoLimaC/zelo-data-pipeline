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

## Desvios
- 2026-11-22 (PR B): o pacote passa de 10 arquivos (cerca de 19, com os quatro `__init__.py` e o teste de integração) pelo layout da decisão 13; a divisão do PR fica para o desenvolvedor.
- 2026-11-21 (PR B): a constante do CPF canário fica em `tests/domain/test_mascaramento.py`, e não em `tests/fixtures/` como a decisão 8 dizia, para não passar de 10 arquivos. Substitui: nada.
- 2026-11-21 (PR B): `qualidade.py` deduplica a duplicata exata e envia a conflitante à quarentena em Python (o handoff só lista o defeito plantado). O `int` do PR E e o Soda do PR D repetem a regra no motor. Substitui: nada.
- 2026-11-21 (PR B): o diretório do contrato passou a `contracts/` na raiz (decisão do desenvolvedor, 2026-11-22).
- 2026-11-21 (PR B): a deduplicação em Python no `qualidade.py` fica em aberto: o desenvolvedor quer analisar se ela fica ou sai antes dos PRs D e E.
- 2026-11-21: o `desligar` esvazia os dois repositórios ECR antes do apply, o que o handoff não previa. Motivo: o `aws_ecr_repository` do módulo `airflow` não tem `force_delete`, e o destroy de repositório com imagem falha; o apagamento fica no script (as imagens se reconstroem no `ligar`). Alternativa fora deste PR: `force_delete = true` no módulo. Substitui: nada (a decisão 10 vale).
- 2026-11-21: as URLs dos repositórios saem de `terraform output -json airflow` com `jq`, e o push pula a imagem cuja tag já está no ECR (repositório IMMUTABLE), para o roteiro poder rodar de novo.

## Evidência da revisão
- Gate local: `bash -n` e `shellcheck` sem avisos nos dois `.sh`; `gate_citacoes.py` com saída 0; `uv run pytest` com 94 passed.
- Revisão por subagente (contexto novo): sem achados bloqueantes. Nomes de variável, ordem das fases, `validation` de prod, repositórios, tag e contextos de build conferem com o Terraform e os Dockerfiles. Um achado de severidade média e seis baixos, todos tratados no PR: aviso no cabeçalho de que reexecutar `ligar` derruba o serviço entre as fases; `AWS_DEFAULT_REGION` exportada depois do `source .env`; terceiro argumento rejeitado; `ANTES_DO_APPLY` zerado; `describe-images` só trata `ImageNotFoundException` como ausente; buildx e a ausência de leitura do `.env` no `push-imagens.sh` declarados no cabeçalho. Fica registrada a alternativa `force_delete = true` no módulo, fora deste PR (ver desvios).

### PR B
- Segunda revisão (contexto novo, depois do layout hexagonal): sem achado alto. Tratados: chave de HMAC vazia recusada; `SchemaErrors` fora do `__context__` do aborto; canário para quarentena de CPF válido reprovado em outra regra, aborto por nulo e coluna ausente e identificador do mapa; docstring de `resolver` e tipo de `_parcelas`; parâmetro `pessoais` não sombreia mais `colunas_pessoais`. Tratados a pedido do desenvolvedor: `pessoais` obrigatório em `avaliar`; `mascarar` com 38 linhas; aviso mais frouxo que erro recusado em `Regra`; colisão de `gerar_id` recusada; inteiro onde o contrato diz `number` alargado para decimal. `FluxoSinteticoTest` e o canário do fluxo inteiro foram para `tests/integration/test_fluxo_sintetico.py`; `test_mascaramento.py` ficou com um canário só do `mascarar`.
- Gate local: `uv run pytest` com 177 passed, `gate_citacoes.py` com saída 0, gitleaks sem vazamento.
- Revisão por subagente (contexto novo): sem achado alto. Tratados: porta sem substituto devolvia registro "bom" sem titular (agora erro, só com a contagem); `cpf_hmac` seguia em `bons` (agora removido); `avaliar` aceitava lote não mascarado (parâmetro `colunas_pessoais`, recusa); `Limite` sem validação de domínio; falta de canário do HMAC em log; docstrings de módulo acima de 3 linhas e docstrings inexatas. Sem tratamento, por baixa severidade: `quantidade_contratos=0` no gerador, CPF pontuado tratado como malformado (normalização é da source), falta de teste direto do gerador, comentários inline do `Enum Defeito`.

## Decisões que viraram ADR ou correção
- Nenhuma.

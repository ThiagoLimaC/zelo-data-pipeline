# Imagem das tarefas (ADR 0008: cada tarefa roda em contêiner próprio, fora da imagem do
# Airflow). Serve as tarefas da T5 (extração, qualidade, dbt, eliminação do HMAC e
# mês fechado); a task definition escolhe qual roda pelo entryPoint. O contexto de build é a raiz do repositório (decisão 13 do design):
#   docker build -f tasks/Dockerfile .
# A imagem base entra por tag (o digest fica para depois). Versões conferidas no PyPI em 2026-11-23.
FROM python:3.13.5-slim

# As dependências saem do uv.lock (grupos contrato, extracao, qualidade, transformacao e fonte, sem o dev), então
# batem com os testes. O conector do Snowflake vem do grupo qualidade e o psycopg do grupo fonte, com a versão fixada
# no lock. O psycopg[binary] traz a libpq, então a imagem slim não precisa de pacote do sistema.
RUN pip install --no-cache-dir uv==0.13.9
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# O pacote entra pelo PYTHONPATH, sem instalar. O contrato fica em /app/contracts, que é onde
# `contrato.CAMINHO_PADRAO` o procura a partir de /app/src.
COPY src/ src/
COPY contracts/ contracts/
# O projeto dbt (modelos, macros e perfil); a task definition do dbt aponta DBT_PROFILES_DIR e
# DBT_PROJECT_DIR para cá e manda o destino e o log para /tmp.
COPY dbt/ dbt/
COPY tasks/*.py ./
# O hash do commit entra por build-arg (workflow deploy-homolog.yml) e vai ao metadados.json do mês fechado.
ARG COMMIT_DO_CODIGO=desconhecido
ENV COMMIT_DO_CODIGO=${COMMIT_DO_CODIGO} \
    PYTHONPATH=/app/src \
    DLT_DATA_DIR=/tmp/dlt \
    RUNTIME__DLTHUB_TELEMETRY=false

# Usuário sem privilégio.
RUN useradd --create-home tarefa
USER tarefa

# Sem ENTRYPOINT padrão: cada task definition declara o próprio entryPoint (task_extracao.py,
# task_qualidade.py, dbt e as do mês fechado), para que uma tarefa nova sem ele falhe em vez de rodar outra.
# A data entra por parâmetro: o DAG passa --data {{ params.data }}.

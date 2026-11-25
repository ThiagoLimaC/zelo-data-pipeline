# Imagem das tarefas (ADR 0008: cada tarefa roda em contêiner próprio, fora da imagem do
# Airflow). Serve a tarefa de teste da T9 e a de extração da T5; a task definition escolhe qual
# roda pelo entryPoint. O contexto de build é a raiz do repositório (decisão 13 do design):
#   docker build -f tasks/Dockerfile .
# A imagem base entra por tag (o digest fica para depois). Versões conferidas no PyPI em 2026-11-23.
FROM python:3.13.5-slim

# As dependências saem do uv.lock (grupos contrato e extracao, sem o dev), então batem com os testes.
# O conector do Snowflake não está no lock (só a importação tardia da tarefa de teste o usa), e por
# isso a versão dele é fixada aqui.
RUN pip install --no-cache-dir uv==0.13.9
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project \
    && uv pip install --python /opt/venv/bin/python --no-cache snowflake-connector-python==5.2.0

# O pacote entra pelo PYTHONPATH, sem instalar. O contrato fica em /app/contracts, que é onde
# `contrato.CAMINHO_PADRAO` o procura a partir de /app/src.
COPY src/ src/
COPY contracts/ contracts/
COPY tasks/*.py ./
ENV PYTHONPATH=/app/src \
    DLT_DATA_DIR=/tmp/dlt \
    RUNTIME__DLTHUB_TELEMETRY=false

# Usuário sem privilégio.
RUN useradd --create-home tarefa
USER tarefa

# A data entra por parâmetro: o DAG passa --data {{ params.data }}. A task definition da
# extração troca o entryPoint para task_extracao.py.
ENTRYPOINT ["python", "task_teste_snowflake.py"]

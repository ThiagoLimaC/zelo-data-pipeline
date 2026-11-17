# Imagem da tarefa de teste da T9 (ADR 0008: a tarefa roda em contêiner próprio,
# fora da imagem do Airflow). Versões fixadas (a imagem base entra por tag; o digest fica para o PR B); conferidas no PyPI em 2026-11-17.
FROM python:3.12-slim

RUN pip install --no-cache-dir \
    snowflake-connector-python==5.2.0 \
    cryptography==50.0.2

# Usuário sem privilégio.
RUN useradd --create-home tarefa
USER tarefa
WORKDIR /app

COPY task_teste_snowflake.py .

# A data entra por parâmetro: o DAG passa --data {{ params.data }}.
ENTRYPOINT ["python", "task_teste_snowflake.py"]

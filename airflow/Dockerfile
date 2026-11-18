# Imagem do Airflow 3.3.2 (ADR 0008). Scheduler, API server e processador de DAG
# usam esta imagem. O provedor amazon (EcsRunTaskOperator) já vem na imagem oficial,
# e as DAGs entram na imagem (sem S3 nem git-sync). Versão conferida no PyPI em 2026-11-17.
FROM apache/airflow:3.3.2

COPY dags/ /opt/airflow/dags/

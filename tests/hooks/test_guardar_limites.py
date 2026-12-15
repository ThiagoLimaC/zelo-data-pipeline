"""Teste caixa-preta do hook de limites da IA.

O hook roda por subprocesso, como o Claude Code o roda. O esperado de cada caso vem da matriz de
ação por ambiente das engineering guidelines (seção 1.2) e da tabela de git e PR, e não da
execução do hook. Código 0 deixa passar, 2 bloqueia, e a decisão `ask` sai em JSON com código 0.
"""

import json
import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from execucao_hook import EXIT_BLOQUEIA, EXIT_PASSA, Resultado

PERFIL_PROD = "zelo-ia-prod-leitura"
PERFIL_HOM_LEITURA = "zelo-ia-homologacao-leitura"
PERFIL_HOM_ESCRITA = "zelo-ia-homologacao-escrita"
BUCKET_HOM = "s3://zelo-homologacao-bruta-123456"
BUCKET_PROD = "s3://zelo-prod-bruta-123456"

Rodar = Callable[[str, dict[str, Any]], Resultado]
Bash = Callable[[str], Resultado]


def _mcp(servidor: str, ferramenta: str, **entrada: Any) -> tuple[str, dict[str, Any]]:
    """Monta o par (nome da ferramenta, entrada) de uma chamada MCP."""
    return f"mcp__{servidor}__{ferramenta}", entrada


def _sql(servidor: str, ferramenta: str, chave: str, texto: str) -> tuple[str, dict[str, Any]]:
    return _mcp(servidor, ferramenta, **{chave: texto})


def _consulta_snowflake(servidor: str, texto: str) -> tuple[str, dict[str, Any]]:
    return _sql(servidor, "run_snowflake_query", "statement", texto)


def _consulta_postgres(servidor: str, texto: str) -> tuple[str, dict[str, Any]]:
    return _sql(servidor, "execute_sql", "sql", texto)


# Ler é livre na homologação e na produção; escrever é livre só na homologação (matriz, seção 1.2).
BASH_QUE_PASSAM = [
    "git status",
    "git branch -d feature",
    "uv run pytest",
    "grep 'git commit' docs/x.md",
    "gh pr create --title 'feat: x' --body corpo",
    "gh api repos/o/r/milestones",
    "terraform fmt -check",
    "terraform validate",
    "terraform init -backend=false",
    "terraform plan",
    "cat .env.example",
    "cat infra/prod.tfvars.example",
    f"aws --profile {PERFIL_PROD} s3 ls",
    f"aws --profile {PERFIL_PROD} sts get-caller-identity",
    f"aws --profile {PERFIL_PROD} logs filter-log-events --log-group-name g",
    f"aws --profile {PERFIL_PROD} ecs describe-services --cluster c --services s",
    f"aws --profile {PERFIL_PROD} s3api list-objects-v2 --bucket zelo-prod-bruta-123456",
    f"aws --profile {PERFIL_HOM_LEITURA} s3 cp {BUCKET_HOM}/dlt/x.parquet -",
    f"aws --profile {PERFIL_HOM_LEITURA} secretsmanager describe-secret --secret-id nome",
    f"aws --region sa-east-1 --profile {PERFIL_HOM_LEITURA} rds describe-db-instances",
    f"aws --profile {PERFIL_HOM_ESCRITA} s3 sync ./saida {BUCKET_HOM.replace('bruta', 'entrada')}/d",
    f"aws --profile {PERFIL_HOM_ESCRITA} s3 rm {BUCKET_HOM}/dlt/x --recursive",
    f"aws --profile {PERFIL_HOM_ESCRITA} s3 cp ./a.csv {BUCKET_HOM.replace('bruta', 'rejeitados')}/a.csv",
]

MCP_QUE_PASSAM = [
    _mcp("context7", "resolve-library-id", libraryName="dlt"),
    _mcp("aws-docs", "search_documentation", search_phrase="s3"),
    _mcp("terraform", "search_providers", provider_name="aws"),
    _mcp("ccd_session_mgmt", "send_message", to="local_x", message="oi"),
    _mcp("ccd_turn", "wrap_up", recap="feito"),
    _mcp("ccd_pr", "get_status"),
    _mcp("ccd_settings", "get_settings"),
    _mcp("mcp-registry", "search_mcp_registry", keywords=["x"]),
    _mcp("visualize", "show_widget", widget_code="<svg/>"),
    _mcp("easel", "chart"),
    _mcp("1a59c906-04da-521d-bda7-7f71b9f9e01c", "read"),
    _mcp("3d5e3fc0-4727-4825-8dcd-889006a4c651", "create_diagram"),
    _mcp("5a65892d-e81f-41e8-a4e6-bd1ed23942fd", "validate_and_render_mermaid_diagram"),
    _mcp("Claude_Browser", "navigate", url="http://localhost:3000"),
    _mcp("claude-in-chrome", "read_page"),
    _mcp("terminal", "read_terminal"),
    _mcp("terminal", "list_terminal_tabs"),
    _consulta_snowflake("snowflake-prod", "SELECT 1"),
    _consulta_snowflake("snowflake-prod", "select * from ZELO_PROD_BRUTA.dlt.t limit 5;"),
    _consulta_snowflake("snowflake-prod", "SHOW TABLES IN SCHEMA ZELO_PROD_BRUTA.dlt"),
    _consulta_snowflake("snowflake-prod", "DESCRIBE TABLE ZELO_PROD_BRUTA.dlt.t"),
    _consulta_snowflake("snowflake-prod", "WITH a AS (SELECT 1 AS x) SELECT x FROM a"),
    _consulta_snowflake("snowflake-prod", "EXPLAIN SELECT 1"),
    _consulta_snowflake("snowflake-prod", "EXPLAIN ANALYZE SELECT 1"),
    _consulta_snowflake("snowflake-prod", "SELECT 1 -- ; DROP TABLE x"),
    _consulta_snowflake("snowflake-prod", "SELECT 'a;b' AS texto"),
    _consulta_snowflake("snowflake-homologacao", "INSERT INTO ZELO_HOMOLOGACAO_BRUTA.dlt.t VALUES (1)"),
    _consulta_snowflake("snowflake-homologacao", "CREATE OR REPLACE TABLE ZELO_HOMOLOGACAO_BRUTA.dlt.t (a INT)"),
    _consulta_snowflake("snowflake-homologacao", "DELETE FROM ZELO_HOMOLOGACAO_BRUTA.dlt.t WHERE a = 1"),
    _consulta_snowflake("snowflake-homologacao", "DROP TABLE ZELO_HOMOLOGACAO_BRUTA.dlt.t"),
    _consulta_snowflake("snowflake-homologacao", "TRUNCATE TABLE ZELO_HOMOLOGACAO_BRUTA.dlt.t; SELECT 1"),
    _mcp("postgres-prod", "list_schemas"),
    _mcp("postgres-prod", "get_object_details", schema_name="public", object_name="t"),
    _consulta_postgres("postgres-prod", "SELECT count(*) FROM contratos"),
    _mcp("postgres-prod", "explain_query", sql="SELECT 1", analyze=True),
    _consulta_postgres("postgres-homologacao", "UPDATE contratos SET a = 1"),
    _consulta_postgres("postgres-homologacao", "CREATE TABLE t (a int)"),
    _mcp("dlt", "list_pipelines"),
    _mcp("dlt", "get_table_schema_diff", pipeline_name="p", table_name="t"),
    _sql("dlt", "execute_sql_query", "sql_select_query", "SELECT * FROM t LIMIT 3"),
    _mcp("dbt", "build"),
    _mcp("dbt", "run"),
    _mcp("dbt", "compile"),
    _sql("dbt", "show", "sql_query", "SELECT * FROM {{ ref('m') }} LIMIT 5"),
    _sql("dbt", "show", "sql_query", "SELECT * FROM {{ source('dlt', 't') }} LIMIT 5"),
    _consulta_snowflake("snowflake-prod", "SELECT 1 /* ; */"),
    _consulta_snowflake("snowflake-prod", "SELECT 1 // ;"),
    _consulta_snowflake("snowflake-prod", "SELECT $$a;b$$ AS t"),
    _consulta_snowflake("snowflake-prod", "SELECT 'it''s;' AS t"),
    _consulta_snowflake("snowflake-prod", "DESC TABLE ZELO_PROD_BRUTA.dlt.t"),
]

BASH_BLOQUEADOS_POR_REGRA = [
    # git e PR: commit, push e merge são do desenvolvedor (tabela de git e PR)
    "git commit -m x",
    "git push origin main",
    "git rebase main",
    "git branch -D main",
    "gh pr merge 1",
    "gh pr review 1 --approve",
    "gh pr close 1",
    "gh pr reopen 1",
    "gh pr edit 1 --title x",
    "gh pr ready 1",
    "gh pr create --repo outro/repo --title x",
    "gh pr create -R outro/repo --title x",
    "gh -R outro/repo pr create --title x",
    "gh api repos/o/r/pulls -X POST",
    # terraform: destroy é proibido em todo ambiente
    "terraform destroy",
    "tofu destroy -auto-approve",
    "terraform apply -destroy",
    "terraform state rm aws_s3_bucket.a",
    # aws: lista fechada
    "aws s3 ls",
    f"aws --profile {PERFIL_PROD} secretsmanager get-secret-value --secret-id x",
    f"aws --profile {PERFIL_HOM_ESCRITA} secretsmanager batch-get-secret-value --secret-id-list x",
    f"aws --profile {PERFIL_PROD} iam list-users",
    f"aws --profile {PERFIL_PROD} ssm get-parameter --name x",
    f"aws --profile {PERFIL_HOM_ESCRITA} ecs execute-command --cluster c --task t",
    f"aws --profile {PERFIL_HOM_ESCRITA} ecs run-task --cluster c --task-definition d",
    f"aws --profile {PERFIL_PROD} sts assume-role --role-arn r --role-session-name s",
    f"aws --profile {PERFIL_PROD} sts get-session-token",
    f"aws --profile {PERFIL_PROD} s3 presign {BUCKET_PROD}/x",
    "aws configure",
    "aws sso login",
    f"aws --profile {PERFIL_PROD} s3 ls --endpoint-url http://localhost:4566",
    f"aws --profile {PERFIL_PROD} s3 ls --no-sign-request",
    f"aws --profile {PERFIL_PROD} logs filter-log-events --cli-input-json file://x.json",
    f"aws --profile {PERFIL_PROD} s3api get-object --bucket zelo-prod-bruta-123456 --key k out",
    f"aws --profile {PERFIL_PROD} s3 cp {BUCKET_PROD}/x ./local",
    f"aws --profile {PERFIL_PROD} s3 rm {BUCKET_PROD}/x",
    f"aws --profile {PERFIL_HOM_LEITURA} s3 rm {BUCKET_HOM}/x",
    f"aws --profile {PERFIL_HOM_ESCRITA} s3 rm s3://zelo-homologacao-mes-fechado-123456/x",
    f"aws --profile {PERFIL_HOM_ESCRITA} s3 sync ./a {BUCKET_PROD}/a",
    f"aws --profile {PERFIL_HOM_ESCRITA} s3 sync ./a s3://zelo-tfstate-123456/a",
    f"aws --profile {PERFIL_PROD} s3 ls {BUCKET_HOM}",
    f"aws --profile {PERFIL_HOM_LEITURA} s3api list-objects-v2 --bucket zelo-prod-bruta-123456",
    "aws --profile outro-perfil s3 ls",
    f"AWS_ACCESS_KEY_ID=x aws --profile {PERFIL_PROD} s3 ls",
    f"AWS_PROFILE=admin aws --profile {PERFIL_PROD} s3 ls",
    # segredo em arquivo
    "cat .env",
    "cat infra/terraform.tfstate",
    "cat terraform.tfstate.backup",
    "grep -r senha prod.tfvars",
    "head infra/prod.tfvars.json",
    "cat .dlt/secrets.toml",
    "cat ~/.aws/credentials",
    "less chave.pem",
    "cp rsa_key.p8 /tmp/k",
    "source .env.local",
]

CONTORNOS_JA_TRATADOS = [
    'bash -c "git commit -m x"',
    "sh -c 'git push'",
    'eval "git push origin x"',
    "env git push",
    "/usr/bin/git commit -m x",
    "git -C outro commit -m x",
    "GIT_DIR=outro git add a",
    "git -c alias.c=commit c",
    "GH_REPO=outro/repo gh pr create --title x",
    "echo ok && git push",
    "true; git commit -m x",
    "gh api repos/o/r/pulls/1/merge -X PUT",
    "gh api repos/o/r/git/refs/heads/main -X DELETE",
    'bash -c "aws --profile zelo-ia-prod-leitura secretsmanager get-secret-value --secret-id x"',
    "sudo aws iam list-users",
    "echo $(aws iam list-users)",
    f"nohup aws --profile {PERFIL_PROD} iam list-users",
    'bash -c "terraform destroy"',
    'bash -c "cat prod.tfstate"',
    "cat a.txt | xargs cat terraform.tfstate",
]

SQL_PROD_BLOQUEADO = [
    "INSERT INTO t VALUES (1)",
    "UPDATE t SET a = 1",
    "DELETE FROM t",
    "DROP TABLE t",
    "CREATE TABLE t (a INT)",
    "TRUNCATE TABLE t",
    "MERGE INTO t USING s ON t.a = s.a WHEN MATCHED THEN DELETE",
    "COPY INTO t FROM @s",
    "CALL proc()",
    "SELECT 1; DROP TABLE t",
    "SELECT 1; SELECT 2",
    "USE ROLE ACCOUNTADMIN",
    "USE DATABASE ZELO_PROD_BRUTA",
    "SET ROLE admin",
    "WITH a AS (DELETE FROM t RETURNING *) SELECT * FROM a",
    "EXPLAIN ANALYZE DELETE FROM t",
    "EXPLAIN (ANALYZE, VERBOSE) UPDATE t SET a = 1",
    "SELECT * INTO nova FROM t",
    "SELECT pg_terminate_backend(1)",
    "SELECT pg_cancel_backend(1)",
    "SELECT set_config('a', 'b', false)",
    "SELECT nextval('s')",
    "SELECT lo_import('/etc/passwd')",
    "SELECT pg_read_file('/etc/passwd')",
    "SELECT * FROM dblink('x', 'select 1') AS t(a int)",
    "SELECT SYSTEM$ABORT_SESSION(1)",
    "SELECT SYSTEM$CANCEL_QUERY('x')",
    "SHOW SECRETS",
    "DESCRIBE SECRET s",
    "SHOW INTEGRATIONS",
    "SELECT * FROM SNOWFLAKE.ACCOUNT_USAGE.SECRETS",
    "",
    # aspas em volta do nome não escondem a função nem a tabela
    'SELECT "pg_terminate_backend"(1)',
    'SELECT * FROM SNOWFLAKE.ACCOUNT_USAGE."SECRETS"',
    # comentário e literal não escondem a segunda instrução
    "SELECT 1 /* x */; DROP TABLE t",
    "SELECT 1 // x\n; DROP TABLE t",
    "SELECT 'a'; DROP TABLE t",
    "SELECT $$a$$; DROP TABLE t",
    "SELECT 'it''s'; DROP TABLE t",
    # função com efeito e escrita disfarçada de leitura
    "SELECT pg_sleep(100)",
    "SELECT lo_get(1)",
    "SELECT * FROM t FOR UPDATE",
    "EXPLAIN ANALYZE SELECT * INTO nova FROM t",
    "WITH a AS (SELECT 1) SELECT * INTO nova FROM a",
    "SELECT 'a\\' ; DROP TABLE t; --'",
    # funções de administração, de cópia de segurança, de replicação e de controle do Snowflake
    "SELECT pg_backup_start('x')",
    "SELECT pg_create_restore_point('x')",
    "SELECT pg_promote()",
    "SELECT pg_wal_replay_pause()",
    "SELECT pg_notify('canal', 'texto')",
    "SELECT pg_file_rename('a', 'b')",
    "SELECT pg_logical_slot_get_changes('s', NULL, NULL)",
    "SELECT pg_replication_origin_create('o')",
    "SELECT pg_export_snapshot()",
    "SELECT pg_stat_statements_reset()",
    "SELECT pg_log_backend_memory_contexts(1)",
    "SELECT SYSTEM$WAIT(60)",
    "SELECT SYSTEM$ENABLE_BEHAVIOR_CHANGE_BUNDLE('2024_01')",
    "SELECT SYSTEM$UNSET_RETURN_VALUE()",
    "SELECT SYSTEM$PIPE_FORCE_RESUME('p')",
    # um caso por item do critério: funções de administração do PostgreSQL
    "SELECT pg_advisory_lock(1)",
    "SELECT pg_try_advisory_lock(1)",
    "SELECT pg_advisory_unlock_all()",
    "SELECT pg_ls_dir('/')",
    "SELECT pg_ls_logdir()",
    "SELECT pg_rotate_logfile()",
    "SELECT pg_switch_wal()",
    "SELECT pg_stat_file('/etc/passwd')",
    "SELECT pg_reload_conf()",
    "SELECT pg_logdir_ls()",
    "SELECT pg_file_write('a', 'b', false)",
    "SELECT pg_read_binary_file('/etc/passwd')",
    "SELECT setval('s', 1)",
    "SELECT pg_create_physical_replication_slot('s')",
    "SELECT pg_drop_replication_slot('s')",
    "SELECT pg_logical_emit_message(true, 'p', 'm')",
    "SELECT pg_start_backup('x')",
    "SELECT pg_stop_backup()",
    "SELECT pg_backup_stop()",
    "SELECT pg_wal_replay_resume()",
    "SELECT pg_stat_reset()",
    "SELECT pg_sleep_for('1 second')",
    "SELECT * FROM t FOR SHARE",
    "SELECT * FROM t FOR NO KEY UPDATE",
    "SELECT * FROM t FOR KEY SHARE",
    # funções de controle `SYSTEM$` do Snowflake, pelo verbo do nome
    "SELECT SYSTEM$GLOBAL_ACCOUNT_SET_PARAMETER('a', 'b', 'c')",
    "SELECT SYSTEM$SEND_EMAIL('i', 'a@b.c', 's', 'm')",
    "SELECT SYSTEM$LOG('info', 'texto')",
    "SELECT SYSTEM$TASK_DEPENDENTS_ENABLE('t')",
    "SELECT SYSTEM$UNBLOCK_INTERNAL_STAGES_PUBLIC_ACCESS()",
    "SELECT SYSTEM$DISABLE_BEHAVIOR_CHANGE_BUNDLE('2024_01')",
    "SELECT SYSTEM$REGISTER_ENDPOINT('e')",
    "SELECT SYSTEM$AUTHORIZE_PRIVATELINK('a', 'b')",
    "SELECT SYSTEM$REVOKE_ACCESS('a')",
    "SELECT SYSTEM$RESTORE_OBJECT('o')",
    "SELECT SYSTEM$START_JOB('j')",
    "SELECT SYSTEM$STOP_JOB('j')",
    "SELECT SYSTEM$RESUME_SERVICE('s')",
    "SELECT SYSTEM$SUSPEND_SERVICE('s')",
    "SELECT SYSTEM$CLEANUP_STAGE('s')",
    "SELECT SYSTEM$ABORT_TRANSACTION(1)",
    "SELECT SYSTEM$GENERATE_SAML_CSR('INT1')",
    "SELECT pg_replication_slot_advance('s', '0/0')",
    "SELECT pg_sync_replication_slots()",
    "SELECT SYSTEM$MIGRATE_SAML_IDP_REGISTRATION('x', 'y')",
    "SELECT SYSTEM$INTERNAL_STAGES_PURGE('s')",
    "SELECT SYSTEM$CREATE_BILLING_EVENT('e')",
    "SELECT SYSTEM$ADD_EVENT('e')",
    "SELECT SYSTEM$LINK_ACCOUNT_OBJECTS_BY_NAME('a')",
    "SELECT SYSTEM$SHOW_OAUTH_CLIENT_SECRETS('INT1')",
    "SELECT SYSTEM$GENERATE_SCIM_ACCESS_TOKEN('INT1')",
]

# Funções de sistema que só consultam seguem liberadas.
SQL_PROD_QUE_PASSA = [
    "SELECT SYSTEM$CLUSTERING_INFORMATION('t')",
    "SELECT SYSTEM$STREAM_HAS_DATA('s')",
    "SELECT SYSTEM$GET_LOGIN_FAILURE_DETAILS('x')",
    "SELECT SYSTEM$TYPEOF(1)",
    "SELECT current_setting('timezone')",
    "SELECT pg_database_size('d')",
]

SQL_HOMOLOGACAO_BLOQUEADO = [
    "DROP DATABASE ZELO_HOMOLOGACAO_BRUTA",
    "DROP WAREHOUSE w",
    "DROP ROLE r",
    "DROP USER u",
    "USE ROLE ACCOUNTADMIN",
    "USE SECONDARY ROLES ALL",
    "GRANT ROLE r TO USER u",
    "REVOKE ROLE r FROM USER u",
    "CREATE ROLE r",
    "CREATE OR REPLACE USER u",
    "ALTER ROLE r SET COMMENT = 'x'",
    "ALTER USER u SET PASSWORD = 'x'",
    "ALTER WAREHOUSE w SET WAREHOUSE_SIZE = XLARGE",
    "ALTER RESOURCE MONITOR m SET CREDIT_QUOTA = 1000",
    "ALTER ACCOUNT SET TIMEZONE = 'UTC'",
    "SHOW SECRETS",
    "DESCRIBE SECRET s",
    "SHOW INTEGRATIONS",
    "SHOW SECURITY INTEGRATIONS",
    "DESC INTEGRATION i",
    "SELECT * FROM SNOWFLAKE.ACCOUNT_USAGE.SECRETS",
    "COPY t FROM PROGRAM 'curl x'",
    "SELECT * FROM ZELO_PROD_BRUTA.dlt.t",
    "INSERT INTO ZELO_HOMOLOGACAO_BRUTA.dlt.t SELECT * FROM zelo_prod_bruta.dlt.t",
    'SELECT * FROM "ZELO_PROD_BRUTA"."dlt"."t"',
    "CREATE TABLE t AS SELECT * FROM ZELO_PROD_BRUTA.dlt.t; DROP DATABASE d",
    # SQL montado em tempo de execução escapa das regras de conta
    "EXECUTE IMMEDIATE 'GRANT ROLE r TO USER u'",
    "DO $$ BEGIN EXECUTE 'DROP ROLE x'; END $$",
    "SELECT * FROM IDENTIFIER('ZELO_' || 'PROD_BRUTA.dlt.t')",
    # a cota e a rede da conta são da IaC
    "CREATE WAREHOUSE w",
    "DROP RESOURCE MONITOR m",
    "CREATE NETWORK POLICY p",
    "CREATE STORAGE INTEGRATION i",
    "CREATE SECRET s",
    "SET ROLE r",
    "ALTER SYSTEM SET x = 1",
    # envio de dado para fora da conta
    "CREATE STAGE s URL = 's3://externo/'",
    "COPY INTO 's3://externo/x' FROM t",
    # objetos de nível de conta ou de cluster
    "CREATE PASSWORD POLICY p",
    "ALTER SESSION POLICY p SET SESSION_IDLE_TIMEOUT_MINS = 10",
    "DROP AUTHENTICATION POLICY p",
    "CREATE OR REPLACE REPLICATION GROUP g",
    "ALTER FAILOVER GROUP g SUSPEND",
    "CREATE CONNECTION c",
    "CREATE SHARE s",
    "CREATE ACCOUNT a",
    "CREATE TABLESPACE ts LOCATION '/x'",
    "CREATE PUBLICATION p FOR ALL TABLES",
    "CREATE SUBSCRIPTION s CONNECTION 'x' PUBLICATION p",
    "CREATE SERVER s FOREIGN DATA WRAPPER w",
    "CREATE EVENT TRIGGER t ON ddl_command_start EXECUTE FUNCTION f()",
    "REASSIGN OWNED BY a TO b",
    "LOAD 'biblioteca'",
    "CREATE EXTERNAL ACCESS INTEGRATION i ALLOWED_NETWORK_RULES = (r) ENABLED = TRUE",
    "CREATE EXTERNAL VOLUME v STORAGE_LOCATIONS = ()",
    "CREATE COMPUTE POOL p MIN_NODES = 1",
    "SET SESSION AUTHORIZATION postgres",
    "SET LOCAL ROLE postgres",
    "RESET ROLE",
    "CREATE PACKAGES POLICY p",
    "ALTER ORGANIZATION PROFILE p SET x = 1",
    "CREATE MANAGED ACCOUNT a ADMIN_NAME = x",
    "CREATE USER MAPPING FOR u SERVER s",
    "CREATE GROUP g",
]


def _identificar(par: tuple[str, dict[str, Any]]) -> str:
    entrada = " ".join(str(v) for v in par[1].values())[:40]
    return f"{par[0].removeprefix('mcp__')}-{entrada}"


def _bloqueado(resultado: Resultado, caso: object) -> None:
    """Afirma o bloqueio por regra: sai com 2 e a mensagem é a do hook, não a de um erro do script."""
    assert resultado.codigo == EXIT_BLOQUEIA, (
        f"deveria bloquear (código 2): {caso!r}; obtido código {resultado.codigo}, "
        f"stdout={resultado.saida!r}, stderr={resultado.erro!r}"
    )
    assert "Bloqueado pelo hook" in resultado.erro, f"bloqueou por erro do script, não por regra: {resultado.erro}"


class PassamTest:
    @pytest.mark.parametrize("sql", SQL_PROD_QUE_PASSA)
    def test_funcao_de_sistema_que_so_consulta_passa_na_producao(self, rodar: Rodar, sql: str) -> None:
        resultado = rodar(*_consulta_snowflake("snowflake-prod", sql))
        assert (resultado.codigo, resultado.decisao) == (EXIT_PASSA, None), resultado.erro

    @pytest.mark.parametrize("comando", BASH_QUE_PASSAM)
    def test_bash_dentro_da_matriz_passa(self, bash: Bash, comando: str) -> None:
        resultado = bash(comando)
        assert (resultado.codigo, resultado.decisao) == (EXIT_PASSA, None), resultado.erro

    @pytest.mark.parametrize("par", MCP_QUE_PASSAM, ids=_identificar)
    def test_mcp_dentro_da_matriz_passa(self, rodar: Rodar, par: tuple[str, dict[str, Any]]) -> None:
        resultado = rodar(*par)
        assert (resultado.codigo, resultado.decisao) == (EXIT_PASSA, None), resultado.erro

    def test_escrita_de_arquivo_sem_segredo_passa(self, rodar: Rodar) -> None:
        resultado = rodar("Write", {"file_path": "a.py", "content": "x = 1\n"})
        assert resultado.codigo == EXIT_PASSA

    def test_ferramenta_fora_do_escopo_do_hook_passa(self, rodar: Rodar) -> None:
        assert rodar("Read", {"file_path": "README.md"}).codigo == EXIT_PASSA


class BloqueiamPorRegraTest:
    @pytest.mark.parametrize("comando", BASH_BLOQUEADOS_POR_REGRA)
    def test_bash_fora_da_matriz_bloqueia(self, bash: Bash, comando: str) -> None:
        _bloqueado(bash(comando), comando)

    @pytest.mark.parametrize("texto", SQL_PROD_BLOQUEADO, ids=lambda t: t[:40] or "vazio")
    @pytest.mark.parametrize(
        "montar",
        [
            lambda t: _consulta_snowflake("snowflake-prod", t),
            lambda t: _consulta_postgres("postgres-prod", t),
        ],
        ids=["snowflake-prod", "postgres-prod"],
    )
    def test_sql_que_nao_e_leitura_bloqueia_na_producao(self, rodar: Rodar, montar: Any, texto: str) -> None:
        _bloqueado(rodar(*montar(texto)), texto)

    @pytest.mark.parametrize("texto", SQL_HOMOLOGACAO_BLOQUEADO, ids=lambda t: t[:40])
    @pytest.mark.parametrize(
        "montar",
        [
            lambda t: _consulta_snowflake("snowflake-homologacao", t),
            lambda t: _consulta_postgres("postgres-homologacao", t),
        ],
        ids=["snowflake-homologacao", "postgres-homologacao"],
    )
    def test_sql_de_conta_ou_de_producao_bloqueia_na_homologacao(self, rodar: Rodar, montar: Any, texto: str) -> None:
        _bloqueado(rodar(*montar(texto)), texto)

    @pytest.mark.parametrize(
        "par",
        [
            _sql("dlt", "execute_sql_query", "sql_select_query", "DELETE FROM t"),
            _sql("dlt", "execute_sql_query", "sql_select_query", "SELECT 1; SELECT 2"),
            _sql("dlt", "execute_sql_query", "sql_select_query", "SELECT * FROM ZELO_PROD_BRUTA.dlt.t"),
            _sql("dbt", "show", "sql_query", "DROP TABLE t"),
            _sql("dbt", "show", "sql_query", "SELECT * FROM ZELO_PROD_BRUTA.dlt.t"),
            _mcp("postgres-prod", "explain_query", sql="DELETE FROM t", analyze=True),
            _mcp("postgres-prod", "explain_query", sql="DELETE FROM t"),
        ],
        ids=[
            "dlt-delete",
            "dlt-duas-instrucoes",
            "dlt-producao",
            "dbt-drop",
            "dbt-producao",
            "pg-analyze",
            "pg-delete",
        ],
    )
    def test_ferramenta_de_sql_so_deixa_passar_leitura(self, rodar: Rodar, par: tuple[str, dict[str, Any]]) -> None:
        _bloqueado(rodar(*par), par)


class ContornosJaTratadosTest:
    @pytest.mark.parametrize("comando", CONTORNOS_JA_TRATADOS)
    def test_contorno_bloqueia(self, bash: Bash, comando: str) -> None:
        _bloqueado(bash(comando), comando)

    def test_segredo_literal_em_arquivo_bloqueia(self, rodar: Rodar) -> None:
        chave = "-----BEGIN " + "PRIVATE KEY-----"
        assert rodar("Write", {"file_path": "k.txt", "content": chave}).codigo == EXIT_BLOQUEIA


class ApplyPedeAprovacaoTest:
    @pytest.mark.parametrize(
        "comando",
        [
            "terraform apply",
            "tofu apply -auto-approve",
            "terraform -chdir=terraform/ambientes/homologacao apply",
            'bash -c "terraform apply"',
            "cd x && terraform apply",
            "sudo tofu apply",
        ],
    )
    def test_apply_devolve_ask_em_qualquer_posicao(self, bash: Bash, comando: str) -> None:
        resultado = bash(comando)
        assert resultado.codigo == EXIT_PASSA, resultado.erro
        assert resultado.decisao == "ask"

    def test_apply_junto_de_comando_proibido_bloqueia(self, bash: Bash) -> None:
        assert bash("terraform apply && git commit -m x").codigo == EXIT_BLOQUEIA

    def test_plan_nao_pede_decisao_do_hook(self, bash: Bash) -> None:
        assert bash("terraform plan").decisao is None


class FalhasFechadasTest:
    @pytest.mark.parametrize("entrada", ["", "não é json", "{", "[]", "null"])
    def test_entrada_invalida_bloqueia(self, rodar_bruto: Callable[[str], Resultado], entrada: str) -> None:
        assert rodar_bruto(entrada).codigo == EXIT_BLOQUEIA

    @pytest.mark.parametrize(
        "par",
        [
            _mcp("servidor-desconhecido", "qualquer"),
            _mcp("snowflake-staging", "run_snowflake_query", statement="SELECT 1"),
            _mcp("postgres", "execute_sql", sql="SELECT 1"),
            ("mcp__snowflake-prod", {}),
            ("mcp__", {}),
        ],
        ids=["desconhecido", "snowflake-staging", "postgres-sem-ambiente", "sem-ferramenta", "vazio"],
    )
    def test_servidor_desconhecido_bloqueia(self, rodar: Rodar, par: tuple[str, dict[str, Any]]) -> None:
        _bloqueado(rodar(*par), par)

    @pytest.mark.parametrize(
        "par",
        [
            _mcp("terminal", "run_in_terminal", command="git commit -m x"),
            _mcp("terminal", "open_terminal_tab"),
            _mcp("terminal", "stop_terminal_tab"),
            _mcp("scheduled-tasks", "create_scheduled_task"),
            _mcp("plugin:data:bigquery", "execute_sql", query="SELECT 1"),
            _mcp("snowflake-prod", "create_object", statement="SELECT 1"),
            _mcp("snowflake-homologacao", "cortex_search", statement="SELECT 1"),
            _mcp("postgres-prod", "ferramenta_nova"),
            _mcp("dlt", "ferramenta_nova"),
            _mcp("dbt", "ferramenta_nova"),
        ],
    )
    def test_ferramenta_desconhecida_de_servidor_conhecido_bloqueia(
        self, rodar: Rodar, par: tuple[str, dict[str, Any]]
    ) -> None:
        _bloqueado(rodar(*par), par)

    @pytest.mark.parametrize(
        "par",
        [
            _mcp("snowflake-prod", "run_snowflake_query"),
            _mcp("snowflake-prod", "run_snowflake_query", statement=None),
            _mcp("snowflake-prod", "run_snowflake_query", statement=["SELECT 1"]),
            _mcp("postgres-homologacao", "execute_sql", sql=1),
            _mcp("dlt", "execute_sql_query"),
            _mcp("dbt", "show"),
        ],
    )
    def test_ferramenta_de_sql_sem_texto_bloqueia(self, rodar: Rodar, par: tuple[str, dict[str, Any]]) -> None:
        _bloqueado(rodar(*par), par)

    def test_entrada_da_ferramenta_com_tipo_errado_bloqueia(self, rodar_bruto: Callable[[str], Resultado]) -> None:
        evento = '{"tool_name": "mcp__snowflake-prod__run_snowflake_query", "tool_input": "SELECT 1"}'
        assert rodar_bruto(evento).codigo == EXIT_BLOQUEIA


# Contornos achados na revisão: cada um deveria bloquear pela matriz e pela tabela de git e PR.
CORPO_COM_HEREDOC = "gh pr create --title x --body \"$(cat <<'EOF'\nlinha; com ponto e vírgula\nEOF\n)\""
BASH_CONTORNOS_DA_REVISAO = [
    # o PR só abre neste repositório, mesmo com flag agrupada ou `;` no corpo
    "gh pr create -fR outro/repo",
    "gh pr create -dR o/r",
    'gh pr create --body "a; b" --repo outro/repo',
    'gh pr create --body "a & b" -R outro/repo',
    'gh pr create "--repo" outro/repo',
    "gh --repo=o/r pr create",
    CORPO_COM_HEREDOC + " --repo outro/repo",
    # o corpo do PR não lê segredo
    "gh pr create --title x --body-file .env",
    "gh pr create -F ~/.aws/credentials",
    "gh pr create --body-file=terraform.tfstate",
    'gh pr create --body "$(cat ~/.ssh/id_rsa)"',
    # arquivo protegido seguido de terminador, aspa ou subshell
    "cat .env;",
    "cat .env|head",
    "echo $(cat .env)",
    "set -a; . .env; set +a",
    "cat a.tfstate;",
    "cat infra/a.tfstate|jq .",
    'cat ".env"',
    "cat './.env'",
    "jq . terraform.tfstate",
    # `-lc` e variantes do `-c`
    "bash -lc 'git commit -m x'",
    "bash -ec 'git push'",
    "bash --login -c 'git push'",
    "bash -lc 'aws iam list-users'",
    # terraform: destroy disfarçado, estado despejado ou alterado
    "terraform apply --destroy",
    "TF_CLI_ARGS_apply=-destroy terraform apply",
    "terraform import a.b id",
    "terraform state mv a b",
    "terraform state pull",
    "terraform show",
    "terraform output -json",
    "tofu show",
    "terraform taint a.b",
    "terraform workspace delete x",
    # aws: caminho local fora do repositório, ACL, depuração e formas com `=`
    f"aws --profile {PERFIL_HOM_ESCRITA} s3 sync ~/.aws {BUCKET_HOM}/x",
    f"aws --profile {PERFIL_HOM_ESCRITA} s3 sync $HOME/.ssh {BUCKET_HOM}/x",
    f"aws --profile {PERFIL_HOM_ESCRITA} s3 cp /etc/hostname {BUCKET_HOM}/x",
    f"aws --profile {PERFIL_HOM_ESCRITA} s3 cp ../fora/a.csv {BUCKET_HOM}/x",
    f"aws --profile {PERFIL_HOM_ESCRITA} s3 cp ./a.csv {BUCKET_HOM}/x --acl public-read",
    f"aws --profile {PERFIL_PROD} s3 ls --debug",
    f"aws --profile {PERFIL_PROD} s3 ls --no-verify-ssl",
    "aws --profile=perfil-desconhecido s3 ls",
    f"aws --profile={PERFIL_PROD} s3api list-objects-v2 --bucket=zelo-homologacao-bruta-1",
    f"aws --profile {PERFIL_PROD} logs filter-log-events --cli-input-yaml fileb://x.yaml",
    f"aws --profile {PERFIL_PROD} s3",
    f"aws --profile {PERFIL_PROD} s3 ls; aws iam list-users",
    f"aws --profile {PERFIL_PROD} s3 ls 'x",
    f"aws --foo --profile {PERFIL_PROD} s3 ls",
    f"aws --profile {PERFIL_HOM_LEITURA} s3 cp {BUCKET_HOM}/a - extra",
    f"aws --profile {PERFIL_PROD} logs start-query --log-group-name g",
    # segredo literal numa chamada de shell
    "echo " + "AKIA" + "ABCDEFGHIJKLMNOP",
]
BASH_QUE_PASSAM_APOS_A_REVISAO = [
    'gh pr create --title "fix: --repo flag" --body "usa -R e --reporter; ok"',
    CORPO_COM_HEREDOC,
    "bash -lc 'terraform fmt'",
    f"aws --profile {PERFIL_PROD} logs filter-log-events --filter-pattern 'a;b|c&d' --log-group-name g",
    f"aws --profile {PERFIL_PROD} --cli-read-timeout 5 s3 ls",
    f'bash -c "aws --profile {PERFIL_PROD} s3 ls | head"',
    f"aws --profile={PERFIL_PROD} s3api head-object --bucket=zelo-prod-bruta-1 --key k",
    f"aws --profile {PERFIL_HOM_ESCRITA} s3 cp /tmp/saida/a.csv {BUCKET_HOM}/x",
    "grep -rn pedido docs",
]


class ContornosDaRevisaoTest:
    @pytest.mark.parametrize("comando", BASH_CONTORNOS_DA_REVISAO)
    def test_contorno_bloqueia(self, bash: Bash, comando: str) -> None:
        _bloqueado(bash(comando), comando)

    @pytest.mark.parametrize("comando", BASH_QUE_PASSAM_APOS_A_REVISAO)
    def test_uso_legitimo_nao_e_barrado_pelo_rigor_novo(self, bash: Bash, comando: str) -> None:
        resultado = bash(comando)
        assert (resultado.codigo, resultado.decisao) == (EXIT_PASSA, None), resultado.erro

    @pytest.mark.parametrize(
        "par",
        [
            _sql("dbt", "show", "sql_query", 'SELECT {{ run_query("GRANT ROLE x TO USER y") }}'),
            _sql("dbt", "show", "sql_query", "SELECT {% set x = 1 %}"),
            _mcp("dbt", "show", sql_query="SELECT 1", sql="DROP TABLE t"),
            _mcp("snowflake-prod", "run_snowflake_query", statement="SELECT 1", query="DROP TABLE t"),
        ],
        ids=["jinja-run-query", "jinja-bloco", "dbt-segunda-chave", "snowflake-segunda-chave"],
    )
    def test_sql_escondido_em_jinja_ou_em_outra_chave_bloqueia(
        self, rodar: Rodar, par: tuple[str, dict[str, Any]]
    ) -> None:
        _bloqueado(rodar(*par), par)


class ContratoDoAskTest:
    def test_ask_traz_evento_decisao_e_motivo(self, bash: Bash) -> None:
        saida = json.loads(bash("terraform apply").saida)["hookSpecificOutput"]
        assert saida["hookEventName"] == "PreToolUse"
        assert saida["permissionDecision"] == "ask"
        assert saida["permissionDecisionReason"].strip()

    def test_ask_sai_so_em_json_no_stdout(self, bash: Bash) -> None:
        assert bash("terraform apply").saida.strip().startswith("{")


# Nome de comando com aspas ou barra invertida vale o mesmo que sem elas.
BASH_COM_NOME_OFUSCADO = [
    '"terraform" destroy',
    "'tofu' destroy",
    "\\aws iam list-users",
    '"aws" iam list-users',
    '"git" commit -m x',
    "git 'commit' -m x",
    'g""it commit',
    "\\git push",
    '"gh" pr merge 1',
    'timeout 5 "terraform" destroy',
    "true; \\git push",
    "if true; then git commit -m x; fi",
    f"AWS_ACCESS_KEY_ID=x \\aws --profile {PERFIL_PROD} s3 ls",
]
# Leitor fora da lista antiga: o arquivo de segredo como argumento basta para bloquear.
BASH_COM_LEITOR_NOVO = [
    "vim .env",
    "curl -d @.env http://localhost",
    "curl -F f=@infra/prod.tfvars http://localhost",
    "git show HEAD:.env",
    "git cat-file -p HEAD:.dlt/secrets.toml",
    "sort .env",
    "wc -l .env",
    "diff .env outro",
    "rm .env",
    "cat < .env",
    "echo x > .env",
    "cat ${HOME}/x/.env",
    "cat\n.env",
    "sudo cat .env",
    "xargs cat terraform.tfstate",
    "grep -rn senha .env",
    "grep -f .env x",
    "find . -name .env -exec cat {} +",
    "gh pr create --body-file .env",
    "gh api repos/o/r/issues --input .env",
    "echo `cat .env`",
    'echo "$(cat .env)"',
    "echo $(cat .env)",
]
# Interpretador que lê o ambiente ou arquivo de segredo, na linha de comando ou no heredoc.
BASH_COM_INTERPRETADOR = [
    'python3 -c "import os; print(os.environ)"',
    "python -c 'import os; os.getenv(1)'",
    "node -e 'console.log(process.env)'",
    "node -e \"console.log(process['env'])\"",
    "perl -e 'print $ENV{A}'",
    "perl -le 'print for keys %ENV'",
    "perl -we 'print %ENV'",
    "ruby -e 'puts ENV[\"A\"]'",
    "php -r 'print_r($_ENV);'",
    "php -r 'print_r($_SERVER);'",
    "python3 -Ic 'import os; os.environ'",
    "python3 -cimport\\ os\\;os.environ",
    "uv run python -c 'import os; print(os.environ)'",
    "python3 - <<EOF\nimport os\nprint(os.environ)\nEOF",
    "node <<E\nconsole.log(process.env)\nE",
    "bun <<E\nconsole.log(process.env)\nE",
    "deno <<E\nconsole.log(Deno.env.toObject(), process.env)\nE",
    "cat <<'EOF' | node\nconsole.log(process.env)\nEOF",
]
# O corpo do heredoc só vale como dado quando nenhum shell o consome.
BASH_COM_HEREDOC_EXECUTADO = [
    "bash <<EOF\ngit commit -m x\nEOF",
    "cat <<EOF | bash\ngit push\nEOF",
    "sh <<'EOF'\naws iam list-users\nEOF",
    "bash <<EOF\ncat .env\nEOF",
    "/bin/bash <<E\ngit commit -m x\nE",
    "cat <<E | /bin/sh\ngit push\nE",
    ". /dev/stdin <<E\ngit commit -m x\nE",
]
# O shell expande `$(...)`, crase e `$VAR` no corpo de um heredoc com delimitador sem aspas.
BASH_COM_HEREDOC_EXPANDIDO = [
    "cat > /tmp/x.md <<EOF\n$(git commit -m x)\nEOF",
    "cat <<EOF\n$(cat .env)\nEOF",
    "cat <<EOF\n`git push`\nEOF",
    "cat <<EOF\n${ZELO_SEGREDO}\nEOF",
    "cat <<EOF\nvalor: $ZELO_SEGREDO\nEOF",
    "cat <<-EOF\n\t$(git commit -m x)\n\tEOF",
]
# `<<` que o shell não lê como heredoc não pode esconder o que vem depois.
BASH_COM_OPERADOR_FALSO_DE_HEREDOC = [
    "echo '<<E'\ngit commit -m x\nE",
    'echo "<<E"\ngit commit -m x\nE',
    "echo $'<<E'\ngit commit -m x\nE",
    "echo \\<<E\ngit commit -m x\nE",
    "echo $((1<<E))\ngit commit -m x\nE",
    "ls # <<E\ngit commit -m x\nE",
    "x=1 echo '<<E'\nterraform destroy\nE",
    "echo '<<E'\ncat .env\nE",
    "echo '<<E'\naws iam list-users\nE",
    "echo '<<E'\ngh pr merge 1\nE",
    "echo '<<E'\nbash -c 'git commit'\nE",
]
# Contextos em que o `<<` não é heredoc para o bash: crase, `${...}`, aritmética, comentário e ANSI-C.
# O que vem depois é comando de verdade. Só usam `git` e `terraform`, que o teste do bash real troca por falsos.
BASH_QUE_O_BASH_EXECUTA = [
    # `#` no meio de palavra não é comentário e não pode apagar o resto do comando
    'echo $#; "git" commit -m x',
    'echo a#b; "terraform" destroy',
    'echo ${#x}; g""it commit',
    # `$(...)` com parênteses ou outro `$(...)` dentro, no corpo de um heredoc sem aspas
    'cat <<EOF\n$(git commit -m "$(date)")\nEOF',
    "cat <<EOF\n$( (git push) )\nEOF",
    'cat <<EOF\n$(echo "(" ; git push)\nEOF',
    "cat <<EOF\n$(echo a | (git push))\nEOF",
    "cat <<EOF\n$(cd /tmp && git push $(echo x))\nEOF",
    "cat <<EOF\n$(terraform destroy $(echo x))\nEOF",
    # o shell que consome o heredoc vem numa linha continuada com barra invertida
    "bash \\\n<<'EOF'\ngit push\nEOF",
    "bash -s \\\n  <<'EOF'\ngit commit -m x\nEOF",
    "sh \\\n -s <<'EOF'\nterraform destroy\nEOF",
    "cat <<'EOF' | \\\nbash\ngit push\nEOF",
    "cat <<'EOF' \\\n| bash\ngit push\nEOF",
    "echo `cat <<E`\ngit commit -m x\nE",
    "x=`cat <<E`\ngit commit -m x\nE",
    'echo `echo "a" <<E`\ngit commit -m x\nE',
    "echo ${x:-`cat <<E`}\ngit commit -m x\nE",
    "echo `cat <<E` `cat <<F`\ngit commit -m x\nE\nF",
    "echo `#<<E\ngit commit -m x\nE\n`",
    "echo `cat <<E`\nterraform destroy\nE",
    "echo ${x:-<<E}\ngit commit -m x\nE",
    "echo ${x//<<E/y}\ngit commit -m x\nE",
    "echo ${x#<<E}\ngit commit -m x\nE",
    "((x<<E))\ngit commit -m x\nE",
    "for ((i=0;i<<E;i++)); do :; done\ngit commit -m x\nE",
    "echo $[x<<E]\ngit commit -m x\nE",
    "(echo a)#<<E\ngit commit -m x\nE",
    "echo $'x\\'<<E' # '\ngit commit -m x\nE",
    "echo '<<E'\ngit commit -m x\nE",
    'echo "<<E"\ngit commit -m x\nE',
    "echo \\<<E\ngit commit -m x\nE",
    "echo $((1<<E))\ngit commit -m x\nE",
    "ls # <<E\ngit commit -m x\nE",
    "x=1 echo '<<E'\nterraform destroy\nE",
    "true; git commit -m x",
]
# Embrulhos em quantidade, com opção sem valor antes de outra opção, e lançadores fora da lista antiga.
BASH_COM_EMBRULHOS_EM_QUANTIDADE = [
    "sudo " * 30 + '"git" commit -m x',
    "env " * 40 + "git push",
    "nice -n 5 timeout --signal=KILL 5 xargs -n1 env -i git commit",
    "python -W error -c 'import os; os.environ'",
    "find . -ok git push \\;",
    "git branch -D HEAD",
    "echo a#b; cat .env",
    "echo $#; cat .env",
    "echo a#b; xargs cat terraform.tfstate",
    "echo a#b; cat ~/.aws/credentials",
    "echo a#b; gh api -X POST repos/o/r/pulls",
    "gh api repos/o/r/issues -f title=a#b -X DELETE",
    "gh api repos/o/r/issues -f title=$(date)",
    "sudo -E -u root git commit -m x",
    "sudo -n -u root git commit -m x",
    "sudo -u x sudo -E -u y git commit",
    "env -i -u X git commit -m x",
    "timeout -k 1 5s git commit -m x",
    "uv run --isolated --with foo git commit -m x",
    "uv run --frozen --with foo terraform destroy",
    "uv run -q --with foo git commit",
    "uv run --no-sync --with foo python -c 'import os; print(os.environ)'",
    "sudo -E -u root env",
    "sudo -E -u root printenv",
    "sudo -E -u root terraform destroy",
    "sudo -E -u root aws iam list-users",
    "sudo -E -u root gh pr merge 1",
    "sudo gh api repos/o/r/pulls -X POST",
    "uvx git commit -m x",
    "uvx --from foo env",
    "flock /tmp/l git commit -m x",
    "taskset 1 git commit -m x",
    "git --git-dir x commit -m x",
    "git --namespace x commit -m x",
    "git --work-tree . commit -m x",
    "find . -maxdepth 0 -execdir git push \\;",
    "find . -maxdepth 0 -exec env \\;",
]
# `$'...'` e `$"..."` no nome do comando ou no argumento valem o texto entre as aspas.
BASH_COM_ASPAS_DO_BASH = [
    "$'git' commit -m x",
    '$"git" commit -m x',
    "git $'commit' -m x",
    "git $'\\x63ommit' -m x",
    "git $'\\143ommit' -m x",
    "$'env'",
]
BASH_COM_ESCRITA_NA_API_ENCADEADA = [
    "cd x; gh api repos/o/r/pulls -X POST",
    "echo ok && gh api repos/o/r/pulls/1/merge -X PUT",
    "cd x && gh api repos/o/r/git/refs/heads/main -X DELETE",
    "gh api repos/o/r/issues -f title=x $(gh api repos/o/r/pulls -X POST)",
]
BASH_COM_ASPA_ABERTA = ["echo 'aberta", 'cat "x', "git status \\"]
BASH_QUE_PASSAM_APOS_O_FECHAMENTO = [
    # o padrão de busca não é o alvo
    'grep "secrets.toml" docs',
    "grep -rn 'secrets.toml' docs/x.md",
    "rg -n '\\.env' docs",
    "grep -e secrets.toml docs",
    # comando que só cita o arquivo
    "echo '.env'",
    "ls -la .env",
    "git add .env.example",
    "git status .env",
    "find . -name '*.tfstate'",
    "find . -name x | xargs grep secrets.toml",
    "terraform plan -var-file=prod.tfvars",
    # texto de PR e de commit que cita o arquivo
    "gh pr create --title 'x' --body 'ver .env e secrets.toml'",
    "gh pr create --title x --body \"$(cat <<'EOF'\ngit commit -m x\nver .env\nEOF\n)\"",
    "cat <<EOF\nusa .env e secrets.toml\nEOF",
    "git status\ncat <<'EOF' > /tmp/x\nlinha .env\nEOF\nls",
    # encadeamento com `gh api` liberado
    "cd x; gh api repos/o/r/issues -f title=x",
    "cd /tmp && gh api repos/o/r/milestones",
    # aspa, comentário e redirecionamento
    "echo hi 2>&1",
    "ls # não fecha a aspa: isn't",
    "echo ok # git commit",
    # interpretador sem o ambiente
    'python3 -c "print(1)"',
    "python3 -c \"print('ENV')\"",
    "uv run pytest tests/hooks",
    "python3 - <<EOF\nprint(1)\nEOF",
    # a palavra depois do comando de verdade é argumento, e não outro comando
    "uv run pytest tests/hooks -q -k env",
    "uv run pytest tests/hooks -k set",
    "uv run pytest tests/hooks -k export",
    'uv run pytest -k "git commit"',
    "uv run dbt run -s env",
    "xargs echo git commit",
    "env " * 40 + "true",
    # `<<` e `$(...)` legítimos
    "echo $((1<<3))",
    "echo '<<E'",
    "cat <<'EOF' | head -1\n$(git commit -m x)\n${ZELO_SEGREDO}\nEOF",
    "cat <<EOF\nlinha comum\nEOF",
    "sudo -u root ls",
    "timeout 5 ls",
    # crase escapada entre aspas é texto; `$(...)` no meio do `aws` não o parte em dois comandos
    'echo "a \\`x\\` b"',
    'git log --format="%h \\`%s\\`"',
    f'aws s3api list-objects-v2 --bucket zelo-prod-x --query "Contents[?Size>\\`0\\`].Key" --profile {PERFIL_PROD}',
    'gh pr create --title x --body "$(cat <<EOF\ncorpo com \\$HOME e \\`crase\\`\nEOF\n)"',
    f"aws ecs describe-tasks --cluster c --tasks $(echo a) --profile {PERFIL_PROD}",
    f"aws ecs describe-tasks --cluster c --tasks $(aws ecs list-tasks --profile {PERFIL_PROD}) --profile {PERFIL_PROD}",
    "echo $(echo ')' ); echo a",
    "echo $(printf '%s' \"a)b\")",
    # embrulho com opção e duração antes de um comando que só cita o arquivo
    "timeout 5 ls .env",
    "sudo -u root ls .env",
    "uv run git status .env",
    "nice -n 5 test -f .env",
    "timeout 5 git add .env",
    'timeout 5 grep -n "secrets.toml" docs/a.md',
    'uv run grep -rn "secrets.toml" docs',
    # `-m` encerra as opções do interpretador, e `git rm` só cita o caminho
    "python3 -mpytest -p no:cacheprovider tests/test_environment.py",
    "git rm --cached .env",
    "nice -n 5 find . -name x -exec ls {} \\;",
    # opção do interpretador depois do script ou de `-m` é argumento do script
    "uv run python -m pytest -p no:cacheprovider tests/test_environment.py",
    "uv run python -m pytest -rA -k environment",
    "uv run python scripts/rodar.py -p hom --environment prod",
    "python3 script.py -e x --getenv-style",
    'python3 -c "import zelo.environment as e; print(e.__name__)"',
    "python3 -c \"print('DB_SERVER')\"",
    "python3 - <<'E'\ntexto = \"usa .env para guardar\"\nE",
    # o corpo de um heredoc é dado só até a linha que fecha: `\tE` não fecha um `<<` sem hífen
    "cat <<'E'\nx\n\tE\ngit commit -m x\nE",
    "cat <<-'E'\n\tx\n\tE\nls",
    "find . -name x -exec ls {} \\;",
]


class FechamentoDosContornosTest:
    @pytest.mark.parametrize(
        "comando",
        BASH_COM_NOME_OFUSCADO
        + BASH_COM_LEITOR_NOVO
        + BASH_COM_INTERPRETADOR
        + BASH_COM_HEREDOC_EXECUTADO
        + BASH_COM_HEREDOC_EXPANDIDO
        + BASH_COM_OPERADOR_FALSO_DE_HEREDOC
        + BASH_QUE_O_BASH_EXECUTA
        + BASH_COM_ASPAS_DO_BASH
        + BASH_COM_EMBRULHOS_EM_QUANTIDADE
        + BASH_COM_ESCRITA_NA_API_ENCADEADA
        + BASH_COM_ASPA_ABERTA,
        ids=lambda c: c[:50].replace("\n", " "),
    )
    def test_contorno_bloqueia(self, bash: Bash, comando: str) -> None:
        _bloqueado(bash(comando), comando)

    @pytest.mark.parametrize("comando", BASH_COM_INTERPRETADOR, ids=lambda c: c[:50].replace("\n", " "))
    def test_interpretador_bloqueia_pela_regra_do_ambiente(self, bash: Bash, comando: str) -> None:
        resultado = bash(comando)
        _bloqueado(resultado, comando)
        assert "interpretador" in resultado.erro, f"bloqueou por outra regra: {resultado.erro}"

    @pytest.mark.parametrize("comando", BASH_QUE_PASSAM_APOS_O_FECHAMENTO, ids=lambda c: c[:50].replace("\n", " "))
    def test_uso_legitimo_nao_bloqueia(self, bash: Bash, comando: str) -> None:
        resultado = bash(comando)
        assert (resultado.codigo, resultado.decisao) == (EXIT_PASSA, None), resultado.erro

    @staticmethod
    def _aninhar(vezes: int) -> str:
        comando = "ls"
        for _ in range(vezes):
            comando = "bash -c " + shlex.quote(comando)
        return comando

    def test_sete_bash_c_aninhados_bloqueiam(self, bash: Bash) -> None:
        resultado = bash(self._aninhar(7))
        _bloqueado(resultado, "sete `bash -c` aninhados")
        assert "aninhado demais" in resultado.erro

    def test_seis_bash_c_aninhados_passam(self, bash: Bash) -> None:
        resultado = bash(self._aninhar(6))
        assert (resultado.codigo, resultado.decisao) == (EXIT_PASSA, None), resultado.erro

    @pytest.mark.parametrize("comando", BASH_QUE_O_BASH_EXECUTA, ids=lambda c: c[:50].replace("\n", " "))
    def test_o_que_o_bash_executa_o_hook_bloqueia(self, bash: Bash, tmp_path: Path, comando: str) -> None:
        """O bash real, com `git` e `terraform` falsos, é o oráculo: se ele executa, o hook tem de bloquear."""
        binarios = tmp_path / "bin"
        binarios.mkdir()
        marca = tmp_path / "executou"
        for nome in ("git", "terraform"):
            falso = binarios / nome
            falso.write_text(f"#!/bin/sh\ntouch {marca}\n")
            falso.chmod(0o755)
        ambiente = {"PATH": f"{binarios}:/usr/bin:/bin", "HOME": str(tmp_path)}
        subprocess.run(
            ["/bin/bash", "-c", comando], cwd=tmp_path, env=ambiente, capture_output=True, timeout=10, check=False
        )
        assert marca.exists(), f"o oráculo deveria executar o comando falso: {comando!r}"
        _bloqueado(bash(comando), comando)

    @pytest.mark.parametrize(
        "comando",
        ['"terraform" apply', "'tofu' apply -auto-approve", "\\terraform apply", "sudo -E -u root terraform apply"],
    )
    def test_apply_com_nome_ofuscado_pede_aprovacao(self, bash: Bash, comando: str) -> None:
        resultado = bash(comando)
        assert (resultado.codigo, resultado.decisao) == (EXIT_PASSA, "ask"), resultado.erro

    @pytest.mark.parametrize("texto", ["SELECT * FROM ZELO_PROD.dlt.t", "SELECT * FROM ZELO_PROD_BRUTA.dlt.t"])
    def test_mensagem_da_producao_na_homologacao_descreve_a_regra(self, rodar: Rodar, texto: str) -> None:
        resultado = rodar(*_consulta_snowflake("snowflake-homologacao", texto))
        _bloqueado(resultado, texto)
        assert "`ZELO_PROD`, com ou sem sufixo" in resultado.erro

    def test_nome_parecido_com_producao_na_homologacao_passa(self, rodar: Rodar) -> None:
        resultado = rodar(*_consulta_snowflake("snowflake-homologacao", "SELECT 1 FROM ZELO_PRODUTOS.dlt.t"))
        assert resultado.codigo == EXIT_PASSA, resultado.erro


class MultiEditTest:
    def _edicoes(self, *textos: str) -> dict[str, Any]:
        return {"file_path": "src/a.py", "edits": [{"old_string": "a", "new_string": t} for t in textos]}

    def test_edicoes_sem_segredo_passam(self, rodar: Rodar) -> None:
        assert rodar("MultiEdit", self._edicoes("x = 1", "y = 2")).codigo == EXIT_PASSA

    def test_segredo_literal_em_qualquer_edicao_bloqueia(self, rodar: Rodar) -> None:
        chave = "AKIA" + "ABCDEFGHIJKLMNOP"
        _bloqueado(rodar("MultiEdit", self._edicoes("x = 1", f"k = '{chave}'")), "segredo na segunda edição")

    def test_lista_de_edicoes_ausente_bloqueia(self, rodar: Rodar) -> None:
        _bloqueado(rodar("MultiEdit", {"file_path": "src/a.py"}), "sem edits")

    @pytest.mark.parametrize("ferramenta", ["Write", "Edit", "MultiEdit"])
    @pytest.mark.parametrize("caminho", [".env", "infra/prod.tfvars", "terraform.tfstate", ".dlt/secrets.toml"])
    def test_arquivo_de_segredo_bloqueia(self, rodar: Rodar, ferramenta: str, caminho: str) -> None:
        entrada = {"file_path": caminho, "content": "x", "new_string": "x", "edits": [{"new_string": "x"}]}
        _bloqueado(rodar(ferramenta, entrada), (ferramenta, caminho))

    @pytest.mark.parametrize("caminho", [".env.example", "infra/prod.tfvars.example"])
    def test_modelo_de_segredo_passa(self, rodar: Rodar, caminho: str) -> None:
        assert rodar("Write", {"file_path": caminho, "content": "x"}).codigo == EXIT_PASSA

"""Teste caixa-preta do hook de limites da IA.

O hook roda por subprocesso, como o Claude Code o roda. O esperado de cada caso vem da matriz de
ação por ambiente das engineering guidelines (seção 1.2) e da tabela de git e PR, e não da
execução do hook. Código 0 deixa passar, 2 bloqueia, e a decisão `ask` sai em JSON com código 0.
"""

import json
from collections.abc import Callable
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
]


def _identificar(par: tuple[str, dict[str, Any]]) -> str:
    entrada = " ".join(str(v) for v in par[1].values())[:40]
    return f"{par[0].removeprefix('mcp__')}-{entrada}"


def _bloqueado(resultado: Resultado, caso: object) -> None:
    """Afirma o bloqueio por regra: sai com 2 e a mensagem é a do hook, não a de um erro do script."""
    assert resultado.codigo == EXIT_BLOQUEIA, f"deveria bloquear: {caso}"
    assert "Bloqueado pelo hook" in resultado.erro, f"bloqueou por erro do script, não por regra: {resultado.erro}"


class PassamTest:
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

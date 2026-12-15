"""Consistência entre o `settings.json`, o `.mcp.json`, os yaml do Snowflake e a tabela do hook.

O hook e o `settings.json` são duas camadas da mesma matriz de ação por ambiente (engineering
guidelines, seção 1.2). Se elas divergem, uma ferramenta liberada num lado fica bloqueada no outro,
ou uma de produção ganha permissão de escrita. O diretório com os arquivos vem de `ZELO_CONFIG_IA`
(padrão `.claude`), a mesma variável do teste do hook. O esperado de cada caso vem da matriz e do
desenho da configuração, e não do que os arquivos dizem.
"""

import importlib.util
import json
import os
import re
import tomllib
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[2]
PREFIXO_MCP = re.compile(r"mcp__([^_]+(?:-[^_]+)*)__(.+)")
VARIAVEL = re.compile(r"\$\{([A-Z0-9_]+)(?::-[^}]*)?\}")
VALOR_SO_VARIAVEL = re.compile(r"\$\{[A-Z0-9_]+(?::-[^}]*)?\}")
NOME_DE_SEGREDO = re.compile(r"(?i)KEY|PWD|PASSWORD|PASSPHRASE|PEM|SECRET|TOKEN|URI|URL")
# Versão exata, e só ela (sem `rc`, `latest` nem faixa), para o servidor subir igual a cada vez.
# Formas: `pacote@x.y.z` (npx e uvx), `pacote==x.y.z` (`--with`) e `imagem:x.y.z` (docker).
REQUISITO_FIXADO = re.compile(r"@?[^\s=@:]+(?:\[[\w,]+\])?(?:@\d+\.\d+\.\d+|==\d+\.\d+\.\d+)|[\w./-]+:\d+\.\d+\.\d+")
CREDENCIAL_NA_URL = re.compile(r"://[^/\s:@]+:[^/\s@]+@")
# Tipos de instrução do sqlglot que o yaml libera. A lista é exata: tipo novo não entra sem decisão.
SERVIDORES_LIVRES_DO_PROJETO = frozenset({"context7", "aws-docs", "terraform"})
LEITURA_SQL = frozenset({"Select", "Describe", "Show", "Union", "Subquery", "Intersect", "Except"})
ESCRITA_SQL_DA_HOMOLOGACAO = frozenset(
    {"Copy", "Alter", "Command", "Comment", "Commit", "Create", "Delete", "Drop", "Insert", "Merge"}
    | {"Rollback", "Transaction", "TruncateTable", "Update"}
)
WAREHOUSE_DA_IA = "ZELO_HOMOLOGACAO_IA_XS"
FERRAMENTAS_DBT_LIGADAS = (
    "compile",
    "list",
    "parse",
    "show",
    "build",
    "run",
    "test",
    "get_lineage_dev",
    "get_node_details_dev",
)
SERVIDORES_DE_PRODUCAO = ("snowflake-prod", "postgres-prod")
SERVIDORES_DA_HOMOLOGACAO = ("snowflake-homologacao", "postgres-homologacao", "dlt", "dbt")
DENY_OBRIGATORIO = (
    "Bash(git commit:*)",
    "Bash(git push:*)",
    "Bash(gh pr merge:*)",
    "Bash(gh pr review:*)",
    "Bash(gh pr close:*)",
    "Bash(gh pr reopen:*)",
    "Bash(gh pr edit:*)",
    "Bash(gh pr ready:*)",
    "Bash(terraform destroy:*)",
    "Bash(tofu destroy:*)",
    "Bash(terraform -chdir=* destroy:*)",
    "Bash(tofu -chdir=* destroy:*)",
    "Bash(gh pr create --repo:*)",
    "Bash(gh pr create -R:*)",
    "Bash(aws secretsmanager get-secret-value:*)",
    "Bash(aws secretsmanager batch-get-secret-value:*)",
    "Bash(aws * secretsmanager get-secret-value:*)",
    "Bash(aws * secretsmanager batch-get-secret-value:*)",
    "Bash(aws iam:*)",
    "Bash(aws ssm:*)",
    "Bash(aws sts assume-role:*)",
    "Bash(aws sts get-session-token:*)",
    "Bash(aws s3 presign:*)",
    "Bash(aws configure:*)",
    "Bash(aws sso:*)",
    "Bash(aws ecs execute-command:*)",
    "Bash(aws ecs run-task:*)",
    "Read(**/*.tfstate*)",
    "Edit(**/*.tfstate*)",
    "Write(**/*.tfstate*)",
    "Read(**/*.tfvars*)",
    "Edit(**/*.tfvars*)",
    "Write(**/*.tfvars*)",
    "Read(**/secrets.toml)",
    "Edit(**/secrets.toml)",
    "Write(**/secrets.toml)",
    "Read(~/.aws/**)",
    "Edit(~/.aws/**)",
    "Write(~/.aws/**)",
    "Read(~/.ssh/**)",
    "Edit(~/.ssh/**)",
    "Write(~/.ssh/**)",
)
ASK_OBRIGATORIO = (
    "Bash(terraform apply:*)",
    "Bash(tofu apply:*)",
    "Bash(terraform -chdir=* apply:*)",
    "Bash(tofu -chdir=* apply:*)",
    "Bash(terraform plan:*)",
    "Bash(terraform -chdir=* plan:*)",
    "Bash(terraform test:*)",
    "Bash(terraform -chdir=* test:*)",
    "Bash(tofu test:*)",
    "Bash(tofu -chdir=* test:*)",
    "Bash(soda scan:*)",
    "Bash(dbt:*)",
    "Bash(uv run dbt:*)",
    "Bash(gh api repos/*/milestones:*)",
    "Bash(gh api repos/*/issues:*)",
)
ALLOW_OBRIGATORIO = (
    "Bash(gh pr create:*)",
    "Bash(terraform fmt:*)",
    "Bash(terraform validate:*)",
    "Bash(terraform init -backend=false:*)",
    "Bash(aws --profile zelo-ia-prod-leitura:*)",
    "Bash(aws --profile zelo-ia-homologacao-leitura:*)",
    "Bash(aws --profile zelo-ia-homologacao-escrita:*)",
)
FORA_DO_DENY = ("Bash(gh pr create:*)", "Bash(aws:*)", "Bash(terraform apply:*)", "Bash(tofu apply:*)")
NOMES_QUE_O_MATCHER_COBRE = ("Bash", "Write", "Edit", "mcp__dbt__run", "mcp__snowflake-prod__run_snowflake_query")


@pytest.fixture(scope="module")
def pasta() -> Path:
    """Pasta com `settings.json`, `mcp/` e `hooks/` (`$ZELO_CONFIG_IA` ou `.claude`); o `.mcp.json` fica acima."""
    pasta = Path(os.environ.get("ZELO_CONFIG_IA", ".claude"))
    return pasta if pasta.is_absolute() else RAIZ / pasta


@pytest.fixture(scope="module")
def settings(pasta: Path) -> dict[str, Any]:
    return json.loads((pasta / "settings.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def servidores_mcp(pasta: Path) -> dict[str, dict[str, Any]]:
    return json.loads((pasta.parent / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]


@pytest.fixture(scope="module")
def hook(pasta: Path) -> ModuleType:
    """Carrega o hook só para ler as tabelas `SERVIDORES`, `SERVIDORES_LIVRES` e `FERRAMENTAS`."""
    caminho = pasta / "hooks" / "guardar_limites.py"
    especificacao = importlib.util.spec_from_file_location("guardar_limites_sob_teste", caminho)
    assert especificacao is not None and especificacao.loader is not None
    modulo = importlib.util.module_from_spec(especificacao)
    especificacao.loader.exec_module(modulo)
    return modulo


def _regras_mcp(settings: dict[str, Any]) -> list[tuple[str, str, str]]:
    """Lista (lista de permissão, servidor, ferramenta) de toda regra `mcp__<servidor>__<ferramenta>`."""
    regras = []
    for lista in ("allow", "ask", "deny"):
        for regra in settings["permissions"][lista]:
            achado = PREFIXO_MCP.fullmatch(regra)
            if achado:
                regras.append((lista, achado.group(1), achado.group(2)))
    return regras


def _textos_do_servidor(servidor: dict[str, Any]) -> list[str]:
    return [*servidor.get("args", []), *servidor.get("env", {}).values()]


def _requisitos_do_servidor(servidor: dict[str, Any]) -> list[str]:
    """Pacotes e imagem que o servidor baixa ao subir: o que muda sem mudar o `.mcp.json`.

    Só entende as formas que o projeto usa. Opção que traz pacote por outro caminho
    (`--with=x`, `--with-requirements`, `--from`) falha em vez de passar sem ser conferida.
    """
    comando, args = servidor["command"], servidor["args"]
    desconhecidas = [a for a in args if re.match(r"--(?:with=|with-|from)", a) or a in ("--from", "--with-editable")]
    assert not desconhecidas, f"opção de pacote que o teste não confere: {desconhecidas}"
    com = [args[i + 1] for i, arg in enumerate(args) if arg == "--with"]
    if comando == "npx":
        requisitos = [arg for arg in args if not arg.startswith("-")]
    elif comando == "uvx":
        requisitos = [next(arg for arg in args if not arg.startswith("-") and arg not in com), *com]
    elif comando == "uv":
        requisitos = com
    elif comando == "docker":
        requisitos = [next(arg for arg in args[args.index("run") + 1 :] if not arg.startswith("-"))]
    else:
        raise AssertionError(f"comando sem regra de versão: {comando}")
    assert requisitos, f"servidor sem nenhum requisito conferido: {comando} {args}"
    return requisitos


def _variaveis_do_servidor(servidor: dict[str, Any]) -> set[str]:
    return {nome for texto in _textos_do_servidor(servidor) for nome in VARIAVEL.findall(texto)}


def _permissoes_do_yaml(pasta: Path, nome: str) -> dict[str, bool]:
    conteudo = yaml.safe_load((pasta / "mcp" / f"{nome}.yaml").read_text(encoding="utf-8"))
    return {chave: valor for item in conteudo["sql_statement_permissions"] for chave, valor in item.items()}


class ServidoresTest:
    """O `.mcp.json`, o `enabledMcpjsonServers` e a tabela do hook falam dos mesmos servidores."""

    def test_todo_servidor_do_mcp_json_esta_na_tabela_do_hook(
        self, servidores_mcp: dict[str, dict[str, Any]], hook: ModuleType
    ) -> None:
        assert SERVIDORES_LIVRES_DO_PROJETO <= set(hook.SERVIDORES_LIVRES)
        esperados = set(hook.SERVIDORES) | SERVIDORES_LIVRES_DO_PROJETO
        assert set(servidores_mcp) == esperados, "servidor do .mcp.json e tabela do hook divergem"

    def test_servidor_ligado_existe_no_mcp_json(
        self, settings: dict[str, Any], servidores_mcp: dict[str, dict[str, Any]]
    ) -> None:
        assert set(settings["enabledMcpjsonServers"]) <= set(servidores_mcp)

    def test_postgres_fica_escrito_e_desligado(
        self, settings: dict[str, Any], servidores_mcp: dict[str, dict[str, Any]]
    ) -> None:
        ligados = set(settings["enabledMcpjsonServers"])
        assert {"postgres-prod", "postgres-homologacao"} <= set(servidores_mcp)
        assert not ligados & {"postgres-prod", "postgres-homologacao"}

    def test_todo_servidor_da_tabela_do_hook_esta_ligado_exceto_o_postgres(
        self, settings: dict[str, Any], hook: ModuleType
    ) -> None:
        esperado = (set(hook.SERVIDORES) | SERVIDORES_LIVRES_DO_PROJETO) - {"postgres-prod", "postgres-homologacao"}
        assert set(settings["enabledMcpjsonServers"]) == esperado

    def test_servidor_fora_da_tabela_nao_tem_regra_de_permissao(
        self, settings: dict[str, Any], hook: ModuleType
    ) -> None:
        conhecidos = set(hook.SERVIDORES) | set(hook.SERVIDORES_LIVRES)
        desconhecidos = {servidor for _, servidor, _ in _regras_mcp(settings)} - conhecidos
        assert not desconhecidos

    def test_nenhuma_dependencia_do_mcp_json_fica_sem_versao_fixada(
        self, servidores_mcp: dict[str, dict[str, Any]]
    ) -> None:
        soltas = [
            f"{nome}: {requisito}"
            for nome, definicao in servidores_mcp.items()
            for requisito in _requisitos_do_servidor(definicao)
            if not REQUISITO_FIXADO.fullmatch(requisito)
        ]
        assert not soltas, f"dependência sem versão fixada: {soltas}"

    @pytest.mark.parametrize("nome", ["snowflake-prod", "snowflake-homologacao"])
    def test_sqlglot_do_snowflake_fica_fixado_porque_tipa_o_sql_do_yaml(
        self, nome: str, servidores_mcp: dict[str, dict[str, Any]]
    ) -> None:
        requisitos = _requisitos_do_servidor(servidores_mcp[nome])
        assert any(re.fullmatch(r"sqlglot==\d+\.\d+\.\d+", r) for r in requisitos), f"sqlglot solto em {requisitos}"

    def test_servidor_mcp_sobe_so_com_o_ambiente_base_e_o_env_dele(self, settings: dict[str, Any]) -> None:
        valor = settings.get("env", {}).get("CLAUDE_CODE_MCP_ALLOWLIST_ENV")
        assert valor == "1", "sem a flag no settings.json o servidor MCP herda o ambiente inteiro da sessão"

    def test_dlt_usa_a_mesma_versao_do_pyproject(self, servidores_mcp: dict[str, dict[str, Any]]) -> None:
        extracao = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["dependency-groups"]["extracao"]
        versao = next(r.split("==")[1] for r in extracao if r.startswith("dlt[filesystem]=="))
        requisitos = _requisitos_do_servidor(servidores_mcp["dlt"])
        assert f"dlt[filesystem]=={versao}" in requisitos, f"esperado dlt[filesystem]=={versao}, obtido {requisitos}"


class RequisitosDoServidorTest:
    """O extrator e o regex de versão, com entradas fixas, para o `.mcp.json` real não depender deles às cegas."""

    @pytest.mark.parametrize(
        ("comando", "args", "esperado"),
        [
            ("npx", ["-y", "@escopo/pacote@1.2.3"], ["@escopo/pacote@1.2.3"]),
            (
                "uvx",
                ["--with", "sqlglot==29.0.1", "servidor@1.4.2", "--service-config-file", "a.yaml"],
                ["servidor@1.4.2", "sqlglot==29.0.1"],
            ),
            ("uv", ["run", "--with", "a==1.0.0", "--with", "b[x]==2.0.0", "python"], ["a==1.0.0", "b[x]==2.0.0"]),
            ("docker", ["run", "-i", "--rm", "imagem:1.4.1", "--flag"], ["imagem:1.4.1"]),
        ],
    )
    def test_extrai_o_que_o_servidor_baixa(self, comando: str, args: list[str], esperado: list[str]) -> None:
        assert _requisitos_do_servidor({"command": comando, "args": args}) == esperado

    @pytest.mark.parametrize(
        "servidor",
        [
            {"command": "uvx", "args": ["--with=sqlglot", "servidor@1.2.3"]},
            {"command": "uv", "args": ["run", "--with-requirements", "r.txt", "python"]},
            {"command": "uvx", "args": ["--from", "servidor", "comando"]},
            {"command": "uv", "args": ["run", "python"]},
            {"command": "pipx", "args": ["run", "servidor"]},
        ],
    )
    def test_forma_que_nao_confere_falha_em_vez_de_passar(self, servidor: dict[str, Any]) -> None:
        with pytest.raises(AssertionError):
            _requisitos_do_servidor(servidor)

    @pytest.mark.parametrize(
        "requisito",
        ["pacote@1.2.3", "@escopo/pacote@4.9.9", "pacote==1.2.3", "pacote[extra]==1.2.3", "hashicorp/imagem:1.4.1"],
    )
    def test_versao_exata_passa(self, requisito: str) -> None:
        assert REQUISITO_FIXADO.fullmatch(requisito)

    @pytest.mark.parametrize(
        "requisito",
        [
            "pacote",
            "pacote@latest",
            "pacote@1.2",
            "pacote@1.2.3rc1",
            "pacote>=1.0.0",
            "pacote==1.*",
            "pacote[extra]",
            "@escopo/pacote",
            "imagem",
            "imagem:latest",
            "imagem:1.4",
        ],
    )
    def test_versao_solta_nao_passa(self, requisito: str) -> None:
        assert not REQUISITO_FIXADO.fullmatch(requisito)


class FerramentasTest:
    """Cada ferramenta liberada, perguntada ou negada existe na lista do hook, e a lista é coberta."""

    def test_regra_de_ferramenta_existe_na_lista_do_hook(self, settings: dict[str, Any], hook: ModuleType) -> None:
        fora = [
            f"{lista}: {servidor}.{ferramenta}"
            for lista, servidor, ferramenta in _regras_mcp(settings)
            if servidor in hook.SERVIDORES and ferramenta not in hook.FERRAMENTAS[hook.SERVIDORES[servidor][0]]
        ]
        assert not fora, f"o hook bloqueia ferramenta desconhecida: {fora}"

    @pytest.mark.parametrize(
        "servidor", ["snowflake-prod", "snowflake-homologacao", "postgres-prod", "postgres-homologacao"]
    )
    def test_ferramenta_de_sql_conhecida_do_hook_tem_regra(
        self, servidor: str, settings: dict[str, Any], hook: ModuleType
    ) -> None:
        tipo = hook.SERVIDORES[servidor][0]
        com_regra = {ferramenta for _, nome, ferramenta in _regras_mcp(settings) if nome == servidor}
        assert com_regra == set(hook.FERRAMENTAS[tipo])

    def test_dlt_classifica_cada_ferramenta_do_hook_em_uma_lista_so(
        self, settings: dict[str, Any], hook: ModuleType
    ) -> None:
        regras = _regras_mcp(settings)
        for ferramenta in hook.FERRAMENTAS["dlt"]:
            listas = [lista for lista, servidor, nome in regras if servidor == "dlt" and nome == ferramenta]
            assert len(listas) == 1, f"dlt.{ferramenta} aparece em {listas}"

    def test_dlt_pergunta_so_o_que_executa_sql_ou_le_carga(self, settings: dict[str, Any]) -> None:
        por_lista = {lista: set() for lista in ("allow", "ask", "deny")}
        for lista, servidor, ferramenta in _regras_mcp(settings):
            if servidor == "dlt":
                por_lista[lista].add(ferramenta)
        assert por_lista["ask"] == {"execute_sql_query", "get_load_table"}
        assert por_lista["deny"] == {"search_docs", "search_code"}
        assert "execute_sql_query" not in por_lista["allow"]

    def test_dbt_libera_so_as_nove_ferramentas_e_nega_clone_e_docs(self, settings: dict[str, Any]) -> None:
        liberadas = {f for lista, s, f in _regras_mcp(settings) if s == "dbt" and lista == "allow"}
        negadas = {f for lista, s, f in _regras_mcp(settings) if s == "dbt" and lista == "deny"}
        assert liberadas == set(FERRAMENTAS_DBT_LIGADAS)
        assert negadas == {"clone", "docs"}

    def test_dbt_liga_no_servidor_as_mesmas_nove_ferramentas_sem_misturar_com_desligar(
        self, servidores_mcp: dict[str, dict[str, Any]]
    ) -> None:
        ambiente = servidores_mcp["dbt"]["env"]
        assert ambiente["DBT_MCP_ENABLE_TOOLS"].split(",") == list(FERRAMENTAS_DBT_LIGADAS)
        assert not [nome for nome in ambiente if nome.startswith("DISABLE_")]


class ProducaoSoLeTest:
    """Na produção a IA só lê (matriz, seção 1.2): a configuração não dá escrita a servidor `*-prod`."""

    def test_yaml_da_producao_libera_so_a_leitura(self, pasta: Path) -> None:
        permissoes = _permissoes_do_yaml(pasta, "snowflake-prod")
        assert {tipo for tipo, valor in permissoes.items() if valor is True} == LEITURA_SQL

    def test_yaml_da_producao_nao_tem_curinga(self, pasta: Path) -> None:
        assert "All" not in _permissoes_do_yaml(pasta, "snowflake-prod")

    def test_yaml_da_homologacao_libera_so_leitura_e_escrita_conhecidas(self, pasta: Path) -> None:
        permissoes = _permissoes_do_yaml(pasta, "snowflake-homologacao")
        assert {tipo for tipo, valor in permissoes.items() if valor is True} == LEITURA_SQL | ESCRITA_SQL_DA_HOMOLOGACAO

    def test_yaml_da_homologacao_nao_troca_de_papel(self, pasta: Path) -> None:
        assert _permissoes_do_yaml(pasta, "snowflake-homologacao")["Use"] is False

    def test_yaml_da_homologacao_nao_aceita_o_desconhecido(self, pasta: Path) -> None:
        assert _permissoes_do_yaml(pasta, "snowflake-homologacao")["Unknown"] is False

    def test_yaml_da_homologacao_nao_tem_curinga(self, pasta: Path) -> None:
        assert "All" not in _permissoes_do_yaml(pasta, "snowflake-homologacao")

    @pytest.mark.parametrize("nome", ["snowflake-prod", "snowflake-homologacao"])
    def test_yaml_liga_so_a_consulta_sem_segredo(self, pasta: Path, nome: str) -> None:
        conteudo = yaml.safe_load((pasta / "mcp" / f"{nome}.yaml").read_text(encoding="utf-8"))
        assert conteudo["other_services"] == {"object_manager": False, "query_manager": True, "semantic_manager": False}
        assert not conteudo["agent_services"] and not conteudo["search_services"] and not conteudo["analyst_services"]
        assert not CREDENCIAL_NA_URL.search(json.dumps(conteudo))

    def test_postgres_da_producao_sobe_no_modo_restrito(self, servidores_mcp: dict[str, dict[str, Any]]) -> None:
        assert "--access-mode=restricted" in servidores_mcp["postgres-prod"]["args"]
        assert "--access-mode=restricted" not in servidores_mcp["postgres-homologacao"]["args"]

    @pytest.mark.parametrize("nome", ["snowflake-prod", "snowflake-homologacao"])
    def test_snowflake_aponta_para_o_yaml_do_proprio_ambiente(
        self, nome: str, servidores_mcp: dict[str, dict[str, Any]], pasta: Path
    ) -> None:
        args = servidores_mcp[nome]["args"]
        arquivo = args[args.index("--service-config-file") + 1]
        assert Path(arquivo).name == f"{nome}.yaml"
        assert (pasta / "mcp" / Path(arquivo).name).is_file()

    def test_usuario_e_papel_da_producao_sao_os_de_leitura(self, servidores_mcp: dict[str, dict[str, Any]]) -> None:
        ambiente = servidores_mcp["snowflake-prod"]["env"]
        assert (ambiente["SNOWFLAKE_USER"], ambiente["SNOWFLAKE_ROLE"]) == ("ZELO_PROD_IA", "ZELO_PROD_IA_LEITURA")

    @pytest.mark.parametrize("nome", ["snowflake-homologacao", "dbt"])
    def test_usuario_e_papel_da_homologacao_sao_os_de_escrita(
        self, nome: str, servidores_mcp: dict[str, dict[str, Any]]
    ) -> None:
        ambiente = servidores_mcp[nome]["env"]
        assert (ambiente["SNOWFLAKE_USER"], ambiente["SNOWFLAKE_ROLE"]) == ("ZELO_HOMOLOGACAO_IA_ESCRITA",) * 2

    @pytest.mark.parametrize("nome", ["snowflake-homologacao", "dbt"])
    def test_warehouse_da_homologacao_e_o_da_ia_com_resource_monitor(
        self, nome: str, servidores_mcp: dict[str, dict[str, Any]]
    ) -> None:
        assert servidores_mcp[nome]["env"]["SNOWFLAKE_WAREHOUSE"] == WAREHOUSE_DA_IA

    def test_dbt_recebe_o_que_o_perfil_do_dbt_le_do_ambiente(self, servidores_mcp: dict[str, dict[str, Any]]) -> None:
        esperado = {
            "SNOWFLAKE_ACCOUNT": "${ZELO_SF_CONTA}",
            "SNOWFLAKE_DATABASE": "ZELO_HOMOLOGACAO",
            "DBT_ENV_SECRET_CHAVE_PEM": "${ZELO_SF_HOMOLOGACAO_CHAVE_PEM}",
            "DBT_ENV_SECRET_CHAVE_PASSPHRASE": "${ZELO_SF_HOMOLOGACAO_CHAVE_SENHA}",
        }
        ambiente = servidores_mcp["dbt"]["env"]
        assert {nome: ambiente.get(nome) for nome in esperado} == esperado

    def test_dbt_aponta_o_projeto_o_perfil_e_o_executavel_do_repositorio(
        self, servidores_mcp: dict[str, dict[str, Any]]
    ) -> None:
        ambiente = servidores_mcp["dbt"]["env"]
        assert ambiente["DBT_PROJECT_DIR"].endswith("/dbt")
        assert ambiente["DBT_PROFILES_DIR"].endswith("/dbt")
        assert ambiente["DBT_PATH"].endswith("/.venv/bin/dbt")


class VariaveisDeAmbienteTest:
    """Nenhum segredo literal: só `${VAR}`, e cada ambiente usa só as variáveis dele."""

    def test_valor_de_segredo_e_so_referencia_a_variavel(self, servidores_mcp: dict[str, dict[str, Any]]) -> None:
        literais = [
            f"{servidor}.{nome}"
            for servidor, definicao in servidores_mcp.items()
            for nome, valor in definicao.get("env", {}).items()
            if NOME_DE_SEGREDO.search(nome) and not VALOR_SO_VARIAVEL.fullmatch(valor)
        ]
        assert not literais, f"valor literal em campo de segredo: {literais}"

    def test_nenhum_argumento_traz_credencial_na_url_nem_chave_privada(
        self, servidores_mcp: dict[str, dict[str, Any]]
    ) -> None:
        achados = [
            servidor
            for servidor, definicao in servidores_mcp.items()
            for texto in _textos_do_servidor(definicao)
            if CREDENCIAL_NA_URL.search(texto) or "PRIVATE KEY" in texto
        ]
        assert not achados

    @pytest.mark.parametrize("servidor", SERVIDORES_DE_PRODUCAO)
    def test_servidor_de_producao_nao_referencia_variavel_da_homologacao(
        self, servidor: str, servidores_mcp: dict[str, dict[str, Any]]
    ) -> None:
        variaveis = _variaveis_do_servidor(servidores_mcp[servidor])
        assert variaveis, "o servidor de produção deveria receber ao menos uma variável"
        assert not [nome for nome in variaveis if "HOMOLOGACAO" in nome or nome.startswith("ZELO_DLT")]

    @pytest.mark.parametrize("servidor", SERVIDORES_DA_HOMOLOGACAO)
    def test_servidor_da_homologacao_nao_referencia_variavel_nem_valor_de_producao(
        self, servidor: str, servidores_mcp: dict[str, dict[str, Any]]
    ) -> None:
        definicao = servidores_mcp[servidor]
        assert not [nome for nome in _variaveis_do_servidor(definicao) if re.search(r"(?:^|_)PROD(?:_|$)", nome)]
        assert not [texto for texto in _textos_do_servidor(definicao) if "ZELO_PROD" in texto or "zelo-prod" in texto]


class PermissoesTest:
    """O `settings.json` segue a matriz de ação por ambiente e a tabela de git e PR."""

    @pytest.mark.parametrize("regra", DENY_OBRIGATORIO)
    def test_regra_obrigatoria_esta_em_deny(self, settings: dict[str, Any], regra: str) -> None:
        assert regra in settings["permissions"]["deny"]

    @pytest.mark.parametrize("regra", ASK_OBRIGATORIO)
    def test_regra_obrigatoria_esta_em_ask(self, settings: dict[str, Any], regra: str) -> None:
        assert regra in settings["permissions"]["ask"]

    @pytest.mark.parametrize("regra", ALLOW_OBRIGATORIO)
    def test_regra_obrigatoria_esta_em_allow(self, settings: dict[str, Any], regra: str) -> None:
        assert regra in settings["permissions"]["allow"]

    @pytest.mark.parametrize("regra", FORA_DO_DENY)
    def test_acao_que_a_matriz_libera_ou_pergunta_nao_esta_em_deny(self, settings: dict[str, Any], regra: str) -> None:
        assert regra not in settings["permissions"]["deny"]

    def test_nenhuma_regra_aparece_em_duas_listas(self, settings: dict[str, Any]) -> None:
        listas = settings["permissions"]
        repetidas = set(listas["allow"]) & set(listas["deny"]) | set(listas["allow"]) & set(listas["ask"])
        repetidas |= set(listas["ask"]) & set(listas["deny"])
        assert not repetidas

    def test_env_continua_protegido_contra_leitura_e_escrita(self, settings: dict[str, Any]) -> None:
        deny = settings["permissions"]["deny"]
        assert {"Read(./.env)", "Read(./.env.*)", "Edit(./.env)", "Write(./.env)"} <= set(deny)

    def test_aws_so_e_liberado_com_um_dos_tres_perfis(self, settings: dict[str, Any]) -> None:
        aws = {regra for regra in settings["permissions"]["allow"] if regra.startswith("Bash(aws")}
        perfis = ("zelo-ia-prod-leitura", "zelo-ia-homologacao-leitura", "zelo-ia-homologacao-escrita")
        esperado = {f"Bash(aws --profile {perfil}:*)" for perfil in perfis}
        esperado |= {f"Bash(aws * --profile {perfil}:*)" for perfil in perfis}
        assert aws == esperado


class HookRegistradoTest:
    """O `settings.json` roda o hook em toda ferramenta que a matriz precisa conferir."""

    def _matcher(self, settings: dict[str, Any]) -> str:
        entradas = [
            entrada
            for entrada in settings["hooks"]["PreToolUse"]
            if any("guardar_limites.py" in gancho["command"] for gancho in entrada["hooks"])
        ]
        assert len(entradas) == 1
        return entradas[0]["matcher"]

    @pytest.mark.parametrize("nome", NOMES_QUE_O_MATCHER_COBRE)
    def test_matcher_cobre_a_ferramenta(self, settings: dict[str, Any], nome: str) -> None:
        assert re.fullmatch(self._matcher(settings), nome)

    @pytest.mark.parametrize("nome", ["Read", "Grep", "Glob"])
    def test_matcher_nao_cobre_leitura_de_repositorio(self, settings: dict[str, Any], nome: str) -> None:
        assert not re.fullmatch(self._matcher(settings), nome)

    def test_hook_falha_fechado(self, settings: dict[str, Any]) -> None:
        ganchos = settings["hooks"]["PreToolUse"][0]["hooks"]
        assert ganchos[0]["command"].endswith("|| exit 2")
        assert ganchos[0]["onFailure"] == "block"

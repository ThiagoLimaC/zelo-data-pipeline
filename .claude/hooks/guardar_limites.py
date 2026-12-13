#!/usr/bin/env python3
"""Hook PreToolUse que protege os limites da IA.

A camada principal são as regras `permissions` do settings.json. Este hook é a segunda camada
e barra o que o casamento por prefixo deixa passar: `bash -c`, `eval`, `env`, caminho
absoluto, `git -C`, `GIT_DIR`, alias de git, escrita na API do GitHub, segredo em arquivo, o
`aws` fora da lista fechada e a chamada de MCP que não cabe na matriz de ação por ambiente.
Também devolve a decisão `ask` para o `terraform apply` e o `tofu apply`, porque uma regra
`ask` do settings não vence um bloqueio do hook.

Falha fechado: qualquer erro do script termina com código 2 (e o settings.json registra o
hook com `onFailure: block`). É uma barreira, não um isolamento: uma chamada por script
(python, boto3) não passa por aqui, e o papel no servidor é a fronteira real do SQL. A
proteção de `main` e o desenvolvedor são a última camada.

Entrada:
    JSON do Claude Code no stdin, com `tool_name` e `tool_input`.

Saída:
    Código 2 e mensagem no stderr para bloquear; código 0 para deixar passar, com ou sem um
    JSON `permissionDecision: ask` no stdout.
"""

import json
import os
import re
import shlex
import sys
from typing import Any

EXIT_PASSA = 0
EXIT_BLOQUEIA = 2

# Posição de comando
# Um comando só conta quando está em posição de comando. Aspas soltas, como em
# `grep 'git commit' docs`, não contam. As partes abaixo se juntam em INICIO.

_APOS_SEPARADOR = r"(?:^|[;&|({\n`]\s*|\$\(\s*)"
_APOS_PALAVRA = (
    r"\b(?:then|do|else|time|nice|nohup|sudo|xargs|env|command|exec|eval"
    r"|timeout\s+\S+)\s+"
)
_APOS_SHELL_C = r"(?:\b(?:bash|sh|zsh|dash)\s+(?:-{1,2}\w+\s+)*-\w*c\s+[\"']|\beval\s+[\"'])"
_ATRIBUICOES_E_CAMINHO = r"(?:\w+=\S*\s+)*(?:\S*/)?"

INICIO = f"(?:{_APOS_SEPARADOR}|{_APOS_PALAVRA}|{_APOS_SHELL_C}){_ATRIBUICOES_E_CAMINHO}"
GIT = INICIO + r"git\s+(?:(?:-[cC]\s+\S+|--\S+|-\S+)\s+)*"

# Comandos proibidos
_SUBCOMANDOS_GIT = (
    r"(?:commit|push|am|cherry-pick|update-ref|merge(?!-)|revert|rebase|pull"
    r"|stash(?!\s+(?:list|show)\b)|reset\s+--hard|tag\s+(?!-l\b|--list\b|-n\b)\S|config\s+.*alias\.)"
)
# Apagar ou renomear branch local é liberado, menos a principal. `main`, `master` ou
# `HEAD` depois de uma flag de apagar ou mover (`-d`, `-D`, `-m`, `-M`, mesmo agrupada
# como `-vD`) bloqueiam.
_BRANCH_PROTEGIDA = (
    r"branch\b[^;&|\n]*?\s(?:-[A-Za-z]*[dDmM][A-Za-z]*|--(?:delete|move))(?=\s)"
    r"[^;&|\n]*?\s(?:main|master|HEAD)(?=\s|$)"
)
# `git stash list` e `git stash show` leem; `--output=` e `>` gravam arquivo. O `>` de
# `2>&1` não conta (vem depois de dígito).
_STASH_SAIDA_EM_ARQUIVO = r"stash\s+(?:list|show)\b[^;&|\n]*(?:--output|(?<![\d&])>)"
# O `apply` não está aqui: ele pede aprovação (APPLY) em vez de bloquear. `show`, `output` e
# `state pull|show` despejam o estado, que guarda segredo; os demais alteram o estado.
_ACOES_TERRAFORM = (
    r"(?:destroy|import|show|output|refresh|taint|untaint|force-unlock|workspace\s+delete"
    r"|state\s+(?:rm|mv|push|pull|show|replace-provider))\b"
)
_TERRAFORM = INICIO + r"(?:terraform|tofu)\s+(?:-\S+\s+)*"
APPLY = _TERRAFORM + r"apply\b"
APPLY_DESTROY = _TERRAFORM + r"apply\b[^;&|\n]*\s[\"']?--?destroy\b"

# Arquivo protegido seguido, em qualquer posição do mesmo comando simples, de um leitor.
# Modelos como `.env.example` e `prod.tfvars.example` são permitidos.
_LEITORES = r"(?:cat|less|more|head|tail|grep|sed|awk|source|cp|mv|jq|base64|xxd|od|strings|tac|nl)"
_MODELO = r"(?!\.(?:example|sample|template))"
# Depois do nome pode vir espaço, aspa, `;`, `&`, `|`, `)`, `<` ou `>`.
_FIM_DO_NOME = r"(?=[\s\"';&|)<>]|$)"
_ARQUIVO_ENV = rf"(?<![\w.-])\S*\.env{_MODELO}(?:\.[^\s\"';&|)<>]+)?{_FIM_DO_NOME}"
_ARQUIVO_SEGREDO = (
    rf"(?<![\w.-])\S*(?:\.tfstate(?:\.[^\s\"';&|)<>]+)?|\.tfvars{_MODELO}(?:\.[^\s\"';&|)<>]+)?"
    rf"|secrets\.toml|\.aws/credentials|\.ssh/id_\w+|\.pem|\.p8){_FIM_DO_NOME}"
)
_ARQUIVO_PROTEGIDO = rf"(?:{_ARQUIVO_ENV}|{_ARQUIVO_SEGREDO})"
LER_PROTEGIDO = rf"\b{_LEITORES}\b[^;&|\n]*?\s{_ARQUIVO_PROTEGIDO}"
SOURCE_PONTO_ENV = rf"(?:^|[;&|]\s*)\.\s+{_ARQUIVO_PROTEGIDO}"

PROIBIDOS: list[tuple[str, str]] = [
    (
        GIT + _SUBCOMANDOS_GIT,
        "commit, push e alteração de histórico são do desenvolvedor",
    ),
    (
        GIT + _BRANCH_PROTEGIDA,
        "a branch principal não é apagada nem renomeada pela IA",
    ),
    (
        GIT + _STASH_SAIDA_EM_ARQUIVO,
        "`git stash list` e `git stash show` são só leitura: sem `--output` nem `>`",
    ),
    (
        INICIO + r"git\s+(?:\S+\s+)*-c\s+alias\.",
        "alias de git é um contorno do limite de commit",
    ),
    (
        r"\bGIT_(?:DIR|WORK_TREE)=",
        "redirecionar o repositório do git é um contorno do limite de commit",
    ),
    (
        INICIO + r"gh\s+pr\s+(?:merge|review|close|reopen|edit|ready)\b",
        "mergear, aprovar ou alterar PR é do desenvolvedor",
    ),
    (
        r"\bGH_REPO=",
        "`GH_REPO` redireciona o `gh` para outro repositório",
    ),
    (
        _APOS_SEPARADOR + r"(?:\S*/)?(?:env(?:\s+-\S+)*|set|export(?:\s+-p)?|(?:declare|typeset)\s+-\w*[xp]\w*)"
        r"\s*(?:[;&|)>\n\"']|$)",
        "listar o ambiente do shell expõe as variáveis de segredo (`env`, `set`, `export -p`, `declare -x`)",
    ),
    (
        INICIO + r"printenv\b",
        "`printenv` expõe as variáveis de segredo",
    ),
    (
        r"\$\{?ZELO_|/proc/\S*environ",
        "ler variável `ZELO_*` ou `/proc/*/environ` expõe segredo: as variáveis são do servidor MCP, não da IA",
    ),
    (
        r"\bTF_CLI_ARGS\w*=",
        "`TF_CLI_ARGS` injeta opções no Terraform e escapa da conferência do `apply`",
    ),
    (
        _TERRAFORM + _ACOES_TERRAFORM,
        "a IA não destrói nem altera o estado da infraestrutura: escreve o código e o desenvolvedor executa",
    ),
    (
        APPLY_DESTROY,
        "`apply -destroy` é um `destroy`: a IA não destrói infraestrutura",
    ),
    (
        f"(?:{LER_PROTEGIDO}|{SOURCE_PONTO_ENV})",
        "ler ou copiar `.env`, estado do Terraform, `.tfvars`, `secrets.toml`, credencial da AWS ou chave privada "
        "não é permitido: segredo não entra na sessão",
    ),
]

# Escrita na API do GitHub
ESCRITA_GH_API = re.compile(
    r"\bgh\s+api\b.*"
    r"(?:\s-X\s*|--method[ =]|\s--input\b|\s-[fF]\b|\s--(?:raw-)?field\b)",
    re.IGNORECASE,
)
# Exclusão de branch remota, o único DELETE liberado: `heads/<branch>`, menos a principal.
ENDPOINT_BRANCH_REMOTA = re.compile(r"repos/[^/\s]+/[^/\s]+/git/refs/heads/(?!(?:main|master)$)[^\s]+")
ENDPOINT_LIBERADO = re.compile(r"repos/[^/\s]+/[^/\s]+/(?:milestones(?:/\d+)?|issues(?:/\d+(?:/sub_issues)?)?)")
SEPARADORES = re.compile(r"[;&|\n`#]|\$\(")
FLAGS_COM_VALOR = frozenset(
    {
        "-X", "--method", "-f", "-F", "-H", "--field", "--raw-field", "--input",
        "-q", "--jq", "-t", "--template", "--hostname", "--cache", "-p", "--preview",
    }
)  # fmt: skip

# Segredos
SEGREDOS: list[tuple[str, str]] = [
    (r"AKIA[0-9A-Z]{16}", "chave de acesso da AWS"),
    (r"\b(?:ghp|gho|ghs|github_pat|xox[abp])_?[A-Za-z0-9_-]{20,}", "token de serviço"),
    (r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----", "chave privada"),
    (
        (
            r"(?i)(?:aws_secret_access_key|secret_access_key)\s*[:=]\s*['\"]?"
            r"[A-Za-z0-9/+=]{30,}"
        ),
        "segredo da AWS",
    ),
]

# Credencial em texto: nome sugestivo e valor literal com cara de segredo (16+
# caracteres, com letra e dígito, sem espaço nem chamada de código). Referência a
# variável, ARN, nome de segredo e leitura de ambiente não casam.
CREDENCIAL = re.compile(
    r"(?i)\w*(?:password|passwd|senha|secret|token|api[_-]?key)\w*\s*[:=]\s*"
    r"['\"]([^'\"\s]{16,})['\"]"
)
VALOR_NAO_LITERAL = re.compile(r"(?i)arn:|\$|\{|os\.")

# AWS pela CLI: lista fechada
# Três perfis: leitura na produção, leitura na homologação e escrita só na homologação. A
# lista de leitura espelha a política do módulo `leitura-ia-aws` do Terraform.
PERFIS_AWS: dict[str, tuple[str, bool]] = {
    "zelo-ia-prod-leitura": ("prod", False),
    "zelo-ia-homologacao-leitura": ("homologacao", False),
    "zelo-ia-homologacao-escrita": ("homologacao", True),
}
PREFIXO_BUCKET = {"prod": "zelo-prod-", "homologacao": "zelo-homologacao-"}
BUCKET_DE_ESCRITA = re.compile(r"zelo-homologacao-(?:entrada|bruta|rejeitados)-[\w.-]+")
LEITURA_AWS: dict[str, re.Pattern[str]] = {
    "s3": re.compile(r"ls"),
    "s3api": re.compile(r"list-objects-v2|list-object-versions|head-object|get-bucket-location"),
    "logs": re.compile(r"describe-log-groups|describe-log-streams|filter-log-events|get-log-events"),
    "ecs": re.compile(r"(?:describe|list)-[a-z-]+"),
    "ecr": re.compile(r"describe-images|describe-repositories|list-images"),
    "rds": re.compile(r"describe-db-instances|describe-db-clusters|list-tags-for-resource"),
    "cloudwatch": re.compile(r"describe-alarms|get-metric-data|get-metric-statistics|list-metrics"),
    "secretsmanager": re.compile(r"describe-secret|list-secrets"),
    "sts": re.compile(r"get-caller-identity"),
}
ESCRITA_S3 = frozenset({"cp", "sync", "rm"})
GLOBAIS_AWS_COM_VALOR = frozenset(
    {"--profile", "--region", "--output", "--query", "--color", "--cli-read-timeout", "--cli-connect-timeout"}
)
GLOBAIS_AWS_SEM_VALOR = frozenset({"--no-paginate", "--no-cli-pager", "--no-cli-auto-prompt"})
AWS_PROIBIDAS = ("--endpoint-url", "--no-sign-request", "--debug", "--no-verify-ssl", "--acl", "--grants")
FLAG_REPOSITORIO = re.compile(r"--repo(?:=.*)?|-[A-Za-z]*R.*", re.DOTALL)
AWS_COMANDO = re.compile(INICIO + r"aws(?=\s|$)")
AWS_REDIRECIONAMENTO = re.compile(r"\s\d*>>?\s*\S+|\s\d*>&\d+|\s<\s*\S+")
AWS_VARIAVEL_EMBUTIDA = re.compile(r"\bAWS_[A-Z0-9_]+=")

# MCP: ambiente pelo nome do servidor
# O hook não enxerga o `env` do servidor, então o ambiente é o nome dele, fixo aqui. Servidor
# que não está nesta tabela nem em SERVIDORES_LIVRES bloqueia.
SERVIDORES_LIVRES = frozenset(
    {
        # Documentação e infraestrutura (só consulta)
        "context7",
        "aws-docs",
        "terraform",
        # Conectores do app e das sessões (interface, sessões e configuração do app)
        "ccd_session",
        "ccd_session_mgmt",
        "ccd_turn",
        "ccd_pr",
        "ccd_view",
        "ccd_window",
        "ccd_sidebar",
        "ccd_directory",
        "ccd_host",
        "ccd_connectors",
        "ccd_settings",
        "mcp-registry",
        # Renderização e documentos
        "visualize",
        "easel",
        "1a59c906-04da-521d-bda7-7f71b9f9e01c",
        "3d5e3fc0-4727-4825-8dcd-889006a4c651",
        "5a65892d-e81f-41e8-a4e6-bd1ed23942fd",
        # Navegadores
        "Claude_Browser",
        "claude-in-chrome",
    }
)
# Servidores de que só algumas ferramentas passam. O `terminal` executa comando fora do hook de
# Bash, então só a leitura é livre e `run_in_terminal` segue bloqueado.
FERRAMENTAS_LIVRES: dict[str, frozenset[str]] = {
    "terminal": frozenset({"read_terminal", "list_terminal_tabs"}),
}
SERVIDORES: dict[str, tuple[str, str]] = {
    "snowflake-prod": ("snowflake", "prod"),
    "snowflake-homologacao": ("snowflake", "homologacao"),
    "postgres-prod": ("postgres", "prod"),
    "postgres-homologacao": ("postgres", "homologacao"),
    "dlt": ("dlt", "homologacao"),
    "dbt": ("dbt", "homologacao"),
}
# Ferramentas conhecidas de cada tipo: nome -> (chaves onde vem o SQL, só leitura).
# Sem chave, a ferramenta não recebe SQL. Ferramenta que não está aqui bloqueia.
_SQL_DO_SNOWFLAKE = ("statement", "query", "sql")
FERRAMENTAS: dict[str, dict[str, tuple[tuple[str, ...], bool]]] = {
    "snowflake": {"run_snowflake_query": (_SQL_DO_SNOWFLAKE, False)},
    "postgres": {
        "execute_sql": (("sql",), False),
        "explain_query": (("sql",), False),
        "list_schemas": ((), False),
        "list_objects": ((), False),
        "get_object_details": ((), False),
        "get_top_queries": ((), False),
        "analyze_workload_indexes": ((), False),
        "analyze_query_indexes": ((), False),
        "analyze_db_health": ((), False),
    },
    "dlt": {
        "execute_sql_query": (("sql_select_query", "sql", "query"), True),
        "list_pipelines": ((), False),
        "list_tables": ((), False),
        "get_table_schemas": ((), False),
        "get_table_schema": ((), False),
        "get_pipeline_local_state": ((), False),
        "get_table_schema_diff": ((), False),
        "get_load_table": ((), False),
        "search_docs": ((), False),
        "search_code": ((), False),
    },
    "dbt": {
        "show": (("sql_query", "sql", "query"), True),
        "compile": ((), False),
        "list": ((), False),
        "parse": ((), False),
        "build": ((), False),
        "run": ((), False),
        "test": ((), False),
        "get_lineage_dev": ((), False),
        "get_node_details_dev": ((), False),
        "clone": ((), False),
        "docs": ((), False),
    },
}

# SQL
_LITERAIS_E_COMENTARIOS = re.compile(
    r"--[^\n]*|//[^\n]*|/\*.*?\*/|\$(\w*)\$.*?\$\1\$|'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"",
    re.DOTALL,
)
_SQL_LEITURA = frozenset({"SELECT", "SHOW", "DESCRIBE", "DESC", "EXPLAIN", "WITH"})
_SQL_DML = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|MERGE|DROP|CREATE|ALTER|TRUNCATE|COPY|GRANT|REVOKE|CALL)\b",
    re.IGNORECASE,
)
_SQL_EXPLAIN_ANALYZE = re.compile(r"\bANALY[SZ]E\b", re.IGNORECASE)
_SQL_EXPLAIN_DE_SELECT = re.compile(
    r"\s*EXPLAIN\s*(?:\([^)]*\)|\b(?:ANALY[SZ]E|VERBOSE|USING\s+\w+)\b|\s)*SELECT\b",
    re.IGNORECASE,
)
_SQL_FUNCAO_COM_EFEITO = re.compile(
    r"\b(?:pg_terminate_backend|pg_cancel_backend|set_config|nextval|setval|lo_\w+"
    r"|pg_read_file|pg_read_binary_file|pg_file_write|pg_sleep\w*|pg_reload_conf|pg_rotate_logfile"
    r"|pg_switch_wal|pg_advisory_\w+|pg_stat_reset\w*|pg_ls_\w+|pg_stat_file|pg_\w*replication_slot"
    r"|pg_logical_emit_message|dblink\w*)\b"
    r"|\bSYSTEM\$(?:ABORT|CANCEL|PIPE_FORCE_RESUME|SET_\w+)\w*|\bFOR\s+(?:UPDATE|SHARE)\b",
    re.IGNORECASE,
)
# SQL que roda texto montado em tempo de execução escapa das regras de conta
_SQL_DINAMICO = re.compile(r"\bEXECUTE\s+IMMEDIATE\b|\bDO\s*''|\bIDENTIFIER\s*\(", re.IGNORECASE)
_JINJA_LIBERADO = re.compile(r"\{\{\s*(?:ref|source)\s*\([^)]*\)\s*\}\}")
_SQL_SEGREDO_DA_CONTA: list[re.Pattern[str]] = [
    re.compile(r"\b(?:SHOW|DESC|DESCRIBE)\s+(?:\w+\s+)?(?:SECRET|INTEGRATION)S?\b", re.IGNORECASE),
    re.compile(r"\bACCOUNT_USAGE\s*\.\s*SECRETS?\b", re.IGNORECASE),
]
_SQL_DE_CONTA: list[re.Pattern[str]] = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bDROP\s+(?:DATABASE|WAREHOUSE|ROLE|USER)\b",
        r"\bUSE\s+(?:SECONDARY\s+)?ROLES?\b",
        r"\b(?:GRANT|REVOKE)\b",
        r"\b(?:CREATE|ALTER|DROP)\s+(?:OR\s+REPLACE\s+)?(?:ROLE|USER)\b",
        r"\bALTER\s+(?:WAREHOUSE|RESOURCE\s+MONITOR|ACCOUNT)\b",
        r"\bCOPY\b[^;]*\bPROGRAM\b",
        r"\b(?:CREATE|ALTER|DROP)\s+(?:OR\s+REPLACE\s+)?(?:WAREHOUSE|RESOURCE\s+MONITOR|NETWORK\s+POLICY|SECRET)\b",
        r"\b(?:CREATE|ALTER|DROP)\s+(?:OR\s+REPLACE\s+)?(?:\w+\s+)?INTEGRATION\b",
        r"\bSET\s+ROLE\b|\bALTER\s+SYSTEM\b|\bCREATE\s+EXTENSION\b|\bDROP\s+OWNED\b",
        r"\bCOPY\s+INTO\s+''|\bCOPY\b[^;]*\bTO\s+''|\bURL\s*=",
    )
]


def bloquear(motivo: str) -> None:
    """Avisa o motivo no stderr e termina com o código de bloqueio.

    Args:
        motivo: Frase curta que explica o limite violado.
    """
    print(f"Bloqueado pelo hook de limites da IA: {motivo}.", file=sys.stderr)
    sys.exit(EXIT_BLOQUEIA)


def _metodo_e_endpoint(tokens: list[str]) -> tuple[str, str | None]:
    """Extrai o método HTTP e o endpoint dos argumentos de um `gh api`.

    Args:
        tokens: Palavras do comando, já separadas por `shlex`, a partir de `gh api`.

    Returns:
        Tupla com o método em maiúsculas (vazio se não houver) e o endpoint, ou
        `None` quando nenhum argumento posicional foi encontrado.
    """
    metodo = ""
    endpoint = None
    i = 2
    while i < len(tokens):
        token = tokens[i]
        if token in ("-X", "--method") and i + 1 < len(tokens):
            metodo = tokens[i + 1].upper()
        elif token.startswith("--method="):
            metodo = token.split("=", 1)[1].upper()
        if token in FLAGS_COM_VALOR:
            i += 2
            continue
        if not token.startswith("-") and endpoint is None:
            endpoint = token
        i += 1
    return metodo, endpoint


def endpoint_liberado(comando: str) -> bool:
    """Diz se o comando é um único `gh api` liberado: milestone, issue, sub-issue ou branch.

    Args:
        comando: Linha de comando completa recebida pelo hook.

    Returns:
        True se for um `gh api` isolado, sem encadeamento, cujo endpoint é
        `repos/<o>/<r>/milestones(/N)?`, `repos/<o>/<r>/issues(/N)?` ou
        `repos/<o>/<r>/issues/N/sub_issues` (adicionar sub-issue), desde que o método
        não seja DELETE. O único DELETE liberado é o de
        `repos/<o>/<r>/git/refs/heads/<branch>`, que apaga branch remota (não `main`).
    """
    if SEPARADORES.search(comando):
        return False
    tokens = shlex.split(comando)
    if tokens[:2] != ["gh", "api"]:
        return False
    metodo, endpoint = _metodo_e_endpoint(tokens)
    if metodo == "DELETE":
        return endpoint is not None and ENDPOINT_BRANCH_REMOTA.fullmatch(endpoint) is not None
    return endpoint is not None and ENDPOINT_LIBERADO.fullmatch(endpoint) is not None


def _invocacoes_gh(comando: str) -> list[list[str]]:
    """Separa em palavras cada chamada de `gh` do comando, até o próximo `;`, `&` ou `|`.

    As aspas valem: um `;` dentro do corpo do PR não corta a chamada.
    """
    leitor = shlex.shlex(comando, posix=True, punctuation_chars=True)
    leitor.whitespace_split = True
    invocacoes: list[list[str]] = []
    atual: list[str] | None = None
    for token in leitor:
        if token and set(token) <= set("();&|<>"):
            atual = None
        elif atual is not None:
            atual.append(token)
        elif os.path.basename(token) == "gh":
            atual = []
            invocacoes.append(atual)
    return invocacoes


def conferir_gh_pr_create(comando: str) -> None:
    """Confere o `gh pr create`: só neste repositório e sem ler segredo para o corpo do PR.

    Args:
        comando: Linha de comando completa recebida pelo hook.
    """
    if not re.search(INICIO + r"gh\s+(?:\S+\s+)*?pr\s+create\b", comando):
        return
    try:
        invocacoes = _invocacoes_gh(comando)
    except ValueError:
        bloquear("o `gh pr create` tem aspas que não fecham e não pôde ser conferido")
    for argumentos in invocacoes:
        if "pr" not in argumentos or "create" not in argumentos:
            continue
        for i, argumento in enumerate(argumentos):
            if FLAG_REPOSITORIO.match(argumento):
                bloquear("`gh pr create` abre o PR só neste repositório: sem `--repo` nem `-R`")
            if argumento in ("--body-file", "-F") and i + 1 < len(argumentos):
                arquivo = argumentos[i + 1]
            elif argumento.startswith("--body-file="):
                arquivo = argumento.split("=", 1)[1]
            else:
                continue
            if re.search(_ARQUIVO_PROTEGIDO, arquivo + " "):
                bloquear("o corpo do PR não lê arquivo de segredo")


def _tokens_aws(trecho: str) -> list[str]:
    """Separa em palavras o trecho de um comando `aws`, sem os redirecionamentos.

    O trecho pode vir de dentro de `bash -c "..."`, com a aspa de fechamento no fim: se a
    separação falha, tenta de novo sem ela. Aspa que não fecha termina em bloqueio.
    """
    trecho = AWS_REDIRECIONAMENTO.sub("", trecho)
    for candidato in (trecho, trecho.rstrip().rstrip("\"'")):
        try:
            return shlex.split(candidato)
        except ValueError:
            continue
    bloquear("o comando `aws` tem aspas que não fecham e não pôde ser conferido")
    return []


def _separar_opcoes_aws(tokens: list[str]) -> tuple[str | None, list[str], list[str]]:
    """Separa perfil, `[servico, operacao]` e argumentos de um comando `aws`.

    Args:
        tokens: Palavras depois de `aws`.

    Returns:
        Tupla com o perfil (ou `None`), o cabeçalho (serviço e operação) e os argumentos.
    """
    perfil: str | None = None
    cabecalho: list[str] = []
    argumentos: list[str] = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        nome, igual, valor = token.partition("=")
        if nome in AWS_PROIBIDAS:
            bloquear(f"`{nome}` desvia o `aws` do destino real")
        if nome in GLOBAIS_AWS_COM_VALOR:
            if not igual:
                i += 1
                valor = tokens[i] if i < len(tokens) else ""
            perfil = valor if nome == "--profile" else perfil
        elif token in GLOBAIS_AWS_SEM_VALOR:
            pass
        elif len(cabecalho) < 2 and token.startswith("-"):
            bloquear(f"opção `{token}` do `aws` fora da lista fechada")
        elif len(cabecalho) < 2:
            cabecalho.append(token)
        else:
            argumentos.append(token)
        i += 1
    return perfil, cabecalho, argumentos


def _buckets_aws(argumentos: list[str]) -> list[str]:
    """Lista os buckets citados nos argumentos: URIs `s3://` e a opção `--bucket`."""
    buckets = [a[5:].split("/", 1)[0] for a in argumentos if a.startswith("s3://")]
    for i, argumento in enumerate(argumentos):
        if argumento == "--bucket" and i + 1 < len(argumentos):
            buckets.append(argumentos[i + 1])
        elif argumento.startswith("--bucket="):
            buckets.append(argumento.split("=", 1)[1])
    return buckets


def _conferir_aws(trecho: str) -> None:
    """Bloqueia o comando `aws` que sai da lista fechada, do perfil ou dos buckets do ambiente.

    Args:
        trecho: O que vem depois de `aws` no comando, até o próximo separador.
    """
    tokens = _tokens_aws(trecho)
    if any("file://" in t or "fileb://" in t for t in tokens):
        bloquear("`file://` e `fileb://` leem arquivo local e entregam o conteúdo à AWS")
    perfil, cabecalho, argumentos = _separar_opcoes_aws(tokens)
    if perfil not in PERFIS_AWS:
        bloquear("o `aws` exige `--profile` com um dos três perfis da IA")
    ambiente, pode_escrever = PERFIS_AWS[perfil]  # type: ignore[index]
    if len(cabecalho) != 2:
        bloquear("o `aws` sem serviço e operação não é liberado")
    servico, operacao = cabecalho
    for bucket in _buckets_aws(argumentos):
        if not bucket.startswith(PREFIXO_BUCKET[ambiente]):
            bloquear(f"o bucket `{bucket}` não é do ambiente do perfil `{perfil}`")
    if servico == "s3" and operacao in ESCRITA_S3:
        _conferir_s3_cp_sync_rm(operacao, argumentos, pode_escrever)
    elif servico not in LEITURA_AWS or not LEITURA_AWS[servico].fullmatch(operacao):
        bloquear(f"`aws {servico} {operacao}` está fora da lista fechada")


def _conferir_caminho_local(caminho: str) -> None:
    """Bloqueia o caminho local de `s3 cp|sync` fora do repositório e do diretório temporário.

    Ler fora deles é proibido pela matriz, e subir o arquivo para o S3 seria um jeito de ler.
    """
    partes = caminho.split("/")
    pasta_do_projeto = os.environ.get("CLAUDE_PROJECT_DIR", "").rstrip("/")
    dentro = caminho.startswith("/tmp/") or (pasta_do_projeto and caminho.startswith(pasta_do_projeto + "/"))
    if ".." in partes or caminho.startswith(("~", "$")) or (caminho.startswith("/") and not dentro):
        bloquear("o caminho local de `s3 cp|sync` fica no repositório ou no diretório temporário da sessão")


def _conferir_s3_cp_sync_rm(operacao: str, argumentos: list[str], pode_escrever: bool) -> None:
    """Confere `s3 cp|sync|rm`: leitura de objeto para a saída padrão, ou escrita na homologação.

    Args:
        operacao: `cp`, `sync` ou `rm`.
        argumentos: Argumentos depois da operação.
        pode_escrever: Se o perfil é o de escrita da homologação.
    """
    if pode_escrever:
        buckets = _buckets_aws(argumentos)
        if not buckets or not all(BUCKET_DE_ESCRITA.fullmatch(b) for b in buckets):
            bloquear("a escrita no S3 só vale nos buckets de entrada, bruta e rejeitados da homologação")
        for caminho in (a for a in argumentos if not a.startswith(("-", "s3://"))):
            _conferir_caminho_local(caminho)
        return
    leitura_de_objeto = operacao == "cp" and len(argumentos) == 2 and argumentos[0].startswith("s3://")
    if not (leitura_de_objeto and argumentos[1] == "-"):
        bloquear(f"`aws s3 {operacao}` só lê (`cp s3://... -`) com perfil de leitura")


def _trecho_do_comando(resto: str, embrulho: str) -> str:
    """Corta o texto no fim do comando: `;`, `&`, `|`, quebra de linha, crase ou `)` fora de aspas.

    Args:
        resto: O que vem depois de `aws`.
        embrulho: Aspa de um `bash -c "..."` ou `eval "..."` que contém o comando, ou vazio.
            Ela também termina o trecho.
    """
    aspa = ""
    for i, letra in enumerate(resto):
        if aspa:
            aspa = "" if letra == aspa else aspa
        elif letra in "\"'" and letra != embrulho:
            aspa = letra
        elif letra == embrulho or letra in ";&|\n`)":
            return resto[:i]
    return resto


def conferir_aws(comando: str) -> None:
    """Bloqueia todo `aws` em posição de comando que não esteja na lista fechada.

    Args:
        comando: Linha de comando completa recebida pelo hook.
    """
    achados = list(AWS_COMANDO.finditer(comando))
    if not achados:
        return
    if AWS_VARIAVEL_EMBUTIDA.search(comando):
        bloquear("variável `AWS_*` embutida no comando troca a credencial do perfil")
    for achado in achados:
        embrulho = re.search(r"(?:-\w*c|\beval)\s+([\"'])\s*(?:\S+=\S*\s+)*(?:\S*/)?$", achado.group(0))
        _conferir_aws(_trecho_do_comando(comando[achado.end() :], embrulho.group(1) if embrulho else ""))


def conferir_shell(comando: str) -> str | None:
    """Bloqueia o comando de shell que viole um limite da IA.

    Args:
        comando: Linha de comando completa recebida pelo hook.

    Returns:
        O motivo para pedir aprovação do desenvolvedor (`apply` de infraestrutura), ou
        `None` quando o comando só passa.
    """
    for padrao, motivo in PROIBIDOS:
        if re.search(padrao, comando):
            bloquear(motivo)
    if ESCRITA_GH_API.search(comando) and not endpoint_liberado(comando):
        bloquear(
            "escrever na API do GitHub é do desenvolvedor (só milestone, issue e sub-issue, em `ask`, são liberadas)"
        )
    conferir_gh_pr_create(comando)
    conferir_aws(comando)
    if re.search(APPLY, comando):
        return "o `apply` de infraestrutura é do desenvolvedor: aprove ou negue esta ação"
    return None


def conferir_segredo(texto: str) -> None:
    """Bloqueia o texto que pareça conter segredo ou credencial literal.

    Args:
        texto: Comando de shell ou conteúdo que será gravado em arquivo.
    """
    for padrao, nome in SEGREDOS:
        if re.search(padrao, texto):
            bloquear(f"o conteúdo parece conter {nome}. Nenhum segredo entra no repositório")
    for achado in CREDENCIAL.finditer(texto):
        valor = achado.group(1)
        tem_letra = re.search(r"[A-Za-z]", valor)
        tem_digito = re.search(r"\d", valor)
        if tem_letra and tem_digito and not VALOR_NAO_LITERAL.match(valor):
            bloquear("o conteúdo parece conter uma credencial em texto. Nenhum segredo entra no repositório")


def _limpar_sql(sql: str) -> str:
    """Troca comentários por espaço e literais por `''`; identificador entre aspas perde as aspas.

    O identificador entre aspas segue visível porque `"SECRETS"` e `"pg_terminate_backend"(1)`
    valem o mesmo que sem aspas.
    """

    def trocar(achado: re.Match[str]) -> str:
        texto = achado.group(0)
        if texto.startswith(("--", "//", "/*")):
            return " "
        if texto.startswith('"'):
            return texto[1:-1].replace('""', '"')
        return "''"

    return _LITERAIS_E_COMENTARIOS.sub(trocar, sql)


def _conferir_sql_leitura(sql: str, limpo: str) -> None:
    """Bloqueia o SQL que não seja uma única instrução de leitura.

    Args:
        sql: Texto original.
        limpo: Texto sem comentários e sem literais.
    """
    if "\\" in sql:
        bloquear("SQL com barra invertida não é conferido: escapes diferem entre Snowflake e Postgres")
    instrucao = limpo.strip()
    instrucao = instrucao[:-1].rstrip() if instrucao.endswith(";") else instrucao
    if not instrucao or ";" in instrucao:
        bloquear("só uma instrução SQL de leitura é liberada")
    primeira = re.match(r"[\s(]*(\w+)", instrucao)
    palavra = primeira.group(1).upper() if primeira else ""
    if palavra not in _SQL_LEITURA:
        bloquear(f"SQL que começa por `{palavra or '?'}` não é leitura")
    if re.search(r"\{\{|\{%", _JINJA_LIBERADO.sub("", sql)):
        bloquear("Jinja além de `ref` e `source` executa código e não é leitura")
    if palavra in ("SELECT", "WITH", "EXPLAIN") and re.search(r"\bINTO\b", instrucao, re.IGNORECASE):
        bloquear("`SELECT ... INTO` cria tabela e não é leitura")
    if palavra == "WITH" and _SQL_DML.search(instrucao):
        bloquear("`WITH` com instrução de escrita dentro não é leitura")
    if palavra == "EXPLAIN" and _SQL_EXPLAIN_ANALYZE.search(instrucao):
        if not _SQL_EXPLAIN_DE_SELECT.match(instrucao):
            bloquear("`EXPLAIN ANALYZE` executa a consulta e só vale para `SELECT`")
    if _SQL_FUNCAO_COM_EFEITO.search(instrucao):
        bloquear("função com efeito (sessão, sequência, arquivo ou outro banco) não é leitura")


def _conferir_sql(sql: str, ambiente: str, somente_leitura: bool) -> None:
    """Confere um SQL contra as regras do ambiente do servidor.

    Args:
        sql: Texto da consulta.
        ambiente: `prod` ou `homologacao`.
        somente_leitura: Se a ferramenta só deve executar leitura mesmo na homologação.
    """
    limpo = _limpar_sql(sql)
    if ambiente == "prod" or somente_leitura:
        _conferir_sql_leitura(sql, limpo)
    if any(padrao.search(limpo) for padrao in _SQL_SEGREDO_DA_CONTA):
        bloquear("segredo e integração da conta não são lidos pela IA")
    if ambiente == "homologacao":
        if re.search(r"\bZELO_PROD\b|ZELO_PROD_", sql, re.IGNORECASE):
            bloquear("a homologação não cita objeto de produção (`ZELO_PROD_`): a conta do Snowflake é a mesma")
        if any(padrao.search(limpo) for padrao in _SQL_DE_CONTA):
            bloquear("papel, usuário, permissão, warehouse e conta não são alterados pela IA")
        if _SQL_DINAMICO.search(limpo):
            bloquear("SQL montado em tempo de execução (`EXECUTE IMMEDIATE`, `DO`, `IDENTIFIER`) escapa da conferência")


def conferir_mcp(ferramenta: str, entrada: dict[str, Any]) -> None:
    """Bloqueia a chamada de MCP que não cabe na matriz de ação por ambiente.

    O ambiente vem do nome do servidor (`mcp__<servidor>__<ferramenta>`), pela tabela
    `SERVIDORES`. Servidor ou ferramenta desconhecidos bloqueiam.

    Args:
        ferramenta: Nome completo da ferramenta, como o Claude Code o envia.
        entrada: `tool_input` da chamada.
    """
    partes = ferramenta.split("__", 2)
    if len(partes) != 3 or not partes[1] or not partes[2]:
        bloquear("nome de ferramenta MCP fora do formato `mcp__<servidor>__<ferramenta>`")
    _, servidor, nome = partes
    if servidor in SERVIDORES_LIVRES:
        return
    if servidor in FERRAMENTAS_LIVRES:
        if nome not in FERRAMENTAS_LIVRES[servidor]:
            bloquear(f"ferramenta `{nome}` do servidor `{servidor}` executa fora do hook")
        return
    if servidor not in SERVIDORES:
        bloquear(f"servidor MCP `{servidor}` fora da tabela de ambientes do hook")
    tipo, ambiente = SERVIDORES[servidor]
    if nome not in FERRAMENTAS[tipo]:
        bloquear(f"ferramenta `{nome}` do servidor `{servidor}` fora da lista conhecida")
    chaves, somente_leitura = FERRAMENTAS[tipo][nome]
    if not chaves:
        return
    textos = [entrada[c] for c in chaves if isinstance(entrada.get(c), str)]
    if not textos:
        bloquear("a chamada não traz o texto SQL em um campo conhecido")
    for texto in textos:
        _conferir_sql(texto, ambiente, somente_leitura)


def tratar(evento: dict[str, Any]) -> str | None:
    """Aplica as conferências adequadas à ferramenta do evento.

    Args:
        evento: JSON do Claude Code já convertido, com `tool_name` e `tool_input`.

    Returns:
        O motivo para pedir aprovação do desenvolvedor, ou `None` se a chamada só passa.
    """
    ferramenta = evento.get("tool_name", "")
    entrada = evento.get("tool_input") or {}
    if not isinstance(entrada, dict):
        bloquear("entrada da ferramenta fora do formato esperado")
    if ferramenta == "Bash":
        comando = entrada.get("command", "")
        pedido = conferir_shell(comando)
        conferir_segredo(comando)
        return pedido
    if ferramenta in ("Write", "Edit"):
        conferir_segredo(entrada.get("content") or entrada.get("new_string") or "")
    elif ferramenta.startswith("mcp__"):
        conferir_mcp(ferramenta, entrada)
    return None


def main() -> int:
    """Lê o evento do stdin e decide se a chamada passa, pede aprovação ou é bloqueada.

    Returns:
        Código de saída: 0 para deixar passar (com a decisão `ask` no stdout, quando a
        ação pede aprovação), 2 para bloquear. Qualquer erro do próprio script também
        bloqueia (falha fechado).
    """
    try:
        pedido = tratar(json.load(sys.stdin))
    except SystemExit:
        raise
    except Exception as erro:  # noqa: BLE001 - falha fechado: erro do script bloqueia
        print(
            f"Hook de limites falhou ({type(erro).__name__}): bloqueado por segurança.",
            file=sys.stderr,
        )
        return EXIT_BLOQUEIA
    if pedido:
        saida = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason": pedido,
            }
        }
        print(json.dumps(saida, ensure_ascii=False))
    return EXIT_PASSA


if __name__ == "__main__":
    sys.exit(main())

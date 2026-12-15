#!/usr/bin/env python3
"""Hook PreToolUse que protege os limites da IA.

A camada principal são as regras `permissions` do settings.json. Este hook é a segunda camada
e barra o que o casamento por prefixo deixa passar: `bash -c`, `eval`, `env`, caminho
absoluto, `git -C`, `GIT_DIR`, alias de git, escrita na API do GitHub, segredo em arquivo, o
`aws` fora da lista fechada e a chamada de MCP que não cabe na matriz de ação por ambiente.
Também devolve a decisão `ask` para o `terraform apply` e o `tofu apply`, porque uma regra
`ask` do settings não vence um bloqueio do hook.

O comando de shell é conferido de duas formas. O texto cru (sem o corpo dos heredocs) passa
pelas regras de regex, e o comando tokenizado com `shlex` passa pelas mesmas regras de nome
de comando, comando simples por comando simples, depois de tirar aspas e barra invertida de
cada palavra (`"terraform" apply` e `aws` com barra na frente valem o mesmo que sem elas). Arquivo de segredo
só barra como argumento de um comando que não esteja na lista dos que não leem conteúdo, e o
padrão de `grep` não conta como alvo. O corpo de um heredoc com delimitador entre aspas é
dado, exceto quando o consome um shell ou um interpretador; sem aspas, o shell o expande, e
`$(...)`, crase e `$ZELO_*` no corpo são conferidos. O `<<` só é heredoc fora de aspas, de
comentário, de crase, de aritmética e de `${...}`; na dúvida o corpo fica no texto e é
conferido como comando.

Falha fechado: qualquer erro do script termina com código 2 (e o settings.json registra o
hook com `onFailure: block`). É uma barreira, não um isolamento: uma chamada por script
(python, boto3) não passa por aqui, e o papel no servidor é a fronteira real do SQL. A
proteção de `main` e o desenvolvedor são a última camada.

Resíduos aceitos, porque o hook é por texto:
- Script lido de arquivo (`python x.py`, `bash x.sh`) e código montado em tempo de execução
  não são conferidos. O interpretador com `-c` ou `-e` que cita o ambiente é barrado.
- Nome de comando que vem de variável (`$x iam list-users`) não é resolvido.
- O sufixo do bucket de escrita (`zelo-homologacao-<tipo>-<sufixo>`) não é conferido: o
  papel de escrita no servidor limita os buckets reais.
- As listas de função com efeito e de DDL de conta valem pelo critério descrito junto delas;
  o que sobrar é limitado pelo papel no servidor.
- Heredoc gravado em arquivo e executado depois (`cat <<EOF > x.sh`, depois `bash x.sh`).
- Nome de arquivo montado por substituição de comando (`cat $(echo .env)`) ou por glob.
- Leitor ou lançador fora das listas (`ssh host cmd`, `fish -c`, `su -c`, `psql` com comando de shell) e
  texto entregue a um shell por pipe, here-string ou substituição de processo
  (`echo cmd | sh`, `bash <<< cmd`, `source <(echo cmd)`).
- Expansão de chaves (`{git,commit}`) e opção global do `gh` antes do subcomando `api`.
- Código de interpretador montado em tempo de execução ou que chama `os.system('env')`, e
  outros leitores do ambiente fora da lista (`jq -n env`, `awk` com `ENVIRON`, `lua`, `Rscript`).
- `$(cat <<'EOF' ... EOF)` em posição de comando ou de `eval` (o resultado vira comando) e
  filtro de caminho do git que cita o nome do arquivo (`git log -- '*.tfvars'`, `-S.env`),
  que é barrado por falso positivo.
- Palavra com dezenas de milhares de caracteres: o regex cru é quadrático e pode estourar o
  tempo do hook.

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
from typing import Any, NoReturn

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
_OPCAO_GIT_COM_VALOR = r"--(?:git-dir|work-tree|namespace|exec-path|super-prefix|config-env)\s+\S+"
GIT = INICIO + rf"git\s+(?:(?:-[cC]\s+\S+|{_OPCAO_GIT_COM_VALOR}|--\S+|-\S+)\s+)*"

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

# Arquivo protegido como argumento de qualquer comando que não esteja em NAO_LEITORES.
# Modelos como `.env.example` e `prod.tfvars.example` são permitidos.
_MODELO = r"(?!\.(?:example|sample|template))"
# Depois do nome pode vir espaço, aspa, `;`, `&`, `|`, `)`, `<` ou `>`.
_FIM_DO_NOME = r"(?=[\s\"';&|)<>]|$)"
_ARQUIVO_ENV = rf"(?<![\w.-])\S*\.env{_MODELO}(?:\.[^\s\"';&|)<>]+)?{_FIM_DO_NOME}"
_ARQUIVO_SEGREDO = (
    rf"(?<![\w.-])\S*(?:\.tfstate(?:\.[^\s\"';&|)<>]+)?|\.tfvars{_MODELO}(?:\.[^\s\"';&|)<>]+)?"
    rf"|secrets\.toml|\.aws/credentials|\.ssh/id_\w+|\.pem|\.p8){_FIM_DO_NOME}"
)
_ARQUIVO_PROTEGIDO = rf"(?:{_ARQUIVO_ENV}|{_ARQUIVO_SEGREDO})"
MENSAGEM_LER_PROTEGIDO = (
    "ler ou copiar `.env`, estado do Terraform, `.tfvars`, `secrets.toml`, credencial da AWS ou chave privada "
    "não é permitido: segredo não entra na sessão"
)

MENSAGEM_ZELO = "ler variável `ZELO_*` ou `/proc/*/environ` expõe segredo: as variáveis são do servidor MCP, não da IA"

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
        MENSAGEM_ZELO,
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
]

# Comandos que não leem o conteúdo de um arquivo citado como argumento: listam, testam, imprimem
# o próprio argumento ou só o consomem sem exibi-lo (`terraform` lê `.tfvars`; o estado e a
# saída dele já são barrados em PROIBIDOS).
NAO_LEITORES = frozenset({"ls", "test", "[", "[[", "stat", "echo", "printf", "terraform", "tofu"})
# Subcomandos do git que só citam o caminho, sem exibir o conteúdo.
GIT_NAO_LEITOR = frozenset({"add", "check-ignore", "ls-files", "status", "rm"})
# Comandos que buscam um padrão: o primeiro argumento (ou o de `-e`) é o padrão, e não o alvo.
BUSCADORES = frozenset({"grep", "egrep", "fgrep", "zgrep", "rg", "ag", "ack"})
# `gh` só lê arquivo pelas opções abaixo ou por `@arquivo`; texto de título e corpo é dado.
GH_OPCOES_DE_ARQUIVO = frozenset({"--input", "--body-file", "-F", "--field", "--notes-file"})
FIND_EXECUTA = frozenset({"-exec", "-execdir", "-ok", "-okdir"})

# Palavras depois das quais vem outro comando. O que vem a seguir é conferido como comando.
EMBRULHOS = frozenset(
    {
        "sudo", "doas", "nohup", "time", "nice", "ionice", "command", "exec", "env", "xargs", "timeout",
        "stdbuf", "setsid", "builtin", "watch", "uv", "uvx", "poetry", "pipx", "npx", "bunx",
        "if", "then", "do", "else", "elif", "while", "until", "!", "{",
    }
)  # fmt: skip
# Lançadores cujo primeiro argumento posicional não é o comando (`flock arquivo cmd`,
# `taskset máscara cmd`, `chroot pasta cmd`): todo sufixo é um candidato.
EMBRULHOS_COM_ARGUMENTO = frozenset(
    {"flock", "taskset", "chroot", "unshare", "strace", "ltrace", "busybox", "parallel", "tmux", "script"}
)
_DURACAO = re.compile(r"\d+(?:\.\d+)?[smhd]?")
# Subcomando de um lançador (`uv run`, `pipx run`, `npx`...) que executa o comando seguinte.
SUBCOMANDOS_DE_EXECUCAO = frozenset({"run", "exec", "x", "tool"})
SHELLS = frozenset({"bash", "sh", "zsh", "dash", "ksh"})
_INTERPRETADORES = r"python[\d.]*|node(?:js)?|perl|ruby|php|deno|bun"
INTERPRETADORES = re.compile(_INTERPRETADORES)
# Opção que passa o código na linha de comando, sozinha ou agrupada (`-c`, `-e`, `-le`, `-r`,
# `--eval`, `--print`) ou com o código colado (`-cimport`). Só vale junto de INTERPRETADOR_LE_AMBIENTE.
OPCAO_DE_CODIGO = re.compile(r"-[A-Za-z]*[ceEpr]|--(?:eval|print)")
# Interpretador com código na linha de comando que lê o ambiente (`os.environ`, `getenv`,
# `process.env`, `$ENV{}`, `%ENV`, `ENV[]`, `$_ENV`, `$_SERVER`).
INTERPRETADOR_LE_AMBIENTE = re.compile(
    r"\benvironb?\b|\bgetenvb?\b|\bprocess\.env\b|\bprocess\[|\bDeno\.env\b|[$%]_?ENV\b|\$_SERVER\b|\bENV[\[{.]"
)
# Opção de interpretador que recebe um valor separado e que vem antes do script ou do código.
OPCAO_COM_VALOR_DE_INTERPRETADOR = frozenset({"-W", "-X", "--require", "--import", "--loader"})
_ANTES_DO_NOME = r"(?<![\w.-])(?:[\w./-]*/)?"
_NOME_DE_SHELL = re.compile(_ANTES_DO_NOME + r"(?:bash|sh|zsh|dash|ksh|eval|source)(?![\w-])|/dev/stdin")
_NOME_DE_SHELL_OU_INTERPRETADOR = re.compile(_ANTES_DO_NOME + rf"(?:{_INTERPRETADORES})(?![\w-])")
_HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([A-Za-z_]\w*))")
_CRASE = re.compile(r"(?<!\\)`([^`]*)`")
SUBSTITUICAO = "__subst__"
_ATRIBUICAO = re.compile(r"[A-Za-z_]\w*=")
_PONTUACAO = frozenset("();&|<>")
PROFUNDIDADE_MAXIMA = 6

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
# Critério da lista de funções com efeito: entra a função que a documentação oficial descreve
# como de sinal, de controle ou de administração (muda o estado do servidor, da sessão ou de
# arquivos, ou lê arquivo do servidor), e não só consulta o catálogo. Fontes: PostgreSQL,
# "System Administration Functions" (funções de sinal, de cópia de segurança, de recuperação, de
# replicação, de arquivo e de trava consultiva) e "Sequence Manipulation Functions"; Snowflake,
# funções de controle do sistema (`SYSTEM$`), como `SYSTEM$ABORT_SESSION`,
# `SYSTEM$CANCEL_QUERY` e `SYSTEM$PIPE_FORCE_RESUME`. O que a lista deixar passar é limitado
# pelo papel no servidor.
_SQL_FUNCAO_COM_EFEITO = re.compile(
    r"\b(?:pg_terminate_backend|pg_cancel_backend|pg_log_backend_memory_contexts|set_config|nextval|setval|lo_\w+"
    r"|pg_read_file|pg_read_binary_file|pg_file_\w+|pg_logdir_ls|pg_sleep\w*|pg_reload_conf|pg_rotate_logfile"
    r"|pg_switch_wal|pg_(?:try_)?advisory_\w+|pg_stat_reset\w*|pg_stat_statements_reset|pg_ls_\w+|pg_stat_file"
    r"|pg_\w*replication_slot\w*|pg_logical_slot_\w+|pg_replication_origin_\w+|pg_logical_emit_message"
    r"|pg_(?:backup_start|backup_stop|start_backup|stop_backup|create_restore_point|promote|export_snapshot)"
    r"|pg_wal_replay_(?:pause|resume)|pg_notify|dblink\w*)\b"
    r"|\bSYSTEM\$(?:[A-Z_]*_)?(?:ABORT|CANCEL|WAIT|SET|UNSET|ENABLE|DISABLE|REGISTER|AUTHORIZE|REVOKE|RESTORE"
    r"|START|STOP|RESUME|SUSPEND|CLEANUP|UNBLOCK|SEND|LOG|FORCE|GENERATE|MIGRATE|ADD|LINK|CREATE|DELETE|PURGE)(?:_\w*)?\b"
    r"|\bSYSTEM\$\w*(?:SECRET|TOKEN|CREDENTIAL)\w*"
    r"|\bFOR\s+(?:NO\s+KEY\s+UPDATE|KEY\s+SHARE|UPDATE|SHARE)\b",
    re.IGNORECASE,
)
# SQL que roda texto montado em tempo de execução escapa das regras de conta
_SQL_DINAMICO = re.compile(r"\bEXECUTE\s+IMMEDIATE\b|\bDO\s*''|\bIDENTIFIER\s*\(", re.IGNORECASE)
_JINJA_LIBERADO = re.compile(r"\{\{\s*(?:ref|source)\s*\([^)]*\)\s*\}\}")
_SQL_SEGREDO_DA_CONTA: list[re.Pattern[str]] = [
    re.compile(r"\b(?:SHOW|DESC|DESCRIBE)\s+(?:\w+\s+)?(?:SECRET|INTEGRATION)S?\b", re.IGNORECASE),
    re.compile(r"\bACCOUNT_USAGE\s*\.\s*SECRETS?\b", re.IGNORECASE),
]
# Critério da lista de DDL de conta: entra o comando que cria, altera ou apaga objeto que a
# documentação oficial coloca no nível da conta (Snowflake) ou do cluster (PostgreSQL), fora de
# um banco ou schema: papel, usuário, permissão, warehouse, monitor de recurso, políticas de
# rede, senha, sessão e autenticação, integração, segredo, grupo de replicação e de failover,
# conexão, compartilhamento, conta e, no PostgreSQL, tablespace, publicação, assinatura,
# servidor externo e gatilho de evento. O que sobrar é limitado pelo papel no servidor.
_SQL_DE_CONTA: list[re.Pattern[str]] = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\b(?:CREATE|ALTER|DROP)\s+(?:OR\s+REPLACE\s+)?(?:PASSWORD|SESSION|AUTHENTICATION|PACKAGES)\s+POLICY\b",
        r"\b(?:CREATE|ALTER|DROP)\s+(?:OR\s+REPLACE\s+)?(?:REPLICATION|FAILOVER)\s+GROUP\b",
        r"\b(?:CREATE|ALTER|DROP)\s+(?:OR\s+REPLACE\s+)?(?:CONNECTION|MANAGED\s+ACCOUNT|ACCOUNT|SHARE|ORGANIZATION)\b",
        r"\b(?:CREATE|ALTER|DROP)\s+(?:OR\s+REPLACE\s+)?(?:TABLESPACE|PUBLICATION|SUBSCRIPTION|SERVER"
        r"|FOREIGN\s+DATA\s+WRAPPER|USER\s+MAPPING|EVENT\s+TRIGGER|GROUP)\b",
        r"\bREASSIGN\s+OWNED\b|\bLOAD\s+''",
        r"\b(?:CREATE|ALTER|DROP)\s+(?:OR\s+REPLACE\s+)?(?:EXTERNAL\s+VOLUME|COMPUTE\s+POOL)\b",
        r"\bSET\s+(?:SESSION|LOCAL)\s+AUTHORIZATION\b|\b(?:SET\s+LOCAL|RESET)\s+ROLE\b",
        r"\bDROP\s+(?:DATABASE|WAREHOUSE|ROLE|USER)\b",
        r"\bUSE\s+(?:SECONDARY\s+)?ROLES?\b",
        r"\b(?:GRANT|REVOKE)\b",
        r"\b(?:CREATE|ALTER|DROP)\s+(?:OR\s+REPLACE\s+)?(?:ROLE|USER)\b",
        r"\bALTER\s+(?:WAREHOUSE|RESOURCE\s+MONITOR|ACCOUNT)\b",
        r"\bCOPY\b[^;]*\bPROGRAM\b",
        r"\b(?:CREATE|ALTER|DROP)\s+(?:OR\s+REPLACE\s+)?(?:WAREHOUSE|RESOURCE\s+MONITOR|NETWORK\s+POLICY|SECRET)\b",
        r"\b(?:CREATE|ALTER|DROP)\s+(?:OR\s+REPLACE\s+)?(?:\w+\s+){0,2}INTEGRATION\b",
        r"\bSET\s+ROLE\b|\bALTER\s+SYSTEM\b|\bCREATE\s+EXTENSION\b|\bDROP\s+OWNED\b",
        r"\bCOPY\s+INTO\s+''|\bCOPY\b[^;]*\bTO\s+''|\bURL\s*=",
    )
]


def bloquear(motivo: str) -> NoReturn:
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
    leitor.commenters = ""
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


MENSAGEM_GH_API = (
    "escrever na API do GitHub é do desenvolvedor (só milestone, issue e sub-issue, em `ask`, são liberadas)"
)
MENSAGEM_APPLY = "o `apply` de infraestrutura é do desenvolvedor: aprove ou negue esta ação"
MENSAGEM_ASPAS = "o comando tem aspas que não fecham e não pôde ser conferido"


def _eh_protegido(palavra: str) -> bool:
    """Diz se a palavra cita um arquivo de segredo (`.env`, estado do Terraform, chave, etc.)."""
    return re.search(_ARQUIVO_PROTEGIDO, palavra) is not None


def _le_arquivo_protegido(codigo: str) -> bool:
    """Diz se alguma linha do código abre, lê ou carrega um arquivo de segredo.

    Só citar o nome (num texto, por exemplo) não conta: a linha precisa ter uma chamada de leitura.
    """
    return any(
        _eh_protegido(linha) and re.search(r"open|read|load|dotenv|file|cat\b", linha, re.IGNORECASE)
        for linha in codigo.splitlines()
    )


def _nome_do_comando(palavra: str) -> str:
    """Devolve o nome do comando sem o caminho (`/usr/bin/git` vira `git`)."""
    return os.path.basename(palavra)


class _Aspas:
    """Acompanha aspas, `$(...)`, `$((...))` e comentário enquanto se percorre um texto de shell.

    Serve para achar o `<<` de heredoc só onde o shell o leria: fora de aspas, de comentário e
    de aritmética, mas dentro de `$(...)` mesmo que ele esteja entre aspas duplas.
    """

    def __init__(self) -> None:
        self.aspa = ""
        self.pilha: list[list[Any]] = []
        self.contexto = 0
        self.crase = False

    @property
    def livre(self) -> bool:
        """Diz se o próximo caractere está onde o shell leria um `<<` como heredoc.

        Não está: dentro de aspas, de crase, de aritmética (`$((`, `((`, `$[`) e de `${...}`. Na
        dúvida o `<<` não é heredoc, e o corpo que sobra no texto é conferido como comando.
        """
        return self.aspa == "" and not self.contexto and not self.crase

    def consumir(self, texto: str, i: int) -> int:
        """Atualiza o estado com o caractere em `i` e devolve quantos caracteres consumiu."""
        letra = texto[i]
        if self.aspa == "'":
            self.aspa = "" if letra == "'" else self.aspa
            return 1
        if self.aspa == "$'":
            self.aspa = "" if letra == "'" else self.aspa
            return 2 if letra == "\\" else 1
        if letra == "\\":
            return 2
        if letra == "`":
            self.crase = not self.crase
            return 1
        if self.aspa == '"':
            return self._em_aspas_duplas(texto, i)
        return self._fora_de_aspas(texto, i)

    def _em_aspas_duplas(self, texto: str, i: int) -> int:
        """Consome um caractere entre aspas duplas; `$(...)` abre um contexto de comando."""
        if texto.startswith("$(", i) and not texto.startswith("$((", i):
            self.pilha.append([self.aspa, 1])
            self.aspa = ""
            return 2
        self.aspa = "" if texto[i] == '"' else self.aspa
        return 1

    def _fora_de_aspas(self, texto: str, i: int) -> int:
        """Consome um caractere fora de aspas: abre aspas, aritmética, `${...}`, `$(...)` ou comentário."""
        letra = texto[i]
        if texto.startswith("$'", i):
            self.aspa = "$'"
            return 2
        if letra in "'\"":
            self.aspa = letra
            return 1
        for abertura, abertos in (("$((", 2), ("((", 2), ("$[", 1), ("${", 1)):
            if texto.startswith(abertura, i):
                self.contexto += abertos
                return len(abertura)
        if texto.startswith("$(", i):
            self.pilha.append([self.aspa, 1])
            return 2
        if letra in "([{":
            self._contar(1, letra)
        elif letra in ")]}":
            self._contar(-1, letra)
        elif letra == "#" and (i == 0 or texto[i - 1] in " \t\n;&|()"):
            fim = texto.find("\n", i)
            return (len(texto) if fim == -1 else fim) - i
        return 1

    def _contar(self, delta: int, letra: str) -> None:
        """Conta os delimitadores de um contexto sem heredoc ou os parênteses de um `$(...)` aberto."""
        if self.contexto:
            self.contexto += delta
        elif self.pilha and letra in "()":
            self.pilha[-1][1] += delta
            if self.pilha[-1][1] == 0:
                self.aspa = self.pilha.pop()[0]


def _fim_do_heredoc(texto: str, inicio: int, etiqueta: str, tabulado: bool) -> tuple[int, int] | None:
    """Acha a linha que fecha o heredoc.

    Returns:
        O início e o fim da linha de fechamento, ou `None` se ela não existe.
    """
    cursor = inicio
    while cursor <= len(texto):
        proxima = texto.find("\n", cursor)
        fim = len(texto) if proxima == -1 else proxima
        linha = texto[cursor:fim]
        if (linha.lstrip("\t") if tabulado else linha) == etiqueta:
            return cursor, fim
        if proxima == -1:
            return None
        cursor = proxima + 1
    return None


def _abrir_heredoc(texto: str, i: int) -> tuple[int, int, str, str, bool] | None:
    """Lê o heredoc que começa no `<<` em `i`, se ele tem linha de fechamento.

    Returns:
        O fim da linha do operador, o fim do fechamento, a linha do operador, o corpo e se o
        shell expande o corpo (delimitador sem aspas nem barra), ou `None`.
    """
    achado = _HEREDOC.match(texto, i)
    if achado is None or texto.startswith("<<<", i) or (i > 0 and texto[i - 1] == "<"):
        return None
    etiqueta = achado.group(2) or achado.group(3) or achado.group(4)
    fim_da_linha = texto.find("\n", achado.end())
    while fim_da_linha > 0 and texto[fim_da_linha - 1] == "\\":
        fim_da_linha = texto.find("\n", fim_da_linha + 1)
    if fim_da_linha == -1:
        return None
    fechamento = _fim_do_heredoc(texto, fim_da_linha + 1, etiqueta, bool(achado.group(1)))
    if fechamento is None:
        return None
    inicio_da_linha = texto.rfind("\n", 0, i) + 1
    while inicio_da_linha > 1 and texto[inicio_da_linha - 2] == "\\":
        inicio_da_linha = texto.rfind("\n", 0, inicio_da_linha - 1) + 1
    expande = not (achado.group(2) or achado.group(3) or "\\" in achado.group(0))
    corpo = texto[fim_da_linha + 1 : fechamento[0]]
    return fim_da_linha, fechamento[1], texto[inicio_da_linha:fim_da_linha], corpo, expande


def _separar_heredocs(texto: str) -> tuple[str, list[tuple[str, str, bool]]]:
    """Tira o corpo dos heredocs do texto e devolve o texto restante e os corpos.

    O corpo de um heredoc com delimitador entre aspas é dado (o texto de um PR, por exemplo), e
    não é conferido como comando. Cada corpo vem com a linha do operador `<<`, para quem o
    consome ser conferido depois, e com a marca de que o shell o expande. Um `<<` entre aspas,
    em comentário ou em aritmética, ou sem linha de fechamento, não é heredoc e fica no texto.

    Args:
        texto: Linha de comando completa.

    Returns:
        O texto sem os corpos e uma lista de trios (linha do operador, corpo, expandido).
    """
    saida: list[str] = []
    corpos: list[tuple[str, str, bool]] = []
    estado = _Aspas()
    pular: tuple[int, int] | None = None
    i = 0
    while i < len(texto):
        if pular is not None and i >= pular[0]:
            i, pular = pular[1], None
            continue
        aberto = _abrir_heredoc(texto, i) if texto[i] == "<" and estado.livre and pular is None else None
        if aberto is not None:
            corpos.append((aberto[2], aberto[3], aberto[4]))
            pular = (aberto[0], aberto[1])
        passo = estado.consumir(texto, i)
        saida.append(texto[i : i + passo])
        i += passo
    return "".join(saida), corpos


def _fim_da_substituicao(texto: str, inicio: int) -> tuple[int, bool]:
    """Acha o `)` que fecha o `$(` aberto em `inicio`, contando parênteses fora de aspas.

    Returns:
        A posição depois do `)` e se ele existe (sem ele, o `$(` vai até o fim do texto).
    """
    profundidade = 1
    aspa = ""
    i = inicio + 2
    while i < len(texto):
        letra = texto[i]
        if aspa:
            aspa = "" if letra == aspa else aspa
            i += 1 if not (letra == "\\" and aspa == '"') else 2
            continue
        if letra == "\\":
            i += 2
            continue
        if letra in "'\"":
            aspa = letra
        elif letra == "(":
            profundidade += 1
        elif letra == ")":
            profundidade -= 1
            if profundidade == 0:
                return i + 1, True
        i += 1
    return len(texto), False


def _extrair_substituicoes(texto: str) -> tuple[str, list[str]]:
    """Troca cada `$(...)` e cada crase por `__subst__` e devolve o texto e os comandos de dentro.

    O comando de dentro é conferido à parte, e o de fora fica inteiro (um `$(...)` antes de
    `--profile` não parte o `aws` em dois comandos). `$((...))` é aritmética e fica.
    """
    saida: list[str] = []
    internos: list[str] = []
    aspa = ""
    i = 0
    while i < len(texto):
        letra = texto[i]
        if aspa == "'":
            aspa = "" if letra == "'" else aspa
        elif letra == "\\":
            saida.append(texto[i : i + 2])
            i += 2
            continue
        elif letra == '"':
            aspa = "" if aspa == '"' else '"'
        elif letra == "'" and aspa == "":
            aspa = "'"
        elif texto.startswith("$(", i) and not texto.startswith("$((", i):
            fim, fechou = _fim_da_substituicao(texto, i)
            internos.append(texto[i + 2 : fim - 1 if fechou else fim])
            saida.append(SUBSTITUICAO)
            i = fim
            continue
        saida.append(letra)
        i += 1

    def trocar(achado: re.Match[str]) -> str:
        internos.append(achado.group(1))
        return SUBSTITUICAO

    return _CRASE.sub(trocar, "".join(saida)), internos


def _decodificar_ansi_c(texto: str, i: int) -> tuple[str, int] | None:
    """Decodifica `$'...'` (escapes hexadecimal, octal e `n`) para uma palavra entre aspas simples.

    Returns:
        A palavra entre aspas simples e a posição depois do fechamento, ou `None` se a aspa não
        fecha (o `shlex` acusa depois).
    """
    j = i + 2
    while j < len(texto) and texto[j] != "'":
        j += 2 if texto[j] == "\\" else 1
    if j >= len(texto):
        return None
    corpo = texto[i + 2 : j]
    try:
        corpo = corpo.encode("latin-1", "backslashreplace").decode("unicode_escape")
    except UnicodeError:
        pass
    return "'" + corpo.replace("'", "'\"'\"'") + "'", j + 1


def _preparar(texto: str) -> str:
    """Troca a quebra de linha fora de aspas por `;` e tira o comentário, respeitando as aspas."""
    saida: list[str] = []
    aspa = ""
    i = 0
    while i < len(texto):
        letra = texto[i]
        if aspa == "'":
            saida.append(letra)
            aspa = "" if letra == "'" else aspa
        elif aspa == '"':
            saida.append(letra)
            if letra == "\\" and i + 1 < len(texto):
                i += 1
                saida.append(texto[i])
            elif letra == '"':
                aspa = ""
        elif letra == "\\" and i + 1 < len(texto):
            if texto[i + 1] != "\n":
                saida.append(letra + texto[i + 1])
            i += 1
        elif texto.startswith("$'", i) and (ansi := _decodificar_ansi_c(texto, i)) is not None:
            saida.append(ansi[0])
            i = ansi[1]
            continue
        elif texto.startswith('$"', i):
            pass
        elif letra in "'\"":
            aspa = letra
            saida.append(letra)
        elif letra == "\n":
            saida.append(" ; ")
        elif letra == "#" and (i == 0 or texto[i - 1] in " \t\n;&|("):
            while i < len(texto) and texto[i] != "\n":
                i += 1
            continue
        else:
            saida.append(letra)
        i += 1
    return "".join(saida)


def _comandos_simples(texto: str) -> tuple[list[list[str]], list[str]]:
    """Separa o texto em comandos simples, com as palavras sem aspas nem barra invertida.

    Args:
        texto: Linha de comando já sem heredoc.

    Returns:
        Os comandos simples (listas de palavras) e os alvos de redirecionamento (`< arq`, `> arq`).

    Raises:
        ValueError: Se as aspas não fecham.
    """
    leitor = shlex.shlex(_preparar(texto), posix=True, punctuation_chars=True)
    leitor.whitespace_split = True
    leitor.commenters = ""  # `#` no meio de palavra (`$#`, `a#b`) não é comentário; `_preparar` já tirou os de verdade
    comandos: list[list[str]] = [[]]
    alvos: list[str] = []
    pendente = ""
    for palavra in leitor:
        if palavra and set(palavra) <= _PONTUACAO:
            if set(palavra) & set(";|()") or palavra in ("&", "&&"):
                comandos.append([])
                pendente = ""
            else:
                pendente = "ignorar" if palavra.startswith("<<") else "alvo"
        elif pendente:
            if pendente == "alvo":
                alvos.append(palavra)
            pendente = ""
        else:
            comandos[-1].append(palavra)
    return [c for c in comandos if c], alvos


def _sem_atribuicoes(palavras: list[str]) -> list[str]:
    """Tira as atribuições `VAR=valor` do começo do comando."""
    i = 0
    while i < len(palavras) and _ATRIBUICAO.match(palavras[i]):
        i += 1
    return palavras[i:]


def _candidatos(palavras: list[str]) -> list[list[str]]:
    """Lista os comandos que o comando simples pode executar.

    Depois de um embrulho (`sudo`, `env`, `xargs`, `timeout`, `uv`...) vêm opções, o valor de
    uma opção, atribuições, números, outros embrulhos e, por fim, o comando de verdade. Cada
    sufixo até esse comando é um candidato, e o que vem depois dele são só argumentos, que não
    são conferidos como comando (`uv run pytest -k env` não executa `env`).
    """
    palavras = _sem_atribuicoes(palavras)
    if not palavras:
        return []
    candidatos = [palavras]
    nome = _nome_do_comando(palavras[0])
    if nome == "find":
        candidatos.extend(palavras[i + 1 :] for i, p in enumerate(palavras) if p in FIND_EXECUTA and palavras[i + 1 :])
        return candidatos
    com_argumento = nome in EMBRULHOS_COM_ARGUMENTO
    if nome not in EMBRULHOS and not com_argumento:
        return candidatos
    valor_de_opcao = False
    for i in range(1, len(palavras)):
        sufixo = _sem_atribuicoes(palavras[i:])
        if sufixo:
            candidatos.append(sufixo)
        palavra = palavras[i]
        if palavra.startswith("-"):
            valor_de_opcao = "=" not in palavra
        elif valor_de_opcao:
            valor_de_opcao = False
        elif not (
            com_argumento
            or _ATRIBUICAO.match(palavra)
            or _DURACAO.fullmatch(palavra)
            or _nome_do_comando(palavra) in EMBRULHOS
            or palavra in SUBCOMANDOS_DE_EXECUCAO
        ):
            break
    return candidatos


def _resolvido(palavras: list[str]) -> list[str]:
    """Tira os embrulhos e as opções do começo e devolve o comando que de fato roda."""
    palavras = _sem_atribuicoes(palavras)
    while palavras and _nome_do_comando(palavras[0]) in EMBRULHOS:
        palavras = _sem_atribuicoes(palavras[1:])
        while palavras and palavras[0].startswith("-"):
            palavras = _sem_atribuicoes(palavras[1:])
    return palavras


def _subcomando_git(argumentos: list[str]) -> str:
    """Devolve o subcomando do git, pulando as opções (`-c x`, `-C dir`, `--flag`)."""
    i = 0
    while i < len(argumentos):
        if argumentos[i] in ("-c", "-C"):
            i += 2
        elif argumentos[i].startswith("-"):
            i += 1
        else:
            return argumentos[i]
    return ""


def _argumentos_de_arquivo_do_gh(argumentos: list[str]) -> list[str]:
    """Devolve só o que o `gh` lê como arquivo: valor de `--body-file`, `-F`, `--input`, e `@arquivo`."""
    alvos: list[str] = []
    for i, argumento in enumerate(argumentos):
        nome, igual, valor = argumento.partition("=")
        if igual and nome in GH_OPCOES_DE_ARQUIVO:
            alvos.append(valor)
        elif i > 0 and argumentos[i - 1] in GH_OPCOES_DE_ARQUIVO:
            alvos.append(argumento)
        elif "@" in argumento:
            alvos.append(argumento)
    return alvos


def _argumentos_sem_padrao(argumentos: list[str]) -> list[str]:
    """Tira de um `grep` o padrão de busca, que não é alvo: o de `-e` ou o primeiro argumento."""
    explicito = any(a in ("-e", "--regexp") or a.startswith("--regexp=") for a in argumentos)
    de_arquivo = any(a in ("-f", "--file") or a.startswith("--file=") for a in argumentos)
    alvos: list[str] = []
    pular_proximo = False
    padrao_pulado = explicito or de_arquivo
    for argumento in argumentos:
        if pular_proximo:
            pular_proximo = False
        elif argumento in ("-e", "--regexp"):
            pular_proximo = True
        elif argumento.startswith("--regexp="):
            continue
        elif not argumento.startswith("-") and not padrao_pulado:
            padrao_pulado = True
        else:
            alvos.append(argumento)
    return alvos


def _conferir_leitura(palavras: list[str]) -> None:
    """Bloqueia o comando que tem arquivo de segredo como argumento, salvo os que não leem conteúdo."""
    comando = _resolvido(palavras)
    if not comando:
        return
    nome = _nome_do_comando(comando[0])
    argumentos = comando[1:]
    if nome in NAO_LEITORES:
        return
    if nome == "git" and _subcomando_git(argumentos) in GIT_NAO_LEITOR:
        return
    if nome == "find" and not FIND_EXECUTA & set(argumentos):
        return
    if nome == "gh":
        argumentos = _argumentos_de_arquivo_do_gh(argumentos)
    elif nome in BUSCADORES:
        argumentos = _argumentos_sem_padrao(argumentos)
    if any(_eh_protegido(a) for a in argumentos) or (nome not in BUSCADORES and _eh_protegido(comando[0])):
        bloquear(MENSAGEM_LER_PROTEGIDO)


def _conferir_interpretador(palavras: list[str]) -> None:
    """Bloqueia interpretador com código na linha de comando que lê o ambiente.

    Script lido de arquivo não é conferido (resíduo aceito, ver o docstring do módulo).
    """
    if not INTERPRETADORES.fullmatch(_nome_do_comando(palavras[0])):
        return
    if INTERPRETADOR_LE_AMBIENTE.search(_codigo_inline(palavras[1:])):
        bloquear("interpretador que lê o ambiente expõe as variáveis de segredo: as variáveis são do servidor MCP")


def _codigo_inline(argumentos: list[str]) -> str:
    """Devolve o código passado na linha de comando do interpretador (`-c`, `-e`...), ou vazio.

    Só as opções antes do script ou de `-m` contam: o que vem depois é argumento do script.
    """
    pular = False
    for i, argumento in enumerate(argumentos):
        if pular:
            pular = False
        elif not argumento.startswith("-") or argumento.startswith("-m"):
            return ""
        elif OPCAO_DE_CODIGO.match(argumento):
            return " ".join(argumentos[i:])
        else:
            pular = argumento in OPCAO_COM_VALOR_DE_INTERPRETADOR
    return ""


def _script_embutido(palavras: list[str]) -> str | None:
    """Devolve o texto que um shell (`bash -c`) ou o `eval` vai executar, ou `None`."""
    nome = _nome_do_comando(palavras[0])
    if nome == "eval":
        return " ".join(palavras[1:])
    if nome in SHELLS:
        for i, palavra in enumerate(palavras[1:], 1):
            if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", palavra) and i + 1 < len(palavras):
                return palavras[i + 1]
    return None


def _conferir_gh_api(texto: str, comandos: list[list[str]]) -> None:
    """Confere a escrita na API do GitHub por comando simples, e não pela linha inteira.

    Com substituição de comando (`$(...)` ou crase) o texto inteiro é conferido, como antes.
    """
    if "$(" in texto or "`" in texto:
        if ESCRITA_GH_API.search(texto) and not endpoint_liberado(texto):
            bloquear(MENSAGEM_GH_API)
        return
    for comando in comandos:
        for candidato in _candidatos(comando):
            linha = shlex.join(candidato)
            if ESCRITA_GH_API.search(linha) and not endpoint_liberado(linha):
                bloquear(MENSAGEM_GH_API)


def _conferir_candidato(candidato: list[str], texto: str, profundidade: int) -> str | None:
    """Confere um comando que pode ser executado pelas regras de nome de comando.

    Returns:
        O motivo para pedir aprovação, ou `None`.
    """
    linha = " ".join(candidato)
    for padrao, motivo in PROIBIDOS:
        if re.search(padrao, linha):
            bloquear(motivo)
    _conferir_interpretador(candidato)
    pedido = MENSAGEM_APPLY if re.search(APPLY, linha) else None
    nome = _nome_do_comando(candidato[0])
    if nome == "aws":
        if AWS_VARIAVEL_EMBUTIDA.search(texto):
            bloquear("variável `AWS_*` embutida no comando troca a credencial do perfil")
        _conferir_aws(shlex.join(candidato[1:]))
    elif nome == "gh":
        conferir_gh_pr_create(shlex.join(candidato))
    script = _script_embutido(candidato)
    if script is not None:
        pedido = _conferir_comando(script, profundidade + 1) or pedido
    return pedido


def _conferir_heredocs(corpos: list[tuple[str, str, bool]], profundidade: int) -> str | None:
    """Confere o corpo do heredoc que o shell expande ou que um shell ou interpretador consome.

    O corpo com delimitador entre aspas, que ninguém consome, é dado e não é conferido.
    """
    pedido = None
    for linha, corpo, expande in corpos:
        if expande:
            if re.search(r"\$\{?ZELO_", corpo):
                bloquear(MENSAGEM_ZELO)
            for interno in _extrair_substituicoes(corpo)[1]:
                pedido = _conferir_comando(interno, profundidade + 1) or pedido
        if _NOME_DE_SHELL.search(linha):
            pedido = _conferir_comando(corpo, profundidade + 1) or pedido
        elif _NOME_DE_SHELL_OU_INTERPRETADOR.search(linha):
            if INTERPRETADOR_LE_AMBIENTE.search(corpo) or _le_arquivo_protegido(corpo):
                bloquear("interpretador que lê o ambiente ou arquivo de segredo expõe as variáveis de segredo")
    return pedido


def _conferir_comando(comando: str, profundidade: int) -> str | None:
    """Confere um texto de shell: regras por regex no texto e regras por comando simples.

    Returns:
        O motivo para pedir aprovação do desenvolvedor, ou `None`.
    """
    if profundidade > PROFUNDIDADE_MAXIMA:
        bloquear("comando aninhado demais para ser conferido")
    texto, corpos = _separar_heredocs(comando)
    for padrao, motivo in PROIBIDOS:
        if re.search(padrao, texto):
            bloquear(motivo)
    sem_substituicoes, internos = _extrair_substituicoes(texto)
    conferir_gh_pr_create(texto)
    conferir_aws(sem_substituicoes)
    pedido = MENSAGEM_APPLY if re.search(APPLY, texto) else None
    try:
        comandos, alvos = _comandos_simples(sem_substituicoes)
    except ValueError:
        bloquear(MENSAGEM_ASPAS)
    if any(_eh_protegido(alvo) for alvo in alvos):
        bloquear(MENSAGEM_LER_PROTEGIDO)
    _conferir_gh_api(texto, comandos)
    for palavras in comandos:
        candidatos = _candidatos(palavras)
        for candidato in candidatos:
            pedido = _conferir_candidato(candidato, texto, profundidade) or pedido
        if candidatos:
            embrulhado = _nome_do_comando(candidatos[0][0]) in EMBRULHOS | EMBRULHOS_COM_ARGUMENTO
            _conferir_leitura(candidatos[-1] if embrulhado else candidatos[0])
    for interno in internos:
        pedido = _conferir_comando(interno, profundidade + 1) or pedido
    return _conferir_heredocs(corpos, profundidade) or pedido


def conferir_shell(comando: str) -> str | None:
    """Bloqueia o comando de shell que viole um limite da IA.

    Args:
        comando: Linha de comando completa recebida pelo hook.

    Returns:
        O motivo para pedir aprovação do desenvolvedor (`apply` de infraestrutura), ou
        `None` quando o comando só passa.
    """
    return _conferir_comando(comando, 0)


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


def conferir_arquivo(ferramenta: str, entrada: dict[str, Any]) -> None:
    """Confere a gravação de arquivo: caminho de segredo e segredo literal no conteúdo.

    Args:
        ferramenta: `Write`, `Edit` ou `MultiEdit`.
        entrada: `tool_input` da chamada. O `MultiEdit` traz uma lista `edits`, e todos os
            textos novos são conferidos.
    """
    caminho = entrada.get("file_path")
    if isinstance(caminho, str) and _eh_protegido(caminho):
        bloquear("gravar `.env`, estado do Terraform, `.tfvars`, `secrets.toml` ou chave privada não é permitido")
    textos = [entrada.get("content"), entrada.get("new_string")]
    if ferramenta == "MultiEdit":
        edicoes = entrada.get("edits")
        if not isinstance(edicoes, list):
            bloquear("o `MultiEdit` sem a lista `edits` não pôde ser conferido")
        textos.extend(e.get("new_string") if isinstance(e, dict) else None for e in edicoes)
    for texto in textos:
        if isinstance(texto, str):
            conferir_segredo(texto)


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
            bloquear(
                "a homologação não cita objeto de produção (`ZELO_PROD`, com ou sem sufixo como `ZELO_PROD_BRUTA`): "
                "a conta do Snowflake é a mesma"
            )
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
    if ferramenta in ("Write", "Edit", "MultiEdit"):
        conferir_arquivo(ferramenta, entrada)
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

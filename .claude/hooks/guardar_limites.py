#!/usr/bin/env python3
"""Hook PreToolUse mínimo que protege os limites da IA.

A camada principal são as regras `permissions.deny` e `permissions.ask` do
settings.json (commit, push, PR, AWS, apply de infraestrutura, `.env`). Este hook é a
segunda camada e barra o que o casamento por prefixo deixa passar: `bash -c`, `eval`,
`env`, caminho absoluto, `git -C`, `GIT_DIR`, alias de git, escrita na API do GitHub e
segredo em arquivo.

Falha fechado: qualquer erro do script termina com código 2 (e o settings.json registra
o hook com `onFailure: block`). É uma barreira, não um isolamento: uma chamada por
script (python, boto3) não passa por aqui. A proteção de `main` e o desenvolvedor são a
última camada.

Entrada:
    JSON do Claude Code no stdin, com `tool_name` e `tool_input`.

Saída:
    Código 2 e mensagem no stderr para bloquear; código 0 para deixar passar.
"""

import json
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
_APOS_SHELL_C = r"(?:\b(?:bash|sh|zsh|dash)\s+(?:-\w+\s+)*-c\s+[\"']|\beval\s+[\"'])"
_ATRIBUICOES_E_CAMINHO = r"(?:\w+=\S*\s+)*(?:\S*/)?"

INICIO = (
    f"(?:{_APOS_SEPARADOR}|{_APOS_PALAVRA}|{_APOS_SHELL_C}){_ATRIBUICOES_E_CAMINHO}"
)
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
_ACOES_TERRAFORM =r"(?:apply|destroy|import|state\s+(?:rm|mv|push|replace-provider))\b"

# Leitor de arquivo seguido, em qualquer posição do mesmo comando simples, de um
# argumento `.env` ou `.env.<sufixo>`. Modelos como `.env.example` são permitidos.
_LEITORES = r"(?:cat|less|more|head|tail|grep|sed|awk|source|cp|mv)"
_ARQUIVO_ENV = r"(?<![\w.-])\S*\.env(?!\.(?:example|sample|template))(?:\.\S+)?(?=\s|$)"
LER_ENV = rf"\b{_LEITORES}\b[^;&|\n]*?\s{_ARQUIVO_ENV}"
SOURCE_PONTO_ENV = rf"(?:^|[;&|]\s*)\.\s+{_ARQUIVO_ENV}"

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
        INICIO + r"gh\s+pr\s+(?:create|merge|review|close|reopen|edit|ready)\b",
        "abrir, mergear ou alterar PR é do desenvolvedor",
    ),
    (
        INICIO + r"aws\s",
        "a IA não age sobre a AWS: escreve o código e o desenvolvedor executa",
    ),
    (
        INICIO + r"(?:terraform|tofu)\s+(?:-\S+\s+)*" + _ACOES_TERRAFORM,
        "a IA não aplica infraestrutura: escreve o código e o desenvolvedor aplica",
    ),
    (
        f"(?:{LER_ENV}|{SOURCE_PONTO_ENV})",
        "ler ou copiar `.env` não é permitido: segredo não entra na sessão",
    ),
]

# Escrita na API do GitHub
ESCRITA_GH_API = re.compile(
    r"\bgh\s+api\b.*"
    r"(?:\s-X\s*|--method[ =]|\s--input\b|\s-[fF]\b|\s--(?:raw-)?field\b)",
    re.IGNORECASE,
)
# Exclusão de branch remota, o único DELETE liberado: `heads/<branch>`, menos a principal.
ENDPOINT_BRANCH_REMOTA = re.compile(
    r"repos/[^/\s]+/[^/\s]+/git/refs/heads/(?!(?:main|master)$)[^\s]+"
)
ENDPOINT_LIBERADO = re.compile(
    r"repos/[^/\s]+/[^/\s]+/(?:milestones(?:/\d+)?|issues(?:/\d+(?:/sub_issues)?)?)"
)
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
    return (
        endpoint is not None
        and ENDPOINT_LIBERADO.fullmatch(endpoint) is not None
    )


def conferir_shell(comando: str) -> None:
    """Bloqueia o comando de shell que viole um limite da IA.

    Args:
        comando: Linha de comando completa recebida pelo hook.
    """
    for padrao, motivo in PROIBIDOS:
        if re.search(padrao, comando):
            bloquear(motivo)
    if ESCRITA_GH_API.search(comando) and not endpoint_liberado(comando):
        bloquear(
            "escrever na API do GitHub é do desenvolvedor "
            "(só milestone, issue e sub-issue, em `ask`, são liberadas)"
        )


def conferir_segredo(texto: str) -> None:
    """Bloqueia o texto que pareça conter segredo ou credencial literal.

    Args:
        texto: Comando de shell ou conteúdo que será gravado em arquivo.
    """
    for padrao, nome in SEGREDOS:
        if re.search(padrao, texto):
            bloquear(
                f"o conteúdo parece conter {nome}. Nenhum segredo entra no repositório"
            )
    for achado in CREDENCIAL.finditer(texto):
        valor = achado.group(1)
        tem_letra = re.search(r"[A-Za-z]", valor)
        tem_digito = re.search(r"\d", valor)
        if tem_letra and tem_digito and not VALOR_NAO_LITERAL.match(valor):
            bloquear(
                "o conteúdo parece conter uma credencial em texto. "
                "Nenhum segredo entra no repositório"
            )


def tratar(evento: dict[str, Any]) -> None:
    """Aplica as conferências adequadas à ferramenta do evento.

    Args:
        evento: JSON do Claude Code já convertido, com `tool_name` e `tool_input`.
    """
    ferramenta = evento.get("tool_name", "")
    entrada = evento.get("tool_input") or {}
    if ferramenta == "Bash":
        comando = entrada.get("command", "")
        conferir_shell(comando)
        conferir_segredo(comando)
    elif ferramenta in ("Write", "Edit"):
        conferir_segredo(entrada.get("content") or entrada.get("new_string") or "")


def main() -> int:
    """Lê o evento do stdin e decide se a chamada passa.

    Returns:
        Código de saída: 0 para deixar passar, 2 para bloquear. Qualquer erro do
        próprio script também bloqueia (falha fechado).
    """
    try:
        tratar(json.load(sys.stdin))
    except SystemExit:
        raise
    except Exception as erro:  # noqa: BLE001 - falha fechado: erro do script bloqueia
        print(
            f"Hook de limites falhou ({type(erro).__name__}): bloqueado por segurança.",
            file=sys.stderr,
        )
        return EXIT_BLOQUEIA
    return EXIT_PASSA


if __name__ == "__main__":
    sys.exit(main())

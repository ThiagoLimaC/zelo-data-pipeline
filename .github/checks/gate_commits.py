"""Gate de merge: confere o formato dos commits de um PR e do título do PR.

Padrão semântico da seção 6.3 das guidelines: `tipo(escopo)?!?: texto`, com os oito
tipos do projeto. Lista todas as violações, não só a primeira. Commits de merge ficam
de fora (o PR é por squash e não carrega merge). Não confere o corpo da mensagem nem
o nome da branch.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Iterable
from typing import TextIO

TIPOS = ("docs", "feat", "fix", "refactor", "test", "chore", "ci", "revert", "build")
PADRAO = re.compile(rf"^(?:{'|'.join(TIPOS)})(?:\([^()\s]+\))?!?: \S")
REVERT_DO_GITHUB = re.compile(r'^Revert "')


def validar_titulo(titulo: str) -> str | None:
    """Devolve o motivo da reprovação do título, ou None se ele segue o padrão."""
    if REVERT_DO_GITHUB.match(titulo):
        return 'título do revert do GitHub; reescreva como "revert: <título original>"'
    if not PADRAO.match(titulo):
        return f"fora do padrão tipo(escopo)?!?: texto, com tipo em {', '.join(TIPOS)}"
    return None


def coletar_violacoes(commits: Iterable[tuple[str, str]], titulo_pr: str | None) -> list[str]:
    """Reúne as violações dos títulos dos commits (sha, título) e do título do PR."""
    violacoes = []
    for sha, titulo in commits:
        motivo = validar_titulo(titulo)
        if motivo:
            violacoes.append(f"commit {sha[:7]}: {motivo}: {titulo!r}")
    if titulo_pr is not None:
        motivo = validar_titulo(titulo_pr)
        if motivo:
            violacoes.append(f"título do PR: {motivo}: {titulo_pr!r}")
    return violacoes


def listar_commits(repo: str, base: str, head: str) -> list[tuple[str, str]]:
    """Lista (sha, título) dos commits de base..head, sem os de merge.

    Raises:
        subprocess.CalledProcessError: se o git não achar a base ou o head.
    """
    saida = subprocess.run(
        ["git", "-C", repo, "log", "--no-merges", "-z", "--format=%H%x1f%s", f"{base}..{head}"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    # -z separa os registros por NUL e %x1f separa sha e título: título vazio ou com
    # separador Unicode não quebra a leitura.
    return [tuple(registro.split("\x1f", 1)) for registro in saida.split("\0") if registro]


def main(argv: list[str] | None = None, saida: TextIO | None = None, erro: TextIO | None = None) -> int:
    """Roda o gate. Devolve 0 se está tudo no padrão, 1 se há violação e 2 em erro de uso."""
    saida = saida or sys.stdout
    erro = erro or sys.stderr
    parser = argparse.ArgumentParser(
        prog="gate_commits",
        description="Falha se um commit do PR ou o título do PR foge do padrão semântico.",
    )
    parser.add_argument("--base", required=True, help="commit anterior ao primeiro do PR")
    parser.add_argument("--head", required=True, help="último commit do PR")
    parser.add_argument("--titulo-pr", help="título do PR (opcional)")
    parser.add_argument("--repo", default=".", help="raiz do repositório (padrão: .)")
    args = parser.parse_args(argv)

    try:
        commits = listar_commits(args.repo, args.base, args.head)
    except subprocess.CalledProcessError as falha_git:
        print(
            f"git log falhou (base ou head inexistente? falta fetch-depth: 0?): {falha_git.stderr.strip()}", file=erro
        )
        return 2

    violacoes = coletar_violacoes(commits, args.titulo_pr)
    for violacao in violacoes:
        print(violacao, file=saida)
    if violacoes:
        print(f"{len(violacoes)} violação(ões) do padrão semântico (guidelines, seção 6.3).", file=erro)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

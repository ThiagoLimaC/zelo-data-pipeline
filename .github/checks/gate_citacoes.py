"""Gate de citações: falha se um documento cita seção, regra ou restrição fora de link com âncora."""

import argparse
import os
import re
import sys
from collections import namedtuple
from typing import TextIO

# impacto.py mora em tools/, ao lado deste arquivo; o caminho é relativo a ele para rodar de qualquer diretório.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))

import impacto  # noqa: E402

Falha = namedtuple("Falha", "arquivo linha trecho")

# Documento em que moram os itens citados por número.
ALVO_DO_TIPO = {"restrição": impacto.CONTEXTO, "regra": impacto.GUIDELINES}
SECAO = re.compile(r"(?<!\w)se[cç][aã]o\s+(\d+(?:\.\d+)*)(?!\d|\.\d)", re.IGNORECASE)

MENSAGEM = (
    "Citação por número fora de link com âncora. "
    "Cite o documento por link com âncora (seção 3 da política de referências cruzadas)."
)


LinkInterno = tuple[str, str, str, tuple[int, int]]


def _links_internos(documento: str, linha: str) -> list[LinkInterno]:
    """Quádruplas (texto, destino, fragmento, intervalo do texto) dos links não externos."""
    links = []
    for link in impacto.LINK.finditer(linha):
        caminho, _, fragmento = (link.group(2) or link.group(3)).partition("#")
        destino = impacto.destino_do_link(documento, caminho)
        if destino is not None:
            links.append((link.group(1), destino, fragmento, link.span(1)))
    return links


def _numero_coberto(raiz: str, tipo: str, n: str, links: list[LinkInterno]) -> bool:
    """Cobertura de 'regra N' ou 'restrição N'.

    Só chegam à função reaproveitada do impacto os links ao alvo do tipo com
    fragmento: ela dá por coberto o link sem fragmento, e a política exige âncora.
    """
    alvo = ALVO_DO_TIPO[tipo]
    listados = [(t, frag) for t, destino, frag, _ in links if destino == alvo and frag]
    return impacto.coberta_por_link(raiz, alvo, tipo, n, listados)


def _tem_secao(raiz: str, documento: str, n: str) -> bool:
    """Diz se o documento tem a seção `n`; documento ilegível conta como sem a seção."""
    try:
        return impacto.resolver_secao(impacto.ler(raiz, documento), n) is not None
    except (OSError, UnicodeDecodeError):
        return False


def _secao_coberta(raiz: str, documento: str, citacao: re.Match[str], links: list[LinkInterno]) -> bool:
    """Cobertura de 'seção N'.

    Citada no texto de um link, quem decide é esse link: precisa de âncora.
    Citada fora de link, vale um link com âncora que não seja de outra seção;
    sem ele, um link sem âncora a um documento que tem a seção N a deixa solta,
    e sem esse link vale a seção própria do documento.
    """
    n = citacao.group(1)
    for _, _, frag, (inicio, fim) in links:
        if inicio <= citacao.start() < fim:
            return bool(frag)
    if any(frag and not impacto.link_de_outra_secao(t, n) for t, _, frag, _ in links):
        return True
    if any(not frag and destino != documento and _tem_secao(raiz, destino, n) for _, destino, frag, _ in links):
        return False
    return _tem_secao(raiz, documento, n)


def citacoes_soltas(raiz: str) -> list[Falha]:
    """Citações por número sem link que as cubra, em todos os documentos do gate."""
    falhas = []
    for documento in impacto.documentos_do_gate(raiz):
        texto = impacto.ler(raiz, documento)
        for numero, linha in impacto.linhas_fora_de_codigo(texto):
            sem_codigo = impacto.CODIGO_INLINE.sub(" ", linha)
            links = _links_internos(documento, sem_codigo)
            for tipo, n in impacto.citacoes_de_numero(sem_codigo):
                if not _numero_coberto(raiz, tipo, n, links):
                    falhas.append(Falha(documento, numero, f"{tipo} {n}"))
            for citacao in SECAO.finditer(sem_codigo):
                if not _secao_coberta(raiz, documento, citacao, links):
                    falhas.append(Falha(documento, numero, f"seção {citacao.group(1)}"))
    return falhas


def main(argv: list[str] | None = None, saida: TextIO | None = None, erro: TextIO | None = None) -> int:
    """Roda o gate sobre os documentos e devolve o código de saída."""
    saida = saida or sys.stdout
    erro = erro or sys.stderr
    parser = argparse.ArgumentParser(
        prog="gate_citacoes",
        description="Falha se um documento cita seção, regra ou restrição fora de link com âncora.",
    )
    parser.add_argument("--raiz", default=".", help="raiz do repositório (padrão: .)")
    args = parser.parse_args(argv)

    falhas = citacoes_soltas(args.raiz)
    for falha in falhas:
        print(f"{falha.arquivo}:{falha.linha}: {falha.trecho}", file=saida)
    if falhas:
        print(f"{len(falhas)} citação(ões) solta(s). {MENSAGEM}", file=erro)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

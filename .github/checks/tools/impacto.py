"""Lista os documentos que dependem de um ID, arquivo, seção ou âncora, antes de mudar um alvo citado."""

import argparse
import functools
import os
import posixpath
import re
import sys
from collections import namedtuple
from collections.abc import Callable, Iterator
from typing import TextIO

TITULO = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")
ANCORA_HTML = re.compile(r"""<a\s+(?:name|id)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
LINK = re.compile(r"\[([^\]]*)\]\((?:<([^>]+)>|([^)\s]+))(?:\s+\"[^\"]*\")?\)")
CODIGO_INLINE = re.compile(r"`[^`]*`")
ITEM = re.compile(r"^\s*(\d+)\.\s")
CERCA = re.compile(r"^\s*(```|~~~)")
LISTA = r"\d+(?:(?:\s*,\s*|\s+e\s+)\d+)*(?!\d|\.\d)"
RESTRICAO = re.compile(rf"(?<!\w)restri[cç](?:[aã]o|[õo]es)\s+({LISTA})", re.IGNORECASE)
RESTRICAO_DE_NEGOCIO = re.compile(r"(?<!\w)restri[cç][aã]o\s+de\s+neg[oó]cio\s+#(\d+)", re.IGNORECASE)
REGRA = re.compile(rf"(?<!\w)regras?\s+({LISTA})", re.IGNORECASE)

CONTEXTO = "docs/intention/business-context.md"
GUIDELINES = "docs/design/engineering-guidelines.md"
# Como os documentos o chamam no texto, além do nome do arquivo.
APELIDOS = {GUIDELINES: ("guidelines",), CONTEXTO: ("contexto",)}
ISENTOS_DE_MARCA = {"regra": {GUIDELINES, "CLAUDE.md"}}


def ancora_de_titulo(titulo: str) -> str:
    """Âncora de um título no padrão do GitHub."""
    texto = titulo.strip().lower()
    texto = re.sub(r"[^\w\- ]", "", texto)
    return texto.replace(" ", "-")


def linhas_fora_de_codigo(texto: str) -> Iterator[tuple[int, str]]:
    """Gera (número da linha, linha) ignorando blocos cercados."""
    em_codigo = False
    for numero, linha in enumerate(texto.splitlines(), start=1):
        if CERCA.match(linha):
            em_codigo = not em_codigo
            continue
        if not em_codigo:
            yield numero, linha


Secao = namedtuple("Secao", "titulo ancoras")


def _secoes(texto: str) -> tuple[list[Secao], set[str]]:
    """Seções do documento e os <a name> que não pertencem a nenhuma.

    Um <a name> colado ao título (só linhas em branco entre os dois) pertence
    à seção que ele precede; os demais, à seção em que aparecem.
    """
    linhas = [linha for _, linha in linhas_fora_de_codigo(texto)]
    secoes, inicios, vistas = [], {}, {}
    for indice, linha in enumerate(linhas):
        titulo = TITULO.match(linha)
        if titulo:
            base = ancora_de_titulo(titulo.group(1))
            repeticoes = vistas.get(base, 0)
            vistas[base] = repeticoes + 1
            inicios[indice] = len(secoes)
            ancora = base if repeticoes == 0 else f"{base}-{repeticoes}"
            secoes.append(Secao(titulo.group(1), {ancora}))

    soltas, atual = set(), None
    for indice, linha in enumerate(linhas):
        atual = inicios.get(indice, atual)
        nomes = ANCORA_HTML.findall(linha)
        if not nomes:
            continue
        proxima = indice + 1
        while proxima < len(linhas) and not linhas[proxima].strip():
            proxima += 1
        dono = inicios.get(proxima, atual)
        (soltas if dono is None else secoes[dono].ancoras).update(nomes)
    return secoes, soltas


def resolver_secao(texto: str, numero: str) -> set[str] | None:
    """Âncoras da seção `numero` (ex.: "8.3"), ou None se não existir."""
    secoes, _ = _secoes(texto)
    for secao in secoes:
        if secao.titulo.split()[0].rstrip(".") == numero:
            return set(secao.ancoras)
    return None


def itens_da_secao(texto: str, numero: str) -> list[tuple[str, set[str]]]:
    """Itens numerados ("N. ...") da seção `numero`: lista de (número, âncoras)."""
    itens, nivel = [], None
    for _, linha in linhas_fora_de_codigo(texto):
        titulo = TITULO.match(linha)
        if titulo:
            atual = len(linha) - len(linha.lstrip("#"))
            if nivel is None:
                if titulo.group(1).split()[0].rstrip(".") == numero:
                    nivel = atual
                continue
            if atual <= nivel:
                break
        item = ITEM.match(linha) if nivel is not None else None
        if item:
            itens.append((item.group(1), set(ANCORA_HTML.findall(linha))))
    return itens


def ancoras_do_documento(texto: str) -> set[str]:
    """Âncoras válidas: títulos (com sufixo para repetidos) e <a name|id>."""
    secoes, soltas = _secoes(texto)
    return soltas.union(*(secao.ancoras for secao in secoes))


Dependente = namedtuple("Dependente", "arquivo linha tipo trecho")


def documentos_do_gate(raiz: str) -> list[str]:
    """Caminhos (relativos, com /) de docs/**/*.md e *.md da raiz."""
    achados = set()
    for pasta, _, nomes in os.walk(os.path.join(raiz, "docs")):
        for nome in nomes:
            if nome.endswith(".md"):
                achados.add(os.path.relpath(os.path.join(pasta, nome), raiz))
    for nome in os.listdir(raiz):
        if nome.endswith(".md") and os.path.isfile(os.path.join(raiz, nome)):
            achados.add(nome)
    return sorted(p.replace(os.sep, "/") for p in achados)


def ler(raiz: str, caminho: str) -> str:
    """Lê o texto de um documento do repositório."""
    with open(os.path.join(raiz, caminho), encoding="utf-8") as arquivo:
        return arquivo.read()


def destino_do_link(documento: str, destino: str) -> str | None:
    """Resolve o destino de um link relativo ao documento; None para link externo."""
    if "://" in destino or destino.startswith("mailto:"):
        return None
    if not destino:
        return documento
    return posixpath.normpath(posixpath.join(posixpath.dirname(documento), destino))


def citacao_da_secao(linha: str, numero: str) -> re.Match[str] | None:
    """Devolve o match da citação "seção N" na linha, ou None."""
    padrao = rf"se[cç][aã]o\s+{re.escape(numero)}(?![\d]|\.\d)"
    return re.search(padrao, linha, re.IGNORECASE)


def citacoes_de_numero(linha: str) -> list[tuple[str, str]]:
    """Citações por número fora de link: pares (tipo, número)."""
    achadas = [("restrição", numero) for m in RESTRICAO.finditer(linha) for numero in re.findall(r"\d+", m.group(1))]
    achadas += [("restrição", m.group(1)) for m in RESTRICAO_DE_NEGOCIO.finditer(linha)]
    achadas += [("regra", numero) for m in REGRA.finditer(linha) for numero in re.findall(r"\d+", m.group(1))]
    return achadas


SECAO_DO_TIPO = {"restrição": "12", "regra": None}


@functools.lru_cache(maxsize=None)
def ancoras_da_citacao(raiz: str, arquivo: str, tipo: str) -> set[str]:
    """Âncoras das seções em que moram os itens citados por número."""
    texto = ler(raiz, arquivo)
    numeros = ("12",) if tipo == "restrição" else ("2.1", "2.2")
    ancoras = set()
    for numero in numeros:
        ancoras |= resolver_secao(texto, numero) or set()
    return ancoras


def coberta_por_link(raiz: str, arquivo: str, tipo: str, numero: str, listados: list[tuple[str, str]]) -> bool:
    """Diz se um link listado na linha cobre a citação por número.

    Cobre quando o texto dele a traz ou quando leva à seção em que o item mora.
    """
    secao = SECAO_DO_TIPO[tipo]
    ancoras = ancoras_da_citacao(raiz, arquivo, tipo)
    for texto, fragmento in listados:
        if (tipo, numero) in citacoes_de_numero(texto):
            return True
        if link_de_outra_secao(texto, secao):
            continue
        if not fragmento or fragmento in ancoras:
            return True
    return False


def _aceita_numero(raiz: str, arquivo: str, secao: str | None, ancora: str | None) -> Callable[[str, str], bool]:
    """Diz se a citação por número (tipo, número) aponta para o alvo."""
    ancoras_dos_itens, regras = [], set()
    if arquivo == CONTEXTO and ancora:
        itens = itens_da_secao(ler(raiz, arquivo), "12")
        ancoras_dos_itens = [ancoras for _, ancoras in itens]
    if arquivo == GUIDELINES and not ancora:
        texto = ler(raiz, arquivo)
        for parte in ("2.1", "2.2"):
            if secao in (None, parte):
                regras.update(n for n, _ in itens_da_secao(texto, parte))

    def aceita(tipo: str, numero: str) -> bool:
        if tipo == "regra":
            return numero in regras
        if arquivo != CONTEXTO:
            return False
        if ancora:
            posicao = int(numero) - 1
            return 0 <= posicao < len(ancoras_dos_itens) and ancora in ancoras_dos_itens[posicao]
        return secao in (None, "12")

    return aceita


class AlvoInexistente(Exception):
    """O alvo pedido não existe no arquivo."""


def _ancoras_do_alvo(raiz: str, arquivo: str, secao: str | None, ancora: str | None) -> set[str] | None:
    """Âncoras que contam como citação do alvo; None = qualquer fragmento."""
    try:
        texto = ler(raiz, arquivo)
    except FileNotFoundError:
        raise AlvoInexistente(f"arquivo não encontrado: {arquivo}") from None
    if secao:
        ancoras = resolver_secao(texto, secao)
        if ancoras is None:
            raise AlvoInexistente(f"seção {secao} não encontrada em {arquivo}")
        return ancoras
    if ancora:
        if ancora not in ancoras_do_documento(texto):
            raise AlvoInexistente(f"âncora #{ancora} não encontrada em {arquivo}")
        return {ancora}
    return None


def _citacao_textual(linha: str, arquivo: str, secao: str | None, ancora: str | None) -> re.Match[str] | None:
    """Citação fora de link: 'seção N' (alvo seção) ou o nome do arquivo."""
    if secao:
        return citacao_da_secao(CODIGO_INLINE.sub(" ", linha), secao)
    if ancora:
        return None
    return re.search(re.escape(posixpath.basename(arquivo)), linha)


def link_de_outra_secao(texto_do_link: str, secao: str | None) -> bool:
    """Diz se o texto do link nomeia uma seção diferente da buscada."""
    outra = re.search(r"se[cç][aã]o\s+\d", texto_do_link, re.IGNORECASE)
    return bool(secao and outra and not citacao_da_secao(texto_do_link, secao))


def dependentes(raiz: str, arquivo: str, secao: str | None = None, ancora: str | None = None) -> list[Dependente]:
    """Lista os achados que dependem do alvo (arquivo, seção ou âncora).

    Passa de 40 linhas de propósito: link, citação textual e citação numérica da mesma linha
    dividem o estado (`listados`, `link_ao_alvo`) e a ordem dos achados, e separar os três
    espalharia esse estado em argumentos.
    """
    ancoras = _ancoras_do_alvo(raiz, arquivo, secao, ancora)
    nome = posixpath.splitext(posixpath.basename(arquivo))[0]
    nomes = (nome, *APELIDOS.get(arquivo, ()))
    aceita = _aceita_numero(raiz, arquivo, secao, ancora)
    achados = []
    for documento in documentos_do_gate(raiz):
        texto = ler(raiz, documento)
        # Sem nome de documento, "seção N" num documento que tem a própria
        # seção N cita a dele, não a do alvo.
        tem_secao_propria = bool(secao) and documento != arquivo and (resolver_secao(texto, secao) is not None)
        for numero, linha in linhas_fora_de_codigo(texto):
            citacao = _citacao_textual(linha, arquivo, secao, ancora)
            sem_codigo = CODIGO_INLINE.sub(" ", linha)
            numericas = [(tipo, n) for tipo, n in citacoes_de_numero(sem_codigo) if aceita(tipo, n)]
            ha_citacao = bool(citacao or numericas)
            link_ao_alvo = False
            link_a_outro = False
            listados = []
            for link in LINK.finditer(linha):
                caminho, _, fragmento = (link.group(2) or link.group(3)).partition("#")
                destino = destino_do_link(documento, caminho)
                if destino is None:
                    continue
                if destino != arquivo:
                    link_a_outro = True
                    continue
                link_ao_alvo = True
                if fragmento and (ancoras is None or fragmento in ancoras):
                    tipo = "link-com-ancora"
                elif not fragmento and (ha_citacao or not (secao or ancora)):
                    if link_de_outra_secao(link.group(1), secao):
                        continue
                    tipo = "link-sem-ancora"
                else:
                    continue
                achados.append(Dependente(documento, numero, tipo, link.group(0)))
                listados.append((link.group(1), fragmento))
            if citacao and not link_ao_alvo and not (secao and link_a_outro):
                trecho = citacao.group(0)
                implicito = secao and documento != arquivo and nome not in linha
                if implicito and tem_secao_propria:
                    continue
                if implicito:
                    trecho += " (alvo implícito)"
                achados.append(Dependente(documento, numero, "texto-solto", trecho))
            for tipo, n in numericas:
                if coberta_por_link(raiz, arquivo, tipo, n, listados):
                    continue
                implicito = (
                    documento != arquivo
                    and documento not in ISENTOS_DE_MARCA.get(tipo, ())
                    and not any(n in linha for n in nomes)
                )
                trecho = f"{tipo} {n}" + (" (alvo implícito)" if implicito else "")
                achados.append(Dependente(documento, numero, "texto-solto", trecho))
    return achados


def dependentes_de_id(raiz: str, identificador: str) -> list[Dependente]:
    """Linhas que citam o ID (K8, US3...) como palavra inteira."""
    padrao = re.compile(rf"(?<!\w){re.escape(identificador)}(?!\w)")
    achados = []
    for documento in documentos_do_gate(raiz):
        for numero, linha in linhas_fora_de_codigo(ler(raiz, documento)):
            for citacao in padrao.finditer(linha):
                achados.append(Dependente(documento, numero, "texto-solto", citacao.group(0)))
    return achados


TIPOS = ("link-com-ancora", "link-sem-ancora", "texto-solto")
PADRAO_DE_ID = re.compile(r"^[A-Za-z]+-?\d+$")


def main(argv: list[str] | None = None, saida: TextIO | None = None, erro: TextIO | None = None) -> int:
    """Roda a ferramenta e devolve o código de saída."""
    saida = saida or sys.stdout
    erro = erro or sys.stderr
    parser = argparse.ArgumentParser(
        prog="impacto",
        description="Lista os dependentes de um ID, arquivo, seção ou âncora.",
    )
    parser.add_argument("alvo", help="ID (K8), arquivo.md ou arquivo.md#ancora")
    parser.add_argument("secao", nargs="?", help="número da seção (ex.: 8.3)")
    parser.add_argument("--raiz", default=".", help="raiz do repositório (padrão: .)")
    args = parser.parse_args(argv)

    try:
        if PADRAO_DE_ID.match(args.alvo) and not args.secao:
            achados = dependentes_de_id(args.raiz, args.alvo)
        else:
            arquivo, _, ancora = args.alvo.partition("#")
            achados = dependentes(args.raiz, arquivo, args.secao, ancora or None)
    except AlvoInexistente as problema:
        print(f"impacto: {problema}", file=erro)
        return 2

    for posicao, achado in enumerate(achados, start=1):
        print(
            f"{posicao}\t{achado.arquivo}:{achado.linha}\t{achado.tipo}\t{achado.trecho}",
            file=saida,
        )
    for tipo in TIPOS:
        print(f"{tipo}: {sum(a.tipo == tipo for a in achados)}", file=erro)
    return 0


if __name__ == "__main__":
    sys.exit(main())

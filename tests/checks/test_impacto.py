import hashlib
import io
import os
import socket
import unittest
from unittest import mock

import impacto


class AncoraDeTituloTest(unittest.TestCase):
    def test_titulo_vira_ancora_no_padrao_do_github(self) -> None:
        self.assertEqual(
            impacto.ancora_de_titulo("2.3 Limite de rejeitados e fechamento mensal"),
            "23-limite-de-rejeitados-e-fechamento-mensal",
        )
        self.assertEqual(
            impacto.ancora_de_titulo("4.2 Unidade de consistência"),
            "42-unidade-de-consistência",
        )


class AncorasDoDocumentoTest(unittest.TestCase):
    def test_titulo_e_a_name_sao_ancoras_validas(self) -> None:
        texto = '# Documento\n<a name="calendario-de-entrega"></a>\n## 8. Frescor\n'
        self.assertEqual(
            impacto.ancoras_do_documento(texto),
            {"documento", "calendario-de-entrega", "8-frescor"},
        )

    def test_titulo_repetido_ganha_sufixo_como_no_github(self) -> None:
        texto = "## Regras\n## Regras\n## Regras\n"
        self.assertEqual(impacto.ancoras_do_documento(texto), {"regras", "regras-1", "regras-2"})

    def test_titulo_dentro_de_bloco_de_codigo_nao_e_ancora(self) -> None:
        texto = "```\n# comentario de shell\n```\n## Real\n"
        self.assertEqual(impacto.ancoras_do_documento(texto), {"real"})


class SecaoPorNumeroTest(unittest.TestCase):
    TEXTO = (
        "# Contexto\n"
        "## 8. Frescor\n"
        '<a name="calendario"></a>\n'
        "\n"
        "### 8.3 Calendário de entrega\n"
        "texto\n"
        '<a name="leitura"></a>\n'
        "mais texto\n"
        "### 8.4 Outra\n"
    )

    def test_secao_reune_ancora_do_titulo_e_os_a_name_dela(self) -> None:
        secao = impacto.resolver_secao(self.TEXTO, "8.3")
        self.assertEqual(
            secao,
            {"83-calendário-de-entrega", "calendario", "leitura"},
        )

    def test_titulo_com_ponto_final_no_numero_casa_com_o_numero_simples(self) -> None:
        self.assertEqual(impacto.resolver_secao(self.TEXTO, "8"), {"8-frescor"})

    def test_secao_inexistente_devolve_none(self) -> None:
        self.assertIsNone(impacto.resolver_secao(self.TEXTO, "9.9"))


FIXTURES = os.path.join(os.path.dirname(__file__), "..", "fixtures")
CONTEXTO = "docs/intention/business-context.md"
GUIDELINES = "docs/design/engineering-guidelines.md"


def listar(caso: str, arquivo: str, secao: str | None = None, tipo: str | None = None) -> list[tuple[str, int]]:
    raiz = os.path.join(FIXTURES, caso)
    achados = impacto.dependentes(raiz, arquivo, secao)
    return [(d.arquivo, d.linha) for d in achados if tipo is None or d.tipo == tipo]


class LinkComAncoraTest(unittest.TestCase):
    def test_link_para_a_secao_pelo_titulo_ou_pelo_a_name(self) -> None:
        self.assertEqual(
            listar("calendario", CONTEXTO, "8.3", "link-com-ancora"),
            [
                ("docs/decisions/0001-um.md", 3),
                ("docs/decisions/0002-dois.md", 3),
                ("docs/decisions/0007-sete.md", 3),
            ],
        )


class LinkSemAncoraTest(unittest.TestCase):
    def test_link_ao_arquivo_sem_fragmento_numa_linha_que_cita_a_secao(self) -> None:
        self.assertEqual(
            listar("calendario", CONTEXTO, "8.3", "link-sem-ancora"),
            [("docs/decisions/0003-tres.md", 3)],
        )


class TextoSoltoTest(unittest.TestCase):
    def test_citacao_sem_link_que_nomeia_o_documento_ou_esta_nele(self) -> None:
        self.assertEqual(
            listar("calendario", CONTEXTO, "8.3", "texto-solto"),
            [
                ("docs/decisions/0004-quatro.md", 3),
                ("docs/decisions/0005-cinco.md", 3),
                (CONTEXTO, 14),
            ],
        )

    def test_citacao_sem_nome_de_documento_sai_marcada_como_implicita(self) -> None:
        achados = impacto.dependentes(os.path.join(FIXTURES, "calendario"), CONTEXTO, "8.3")
        trechos = {d.arquivo: d.trecho for d in achados if d.tipo == "texto-solto"}
        self.assertEqual(trechos["docs/decisions/0005-cinco.md"], "seção 8.3 (alvo implícito)")
        self.assertEqual(trechos["docs/decisions/0004-quatro.md"], "seção 8.3")
        self.assertEqual(trechos[CONTEXTO], "seção 8.3")


class CodigoInlineTest(unittest.TestCase):
    RAIZ = os.path.join(FIXTURES, "codigo")

    def test_citacao_entre_crases_e_ignorada(self) -> None:
        for alvo in ((CONTEXTO, "8.3"), (CONTEXTO, "12"), (CONTEXTO, None), (GUIDELINES, None)):
            with self.subTest(alvo=alvo):
                achados = impacto.dependentes(self.RAIZ, *alvo)
                self.assertEqual([d.linha for d in achados if d.tipo == "texto-solto"], [])

    def test_link_na_mesma_linha_do_codigo_continua_lido(self) -> None:
        achados = impacto.dependentes(self.RAIZ, CONTEXTO, "12")
        self.assertEqual([(d.linha, d.tipo) for d in achados], [(4, "link-com-ancora")])


class ArquivoInteiroTest(unittest.TestCase):
    def test_todos_os_dependentes_do_arquivo_nos_tres_tipos(self) -> None:
        def por_tipo(tipo: str) -> list[tuple[str, int]]:
            return listar("calendario", CONTEXTO, tipo=tipo)

        self.assertEqual(
            por_tipo("link-com-ancora"),
            [
                ("docs/decisions/0001-um.md", 3),
                ("docs/decisions/0002-dois.md", 3),
                ("docs/decisions/0002-dois.md", 4),
                ("docs/decisions/0007-sete.md", 3),
            ],
        )
        self.assertEqual(
            por_tipo("link-sem-ancora"),
            [("docs/decisions/0003-tres.md", 3), ("docs/decisions/0003-tres.md", 5)],
        )
        self.assertEqual(por_tipo("texto-solto"), [("docs/decisions/0004-quatro.md", 3)])


class AlvoPorAncoraEErroTest(unittest.TestCase):
    RAIZ = os.path.join(FIXTURES, "calendario")

    def test_ancora_a_name_como_alvo_lista_so_os_links_para_ela(self) -> None:
        achados = impacto.dependentes(self.RAIZ, CONTEXTO, ancora="calendario-de-entrega")
        self.assertEqual(
            [(d.arquivo, d.linha, d.tipo) for d in achados],
            [("docs/decisions/0002-dois.md", 3, "link-com-ancora")],
        )

    def test_alvo_inexistente_levanta_erro_claro(self) -> None:
        for kwargs in (
            {"arquivo": "docs/nao-existe.md"},
            {"arquivo": CONTEXTO, "secao": "9.9"},
            {"arquivo": CONTEXTO, "ancora": "nao-existe"},
        ):
            with self.subTest(kwargs=kwargs):  # noqa: SIM117
                with self.assertRaises(impacto.AlvoInexistente):
                    impacto.dependentes(self.RAIZ, **kwargs)


class DependentesDeIdTest(unittest.TestCase):
    def test_id_so_casa_como_palavra_inteira_e_fora_de_bloco_de_codigo(self) -> None:
        achados = impacto.dependentes_de_id(os.path.join(FIXTURES, "calendario"), "K8")
        self.assertEqual(
            [(d.arquivo, d.linha, d.tipo, d.trecho) for d in achados],
            [
                ("docs/intention/ids.md", 3, "texto-solto", "K8"),
                ("docs/intention/ids.md", 5, "texto-solto", "K8"),
            ],
        )


def executar(*argv: str) -> tuple[int, str, str]:
    saida, erro = io.StringIO(), io.StringIO()
    codigo = impacto.main(list(argv), saida, erro)
    return codigo, saida.getvalue(), erro.getvalue()


def instantaneo(pasta: str) -> dict[str, str]:
    resumo = {}
    for diretorio, _, nomes in os.walk(pasta):
        for nome in nomes:
            caminho = os.path.join(diretorio, nome)
            with open(caminho, "rb") as arquivo:
                resumo[caminho] = hashlib.sha256(arquivo.read()).hexdigest()
    return resumo


class LinhaDeComandoTest(unittest.TestCase):
    RAIZ = os.path.join(FIXTURES, "calendario")

    def test_saida_tem_arquivo_linha_tipo_e_trecho_separados_por_tabulacao(self) -> None:
        codigo, saida, erro = executar("--raiz", self.RAIZ, CONTEXTO, "8.3")
        linhas = saida.splitlines()
        self.assertEqual(codigo, 0)
        self.assertEqual(
            linhas[0].split("\t")[:3],
            ["1", "docs/decisions/0001-um.md:3", "link-com-ancora"],
        )
        self.assertIn(
            "5\tdocs/decisions/0005-cinco.md:3\ttexto-solto\tseção 8.3 (alvo implícito)",
            linhas,
        )
        self.assertEqual([linha.split("\t")[0] for linha in linhas], [str(n) for n in range(1, 8)])
        self.assertIn("link-com-ancora: 3", erro)
        self.assertIn("link-sem-ancora: 1", erro)
        self.assertIn("texto-solto: 3", erro)

    def test_id_e_ancora_embutida_no_alvo(self) -> None:
        _, saida, _ = executar("--raiz", self.RAIZ, "K8")
        self.assertEqual(len(saida.splitlines()), 2)
        _, saida, _ = executar("--raiz", self.RAIZ, CONTEXTO + "#calendario-de-entrega")
        self.assertEqual(
            saida.splitlines()[0].split("\t")[:3],
            ["1", "docs/decisions/0002-dois.md:3", "link-com-ancora"],
        )

    def test_alvo_inexistente_sai_com_codigo_2_e_mensagem(self) -> None:
        codigo, saida, erro = executar("--raiz", self.RAIZ, CONTEXTO, "9.9")
        self.assertEqual((codigo, saida), (2, ""))
        self.assertIn("seção 9.9 não encontrada", erro)

    def test_sem_dependentes_sai_com_codigo_0(self) -> None:
        codigo, saida, _ = executar("--raiz", self.RAIZ, "K999")
        self.assertEqual((codigo, saida), (0, ""))

    def test_roda_offline_e_nao_altera_nenhum_arquivo(self) -> None:
        antes = instantaneo(self.RAIZ)
        with mock.patch.object(socket, "socket", side_effect=AssertionError("rede")):
            executar("--raiz", self.RAIZ, CONTEXTO, "8.3")
            executar("--raiz", self.RAIZ, "K8")
        self.assertEqual(instantaneo(self.RAIZ), antes)


class CitacoesAmbiguasTest(unittest.TestCase):
    def test_link_de_outra_secao_e_secao_propria_de_outro_documento_ficam_de_fora(self) -> None:
        achados = impacto.dependentes(os.path.join(FIXTURES, "ambiguas"), CONTEXTO, "8.3")
        self.assertEqual(
            [(d.arquivo, d.linha, d.tipo, d.trecho) for d in achados],
            [
                (
                    "docs/decisions/0001-um.md",
                    3,
                    "link-sem-ancora",
                    "[seção 8.3](../intention/business-context.md)",
                )
            ],
        )


class RestricaoTest(unittest.TestCase):
    RAIZ = os.path.join(FIXTURES, "restricoes")

    def citacoes(self, *args: str, **kwargs: str | None) -> list[tuple[str, int, str, str]]:
        achados = impacto.dependentes(self.RAIZ, *args, **kwargs)
        return [
            (d.arquivo, d.linha, d.tipo, d.trecho)
            for d in achados
            if d.tipo != "texto-solto" or d.trecho.startswith("restri")
        ]

    def test_restricao_sem_nome_de_documento_sai_como_implicita(self) -> None:
        self.assertEqual(
            self.citacoes(CONTEXTO)[0],
            ("docs/decisions/0001-um.md", 3, "texto-solto", "restrição 1 (alvo implícito)"),
        )

    def test_nome_do_documento_na_linha_ou_estar_nele_dispensa_a_marca(self) -> None:
        self.assertEqual(
            [c for c in self.citacoes(CONTEXTO) if c[0].endswith(("0002-dois.md", "context.md"))],
            [
                ("docs/decisions/0002-dois.md", 3, "texto-solto", "restrição 2"),
                (CONTEXTO, 5, "texto-solto", "restrição 1"),
            ],
        )

    def test_lista_de_numeros_gera_uma_linha_por_numero(self) -> None:
        trechos = [(d[1], d[3]) for d in self.citacoes(CONTEXTO) if d[0].endswith("0003-tres.md")]
        self.assertEqual(
            trechos,
            [
                (3, "restrição 1 (alvo implícito)"),
                (3, "restrição 2 (alvo implícito)"),
                (3, "restrição 3 (alvo implícito)"),
            ],
        )

    def test_restricao_de_negocio_com_cerquilha(self) -> None:
        self.assertEqual(
            [c for c in self.citacoes(CONTEXTO) if c[0].endswith("0004-quatro.md")],
            [("docs/decisions/0004-quatro.md", 3, "texto-solto", "restrição 2 (alvo implícito)")],
        )

    def test_alvo_secao_12_ve_todas_as_citacoes_e_outra_secao_nenhuma(self) -> None:
        def soltas(*args: str) -> list[tuple[str, int, str, str]]:
            return [c for c in self.citacoes(CONTEXTO, *args) if c[2] == "texto-solto"]

        self.assertLessEqual(set(soltas()), set(soltas("12")))
        self.assertEqual(soltas("8"), [])

    def test_alvo_ancora_do_item_ve_so_a_restricao_da_posicao_dele(self) -> None:
        self.assertEqual(
            [
                (os.path.basename(c[0]), c[3])
                for c in self.citacoes(CONTEXTO, ancora="restricao-dois")
                if c[2] == "texto-solto"
            ],
            [
                ("0002-dois.md", "restrição 2"),
                ("0003-tres.md", "restrição 2 (alvo implícito)"),
                ("0004-quatro.md", "restrição 2 (alvo implícito)"),
            ],
        )

    def test_item_sem_ancora_so_aparece_no_alvo_secao_12(self) -> None:
        por_ancora = self.citacoes(CONTEXTO, ancora="restricao-um")
        self.assertNotIn("restrição 3 (alvo implícito)", [c[3] for c in por_ancora])
        self.assertIn("restrição 3 (alvo implícito)", [c[3] for c in self.citacoes(CONTEXTO, "12")])

    def test_link_para_outro_documento_na_linha_nao_esconde_a_citacao(self) -> None:
        self.assertEqual(
            [c for c in self.citacoes(CONTEXTO, "12") if c[0].endswith("0006-seis.md")],
            [
                (
                    "docs/decisions/0006-seis.md",
                    3,
                    "texto-solto",
                    "restrição 1 (alvo implícito)",
                )
            ],
        )

    def test_link_para_outra_secao_do_contexto_nao_esconde_a_restricao(self) -> None:
        self.assertEqual(
            [c for c in self.citacoes(CONTEXTO, "12") if c[0].endswith("0007-sete.md")],
            [("docs/decisions/0007-sete.md", 3, "texto-solto", "restrição 4")],
        )

    def test_arquivo_inteiro_so_considera_coberta_a_restricao_que_o_link_leva_a_secao_12(self) -> None:
        def do_arquivo(nome: str) -> list[tuple[int, str, str]]:
            return [(c[1], c[2], c[3]) for c in self.citacoes(CONTEXTO) if c[0].endswith(nome)]

        self.assertEqual(
            do_arquivo("0007-sete.md"),
            [(3, "link-sem-ancora", "[seção 9](../intention/business-context.md)"), (3, "texto-solto", "restrição 4")],
        )
        self.assertEqual(
            do_arquivo("0008-oito.md"),
            [
                (3, "link-com-ancora", "[frescor](../intention/business-context.md#8-frescor)"),
                (3, "texto-solto", "restrição 3"),
            ],
        )
        self.assertEqual(
            do_arquivo("0009-nove.md"),
            [(3, "link-sem-ancora", "[contexto, seção 12](../intention/business-context.md)")],
        )

    def test_contexto_na_linha_dispensa_a_marca_de_alvo_implicito(self) -> None:
        self.assertEqual(
            [c for c in self.citacoes(CONTEXTO, "12") if c[0].endswith("0010-dez.md")],
            [("docs/decisions/0010-dez.md", 3, "texto-solto", "restrição 4")],
        )

    def test_links_para_o_item_ou_para_o_arquivo(self) -> None:
        def do_cinco(*args: str, **kwargs: str | None) -> list[tuple[int, str]]:
            return [(c[1], c[2]) for c in self.citacoes(CONTEXTO, *args, **kwargs) if c[0].endswith("0005-cinco.md")]

        self.assertEqual(do_cinco("12"), [(3, "link-com-ancora"), (4, "link-sem-ancora")])
        self.assertEqual(do_cinco(ancora="restricao-dois"), [(3, "link-com-ancora")])
        self.assertEqual(do_cinco(ancora="restricao-um"), [(4, "link-sem-ancora")])


class RegraTest(unittest.TestCase):
    RAIZ = os.path.join(FIXTURES, "regras")

    def citacoes(self, *args: str) -> list[tuple[str, int, str, str]]:
        achados = impacto.dependentes(self.RAIZ, GUIDELINES, *args)
        return [
            (d.arquivo, d.linha, d.tipo, d.trecho)
            for d in achados
            if d.tipo != "texto-solto" or d.trecho.startswith("regra")
        ]

    def test_regra_n_atribuida_as_guidelines_com_a_marca_de_alvo_implicito(self) -> None:
        self.assertEqual(
            self.citacoes(),
            [
                ("CLAUDE.md", 3, "texto-solto", "regra 4"),
                (
                    "CLAUDE.md",
                    4,
                    "link-com-ancora",
                    "[Regra 3](docs/design/engineering-guidelines.md#2-coding-standards)",
                ),
                ("docs/decisions/0001-um.md", 3, "texto-solto", "regra 4 (alvo implícito)"),
                ("docs/decisions/0002-dois.md", 3, "texto-solto", "regra 1"),
                ("docs/decisions/0002-dois.md", 3, "texto-solto", "regra 3"),
                ("docs/decisions/0003-tres.md", 3, "texto-solto", "regra 4 (alvo implícito)"),
                ("docs/decisions/0004-quatro.md", 3, "texto-solto", "regra 3"),
                (GUIDELINES, 8, "texto-solto", "regra 1"),
            ],
        )

    def test_secao_do_alvo_filtra_pelo_numero_impresso_da_regra(self) -> None:
        def soltas(secao: str) -> list[tuple[str, str]]:
            return [(os.path.basename(c[0]), c[3]) for c in self.citacoes(secao) if c[2] == "texto-solto"]

        self.assertEqual(
            soltas("2.1"),
            [("0002-dois.md", "regra 1"), ("engineering-guidelines.md", "regra 1")],
        )
        self.assertEqual(
            soltas("2.2"),
            [
                ("CLAUDE.md", "regra 4"),
                ("CLAUDE.md", "regra 3"),
                ("0001-um.md", "regra 4 (alvo implícito)"),
                ("0002-dois.md", "regra 3"),
                ("0003-tres.md", "regra 4 (alvo implícito)"),
                ("0004-quatro.md", "regra 3"),
            ],
        )
        self.assertEqual(soltas("2.3"), [])


if __name__ == "__main__":
    unittest.main()

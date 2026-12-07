import io
import os
import socket
import unittest
from unittest import mock

import gate_citacoes

FIXTURES = os.path.join(os.path.dirname(__file__), "..", "fixtures", "gate")
BASE = os.path.join(FIXTURES, "base")


def executar(*argumentos: str) -> tuple[int, str, str]:
    saida, erro = io.StringIO(), io.StringIO()
    codigo = gate_citacoes.main(list(argumentos), saida=saida, erro=erro)
    return codigo, saida.getvalue(), erro.getvalue()


def falhas_de(arquivo: str, raiz: str = BASE) -> list[tuple[int, str]]:
    return [(f.linha, f.trecho) for f in gate_citacoes.citacoes_soltas(raiz) if f.arquivo == arquivo]


class RegraSoltaTest(unittest.TestCase):
    def test_regra_sem_link_falha_o_gate(self) -> None:
        codigo, saida, _ = executar("--raiz", BASE)
        self.assertEqual(codigo, 1)
        self.assertIn("docs/decisions/0001-regra-solta.md:3", saida)
        self.assertIn("regra 17", saida)


class LinkComAncoraTest(unittest.TestCase):
    def test_link_com_ancora_da_secao_do_item_cobre_a_citacao(self) -> None:
        self.assertEqual(falhas_de("docs/decisions/0002-com-ancora.md"), [])


class LinkSemAncoraValidaTest(unittest.TestCase):
    def test_link_sem_ancora_para_o_alvo_nao_cobre_a_citacao(self) -> None:
        self.assertEqual(
            falhas_de("docs/decisions/0003-sem-ancora-valida.md"),
            [
                (3, "regra 17"),
                (5, "restrição 4"),
                (7, "regra 17"),
                (9, "regra 17"),
            ],
        )


class PadroesBarradosTest(unittest.TestCase):
    def test_lista_de_numeros_gera_uma_falha_por_numero(self) -> None:
        self.assertEqual(
            falhas_de("docs/decisions/0004-lista-e-codigo.md"),
            [(3, "restrição 1"), (3, "restrição 4"), (3, "restrição 5")],
        )

    def test_codigo_inline_e_bloco_cercado_sao_ignorados(self) -> None:
        linhas = [linha for linha, _ in falhas_de("docs/decisions/0004-lista-e-codigo.md")]
        self.assertEqual(linhas, [3, 3, 3])

    def test_citacao_externa_art_item_ponto_e_figura_nao_geram_falha(self) -> None:
        self.assertEqual(falhas_de("docs/decisions/0005-externas.md"), [])

    def test_regra_sem_link_em_claude_md_continua_solta(self) -> None:
        self.assertEqual(falhas_de("CLAUDE.md"), [(3, "regra 17")])


class SecaoSoltaTest(unittest.TestCase):
    def test_secao_so_falha_quando_cita_outro_documento_sem_link_com_ancora(self) -> None:
        self.assertEqual(
            falhas_de("docs/decisions/0006-secao.md"),
            [
                (5, "seção 8"),
                (11, "seção 3"),
                (13, "seção 1"),
                (15, "seção 8"),
                (19, "seção 1"),
            ],
        )


class CliTest(unittest.TestCase):
    def test_sem_citacao_solta_sai_com_codigo_0_e_sem_saida(self) -> None:
        codigo, saida, erro = executar("--raiz", os.path.join(FIXTURES, "limpa"))
        self.assertEqual((codigo, saida, erro), (0, "", ""))

    def test_falha_traz_arquivo_linha_trecho_e_a_mensagem_de_correcao(self) -> None:
        codigo, saida, erro = executar("--raiz", BASE)
        self.assertEqual(codigo, 1)
        self.assertIn("docs/decisions/0001-regra-solta.md:3: regra 17\n", saida)
        self.assertIn("link com âncora", erro)

    def test_so_docs_e_md_da_raiz_entram_no_escopo(self) -> None:
        codigo, saida, _ = executar("--raiz", os.path.join(FIXTURES, "escopo"))
        self.assertEqual((codigo, saida), (0, ""))

    def test_roda_sem_rede(self) -> None:
        with mock.patch.object(socket, "socket", side_effect=AssertionError("rede")):
            executar("--raiz", BASE)


class LinkSemAncoraDeOutraSecaoTest(unittest.TestCase):
    def test_link_sem_ancora_so_reprova_se_o_arquivo_dele_tem_a_secao(self) -> None:
        self.assertEqual(falhas_de("docs/decisions/0007-link-sem-ancora.md"), [(5, "seção 7")])

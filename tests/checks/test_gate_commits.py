"""Testes do gate de formato de commit e de título de PR (guidelines, seção 6.3)."""

import io
import os
import subprocess
import tempfile
import unittest

import gate_commits


class ValidarTituloTest(unittest.TestCase):
    def test_aceita_cada_tipo_da_secao_6_3(self):
        for tipo in ("docs", "feat", "fix", "refactor", "test", "chore", "ci", "revert"):
            with self.subTest(tipo=tipo):
                self.assertIsNone(gate_commits.validar_titulo(f"{tipo}: fazer algo"))

    def test_aceita_escopo_e_marca_de_quebra(self):
        self.assertIsNone(gate_commits.validar_titulo("feat(gates): adicionar plugin"))
        self.assertIsNone(gate_commits.validar_titulo("fix!: trocar o contrato"))
        self.assertIsNone(gate_commits.validar_titulo("feat(api)!: trocar o contrato"))

    def test_reprova_titulo_sem_tipo(self):
        self.assertIn("tipo", gate_commits.validar_titulo("Corrigir coisa"))

    def test_reprova_tipo_fora_da_lista(self):
        self.assertIsNotNone(gate_commits.validar_titulo("perf: acelerar"))
        self.assertIsNotNone(gate_commits.validar_titulo("Feat: maiuscula"))

    def test_reprova_sem_espaco_depois_dos_dois_pontos(self):
        self.assertIsNotNone(gate_commits.validar_titulo("feat:sem espaco"))

    def test_reprova_texto_vazio_ou_so_espaco(self):
        self.assertIsNotNone(gate_commits.validar_titulo("feat: "))
        self.assertIsNotNone(gate_commits.validar_titulo("feat:   "))

    def test_reprova_escopo_vazio(self):
        self.assertIsNotNone(gate_commits.validar_titulo("feat(): algo"))

    def test_reprova_revert_do_github_e_explica_a_reescrita(self):
        motivo = gate_commits.validar_titulo('Revert "feat: algo"')
        self.assertIn("revert: <título original>", motivo)

    def test_reprova_fixup_e_squash(self):
        self.assertIsNotNone(gate_commits.validar_titulo("fixup! feat: algo"))
        self.assertIsNotNone(gate_commits.validar_titulo("squash! feat: algo"))


class ColetarViolacoesTest(unittest.TestCase):
    def test_lista_todas_as_violacoes_e_nao_so_a_primeira(self):
        commits = [("a" * 40, "feat: ok"), ("b" * 40, "Corrigir"), ("c" * 40, "tudo")]
        violacoes = gate_commits.coletar_violacoes(commits, "Titulo ruim")
        self.assertEqual(len(violacoes), 3)
        self.assertTrue(violacoes[0].startswith("commit bbbbbbb:"))
        self.assertTrue(violacoes[1].startswith("commit ccccccc:"))
        self.assertTrue(violacoes[2].startswith("título do PR:"))

    def test_sem_violacao_devolve_lista_vazia(self):
        self.assertEqual(gate_commits.coletar_violacoes([("a" * 40, "ci: ok")], "ci: ok"), [])

    def test_titulo_do_pr_e_opcional(self):
        self.assertEqual(gate_commits.coletar_violacoes([("a" * 40, "ci: ok")], None), [])


class MainTest(unittest.TestCase):
    """Roda o gate sobre um repositório git temporário."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = self._tmp.name
        self._git("init", "-q", "-b", "main")
        self.base = self._commit("chore: base")

    def _git(self, *args):
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@t.invalid",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@t.invalid",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
        }
        return subprocess.run(
            ["git", "-C", self.repo, *args], check=True, env=env, capture_output=True, text=True
        ).stdout.strip()

    def _commit(self, titulo):
        self._git("commit", "-q", "--allow-empty", "-m", titulo)
        return self._git("rev-parse", "HEAD")

    def _rodar(self, *args):
        saida, erro = io.StringIO(), io.StringIO()
        codigo = gate_commits.main(["--repo", self.repo, *args], saida=saida, erro=erro)
        return codigo, saida.getvalue(), erro.getvalue()

    def test_sucesso_quando_todos_os_commits_e_o_titulo_seguem_o_padrao(self):
        self._commit("feat: um")
        head = self._commit("test: dois")
        codigo, saida, _ = self._rodar("--base", self.base, "--head", head, "--titulo-pr", "feat: pr")
        self.assertEqual((codigo, saida), (0, ""))

    def test_falha_e_lista_cada_commit_ruim(self):
        self._commit("Corrigir coisa")
        head = self._commit("outra coisa")
        codigo, saida, erro = self._rodar("--base", self.base, "--head", head)
        self.assertEqual(codigo, 1)
        self.assertEqual(saida.count("commit "), 2)
        self.assertIn("2 violação", erro)

    def test_so_olha_os_commits_depois_da_base(self):
        head = self._commit("feat: unico")
        self.assertEqual(self._rodar("--base", self.base, "--head", head)[0], 0)

    def test_ignora_commit_de_merge(self):
        self._git("switch", "-q", "-c", "lado")
        self._commit("feat: lado")
        self._git("switch", "-q", "main")
        self._commit("feat: principal")
        self._git("merge", "-q", "--no-ff", "-m", "Merge branch 'lado'", "lado")
        head = self._git("rev-parse", "HEAD")
        self.assertEqual(self._rodar("--base", self.base, "--head", head)[0], 0)

    def test_titulo_do_pr_ruim_falha_mesmo_com_commits_bons(self):
        head = self._commit("feat: bom")
        codigo, saida, _ = self._rodar("--base", self.base, "--head", head, "--titulo-pr", "Corrigir")
        self.assertEqual(codigo, 1)
        self.assertIn("título do PR", saida)

    def test_titulo_vazio_e_violacao_e_nao_quebra_a_leitura(self):
        self._git("commit", "-q", "--allow-empty", "--allow-empty-message", "-m", "")
        head = self._git("rev-parse", "HEAD")
        codigo, saida, _ = self._rodar("--base", self.base, "--head", head)
        self.assertEqual(codigo, 1)
        self.assertIn("commit ", saida)

    def test_titulo_do_pr_que_comeca_com_hifen_nao_vira_opcao(self):
        head = self._commit("feat: bom")
        codigo, saida, _ = self._rodar("--base", self.base, "--head", head, "--titulo-pr=-x")
        self.assertEqual(codigo, 1)
        self.assertIn("título do PR", saida)

    def test_base_invalida_e_erro_de_uso_e_nao_sucesso(self):
        head = self._commit("feat: bom")
        codigo, _, erro = self._rodar("--base", "0" * 40, "--head", head)
        self.assertEqual(codigo, 2)
        self.assertIn("git log", erro)


if __name__ == "__main__":
    unittest.main()

"""Testes do plugin de log sem dado pessoal (guidelines, regra 17)."""

import logging
import sys
from pathlib import Path

import log_sem_dado_pessoal as plugin

pytest_plugins = ["pytester"]

CPF_VALIDO = "529.982.247-25"
CPF_SEM_PONTUACAO = "52998224725"
CPF_DIGITO_ERRADO = "529.982.247-26"
CPF_REPETIDO = "111.111.111-11"


TESTES = Path(__file__).resolve().parent


def _rodar(pytester, monkeypatch):
    """Roda o teste gerado num processo à parte: o log dele não pode cair no caplog deste."""
    monkeypatch.setenv("PYTHONPATH", str(TESTES))
    return pytester.runpytest_subprocess("-p", "log_sem_dado_pessoal")


class AcharDadoPessoalTest:
    def test_cpf_valido_com_e_sem_pontuacao(self):
        assert plugin.achar_dado_pessoal(f"cliente {CPF_VALIDO}") == ["cpf"]
        assert plugin.achar_dado_pessoal(f"cliente {CPF_SEM_PONTUACAO}") == ["cpf"]

    def test_cpf_com_digito_verificador_errado_nao_e_dado_pessoal(self):
        assert plugin.achar_dado_pessoal(CPF_DIGITO_ERRADO) == []

    def test_cpf_de_digitos_repetidos_nao_e_dado_pessoal(self):
        assert plugin.achar_dado_pessoal(CPF_REPETIDO) == []

    def test_numero_longo_nao_vira_cpf_por_pedaco(self):
        assert plugin.achar_dado_pessoal("protocolo 1" + CPF_SEM_PONTUACAO + "9") == []

    def test_email(self):
        assert plugin.achar_dado_pessoal("enviado para ana@exemplo.com.br") == ["email"]

    def test_canario(self):
        canario = plugin.CANARIOS[0]
        assert plugin.achar_dado_pessoal(f"campo={canario}") == ["canario"]

    def test_texto_com_identificador_substituto_e_contagem_passa(self):
        assert plugin.achar_dado_pessoal("lote 42 com 3 rejeitados, id=7f3a9c") == []

    def test_lista_cada_tipo_uma_vez_em_ordem(self):
        texto = f"a@b.co {CPF_VALIDO} {CPF_SEM_PONTUACAO} {plugin.CANARIOS[0]}"
        assert plugin.achar_dado_pessoal(texto) == ["canario", "cpf", "email"]


class VerificarRegistrosTest:
    def _registro(self, mensagem, *args, exc_info=None):
        return logging.LogRecord("x", logging.INFO, __file__, 1, mensagem, args, exc_info)

    def test_registro_limpo_nao_gera_violacao(self):
        assert plugin.verificar_registros([self._registro("lote %s ok", 1)]) == []

    def test_argumento_formatado_entra_na_checagem(self):
        violacoes = plugin.verificar_registros([self._registro("cliente %s", CPF_VALIDO)])
        assert violacoes == ["cpf na mensagem (logger x)"]

    def test_mensagem_de_excecao_entra_na_checagem(self):
        try:
            raise ValueError("linha invalida: ana@exemplo.com")
        except ValueError:
            registro = self._registro("falhou", exc_info=sys.exc_info())
        violacoes = plugin.verificar_registros([registro])
        assert violacoes == ["email na exceção (logger x)"]

    def test_campo_extra_entra_na_checagem(self):
        registro = self._registro("lote ok")
        registro.cliente = "ana@exemplo.com"
        assert plugin.verificar_registros([registro]) == ["email no campo extra cliente (logger x)"]

    def test_exc_text_ja_formatado_entra_na_checagem(self):
        registro = self._registro("falhou")
        registro.exc_text = f"ValueError: {CPF_VALIDO}"
        assert plugin.verificar_registros([registro]) == ["cpf na exceção (logger x)"]

    def test_violacao_nao_repete_o_valor_pessoal(self):
        violacoes = plugin.verificar_registros([self._registro("cliente %s", CPF_VALIDO)])
        assert CPF_VALIDO not in violacoes[0]


class FixtureAutouseTest:
    def test_teste_que_loga_cpf_falha(self, pytester, monkeypatch):
        pytester.makepyfile(
            f"""
            import logging

            def test_vaza():
                logging.getLogger("x").info("cliente %s", "{CPF_VALIDO}")
            """
        )
        resultado = _rodar(pytester, monkeypatch)
        resultado.assert_outcomes(passed=1, errors=1)
        resultado.stdout.fnmatch_lines(["*dado pessoal em log*cpf*"])

    def test_teste_que_loga_so_contagem_passa(self, pytester, monkeypatch):
        pytester.makepyfile(
            """
            import logging

            def test_limpo():
                logging.getLogger("x").debug("lote 1 com 0 rejeitados")
            """
        )
        resultado = _rodar(pytester, monkeypatch)
        resultado.assert_outcomes(passed=1)

    def test_canario_em_log_falha_de_ponta_a_ponta(self, pytester, monkeypatch):
        pytester.makepyfile(
            f"""
            import logging

            def test_vaza_canario():
                logging.getLogger("x").info("campo=%s", "{plugin.CANARIOS[0]}")
            """
        )
        resultado = _rodar(pytester, monkeypatch)
        resultado.assert_outcomes(passed=1, errors=1)
        resultado.stdout.fnmatch_lines(["*canario*"])

    def test_log_abaixo_do_nivel_padrao_tambem_e_checado(self, pytester, monkeypatch):
        pytester.makepyfile(
            """
            import logging

            def test_vaza_em_debug():
                logging.getLogger("x").debug("email %s", "ana@exemplo.com")
            """
        )
        resultado = _rodar(pytester, monkeypatch)
        resultado.assert_outcomes(passed=1, errors=1)

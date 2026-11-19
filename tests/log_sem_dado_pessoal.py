"""Plugin do pytest: reprova o teste cujo log carrega dado pessoal (guidelines, regra 17).

Cobre a mensagem formatada, a exceção, a pilha e os campos de `extra=` de cada registro,
em qualquer nível. Detecta canários (valores falsos que os testes usam como dado pessoal),
CPF com dígito verificador válido e e-mail. Não cobre nome livre nem endereço, que não têm
forma verificável, e não formata log: o formatador estruturado (regra 16) é de outra tarefa.
Não vê log de logger com propagate=False, nem o que o teste apaga com caplog.clear(). Número
de 11 dígitos sem pontuação que passe no dígito verificador conta como CPF.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Iterator

import pytest

# Valores falsos que um teste pode usar como campo pessoal: se aparecerem em log, vazou.
CANARIOS = ("CANARIO_PESSOAL_NOME", "CANARIO_PESSOAL_DOCUMENTO")

_CPF = re.compile(r"(?<!\d)(\d{3})\.?(\d{3})\.?(\d{3})-?(\d{2})(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# Atributos que todo LogRecord tem; o que sobra veio de `extra=` (campo do log estruturado).
_CAMPOS_PADRAO = frozenset(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}


def _cpf_valido(digitos: str) -> bool:
    """Confere os dois dígitos verificadores; sequência de dígitos iguais é inválida."""
    if len(set(digitos)) == 1:
        return False
    for tamanho in (9, 10):
        soma = sum(int(d) * peso for d, peso in zip(digitos, range(tamanho + 1, 1, -1)))
        digito = (soma * 10 % 11) % 10
        if digito != int(digitos[tamanho]):
            return False
    return True


def achar_dado_pessoal(texto: str) -> list[str]:
    """Devolve os tipos de dado pessoal achados no texto, sem repetição e em ordem alfabética.

    Os tipos são "canario", "cpf" e "email". Nunca devolve o valor achado.
    """
    achados = set()
    if any(canario in texto for canario in CANARIOS):
        achados.add("canario")
    if any(_cpf_valido("".join(grupos)) for grupos in _CPF.findall(texto)):
        achados.add("cpf")
    if _EMAIL.search(texto):
        achados.add("email")
    return sorted(achados)


def _textos(registro: logging.LogRecord) -> Iterator[tuple[str, str]]:
    """Gera (onde, texto) para cada parte do registro que pode carregar dado pessoal."""
    yield "na mensagem", registro.getMessage()
    if registro.exc_info:
        yield "na exceção", logging.Formatter().formatException(registro.exc_info)
    if registro.exc_text:
        yield "na exceção", registro.exc_text
    if registro.stack_info:
        yield "na pilha", registro.stack_info
    for campo in sorted(vars(registro).keys() - _CAMPOS_PADRAO):
        yield f"no campo extra {campo}", str(getattr(registro, campo))


def verificar_registros(registros: Iterable[logging.LogRecord]) -> list[str]:
    """Lista as violações da regra 17, sem o valor pessoal, uma por tipo e lugar."""
    violacoes = []
    for registro in registros:
        for onde, texto in _textos(registro):
            for tipo in achar_dado_pessoal(texto):
                violacoes.append(f"{tipo} {onde} (logger {registro.name})")
    return violacoes


@pytest.fixture(autouse=True)
def _log_sem_dado_pessoal(caplog: pytest.LogCaptureFixture) -> Iterator[None]:
    """Reprova, ao fim de cada teste, o log que carrega dado pessoal."""
    with caplog.at_level(logging.DEBUG):
        yield
    # caplog.records só tem a fase corrente; a do teste (call) fica em get_records.
    registros = [r for fase in ("setup", "call", "teardown") for r in caplog.get_records(fase)]
    violacoes = verificar_registros(registros)
    if violacoes:
        pytest.fail("dado pessoal em log (regra 17): " + "; ".join(violacoes), pytrace=False)

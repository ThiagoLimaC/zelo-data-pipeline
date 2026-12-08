"""Dublê em memória da porta `MapaDeIdentificadores` e os testes dele.

Os testes de domínio, de tarefa e de integração o importam.
"""

import itertools
import secrets
from collections.abc import Callable, Iterable

import pytest

from zelo_pipeline.ports.mapa_de_identificadores import MapaDeIdentificadores

CPF_A = "52998224725"
CPF_B = "11144477735"


class MapaEmMemoria(MapaDeIdentificadores):
    """Guarda o mapa num dicionário; o identificador é aleatório e `gerar_id` é injetável."""

    def __init__(self, gerar_id: Callable[[], str] | None = None) -> None:
        self._gerar_id = gerar_id or (lambda: secrets.token_hex(16))
        self._mapa: dict[str, str] = {}

    def resolver(self, cpfs: Iterable[str]) -> dict[str, str]:
        """Devolve o substituto de cada CPF, gerando um aleatório para o que ainda não tem."""
        cpfs = list(cpfs)
        for cpf in cpfs:
            if cpf not in self._mapa:
                novo = self._gerar_id()
                if novo in self._mapa.values():
                    # Dois titulares com o mesmo substituto virariam um só; nunca o valor na mensagem.
                    raise ValueError("o gerador devolveu um identificador substituto repetido")
                self._mapa[cpf] = novo
        return {cpf: self._mapa[cpf] for cpf in cpfs}


class MapaEmMemoriaTest:
    def test_mesmo_cpf_volta_o_mesmo_substituto(self):
        mapa = MapaEmMemoria()
        primeiro = mapa.resolver([CPF_A, CPF_B])
        assert mapa.resolver([CPF_A]) == {CPF_A: primeiro[CPF_A]}
        assert primeiro[CPF_A] != primeiro[CPF_B]

    def test_substituto_e_aleatorio_e_sem_relacao_com_o_cpf(self):
        um, outro = MapaEmMemoria(), MapaEmMemoria()
        substituto = um.resolver([CPF_A])[CPF_A]
        assert substituto != outro.resolver([CPF_A])[CPF_A]
        assert CPF_A not in substituto

    def test_gerador_de_identificador_e_injetavel(self):
        contador = itertools.count(1)
        mapa = MapaEmMemoria(gerar_id=lambda: f"id{next(contador)}")
        assert mapa.resolver([CPF_A, CPF_B]) == {CPF_A: "id1", CPF_B: "id2"}

    def test_mapa_nao_expoe_o_cpf_no_repr_nem_no_identificador(self):
        mapa = MapaEmMemoria()
        substituto = mapa.resolver([CPF_A])[CPF_A]
        assert CPF_A not in repr(substituto)
        assert CPF_A not in substituto

    def test_identificador_repetido_do_gerador_e_recusado_sem_o_cpf(self):
        mapa = MapaEmMemoria(gerar_id=lambda: "igual")
        with pytest.raises(ValueError, match="repetido") as erro:
            mapa.resolver([CPF_A, CPF_B])
        assert CPF_A not in str(erro.value)

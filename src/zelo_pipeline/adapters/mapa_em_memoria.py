"""Adaptador em memória da porta `MapaDeIdentificadores`, para teste e para o fluxo sintético."""

from __future__ import annotations

import secrets
from collections.abc import Callable, Iterable

from zelo_pipeline.ports.mapa_de_identificadores import MapaDeIdentificadores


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

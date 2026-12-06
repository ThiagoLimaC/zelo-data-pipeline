"""Testa a trava que impede os testes de ambiente real de rodar fora da homologação, sem tocar o ambiente."""

from __future__ import annotations

import pytest
from ambiente_real.apoio import exigir_homologacao


class TravaDeAmbienteTest:
    def test_homologacao_passa(self):
        exigir_homologacao("homologacao")

    @pytest.mark.parametrize("valor", [None, "", "producao", "prod", "Homologacao", "homologacao "])
    def test_qualquer_outro_valor_e_recusado_com_mensagem_clara(self, valor):
        with pytest.raises(RuntimeError, match="ZELO_AMBIENTE=homologacao"):
            exigir_homologacao(valor)

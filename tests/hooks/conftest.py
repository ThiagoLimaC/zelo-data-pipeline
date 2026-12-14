"""Fixtures dos testes do hook de limites da IA."""

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from execucao_hook import Resultado, executar

RAIZ = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def caminho_hook() -> Path:
    """Caminho do hook sob teste: `$ZELO_CONFIG_IA/hooks/guardar_limites.py` (padrão `.claude`)."""
    pasta = Path(os.environ.get("ZELO_CONFIG_IA", ".claude"))
    if not pasta.is_absolute():
        pasta = RAIZ / pasta
    return pasta / "hooks" / "guardar_limites.py"


@pytest.fixture(scope="session")
def rodar_bruto(caminho_hook: Path) -> Callable[[str], Resultado]:
    """Roda o hook com um texto qualquer no stdin."""
    return lambda entrada: executar(caminho_hook, entrada)


@pytest.fixture(scope="session")
def rodar(rodar_bruto: Callable[[str], Resultado]) -> Callable[[str, dict[str, Any]], Resultado]:
    """Roda o hook com o evento `{tool_name, tool_input}` serializado em JSON."""
    return lambda ferramenta, entrada: rodar_bruto(json.dumps({"tool_name": ferramenta, "tool_input": entrada}))


@pytest.fixture(scope="session")
def bash(rodar: Callable[[str, dict[str, Any]], Resultado]) -> Callable[[str], Resultado]:
    """Roda o hook com uma chamada da ferramenta Bash."""
    return lambda comando: rodar("Bash", {"command": comando})

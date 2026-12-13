"""Executa o hook de limites da IA como o Claude Code o executa: por subprocesso, com JSON no stdin."""

import json
import subprocess
import sys
from pathlib import Path

EXIT_PASSA = 0
EXIT_BLOQUEIA = 2


class Resultado:
    """Saída de uma execução do hook: código, stdout e stderr."""

    def __init__(self, codigo: int, saida: str, erro: str) -> None:
        self.codigo = codigo
        self.saida = saida
        self.erro = erro

    @property
    def decisao(self) -> str | None:
        """Decisão de permissão que o hook imprimiu em JSON, ou None."""
        if not self.saida.strip():
            return None
        return json.loads(self.saida)["hookSpecificOutput"]["permissionDecision"]


def executar(caminho_hook: Path, entrada: str) -> Resultado:
    """Roda o hook com `entrada` no stdin e devolve o resultado."""
    processo = subprocess.run(
        [sys.executable, str(caminho_hook)],
        input=entrada,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    return Resultado(processo.returncode, processo.stdout, processo.stderr)

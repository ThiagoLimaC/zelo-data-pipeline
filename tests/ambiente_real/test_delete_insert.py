"""Teste 8 do roteiro de consistência: o `delete+insert` do dbt, no SQL que o dbt envia e na falha entre os dois.

Confere o `BEGIN` e o `COMMIT` que o dbt envia (reexecução idempotente de um dia) e força a falha entre o
`delete` e o `insert` numa tabela sintética. Variáveis no cabeçalho do `conftest.py`.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from ambiente_real.apoio import escalar, executar, tentar

RAIZ = Path(__file__).resolve().parents[2]
MODELO = "int_contrato_parcelas"


def _executar_dbt(dia: str, destino: Path) -> str:
    """Roda o modelo do dia e devolve a saída do dbt mais o SQL gravado em `target/run`, sem dado de negócio."""
    dbt = Path(sys.executable).parent / "dbt"
    comando = [
        str(dbt),
        "run",
        "--select",
        MODELO,
        "--vars",
        f'{{"data_processamento": "{dia}"}}',
        "--project-dir",
        str(RAIZ / "dbt"),
        "--profiles-dir",
        str(RAIZ / "dbt"),
        "--target-path",
        str(destino),
        "--log-path",
        str(destino),
        "--debug",
    ]
    resultado = subprocess.run(comando, capture_output=True, text=True, check=False, timeout=900)
    arquivos = sorted(destino.rglob(f"run/**/{MODELO}.sql"))
    sql_gravado = "\n".join(a.read_text(encoding="utf-8") for a in arquivos)
    assert resultado.returncode == 0, f"dbt run falhou (código {resultado.returncode}); veja a saída do dbt no terminal"
    return f"{resultado.stdout}\n{sql_gravado}"


def _embrulhado(texto: str) -> bool:
    """Diz se o `delete` e o `insert` estão entre um `begin` e um `commit`, sem `commit` entre os dois.

    O dbt-snowflake manda `BEGIN` e `COMMIT` como instruções separadas (sem `;` no log), então o teste procura a
    palavra inteira, e não o texto `begin;`.
    """
    minusculo = re.sub(r"\s+", " ", texto.lower())
    delete = minusculo.find("delete from ")
    insercao = minusculo.find("insert into ", delete)
    if delete < 0 or insercao < 0:
        return False
    begin = re.compile(r"(?<![\w.])begin(?!\w)")
    commit = re.compile(r"(?<![\w.])commit(?!\w)")
    return (
        begin.search(minusculo, 0, delete) is not None
        and commit.search(minusculo, insercao) is not None
        and commit.search(minusculo, delete, insercao) is None
    )


class DeleteInsertTest:
    def test_8_o_sql_do_dbt_embrulha_o_delete_e_o_insert_em_begin_e_commit(self, tmp_path, registrar):
        dia = os.environ.get("ZELO_DIA_DBT", "2026-11-03")
        saida = _executar_dbt(dia, tmp_path)
        embrulhado = _embrulhado(saida)
        registrar(f"o SQL do dbt para o dia {dia} embrulha o delete e o insert em BEGIN e COMMIT={embrulhado}")
        assert embrulhado

    def test_8_falha_entre_o_delete_e_o_insert_deixa_o_periodo_como_estava(
        self, esquema, sufixo, escritor, leitor, registrar
    ):
        tabela = f"{esquema}.T8_{sufixo}"
        executar(escritor, f"CREATE TABLE {tabela} (data_particao DATE, id NUMBER, valor NUMBER)")
        executar(
            escritor, f"INSERT INTO {tabela} VALUES ('2026-11-03', 1, 10), ('2026-11-03', 2, 20), ('2026-11-10', 3, 30)"
        )
        script = (
            f"BEGIN; DELETE FROM {tabela} WHERE data_particao = '2026-11-03'; "
            f"INSERT INTO {tabela} SELECT '2026-11-03'::DATE, 4, 'abc'::NUMBER; COMMIT;"
        )
        erro = tentar(escritor, script, num_statements=4)
        do_escritor = _dia(escritor, tabela)
        durante = _dia(leitor, tabela)
        executar(escritor, "ROLLBACK")
        depois = _dia(leitor, tabela)
        registrar(
            f"falha entre o delete e o insert dentro de begin/commit: erro={erro!r}; linhas do dia vistas pelo leitor "
            f"antes do ROLLBACK={durante} e depois={depois} (eram 2); o escritor via {do_escritor} "
            "antes do ROLLBACK (0 prova que o delete rodou)"
        )
        assert erro is not None
        assert (durante, depois) == (2, 2)

    def test_8_sem_o_begin_o_delete_ja_comitado_perde_o_periodo(self, esquema, sufixo, escritor, leitor, registrar):
        tabela = f"{esquema}.T8S_{sufixo}"
        executar(escritor, f"CREATE TABLE {tabela} (data_particao DATE, id NUMBER, valor NUMBER)")
        executar(escritor, f"INSERT INTO {tabela} VALUES ('2026-11-03', 1, 10), ('2026-11-03', 2, 20)")
        executar(escritor, f"DELETE FROM {tabela} WHERE data_particao = '2026-11-03'")
        erro = tentar(escritor, f"INSERT INTO {tabela} SELECT '2026-11-03'::DATE, 4, 'abc'::NUMBER")
        restantes = _dia(leitor, tabela)
        registrar(f"controle sem transação: o insert falhou ({erro!r}) e o dia ficou com {restantes} linha(s) (eram 2)")
        assert restantes == 0


def _dia(sessao: Any, tabela: str) -> int:
    return int(escalar(sessao, f"SELECT COUNT(*) FROM {tabela} WHERE data_particao = '2026-11-03'"))

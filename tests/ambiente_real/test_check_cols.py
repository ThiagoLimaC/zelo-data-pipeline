"""O ti-24 do LLD de camadas: o histórico derivado dos snapshots diários contra o snapshot `check` do dbt.

Roda o mini-projeto de `dbt_ti24` no esquema temporário; o papel do `conftest.py` precisa de `CREATE SCHEMA`.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from ambiente_real.apoio import executar

PROJETO = Path(__file__).parent / "dbt_ti24"
DIAS = ("2026-05-27", "2026-05-28", "2026-05-29", "2026-05-30")
CREDITOS_POR_HORA_DO_XS = 1  # o warehouse da homologação é XSMALL (módulo snowflake do Terraform)
MINIMO_DE_SEGUNDOS_FATURADOS = 60

ABERTA = date(9999, 12, 31)
D27, D28, D29, D30 = (date.fromisoformat(dia) for dia in DIAS)
# Escritas à mão a partir dos seis casos do roteiro, e não da execução de um dos dois caminhos. O C5 é a mudança
# retroativa: quitado vigente desde 28/05 e descoberto em 30/05.
VERSOES_ESPERADAS = [
    ("credito", "C1", D27, ABERTA),  # sem mudança
    ("credito", "C2", D27, D28),  # mudança de status
    ("credito", "C2", D28, ABERTA),
    ("credito", "C3", D27, ABERTA),  # só o saldo muda: não abre versão
    ("credito", "C4", D27, D29),  # renegociação no mesmo ID
    ("credito", "C4", D29, ABERTA),
    ("credito", "C5", D27, D30),  # status reescrito depois
    ("credito", "C5", D30, ABERTA),
    ("credito", "C6", D27, D28),  # some e volta
    ("credito", "C6", D29, ABERTA),
]


@dataclass(frozen=True)
class Derivado:
    """O que o modelo derivado gravou, dia a dia e reconstruído, e quanto o dbt levou."""

    esquema: str
    pasta: Path
    versoes: list[tuple[Any, ...]]
    historico: list[tuple[Any, ...]]
    reconstruido: list[tuple[Any, ...]]
    linhas: dict[str, int]
    segundos_da_fixture: float
    segundos_dos_dias: list[float]
    segundos_da_reconstrucao: float


@dataclass(frozen=True)
class Snapshot:
    """O que o snapshot `check` gravou e quanto o dbt levou."""

    versoes: list[tuple[Any, ...]]
    linhas: int
    segundos_dos_dias: list[float]


def _dbt(esquema: str, dia: str, pasta: Path, *argumentos: str) -> float:
    """Roda o dbt do mini-projeto na data de processamento `dia` e devolve a duração em segundos."""
    ambiente = {
        **os.environ,
        "ZELO_TI24_ESQUEMA": esquema.split(".")[1],
        "DBT_ENV_SECRET_CHAVE_PEM": os.environ["DBT_CHAVE_PEM"],
        "DBT_ENV_SECRET_CHAVE_PASSPHRASE": os.environ["DBT_CHAVE_PASSPHRASE"],
    }
    comando = [
        str(Path(sys.executable).parent / "dbt"),
        *argumentos,
        "--vars",
        f'{{"data_processamento": "{dia}"}}',
        "--project-dir",
        str(PROJETO),
        "--profiles-dir",
        str(PROJETO),
        "--target-path",
        str(pasta),
        "--log-path",
        str(pasta),
    ]
    inicio = time.monotonic()
    resultado = subprocess.run(comando, env=ambiente, capture_output=True, text=True, check=False, timeout=900)
    duracao = time.monotonic() - inicio
    assert resultado.returncode == 0, f"dbt {argumentos[0]} em {dia} falhou:\n{resultado.stdout[-4000:]}"
    return duracao


def _contar(sessao: Any, tabela: str) -> int:
    return executar(sessao, f"SELECT COUNT(*) FROM {tabela}")[0][0]


def _versoes_derivadas(sessao: Any, esquema: str) -> list[tuple[Any, ...]]:
    return executar(
        sessao,
        f"SELECT banco, id_contrato, valid_from, valid_to FROM {esquema}.HISTORICO_DERIVADO ORDER BY 1, 2, 3",
    )


def _historico_derivado(sessao: Any, esquema: str) -> list[tuple[Any, ...]]:
    """Todas as colunas, porque a reconstrução tem de repetir também o estado e o processamento de origem."""
    return executar(
        sessao,
        "SELECT banco, id_contrato, data_origem, status, produto, id_parceiro, condicoes_renegociadas, "
        "quantidade_parcelas, processamento_origem, valid_from, valid_to "
        f"FROM {esquema}.HISTORICO_DERIVADO ORDER BY banco, id_contrato, valid_from",
    )


@pytest.fixture(scope="module")
def derivado(abrir_sessao: Callable[..., Any], esquema: str, tmp_path_factory: pytest.TempPathFactory) -> Derivado:
    """Carrega a fixture, roda o modelo derivado dia a dia, apaga a tabela e a reconstrói, uma vez por módulo."""
    pasta = tmp_path_factory.mktemp("dbt_ti24")
    sessao = abrir_sessao()
    segundos_da_fixture = _dbt(esquema, DIAS[0], pasta, "seed")
    segundos_dos_dias = [_dbt(esquema, dia, pasta, "run", "--select", "historico_derivado") for dia in DIAS]
    versoes = _versoes_derivadas(sessao, esquema)
    historico = _historico_derivado(sessao, esquema)
    executar(sessao, f"DROP TABLE {esquema}.HISTORICO_DERIVADO")
    segundos_da_reconstrucao = _dbt(esquema, DIAS[-1], pasta, "run", "--select", "historico_derivado")
    return Derivado(
        esquema=esquema,
        pasta=pasta,
        versoes=versoes,
        historico=historico,
        reconstruido=_historico_derivado(sessao, esquema),
        linhas={t: _contar(sessao, f"{esquema}.{t}") for t in ("BRUTA_TI24", "HISTORICO_DERIVADO")},
        segundos_da_fixture=segundos_da_fixture,
        segundos_dos_dias=segundos_dos_dias,
        segundos_da_reconstrucao=segundos_da_reconstrucao,
    )


@pytest.fixture(scope="module")
def snapshot(abrir_sessao: Callable[..., Any], derivado: Derivado) -> Snapshot:
    """Roda o snapshot `check` dia a dia, à parte: se ele falhar, o resultado do derivado continua valendo."""
    segundos_dos_dias = [
        _dbt(derivado.esquema, dia, derivado.pasta, "build", "--select", "lote_do_dia", "snapshot_check")
        for dia in DIAS
    ]
    sessao = abrir_sessao()
    versoes = executar(
        sessao,
        "SELECT banco, id_contrato, dbt_valid_from::DATE, COALESCE(dbt_valid_to::DATE, '9999-12-31'::DATE) "
        f"FROM {derivado.esquema}.SNAPSHOT_CHECK ORDER BY 1, 2, 3",
    )
    return Snapshot(versoes, _contar(sessao, f"{derivado.esquema}.SNAPSHOT_CHECK"), segundos_dos_dias)


def _status_no_corte(sessao: Any, historico: str, evento: date, corte: date) -> list[str]:
    """Aplica a junção temporal do LLD ao C5: a versão que vale no evento, conhecida até o corte."""
    linhas = executar(
        sessao,
        f"SELECT status FROM ({historico}) "
        f"WHERE valid_from <= '{evento}'::DATE AND '{evento}'::DATE < valid_to "
        f"AND processamento_origem <= '{corte}'::DATE ORDER BY 1",
    )
    return [linha[0] for linha in linhas]


def _historico_sem_vigencia(esquema: str) -> str:
    """O histórico como o pipeline o grava: a versão começa no dia em que apareceu."""
    return (
        f"SELECT status, processamento_origem, valid_from, valid_to FROM {esquema}.HISTORICO_DERIVADO "
        "WHERE id_contrato = 'C5'"
    )


def _historico_com_vigencia(esquema: str) -> str:
    """O histórico como seria se a source informasse a vigência: a versão nova começa nela e fecha a anterior."""
    return f"""
        SELECT status, processamento_origem, valid_from,
            LEAD(valid_from, 1, '9999-12-31'::DATE) OVER (ORDER BY processamento_origem) AS valid_to
        FROM (
            SELECT h.status, h.processamento_origem, COALESCE(b.data_vigencia, h.valid_from) AS valid_from
            FROM {esquema}.HISTORICO_DERIVADO AS h
            LEFT JOIN {esquema}.BRUTA_TI24 AS b
                ON b.banco = h.banco AND b.id_contrato = h.id_contrato AND b.data_particao = h.processamento_origem
            WHERE h.id_contrato = 'C5'
        )
    """


class CheckColsTest:
    def test_o_historico_derivado_dia_a_dia_da_as_versoes_dos_seis_casos(self, derivado):
        assert derivado.versoes == VERSOES_ESPERADAS

    def test_o_snapshot_check_do_dbt_da_as_mesmas_chaves_e_intervalos_do_derivado(self, derivado, snapshot, registrar):
        so_no_snapshot = sorted(set(snapshot.versoes) - set(derivado.versoes))
        so_no_derivado = sorted(set(derivado.versoes) - set(snapshot.versoes))
        registrar(f"só no snapshot={so_no_snapshot}; só no derivado={so_no_derivado}")
        assert snapshot.versoes == derivado.versoes

    def test_o_historico_apagado_e_reconstruido_repete_todas_as_colunas(self, derivado, registrar):
        registrar(f"reconstrução igual à carga dia a dia={derivado.reconstruido == derivado.historico}")
        assert derivado.reconstruido == derivado.historico

    def test_sem_vigencia_informada_o_corte_anterior_acha_a_versao_antiga(self, derivado, escritor, registrar):
        historico = _historico_sem_vigencia(derivado.esquema)
        status = _status_no_corte(escritor, historico, evento=D29, corte=D29)
        registrar(f"vigência não informada, evento {D29}, corte {D29}: versões achadas={status}")
        assert status == ["em_atraso"]

    def test_com_vigencia_informada_o_corte_posterior_acha_a_versao_nova(self, derivado, escritor, registrar):
        historico = _historico_com_vigencia(derivado.esquema)
        # O corte anterior só registra, como manda o roteiro: lista vazia é o evento sem versão.
        anterior = _status_no_corte(escritor, historico, evento=D29, corte=D29)
        registrar(f"vigência informada, evento {D29}, corte {D29}: versões achadas={anterior}")
        assert _status_no_corte(escritor, historico, evento=D29, corte=D30) == ["quitado"]

    def test_o_custo_das_execucoes_entra_no_registro(self, derivado, snapshot, escritor, registrar):
        banco, nome = derivado.esquema.split(".")
        [(consultas, milissegundos, lidos, inseridas, nuvem)] = executar(
            escritor,
            "SELECT COUNT(*), SUM(execution_time), SUM(bytes_scanned), SUM(rows_inserted), "
            "SUM(credits_used_cloud_services) "
            f"FROM TABLE({banco}.INFORMATION_SCHEMA.QUERY_HISTORY(RESULT_LIMIT => 10000)) "
            f"WHERE query_tag = '{nome}'",
        )
        total = sum(
            [derivado.segundos_da_fixture, derivado.segundos_da_reconstrucao]
            + derivado.segundos_dos_dias
            + snapshot.segundos_dos_dias
        )
        faturados = max(total, MINIMO_DE_SEGUNDOS_FATURADOS)
        registrar(
            f"dbt: derivado por dia {[round(t) for t in derivado.segundos_dos_dias]} s, reconstrução "
            f"{derivado.segundos_da_reconstrucao:.0f} s, snapshot por dia "
            f"{[round(t) for t in snapshot.segundos_dos_dias]} s, total {total:.0f} s"
        )
        registrar(
            f"linhas={derivado.linhas | {'SNAPSHOT_CHECK': snapshot.linhas}}, linhas inseridas={inseridas}, bytes "
            f"lidos={lidos} (o QUERY_HISTORY não dá linhas lidas), consultas={consultas}, execução={milissegundos} ms"
        )
        registrar(
            f"créditos: serviços de nuvem={nuvem}; warehouse={faturados * CREDITOS_POR_HORA_DO_XS / 3600:.3f} "
            "(estimativa pelo tempo do dbt no XS, sem a suspensão automática)"
        )
        assert consultas > 0

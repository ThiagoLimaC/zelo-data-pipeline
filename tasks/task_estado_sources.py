"""Tarefa do estado das sources: grava a linha do mês de --data de cada source integrada, sem decidir regra.

Sai com 1 se alguma ficou `atrasada`, depois de gravar todas, ou se falhou. Roda com o usuário de qualidade, o dono
das tabelas externas, e as variáveis de ambiente de task_qualidade.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from task_qualidade import conectar, ler_data

from zelo_pipeline.adapters.contador_snowflake import ContadorSnowflake
from zelo_pipeline.adapters.controle_snowflake import ControleSnowflake
from zelo_pipeline.domain import contrato
from zelo_pipeline.domain.controle import avaliar_estado, dia_esperado, dias_ate
from zelo_pipeline.domain.qualidade import regras_do_contrato
from zelo_pipeline.ports.contador_de_rejeitados import ContadorDeRejeitados
from zelo_pipeline.ports.controle import ControleDeSources, Estado, EstadoDaSource

log = logging.getLogger("task_estado_sources")


def _estado_da_source(
    data_processamento: date, odcs: dict[str, Any], contador: ContadorDeRejeitados, controle: ControleDeSources
) -> EstadoDaSource:
    fonte = contrato.source(odcs)
    esperado = dia_esperado(data_processamento, controle.data_esperada(fonte, data_processamento.replace(day=1)))
    regras = regras_do_contrato(odcs)
    por_tabela = {t["name"]: [r for r in regras if r.tabela == t["name"]] for t in odcs["schema"]}
    for tabela in por_tabela:
        contador.atualizar(tabela)
    lotes = {tabela: contador.lote(tabela, esperado) for tabela in por_tabela}
    medicoes = {dia: {t: contador.medicao(t, dia) for t in por_tabela} for dia in dias_ate(esperado)}
    obrigatorias = contrato.tabelas_sem_lote_vazio(odcs)
    return avaliar_estado(fonte, esperado, por_tabela, obrigatorias, lotes, medicoes)


def executar(
    data_processamento: date,
    contratos: Sequence[tuple[dict[str, Any], ContadorDeRejeitados]],
    controle: ControleDeSources,
) -> list[EstadoDaSource]:
    """Grava o estado de cada contrato no mês da data e devolve as linhas gravadas."""
    estados = []
    for odcs, contador in contratos:
        estado = _estado_da_source(data_processamento, odcs, contador, controle)
        controle.gravar(estado)
        log.info(
            "estado source=%s data_esperada=%s estado=%s dias_faltantes=%d",
            estado.source,
            estado.data_esperada,
            estado.estado.value,
            estado.dias_faltantes,
        )
        estados.append(estado)
    return estados


def montar_bordas(
    ambiente: Mapping[str, str], contratos: Sequence[dict[str, Any]]
) -> tuple[list[tuple[dict[str, Any], ContadorDeRejeitados]], ControleDeSources, Any]:
    """Cria os contadores e o controle sobre uma só conexão, que volta para ser fechada no fim."""
    conexao = conectar(ambiente)
    banco = ambiente["SNOWFLAKE_DATABASE"]
    bordas = [(odcs, ContadorSnowflake(conexao, odcs, banco)) for odcs in contratos]
    return bordas, ControleSnowflake(conexao, banco), conexao


def main(argv: list[str] | None = None, ambiente: Mapping[str, str] | None = None) -> int:
    """Lê a data, grava o estado das sources integradas e devolve 1 se alguma ficou `atrasada` ou se falhou."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("--data", required=True, type=ler_data, help="data de processamento, AAAA-MM-DD")
    args = analisador.parse_args(argv)
    ambiente = os.environ if ambiente is None else ambiente

    try:
        contratos = contrato.contratos_integrados()
        # Sem contrato integrado nada seria conferido, e a execução passaria como se tudo tivesse chegado.
        if not contratos:
            raise ValueError("nenhum contrato integrado")
        bordas, controle, conexao = montar_bordas(ambiente, contratos)
        try:
            estados = executar(args.data, bordas, controle)
        finally:
            conexao.close()
    except Exception as erro:
        # A mensagem do erro pode trazer a conexão ou a consulta: só o tipo vai ao log.
        log.error("evento=estado_sources_falhou data=%s erro=%s", args.data, type(erro).__name__)
        return 1

    atrasadas = [e for e in estados if e.estado is Estado.ATRASADA]
    for estado in atrasadas:
        # No reprocesso de um dia antigo, o dia que falta é o esperado, e não o informado.
        log.error(
            "evento=source_atrasada source=%s data=%s data_esperada=%s", estado.source, args.data, estado.data_esperada
        )
    return 1 if atrasadas else 0


if __name__ == "__main__":
    sys.exit(main())

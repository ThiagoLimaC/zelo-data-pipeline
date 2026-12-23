"""Tarefa do limite de rejeitados: um fechamento por mês (--mes AAAA-MM), sobre as sources de --contratos.

Liga a porta `ContadorDeRejeitados` e o domínio (ADR 0019), não decide regra e não escreve dado. Falha, lote ou
medição ausente e limite estourado devolvem código diferente de zero.

Roda com o usuário de qualidade, o dono das tabelas externas, e usa as variáveis de ambiente de task_qualidade.
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import sys
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from task_qualidade import conectar

from zelo_pipeline.adapters.contador_snowflake import ContadorSnowflake
from zelo_pipeline.domain import contrato
from zelo_pipeline.domain.qualidade import (
    Contagem,
    FechamentoImpedido,
    Impedimento,
    LimiteExcedido,
    LoteAusente,
    Modo,
    Regra,
    ResultadoRegra,
    TipoDeCarga,
    aplicar_limite,
    lotes_do_fechamento,
    medicao_vale,
    regras_do_contrato,
    somar_contagens,
)
from zelo_pipeline.ports.contador_de_rejeitados import ContadorDeRejeitados

log = logging.getLogger("task_limite_fechamento")


def ler_mes(texto: str) -> date:
    """Converte AAAA-MM no primeiro dia do mês, ou levanta ValueError."""
    if not re.fullmatch(r"\d{4}-\d{2}", texto):
        raise ValueError("mês fora do formato AAAA-MM")
    return date.fromisoformat(f"{texto}-01")


def _contar_tabela(
    mes: date,
    odcs: dict[str, Any],
    tabela: str,
    regras: Sequence[Regra],
    contador: ContadorDeRejeitados,
) -> tuple[list[Contagem], list[Impedimento]]:
    """Conta os lotes que valem no fechamento de uma tabela e devolve também o que impede a contagem."""
    fonte = contrato.source(odcs)
    contador.atualizar(tabela)
    try:
        lotes = lotes_do_fechamento(TipoDeCarga.do_contrato(odcs), mes, contador.particoes(tabela, mes))
    except LoteAusente as erro:
        return [], [Impedimento(fonte, tabela, str(erro))]
    # Sem lote não há o que provar, então o mês vazio de uma carga em `delta` não fecha.
    if not lotes:
        return [], [Impedimento(fonte, tabela, f"nenhum lote no mês {mes:%Y-%m}")]

    contagens: list[Contagem] = []
    impedimentos: list[Impedimento] = []
    for lote in lotes:
        if not medicao_vale(regras, contador.medicao(tabela, lote), contador.lote(tabela, lote)):
            motivo = (
                f"lote {lote.isoformat()} sem medição de qualidade atual de todas as regras "
                "(rode a qualidade da data de novo)"
            )
            impedimentos.append(Impedimento(fonte, tabela, motivo))
            continue
        try:
            contagens += [
                Contagem(fonte, tabela, c.regra, c.rejeitados, c.total) for c in contador.contar(tabela, lote)
            ]
        except ValueError as erro:
            impedimentos.append(Impedimento(fonte, tabela, f"lote {lote.isoformat()}: {erro}"))
    return contagens, impedimentos


def executar(mes: date, contratos: Sequence[tuple[dict[str, Any], ContadorDeRejeitados]]) -> list[ResultadoRegra]:
    """Decide o limite do mês sobre todos os contratos e devolve o resultado de cada regra.

    Raises:
        FechamentoImpedido: falta lote ou medição; lista todos os casos e as regras já acima do limite.
        LimiteExcedido: nada impede a contagem e alguma regra passou do limite de erro; lista todas.
    """
    contagens: list[Contagem] = []
    regras: list[Regra] = []
    impedimentos: list[Impedimento] = []
    for odcs, contador in contratos:
        do_contrato = regras_do_contrato(odcs)
        regras += do_contrato
        for tabela in (t["name"] for t in odcs["schema"]):
            da_tabela = [r for r in do_contrato if r.tabela == tabela]
            contadas, faltas = _contar_tabela(mes, odcs, tabela, da_tabela, contador)
            contagens += contadas
            impedimentos += faltas
    resultados = aplicar_limite(somar_contagens(contagens), regras, Modo.FECHAMENTO_MENSAL, impedimentos)
    log.info("fechamento mes=%s regras=%d dentro do limite", f"{mes:%Y-%m}", len(resultados))
    return resultados


def montar_bordas(
    ambiente: Mapping[str, str], contratos: Sequence[dict[str, Any]]
) -> tuple[list[tuple[dict[str, Any], ContadorDeRejeitados]], Any]:
    """Cria um contador por contrato sobre uma só conexão, que volta para ser fechada no fim."""
    conexao = conectar(ambiente)
    banco = ambiente["SNOWFLAKE_DATABASE"]
    return [(odcs, ContadorSnowflake(conexao, odcs, banco)) for odcs in contratos], conexao


def main(argv: list[str] | None = None, ambiente: Mapping[str, str] | None = None) -> int:
    """Lê o mês e os contratos, confere o limite e devolve 0 se o mês pode fechar e 1 se não pode."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("--mes", required=True, type=ler_mes, help="mês do fechamento, AAAA-MM")
    analisador.add_argument(
        "--contratos",
        required=True,
        nargs="+",
        type=contrato.caminho_do_contrato,
        help="sources que entram no fechamento, por exemplo source1",
    )
    args = analisador.parse_args(argv)
    ambiente = os.environ if ambiente is None else ambiente

    try:
        # O mesmo contrato duas vezes contaria cada rejeitado em dobro.
        contratos = [contrato.carregar_contrato(c) for c in dict.fromkeys(args.contratos)]
        bordas, conexao = montar_bordas(ambiente, contratos)
        try:
            executar(args.mes, bordas)
        finally:
            conexao.close()
    except (FechamentoImpedido, LimiteExcedido, ValueError) as erro:
        # Estas mensagens só trazem nomes de variável, de contrato, de tabela e de regra, datas e contagens.
        log.error("fechamento abortado mes=%s: %s", f"{args.mes:%Y-%m}", erro)
        return 1
    except Exception as erro:
        # A mensagem do conector pode trazer a conexão ou a consulta: só o tipo do erro vai ao log.
        log.error("fechamento falhou: %s", type(erro).__name__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

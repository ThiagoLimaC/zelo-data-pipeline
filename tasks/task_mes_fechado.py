"""Tarefa do mês fechado da T5 (ADR 0011, ti-33): copia o mês em Parquet, confere e trava cada objeto.

Liga portas e adaptadores (ADR 0019). O papel só lê a quarentena por visão sem o HMAC. A ordem é: copiar cada nível com
`COPY INTO <location>`, conferir a contagem por arquivo contra a da tabela (se falha, apaga o unload
e aborta), só então travar cada objeto, conferir a retenção e gravar e travar o `metadados.json`.
A reexecução e a soma de hash são da T6. O mês é o de --data (guidelines, regra 1).

Variáveis de ambiente (o ECS injeta as duas das chaves pelo bloco `secrets`):
  SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_WAREHOUSE, SNOWFLAKE_ROLE, SNOWFLAKE_DATABASE,
  MES_FECHADO_CHAVE_PEM (PKCS#8 cifrada), MES_FECHADO_CHAVE_PASSPHRASE, BUCKET_MES_FECHADO,
  AWS_DEFAULT_REGION, COMMIT_DO_CODIGO e IMAGEM_DAS_TAREFAS.
Opcional: RETENCAO_DIAS, retenção por objeto em dias (ambiente de homologação). Ausente, vale o padrão de 5 anos.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import Any

from task_teste_snowflake import chave_privada_der, ler_data

from zelo_pipeline.adapters.cofre_s3 import CofreS3
from zelo_pipeline.adapters.mes_fechado_snowflake import OrigemSnowflake
from zelo_pipeline.domain import contrato, mes_fechado
from zelo_pipeline.ports.mes_fechado import CofreDoMesFechado, OrigemDoMesFechado

log = logging.getLogger("task_mes_fechado")

VARIAVEIS = (
    "SNOWFLAKE_ACCOUNT",
    "SNOWFLAKE_USER",
    "SNOWFLAKE_WAREHOUSE",
    "SNOWFLAKE_ROLE",
    "SNOWFLAKE_DATABASE",
    "MES_FECHADO_CHAVE_PEM",
    "MES_FECHADO_CHAVE_PASSPHRASE",
    "BUCKET_MES_FECHADO",
    "AWS_DEFAULT_REGION",
    "COMMIT_DO_CODIGO",
    "IMAGEM_DAS_TAREFAS",
)
COMMIT_DESCONHECIDO = "desconhecido"  # o ARG padrão do tasks/Dockerfile
CHAVE_DOS_METADADOS = f"metadados/mes={{mes}}/{mes_fechado.VERSAO}/metadados.json"


def _copiar_e_conferir(
    periodo: mes_fechado.Periodo, origem: OrigemDoMesFechado, cofre: CofreDoMesFechado
) -> tuple[dict[str, int], list[str]]:
    """Copia cada nível e confere a contagem. Em falha, apaga o que o unload gravou (ainda sem trava)."""
    prefixos = {nivel: mes_fechado.prefixo(nivel, periodo.mes) for nivel in origem.niveis()}
    contagens: dict[str, int] = {}
    chaves: list[str] = []
    try:
        for nivel, prefixo in prefixos.items():
            linhas_da_tabela = origem.contar(nivel, periodo)
            arquivos = origem.descarregar(nivel, prefixo, periodo)
            gravadas = cofre.listar(prefixo)
            if len(gravadas) != len(arquivos):
                raise mes_fechado.ContagemDivergente(
                    f"nível {nivel}: {len(arquivos)} arquivos no unload, {len(gravadas)} no bucket"
                )
            contagens[nivel] = mes_fechado.conferir_contagem(nivel, arquivos, linhas_da_tabela)
            chaves.extend(gravadas)
    except Exception:
        for prefixo in prefixos.values():
            cofre.apagar_prefixo(prefixo)
        raise
    return contagens, chaves


def _exigir_versao_livre(cofre: CofreDoMesFechado, mes: str, chave_metadados: str, prefixos: list[str]) -> None:
    """Recusa o mês cuja versão 1 já existe, publicada (com metadados) ou parcial (só os níveis)."""
    if cofre.existe(chave_metadados):
        raise mes_fechado.VersaoJaExiste(f"o mês {mes} já tem a versão {mes_fechado.VERSAO} publicada")
    if any(cofre.existe(p) for p in prefixos):
        raise mes_fechado.VersaoJaExiste(
            f"o mês {mes} tem a versão {mes_fechado.VERSAO} parcial, sem metadados: uma falha interrompeu a trava. "
            "A limpeza exige o contorno do modo governança, que o pipeline não tem (procedimento no diário da issue)"
        )


def _travar_e_conferir(cofre: CofreDoMesFechado, chaves: list[str], ate: datetime) -> None:
    """Trava cada objeto e só depois confere a retenção de todos, para uma falha não deixar objeto sem conferência."""
    for chave in chaves:
        cofre.travar(chave, ate)
    for chave in chaves:
        mes_fechado.conferir_retencao(chave, cofre.retencao(chave), ate)


def executar(
    data_processamento: date,
    origem: OrigemDoMesFechado,
    cofre: CofreDoMesFechado,
    agora: datetime,
    commit: str,
    imagem: str,
    retencao_dias: int | None = None,
) -> dict[str, int]:
    """Copia, confere e trava o mês de `data_processamento`; devolve as linhas por nível.

    Raises:
        MesNaoTerminado: a data não é o último dia de um mês já terminado.
        VersaoJaExiste: o prefixo da versão 1 já tem objetos.
        ContagemDivergente: a cópia não bate com a tabela (o unload é apagado).
        RetencaoNaoConferida: um objeto ficou sem a retenção pedida.
    """
    if commit == COMMIT_DESCONHECIDO:
        raise ValueError("a imagem não traz o hash do commit: reenvie-a por ops/push-imagens.sh")
    mes_fechado.exigir_mes_terminado(data_processamento, agora.date())
    periodo = mes_fechado.periodo_do_mes(data_processamento)
    chave_metadados = CHAVE_DOS_METADADOS.format(mes=periodo.mes)
    prefixos = [mes_fechado.prefixo(n, periodo.mes) for n in origem.niveis()]
    _exigir_versao_livre(cofre, periodo.mes, chave_metadados, prefixos)

    dias = origem.dias_cobertos(periodo)
    if dias < mes_fechado.dias_do_mes(periodo):
        log.warning(
            "mes incompleto mes=%s dias_cobertos=%d dias_do_mes=%d", periodo.mes, dias, mes_fechado.dias_do_mes(periodo)
        )
    contagens, chaves = _copiar_e_conferir(periodo, origem, cofre)

    ate = mes_fechado.retencao_ate(agora, dias=retencao_dias)
    _travar_e_conferir(cofre, chaves, ate)

    # Já nasce travado: um `metadados.json` solto faria a reexecução dizer "publicada" sem retenção.
    cofre.gravar(chave_metadados, mes_fechado.metadados(periodo, contagens, commit, imagem, agora, ate, dias), ate)
    mes_fechado.conferir_retencao(chave_metadados, cofre.retencao(chave_metadados), ate)
    log.info(
        "mes fechado mes=%s versao=%s objetos=%d linhas=%s", periodo.mes, mes_fechado.VERSAO, len(chaves) + 1, contagens
    )
    return contagens


def ler_retencao_dias(ambiente: Mapping[str, str]) -> int | None:
    """Lê `RETENCAO_DIAS` do ambiente; ausente ou vazia devolve nulo (valem os 5 anos).

    Raises:
        ValueError: se o valor não é um inteiro positivo. A mensagem não traz o valor.
    """
    bruto = ambiente.get("RETENCAO_DIAS", "").strip()
    if not bruto:
        return None
    if not bruto.isdecimal() or int(bruto) <= 0:
        raise ValueError("RETENCAO_DIAS deve ser um inteiro positivo")
    return int(bruto)


def montar_bordas(
    ambiente: Mapping[str, str], odcs: dict[str, Any]
) -> tuple[OrigemDoMesFechado, CofreDoMesFechado, Any]:
    """Cria a origem do Snowflake e o cofre do S3 e devolve também a conexão, para fechar no fim.

    Só os nomes das variáveis ausentes vão na mensagem, nunca os valores.
    """
    if faltando := [nome for nome in VARIAVEIS if not ambiente.get(nome)]:
        raise ValueError(f"Variáveis ausentes: {', '.join(faltando)}")

    import boto3
    import snowflake.connector
    from botocore.config import Config

    conexao = snowflake.connector.connect(
        account=ambiente["SNOWFLAKE_ACCOUNT"],
        user=ambiente["SNOWFLAKE_USER"],
        warehouse=ambiente["SNOWFLAKE_WAREHOUSE"],
        role=ambiente["SNOWFLAKE_ROLE"],
        database=ambiente["SNOWFLAKE_DATABASE"],
        private_key=chave_privada_der(ambiente["MES_FECHADO_CHAVE_PEM"], ambiente["MES_FECHADO_CHAVE_PASSPHRASE"]),
    )
    origem = OrigemSnowflake(conexao, odcs, ambiente["SNOWFLAKE_DATABASE"])
    # Uma tentativa só no botocore: a repetição é do `CofreS3` (regra 13), para não somar duas camadas.
    cliente = boto3.client("s3", config=Config(retries={"mode": "standard", "max_attempts": 1}))
    return origem, CofreS3(cliente, ambiente["BUCKET_MES_FECHADO"]), conexao


def main(argv: list[str] | None = None) -> int:
    """Lê a data, monta as bordas a partir do ambiente e executa a tarefa."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("--data", required=True, type=ler_data, help="data de processamento, AAAA-MM-DD")
    args = analisador.parse_args(argv)

    odcs = contrato.carregar_contrato(contrato.CAMINHO_PADRAO)
    origem, cofre, conexao = montar_bordas(os.environ, odcs)
    try:
        executar(
            args.data,
            origem,
            cofre,
            datetime.now(UTC),
            os.environ["COMMIT_DO_CODIGO"],
            os.environ["IMAGEM_DAS_TAREFAS"],
            ler_retencao_dias(os.environ),
        )
    finally:
        conexao.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

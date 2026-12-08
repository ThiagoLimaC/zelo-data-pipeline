"""Tarefa do mês fechado (ADR 0011, ti-33) em três fases: copiar, comparar e descartar.

Liga portas e adaptadores (ADR 0019). O papel só lê a quarentena por visão sem o HMAC. A ordem do fechamento, que a
DAG impõe, é: eliminar o HMAC, `copiar`, reexecutar o mês na tabela viva, eliminar o HMAC de novo e `comparar`.
- `copiar` (versão livre): mede cada nível, copia com `COPY INTO <location>`, confere a contagem por arquivo (se
  falha, apaga o unload) e imprime, como última linha do stdout, o JSON que o Airflow guarda em XCom. Não trava.
- `comparar`: mede de novo e compara com a cópia. Se diverge, apaga o unload e aborta; se bate, trava cada objeto,
  confere a retenção e grava e trava o `metadados.json` com as somas de hash.
- `descartar`: apaga a cópia que nunca foi travada; recusa se há `metadados.json` ou objeto com retenção.
O mês é o de --data (guidelines, regra 1).

Variáveis de ambiente (o ECS injeta as duas das chaves pelo bloco `secrets`):
  SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_WAREHOUSE, SNOWFLAKE_ROLE, SNOWFLAKE_DATABASE,
  MES_FECHADO_CHAVE_PEM (PKCS#8 cifrada), MES_FECHADO_CHAVE_PASSPHRASE, BUCKET_MES_FECHADO,
  AWS_DEFAULT_REGION, COMMIT_DO_CODIGO e IMAGEM_DAS_TAREFAS.
Opcional: RETENCAO_DIAS, retenção por objeto em dias (ambiente de homologação). Ausente, vale o padrão de 5 anos.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from cryptography.hazmat.primitives import serialization

from zelo_pipeline.adapters.cofre_s3 import CofreS3
from zelo_pipeline.adapters.mes_fechado_snowflake import OrigemSnowflake
from zelo_pipeline.domain import contrato, mes_fechado
from zelo_pipeline.ports.mes_fechado import CofreDoMesFechado, OrigemDoMesFechado, Periodo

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
FASES = ("copiar", "comparar", "descartar")


def ler_data(texto: str) -> date:
    """Converte AAAA-MM-DD na data de processamento, ou levanta ValueError."""
    return date.fromisoformat(texto)


def chave_privada_der(pem: str, passphrase: str) -> bytes:
    """Decifra a chave PKCS#8 e a devolve em DER, o formato que o conector pede."""
    chave = serialization.load_pem_private_key(pem.encode(), password=passphrase.encode())
    return chave.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )


class DescarteRecusado(Exception):
    """A cópia está publicada ou travada: descartar apagaria o que a retenção protege."""


@dataclass(frozen=True)
class Copia:
    """O que a fase `copiar` entrega à `comparar`: a assinatura de cada nível e os dias a reexecutar."""

    niveis: dict[str, mes_fechado.Assinatura]
    dias: list[date]


def copia_em_json(copia: Copia) -> str:
    """Escreve a cópia como uma linha de JSON; a soma vai em texto decimal (`soma_em_texto`). Só números e datas."""
    return json.dumps(
        {
            "niveis": {
                nivel: {"linhas": a.linhas, "soma_de_hash": mes_fechado.soma_em_texto(a.soma_de_hash)}
                for nivel, a in copia.niveis.items()
            },
            "dias": [d.isoformat() for d in copia.dias],
        },
        sort_keys=True,
    )


def copia_do_json(texto: str) -> Copia:
    """Lê a linha que `copia_em_json` escreveu.

    Raises:
        ValueError: se o texto não tem o formato esperado. A mensagem não traz o conteúdo.
    """
    try:
        bruto = json.loads(texto)
        niveis = {
            nivel: mes_fechado.Assinatura(int(v["linhas"]), mes_fechado.soma_do_texto(v["soma_de_hash"]))
            for nivel, v in bruto["niveis"].items()
        }
        dias = [date.fromisoformat(d) for d in bruto["dias"]]
    except (ValueError, KeyError, TypeError, AttributeError) as erro:
        raise ValueError("a saída da fase copiar está fora do formato") from erro
    return Copia(niveis, dias)


def _prefixos(origem: OrigemDoMesFechado, periodo: Periodo) -> dict[str, str]:
    return {nivel: mes_fechado.prefixo(nivel, periodo.mes) for nivel in origem.niveis()}


def _apagar_copia(cofre: CofreDoMesFechado, prefixos: dict[str, str]) -> None:
    for prefixo in prefixos.values():
        cofre.apagar_prefixo(prefixo)


def _copiar_e_conferir(
    periodo: Periodo, origem: OrigemDoMesFechado, cofre: CofreDoMesFechado
) -> dict[str, mes_fechado.Assinatura]:
    """Mede e copia cada nível e confere a contagem. Em falha, apaga o que o unload gravou (ainda sem trava)."""
    prefixos = _prefixos(origem, periodo)
    niveis: dict[str, mes_fechado.Assinatura] = {}
    try:
        for nivel, prefixo in prefixos.items():
            linhas_da_tabela = origem.contar(nivel, periodo)
            soma = origem.soma_de_hash(nivel, periodo)  # antes do unload, sobre a relação que ele lê
            arquivos = origem.descarregar(nivel, prefixo, periodo)
            gravadas = cofre.listar(prefixo)
            if len(gravadas) != len(arquivos):
                raise mes_fechado.ContagemDivergente(
                    f"nível {nivel}: {len(arquivos)} arquivos no unload, {len(gravadas)} no bucket"
                )
            linhas = mes_fechado.conferir_contagem(nivel, arquivos, linhas_da_tabela)
            niveis[nivel] = mes_fechado.Assinatura(linhas, soma)
    except Exception:
        _apagar_copia(cofre, prefixos)
        raise
    return niveis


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


def _exigir_mes_e_commit(data_processamento: date, agora: datetime, commit: str) -> Periodo:
    if commit == COMMIT_DESCONHECIDO:
        raise ValueError("a imagem não traz o hash do commit: publique-a de novo pelo workflow deploy-homolog.yml")
    mes_fechado.exigir_mes_terminado(data_processamento, agora.date())
    return mes_fechado.periodo_do_mes(data_processamento)


def copiar(
    data_processamento: date, origem: OrigemDoMesFechado, cofre: CofreDoMesFechado, agora: datetime, commit: str
) -> Copia:
    """Copia e confere o mês de `data_processamento`, sem travar; devolve a assinatura por nível e os dias do mês.

    Raises:
        MesNaoTerminado: a data não é o último dia de um mês já terminado.
        VersaoJaExiste: o prefixo da versão 1 já tem objetos.
        ContagemDivergente: a cópia não bate com a tabela (o unload é apagado).
    """
    periodo = _exigir_mes_e_commit(data_processamento, agora, commit)
    chave_metadados = CHAVE_DOS_METADADOS.format(mes=periodo.mes)
    _exigir_versao_livre(cofre, periodo.mes, chave_metadados, list(_prefixos(origem, periodo).values()))

    dias_cobertos = origem.dias_cobertos(periodo)
    if dias_cobertos < mes_fechado.dias_do_mes(periodo):
        log.warning(
            "mes incompleto mes=%s dias_cobertos=%d dias_do_mes=%d",
            periodo.mes,
            dias_cobertos,
            mes_fechado.dias_do_mes(periodo),
        )
    dias = origem.dias_com_particao(periodo)
    niveis = _copiar_e_conferir(periodo, origem, cofre)
    log.info(
        "mes copiado mes=%s niveis=%d linhas=%s dias=%d",
        periodo.mes,
        len(niveis),
        {n: a.linhas for n, a in niveis.items()},
        len(dias),
    )
    return Copia(niveis, dias)


def _medir_de_novo(periodo: Periodo, antes: dict[str, mes_fechado.Assinatura], origem: OrigemDoMesFechado) -> None:
    """Mede cada nível depois da reexecução e confere com a cópia; ao divergir, loga as duas assinaturas e aborta.

    Para no primeiro nível que diverge: os seguintes não são medidos.
    """
    if set(antes) != set(origem.niveis()):
        raise ValueError("os níveis da cópia não são os da origem")
    for nivel, assinatura in antes.items():
        depois = mes_fechado.Assinatura(origem.contar(nivel, periodo), origem.soma_de_hash(nivel, periodo))
        try:
            mes_fechado.conferir_reproducao(nivel, assinatura, depois)
        except mes_fechado.ReproducaoDivergente:
            # A viva já tem o resultado novo e a cópia é apagada: sem este registro, as duas assinaturas se perdem.
            log.warning(
                "reproducao divergente mes=%s nivel=%s copia_linhas=%d copia_soma=%d "
                "reexecucao_linhas=%d reexecucao_soma=%d",
                periodo.mes,
                nivel,
                assinatura.linhas,
                assinatura.soma_de_hash,
                depois.linhas,
                depois.soma_de_hash,
            )
            raise


def comparar(
    data_processamento: date,
    antes: dict[str, mes_fechado.Assinatura],
    origem: OrigemDoMesFechado,
    cofre: CofreDoMesFechado,
    agora: datetime,
    commit: str,
    imagem: str,
    retencao_dias: int | None = None,
) -> dict[str, int]:
    """Compara a reexecução com a cópia; se bate, trava a cópia e grava os metadados. Devolve as linhas por nível.

    Falha na comparação apaga a cópia (ainda sem trava) e aborta. Depois que a trava começa nada é apagado.

    Raises:
        MesNaoTerminado: a data não é o último dia de um mês já terminado.
        VersaoJaExiste: o `metadados.json` já existe.
        ReproducaoDivergente: a reexecução não reproduz a cópia.
        RetencaoNaoConferida: um objeto ficou sem a retenção pedida.
    """
    periodo = _exigir_mes_e_commit(data_processamento, agora, commit)
    chave_metadados = CHAVE_DOS_METADADOS.format(mes=periodo.mes)
    if cofre.existe(chave_metadados):
        raise mes_fechado.VersaoJaExiste(f"o mês {periodo.mes} já tem a versão {mes_fechado.VERSAO} publicada")
    prefixos = _prefixos(origem, periodo)
    try:
        _medir_de_novo(periodo, antes, origem)
        chaves = []
        for nivel, prefixo in prefixos.items():
            gravadas = cofre.listar(prefixo)
            if antes[nivel].linhas and not gravadas:
                raise mes_fechado.ContagemDivergente(f"nível {nivel}: a cópia não está mais no bucket")
            chaves.extend(gravadas)
    except Exception:
        _apagar_copia(cofre, prefixos)
        raise

    ate = mes_fechado.retencao_ate(agora, dias=retencao_dias)
    _travar_e_conferir(cofre, chaves, ate)

    linhas = {nivel: a.linhas for nivel, a in antes.items()}
    somas = {nivel: mes_fechado.soma_em_texto(a.soma_de_hash) for nivel, a in antes.items()}
    dados = mes_fechado.metadados(
        periodo, linhas, commit, imagem, agora, ate, origem.dias_cobertos(periodo), somas_de_hash=somas
    )
    # Já nasce travado: um `metadados.json` solto faria a reexecução dizer "publicada" sem retenção.
    cofre.gravar(chave_metadados, dados, ate)
    mes_fechado.conferir_retencao(chave_metadados, cofre.retencao(chave_metadados), ate)
    log.info(
        "mes fechado mes=%s versao=%s objetos=%d linhas=%s", periodo.mes, mes_fechado.VERSAO, len(chaves) + 1, linhas
    )
    return linhas


def descartar(data_processamento: date, origem: OrigemDoMesFechado, cofre: CofreDoMesFechado) -> None:
    """Apaga a cópia do mês que nunca foi travada; recusa se há `metadados.json` ou objeto com retenção.

    Raises:
        DescarteRecusado: o mês está publicado ou algum objeto está travado. Nada é apagado.
    """
    periodo = mes_fechado.periodo_do_mes(data_processamento)
    if cofre.existe(CHAVE_DOS_METADADOS.format(mes=periodo.mes)):
        raise DescarteRecusado(f"o mês {periodo.mes} já tem a versão {mes_fechado.VERSAO} publicada")
    prefixos = _prefixos(origem, periodo)
    for prefixo in prefixos.values():
        if travados := [c for c in cofre.listar(prefixo) if cofre.retencao(c) is not None]:
            raise DescarteRecusado(f"o mês {periodo.mes} tem {len(travados)} objeto(s) com retenção em {prefixo}")
    _apagar_copia(cofre, prefixos)
    log.info("copia descartada mes=%s", periodo.mes)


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
    # Uma tentativa total no botocore: a repetição é do `CofreS3` (regra 13), para não somar duas camadas.
    cliente = boto3.client("s3", config=Config(retries={"mode": "standard", "total_max_attempts": 1}))
    return origem, CofreS3(cliente, ambiente["BUCKET_MES_FECHADO"]), conexao


def main(argv: list[str] | None = None) -> int:
    """Lê a fase e a data, monta as bordas a partir do ambiente e executa a fase."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("--fase", required=True, choices=FASES)
    analisador.add_argument("--data", required=True, type=ler_data, help="data de processamento, AAAA-MM-DD")
    analisador.add_argument("--copia", help="saída da fase copiar (JSON); obrigatória na fase comparar")
    args = analisador.parse_args(argv)
    if args.fase == "comparar" and not args.copia:
        analisador.error("a fase comparar exige --copia")

    odcs = contrato.carregar_contrato(contrato.CAMINHO_PADRAO)
    origem, cofre, conexao = montar_bordas(os.environ, odcs)
    agora, commit = datetime.now(UTC), os.environ["COMMIT_DO_CODIGO"]
    saida = None
    try:
        if args.fase == "copiar":
            saida = copia_em_json(copiar(args.data, origem, cofre, agora, commit))
        elif args.fase == "comparar":
            comparar(
                args.data,
                copia_do_json(args.copia).niveis,
                origem,
                cofre,
                agora,
                commit,
                os.environ["IMAGEM_DAS_TAREFAS"],
                ler_retencao_dias(os.environ),
            )
        else:
            descartar(args.data, origem, cofre)
    finally:
        conexao.close()
    if saida is not None:
        # Última linha do stdout, depois de fechar a conexão (que loga): o Airflow a lê do log do ECS e guarda em XCom.
        print(saida, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

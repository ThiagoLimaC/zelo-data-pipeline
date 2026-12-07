"""Reexecução do mês fechado na homologação: a diferença zero depois do fechamento e a falha que não trava nada.

Só leem, depois do fechamento por `ops/fechar-mes-sintetico.sh`: o mês que fechou (`ZELO_MES`) tem de reproduzir o
`metadados.json`, e o mês da falha (`ZELO_MES_FALHA`) não pode ter `metadados.json` nem objeto na cópia.
"""

from __future__ import annotations

import json
import os
from datetime import date
from typing import Any

import pytest
from task_mes_fechado import CHAVE_DOS_METADADOS

from zelo_pipeline.adapters.cofre_s3 import CofreS3
from zelo_pipeline.adapters.mes_fechado_snowflake import OrigemSnowflake
from zelo_pipeline.domain import contrato, mes_fechado
from zelo_pipeline.ports.mes_fechado import Periodo


def _periodo(variavel: str, padrao: str) -> Periodo:
    ano, mes = os.environ.get(variavel, padrao).split("-")
    return mes_fechado.periodo_do_mes(date(int(ano), int(mes), 1))


def _cofre() -> tuple[CofreS3, Any]:
    import boto3

    for nome in ("BUCKET_MES_FECHADO", "AWS_DEFAULT_REGION"):
        if not os.environ.get(nome):
            pytest.fail(f"Variável ausente: {nome}")
    cliente = boto3.client("s3")
    return CofreS3(cliente, os.environ["BUCKET_MES_FECHADO"]), cliente


def _origem(abrir_sessao: Any) -> OrigemSnowflake:
    papel = os.environ.get("ZELO_PAPEL_MES_FECHADO")
    if not papel:
        pytest.fail("Variável ausente: ZELO_PAPEL_MES_FECHADO")
    odcs = contrato.carregar_contrato(contrato.CAMINHO_PADRAO)
    return OrigemSnowflake(abrir_sessao(papel), odcs, os.environ["SNOWFLAKE_DATABASE"])


class ReexecucaoRealTest:
    def test_a_viva_de_agora_reproduz_a_contagem_e_a_soma_gravadas_no_fechamento(self, abrir_sessao, registrar):
        periodo = _periodo("ZELO_MES", "2026-11")
        cofre, cliente = _cofre()
        chave = CHAVE_DOS_METADADOS.format(mes=periodo.mes)
        corpo = cliente.get_object(Bucket=os.environ["BUCKET_MES_FECHADO"], Key=chave)["Body"].read()
        metadados = json.loads(corpo)
        origem = _origem(abrir_sessao)

        assert metadados["retencao_conferida"] is True
        assert set(metadados["somas_de_hash"]) == set(origem.niveis()) == set(metadados["linhas_por_nivel"])
        resumo = {}
        for nivel in origem.niveis():
            gravada = mes_fechado.Assinatura(
                metadados["linhas_por_nivel"][nivel], mes_fechado.soma_do_texto(metadados["somas_de_hash"][nivel])
            )
            agora = mes_fechado.Assinatura(origem.contar(nivel, periodo), origem.soma_de_hash(nivel, periodo))
            mes_fechado.conferir_reproducao(nivel, gravada, agora)  # levanta se houver diferença
            assert all(cofre.retencao(c) is not None for c in cofre.listar(mes_fechado.prefixo(nivel, periodo.mes)))
            resumo[nivel] = (agora.linhas, agora.soma_de_hash)
        registrar(
            f"mês {periodo.mes} versão {metadados['versao']}: diferença zero em {len(resumo)} níveis "
            f"(linhas, soma de hash)={resumo}; dias cobertos={metadados['dias_cobertos']} de {metadados['dias_do_mes']}"
        )

    def test_b_a_falha_de_reproducao_nao_deixa_metadados_nem_objeto_na_copia(self, abrir_sessao, registrar):
        periodo = _periodo("ZELO_MES_FALHA", "2026-09")
        cofre, _ = _cofre()
        niveis = _origem(abrir_sessao).niveis()
        assert not cofre.existe(CHAVE_DOS_METADADOS.format(mes=periodo.mes)), "o mês fechou: o caso de falha não valeu"
        restos = {n: cofre.listar(mes_fechado.prefixo(n, periodo.mes)) for n in niveis}
        travados = [c for chaves in restos.values() for c in chaves if cofre.retencao(c) is not None]
        registrar(
            f"mês {periodo.mes}: sem metadados.json; objetos restantes na cópia por nível="
            f"{ {n: len(c) for n, c in restos.items()} }; objetos travados={len(travados)}"
        )
        assert travados == []
        assert all(chaves == [] for chaves in restos.values()), "a cópia não foi descartada"

"""Testes do adaptador S3 do mapa: cliente falso em memória, sem rede nem credencial."""

import io
import itertools
import logging

import polars as pl
import pytest
from botocore.exceptions import ClientError

from log_sem_dado_pessoal import achar_dado_pessoal
from zelo_pipeline.adapters.mapa_s3 import MapaS3
from zelo_pipeline.ports.mapa_de_identificadores import MapaDeIdentificadores

CPF_A = "52998224725"
CPF_B = "11144477735"
CPF_CANARIO = "CANARIO_PESSOAL_DOCUMENTO"


class ClienteFalso:
    """Imita só o que o adaptador usa do cliente S3: um objeto por (bucket, chave)."""

    def __init__(self, erro: str | None = None, interferir=None):
        self.objetos: dict[tuple[str, str], bytes] = {}
        self.etags: dict[tuple[str, str], str] = {}
        self.gravacoes = 0
        self._erro = erro
        self._interferir = interferir  # roda uma vez, entre a leitura e a primeira escrita

    def get_object(self, Bucket, Key):
        if self._erro:
            raise ClientError({"Error": {"Code": self._erro, "Message": "negado"}}, "GetObject")
        if (Bucket, Key) not in self.objetos:
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "sem chave"}}, "GetObject")
        return {"Body": io.BytesIO(self.objetos[(Bucket, Key)]), "ETag": self.etags[(Bucket, Key)]}

    def put_object(self, Bucket, Key, Body, IfMatch=None, IfNoneMatch=None):
        if self._interferir:
            interferir, self._interferir = self._interferir, None
            interferir(self)
        atual = self.etags.get((Bucket, Key))
        if (IfNoneMatch == "*" and atual is not None) or (IfMatch is not None and IfMatch != atual):
            raise ClientError({"Error": {"Code": "PreconditionFailed", "Message": "condição"}}, "PutObject")
        self.gravacoes += 1
        self.objetos[(Bucket, Key)] = Body
        self.etags[(Bucket, Key)] = f"etag{self.gravacoes}"


def mapa_com(cliente, ids=None):
    gerar = iter(ids).__next__ if ids else None
    return MapaS3(cliente, "bucket-mapa", gerar_id=gerar)


class MapaS3Test:
    def test_e_um_adaptador_da_porta(self):
        assert isinstance(mapa_com(ClienteFalso()), MapaDeIdentificadores)

    def test_cria_o_mapa_na_primeira_chamada_e_grava_parquet(self):
        cliente = ClienteFalso()
        resolvido = mapa_com(cliente, ["a1", "b2"]).resolver([CPF_A, CPF_B])
        assert resolvido == {CPF_A: "a1", CPF_B: "b2"}
        gravado = pl.read_parquet(io.BytesIO(cliente.objetos[("bucket-mapa", "mapa.parquet")]))
        assert dict(zip(gravado["cpf"], gravado["id_substituto"])) == resolvido

    def test_reexecutar_devolve_o_mesmo_substituto_e_nao_regrava(self):
        cliente = ClienteFalso()
        primeira = mapa_com(cliente).resolver([CPF_A, CPF_B])
        outra_instancia = mapa_com(cliente).resolver([CPF_B, CPF_A, CPF_A])
        assert outra_instancia == primeira
        assert cliente.gravacoes == 1

    def test_cpf_novo_acrescenta_sem_trocar_os_antigos(self):
        cliente = ClienteFalso()
        antes = mapa_com(cliente).resolver([CPF_A])
        depois = mapa_com(cliente).resolver([CPF_A, CPF_B])
        assert depois[CPF_A] == antes[CPF_A]
        assert depois[CPF_B] != depois[CPF_A]

    def test_substituto_repetido_e_recusado_sem_o_cpf_na_mensagem(self):
        with pytest.raises(ValueError, match="repetido") as erro:
            mapa_com(ClienteFalso(), itertools.repeat("igual")).resolver([CPF_A, CPF_B])
        assert CPF_A not in str(erro.value) and CPF_B not in str(erro.value)

    def test_extracao_concorrente_nao_perde_entradas(self):
        def outra_extracao(cliente):
            mapa_com(cliente, ["x9"]).resolver([CPF_B])

        cliente = ClienteFalso(interferir=outra_extracao)
        resolvido = mapa_com(cliente, ["a1", "b2"]).resolver([CPF_A])
        final = mapa_com(cliente).resolver([CPF_A, CPF_B])
        assert final[CPF_B] == "x9" and final[CPF_A] == resolvido[CPF_A]

    def test_conflito_persistente_aborta(self):
        cliente = ClienteFalso()
        cliente.put_object = lambda **_: (_ for _ in ()).throw(
            ClientError({"Error": {"Code": "PreconditionFailed", "Message": "x"}}, "PutObject")
        )
        with pytest.raises(RuntimeError, match="conflito"):
            mapa_com(cliente).resolver([CPF_A])

    def test_erro_do_s3_que_nao_e_chave_ausente_sobe(self):
        with pytest.raises(ClientError):
            mapa_com(ClienteFalso(erro="AccessDenied")).resolver([CPF_A])

    def test_canario_nao_aparece_em_log_nem_em_excecao(self, caplog):
        cliente = ClienteFalso()
        with caplog.at_level(logging.DEBUG):
            mapa_com(cliente).resolver([CPF_A, CPF_CANARIO])
            with pytest.raises(ClientError) as erro:
                mapa_com(ClienteFalso(erro="AccessDenied")).resolver([CPF_A])
        texto = caplog.text + str(erro.value)
        assert CPF_A not in texto and CPF_CANARIO not in texto
        assert achar_dado_pessoal(caplog.text) == []

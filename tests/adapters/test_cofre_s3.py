"""Testes do cofre S3: cliente falso que guarda as chamadas, sem AWS nem credencial."""

import json
from datetime import UTC, datetime

import pytest
from botocore.exceptions import ClientError

from zelo_pipeline.adapters.cofre_s3 import CofreS3
from zelo_pipeline.domain.mes_fechado import Retencao

ATE = datetime(2031, 11, 24, tzinfo=UTC)


class PaginadorFalso:
    def __init__(self, paginas):
        self._paginas = paginas

    def paginate(self, **_):
        return iter(self._paginas)


class ClienteFalso:
    def __init__(self, paginas=None, retencao=None, erro=None, versoes=None):
        self._versoes = versoes or {}
        self.chamadas: list[tuple] = []
        self._paginas = paginas or []
        self._retencao = retencao
        self._erro = erro

    def list_object_versions(self, **kw):
        self.chamadas.append(("list_object_versions", kw))
        return self._versoes

    def get_paginator(self, nome):
        return PaginadorFalso(self._paginas)

    def delete_object(self, **kw):
        self.chamadas.append(("delete_object", kw))

    def put_object_retention(self, **kw):
        self.chamadas.append(("put_object_retention", kw))

    def get_object_retention(self, **kw):
        if self._erro:
            raise ClientError({"Error": {"Code": self._erro, "Message": "x"}}, "GetObjectRetention")
        return self._retencao

    def put_object(self, **kw):
        self.chamadas.append(("put_object", kw))


def test_listar_junta_as_paginas():
    cliente = ClienteFalso(paginas=[{"Contents": [{"Key": "a/1"}]}, {}, {"Contents": [{"Key": "a/2"}]}])
    assert CofreS3(cliente, "bucket").listar("a/") == ["a/1", "a/2"]


def test_existe_enxerga_a_marca_de_exclusao_que_esconde_o_objeto_travado():
    com_marca = ClienteFalso(versoes={"DeleteMarkers": [{"Key": "a/1", "VersionId": "m1"}]})
    assert CofreS3(com_marca, "bucket").existe("a/") is True
    assert CofreS3(ClienteFalso(versoes={"Versions": [{"Key": "a/1"}]}), "bucket").existe("a/") is True
    assert CofreS3(ClienteFalso(), "bucket").existe("a/") is False


def test_apagar_prefixo_apaga_versoes_e_marcas_pelo_id_da_versao():
    pagina = {
        "Versions": [{"Key": "a/1", "VersionId": "v1"}],
        "DeleteMarkers": [{"Key": "a/1", "VersionId": "m1"}],
    }
    cliente = ClienteFalso(paginas=[pagina])
    CofreS3(cliente, "bucket").apagar_prefixo("a/")
    assert [c[1]["VersionId"] for c in cliente.chamadas] == ["v1", "m1"]


def test_travar_usa_governanca_na_data_pedida():
    cliente = ClienteFalso()
    CofreS3(cliente, "bucket").travar("a/1", ATE)
    assert cliente.chamadas == [
        (
            "put_object_retention",
            {"Bucket": "bucket", "Key": "a/1", "Retention": {"Mode": "GOVERNANCE", "RetainUntilDate": ATE}},
        )
    ]


def test_retencao_devolve_modo_e_prazo():
    cliente = ClienteFalso(retencao={"Retention": {"Mode": "GOVERNANCE", "RetainUntilDate": ATE}})
    assert CofreS3(cliente, "bucket").retencao("a/1") == Retencao("GOVERNANCE", ATE)


def test_objeto_sem_retencao_devolve_nulo():
    assert CofreS3(ClienteFalso(erro="NoSuchObjectLockConfiguration"), "bucket").retencao("a/1") is None


def test_outro_erro_do_s3_sobe():
    with pytest.raises(ClientError):
        CofreS3(ClienteFalso(erro="AccessDenied"), "bucket").retencao("a/1")


def test_gravar_escreve_o_json():
    cliente = ClienteFalso()
    ate = datetime(2031, 11, 24, 12, 0, tzinfo=UTC)
    CofreS3(cliente, "bucket").gravar("a/metadados.json", {"versao": "v1"}, ate)
    _, kw = cliente.chamadas[0]
    assert json.loads(kw["Body"]) == {"versao": "v1"} and kw["ContentType"] == "application/json"
    assert (kw["ObjectLockMode"], kw["ObjectLockRetainUntilDate"]) == ("GOVERNANCE", ate)


class ClienteQueFalha(ClienteFalso):
    """Falha `falhas` vezes no `put_object_retention` com o código dado e depois funciona."""

    def __init__(self, falhas, codigo="SlowDown", status=503):
        super().__init__()
        self.falhas, self.codigo, self.status = falhas, codigo, status

    def put_object_retention(self, **kw):
        if self.falhas:
            self.falhas -= 1
            raise ClientError(
                {"Error": {"Code": self.codigo, "Message": "x"}, "ResponseMetadata": {"HTTPStatusCode": self.status}},
                "PutObjectRetention",
            )
        super().put_object_retention(**kw)


def test_travar_repete_em_erro_transitorio_com_espera_exponencial_e_jitter():
    esperas: list[float] = []
    cliente = ClienteQueFalha(falhas=3)
    CofreS3(cliente, "bucket", dormir=esperas.append, sorteio=lambda: 0.5).travar("a/1", ATE)
    assert [c[0] for c in cliente.chamadas] == ["put_object_retention"]
    assert esperas == [1.0, 2.0, 4.0]


def test_espera_respeita_o_teto():
    esperas: list[float] = []
    with pytest.raises(ClientError):
        CofreS3(ClienteQueFalha(falhas=99), "bucket", dormir=esperas.append, sorteio=lambda: 1.0).travar("a/1", ATE)
    assert len(esperas) == 4 and max(esperas) <= 30.0


def test_travar_nao_repete_erro_permanente():
    esperas: list[float] = []
    cliente = ClienteQueFalha(falhas=1, codigo="AccessDenied", status=403)
    with pytest.raises(ClientError):
        CofreS3(cliente, "bucket", dormir=esperas.append).travar("a/1", ATE)
    assert esperas == []

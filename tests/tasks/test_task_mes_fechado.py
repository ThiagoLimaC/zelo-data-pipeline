"""Testes da tarefa do mês fechado: origem e cofre em memória, sem Snowflake nem AWS."""

import logging
from datetime import UTC, date, datetime

import pytest
import task_mes_fechado
from log_sem_dado_pessoal import verificar_registros

from zelo_pipeline.domain import mes_fechado as mf
from zelo_pipeline.domain.mes_fechado import ArquivoDescarregado, Retencao
from zelo_pipeline.ports.mes_fechado import CofreDoMesFechado, OrigemDoMesFechado

DATA = date(2026, 1, 31)
AGORA = datetime(2026, 11, 24, 12, 0, 0, 345678, tzinfo=UTC)


class CofreFalso(CofreDoMesFechado):
    def __init__(self):
        self.objetos: dict[str, dict | None] = {}  # chave -> retenção
        self.metadados: dict[str, dict] = {}
        self.sem_retencao: set[str] = set()
        self.marcas: set[str] = set()  # prefixos só com marca de exclusão (objeto travado escondido)

    def existe(self, prefixo):
        return bool(self.listar(prefixo)) or prefixo in self.marcas

    def listar(self, prefixo):
        return [c for c in self.objetos if c.startswith(prefixo)]

    def apagar_prefixo(self, prefixo):
        for chave in self.listar(prefixo):
            if self.objetos[chave] is not None:
                raise PermissionError("objeto travado")
            del self.objetos[chave]

    def travar(self, chave, ate):
        self.objetos[chave] = None if chave in self.sem_retencao else Retencao("GOVERNANCE", ate)

    def retencao(self, chave):
        return self.objetos[chave]

    def gravar(self, chave, conteudo, ate):
        self.objetos[chave] = None if chave in self.sem_retencao else Retencao("GOVERNANCE", ate)
        self.metadados[chave] = conteudo


class OrigemFalsa(OrigemDoMesFechado):
    def __init__(self, cofre, contagens=None, linhas_no_unload=None, dias=31):
        self._dias = dias
        self._cofre = cofre
        self._contagens = contagens or {"mart_n0_contratos": 6, "quarentena_contratos": 0}
        self._unload = linhas_no_unload or {}
        self.comandos = []

    def niveis(self):
        return list(self._contagens)

    def dias_cobertos(self, periodo):
        return self._dias

    def contar(self, nivel, periodo):
        return self._contagens[nivel]

    def soma_de_hash(self, nivel, periodo):
        return 0

    def dias_com_particao(self, periodo):
        return []

    def descarregar(self, nivel, prefixo, periodo):
        self.comandos.append(("descarregar", nivel))
        linhas = self._unload.get(nivel, self._contagens[nivel])
        if not linhas:
            return []
        self._cofre.objetos[f"{prefixo}data_0.parquet"] = None
        return [ArquivoDescarregado("data_0.parquet", linhas)]


def rodar(origem, cofre):
    return task_mes_fechado.executar(DATA, origem, cofre, AGORA, "abc123", "tarefas:v1")


def test_copia_trava_cada_objeto_e_grava_os_metadados_travados():
    cofre = CofreFalso()
    contagens = rodar(OrigemFalsa(cofre), cofre)
    assert contagens == {"mart_n0_contratos": 6, "quarentena_contratos": 0}
    assert cofre.objetos["mart_n0_contratos/mes=2026-01/v1/data_0.parquet"].modo == "GOVERNANCE"
    chave = "metadados/mes=2026-01/v1/metadados.json"
    assert cofre.objetos[chave].ate == mf.retencao_ate(AGORA)
    assert cofre.metadados[chave]["linhas_por_nivel"] == contagens


def test_retencao_em_dias_vale_para_cada_objeto_e_para_os_metadados():
    cofre = CofreFalso()
    task_mes_fechado.executar(DATA, OrigemFalsa(cofre), cofre, AGORA, "abc123", "tarefas:v1", retencao_dias=7)
    ate = mf.retencao_ate(AGORA, dias=7)
    assert cofre.objetos["mart_n0_contratos/mes=2026-01/v1/data_0.parquet"].ate == ate
    chave = "metadados/mes=2026-01/v1/metadados.json"
    assert cofre.objetos[chave].ate == ate
    assert cofre.metadados[chave]["retencao_ate"] == ate.isoformat()


@pytest.mark.parametrize(
    "ambiente, esperado", [({}, None), ({"RETENCAO_DIAS": ""}, None), ({"RETENCAO_DIAS": " 7 "}, 7)]
)
def test_ler_retencao_dias(ambiente, esperado):
    assert task_mes_fechado.ler_retencao_dias(ambiente) == esperado


@pytest.mark.parametrize("valor", ["0", "-3", "sete", "1.5"])
def test_retencao_dias_invalida_aborta_sem_ecoar_o_valor(valor):
    with pytest.raises(ValueError) as erro:
        task_mes_fechado.ler_retencao_dias({"RETENCAO_DIAS": valor})
    assert valor not in str(erro.value)


def test_contagem_divergente_apaga_o_unload_e_aborta_sem_travar():
    cofre = CofreFalso()
    origem = OrigemFalsa(cofre, linhas_no_unload={"mart_n0_contratos": 5})
    with pytest.raises(mf.ContagemDivergente):
        rodar(origem, cofre)
    assert cofre.objetos == {}


def test_versao_escondida_por_marca_de_exclusao_tambem_aborta():
    cofre = CofreFalso()
    cofre.marcas.add("mart_n0_contratos/mes=2026-01/v1/")
    origem = OrigemFalsa(cofre)
    with pytest.raises(mf.VersaoJaExiste):
        rodar(origem, cofre)
    assert origem.comandos == []


def test_data_no_meio_do_mes_aborta_antes_de_tocar_no_snowflake_e_no_s3():
    cofre = CofreFalso()
    origem = OrigemFalsa(cofre)
    with pytest.raises(mf.MesNaoTerminado):
        task_mes_fechado.executar(date(2026, 1, 20), origem, cofre, AGORA, "abc123", "tarefas:v1")
    assert origem.comandos == [] and cofre.objetos == {}


def test_mes_que_ainda_nao_terminou_aborta():
    cofre = CofreFalso()
    with pytest.raises(mf.MesNaoTerminado):
        task_mes_fechado.executar(date(2026, 11, 30), OrigemFalsa(cofre), cofre, AGORA, "abc123", "tarefas:v1")


def test_mes_com_dias_faltando_fecha_mas_registra_os_dias_cobertos(caplog):
    cofre = CofreFalso()
    with caplog.at_level(logging.WARNING):
        rodar(OrigemFalsa(cofre, dias=1), cofre)
    meta = cofre.metadados["metadados/mes=2026-01/v1/metadados.json"]
    assert (meta["dias_cobertos"], meta["dias_do_mes"]) == (1, 31)
    assert "mes incompleto" in caplog.text


def test_divergencia_no_segundo_nivel_apaga_o_primeiro_e_nao_trava_nada():
    cofre = CofreFalso()
    origem = OrigemFalsa(cofre, linhas_no_unload={"quarentena_contratos": 1})
    with pytest.raises(mf.ContagemDivergente):
        rodar(origem, cofre)
    assert cofre.objetos == {}


def test_imagem_sem_o_hash_do_commit_aborta_antes_de_copiar():
    cofre = CofreFalso()
    origem = OrigemFalsa(cofre)
    with pytest.raises(ValueError, match="commit"):
        task_mes_fechado.executar(DATA, origem, cofre, AGORA, "desconhecido", "tarefas:v1")
    assert origem.comandos == []


def test_versao_parcial_sem_metadados_diz_que_e_parcial():
    cofre = CofreFalso()
    cofre.objetos["mart_n0_contratos/mes=2026-01/v1/data_0.parquet"] = None
    origem = OrigemFalsa(cofre)
    with pytest.raises(mf.VersaoJaExiste, match="parcial, sem metadados"):
        rodar(origem, cofre)
    assert origem.comandos == []


def test_versao_publicada_com_metadados_diz_que_e_publicada():
    cofre = CofreFalso()
    cofre.objetos["mart_n0_contratos/mes=2026-01/v1/data_0.parquet"] = None
    cofre.objetos["metadados/mes=2026-01/v1/metadados.json"] = None
    origem = OrigemFalsa(cofre)
    with pytest.raises(mf.VersaoJaExiste, match="publicada"):
        rodar(origem, cofre)
    assert origem.comandos == []


def test_retencao_nao_conferida_aborta_a_publicacao():
    cofre = CofreFalso()
    cofre.sem_retencao.add("mart_n0_contratos/mes=2026-01/v1/data_0.parquet")
    with pytest.raises(mf.RetencaoNaoConferida):
        rodar(OrigemFalsa(cofre), cofre)
    assert "metadados/mes=2026-01/v1/metadados.json" not in cofre.objetos


def test_arquivo_a_menos_no_bucket_aborta():
    cofre = CofreFalso()

    class OrigemSemArquivo(OrigemFalsa):
        def descarregar(self, nivel, prefixo, periodo):
            return [ArquivoDescarregado("data_0.parquet", self._contagens[nivel])]

    with pytest.raises(mf.ContagemDivergente, match="bucket"):
        rodar(OrigemSemArquivo(cofre), cofre)


def test_log_da_tarefa_nao_carrega_dado_pessoal(caplog):
    cofre = CofreFalso()
    with caplog.at_level(logging.INFO):
        rodar(OrigemFalsa(cofre), cofre)
    assert verificar_registros(caplog.records) == []


def test_variavel_ausente_aborta_so_com_o_nome():
    from zelo_pipeline.domain import contrato

    odcs = contrato.carregar_contrato(contrato.CAMINHO_PADRAO)
    with pytest.raises(ValueError) as erro:
        task_mes_fechado.montar_bordas({"SNOWFLAKE_ACCOUNT": "conta-secreta"}, odcs)
    assert "BUCKET_MES_FECHADO" in str(erro.value) and "conta-secreta" not in str(erro.value)

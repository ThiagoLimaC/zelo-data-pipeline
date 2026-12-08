"""Testes da tarefa do mês fechado: origem e cofre em memória, sem Snowflake nem AWS."""

import logging
from datetime import UTC, date, datetime

import pytest
import task_mes_fechado
from log_sem_dado_pessoal import verificar_registros

from zelo_pipeline.domain import mes_fechado as mf
from zelo_pipeline.ports.mes_fechado import ArquivoDescarregado, CofreDoMesFechado, OrigemDoMesFechado, Retencao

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
    def __init__(self, cofre, contagens=None, linhas_no_unload=None, dias=31, somas=None):
        self._dias = dias
        self._cofre = cofre
        self._contagens = contagens or {"mart_n0_contratos": 6, "quarentena_contratos": 0}
        self._unload = linhas_no_unload or {}
        self.somas = somas or {"mart_n0_contratos": 111, "quarentena_contratos": 0}
        self.comandos = []

    def niveis(self):
        return list(self._contagens)

    def dias_cobertos(self, periodo):
        return self._dias

    def contar(self, nivel, periodo):
        return self._contagens[nivel]

    def soma_de_hash(self, nivel, periodo):
        return self.somas[nivel]

    def dias_com_particao(self, periodo):
        return [date(2026, 1, 1), date(2026, 1, 15)]

    def descarregar(self, nivel, prefixo, periodo):
        self.comandos.append(("descarregar", nivel))
        linhas = self._unload.get(nivel, self._contagens[nivel])
        if not linhas:
            return []
        self._cofre.objetos[f"{prefixo}data_0.parquet"] = None
        return [ArquivoDescarregado("data_0.parquet", linhas)]


CHAVE_MART = "mart_n0_contratos/mes=2026-01/v1/data_0.parquet"
CHAVE_METADADOS = "metadados/mes=2026-01/v1/metadados.json"


def copiar(origem, cofre):
    return task_mes_fechado.copiar(DATA, origem, cofre, AGORA, "abc123")


def comparar(origem, cofre, copia, retencao_dias=None):
    return task_mes_fechado.comparar(
        DATA, copia.niveis, origem, cofre, AGORA, "abc123", "tarefas:v1", retencao_dias=retencao_dias
    )


def copiar_e_reexecutar(cofre, somas_depois=None, contagens_depois=None):
    """Copia com a origem original e devolve a origem 'reexecutada', com o que mudou depois."""
    copia = copiar(OrigemFalsa(cofre), cofre)
    depois = OrigemFalsa(cofre, contagens=contagens_depois, somas=somas_depois)
    return copia, depois


def test_copiar_nao_trava_nem_grava_metadados_e_devolve_a_assinatura_e_os_dias():
    cofre = CofreFalso()
    copia = copiar(OrigemFalsa(cofre), cofre)
    assert copia.niveis == {
        "mart_n0_contratos": mf.Assinatura(6, 111),
        "quarentena_contratos": mf.Assinatura(0, 0),
    }
    assert copia.dias == [date(2026, 1, 1), date(2026, 1, 15)]
    assert cofre.objetos == {CHAVE_MART: None}  # copiado, sem retenção e sem metadados


def test_soma_igual_trava_cada_objeto_e_grava_os_metadados_travados_com_as_somas():
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre)
    contagens = comparar(depois, cofre, copia)
    assert contagens == {"mart_n0_contratos": 6, "quarentena_contratos": 0}
    assert cofre.objetos[CHAVE_MART].modo == "GOVERNANCE"
    assert cofre.objetos[CHAVE_METADADOS].ate == mf.retencao_ate(AGORA)
    assert cofre.metadados[CHAVE_METADADOS]["linhas_por_nivel"] == contagens
    assert cofre.metadados[CHAVE_METADADOS]["somas_de_hash"] == {
        "mart_n0_contratos": "111",
        "quarentena_contratos": "0",
    }


def test_retencao_em_dias_vale_para_cada_objeto_e_para_os_metadados():
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre)
    comparar(depois, cofre, copia, retencao_dias=7)
    ate = mf.retencao_ate(AGORA, dias=7)
    assert cofre.objetos[CHAVE_MART].ate == ate
    assert cofre.objetos[CHAVE_METADADOS].ate == ate
    assert cofre.metadados[CHAVE_METADADOS]["retencao_ate"] == ate.isoformat()


def test_soma_diferente_aborta_apaga_a_copia_e_nao_trava_nada():
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre, somas_depois={"mart_n0_contratos": 112, "quarentena_contratos": 0})
    with pytest.raises(mf.ReproducaoDivergente, match="mart_n0_contratos"):
        comparar(depois, cofre, copia)
    assert cofre.objetos == {} and cofre.metadados == {}


def test_contagem_diferente_na_reexecucao_aborta_apaga_a_copia_e_nao_trava_nada():
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre, contagens_depois={"mart_n0_contratos": 7, "quarentena_contratos": 0})
    with pytest.raises(mf.ReproducaoDivergente):
        comparar(depois, cofre, copia)
    assert cofre.objetos == {} and cofre.metadados == {}


def test_divergencia_loga_a_assinatura_das_duas_pontas_antes_de_abortar(caplog):
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(
        cofre,
        contagens_depois={"mart_n0_contratos": 7, "quarentena_contratos": 0},
        somas_depois={"mart_n0_contratos": 222, "quarentena_contratos": 0},
    )
    with caplog.at_level(logging.WARNING), pytest.raises(mf.ReproducaoDivergente):
        comparar(depois, cofre, copia)
    avisos = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert [r.getMessage() for r in avisos] == [
        "reproducao divergente mes=2026-01 nivel=mart_n0_contratos copia_linhas=6 copia_soma=111 "
        "reexecucao_linhas=7 reexecucao_soma=222"
    ]
    assert verificar_registros(avisos) == []


def test_reproducao_igual_nao_loga_divergencia(caplog):
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre)
    with caplog.at_level(logging.WARNING):
        comparar(depois, cofre, copia)
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_divergencia_so_no_segundo_nivel_loga_so_esse_nivel(caplog):
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre, somas_depois={"mart_n0_contratos": 111, "quarentena_contratos": 5})
    with caplog.at_level(logging.WARNING), pytest.raises(mf.ReproducaoDivergente):
        comparar(depois, cofre, copia)
    assert [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING] == [
        "reproducao divergente mes=2026-01 nivel=quarentena_contratos copia_linhas=0 copia_soma=0 "
        "reexecucao_linhas=0 reexecucao_soma=5"
    ]


def test_comparar_so_com_a_reexecucao_do_segundo_nivel_diferente_tambem_apaga_tudo():
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre, somas_depois={"mart_n0_contratos": 111, "quarentena_contratos": 5})
    with pytest.raises(mf.ReproducaoDivergente, match="quarentena_contratos"):
        comparar(depois, cofre, copia)
    assert cofre.objetos == {}


def test_comparar_com_metadados_ja_gravados_recusa_sem_apagar_nem_medir():
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre)
    cofre.objetos[CHAVE_METADADOS] = Retencao("GOVERNANCE", AGORA)
    with pytest.raises(mf.VersaoJaExiste, match="publicada"):
        comparar(depois, cofre, copia)
    assert CHAVE_MART in cofre.objetos


def test_comparar_com_niveis_diferentes_dos_da_origem_aborta_e_apaga_a_copia():
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre)
    del copia.niveis["quarentena_contratos"]
    with pytest.raises(ValueError, match="níveis"):
        comparar(depois, cofre, copia)
    assert cofre.objetos == {}


def test_comparar_com_a_copia_ja_apagada_aborta_sem_gravar_metadados():
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre)
    task_mes_fechado.descartar(DATA, depois, cofre)
    with pytest.raises(mf.ContagemDivergente, match="não está mais no bucket"):
        comparar(depois, cofre, copia)
    assert cofre.metadados == {}


def test_retencao_nao_conferida_aborta_a_publicacao_sem_metadados():
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre)
    cofre.sem_retencao.add(CHAVE_MART)
    with pytest.raises(mf.RetencaoNaoConferida):
        comparar(depois, cofre, copia)
    assert CHAVE_METADADOS not in cofre.objetos


def test_descartar_apaga_a_copia_que_nunca_foi_travada():
    cofre = CofreFalso()
    copiar(OrigemFalsa(cofre), cofre)
    task_mes_fechado.descartar(DATA, OrigemFalsa(cofre), cofre)
    assert cofre.objetos == {}


def test_descartar_sem_copia_nao_faz_nada():
    cofre = CofreFalso()
    task_mes_fechado.descartar(DATA, OrigemFalsa(cofre), cofre)
    assert cofre.objetos == {}


def test_descartar_recusa_objeto_travado_e_nao_apaga_nada():
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre)
    cofre.objetos["quarentena_contratos/mes=2026-01/v1/data_0.parquet"] = None
    cofre.travar(CHAVE_MART, AGORA)
    with pytest.raises(task_mes_fechado.DescarteRecusado, match="retenção"):
        task_mes_fechado.descartar(DATA, depois, cofre)
    assert set(cofre.objetos) == {CHAVE_MART, "quarentena_contratos/mes=2026-01/v1/data_0.parquet"}


def test_descartar_recusa_mes_ja_publicado_e_nao_apaga_nada():
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre)
    comparar(depois, cofre, copia)
    antes = dict(cofre.objetos)
    with pytest.raises(task_mes_fechado.DescarteRecusado, match="publicada"):
        task_mes_fechado.descartar(DATA, depois, cofre)
    assert cofre.objetos == antes


def test_copia_ida_e_volta_em_json_com_soma_acima_de_64_bits_em_texto():
    copia = task_mes_fechado.Copia({"par": mf.Assinatura(3, 2**70 + 1)}, [date(2026, 1, 2)])
    texto = task_mes_fechado.copia_em_json(copia)
    assert '"1180591620717411303425"' in texto  # 2**70 + 1 calculado à mão: texto, não número
    assert "\n" not in texto
    assert task_mes_fechado.copia_do_json(texto) == copia


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "CANARIO_PESSOAL_NOME",
        "[]",
        '{"niveis": {"par": {"linhas": 1, "soma_de_hash": "-4"}}, "dias": []}',
        '{"niveis": {}}',
    ],
)
def test_copia_do_json_invalido_aborta_sem_ecoar_o_texto(texto):
    with pytest.raises(ValueError) as erro:
        task_mes_fechado.copia_do_json(texto)
    assert "CANARIO_PESSOAL_NOME" not in str(erro.value) and "-4" not in str(erro.value)


def test_copiar_com_contagem_divergente_apaga_o_unload_e_aborta_sem_travar():
    cofre = CofreFalso()
    origem = OrigemFalsa(cofre, linhas_no_unload={"mart_n0_contratos": 5})
    with pytest.raises(mf.ContagemDivergente):
        copiar(origem, cofre)
    assert cofre.objetos == {}


def test_copiar_versao_escondida_por_marca_de_exclusao_tambem_aborta():
    cofre = CofreFalso()
    cofre.marcas.add("mart_n0_contratos/mes=2026-01/v1/")
    origem = OrigemFalsa(cofre)
    with pytest.raises(mf.VersaoJaExiste):
        copiar(origem, cofre)
    assert origem.comandos == []


@pytest.mark.parametrize("fase", ["copiar", "comparar"])
def test_data_no_meio_do_mes_aborta_antes_de_tocar_no_snowflake_e_no_s3(fase):
    cofre = CofreFalso()
    origem = OrigemFalsa(cofre)
    meio = date(2026, 1, 20)
    with pytest.raises(mf.MesNaoTerminado):
        if fase == "copiar":
            task_mes_fechado.copiar(meio, origem, cofre, AGORA, "abc123")
        else:
            task_mes_fechado.comparar(meio, {}, origem, cofre, AGORA, "abc123", "tarefas:v1")
    assert origem.comandos == [] and cofre.objetos == {}


def test_mes_que_ainda_nao_terminou_aborta():
    cofre = CofreFalso()
    with pytest.raises(mf.MesNaoTerminado):
        task_mes_fechado.copiar(date(2026, 11, 30), OrigemFalsa(cofre), cofre, AGORA, "abc123")


def test_mes_com_dias_faltando_fecha_mas_registra_os_dias_cobertos(caplog):
    cofre = CofreFalso()
    with caplog.at_level(logging.WARNING):
        copia = copiar(OrigemFalsa(cofre, dias=1), cofre)
    assert "mes incompleto" in caplog.text
    comparar(OrigemFalsa(cofre, dias=1), cofre, copia)
    meta = cofre.metadados[CHAVE_METADADOS]
    assert (meta["dias_cobertos"], meta["dias_do_mes"]) == (1, 31)


def test_divergencia_no_segundo_nivel_apaga_o_primeiro_e_nao_trava_nada():
    cofre = CofreFalso()
    origem = OrigemFalsa(cofre, linhas_no_unload={"quarentena_contratos": 1})
    with pytest.raises(mf.ContagemDivergente):
        copiar(origem, cofre)
    assert cofre.objetos == {}


@pytest.mark.parametrize("fase", ["copiar", "comparar"])
def test_imagem_sem_o_hash_do_commit_aborta_antes_de_copiar_ou_comparar(fase):
    cofre = CofreFalso()
    origem = OrigemFalsa(cofre)
    with pytest.raises(ValueError, match="commit"):
        if fase == "copiar":
            task_mes_fechado.copiar(DATA, origem, cofre, AGORA, "desconhecido")
        else:
            task_mes_fechado.comparar(DATA, {}, origem, cofre, AGORA, "desconhecido", "tarefas:v1")
    assert origem.comandos == []


def test_copiar_versao_parcial_sem_metadados_diz_que_e_parcial():
    cofre = CofreFalso()
    cofre.objetos[CHAVE_MART] = None
    origem = OrigemFalsa(cofre)
    with pytest.raises(mf.VersaoJaExiste, match="parcial, sem metadados"):
        copiar(origem, cofre)
    assert origem.comandos == []


def test_copiar_versao_publicada_com_metadados_diz_que_e_publicada():
    cofre = CofreFalso()
    cofre.objetos[CHAVE_MART] = None
    cofre.objetos[CHAVE_METADADOS] = None
    origem = OrigemFalsa(cofre)
    with pytest.raises(mf.VersaoJaExiste, match="publicada"):
        copiar(origem, cofre)
    assert origem.comandos == []


def test_copiar_arquivo_a_menos_no_bucket_aborta():
    cofre = CofreFalso()

    class OrigemSemArquivo(OrigemFalsa):
        def descarregar(self, nivel, prefixo, periodo):
            return [ArquivoDescarregado("data_0.parquet", self._contagens[nivel])]

    with pytest.raises(mf.ContagemDivergente, match="bucket"):
        copiar(OrigemSemArquivo(cofre), cofre)


def test_log_de_copiar_e_comparar_nao_carrega_dado_pessoal(caplog):
    cofre = CofreFalso()
    with caplog.at_level(logging.INFO):
        copia, depois = copiar_e_reexecutar(cofre)
        comparar(depois, cofre, copia)
    assert verificar_registros(caplog.records) == []


def test_log_da_fase_descartar_e_da_divergencia_nao_carregam_dado_pessoal(caplog):
    cofre = CofreFalso()
    copia, depois = copiar_e_reexecutar(cofre, somas_depois={"mart_n0_contratos": 9, "quarentena_contratos": 0})
    with caplog.at_level(logging.INFO), pytest.raises(mf.ReproducaoDivergente) as erro:
        comparar(depois, cofre, copia)
    copiar(OrigemFalsa(cofre), cofre)
    with caplog.at_level(logging.INFO):
        task_mes_fechado.descartar(DATA, depois, cofre)
    assert verificar_registros(caplog.records) == []
    assert verificar_registros([logging.makeLogRecord({"msg": str(erro.value)})]) == []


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


def test_variavel_ausente_aborta_so_com_o_nome():
    from zelo_pipeline.domain import contrato

    odcs = contrato.carregar_contrato(contrato.CAMINHO_PADRAO)
    with pytest.raises(ValueError) as erro:
        task_mes_fechado.montar_bordas({"SNOWFLAKE_ACCOUNT": "conta-secreta"}, odcs)
    assert "BUCKET_MES_FECHADO" in str(erro.value) and "conta-secreta" not in str(erro.value)


def test_o_cliente_do_cofre_nao_repete_no_botocore_porque_a_repeticao_e_do_cofre(monkeypatch):
    import boto3
    import snowflake.connector

    from zelo_pipeline.domain import contrato

    configs = []
    monkeypatch.setattr(boto3, "client", lambda _servico, config: configs.append(config))
    monkeypatch.setattr(snowflake.connector, "connect", lambda **_: object())
    monkeypatch.setattr(task_mes_fechado, "chave_privada_der", lambda *_: b"chave-ficticia")
    odcs = contrato.carregar_contrato(contrato.CAMINHO_PADRAO)
    ambiente = {nome: "valor-ficticio" for nome in task_mes_fechado.VARIAVEIS}
    task_mes_fechado.montar_bordas(ambiente, odcs)
    assert [c.retries for c in configs] == [{"mode": "standard", "total_max_attempts": 1}]

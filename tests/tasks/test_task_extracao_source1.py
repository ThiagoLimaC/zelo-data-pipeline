"""Testes da tarefa de extração da source 1: leitor, mapa e gravadores em memória, sem rede e sem credencial."""

import itertools
import logging
from datetime import date
from urllib.parse import unquote, urlsplit

import polars as pl
import pytest
import task_extracao_source1
from adapters.test_gravador_em_memoria import GravadorEmMemoria
from adapters.test_mapa_em_memoria import MapaEmMemoria
from log_sem_dado_pessoal import CANARIOS, achar_dado_pessoal

from zelo_pipeline.adapters.gerador_source1 import GeradorSource1
from zelo_pipeline.adapters.leitor_source1_adbc import ErroDeLeitura, uri_do_banco
from zelo_pipeline.adapters.semeador_postgres import ErroDeSemeio
from zelo_pipeline.domain import contrato, mascaramento
from zelo_pipeline.ports.leitor_de_lote import LeitorDeLote

DATA = date(2026, 5, 20)
CHAVE = b"chave-de-teste"
CANARIO_NOME, CANARIO_DOCUMENTO = CANARIOS
SENHA_CANARIO = "SENHA_CANARIO_LEITOR"
HMAC_CANARIO = "HMAC_CANARIO_CHAVE"
AMBIENTE = {
    "BUCKET_BRUTA": "bruta",
    "BUCKET_REJEITADOS": "rejeitados",
    "BUCKET_MAPA": "mapa",
    "HMAC_CHAVE": HMAC_CANARIO,
    "AWS_DEFAULT_REGION": "us-east-2",
    "SOURCE1_HOST": "replica.interno",
    "SOURCE1_AMBIENTE": "homologacao",
    "SOURCE1_LEITOR_SENHA": SENHA_CANARIO,
}
TABELAS = ("contratos", "parcelas", "pagamentos")


@pytest.fixture(scope="module")
def odcs() -> dict:
    return contrato.carregar_contrato(task_extracao_source1.CONTRATO)


class LeitorFixo(LeitorDeLote):
    def __init__(self, lotes: dict[str, pl.DataFrame]):
        self._lotes = lotes

    def ler(self, tabela, data):
        return self._lotes[tabela]


class MapaEspiao(MapaEmMemoria):
    """Conta quantas vezes a borda pediu substituto, para provar que o lote abortado não alimenta o mapa."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.chamadas = 0

    def resolver(self, cpfs):
        self.chamadas += 1
        return super().resolver(cpfs)


def lotes_do_gerador(semente=7, **sobrescritas):
    gerador = GeradorSource1(semente)
    lotes = {tabela: gerador.ler(tabela, DATA) for tabela in TABELAS}
    lotes.update(sobrescritas)
    return lotes


def rodar(odcs, lotes, mapa=None):
    bruta, rejeitados = GravadorEmMemoria(), GravadorEmMemoria()
    resultado = task_extracao_source1.executar(DATA, lotes, odcs, mapa or MapaEmMemoria(), CHAVE, bruta, rejeitados)
    return bruta, rejeitados, resultado


def avisos(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


def tudo_em_texto(gravador: GravadorEmMemoria) -> str:
    return " ".join(str(c) for lote in gravador.particoes.values() for linha in lote.rows() for c in linha)


class ExecutarTest:
    def test_grava_a_bruta_das_tres_tabelas_e_os_rejeitados_so_de_contratos(self, odcs):
        lotes = lotes_do_gerador()
        bruta, rejeitados, resultado = rodar(odcs, lotes)
        assert set(bruta.particoes) == {(t, DATA) for t in TABELAS}
        assert set(rejeitados.particoes) == {("contratos", DATA)}
        # O gerador planta dois CPFs malformados (`11111111111` e `123`); o CPF ausente fica na bruta.
        assert resultado["contratos"] == (lotes["contratos"].height - 2, 2)
        assert resultado["parcelas"] == (lotes["parcelas"].height, 0)
        assert resultado["pagamentos"] == (lotes["pagamentos"].height, 0)

    def test_a_coluna_banco_vem_do_banco_de_cada_tabela(self, odcs):
        bruta, _, _ = rodar(odcs, lotes_do_gerador())
        bancos = {tabela: bruta.particoes[(tabela, DATA)]["banco"].unique().to_list() for tabela in TABELAS}
        assert bancos == {"contratos": ["credito"], "parcelas": ["credito"], "pagamentos": ["pagamentos"]}

    def test_a_bruta_nunca_leva_hmac_cpf_nem_contato_do_titular(self, odcs):
        bruta, _, _ = rodar(odcs, lotes_do_gerador())
        proibidas = {"cpf_hmac", "cpf_cliente", "telefone", "email", "endereco", "cidade", "cep", "renda_mensal"}
        for lote in bruta.particoes.values():
            assert proibidas.isdisjoint(lote.columns)

    def test_os_rejeitados_levam_o_hmac_e_nunca_o_cpf_em_claro(self, odcs):
        lotes = lotes_do_gerador()
        _, rejeitados, _ = rodar(odcs, lotes)
        lote = rejeitados.particoes[("contratos", DATA)]
        assert lote["cpf_hmac"].null_count() == 0 and "cpf_cliente" not in lote.columns
        assert lote.height == 2
        assert not any(cpf in tudo_em_texto(rejeitados) for cpf in ("11111111111", "123"))
        assert "11111111111" in lotes["contratos"]["cpf_cliente"].to_list()

    def test_reexecutar_com_a_mesma_data_da_o_mesmo_resultado(self, odcs):
        def uma_vez():
            mapa = MapaEmMemoria(gerar_id=iter(map(str, itertools.count())).__next__)
            return rodar(odcs, lotes_do_gerador(), mapa)

        (b1, r1, _), (b2, r2, _) = uma_vez(), uma_vez()
        assert b1.particoes.keys() == b2.particoes.keys() and r1.particoes.keys() == r2.particoes.keys()
        assert all(b1.particoes[k].equals(b2.particoes[k]) for k in b1.particoes)
        assert all(r1.particoes[k].equals(r2.particoes[k]) for k in r1.particoes)

    def test_violacao_de_contrato_aborta_sem_gravar_nenhuma_tabela(self, odcs):
        parcelas = lotes_do_gerador()["parcelas"].with_columns(pl.lit(None, dtype=pl.String).alias("id_contrato"))
        bruta, rejeitados = GravadorEmMemoria(), GravadorEmMemoria()
        with pytest.raises(contrato.ContratoViolado) as erro:
            task_extracao_source1.executar(
                DATA, lotes_do_gerador(parcelas=parcelas), odcs, MapaEmMemoria(), CHAVE, bruta, rejeitados
            )
        assert erro.value.tabela == "parcelas"
        assert bruta.particoes == {} and rejeitados.particoes == {}

    def test_violacao_em_tabela_sem_cpf_aborta_antes_de_o_mapa_receber_um_cpf(self, odcs):
        pagamentos = lotes_do_gerador()["pagamentos"].with_columns(pl.lit(None, dtype=pl.String).alias("id_pagamento"))
        mapa = MapaEspiao()
        with pytest.raises(contrato.ContratoViolado):
            rodar(odcs, lotes_do_gerador(pagamentos=pagamentos), mapa)
        assert mapa.chamadas == 0

    def test_contratos_todo_rejeitado_grava_a_bruta_vazia_e_nao_avisa(self, odcs, caplog):
        contratos = lotes_do_gerador()["contratos"].with_columns(pl.lit("123").alias("cpf_cliente"))
        with caplog.at_level(logging.INFO):
            bruta, rejeitados, resultado = rodar(odcs, lotes_do_gerador(contratos=contratos))
        assert resultado["contratos"] == (0, contratos.height)
        assert bruta.particoes[("contratos", DATA)].height == 0 and ("contratos", DATA) in rejeitados.particoes
        assert avisos(caplog) == []

    def test_reextrair_sem_rejeitado_apaga_os_rejeitados_da_execucao_anterior(self, odcs):
        bruta, rejeitados = GravadorEmMemoria(), GravadorEmMemoria()
        corrigidos = lotes_do_gerador()["contratos"].with_columns(pl.lit(None, dtype=pl.String).alias("cpf_cliente"))
        for lotes in (lotes_do_gerador(), lotes_do_gerador(contratos=corrigidos)):
            task_extracao_source1.executar(DATA, lotes, odcs, MapaEmMemoria(), CHAVE, bruta, rejeitados)
        assert rejeitados.particoes == {}
        assert bruta.particoes[("contratos", DATA)].height == corrigidos.height

    def test_so_limpa_os_rejeitados_da_tabela_com_dado_pessoal_e_antes_de_gravar(self, odcs):
        eventos = []

        class Espiao(GravadorEmMemoria):
            def __init__(self, nome):
                super().__init__()
                self._nome = nome

            def gravar(self, tabela, data, lote):
                eventos.append((self._nome, "gravar", tabela))

            def limpar_particao(self, tabela, data):
                eventos.append((self._nome, "limpar", tabela, data))

        task_extracao_source1.executar(
            DATA, lotes_do_gerador(), odcs, MapaEmMemoria(), CHAVE, Espiao("bruta"), Espiao("rejeitados")
        )
        assert [e for e in eventos if e[1] == "limpar"] == [("rejeitados", "limpar", "contratos", DATA)]
        assert eventos.index(("rejeitados", "limpar", "contratos", DATA)) < eventos.index(
            ("rejeitados", "gravar", "contratos")
        )

    def test_violacao_de_contrato_nao_apaga_os_rejeitados_que_ja_existiam(self, odcs):
        bruta, rejeitados, _ = rodar(odcs, lotes_do_gerador())
        parcelas = lotes_do_gerador()["parcelas"].with_columns(pl.lit(None, dtype=pl.String).alias("id_contrato"))
        with pytest.raises(contrato.ContratoViolado):
            task_extracao_source1.executar(
                DATA, lotes_do_gerador(parcelas=parcelas), odcs, MapaEmMemoria(), CHAVE, bruta, rejeitados
            )
        assert ("contratos", DATA) in rejeitados.particoes

    @pytest.mark.parametrize("tabela", TABELAS)
    def test_tabela_sem_registro_grava_a_particao_vazia_com_as_colunas_publicadas_e_avisa(self, odcs, caplog, tabela):
        vazia = lotes_do_gerador()[tabela].clear()
        with caplog.at_level(logging.INFO):
            bruta, rejeitados, resultado = rodar(odcs, lotes_do_gerador(**{tabela: vazia}))
        assert bruta.particoes[(tabela, DATA)].height == 0
        assert bruta.particoes[(tabela, DATA)].columns == mascaramento.colunas_publicadas(odcs, tabela)
        assert resultado[tabela] == (0, 0) and (tabela, DATA) not in rejeitados.particoes
        assert avisos(caplog) == [f"source sem linhas tabela={tabela} data=2026-05-20"]

    def test_reextrair_com_linhas_substitui_a_particao_vazia_e_o_inverso(self, odcs):
        bruta, rejeitados = GravadorEmMemoria(), GravadorEmMemoria()
        cheios = lotes_do_gerador()
        vazios = lotes_do_gerador(contratos=cheios["contratos"].clear())

        def extrair(lotes):
            task_extracao_source1.executar(DATA, lotes, odcs, MapaEmMemoria(), CHAVE, bruta, rejeitados)
            return bruta.particoes[("contratos", DATA)].height, ("contratos", DATA) in rejeitados.particoes

        assert extrair(vazios) == (0, False)
        assert extrair(cheios) == (cheios["contratos"].height - 2, True)
        assert extrair(vazios) == (0, False)


class LerLotesTest:
    def test_le_cada_tabela_do_contrato_na_data_na_ordem_dele(self, odcs):
        chamadas = []

        class Registrador(LeitorDeLote):
            def ler(self, tabela, data):
                chamadas.append((tabela, data))
                return pl.DataFrame()

        lotes = task_extracao_source1.ler_lotes(Registrador(), odcs, DATA)
        assert list(lotes) == list(TABELAS)
        assert chamadas == [(t, DATA) for t in TABELAS]


class AmbienteTest:
    def test_ambiente_completo_passa(self):
        task_extracao_source1.conferir_ambiente(AMBIENTE)

    def test_a_mensagem_lista_so_os_nomes_das_variaveis_ausentes(self):
        ambiente = {k: v for k, v in AMBIENTE.items() if k not in ("SOURCE1_HOST", "SOURCE1_LEITOR_SENHA")}
        with pytest.raises(task_extracao_source1.ErroDeConfiguracao) as erro:
            task_extracao_source1.conferir_ambiente(ambiente)
        assert str(erro.value) == "Variáveis ausentes: SOURCE1_HOST, SOURCE1_LEITOR_SENHA"

    def test_variavel_vazia_conta_como_ausente(self):
        with pytest.raises(task_extracao_source1.ErroDeConfiguracao, match="HMAC_CHAVE"):
            task_extracao_source1.conferir_ambiente({**AMBIENTE, "HMAC_CHAVE": ""})

    def test_porta_que_nao_e_numero_e_recusada(self):
        with pytest.raises(task_extracao_source1.ErroDeConfiguracao, match="SOURCE1_PORTA"):
            task_extracao_source1.conferir_ambiente({**AMBIENTE, "SOURCE1_PORTA": "54x2"})

    def test_um_uri_por_banco_com_o_leitor_do_ambiente_e_ssl_exigido(self):
        uris = task_extracao_source1.uris_da_source(AMBIENTE)
        assert set(uris) == {"credito", "pagamentos"}
        for banco, uri in uris.items():
            partes = urlsplit(uri)
            assert (partes.username, unquote(partes.password)) == ("leitor_homologacao", SENHA_CANARIO)
            assert (partes.hostname, partes.port, partes.path) == ("replica.interno", 5432, f"/{banco}")
            assert unquote(partes.query).endswith("&sslmode=require")

    def test_porta_e_sslmode_do_ambiente_valem(self):
        uri = task_extracao_source1.uris_da_source(
            {**AMBIENTE, "SOURCE1_PORTA": "6543", "SOURCE1_SSLMODE": "verify-full"}
        )
        partes = urlsplit(uri["credito"])
        assert partes.port == 6543 and unquote(partes.query).endswith("&sslmode=verify-full")

    def test_o_uri_do_leitor_sem_sslmode_informado_nao_o_leva(self):
        assert "sslmode" not in uri_do_banco("localhost", 5432, "credito", "u", "s")

    def test_ambiente_desconhecido_e_recusado_sem_citar_a_senha(self):
        with pytest.raises(ErroDeSemeio) as erro:
            task_extracao_source1.uris_da_source({**AMBIENTE, "SOURCE1_AMBIENTE": "staging"})
        assert SENHA_CANARIO not in str(erro.value)


class MainTest:
    """Liga as bordas em memória e confere o código de saída, a ordem das etapas e o que vai ao log."""

    @pytest.fixture
    def montagem(self, monkeypatch):
        eventos, montagem = [], {}

        class Leitor:
            def __init__(self, uris, odcs):
                montagem["uris"] = uris
                self._gerador = montagem.get("gerador") or GeradorSource1(7)

            def __enter__(self):
                eventos.append("leitor aberto")
                return self

            def __exit__(self, *_):
                eventos.append("leitor fechado")

            def ler(self, tabela, data):
                return self._gerador.ler(tabela, data)

        class Gravador(GravadorEmMemoria):
            def __init__(self, nome):
                super().__init__()
                self._nome = nome

            def gravar(self, tabela, data, lote):
                eventos.append(f"{self._nome} gravou {tabela}")
                super().gravar(tabela, data, lote)

        mapa, bruta, rejeitados = MapaEspiao(), Gravador("bruta"), Gravador("rejeitados")

        def montar_bordas(ambiente, dataset):
            montagem["dataset"] = dataset
            return mapa, bruta, rejeitados

        monkeypatch.setattr(task_extracao_source1, "LeitorSource1Adbc", Leitor)
        monkeypatch.setattr(task_extracao_source1, "montar_bordas", montar_bordas)
        montagem.update(eventos=eventos, mapa=mapa, bruta=bruta, rejeitados=rejeitados)
        return montagem

    def test_data_e_obrigatoria_e_valida(self):
        with pytest.raises(SystemExit) as sem_data:
            task_extracao_source1.main([], AMBIENTE)
        assert sem_data.value.code == 2
        with pytest.raises(SystemExit) as invalida:
            task_extracao_source1.main(["--data", "20/05/2026"], AMBIENTE)
        assert invalida.value.code == 2

    def test_extrai_no_dataset_source1_e_fecha_o_leitor_antes_de_gravar(self, montagem):
        assert task_extracao_source1.main(["--data", "2026-05-20"], AMBIENTE) == 0
        assert montagem["dataset"] == "source1"
        eventos = montagem["eventos"]
        assert eventos[:2] == ["leitor aberto", "leitor fechado"]
        assert {e.split()[0] for e in eventos[2:]} == {"bruta", "rejeitados"}
        assert set(montagem["bruta"].particoes) == {(t, DATA) for t in TABELAS}

    def test_o_leitor_recebe_um_uri_por_banco(self, montagem):
        task_extracao_source1.main(["--data", "2026-05-20"], AMBIENTE)
        assert set(montagem["uris"]) == {"credito", "pagamentos"}

    def test_variavel_ausente_devolve_1_e_o_log_so_cita_o_nome(self, montagem, caplog):
        ambiente = {k: v for k, v in AMBIENTE.items() if k != "SOURCE1_HOST"}
        with caplog.at_level(logging.DEBUG):
            assert task_extracao_source1.main(["--data", "2026-05-20"], ambiente) == 1
        assert "Variáveis ausentes: SOURCE1_HOST" in caplog.text
        assert SENHA_CANARIO not in caplog.text and HMAC_CANARIO not in caplog.text
        assert montagem["eventos"] == []

    def test_contrato_violado_devolve_1_e_nao_grava_nada(self, montagem, caplog):
        gerador = GeradorSource1(7)
        parcelas = gerador.ler("parcelas", DATA).with_columns(pl.lit(None, dtype=pl.String).alias("id_contrato"))
        montagem["gerador"] = LeitorFixo({**{t: gerador.ler(t, DATA) for t in TABELAS}, "parcelas": parcelas})
        with caplog.at_level(logging.DEBUG):
            assert task_extracao_source1.main(["--data", "2026-05-20"], AMBIENTE) == 1
        assert "contrato violado na tabela parcelas" in caplog.text
        assert montagem["bruta"].particoes == {} and montagem["rejeitados"].particoes == {}

    def test_erro_de_leitura_devolve_1_e_o_leitor_fecha(self, montagem, caplog):
        class Quebrado:
            def ler(self, tabela, data):
                raise ErroDeLeitura(f"falha ao ler a tabela {tabela}: OperationalError")

        montagem["gerador"] = Quebrado()
        with caplog.at_level(logging.DEBUG):
            assert task_extracao_source1.main(["--data", "2026-05-20"], AMBIENTE) == 1
        assert "falha ao ler a tabela contratos: OperationalError" in caplog.text
        assert montagem["eventos"] == ["leitor aberto", "leitor fechado"]

    def test_erro_inesperado_devolve_1_e_o_log_so_leva_o_tipo(self, montagem, caplog):
        class ComValor:
            def ler(self, tabela, data):
                raise KeyError(f"linha com {CANARIO_DOCUMENTO}")

        montagem["gerador"] = ComValor()
        with caplog.at_level(logging.DEBUG):
            assert task_extracao_source1.main(["--data", "2026-05-20"], AMBIENTE) == 1
        assert "extração falhou: KeyError" in caplog.text
        assert CANARIO_DOCUMENTO not in caplog.text

    def test_o_log_nunca_carrega_cpf_senha_nem_chave(self, montagem, caplog):
        gerador = GeradorSource1(7)
        contratos = gerador.ler("contratos", DATA).with_columns(
            pl.lit(CANARIO_DOCUMENTO).alias("cpf_cliente"), pl.lit(CANARIO_NOME).alias("cidade")
        )
        montagem["gerador"] = LeitorFixo({**{t: gerador.ler(t, DATA) for t in TABELAS}, "contratos": contratos})
        with caplog.at_level(logging.DEBUG):
            assert task_extracao_source1.main(["--data", "2026-05-20"], AMBIENTE) == 0
        assert achar_dado_pessoal(caplog.text) == []
        for segredo in (CANARIO_DOCUMENTO, CANARIO_NOME, SENHA_CANARIO, HMAC_CANARIO):
            assert segredo not in caplog.text
        hmac = mascaramento._hmac(HMAC_CANARIO.encode(), CANARIO_DOCUMENTO)
        assert hmac not in tudo_em_texto(montagem["bruta"]) and hmac in tudo_em_texto(montagem["rejeitados"])
        assert CANARIO_NOME not in tudo_em_texto(montagem["bruta"])

    def test_o_log_registra_o_pico_de_memoria_mesmo_na_falha(self, caplog):
        with caplog.at_level(logging.INFO):
            task_extracao_source1.main(["--data", "2026-05-20"], {})
        assert "pico de memória do processo" in caplog.text


class DatasetTest:
    """O layout `source1/<tabela>/data=AAAA-MM-DD/lote.parquet` (bruta e rejeitados) vem do dataset do dlt."""

    def test_as_bordas_de_nuvem_usam_o_dataset_source1_nos_dois_buckets(self, monkeypatch):
        import boto3
        import task_extracao

        criados = []
        monkeypatch.setattr(boto3, "client", lambda _servico, config: None)
        monkeypatch.setattr(task_extracao, "MapaS3", lambda cliente, bucket: None)
        monkeypatch.setattr(task_extracao, "GravadorDlt", lambda url, dataset: criados.append((url, dataset)))
        task_extracao_source1.montar_bordas(AMBIENTE, dataset=task_extracao_source1.DATASET)
        assert criados == [("s3://bruta", "source1"), ("s3://rejeitados", "source1")]

    def test_o_gravador_dlt_com_o_dataset_grava_na_pasta_da_tabela_e_da_data(self, tmp_path):
        from zelo_pipeline.adapters.extrator_dlt import GravadorDlt

        gravador = GravadorDlt(f"file://{tmp_path}/bruta", task_extracao_source1.DATASET, str(tmp_path / "estado"))
        gravador.gravar("contratos", DATA, pl.DataFrame({"id": [1, 2]}))
        gravados = [str(p.relative_to(tmp_path / "bruta")) for p in (tmp_path / "bruta").rglob("*.parquet")]
        assert gravados == ["source1/contratos/data=2026-05-20/lote.parquet"]


class PicoDeMemoriaTest:
    def test_o_pico_e_positivo_e_em_megabytes(self):
        pico = task_extracao_source1.pico_de_memoria_mb()
        assert 10 < pico < 100_000

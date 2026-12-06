"""Testes 1 a 4 do roteiro de consistência: isolamento, gravação atômica do par, SWAP e ponto único de leitura.

Rodam no Snowflake real, só com tabelas sintéticas em esquema temporário, e registram o que observaram.
"""

from __future__ import annotations

import threading
from typing import Any

from ambiente_real.apoio import escalar, executar, tentar


def _par(esquema: str, sufixo: str, escritor: Any, versao: str = "v1") -> tuple[str, str]:
    """Cria o contrato e as parcelas com uma linha cada, da `versao`, e devolve os nomes qualificados."""
    contrato, parcelas = f"{esquema}.CONTRATO_{sufixo}", f"{esquema}.PARCELA_{sufixo}"
    executar(escritor, f"CREATE TABLE {contrato} (id NUMBER NOT NULL, versao STRING)")
    executar(escritor, f"CREATE TABLE {parcelas} (id NUMBER NOT NULL, id_contrato NUMBER, versao STRING)")
    executar(escritor, f"INSERT INTO {contrato} VALUES (1, '{versao}')")
    executar(escritor, f"INSERT INTO {parcelas} VALUES (10, 1, '{versao}')")
    return contrato, parcelas


def _contagens_do_par(sessao: Any, contrato: str, parcelas: str) -> tuple[Any, Any]:
    return escalar(sessao, f"SELECT COUNT(*) FROM {contrato}"), escalar(sessao, f"SELECT COUNT(*) FROM {parcelas}")


def _versoes_do_par(leitor: Any, contrato: str, parcelas: str) -> list[tuple[Any, ...]]:
    """Lê as versões de contrato e parcela numa só query."""
    return executar(
        leitor,
        f"SELECT c.versao, p.versao FROM {contrato} c JOIN {parcelas} p ON p.id_contrato = c.id ORDER BY 1, 2",
    )


class IsolamentoTest:
    def test_1_a_outra_sessao_so_ve_o_dado_depois_do_commit(self, esquema, sufixo, escritor, leitor, registrar):
        tabela = f"{esquema}.T1A_{sufixo}"
        executar(escritor, f"CREATE TABLE {tabela} (id NUMBER)")
        executar(escritor, "BEGIN")
        executar(escritor, f"INSERT INTO {tabela} VALUES (1)")
        antes = escalar(leitor, f"SELECT COUNT(*) FROM {tabela}")
        executar(escritor, "COMMIT")
        depois = escalar(leitor, f"SELECT COUNT(*) FROM {tabela}")
        registrar(f"o leitor viu {antes} linha(s) antes do COMMIT do escritor e {depois} depois")
        assert (antes, depois) == (0, 1)

    def test_1_cada_instrucao_ve_o_que_estava_commitado_quando_comecou(
        self, esquema, sufixo, escritor, leitor, registrar
    ):
        tabela = f"{esquema}.T1B_{sufixo}"
        executar(escritor, f"CREATE TABLE {tabela} (id NUMBER)")
        executar(escritor, f"INSERT INTO {tabela} VALUES (1)")
        executar(leitor, "BEGIN")
        primeira = escalar(leitor, f"SELECT COUNT(*) FROM {tabela}")
        executar(escritor, f"INSERT INTO {tabela} VALUES (2)")
        segunda = escalar(leitor, f"SELECT COUNT(*) FROM {tabela}")
        executar(leitor, "COMMIT")
        registrar(f"na mesma transação do leitor, a 1ª instrução viu {primeira} linha(s) e a 2ª viu {segunda}")
        assert (primeira, segunda) == (1, 2)


class GravacaoAtomicaDoParTest:
    def test_2_candidata_a_procedimento_desfaz_o_par_na_falha(self, esquema, sufixo, escritor, leitor, registrar):
        contrato, parcelas = f"{esquema}.CONTRATO_{sufixo}", f"{esquema}.PARCELA_{sufixo}"
        executar(escritor, f"CREATE TABLE {contrato} (id NUMBER NOT NULL, versao STRING)")
        executar(escritor, f"CREATE TABLE {parcelas} (id NUMBER NOT NULL, id_contrato NUMBER, versao STRING)")
        procedimento = f"{esquema}.GRAVAR_PAR_{sufixo}"
        executar(
            escritor,
            f"""CREATE PROCEDURE {procedimento}(FALHAR BOOLEAN) RETURNS STRING LANGUAGE SQL AS
$$
BEGIN
  BEGIN TRANSACTION;
  INSERT INTO {contrato} VALUES (1, 'v2');
  IF (FALHAR) THEN
    INSERT INTO {parcelas} VALUES (NULL, 1, 'v2');
  END IF;
  INSERT INTO {parcelas} VALUES (10, 1, 'v2');
  COMMIT;
  RETURN 'ok';
EXCEPTION
  WHEN OTHER THEN
    ROLLBACK;
    RAISE;
END;
$$""",
        )
        erro = tentar(escritor, f"CALL {procedimento}(TRUE)")
        vistas = (
            escalar(leitor, f"SELECT COUNT(*) FROM {contrato}"),
            escalar(leitor, f"SELECT COUNT(*) FROM {parcelas}"),
        )
        registrar(f"falha forçada entre contrato e parcelas: erro={erro!r}; o leitor viu (contrato, parcelas)={vistas}")
        assert erro is not None
        assert vistas == (0, 0)
        assert tentar(escritor, f"CALL {procedimento}(FALSE)") is None
        assert (
            escalar(leitor, f"SELECT COUNT(*) FROM {contrato}"),
            escalar(leitor, f"SELECT COUNT(*) FROM {parcelas}"),
        ) == (1, 1)

    def test_2_candidata_b_script_unico_nao_deixa_estado_parcial_na_falha(
        self, esquema, sufixo, escritor, leitor, registrar
    ):
        contrato, parcelas = f"{esquema}.CONTRATO_{sufixo}", f"{esquema}.PARCELA_{sufixo}"
        executar(escritor, f"CREATE TABLE {contrato} (id NUMBER NOT NULL, versao STRING)")
        executar(escritor, f"CREATE TABLE {parcelas} (id NUMBER NOT NULL, id_contrato NUMBER, versao STRING)")
        script = (
            f"BEGIN; INSERT INTO {contrato} VALUES (1, 'v2'); INSERT INTO {parcelas} VALUES (NULL, 1, 'v2'); "
            f"INSERT INTO {parcelas} VALUES (10, 1, 'v2'); COMMIT;"
        )
        erro = tentar(escritor, script, num_statements=5)
        transacao_aberta = escalar(escritor, "SELECT CURRENT_TRANSACTION()") is not None
        do_escritor = _contagens_do_par(escritor, contrato, parcelas)
        vistas = (
            escalar(leitor, f"SELECT COUNT(*) FROM {contrato}"),
            escalar(leitor, f"SELECT COUNT(*) FROM {parcelas}"),
        )
        registrar(
            f"script begin/commit com falha no meio: erro={erro!r}; transação ainda aberta na sessão do escritor="
            f"{transacao_aberta}; o escritor viu {do_escritor} antes do ROLLBACK "
            "(prova que o script começou a gravar); "
            f"o leitor viu (contrato, parcelas)={vistas}"
        )
        executar(escritor, "ROLLBACK")
        assert erro is not None
        assert vistas == (0, 0)
        assert escalar(escritor, "SELECT CURRENT_TRANSACTION()") is None


class SwapEPostHookTest:
    def test_3_swap_de_esquema_com_leitor_concorrente(self, esquema, sufixo, escritor, abrir_sessao, registrar):
        banco = esquema.split(".")[0]
        a, b = f"{banco}.ZT_A_{sufixo}", f"{banco}.ZT_B_{sufixo}"
        for nome, linhas in ((a, 1), (b, 2)):
            executar(escritor, f"CREATE SCHEMA {nome}")
            executar(
                escritor, f"CREATE TABLE {nome}.T AS SELECT SEQ4() AS id FROM TABLE(GENERATOR(ROWCOUNT => {linhas}))"
            )
        vistos: set[int] = set()
        erros: list[str] = []
        parar = threading.Event()

        def ler() -> None:
            try:
                sessao = abrir_sessao()
            except Exception as erro:
                erros.append(f"abertura: {str(erro).splitlines()[0]}")
                return
            while not parar.is_set():
                try:
                    vistos.add(int(escalar(sessao, f"SELECT COUNT(*) FROM {a}.T")))
                except Exception as erro:
                    erros.append(str(erro).splitlines()[0])

        fio = threading.Thread(target=ler)
        fio.start()
        try:
            for _ in range(20):
                executar(escritor, f"ALTER SCHEMA {a} SWAP WITH {b}")
            final = escalar(escritor, f"SELECT COUNT(*) FROM {a}.T")
        finally:
            parar.set()
            fio.join()
            executar(escritor, f"DROP SCHEMA IF EXISTS {a}")
            executar(escritor, f"DROP SCHEMA IF EXISTS {b}")
        registrar(
            f"SWAP com leitor concorrente: contagens vistas={sorted(vistos)}, leituras com erro={len(erros)}"
            + (f", primeiro erro={erros[0]!r}" if erros else "")
        )
        assert vistos, f"o leitor não leu nada (erros={erros[:1]})"
        assert vistos <= {1, 2}, "o leitor viu um estado parcial"
        assert final == 1  # 20 trocas: voltou ao estado inicial

    def test_3_post_hook_em_autocommit_deixa_o_par_parcial_visivel(self, esquema, sufixo, escritor, leitor, registrar):
        contrato, parcelas = _par(esquema, sufixo, escritor)
        executar(escritor, f"UPDATE {contrato} SET versao = 'v2'")  # o modelo do contrato
        no_meio = _versoes_do_par(leitor, contrato, parcelas)
        executar(escritor, f"UPDATE {parcelas} SET versao = 'v2'")  # o post-hook, em outra instrução
        depois = _versoes_do_par(leitor, contrato, parcelas)
        registrar(
            f"entre o modelo do contrato e o post-hook o leitor viu (contrato, parcela)={no_meio}; depois={depois}"
        )
        assert no_meio == [("v2", "v1")]
        assert depois == [("v2", "v2")]


class PontoUnicoDeLeituraTest:
    def test_4_o_registro_de_versoes_esconde_a_versao_pendente(self, esquema, sufixo, escritor, leitor, registrar):
        contrato, parcelas = _par(esquema, sufixo, escritor)
        registro, visao = f"{esquema}.REGISTRO_{sufixo}", f"{esquema}.PAR_PUBLICADO_{sufixo}"
        executar(escritor, f"CREATE TABLE {registro} AS SELECT 'v1' AS versao_publicada")
        executar(
            escritor,
            f"""CREATE VIEW {visao} AS
SELECT c.id AS id_contrato, p.id AS id_parcela, c.versao
FROM {contrato} c
JOIN {parcelas} p ON p.id_contrato = c.id AND p.versao = c.versao
JOIN {registro} r ON c.versao = r.versao_publicada""",
        )
        executar(escritor, "BEGIN")
        executar(escritor, f"INSERT INTO {contrato} VALUES (1, 'v2')")
        executar(escritor, f"INSERT INTO {parcelas} VALUES (11, 1, 'v2')")
        durante = executar(leitor, f"SELECT DISTINCT versao FROM {visao}")
        executar(escritor, "COMMIT")
        pendente = executar(leitor, f"SELECT DISTINCT versao FROM {visao}")
        executar(escritor, f"UPDATE {registro} SET versao_publicada = 'v2'")
        publicada = executar(leitor, f"SELECT DISTINCT versao FROM {visao}")
        registrar(
            f"versão vista pelo leitor: durante a gravação={durante}, pendente já commitada={pendente}, "
            f"depois de publicar={publicada}"
        )
        assert durante == [("v1",)]
        assert pendente == [("v1",)]
        assert publicada == [("v2",)]

    def test_4_duas_instrucoes_na_mesma_transacao_podem_misturar_versoes(
        self, esquema, sufixo, escritor, leitor, registrar
    ):
        contrato, parcelas = _par(esquema, sufixo, escritor)
        executar(leitor, "BEGIN")
        contratos_novos = escalar(leitor, f"SELECT COUNT(*) FROM {contrato} WHERE versao = 'v2'")
        executar(escritor, "BEGIN")
        executar(escritor, f"INSERT INTO {contrato} VALUES (2, 'v2')")
        executar(escritor, f"INSERT INTO {parcelas} VALUES (20, 2, 'v2')")
        executar(escritor, "COMMIT")
        parcelas_novas = escalar(leitor, f"SELECT COUNT(*) FROM {parcelas} WHERE versao = 'v2'")
        executar(leitor, "COMMIT")
        registrar(
            f"na mesma transação do leitor, antes do COMMIT do escritor viu {contratos_novos} contrato(s) v2 e "
            f"depois viu {parcelas_novas} parcela(s) v2"
        )
        assert (contratos_novos, parcelas_novas) == (0, 1)

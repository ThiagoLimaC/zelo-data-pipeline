"""Testes 7 e 9 do roteiro de consistência: DDL em transação e procedimento armazenado (dono e quem chama).

Rodam no Snowflake real, num esquema temporário com dado sintético. São testes de observação: a documentação
lida não diz o que cada operação faz, então o resultado vai para o registro e o teste só fixa o que não depende
da resposta (as duas sessões enxergam o mesmo estado, o par nunca fica pela metade quando o `ROLLBACK` vale).
"""

from __future__ import annotations

import os
from typing import Any

import pytest
from ambiente_real.apoio import escalar, executar, tentar

CORPO_DO_PROCEDIMENTO = """
BEGIN
  BEGIN TRANSACTION;
  INSERT INTO {contrato} VALUES (1, 'v2');
  IF (COM_DDL) THEN
    CREATE OR REPLACE TABLE {auxiliar} (x NUMBER);
  END IF;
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
"""


def _tabelas_do_par(esquema: str, sufixo: str, sessao: Any) -> tuple[str, str]:
    contrato, parcelas = f"{esquema}.CONTRATO_{sufixo}", f"{esquema}.PARCELA_{sufixo}"
    executar(sessao, f"CREATE OR REPLACE TABLE {contrato} (id NUMBER NOT NULL, versao STRING)")
    executar(sessao, f"CREATE OR REPLACE TABLE {parcelas} (id NUMBER NOT NULL, id_contrato NUMBER, versao STRING)")
    return contrato, parcelas


def _criar_procedimento(esquema: str, sufixo: str, sessao: Any, modo: str, contrato: str, parcelas: str) -> str:
    nome = f"{esquema}.GRAVAR_PAR_{modo}_{sufixo}"
    corpo = CORPO_DO_PROCEDIMENTO.format(contrato=contrato, parcelas=parcelas, auxiliar=f"{esquema}.AUX_{sufixo}")
    executar(
        sessao,
        f"CREATE OR REPLACE PROCEDURE {nome}(FALHAR BOOLEAN, COM_DDL BOOLEAN) RETURNS STRING LANGUAGE SQL "
        f"EXECUTE AS {modo} AS $${corpo}$$",
    )
    return nome


def _contagens(sessao: Any, contrato: str, parcelas: str) -> tuple[int, int]:
    return int(escalar(sessao, f"SELECT COUNT(*) FROM {contrato}")), int(
        escalar(sessao, f"SELECT COUNT(*) FROM {parcelas}")
    )


class DdlEmTransacaoTest:
    @pytest.mark.parametrize("operacao", ["TRUNCATE", "CREATE OR REPLACE"])
    def test_7_ddl_em_transacao_com_rollback(self, operacao, esquema, sufixo, escritor, leitor, registrar):
        tabela = f"{esquema}.T7_{sufixo}"
        executar(escritor, f"CREATE TABLE {tabela} AS SELECT SEQ4() AS id FROM TABLE(GENERATOR(ROWCOUNT => 3))")
        executar(escritor, "BEGIN")
        executar(escritor, f"INSERT INTO {tabela} VALUES (99)")
        if operacao == "TRUNCATE":
            executar(escritor, f"TRUNCATE TABLE {tabela}")
        else:
            executar(escritor, f"CREATE OR REPLACE TABLE {tabela} AS SELECT 1 AS id")
        transacao_aberta = escalar(escritor, "SELECT CURRENT_TRANSACTION()") is not None
        executar(escritor, "ROLLBACK")
        do_escritor = int(escalar(escritor, f"SELECT COUNT(*) FROM {tabela}"))
        do_leitor = int(escalar(leitor, f"SELECT COUNT(*) FROM {tabela}"))
        registrar(
            f"{operacao} depois de um INSERT na transação: transação ainda aberta logo depois={transacao_aberta}; "
            f"após o ROLLBACK a tabela tem {do_escritor} linha(s) (eram 3); o ROLLBACK desfez a operação="
            f"{do_escritor == 3}; a outra sessão vê {do_leitor}"
        )
        assert do_escritor == do_leitor


class ProcedimentoArmazenadoTest:
    @pytest.mark.parametrize("modo", ["OWNER", "CALLER"])
    def test_9_rollback_desfaz_o_par_no_modo(self, modo, esquema, sufixo, escritor, leitor, registrar):
        contrato, parcelas = _tabelas_do_par(esquema, sufixo, escritor)
        procedimento = _criar_procedimento(esquema, sufixo, escritor, modo, contrato, parcelas)
        erro = tentar(escritor, f"CALL {procedimento}(TRUE, FALSE)")
        vistas = _contagens(leitor, contrato, parcelas)
        registrar(f"direitos de {modo}, falha entre contrato e parcelas: erro={erro!r}; o leitor viu {vistas}")
        assert erro is not None
        assert vistas == (0, 0)

    @pytest.mark.parametrize("modo", ["OWNER", "CALLER"])
    def test_9_ddl_dentro_do_bloco_comita_o_que_veio_antes(self, modo, esquema, sufixo, escritor, leitor, registrar):
        contrato, parcelas = _tabelas_do_par(esquema, sufixo, escritor)
        procedimento = _criar_procedimento(esquema, sufixo, escritor, modo, contrato, parcelas)
        erro = tentar(escritor, f"CALL {procedimento}(TRUE, TRUE)")
        contratos, parcelas_vistas = _contagens(leitor, contrato, parcelas)
        registrar(
            f"direitos de {modo}, CREATE TABLE no bloco e falha depois: erro={erro!r}; o leitor viu "
            f"{contratos} contrato(s) e {parcelas_vistas} parcela(s); o CREATE TABLE comitou o INSERT anterior="
            f"{contratos == 1}"
        )
        assert erro is not None
        assert parcelas_vistas == 0

    def test_9_quem_chama_sem_direito_so_grava_no_modo_dono(self, esquema, sufixo, escritor, abrir_sessao, registrar):
        papel = os.environ.get("ZELO_PAPEL_CHAMADOR")
        if not papel:
            pytest.skip("defina ZELO_PAPEL_CHAMADOR (um papel sem INSERT nas tabelas) para este teste")
        contrato, parcelas = _tabelas_do_par(esquema, sufixo, escritor)
        resultados: dict[str, str | None] = {}
        for modo in ("OWNER", "CALLER"):
            procedimento = _criar_procedimento(esquema, sufixo, escritor, modo, contrato, parcelas)
            executar(escritor, f"GRANT USAGE ON SCHEMA {esquema} TO ROLE {papel}")
            executar(escritor, f"GRANT USAGE ON PROCEDURE {procedimento}(BOOLEAN, BOOLEAN) TO ROLE {papel}")
            chamador = abrir_sessao(papel)
            # Com papéis secundários ligados (o padrão do usuário), a sessão herda os direitos dos outros papéis dele,
            # e o chamador "sem INSERT" passaria a ter o do dono das tabelas: o teste só vale com eles desligados.
            executar(chamador, "USE SECONDARY ROLES NONE")
            resultados[modo] = tentar(chamador, f"CALL {procedimento}(FALSE, FALSE)")
            executar(escritor, f"TRUNCATE TABLE {contrato}")
            executar(escritor, f"TRUNCATE TABLE {parcelas}")
        registrar(
            "chamada por um papel sem INSERT nas tabelas: "
            f"modo OWNER erro={resultados['OWNER']!r}; modo CALLER erro={resultados['CALLER']!r}"
        )
        assert resultados["OWNER"] is None
        assert resultados["CALLER"] is not None

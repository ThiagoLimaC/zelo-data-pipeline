"""Teste 6 do roteiro de consistência: a soma de hash que o adaptador calcula, sobre tabelas sintéticas reais.

O valor esperado vem de um cálculo independente em Python (SHA2-256 do texto que o próprio Snowflake serializou,
primeiros 64 bits lidos como inteiro, soma), e não do SQL do adaptador. Fecha as hipóteses que o SQL assume: a
conversão hexadecimal, o limite da soma, a serialização de `OBJECT_CONSTRUCT(*)` (chaves, ordem, NULL) e a
parada da comparação quando a reprodução falha. A reexecução do mês real está em `test_reexecucao_real.py`.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from typing import Any

import pytest
from ambiente_real.apoio import escalar, executar

from zelo_pipeline.adapters.mes_fechado_snowflake import sql_soma_de_hash
from zelo_pipeline.domain.mes_fechado import Assinatura, ReproducaoDivergente, conferir_reproducao, periodo_do_mes

PERIODO = periodo_do_mes(date(2026, 11, 30))
MAIOR_SOMA_DE_38_DIGITOS = 10**38 - 1
MAIOR_HASH = 2**64 - 1


def hash_de_64_bits(texto: str) -> int:
    """Calcula o valor esperado: SHA2-256 do texto em UTF-8, primeiros 16 caracteres hexadecimais como inteiro."""
    return int(hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16], 16)


def _tabela_de_contratos(sessao: Any, nome: str) -> None:
    """Cria uma tabela sintética com texto acentuado, aspas, quebra de linha, decimal, data e NULL."""
    executar(
        sessao, f"CREATE TABLE {nome} (data_particao DATE, id NUMBER, nome STRING, valor NUMBER(12,2), obs STRING)"
    )
    executar(
        sessao,
        f"""INSERT INTO {nome} VALUES
 ('2026-11-03', 1, 'Ação e Coração', 100.50, NULL),
 ('2026-11-03', 2, 'Maria "Lu" Souza', 0.00, 'ok'),
 ('2026-11-10', 3, 'linha\\ndois', 99999999.99, 'x'),
 ('2026-11-10', 4, '', 1.10, ''),
 ('2026-11-17', 5, 'Ünï', 5, 'y'),
 ('2026-11-17', 6, 'zeta', 0.01, NULL),
 ('2026-11-24', 7, 'eta', 12.34, 'z'),
 ('2026-11-24', 8, 'teta', 56.78, 'w')""",
    )


def _textos(sessao: Any, tabela: str) -> list[str]:
    return [linha[0] for linha in executar(sessao, f"SELECT TO_JSON(OBJECT_CONSTRUCT(*)) FROM {tabela}")]


def _assinatura(sessao: Any, tabela: str) -> Assinatura:
    linhas = int(escalar(sessao, f"SELECT COUNT(*) FROM {tabela}"))
    return Assinatura(linhas, int(escalar(sessao, sql_soma_de_hash(tabela, PERIODO))))


class SomaEmSqlTest:
    def test_6_a_soma_em_sql_bate_com_o_calculo_independente_em_python(self, esquema, sufixo, escritor, registrar):
        tabela = f"{esquema}.T6A_{sufixo}"
        _tabela_de_contratos(escritor, tabela)
        textos = _textos(escritor, tabela)
        esperados = [hash_de_64_bits(t) for t in textos]
        obtido = int(escalar(escritor, sql_soma_de_hash(tabela, PERIODO)))
        registrar(f"soma em SQL={obtido}, soma em Python={sum(esperados)}; exemplo de linha serializada: {textos[0]}")
        assert any(h >= 2**63 for h in esperados), "sem hash com o bit mais alto ligado: o teste não cobre o sinal"
        assert obtido == sum(esperados)

    def test_6_limite_da_soma_cabe_em_number_38(self, esquema, sufixo, escritor, registrar):
        tabela = f"{esquema}.T6L_{sufixo}"
        linhas = 20000
        executar(
            escritor,
            f"CREATE TABLE {tabela} AS SELECT DATE '2026-11-15' AS data_particao, SEQ4() AS i "
            f"FROM TABLE(GENERATOR(ROWCOUNT => {linhas}))",
        )
        esperado = sum(hash_de_64_bits(t) for t in _textos(escritor, tabela))
        obtido = int(escalar(escritor, sql_soma_de_hash(tabela, PERIODO)))
        linhas_ate_estourar = MAIOR_SOMA_DE_38_DIGITOS // MAIOR_HASH
        registrar(
            f"{linhas} linhas somaram {obtido} ({len(str(obtido))} dígitos, acima de 2^64={obtido > MAIOR_HASH}); "
            f"o NUMBER(38) aguenta {linhas_ate_estourar} linhas no pior caso (todos os hashes no máximo de 64 bits)"
        )
        assert obtido == esperado
        assert obtido > MAIOR_HASH

    def test_6_serializacao_nao_depende_da_ordem_fisica_das_colunas(self, esquema, sufixo, escritor, registrar):
        um, outro = f"{esquema}.T6O1_{sufixo}", f"{esquema}.T6O2_{sufixo}"
        executar(escritor, f"CREATE TABLE {um} (data_particao DATE, a NUMBER, b STRING)")
        executar(escritor, f"CREATE TABLE {outro} (b STRING, data_particao DATE, a NUMBER)")
        executar(escritor, f"INSERT INTO {um} VALUES ('2026-11-03', 1, 'x')")
        executar(escritor, f"INSERT INTO {outro} VALUES ('x', '2026-11-03', 1)")
        textos = (_textos(escritor, um)[0], _textos(escritor, outro)[0])
        somas = (
            int(escalar(escritor, sql_soma_de_hash(um, PERIODO))),
            int(escalar(escritor, sql_soma_de_hash(outro, PERIODO))),
        )
        registrar(
            f"mesma linha com colunas em ordem física diferente: serializações={textos}; "
            f"somas iguais={somas[0] == somas[1]}"
        )
        assert textos[0] == textos[1]
        assert somas[0] == somas[1]

    def test_6_coluna_nula_some_da_serializacao(self, esquema, sufixo, escritor, registrar):
        tabela = f"{esquema}.T6N_{sufixo}"
        _tabela_de_contratos(escritor, tabela)
        linhas = [json.loads(t) for t in _textos(escritor, tabela)]
        com_nulo = next(linha for linha in linhas if linha.get("ID") == 1)
        registrar(f"chaves da linha com OBS nulo: {sorted(com_nulo)}; a chave OBS aparece={'OBS' in com_nulo}")
        assert "OBS" not in com_nulo
        assert "NOME" in com_nulo


class ReproducaoDivergenteTest:
    @pytest.mark.parametrize("forma", ["contratos", "quarentena"])
    def test_6_copia_identica_da_diferenca_zero_e_revisao_ou_perda_param_a_comparacao(
        self, forma, esquema, sufixo, escritor, registrar
    ):
        original, reexecucao = f"{esquema}.T6R_{sufixo}_{forma}", f"{esquema}.T6X_{sufixo}_{forma}"
        if forma == "contratos":
            _tabela_de_contratos(escritor, original)
            coluna_a_mudar, novo_valor = "valor", "valor + 0.01"
        else:
            executar(
                escritor,
                f"CREATE TABLE {original} AS SELECT DATEADD(day, SEQ4() % 9, DATE '2026-11-01') AS data_particao, "
                "SEQ4() AS id_contrato, 'cpf_formato_valido' AS regra, 'v1' AS versao_regra, "
                "CAST(NULL AS STRING) AS cpf_motivo "
                "FROM TABLE(GENERATOR(ROWCOUNT => 7))",
            )
            coluna_a_mudar, novo_valor = "versao_regra", "'v2'"
        antes = _assinatura(escritor, original)

        executar(escritor, f"CREATE TABLE {reexecucao} AS SELECT * FROM {original} ORDER BY RANDOM()")
        depois = _assinatura(escritor, reexecucao)
        assert conferir_reproducao(forma, antes, depois) == depois  # diferença zero, mesmo com outra ordem de linhas

        executar(
            escritor,
            f"UPDATE {reexecucao} SET {coluna_a_mudar} = {novo_valor} "
            f"WHERE data_particao = (SELECT MIN(data_particao) FROM {reexecucao})",
        )
        revisada = _assinatura(escritor, reexecucao)
        with pytest.raises(ReproducaoDivergente, match="soma de hash") as revisao:
            conferir_reproducao(forma, antes, revisada)

        executar(
            escritor, f"DELETE FROM {reexecucao} WHERE data_particao = (SELECT MAX(data_particao) FROM {reexecucao})"
        )
        perdida = _assinatura(escritor, reexecucao)
        with pytest.raises(ReproducaoDivergente, match="contagem") as perda:
            conferir_reproducao(forma, antes, perdida)
        registrar(f"{forma}: cópia={antes}; revisão: {revisao.value}; linha perdida: {perda.value}")

-- ti-26: tamanho XS e esquema real de contratos e parcelas contra os limites do Snowflake.
-- Roda no ZELO_TESTE, com o papel ZELO_TESTE_DBT. Só estrutura e dado sintético.
-- As colunas e os tipos vêm do dicionário das sources, source 1, sem as colunas
-- descartadas na borda (telefone, e-mail, endereço, CEP e renda) nem o CPF, que
-- chega mascarado. Mais a coluna `banco` da chave natural. NÃO inclui o identificador
-- substituto nem as colunas de versão do `int`: ver o diário da #129 (pendência).
-- O limite de colunas por tabela do Snowflake não tem número oficial lido (ADR 0017):
-- o passo 2 só mostra que a criação não falha com o esquema real.
-- Registre o resultado no ponto ti-26 da ADR 0017 (T7).

USE ROLE ZELO_TESTE_DBT;
USE WAREHOUSE ZELO_TESTE_XS;
USE SCHEMA ZELO_TESTE.VERIFICACAO;

-- 1. O warehouse é XS e suspende sozinho. Esperado: size = X-Small, auto_suspend = 60.
SHOW WAREHOUSES LIKE 'ZELO_TESTE_XS';

CREATE OR REPLACE TABLE ti26_contratos (
  banco VARCHAR, id_contrato VARCHAR, status VARCHAR,
  produto VARCHAR, id_parceiro VARCHAR, condicoes_renegociadas VARCHAR,
  data_origem DATE, valor_principal NUMBER(18,2), quantidade_parcelas NUMBER(5,0),
  taxa_juros_mensal NUMBER(9,6), saldo_devedor NUMBER(18,2), valor_atualizado NUMBER(18,2),
  receita_juros_mes NUMBER(18,2), updated_at TIMESTAMP_NTZ
);

CREATE OR REPLACE TABLE ti26_parcelas (
  banco VARCHAR, id_parcela VARCHAR, id_contrato VARCHAR, numero_parcela NUMBER(5,0),
  situacao VARCHAR, data_vencimento DATE, valor_devido NUMBER(18,2),
  updated_at TIMESTAMP_NTZ
);

-- 2. As tabelas cabem no limite de colunas. Esperado: 14 e 8 colunas, sem erro.
SELECT table_name, COUNT(*) AS colunas
FROM ZELO_TESTE.INFORMATION_SCHEMA.COLUMNS
WHERE table_schema = 'VERIFICACAO' AND table_name IN ('TI26_CONTRATOS', 'TI26_PARCELAS')
GROUP BY table_name;

-- 3. Carga sintética na escala da premissa de cargas (1,5 milhão de contratos e
-- 6 parcelas cada, cerca de 9 milhões). RANDOM com semente e datas fixas, para a
-- medição se repetir igual.
INSERT INTO ti26_contratos
SELECT 'b1', 'c-' || seq4(), 'ativo', 'p1', NULL, NULL,
       DATEADD(day, -UNIFORM(0, 1000, RANDOM(42)), DATE '2026-11-01'),
       UNIFORM(1000, 50000, RANDOM(42)), 6, 2.5, 1000, 1100, 25, TIMESTAMP_NTZ '2026-11-01 00:00:00'
FROM TABLE(GENERATOR(ROWCOUNT => 1500000));

INSERT INTO ti26_parcelas
SELECT c.banco, c.id_contrato || '-' || n.seq, c.id_contrato, n.seq, 'aberta',
       DATEADD(month, n.seq, c.data_origem), c.valor_principal / 6, TIMESTAMP_NTZ '2026-11-01 00:00:00'
FROM ti26_contratos c
JOIN (SELECT ROW_NUMBER() OVER (ORDER BY seq4()) AS seq FROM TABLE(GENERATOR(ROWCOUNT => 6))) n ON TRUE;

-- 4. A consulta típica do par (join e agregação) no XS. Anote o tempo e o
-- bytes_spilled_to_local_storage / bytes_spilled_to_remote_storage da consulta.
-- Esperado: sem derramamento (spill) e dentro do gatilho de latência da ADR 0017.
SELECT c.produto, COUNT(*) AS parcelas, SUM(p.valor_devido) AS devido
FROM ti26_contratos c JOIN ti26_parcelas p USING (id_contrato)
GROUP BY c.produto;

SELECT query_id, total_elapsed_time, bytes_spilled_to_local_storage, bytes_spilled_to_remote_storage
FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY_BY_SESSION(RESULT_LIMIT => 5))
ORDER BY start_time DESC;

-- Limpeza:
DROP TABLE IF EXISTS ti26_parcelas;
DROP TABLE IF EXISTS ti26_contratos;

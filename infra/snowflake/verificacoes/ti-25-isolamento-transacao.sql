-- ti-25: isolamento READ COMMITTED e transação entre duas tabelas nativas.
-- Roda no ZELO_TESTE, com o papel ZELO_TESTE_DBT, em DOIS casos (A e B) abertos ao mesmo tempo na mesma conta.
-- As tabelas são permanentes, como o par real da TRATADA (a VERIFICACAO é permanente).
-- Só dado sintético: nenhuma linha vem da source. Fonte:
-- https://docs.snowflake.com/en/sql-reference/transactions
-- Registre o resultado de cada passo no ponto ti-25 da ADR 0017 (T7).

-- Caso A e caso B, no começo:
USE ROLE ZELO_TESTE_DBT;
USE WAREHOUSE ZELO_TESTE_XS;
USE SCHEMA ZELO_TESTE.VERIFICACAO;

-- Caso A: prepara o par de tabelas (par contrato e parcelas, só com a chave).
CREATE OR REPLACE TABLE ti25_contrato (id_contrato VARCHAR, versao NUMBER);
CREATE OR REPLACE TABLE ti25_parcela  (id_parcela VARCHAR, id_contrato VARCHAR, versao NUMBER);

-- Teste 1. Leitura durante a transação aberta.
-- Caso A: abre a transação, grava nas duas tabelas e NÃO faz COMMIT.
BEGIN;
INSERT INTO ti25_contrato VALUES ('c-1', 1);
INSERT INTO ti25_parcela  VALUES ('p-1', 'c-1', 1), ('p-2', 'c-1', 1);

-- Caso B: lê as duas tabelas, cada uma numa instrução (o que o dbt faz).
-- Esperado em READ COMMITTED: 0 e 0, porque nada foi commitado.
SELECT COUNT(*) AS contratos FROM ti25_contrato;
SELECT COUNT(*) AS parcelas  FROM ti25_parcela;

-- Caso A: confirma.
COMMIT;

-- Caso B: repete. Esperado: 1 e 2. Uma instrução vê o que estava commitado
-- quando ela começou; entre os dois SELECT do caso B pode haver um COMMIT.
SELECT COUNT(*) AS contratos FROM ti25_contrato;
SELECT COUNT(*) AS parcelas  FROM ti25_parcela;

-- Teste 2. ROLLBACK desfaz o par inteiro.
-- Caso A:
BEGIN;
INSERT INTO ti25_contrato VALUES ('c-2', 1);
INSERT INTO ti25_parcela  VALUES ('p-3', 'c-2', 1);
ROLLBACK;

-- Caso B ou A. Esperado: 1 e 2 (nada de c-2 nem de p-3).
SELECT COUNT(*) AS contratos FROM ti25_contrato;
SELECT COUNT(*) AS parcelas  FROM ti25_parcela;

-- Teste 3. Dois SELECT separados na MESMA transação de leitura (o risco do LLD, seção 2.1).
-- Caso B: abre a transação e lê só o contrato. Esperado: 1 contrato (c-1).
BEGIN;
SELECT COUNT(*) AS contratos FROM ti25_contrato;

-- Caso A: grava o par novo e confirma.
BEGIN;
INSERT INTO ti25_contrato VALUES ('c-3', 1);
INSERT INTO ti25_parcela  VALUES ('p-4', 'c-3', 1);
COMMIT;

-- Caso B: lê as parcelas, ainda dentro da mesma transação.
-- Em READ COMMITTED, cada instrução vê o que estava commitado quando começou:
-- se vier 3 parcelas (com p-4) e o SELECT de antes deu 1 contrato, os dois SELECT
-- viram estados diferentes. Registre o valor que veio.
SELECT COUNT(*) AS parcelas FROM ti25_parcela;
COMMIT;

-- Caso B: a garantia é ler as duas tabelas na MESMA query. Esperado: 2 contratos e 3 parcelas.
SELECT COUNT(DISTINCT c.id_contrato) AS contratos, COUNT(p.id_parcela) AS parcelas
FROM ti25_contrato c LEFT JOIN ti25_parcela p USING (id_contrato);

-- Limpeza (caso A):
DROP TABLE IF EXISTS ti25_parcela;
DROP TABLE IF EXISTS ti25_contrato;

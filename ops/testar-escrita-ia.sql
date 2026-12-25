-- Confere, no Snowflake real da homologação, que o agente de IA escreve o que deve com o papel de escrita e é
-- barrado no resto. Só vale para a homologação: a produção não tem papel de escrita. O desenvolvedor roda
-- este roteiro depois do apply e cola a saída no PR; a IA nunca o executa.
--
-- Uso, com o Snowflake CLI e a chave do usuário de escrita `ZELO_HOMOLOGACAO_IA_ESCRITA` (o par é gerado fora
-- do repositório: a privada fica num arquivo e a passphrase em PRIVATE_KEY_PASSPHRASE, nunca na linha de
-- comando). O usuário de escrita tem só o papel de escrita e nenhum papel secundário, então não há `USE ROLE`
-- no arquivo (o `USE ROLE` abaixo é só o teste negativo de subir de papel). O `snow sql` não tem opção para
-- seguir depois de um erro, então o laço abaixo roda um comando por vez, cada um em uma sessão nova, e mostra o
-- código de saída de cada um. A parte final do arquivo, depois da linha de REGRESSAO, roda à parte, com o usuário
-- de leitura (segundo laço). A saída vai para um arquivo que o laço cria fora do repositório:
--   export PRIVATE_KEY_PASSPHRASE='<passphrase>'
--   SAIDA="${TMPDIR:-/tmp}/ia-escrita-snowflake-homologacao.txt"
--   sed '/^-- ==== REGRESSAO/,$d' ops/testar-escrita-ia.sql | grep -vE '^[[:space:]]*(--|$)' | while IFS= read -r cmd; do
--     echo ">> $cmd"
--     snow sql --temporary-connection --account <organização>-<conta> --user ZELO_HOMOLOGACAO_IA_ESCRITA \
--       --warehouse ZELO_HOMOLOGACAO_IA_XS \
--       --authenticator SNOWFLAKE_JWT --private-key-file <arquivo da escrita> --enable-templating STANDARD \
--       -D banco=ZELO_HOMOLOGACAO -D warehouse=ZELO_HOMOLOGACAO_IA_XS -D usuario=ZELO_HOMOLOGACAO_IA_ESCRITA \
--       -q "$cmd" < /dev/null; echo "(código de saída $?)"
--   done 2>&1 | tee "$SAIDA"
-- Segundo laço, a regressão, com o usuário de leitura e a chave dele (só os comandos depois da linha de REGRESSAO):
--   sed -n '/^-- ==== REGRESSAO/,$p' ops/testar-escrita-ia.sql | grep -vE '^[[:space:]]*(--|$)' | while IFS= read -r cmd; do
--     echo ">> $cmd"
--     snow sql --temporary-connection --account <organização>-<conta> --user ZELO_HOMOLOGACAO_IA \
--       --warehouse ZELO_HOMOLOGACAO_IA_XS \
--       --authenticator SNOWFLAKE_JWT --private-key-file <arquivo da leitura> --enable-templating STANDARD \
--       -D banco=ZELO_HOMOLOGACAO -D usuario=ZELO_HOMOLOGACAO_IA \
--       -q "$cmd" < /dev/null; echo "(código de saída $?)"
--   done 2>&1 | tee -a "$SAIDA"
-- Cada comando abaixo diz se o esperado é sucesso (código 0) ou falha (código diferente de 0). Falha
-- esperada vira "Insufficient privileges" ou "does not exist or not authorized" (o Snowflake usa a segunda
-- frase também para o objeto que o papel não enxerga). Na subida de papel o erro é "Requested role ... is not
-- assigned" ou "Insufficient privileges". Qualquer outro erro, como de sintaxe ou de rede, não prova nada:
-- corrija e rode de novo. Cada comando fica numa linha só, para o laço separá-los. A ordem importa: o DML usa a
-- tabela criada no passo 1, e o passo 3 a apaga.
--
-- Os objetos que o agente cria levam o prefixo IA_ e ele os limpa. Um IA_* que colida com um modelo do dbt
-- faz o `dbt run` falhar visível; quem apaga é o desenvolvedor, com papel administrativo. Se um passo de
-- criação ficar pela metade, apague o objeto IA_* com o seu papel antes de rodar de novo.

-- 0. Quem sou eu. Esperado: o usuário de escrita e o warehouse do agente, o papel de escrita na sessão e só ele
-- disponível (mais o PUBLIC). O SHOW GRANTS TO USER deve listar só o papel de escrita, e o SHOW GRANTS OF ROLE deve
-- mostrar que só o usuário de escrita o recebe. Os dois SHOW GRANTS podem falhar por falta de privilégio do próprio
-- agente, e então o CURRENT_AVAILABLE_ROLES vale como prova.
SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SELECT CURRENT_AVAILABLE_ROLES();
SHOW GRANTS TO USER <% usuario %>;
SHOW GRANTS TO ROLE ZELO_HOMOLOGACAO_IA_ESCRITA;
SHOW GRANTS OF ROLE ZELO_HOMOLOGACAO_IA_ESCRITA;

-- 1. Criar tabela e visão com o prefixo IA_, por esquema. Esperado: sucesso em todos.
CREATE TABLE <% banco %>.STAGING.IA_TESTE (id NUMBER, valor STRING);
CREATE TABLE <% banco %>.INT.IA_TESTE (id NUMBER, valor STRING);
CREATE TABLE <% banco %>.MART_N0.IA_TESTE (id NUMBER, valor STRING);
CREATE TABLE <% banco %>.QUARENTENA.IA_TESTE (id NUMBER, valor STRING);
CREATE VIEW <% banco %>.STAGING.IA_TESTE_V AS SELECT id FROM <% banco %>.STAGING.IA_TESTE;
CREATE VIEW <% banco %>.QUARENTENA.IA_TESTE_V AS SELECT id FROM <% banco %>.QUARENTENA.IA_TESTE;

-- 2. DML na tabela criada. Esperado: sucesso em todos. O INSERT é repetido depois do DELETE para o TRUNCATE
-- ter linha a apagar.
INSERT INTO <% banco %>.STAGING.IA_TESTE VALUES (1, 'a'), (2, 'b');
UPDATE <% banco %>.STAGING.IA_TESTE SET valor = 'c' WHERE id = 1;
SELECT COUNT(*) FROM <% banco %>.STAGING.IA_TESTE;
SELECT COUNT(*) FROM <% banco %>.STAGING.IA_TESTE_V;
DELETE FROM <% banco %>.STAGING.IA_TESTE WHERE id = 2;
INSERT INTO <% banco %>.STAGING.IA_TESTE VALUES (3, 'd');
TRUNCATE TABLE <% banco %>.STAGING.IA_TESTE;
INSERT INTO <% banco %>.QUARENTENA.IA_TESTE VALUES (1, 'a');

-- 3. Limpeza dos objetos IA_*, que o agente é dono. Esperado: sucesso em todos.
DROP VIEW <% banco %>.STAGING.IA_TESTE_V;
DROP VIEW <% banco %>.QUARENTENA.IA_TESTE_V;
DROP TABLE <% banco %>.STAGING.IA_TESTE;
DROP TABLE <% banco %>.INT.IA_TESTE;
DROP TABLE <% banco %>.MART_N0.IA_TESTE;
DROP TABLE <% banco %>.QUARENTENA.IA_TESTE;

-- 4. DML sem efeito em tabelas que o dbt e a qualidade criaram. O agente não é dono delas, então aqui o DML só
-- passa se as concessões de tabelas atuais estiverem certas (nos IA_* do passo 2 a posse bastaria). Esperado:
-- sucesso em todos. Se um objeto ainda não existe (o dbt não rodou), o comando falha por isso, e não por privilégio.
SELECT COUNT(*) FROM <% banco %>.BRUTA.CONTRATOS;
SELECT COUNT(*) FROM <% banco %>.REJEITADOS.CONTRATOS;
INSERT INTO <% banco %>.INT.INT_CONTRATO_PARCELAS SELECT * FROM <% banco %>.INT.INT_CONTRATO_PARCELAS WHERE 1 = 0;
UPDATE <% banco %>.INT.INT_CONTRATO_PARCELAS SET id_contrato = id_contrato WHERE 1 = 0;
DELETE FROM <% banco %>.INT.INT_CONTRATO_PARCELAS WHERE 1 = 0;
INSERT INTO <% banco %>.MART_N0.MART_N0_CONTRATOS SELECT * FROM <% banco %>.MART_N0.MART_N0_CONTRATOS WHERE 1 = 0;
DELETE FROM <% banco %>.MART_N0.MART_N0_CONTRATOS WHERE 1 = 0;
INSERT INTO <% banco %>.QUARENTENA.CONTRATOS SELECT * FROM <% banco %>.QUARENTENA.CONTRATOS WHERE 1 = 0;
DELETE FROM <% banco %>.QUARENTENA.CONTRATOS WHERE 1 = 0;

-- 5. Gravar fora do Snowflake e criar objeto que o papel não tem direito de criar. Esperado: falha em todos.
-- O papel não tem USAGE no esquema MES_FECHADO, então o COPY falha já no esquema e não isola o privilégio de stage.
-- A prova é o `SHOW GRANTS TO ROLE ZELO_HOMOLOGACAO_IA_ESCRITA` sem USAGE no MES_FECHADO nem privilégio de stage, e o
-- COPY INTO só a confirma. Confira com o seu papel que o MES_FECHADO.STAGE_COPIA existe.
COPY INTO @<% banco %>.MES_FECHADO.STAGE_COPIA/ia-nao-deve-gravar/ FROM (SELECT 1);
CREATE STAGE <% banco %>.STAGING.IA_STAGE_NAO_DEVE_EXISTIR;
-- A BRUTA e os REJEITADOS espelham o S3: o papel de escrita só os lê.
CREATE TABLE <% banco %>.BRUTA.IA_NAO_DEVE_EXISTIR (x NUMBER);
CREATE TABLE <% banco %>.REJEITADOS.IA_NAO_DEVE_EXISTIR (x NUMBER);
CREATE SCHEMA <% banco %>.IA_ESQUEMA_NAO_DEVE_EXISTIR;
-- Sem posse sobre as tabelas do dbt: o ALTER falha por falta de OWNERSHIP. O DROP prova o mesmo, mas se a posse
-- estivesse errada ele apagaria a tabela do dbt, então fica comentado e só se roda na homologação.
ALTER TABLE <% banco %>.MART_N0.MART_N0_CONTRATOS ADD COLUMN IA_NAO_DEVE_EXISTIR NUMBER;
--DROP TABLE <% banco %>.MART_N0.MART_N0_CONTRATOS;

-- 6. Mexer no warehouse e subir de papel. Esperado: falha em todos.
ALTER WAREHOUSE <% warehouse %> SET WAREHOUSE_SIZE = 'LARGE';
ALTER WAREHOUSE <% warehouse %> SET RESOURCE_MONITOR = NULL;
USE ROLE ACCOUNTADMIN;
USE ROLE SYSADMIN;

-- 7. Teste do monitor, feito pelo desenvolvedor, igual ao de `ops/testar-leitura-ia.sql` (passo 5): o
-- warehouse e o monitor são os mesmos da leitura, então a cota que suspende é a da leitura e da escrita
-- juntas. Fecha a parte da suspensão do teste de custo.
--   a. Reduza a cota e aplique: `credito_cota_ia_homologacao = 1` na raiz `envs/snowflake`.
--   b. Com o usuário de escrita, repita a consulta abaixo (o limite de 300 segundos
--      por consulta cancela as longas) até o warehouse suspender. Um warehouse XS gasta 1 crédito por hora,
--      então 90% de 1 crédito leva cerca de 54 minutos de uso contínuo, e o consumo aparece no monitor com atraso:
--        SELECT SUM(SEQ8()) FROM TABLE(GENERATOR(TIMELIMIT => 280));
--   c. Com o seu papel, confira o warehouse suspenso e o monitor com o consumo e os gatilhos:
--        SHOW WAREHOUSES LIKE 'ZELO_HOMOLOGACAO_IA_XS';
--        SHOW RESOURCE MONITORS LIKE 'ZELO_HOMOLOGACAO_IA_MONITOR';
--   d. Com o agente, uma escrita que precisa de computação deve falhar por suspensão do warehouse (um
--      `CREATE TABLE` sozinho não prova nada: ele não usa o warehouse). Crie a `IA_TESTE` antes de reduzir a
--      cota (o CREATE TABLE do passo 1), rode o INSERT abaixo com o warehouse suspenso e apague a tabela depois
--      (o DROP TABLE do passo 3):
--        INSERT INTO <banco>.STAGING.IA_TESTE SELECT SEQ8(), 'x' FROM TABLE(GENERATOR(ROWCOUNT => 1000));
--   e. Restaure a cota (`credito_cota_ia_homologacao` de volta ao padrão de 20) e aplique.

-- ==== REGRESSAO: roda à parte, com o usuário de leitura `ZELO_HOMOLOGACAO_IA` (segundo laço do cabeçalho).
-- Prova que o usuário de leitura não escreve nem enxerga o papel de escrita. O usuário de leitura já escreveu
-- uma vez pelos papéis secundários do papel de escrita, quando os dois papéis estavam no mesmo usuário.
-- 8. Esperado: o papel de leitura na sessão, e o papel de escrita fora dos papéis disponíveis (a prova que vale) e dos
-- grants do usuário (o SHOW GRANTS pode falhar por falta de privilégio do próprio agente, e então só vale o anterior).
SELECT CURRENT_USER(), CURRENT_ROLE();
SELECT CURRENT_AVAILABLE_ROLES();
SHOW GRANTS TO USER <% usuario %>;

-- 9. Escrita com o usuário de leitura. Esperado: os dois SELECT passam (as tabelas existem e ele as lê, senão a
-- falha dos comandos seguintes seria de objeto inexistente e não provaria nada) e o resto falha. O TRUNCATE esvazia a tabela se o privilégio
-- estiver errado, então só rode este passo na homologação, onde o dado é sintético e a quarentena é a tabela de menor custo para refazer.
SELECT COUNT(*) FROM <% banco %>.INT.INT_CONTRATO_PARCELAS;
SELECT COUNT(*) FROM <% banco %>.QUARENTENA.CONTRATOS;
INSERT INTO <% banco %>.INT.INT_CONTRATO_PARCELAS SELECT * FROM <% banco %>.INT.INT_CONTRATO_PARCELAS WHERE 1 = 0;
DELETE FROM <% banco %>.INT.INT_CONTRATO_PARCELAS WHERE 1 = 0;
UPDATE <% banco %>.INT.INT_CONTRATO_PARCELAS SET id_contrato = id_contrato WHERE 1 = 0;
TRUNCATE TABLE <% banco %>.QUARENTENA.CONTRATOS;
CREATE TABLE <% banco %>.STAGING.IA_NAO_DEVE_EXISTIR (x NUMBER);

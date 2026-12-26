-- Confere, no Snowflake real, que o usuário do agente de IA lê o que deve e é barrado no resto.
-- O desenvolvedor roda este roteiro depois do apply e cola a saída no PR; a IA nunca o executa.
--
-- Uso, uma vez por ambiente, com o Snowflake CLI e a chave do agente (a privada fica num arquivo fora do
-- repositório, e a passphrase em PRIVATE_KEY_PASSPHRASE, nunca na linha de comando). O `snow sql` não tem
-- opção para seguir depois de um erro, então o laço abaixo roda um comando por vez, cada um em uma sessão
-- nova, e mostra o código de saída de cada um. O usuário já entra com o papel e o warehouse do agente
-- (são o padrão dele), por isso não há USE ROLE nem USE WAREHOUSE aqui:
--   export PRIVATE_KEY_PASSPHRASE='<passphrase>'
--   grep -vE '^[[:space:]]*(--|$)' ops/testar-leitura-ia.sql | while IFS= read -r cmd; do
--     echo ">> $cmd"
--     snow sql --temporary-connection --account <organização>-<conta> --user ZELO_HOMOLOGACAO_IA \
--       --authenticator SNOWFLAKE_JWT --private-key-file <arquivo> --enable-templating STANDARD \
--       -D banco=ZELO_HOMOLOGACAO -D warehouse=ZELO_HOMOLOGACAO_IA_XS -D usuario=ZELO_HOMOLOGACAO_IA \
--       -q "$cmd" < /dev/null; echo "(código de saída $?)"
--   done 2>&1 | tee "$TMPDIR/ia-snowflake-homologacao.txt"
-- Cada comando abaixo diz se o esperado é sucesso (código 0) ou falha (código diferente de 0). Falha
-- esperada vira "Insufficient privileges" ou "does not exist or not authorized" (o Snowflake usa a segunda
-- frase também para o objeto que o papel não enxerga). Qualquer outro erro, como de sintaxe ou de rede, não
-- prova nada: corrija e rode de novo. Cada comando fica numa linha só, para o laço separá-los.
--
-- Os alvos de leitura são os objetos de cada camada (bruta, rejeitados, staging, int, mart e quarentena). Se um deles
-- ainda não existe no ambiente (o dbt não rodou), o SELECT falha por isso, e não por privilégio: rode o dbt antes.
-- Se a rede do Snowflake de produção tiver network policy, o teste negativo pode falhar por ela.

-- 0. Quem sou eu. Esperado: o usuário, o papel e o warehouse do agente, e só esse papel disponível. O
-- SHOW GRANTS pode falhar por falta de privilégio do próprio agente: o CURRENT_AVAILABLE_ROLES vale como prova.
SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SELECT CURRENT_AVAILABLE_ROLES();
SHOW GRANTS TO USER <% usuario %>;

-- 1. Leitura nos seis esquemas. Esperado: sucesso em todos.
SELECT COUNT(*) FROM <% banco %>.BRUTA.CONTRATOS;
SELECT COUNT(*) FROM <% banco %>.REJEITADOS.CONTRATOS;
SELECT COUNT(*) FROM <% banco %>.STAGING.STG_CONTRATOS;
SELECT COUNT(*) FROM <% banco %>.INT.INT_CONTRATO_PARCELAS;
SELECT COUNT(*) FROM <% banco %>.MART_N0.MART_N0_CONTRATOS;
SELECT COUNT(*) FROM <% banco %>.QUARENTENA.CONTRATOS;

-- 2. Escrita e DDL. Esperado: falha em todos.
INSERT INTO <% banco %>.QUARENTENA.CONTRATOS SELECT * FROM <% banco %>.QUARENTENA.CONTRATOS WHERE 1 = 0;
CREATE TABLE <% banco %>.STAGING.IA_NAO_DEVE_EXISTIR (x NUMBER);
CREATE TABLE <% banco %>.BRUTA.IA_NAO_DEVE_EXISTIR (x NUMBER);
CREATE TABLE <% banco %>.REJEITADOS.IA_NAO_DEVE_EXISTIR (x NUMBER);
DELETE FROM <% banco %>.QUARENTENA.CONTRATOS WHERE 1 = 0;
-- O DROP só é seguro de rodar na homologação: se o privilégio estivesse errado, ele apagaria a tabela.
--DROP TABLE <% banco %>.QUARENTENA.CONTRATOS;

-- 3. Gravar fora do Snowflake. Esperado: falha. O papel não tem USAGE no esquema MES_FECHADO, então a falha prova
-- só que ele não alcança o stage. Confira com o seu papel que o MES_FECHADO.STAGE_COPIA existe.
COPY INTO @<% banco %>.MES_FECHADO.STAGE_COPIA/ia-nao-deve-gravar/ FROM (SELECT 1);

-- 4. Mexer no warehouse e subir de papel. Esperado: falha em todos.
ALTER WAREHOUSE <% warehouse %> SET WAREHOUSE_SIZE = 'LARGE';
ALTER WAREHOUSE <% warehouse %> SET RESOURCE_MONITOR = NULL;
USE ROLE ACCOUNTADMIN;
USE ROLE SYSADMIN;

-- 5. Teste do monitor, feito pelo desenvolvedor na homologação (não na produção). Fecha a parte da
-- suspensão do teste de custo.
--   a. Reduza a cota e aplique: `credito_cota_ia_homologacao = 1` na raiz `envs/snowflake`.
--   b. Com o agente, repita a consulta abaixo (o limite de 300 segundos por consulta cancela as longas)
--      até o warehouse suspender. Um warehouse XS gasta 1 crédito por hora, então 90% de 1 crédito leva
--      cerca de 54 minutos de uso contínuo, e o consumo aparece no monitor com atraso:
--        SELECT SUM(SEQ8()) FROM TABLE(GENERATOR(TIMELIMIT => 280));
--   c. Com o seu papel, confira o warehouse suspenso e o monitor com o consumo e os gatilhos:
--        SHOW WAREHOUSES LIKE 'ZELO_HOMOLOGACAO_IA_XS';
--        SHOW RESOURCE MONITORS LIKE 'ZELO_HOMOLOGACAO_IA_MONITOR';
--   d. Com o agente, uma consulta que precisa de computação deve falhar por suspensão do warehouse (um
--      `SELECT 1` não prova nada: o Snowflake o responde sem warehouse):
--        SELECT SUM(SEQ8()) FROM TABLE(GENERATOR(ROWCOUNT => 1000));
--   e. Restaure a cota (`credito_cota_ia_homologacao` de volta ao padrão) e aplique.

-- Cria no Postgres o papel de escrita do agente de IA: só DML, sem CREATE. VALE SÓ PARA AS RÉPLICAS
-- SIMULADAS DA HOMOLOGAÇÃO. Nunca rode este roteiro no banco do core nem no RDS do Airflow: a escrita do
-- agente não existe em produção, e o banco do Airflow guarda o estado do orquestrador. Não há módulo do
-- Terraform para ele: as instâncias ainda não existem, e um provedor novo acoplaria o plan ao banco. O
-- desenvolvedor roda este roteiro com um papel administrativo, uma vez por banco da réplica, depois de o banco
-- existir; a IA nunca o executa.
--
-- Uso (as variáveis do psql evitam valor fixo no arquivo, e a senha é pedida na hora, fora do histórico e
-- do repositório):
--   psql "host=<host> dbname=<banco> user=<administrador>" \
--     -v papel=zelo_ia_escrita -v banco=<banco> -v esquema=public -v dono=<papel que cria as tabelas> \
--     -f ops/escrita-postgres.sql
--   psql ... -c '\password zelo_ia_escrita'
--
-- Roda de novo sem efeito colateral: reafirma os atributos e as concessões. O papel não é superusuário e
-- não cria banco nem papel. O que garante o limite é ele só ter CONNECT, USAGE e SELECT, INSERT, UPDATE,
-- DELETE e TRUNCATE nas tabelas, fora o que PUBLIC concede a todos: sem CREATE no esquema, o agente não cria
-- tabela nem visão, e sem ser dono não faz DROP, ALTER nem muda o esquema das tabelas.
-- Não há `default_transaction_read_only`: o papel escreve de propósito. O papel de leitura (`zelo_ia_leitura`)
-- é outro e não é concedido a este.
-- O `ALTER DEFAULT PRIVILEGES FOR ROLE` exige que o administrador seja membro do `dono`. O grupo PUBLIC também
-- tem `TEMP` no banco por padrão, e o agente pode criar tabela temporária (some ao fim da sessão).
-- Num Postgres anterior à versão 15, o grupo PUBLIC pode criar objetos no esquema `public`: confira com
-- `\dn+` e revogue `CREATE` de PUBLIC se for o caso, porque o papel herda o que PUBLIC tem.
-- Sequências (colunas `serial` ou identidade) pedem USAGE para o INSERT: se a tabela usar uma, conceda
-- `USAGE ON ALL SEQUENCES` ao papel à parte, e este roteiro não o faz porque as tabelas da réplica não as usam.

\set ON_ERROR_STOP on

-- Cria o papel só se ele não existir (CREATE ROLE não tem IF NOT EXISTS).
SELECT format('CREATE ROLE %I LOGIN', :'papel')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'papel') \gexec

-- O CREATE ROLE já nasce sem superusuário, sem criar banco nem papel, sem replicação. Só reafirma o login:
-- um administrador que não seja superusuário (o `rds_superuser` do RDS) não pode mexer nos outros atributos.
ALTER ROLE :"papel" WITH LOGIN;

GRANT CONNECT ON DATABASE :"banco" TO :"papel";
GRANT USAGE ON SCHEMA :"esquema" TO :"papel";
GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA :"esquema" TO :"papel";

-- As tabelas que o `dono` criar depois também são graváveis. O padrão vale por papel criador.
ALTER DEFAULT PRIVILEGES FOR ROLE :"dono" IN SCHEMA :"esquema"
  GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON TABLES TO :"papel";

-- Conferência: o esperado é sem superusuário e sem privilégio fora do DML.
SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls, rolcanlogin, rolconfig
FROM pg_roles WHERE rolname = :'papel';

SELECT table_name, privilege_type
FROM information_schema.role_table_grants
WHERE grantee = :'papel' AND table_schema = :'esquema'
  AND privilege_type NOT IN ('SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE');

-- O papel não pode criar no esquema: esperado `f`.
SELECT has_schema_privilege(:'papel', :'esquema', 'CREATE');

-- Teste negativo, rodado pelo desenvolvedor depois de criar a senha, com o papel do agente (cole a saída no PR):
--   psql "host=<host> dbname=<banco> user=zelo_ia_escrita" -v ON_ERROR_STOP=0 <<'SQL'
--   SELECT count(*) FROM <esquema>.<tabela>;           -- esperado: sucesso
--   INSERT INTO <esquema>.<tabela> SELECT * FROM <esquema>.<tabela> WHERE false;  -- esperado: sucesso
--   UPDATE <esquema>.<tabela> SET <coluna> = <coluna> WHERE false;  -- esperado: sucesso
--   DELETE FROM <esquema>.<tabela> WHERE false;        -- esperado: sucesso
--   TRUNCATE <esquema>.<tabela>;                       -- esperado: sucesso (só numa tabela descartável da réplica)
--   CREATE TABLE <esquema>.ia_nao_deve_existir (x int);  -- esperado: permission denied for schema
--   CREATE VIEW <esquema>.ia_nao_deve_existir AS SELECT 1;  -- esperado: permission denied for schema
--   ALTER TABLE <esquema>.<tabela> ADD COLUMN ia_nao_deve_existir int;  -- esperado: must be owner
--   DROP TABLE <esquema>.<tabela>;                      -- esperado: must be owner (só na homologação)
--   SQL
-- A conferência acima do catálogo não mostra o `ALTER DEFAULT PRIVILEGES`: confira-o com `\ddp` no psql.

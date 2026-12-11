-- Cria no Postgres o papel só de leitura do agente de IA. Não há módulo do Terraform para ele: as
-- instâncias ainda não existem, e um provedor novo acoplaria o plan ao banco. O desenvolvedor roda este
-- roteiro com um papel administrativo, uma vez por banco, depois de o banco existir; a IA nunca o executa.
--
-- Uso (as variáveis do psql evitam valor fixo no arquivo, e a senha é pedida na hora, fora do histórico e
-- do repositório):
--   psql "host=<host> dbname=<banco> user=<administrador>" \
--     -v papel=zelo_ia_leitura -v banco=<banco> -v esquema=public -v dono=<papel que cria as tabelas> \
--     -f ops/leitura-postgres.sql
--   psql ... -c '\password zelo_ia_leitura'
--
-- Roda de novo sem efeito colateral: reafirma os atributos e as concessões. O papel não é superusuário e
-- não cria banco nem papel. `default_transaction_read_only = on` é só uma trava de conveniência: o
-- usuário pode desfazê-la com `SET`, e o que garante a leitura é ele só ter CONNECT, USAGE e SELECT, fora o que PUBLIC concede a todos.
-- O `ALTER DEFAULT PRIVILEGES FOR ROLE` exige que o administrador seja membro do `dono`. O grupo PUBLIC também
-- tem `TEMP` no banco por padrão, e o agente pode criar tabela temporária (some ao fim da sessão).
-- Num Postgres anterior à versão 15, o grupo PUBLIC pode criar objetos no esquema `public`: confira com
-- `\dn+` e revogue `CREATE` de PUBLIC se for o caso, porque o papel herda o que PUBLIC tem.

\set ON_ERROR_STOP on

-- Cria o papel só se ele não existir (CREATE ROLE não tem IF NOT EXISTS).
SELECT format('CREATE ROLE %I LOGIN', :'papel')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'papel') \gexec

-- O CREATE ROLE já nasce sem superusuário, sem criar banco nem papel, sem replicação. Só reafirma o login:
-- um administrador que não seja superusuário (o `rds_superuser` do RDS) não pode mexer nos outros atributos.
ALTER ROLE :"papel" WITH LOGIN;
ALTER ROLE :"papel" SET default_transaction_read_only = on;

GRANT CONNECT ON DATABASE :"banco" TO :"papel";
GRANT USAGE ON SCHEMA :"esquema" TO :"papel";
GRANT SELECT ON ALL TABLES IN SCHEMA :"esquema" TO :"papel";

-- As tabelas que o `dono` criar depois também são legíveis. O padrão vale por papel criador.
ALTER DEFAULT PRIVILEGES FOR ROLE :"dono" IN SCHEMA :"esquema" GRANT SELECT ON TABLES TO :"papel";

-- Conferência: o esperado é sem superusuário, só leitura por padrão e sem nenhum privilégio de escrita.
SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls, rolcanlogin, rolconfig
FROM pg_roles WHERE rolname = :'papel';

SELECT table_name, privilege_type
FROM information_schema.role_table_grants
WHERE grantee = :'papel' AND table_schema = :'esquema' AND privilege_type <> 'SELECT';

-- Teste negativo, rodado pelo desenvolvedor depois de criar a senha, com o papel do agente (cole a saída no PR):
--   psql "host=<host> dbname=<banco> user=zelo_ia_leitura" -v ON_ERROR_STOP=0 <<'SQL'
--   SELECT count(*) FROM <esquema>.<tabela>;           -- esperado: sucesso
--   INSERT INTO <esquema>.<tabela> SELECT * FROM <esquema>.<tabela> WHERE false;  -- esperado: permission denied
--   CREATE TABLE <esquema>.ia_nao_deve_existir (x int);  -- esperado: permission denied for schema
--   DROP TABLE <esquema>.<tabela>;                      -- esperado: must be owner (só na homologação)
--   SET default_transaction_read_only = off; INSERT INTO <esquema>.<tabela> SELECT * FROM <esquema>.<tabela> WHERE false;  -- esperado: permission denied
--   SQL
-- A conferência acima do catálogo não mostra o `ALTER DEFAULT PRIVILEGES`: confira-o com `\ddp` no psql.

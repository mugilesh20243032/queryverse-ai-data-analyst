#!/bin/bash
# Standalone mode only (docker-compose.standalone.yml): the same roles ai-platform-infra creates for this project.
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<-SQL
  CREATE ROLE analyst_ro LOGIN PASSWORD '${ANALYST_RO_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
  ALTER ROLE analyst_ro SET default_transaction_read_only = on;
  ALTER ROLE analyst_ro SET statement_timeout = '5s';
  ALTER ROLE analyst_ro SET idle_in_transaction_session_timeout = '10s';
SQL
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname analyst <<-SQL
  GRANT CONNECT ON DATABASE analyst TO analyst_ro;
  CREATE SCHEMA retail AUTHORIZATION analyst_app;
  GRANT USAGE ON SCHEMA retail TO analyst_ro;
  ALTER DEFAULT PRIVILEGES FOR ROLE analyst_app IN SCHEMA retail GRANT SELECT ON TABLES TO analyst_ro;
SQL

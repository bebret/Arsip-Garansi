#!/bin/sh
# Dijalankan sekali oleh entrypoint postgres sebagai POSTGRES_USER (app_owner).
# Tugasnya: siapkan ekstensi, schema public, dan role runtime app_user.
set -e

: "${APP_DB_PASSWORD:?APP_DB_PASSWORD wajib diisi di .env}"

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
  CREATE EXTENSION IF NOT EXISTS vector;
  CREATE EXTENSION IF NOT EXISTS pgcrypto;

  DO \$\$
  BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_user') THEN
      CREATE ROLE app_user LOGIN PASSWORD '${APP_DB_PASSWORD}';
    ELSE
      ALTER ROLE app_user LOGIN PASSWORD '${APP_DB_PASSWORD}';
    END IF;
  END
  \$\$;

  ALTER ROLE app_user NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
  GRANT USAGE ON SCHEMA public TO app_user;
EOSQL

echo "[init] app_user siap, ekstensi vector tersedia"

#!/usr/bin/env bash
set -euo pipefail

extra_dbs="${POSTGRES_EXTRA_DBS:-}"
[ -z "$extra_dbs" ] && exit 0

IFS=',' read -ra dbs <<< "$extra_dbs"
for db in "${dbs[@]}"; do
  db="$(echo "$db" | tr -d '[:space:]')"
  [ -z "$db" ] && continue
  [ "$db" = "$POSTGRES_DB" ] && continue
  echo "initdb: creating database '$db'"
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-SQL
    SELECT 'CREATE DATABASE "$db" OWNER "$POSTGRES_USER"'
    WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '$db')\gexec
SQL
done

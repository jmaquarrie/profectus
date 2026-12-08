#!/usr/bin/env bash
# One-off: install Postgres 16 + pgvector natively on Debian (12 or 13) from the
# official PGDG apt repository, and create the profectus role and databases.
# Used for both development and the LXC install. Run as root. Safe to re-run.
# Env: PROFECTUS_DB_PASSWORD (default "profectus": dev only!), PROFECTUS_DATABASES.
set -euo pipefail

DB_USER="${PROFECTUS_DB_USER:-profectus}"
DB_PASS="${PROFECTUS_DB_PASSWORD:-profectus}"
DATABASES="${PROFECTUS_DATABASES:-profectus profectus_test}"

if ! dpkg -s postgresql-16 >/dev/null 2>&1; then
  apt-get update
  apt-get install -y curl ca-certificates gnupg lsb-release
  install -d /usr/share/postgresql-common/pgdg
  curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc \
    -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc
  echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt $(lsb_release -cs)-pgdg main" \
    > /etc/apt/sources.list.d/pgdg.list
  apt-get update
  apt-get install -y postgresql-16 postgresql-16-pgvector
fi

systemctl enable --now postgresql

sudo -u postgres psql -v ON_ERROR_STOP=1 <<SQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '${DB_USER}') THEN
    CREATE ROLE ${DB_USER} LOGIN PASSWORD '${DB_PASS}';
  END IF;
END \$\$;
SQL

for db in ${DATABASES}; do
  if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='${db}'" | grep -q 1; then
    sudo -u postgres createdb -O "${DB_USER}" "${db}"
  fi
  # pgvector must be created by a superuser; the app role then just uses it.
  sudo -u postgres psql -d "${db}" -c "CREATE EXTENSION IF NOT EXISTS vector;"
done

echo "Postgres ready. DATABASE_URL=postgresql+psycopg://${DB_USER}:${DB_PASS}@127.0.0.1:5432/profectus"

#!/usr/bin/env bash
# Run PostgreSQL 17 from Debian's official packages inside a user prefix, without root or Docker.
# Useful on hosts where Docker is unavailable. Produces a cluster on 127.0.0.1:5433 and databases
# medlattice / medlattice_test. Idempotent: safe to re-run.
set -euo pipefail

PGROOT="${PGROOT:-$HOME/.local/pg}"
PGPORT="${PGPORT:-5433}"
PGBIN="$PGROOT/root/usr/lib/postgresql/17/bin"
export LD_LIBRARY_PATH="$PGROOT/root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

if [ ! -x "$PGBIN/postgres" ]; then
  mkdir -p "$PGROOT/debs" "$PGROOT/root"
  ( cd "$PGROOT/debs" && apt-get download postgresql-17 postgresql-client-17 libpq5 postgresql-common libllvm19 libicu76 )
  for deb in "$PGROOT"/debs/*.deb; do dpkg -x "$deb" "$PGROOT/root"; done
fi

if [ ! -d "$PGROOT/data" ]; then
  "$PGBIN/initdb" -D "$PGROOT/data" -U postgres --auth=trust -E UTF8 --locale=C.UTF-8
fi

"$PGBIN/pg_ctl" -D "$PGROOT/data" -l "$PGROOT/server.log" status >/dev/null 2>&1 || \
  "$PGBIN/pg_ctl" -D "$PGROOT/data" -l "$PGROOT/server.log" \
    -o "-p $PGPORT -c listen_addresses=127.0.0.1 -c unix_socket_directories=$PGROOT" start

for i in $(seq 1 20); do
  "$PGBIN/pg_isready" -h 127.0.0.1 -p "$PGPORT" >/dev/null 2>&1 && break
  sleep 1
done

PSQL="$PGBIN/psql -h 127.0.0.1 -p $PGPORT -U postgres -v ON_ERROR_STOP=1 -tA"
for db in medlattice medlattice_test; do
  $PSQL -c "SELECT 1 FROM pg_database WHERE datname='$db'" | grep -q 1 || $PSQL -c "CREATE DATABASE $db"
done

echo "PostgreSQL ready: postgresql://postgres@127.0.0.1:$PGPORT/medlattice"
echo "Test database:   postgresql://postgres@127.0.0.1:$PGPORT/medlattice_test"

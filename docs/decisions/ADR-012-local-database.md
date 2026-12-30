# ADR-012 — Local database runtime without Docker; Docker verification status

**Status:** Noted

## Reference setup

The documented reference setup is Docker Compose with three services (`web`, `api`, `postgres`) defined in
`docker-compose.yml`. It is the reproduction path described in the README.

## Development sandbox used to produce the evidence records

The implementation sandbox provides no Docker daemon and no root access. To execute integration, API and
end-to-end tests against the real PostgreSQL engine, Debian's official `postgresql-17` packages
(17.12) were downloaded with `apt-get download` and unpacked without installation into a user prefix.
The cluster runs on `127.0.0.1:5433`. `scripts/dev/postgres_rootless.sh` reproduces this procedure on any
Debian 13 based Linux without root.

## Consequence for claims

Docker image builds and the Compose stack were **not executed** in the sandbox. Their verification status
is recorded as `NOT RUN` in the evidence records until they are executed on a Docker-capable machine.
All database-dependent evidence (schema, constraints, transactions, API, E2E, performance) was produced
against the rootless PostgreSQL 17.12 cluster.

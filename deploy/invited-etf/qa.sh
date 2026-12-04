#!/usr/bin/env bash
# Hosted workspace-tests has already built the Rust binary and started this disposable PG18 service.
set -euo pipefail
test "${GITHUB_ACTIONS:-}" = true
test "${LAGRANGE_QA_DB_PORT:-}" = 55438
project=(docker compose -f deploy/qa/qa-db.compose.yml)
psql_qa=("${project[@]}" exec -T qa-db psql -X -v ON_ERROR_STOP=1 -U postgres)
"${psql_qa[@]}" -d postgres < tests/integration/migration-contract/role-bootstrap.sql
# CREATE fails on collision. The workspace job owns and removes the whole QA container.
"${psql_qa[@]}" -d postgres -c 'CREATE DATABASE lagrange_invited_synthetic OWNER migration_owner'
"${psql_qa[@]}" -d lagrange_invited_synthetic < tests/integration/migration-contract/bootstrap.sql

qa_url() { printf 'postgres://%s:lagrange@127.0.0.1:55438/lagrange_invited_synthetic' "$1"; }
export INVITED_ETF_QA=1
INVITED_ETF_QA_DATABASE_URL=$(qa_url app)
INVITED_ETF_QA_ADMIN_DATABASE_URL=$(qa_url admin)
INVITED_ETF_QA_AUDIT_DATABASE_URL=$(qa_url audit_writer)
INVITED_ETF_QA_WORKER_DATABASE_URL=$(qa_url worker)
INVITED_ETF_QA_MIGRATION_DATABASE_URL=$(qa_url migration_owner)
export INVITED_ETF_QA_DATABASE_URL INVITED_ETF_QA_ADMIN_DATABASE_URL INVITED_ETF_QA_AUDIT_DATABASE_URL
export INVITED_ETF_QA_WORKER_DATABASE_URL INVITED_ETF_QA_MIGRATION_DATABASE_URL
cargo test --locked -p api-server --lib synthetic_member_mode
cargo test --locked -p api-server --test http_invited_etf -- --nocapture
# Verify rollback and a repeat installation on the database this job just created.
qa_db=$("${project[@]}" ps -q qa-db)
qa_pg_image=$(docker inspect --format '{{.Image}}' "$qa_db")
fixture_password=$(mktemp)
trap 'rm -f -- "$fixture_password"' EXIT
printf '%s' lagrange > "$fixture_password"
# The disposable PG18 image runs as UID 999 and the fixture value is public.
chmod 0444 "$fixture_password"
install_member_schema() {
    docker run --rm --read-only --user 999:999 --network "container:$qa_db" \
        -v "$PWD/deploy/invited-etf:/opt/invited:ro" \
        -v "$fixture_password:/run/secrets/db_migration_owner_password:ro" \
        -e DB_NAME=lagrange_invited_synthetic -e DB_HOST=postgres -e PGHOSTADDR=127.0.0.1 \
        "$qa_pg_image" /bin/sh /opt/invited/install-schema.sh
}
rollback_member_schema() {
    "${project[@]}" exec -T qa-db psql -X -v ON_ERROR_STOP=1 -U migration_owner -d lagrange_invited_synthetic \
        --single-transaction -f - < deploy/invited-etf/migrations/0001_member_research.down.sql
}
rollback_member_schema
install_member_schema
rollback_member_schema
install_member_schema
install_member_schema
cargo build --locked -p api-server --bin api-server
nt/.venv/bin/python deploy/invited-etf/qa-flow.py

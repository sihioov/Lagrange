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
cargo test --locked -p api-server --test http_invited_etf -- --nocapture
cargo build --locked -p api-server --bin api-server
nt/.venv/bin/python deploy/invited-etf/qa-flow.py

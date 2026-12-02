#!/bin/sh
# The standard SQLx ledger remains owned by db-migrate. This schema is installed only here.
set -eu
test "${DB_NAME:-}" = lagrange_invited_synthetic
test "${DB_HOST:-}" = postgres
PGPASSWORD=$(cat /run/secrets/db_migration_owner_password)
export PGPASSWORD
export PGHOST="$DB_HOST" PGUSER=migration_owner PGDATABASE="$DB_NAME"
if [ "$#" -gt 0 ]; then
    if [ "$1" = first-owner ]; then
        test "$#" -eq 1
        test -t 0
        trial_domain=${TRIAL_AUTH0_DOMAIN#https://}
        exec psql -X -v ON_ERROR_STOP=1 -v issuer="https://${trial_domain%/}/" -f /opt/invited/first-owner.sql
    fi
    case "$1" in grant|revoke) ;; *) exit 2 ;; esac
    test "$#" -eq 4
    exec psql -X -v ON_ERROR_STOP=1 -v operation="$1" -v slot="$2" -v member_id="$3" -v owner_id="$4" -f /opt/invited/seat.sql
fi
schema=/opt/invited/migrations/0001_member_research.up.sql
digest=$(sha256sum "$schema" | cut -d ' ' -f1)
exec psql -X -v ON_ERROR_STOP=1 -v digest="$digest" <<'SQL'
BEGIN;
SELECT pg_advisory_xact_lock(190345720, 1);
CREATE TABLE IF NOT EXISTS public.invited_etf_schema_versions (
    version integer PRIMARY KEY,
    sha256 text NOT NULL CHECK (sha256 ~ '^[a-f0-9]{64}$')
);
SELECT NOT EXISTS (SELECT FROM public.invited_etf_schema_versions) AS fresh,
       EXISTS (SELECT FROM public.invited_etf_schema_versions WHERE version=1 AND sha256=:'digest')
       AND NOT EXISTS (SELECT FROM public.invited_etf_schema_versions WHERE version <> 1) AS matches
\gset
\if :fresh
    \i /opt/invited/migrations/0001_member_research.up.sql
    INSERT INTO public.invited_etf_schema_versions VALUES (1, :'digest');
\elif :matches
    \echo 'Member schema is current'
\else
    DO $$ BEGIN RAISE EXCEPTION 'Invited schema version or checksum mismatch'; END $$;
\endif
COMMIT;
SQL

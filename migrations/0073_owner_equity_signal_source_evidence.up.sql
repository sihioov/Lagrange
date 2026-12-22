-- Preserve the source version and display name beside the canonical V2
-- factor snapshot. Both columns remain nullable for rows written by older
-- workers and readers during migration rollout.
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

ALTER TABLE public.owner_equity_signal_snapshots
    ADD COLUMN factor_version text;
ALTER TABLE public.owner_equity_signal_snapshot_rows
    ADD COLUMN display_name text;

-- These additions preserve the existing column-level INSERT grants. Old
-- writers can omit the nullable columns; only the V2 worker can write them.
GRANT INSERT (factor_version)
    ON TABLE public.owner_equity_signal_snapshots TO worker;
GRANT INSERT (display_name)
    ON TABLE public.owner_equity_signal_snapshot_rows TO worker;

CREATE FUNCTION public.owner_equity_signal_snapshot_factor_version_guard()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $factor_version_guard$
BEGIN
    IF NEW.factor_version IS DISTINCT FROM OLD.factor_version THEN
        RAISE EXCEPTION 'owner equity signal snapshot factor version is immutable'
            USING ERRCODE = '42501';
    END IF;
    RETURN NEW;
END
$factor_version_guard$;

ALTER FUNCTION public.owner_equity_signal_snapshot_factor_version_guard()
    OWNER TO migration_owner;
REVOKE ALL ON FUNCTION public.owner_equity_signal_snapshot_factor_version_guard()
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;

CREATE TRIGGER owner_equity_signal_snapshot_factor_version_immutable
    BEFORE UPDATE OF factor_version
    ON public.owner_equity_signal_snapshots
    FOR EACH ROW
    EXECUTE FUNCTION public.owner_equity_signal_snapshot_factor_version_guard();

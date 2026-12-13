SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

LOCK TABLE
    public.owner_equity_signal_snapshot_rows,
    public.owner_equity_signal_snapshots
IN ACCESS EXCLUSIVE MODE;

-- FORCE RLS hides tenant rows from an unscoped migration connection. The
-- exclusive locks make this temporary inspection complete; a raised
-- exception rolls the RLS changes back with the migration transaction.
ALTER TABLE public.owner_equity_signal_snapshot_rows
    NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_signal_snapshots
    NO FORCE ROW LEVEL SECURITY;

DO $rollback_guard$
BEGIN
    IF EXISTS (
        SELECT 1
          FROM public.owner_equity_signal_snapshots
         WHERE factor_version IS NOT NULL
    ) OR EXISTS (
        SELECT 1
          FROM public.owner_equity_signal_snapshot_rows
         WHERE display_name IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'owner equity snapshot rollback would discard source evidence'
            USING ERRCODE = '55000';
    END IF;
END
$rollback_guard$;

ALTER TABLE public.owner_equity_signal_snapshot_rows
    FORCE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_signal_snapshots
    FORCE ROW LEVEL SECURITY;

DROP TRIGGER owner_equity_signal_snapshot_factor_version_immutable
    ON public.owner_equity_signal_snapshots;
DROP FUNCTION public.owner_equity_signal_snapshot_factor_version_guard();

REVOKE INSERT (display_name)
    ON TABLE public.owner_equity_signal_snapshot_rows FROM worker;
REVOKE INSERT (factor_version)
    ON TABLE public.owner_equity_signal_snapshots FROM worker;

ALTER TABLE public.owner_equity_signal_snapshot_rows
    DROP COLUMN display_name;
ALTER TABLE public.owner_equity_signal_snapshots
    DROP COLUMN factor_version;

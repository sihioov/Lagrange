-- This rollback is intentionally limited to the isolated synthetic database.
DO $invited_database_guard$
BEGIN
    IF current_database() <> 'lagrange_invited_synthetic' THEN
        RAISE EXCEPTION 'invited ETF schema rollback requires the isolated database'
            USING ERRCODE = '55000';
    END IF;
END
$invited_database_guard$;

SELECT pg_advisory_xact_lock(190345720, 1);
DO $version$
BEGIN
    IF to_regclass('public.invited_etf_schema_versions') IS NOT NULL THEN
        IF EXISTS (SELECT FROM public.invited_etf_schema_versions WHERE version <> 1) THEN
            RAISE EXCEPTION 'member schema has later versions';
        END IF;
        DELETE FROM public.invited_etf_schema_versions WHERE version = 1;
    END IF;
END
$version$;
DROP TABLE public.invited_etf_runs;
DROP TABLE public.invited_etf_daily_state;
DROP TABLE public.invited_etf_publications;
DROP TABLE public.invited_etf_access_grants;
DROP TABLE public.invited_etf_seat_assignments;

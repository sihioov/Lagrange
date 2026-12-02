-- This rollback is intentionally limited to the isolated synthetic database.
DO $invited_database_guard$
BEGIN
    IF current_database() <> 'lagrange_invited_synthetic' THEN
        RAISE EXCEPTION 'invited ETF schema rollback requires the isolated database'
            USING ERRCODE = '55000';
    END IF;
END
$invited_database_guard$;

DROP TABLE public.invited_etf_runs;
DROP TABLE public.invited_etf_daily_state;
DROP TABLE public.invited_etf_publications;
DROP TABLE public.invited_etf_access_grants;
DROP TABLE public.invited_etf_seat_assignments;

SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

LOCK TABLE
    public.owner_equity_daily_settings,
    public.owner_equity_daily_setting_receipts,
    public.owner_equity_daily_publications,
    public.owner_equity_daily_attempts
IN ACCESS EXCLUSIVE MODE;

ALTER TABLE public.owner_equity_daily_settings NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_daily_setting_receipts NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_daily_publications NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_daily_attempts NO FORCE ROW LEVEL SECURITY;

DO $owner_equity_daily_rollback_guard$
BEGIN
    IF EXISTS (SELECT 1 FROM public.owner_equity_daily_publications)
       OR EXISTS (SELECT 1 FROM public.owner_equity_daily_setting_receipts)
       OR EXISTS (SELECT 1 FROM public.owner_equity_daily_attempts)
       OR EXISTS (SELECT 1 FROM public.owner_equity_daily_settings)
    THEN
        RAISE EXCEPTION 'owner equity daily rollback would discard opt-in settings or publication evidence'
            USING ERRCODE = '55000';
    END IF;
END
$owner_equity_daily_rollback_guard$;

ALTER TABLE public.owner_equity_daily_settings FORCE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_daily_setting_receipts FORCE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_daily_publications FORCE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_daily_attempts FORCE ROW LEVEL SECURITY;

DROP FUNCTION public.set_owner_equity_daily_enabled(boolean, text);
DROP FUNCTION public.lock_owner_equity_daily_entitlements(uuid, text, text[], text[], date);
DROP FUNCTION public.lock_owner_equity_daily_calendar(date);
DROP VIEW public.owner_equity_daily_verified_calendar;
DROP FUNCTION public.lock_owner_equity_daily_owner(uuid);

DROP TABLE public.owner_equity_daily_attempts;
DROP TABLE public.owner_equity_daily_publications;
DROP TABLE public.owner_equity_daily_setting_receipts;
DROP TABLE public.owner_equity_daily_settings;

DROP FUNCTION public.owner_equity_daily_publications_guard();
DROP FUNCTION public.owner_equity_daily_append_only_guard();
DROP FUNCTION public.owner_equity_daily_mutable_guard();

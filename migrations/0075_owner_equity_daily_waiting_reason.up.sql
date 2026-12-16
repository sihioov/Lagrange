-- #169: Persist typed waiting_reason sub-causes on owner_equity_daily_attempts
-- and route Daily trading-day clock checks through a migration_owner-owned function.
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

ALTER TABLE public.owner_equity_daily_attempts
    ADD COLUMN waiting_reason text,
    ADD CONSTRAINT owner_equity_daily_attempts_waiting_reason_check CHECK (
        (
            reason = 'waiting_for_inputs'
            AND (
                waiting_reason IS NULL
                OR waiting_reason IN (
                    'ready_bars_pending',
                    'snapshot_missing',
                    'snapshot_generation_mismatch',
                    'snapshot_version_unsupported',
                    'snapshot_verification_failed'
                )
            )
        )
        OR (reason <> 'waiting_for_inputs' AND waiting_reason IS NULL)
    );

CREATE FUNCTION public.owner_equity_daily_now()
RETURNS timestamptz
LANGUAGE sql
VOLATILE
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $owner_equity_daily_now$
    SELECT pg_catalog.clock_timestamp()
$owner_equity_daily_now$;

ALTER FUNCTION public.owner_equity_daily_now() OWNER TO migration_owner;
REVOKE ALL ON FUNCTION public.owner_equity_daily_now()
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;
GRANT EXECUTE ON FUNCTION public.owner_equity_daily_now() TO app, worker;

CREATE OR REPLACE FUNCTION public.owner_equity_daily_publications_guard()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $daily_publication_guard$
DECLARE
    v_setting_enabled boolean;
    v_snapshot_date date;
    v_snapshot_published_at timestamptz;
    v_snapshot_universe_sha256 text;
    v_snapshot_code_commit text;
    v_snapshot_factor_version text;
    v_snapshot_row_count integer;
    v_actual_count integer;
    v_actual_selected_count integer;
    v_actual_weight integer;
    v_mismatch_count integer;
    v_publication_local timestamp without time zone;
BEGIN
    IF TG_OP <> 'INSERT' THEN
        RAISE EXCEPTION 'owner equity daily publications are immutable'
            USING ERRCODE = '42501';
    END IF;

    PERFORM pg_catalog.set_config('app.actor_user_id', NEW.owner_user_id::text, true);

    SELECT setting.enabled
      INTO v_setting_enabled
      FROM public.owner_equity_daily_settings AS setting
     WHERE setting.owner_user_id = NEW.owner_user_id
       AND setting.id = NEW.setting_id
     FOR SHARE OF setting;
    IF NOT FOUND OR NOT v_setting_enabled THEN
        RAISE EXCEPTION 'owner equity daily setting is not enabled'
            USING ERRCODE = '42501';
    END IF;

    SELECT snapshot.as_of_session, snapshot.published_at,
           snapshot.universe_sha256, snapshot.signal_code_commit,
           snapshot.factor_version, snapshot.row_count
      INTO v_snapshot_date, v_snapshot_published_at,
           v_snapshot_universe_sha256, v_snapshot_code_commit,
           v_snapshot_factor_version, v_snapshot_row_count
      FROM public.owner_equity_signal_snapshots AS snapshot
     WHERE snapshot.id = NEW.signal_snapshot_id
       AND snapshot.owner_user_id = NEW.owner_user_id
     FOR SHARE OF snapshot;
    IF NOT FOUND
       OR v_snapshot_published_at IS NULL
       OR v_snapshot_date IS DISTINCT FROM NEW.session_date
       OR v_snapshot_published_at IS DISTINCT FROM NEW.snapshot_published_at
       OR v_snapshot_universe_sha256 IS DISTINCT FROM NEW.snapshot_universe_sha256
       OR v_snapshot_code_commit IS DISTINCT FROM NEW.signal_code_commit
       OR v_snapshot_factor_version IS DISTINCT FROM NEW.factor_version
       OR v_snapshot_row_count IS DISTINCT FROM NEW.evaluated_count
       OR v_snapshot_factor_version IS DISTINCT FROM 'owner-equity-v2-price-volume-factors-v1'
    THEN
        RAISE EXCEPTION 'owner equity daily signal snapshot pins are invalid'
            USING ERRCODE = '23514';
    END IF;

    WITH ranked_rows AS (
        SELECT snapshot_row.*,
               pg_catalog.count(*) FILTER (
                   WHERE snapshot_row.signals_json ->> 'condition' = 'Bullish'
               ) OVER (
                   ORDER BY snapshot_row.rank
                   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
               )::integer AS bullish_order
          FROM public.owner_equity_signal_snapshot_rows AS snapshot_row
         WHERE snapshot_row.snapshot_id = NEW.signal_snapshot_id
           AND snapshot_row.owner_user_id = NEW.owner_user_id
    )
    SELECT count(*)::integer,
           count(*) FILTER (WHERE item.value ->> 'reason' = 'SELECTED')::integer,
           COALESCE(sum((item.value ->> 'target_weight_bps')::integer), 0)::integer,
           count(*) FILTER (
               WHERE snapshot_row.rank IS NULL
                  OR NOT (item.value ? 'display_name')
                  OR pg_catalog.jsonb_typeof(item.value -> 'source') IS DISTINCT FROM 'object'
                  OR (item.value ->> 'rank')::integer IS DISTINCT FROM item.ordinal::integer
                  OR (item.value ->> 'instrument_id') IS DISTINCT FROM snapshot_row.instrument_id
                  OR (item.value ->> 'membership_id') IS DISTINCT FROM snapshot_row.membership_id::text
                  OR (item.value ->> 'generation_id') IS DISTINCT FROM snapshot_row.generation_id::text
                  OR (item.value ->> 'generation')::bigint IS DISTINCT FROM snapshot_row.generation
                  OR (item.value ->> 'condition') IS DISTINCT FROM
                     (snapshot_row.signals_json ->> 'condition')
                  OR COALESCE(item.value ->> 'condition', '') NOT IN ('Bullish', 'Neutral', 'Bearish')
                  OR item.value -> 'display_name' IS DISTINCT FROM
                     COALESCE(pg_catalog.to_jsonb(snapshot_row.display_name), 'null'::jsonb)
                  OR item.value -> 'source' IS DISTINCT FROM
                     snapshot_row.signals_json -> 'source_pins'
                  OR item.value -> 'return_20' IS DISTINCT FROM
                     snapshot_row.signals_json -> 'return_20'
                  OR item.value -> 'sma_20' IS DISTINCT FROM
                     snapshot_row.signals_json -> 'sma_20'
                  OR item.value -> 'sma_60' IS DISTINCT FROM
                     snapshot_row.signals_json -> 'sma_60'
                  OR item.value -> 'volatility_120' IS DISTINCT FROM
                     snapshot_row.signals_json -> 'volatility_120'
                  OR (item.value ->> 'reason') IS DISTINCT FROM
                     CASE
                         WHEN snapshot_row.signals_json ->> 'condition' <> 'Bullish'
                             THEN 'CONDITION_NOT_BULLISH'
                         WHEN snapshot_row.bullish_order <= 5 THEN 'SELECTED'
                         ELSE 'SELECTION_LIMIT_REACHED'
                     END
                  OR COALESCE(item.value -> 'recommendation_order', 'null'::jsonb)
                     IS DISTINCT FROM
                     CASE
                         WHEN snapshot_row.signals_json ->> 'condition' = 'Bullish'
                              AND snapshot_row.bullish_order <= 5
                             THEN pg_catalog.to_jsonb(snapshot_row.bullish_order)
                         ELSE 'null'::jsonb
                     END
                  OR (item.value ->> 'target_weight_bps')::integer IS DISTINCT FROM
                     CASE
                         WHEN snapshot_row.signals_json ->> 'condition' = 'Bullish'
                              AND snapshot_row.bullish_order <= 5
                             THEN 2000
                         ELSE 0
                     END
           )::integer
      INTO v_actual_count, v_actual_selected_count, v_actual_weight, v_mismatch_count
      FROM pg_catalog.jsonb_array_elements(NEW.items) WITH ORDINALITY AS item(value, ordinal)
      LEFT JOIN ranked_rows AS snapshot_row
        ON snapshot_row.rank = item.ordinal
       AND snapshot_row.instrument_id = item.value ->> 'instrument_id';

    IF v_actual_count IS DISTINCT FROM NEW.evaluated_count
       OR v_actual_selected_count IS DISTINCT FROM NEW.selected_count
       OR v_actual_weight IS DISTINCT FROM NEW.selected_count * 2000
       OR v_mismatch_count IS DISTINCT FROM 0
    THEN
        RAISE EXCEPTION 'owner equity daily items do not match the verified signal snapshot'
            USING ERRCODE = '23514';
    END IF;

    NEW.published_at := public.owner_equity_daily_now();
    v_publication_local := NEW.published_at AT TIME ZONE 'Asia/Seoul';
    IF v_publication_local::date IS DISTINCT FROM NEW.session_date
       OR v_publication_local::time < TIME '16:30'
       OR v_publication_local::time >= TIME '18:30'
    THEN
        RAISE EXCEPTION 'owner equity daily publication window has closed'
            USING ERRCODE = '55000';
    END IF;
    RETURN NEW;
END
$daily_publication_guard$;

ALTER FUNCTION public.owner_equity_daily_publications_guard() OWNER TO migration_owner;
REVOKE ALL ON FUNCTION public.owner_equity_daily_publications_guard()
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;

CREATE OR REPLACE VIEW public.owner_equity_daily_verified_calendar
    WITH (security_invoker = true) AS
SELECT calendar.session_date, calendar.session_type
  FROM public.trading_calendars AS calendar
  JOIN public.trading_calendar_versions AS version
    ON version.exchange = calendar.exchange
   AND version.session_date = calendar.session_date
   AND version.session_type = calendar.session_type
   AND version.timezone = calendar.timezone
   AND version.source = calendar.source
   AND version.source_version = calendar.source_version
   AND version.source_batch_id = calendar.source_batch_id
   AND version.content_sha256 = calendar.content_sha256
  JOIN public.data_batches AS batch
    ON batch.source_batch_id = calendar.source_batch_id
   AND batch.batch_date = calendar.session_date
   AND batch.content_sha256 = calendar.content_sha256
   AND batch.provider = 'KRX' AND batch.market = 'KR'
   AND batch.kind = 'CALENDAR' AND batch.source_file_name = 'calendar.json'
   AND batch.fetch_mode = 'credentialed'
 WHERE calendar.exchange = 'KRX' AND calendar.timezone = 'Asia/Seoul'
   AND calendar.session_type IN ('TRADING', 'CLOSED')
   AND calendar.source = 'kis' AND calendar.source_version = 'kis-chk-holiday-v1:schema-1'
   AND calendar.retrieved_at BETWEEN public.owner_equity_daily_now() - interval '36 hours' AND public.owner_equity_daily_now()
   AND version.retrieved_at BETWEEN public.owner_equity_daily_now() - interval '36 hours' AND public.owner_equity_daily_now()
   AND batch.retrieved_at BETWEEN public.owner_equity_daily_now() - interval '36 hours' AND public.owner_equity_daily_now();

ALTER VIEW public.owner_equity_daily_verified_calendar OWNER TO migration_owner;
REVOKE ALL ON public.owner_equity_daily_verified_calendar
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;
GRANT SELECT ON public.owner_equity_daily_verified_calendar TO app;

CREATE OR REPLACE FUNCTION public.set_owner_equity_daily_enabled(
    p_enabled boolean,
    p_key text
)
RETURNS boolean
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $set_owner_equity_daily_enabled$
DECLARE
    v_owner_user_id uuid;
    v_key_sha256 text;
    v_original_requested boolean;
    v_original_effective boolean;
    v_effective boolean;
    v_today date;
    v_now timestamptz;
BEGIN
    v_owner_user_id := NULLIF(
        pg_catalog.current_setting('app.actor_user_id', true), ''
    )::uuid;
    IF v_owner_user_id IS NULL
       OR p_enabled IS NULL
       OR p_key IS NULL
       OR pg_catalog.octet_length(p_key) NOT BETWEEN 1 AND 128
       OR p_key !~ '^[!-~]{1,128}$'
       OR pg_catalog.strpos(p_key, ':') > 0
       OR pg_catalog.strpos(p_key, pg_catalog.chr(92)) > 0
    THEN
        RAISE EXCEPTION 'owner equity daily setting request is invalid'
            USING ERRCODE = '22023';
    END IF;

    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended(v_owner_user_id::text, 0)
    );

    IF NOT public.lock_owner_equity_daily_owner(v_owner_user_id) THEN
        RAISE EXCEPTION 'current owner role is required'
            USING ERRCODE = '42501';
    END IF;

    v_key_sha256 := pg_catalog.encode(
        pg_catalog.sha256(pg_catalog.convert_to(p_key, 'UTF8')),
        'hex'
    );
    SELECT receipt.requested_enabled, receipt.effective_enabled
      INTO v_original_requested, v_original_effective
      FROM public.owner_equity_daily_setting_receipts AS receipt
     WHERE receipt.owner_user_id = v_owner_user_id
       AND receipt.idempotency_key_sha256 = v_key_sha256;
    IF FOUND THEN
        IF v_original_requested IS DISTINCT FROM p_enabled THEN
            RAISE EXCEPTION 'owner equity daily idempotency key was reused'
                USING ERRCODE = '23505';
        END IF;
        RETURN v_original_effective;
    END IF;

    v_now := public.owner_equity_daily_now();
    IF p_enabled THEN
        v_today := (v_now AT TIME ZONE 'Asia/Seoul')::date;
        PERFORM 1
          FROM public.data_entitlements AS entitlement
         WHERE entitlement.managed_by = v_owner_user_id
           AND entitlement.status = 'ACTIVE'
           AND entitlement.effective_from <= v_today
           AND entitlement.effective_until >= v_today
           AND entitlement.covered_datasets @> '["krx_eod_bars"]'::jsonb
           AND entitlement.covered_uses @> '["recommendation"]'::jsonb
         FOR SHARE OF entitlement;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'active owner Recommendation entitlement is required'
                USING ERRCODE = '55000';
        END IF;
    END IF;

    INSERT INTO public.owner_equity_daily_settings (owner_user_id, enabled, updated_at)
    VALUES (v_owner_user_id, p_enabled, v_now)
    ON CONFLICT (owner_user_id) DO UPDATE
       SET enabled = EXCLUDED.enabled,
           updated_at = EXCLUDED.updated_at
    RETURNING enabled INTO v_effective;

    INSERT INTO public.owner_equity_daily_setting_receipts (
        owner_user_id, idempotency_key_sha256, requested_enabled, effective_enabled
    ) VALUES (
        v_owner_user_id, v_key_sha256, p_enabled, v_effective
    );
    RETURN v_effective;
END
$set_owner_equity_daily_enabled$;

ALTER FUNCTION public.set_owner_equity_daily_enabled(boolean, text) OWNER TO migration_owner;
REVOKE ALL ON FUNCTION public.set_owner_equity_daily_enabled(boolean, text)
    FROM PUBLIC, worker, admin, audit_writer, research_writer;
GRANT EXECUTE ON FUNCTION public.set_owner_equity_daily_enabled(boolean, text) TO app;

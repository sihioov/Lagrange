-- #189: Cap Owner Equity V2 incremental and Daily snapshot lineage to the
-- settled T-1 KRX session and isolate single-symbol overlap-changed conflicts.
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

CREATE FUNCTION public.owner_equity_v2_settled_session(p_cutoff date)
RETURNS date
LANGUAGE sql
STABLE
SECURITY INVOKER
SET search_path = pg_catalog, public
AS $owner_equity_v2_settled_session$
    SELECT calendar.session_date
      FROM public.trading_calendars AS calendar
     WHERE p_cutoff IS NOT NULL
       AND calendar.exchange = 'KRX'
       AND calendar.session_type = 'TRADING'
       AND calendar.timezone = 'Asia/Seoul'
       AND calendar.session_date <= p_cutoff
       AND calendar.source_batch_id IS NOT NULL
       AND calendar.content_sha256 IS NOT NULL
       AND calendar.retrieved_at IS NOT NULL
     ORDER BY calendar.session_date DESC
     OFFSET 1
     LIMIT 1;
$owner_equity_v2_settled_session$;

ALTER FUNCTION public.owner_equity_v2_settled_session(date) OWNER TO migration_owner;
REVOKE ALL ON FUNCTION public.owner_equity_v2_settled_session(date)
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;
GRANT EXECUTE ON FUNCTION public.owner_equity_v2_settled_session(date) TO app, worker, admin;

CREATE OR REPLACE FUNCTION public.schedule_owner_equity_incremental(
    p_owner_user_id uuid,
    p_membership_id uuid,
    p_as_of date,
    p_code_commit text,
    p_entitlement_reference text,
    p_entitlement_sha256 text
)
RETURNS TABLE (job_id uuid, inserted boolean)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $schedule_incremental$
DECLARE
    v_now_kst timestamp;
    v_latest_eligible date;
    v_confirmed_close date;
    v_instrument_id text;
    v_prior_generation bigint;
    v_prior_last_session date;
    v_max_active integer;
    v_target integer;
    v_minimum integer;
    v_identity text;
    v_body_hash text;
    v_key text;
    v_payload jsonb;
    v_job_id uuid;
    v_existing_payload jsonb;
BEGIN
    IF p_owner_user_id IS NULL
       OR p_membership_id IS NULL
       OR p_as_of IS NULL
       OR p_code_commit !~ '^[0-9a-f]{7,64}$'
       OR p_entitlement_reference IS NULL
       OR pg_catalog.btrim(p_entitlement_reference) = ''
       OR pg_catalog.length(p_entitlement_reference) > 512
       OR p_entitlement_reference ~ '[[:cntrl:]]'
       OR p_entitlement_sha256 !~ '^sha256:[0-9a-f]{64}$'
    THEN
        RAISE EXCEPTION 'owner equity incremental pins are invalid'
            USING ERRCODE = '22023';
    END IF;

    v_now_kst := pg_catalog.clock_timestamp() AT TIME ZONE 'Asia/Seoul';
    v_latest_eligible := v_now_kst::date;
    IF v_now_kst::time < TIME '16:30' THEN
        v_latest_eligible := v_latest_eligible - 1;
    END IF;
    v_confirmed_close := public.owner_equity_v2_settled_session(v_latest_eligible);
    IF v_confirmed_close IS NULL OR p_as_of IS DISTINCT FROM v_confirmed_close THEN
        RAISE EXCEPTION 'owner equity confirmed close is unavailable'
            USING ERRCODE = '55000';
    END IF;

    PERFORM pg_catalog.set_config('app.actor_user_id', p_owner_user_id::text, true);
    PERFORM pg_catalog.pg_advisory_xact_lock(
        pg_catalog.hashtextextended(p_owner_user_id::text || '|' || p_membership_id::text, 0)
    );

    SELECT membership.instrument_id
      INTO v_instrument_id
      FROM public.owner_equity_memberships AS membership
     WHERE membership.id = p_membership_id
       AND membership.owner_user_id = p_owner_user_id
       AND membership.state = 'READY'
     FOR UPDATE OF membership;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'ready owner equity membership is required'
            USING ERRCODE = '42501';
    END IF;

    SELECT policy.max_active_instruments,
           policy.target_observed_sessions,
           policy.minimum_observed_sessions
      INTO v_max_active, v_target, v_minimum
      FROM public.owner_equity_universe_policies AS policy
     WHERE policy.owner_user_id = p_owner_user_id
     FOR SHARE OF policy;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'owner equity policy is unavailable'
            USING ERRCODE = '55000';
    END IF;

    PERFORM 1
     FROM public.data_entitlements AS entitlement
     WHERE entitlement.contract_document_sha256 =
               pg_catalog.substring(p_entitlement_sha256, 8)
       AND entitlement.contract_reference = p_entitlement_reference
       AND entitlement.status = 'ACTIVE'
       AND entitlement.effective_from <= p_as_of
       AND entitlement.effective_until >= p_as_of
     FOR SHARE OF entitlement;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'owner equity entitlement is unavailable'
            USING ERRCODE = '55000';
    END IF;

    SELECT generation.generation, generation.last_session
      INTO v_prior_generation, v_prior_last_session
      FROM public.owner_equity_instrument_generations AS generation
      JOIN public.owner_equity_generation_admissions AS admission
        ON admission.generation_id = generation.id
       AND admission.owner_user_id = generation.owner_user_id
       AND admission.membership_id = generation.membership_id
       AND admission.instrument_id = generation.instrument_id
       AND admission.generation = generation.generation
     WHERE generation.owner_user_id = p_owner_user_id
       AND generation.membership_id = p_membership_id
       AND generation.instrument_id = v_instrument_id
     ORDER BY generation.generation DESC
     LIMIT 1
     FOR SHARE OF generation, admission;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'admitted owner equity generation is unavailable'
            USING ERRCODE = '55000';
    END IF;
    IF v_prior_last_session >= p_as_of THEN
        RETURN;
    END IF;

    -- Do not create a second job for the same membership while a prior daily
    -- generation is still claimable or running.
    IF EXISTS (
        SELECT 1
          FROM public.jobs AS active_job
         WHERE active_job.owner_user_id = p_owner_user_id
           AND active_job.job_type = 'owner_equity_v2'
           AND active_job.status IN ('QUEUED', 'RUNNING')
           AND active_job.payload_json ->> 'action' = 'INCREMENTAL'
           AND active_job.payload_json ->> 'membership_id' = p_membership_id::text
    ) THEN
        RETURN;
    END IF;

    IF EXISTS (
        SELECT 1
          FROM public.jobs AS overlap_job
         WHERE overlap_job.owner_user_id = p_owner_user_id
           AND overlap_job.job_type = 'owner_equity_v2'
           AND overlap_job.status = 'FAILED'
           AND overlap_job.error_code = 'INCREMENTAL_OVERLAP_CHANGED'
           AND overlap_job.payload_json ->> 'action' = 'INCREMENTAL'
           AND overlap_job.payload_json ->> 'membership_id' = p_membership_id::text
           AND overlap_job.payload_json ->> 'expected_generation' = (v_prior_generation + 1)::text
    ) THEN
        RETURN;
    END IF;

    v_identity := pg_catalog.concat_ws(
        '|', p_owner_user_id::text, p_membership_id::text,
        pg_catalog.to_char(p_as_of, 'YYYY-MM-DD'), v_prior_generation::text,
        p_code_commit, p_entitlement_reference, p_entitlement_sha256
    );
    v_body_hash := pg_catalog.encode(
        pg_catalog.sha256(pg_catalog.convert_to(v_identity, 'UTF8')), 'hex'
    );
    v_key := 'oev2:incremental:' || v_body_hash;
    v_payload := pg_catalog.jsonb_build_object(
        'schema_version', 1,
        'action', 'INCREMENTAL',
        'membership_id', p_membership_id,
        'instrument_id', v_instrument_id,
        'expected_generation', v_prior_generation + 1,
        'request_body_sha256', v_body_hash,
        'requested_through', pg_catalog.to_char(p_as_of, 'YYYY-MM-DD'),
        'max_active_instruments', v_max_active,
        'target_observed_sessions', v_target,
        'minimum_observed_sessions', v_minimum,
        'code_commit', p_code_commit,
        'entitlement_reference', p_entitlement_reference,
        'entitlement_sha256', p_entitlement_sha256
    );

    INSERT INTO public.jobs (
        owner_user_id, job_type, status, priority, idempotency_key,
        payload_json, max_attempts
    )
    VALUES (
        p_owner_user_id, 'owner_equity_v2', 'QUEUED', 20, v_key,
        v_payload, 3
    )
    ON CONFLICT (owner_user_id, idempotency_key) DO NOTHING
    RETURNING jobs.id INTO v_job_id;

    IF v_job_id IS NULL THEN
        SELECT existing.id, existing.payload_json
          INTO v_job_id, v_existing_payload
          FROM public.jobs AS existing
         WHERE existing.owner_user_id = p_owner_user_id
           AND existing.idempotency_key = v_key
         FOR UPDATE OF existing;
        IF NOT FOUND OR v_existing_payload IS DISTINCT FROM v_payload THEN
            RAISE EXCEPTION 'owner equity incremental identity conflicts with lineage'
                USING ERRCODE = '23514';
        END IF;
        RETURN QUERY SELECT v_job_id, false;
        RETURN;
    END IF;

    RETURN QUERY SELECT v_job_id, true;
END
$schedule_incremental$;

ALTER FUNCTION public.schedule_owner_equity_incremental(uuid, uuid, date, text, text, text)
    OWNER TO migration_owner;
REVOKE ALL ON FUNCTION
    public.schedule_owner_equity_incremental(uuid, uuid, date, text, text, text)
    FROM PUBLIC, app, admin, audit_writer, research_writer;
GRANT EXECUTE ON FUNCTION
    public.schedule_owner_equity_incremental(uuid, uuid, date, text, text, text)
    TO worker;

CREATE OR REPLACE FUNCTION public.owner_equity_signal_snapshots_guard()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $snapshot_guard$
DECLARE
    v_actual_count integer;
    v_ready_count integer;
    v_actual_hash text;
    v_missing_ready boolean;
    v_extra_rows boolean;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'owner equity signal snapshots are immutable'
            USING ERRCODE = '42501';
    END IF;
    IF OLD.published_at IS NOT NULL
       OR NEW.published_at IS NULL
       OR NEW.id IS DISTINCT FROM OLD.id
       OR NEW.owner_user_id IS DISTINCT FROM OLD.owner_user_id
       OR NEW.as_of_session IS DISTINCT FROM OLD.as_of_session
       OR NEW.universe_sha256 IS DISTINCT FROM OLD.universe_sha256
       OR NEW.row_count IS DISTINCT FROM OLD.row_count
       OR NEW.signal_code_commit IS DISTINCT FROM OLD.signal_code_commit
       OR NEW.created_at IS DISTINCT FROM OLD.created_at
    THEN
        RAISE EXCEPTION 'owner equity signal snapshot lineage is immutable'
            USING ERRCODE = '42501';
    END IF;

    PERFORM pg_catalog.set_config('app.actor_user_id', NEW.owner_user_id::text, true);
    SELECT count(*)::integer,
           'sha256:' || pg_catalog.encode(
               pg_catalog.sha256(
                   pg_catalog.convert_to(
                       COALESCE(
                           pg_catalog.string_agg(
                               snapshot_row.instrument_id,
                               E'\n' ORDER BY snapshot_row.instrument_id
                           ),
                           ''
                       ),
                       'UTF8'
                   )
               ),
               'hex'
           )
      INTO v_actual_count, v_actual_hash
      FROM public.owner_equity_signal_snapshot_rows AS snapshot_row
     WHERE snapshot_row.snapshot_id = NEW.id
       AND snapshot_row.owner_user_id = NEW.owner_user_id;

    WITH latest_admissions AS MATERIALIZED (
        SELECT DISTINCT ON (admission.membership_id)
               admission.membership_id,
               admission.generation
          FROM public.owner_equity_generation_admissions AS admission
         WHERE admission.owner_user_id = NEW.owner_user_id
         ORDER BY admission.membership_id, admission.generation DESC
    ), overlap_isolated AS MATERIALIZED (
        SELECT DISTINCT latest.membership_id
          FROM latest_admissions AS latest
          JOIN public.jobs AS overlap_job
            ON overlap_job.owner_user_id = NEW.owner_user_id
           AND overlap_job.job_type = 'owner_equity_v2'
           AND overlap_job.status = 'FAILED'
           AND overlap_job.error_code = 'INCREMENTAL_OVERLAP_CHANGED'
           AND overlap_job.payload_json ->> 'action' = 'INCREMENTAL'
           AND overlap_job.payload_json ->> 'membership_id' = latest.membership_id::text
           AND overlap_job.payload_json ->> 'expected_generation' = (latest.generation + 1)::text
    ), eligible_ready AS MATERIALIZED (
        SELECT membership.instrument_id
          FROM public.owner_equity_memberships AS membership
         WHERE membership.owner_user_id = NEW.owner_user_id
           AND membership.state = 'READY'
           AND NOT EXISTS (
               SELECT 1
                 FROM overlap_isolated AS iso
                WHERE iso.membership_id = membership.id
           )
    ), snapshot_rows AS MATERIALIZED (
        SELECT snapshot_row.instrument_id
          FROM public.owner_equity_signal_snapshot_rows AS snapshot_row
         WHERE snapshot_row.snapshot_id = NEW.id
           AND snapshot_row.owner_user_id = NEW.owner_user_id
    )
    SELECT (SELECT count(*)::integer FROM eligible_ready),
           EXISTS (SELECT instrument_id FROM eligible_ready EXCEPT SELECT instrument_id FROM snapshot_rows),
           EXISTS (SELECT instrument_id FROM snapshot_rows EXCEPT SELECT instrument_id FROM eligible_ready)
      INTO v_ready_count, v_missing_ready, v_extra_rows;

    IF v_actual_count IS DISTINCT FROM NEW.row_count
       OR v_ready_count IS DISTINCT FROM NEW.row_count
       OR v_actual_hash IS DISTINCT FROM NEW.universe_sha256
       OR v_missing_ready
       OR v_extra_rows
    THEN
        RAISE EXCEPTION 'owner equity signal snapshot universe is not exact'
            USING ERRCODE = '23514';
    END IF;
    NEW.published_at := pg_catalog.now();
    RETURN NEW;
END
$snapshot_guard$;

ALTER FUNCTION public.owner_equity_signal_snapshots_guard() OWNER TO migration_owner;
REVOKE ALL ON FUNCTION public.owner_equity_signal_snapshots_guard()
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;

CREATE OR REPLACE FUNCTION public.owner_equity_daily_publications_guard()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $daily_publication_guard$
DECLARE
    v_setting_enabled boolean;
    v_expected_signal_as_of date;
    v_has_trading_session boolean;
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

    SELECT EXISTS (
        SELECT 1
          FROM public.trading_calendars AS calendar
         WHERE calendar.exchange = 'KRX'
           AND calendar.session_type = 'TRADING'
           AND calendar.timezone = 'Asia/Seoul'
           AND calendar.session_date = NEW.session_date
           AND calendar.source_batch_id IS NOT NULL
           AND calendar.content_sha256 IS NOT NULL
           AND calendar.retrieved_at IS NOT NULL
    ) INTO v_has_trading_session;
    v_expected_signal_as_of := public.owner_equity_v2_settled_session(NEW.session_date);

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
       OR NOT v_has_trading_session
       OR v_expected_signal_as_of IS NULL
       OR v_snapshot_date IS DISTINCT FROM v_expected_signal_as_of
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

-- D-08/2: owner-only, opt-in registered-equity daily publications.
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '30s';

CREATE TABLE public.owner_equity_daily_settings (
    owner_user_id uuid PRIMARY KEY
        REFERENCES public.users (id) ON DELETE RESTRICT,
    id uuid NOT NULL DEFAULT pg_catalog.gen_random_uuid(),
    enabled boolean NOT NULL DEFAULT false,
    updated_at timestamptz NOT NULL DEFAULT pg_catalog.clock_timestamp(),
    CONSTRAINT owner_equity_daily_settings_id_key UNIQUE (id),
    CONSTRAINT owner_equity_daily_settings_owner_identity_key UNIQUE (id, owner_user_id)
);

CREATE TABLE public.owner_equity_daily_setting_receipts (
    owner_user_id uuid NOT NULL
        REFERENCES public.users (id) ON DELETE RESTRICT,
    idempotency_key_sha256 text NOT NULL,
    requested_enabled boolean NOT NULL,
    effective_enabled boolean NOT NULL,
    created_at timestamptz NOT NULL DEFAULT pg_catalog.clock_timestamp(),
    PRIMARY KEY (owner_user_id, idempotency_key_sha256),
    CONSTRAINT owner_equity_daily_setting_receipts_key_hash_check
        CHECK (idempotency_key_sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT owner_equity_daily_setting_receipts_value_check
        CHECK (effective_enabled = requested_enabled)
);

CREATE TABLE public.owner_equity_daily_publications (
    id uuid PRIMARY KEY DEFAULT pg_catalog.gen_random_uuid(),
    owner_user_id uuid NOT NULL,
    setting_id uuid NOT NULL,
    session_date date NOT NULL,
    signal_snapshot_id uuid NOT NULL,
    snapshot_published_at timestamptz NOT NULL,
    snapshot_universe_sha256 text NOT NULL,
    signal_code_commit text NOT NULL,
    factor_version text NOT NULL,
    rule_version text NOT NULL,
    published_at timestamptz NOT NULL DEFAULT pg_catalog.clock_timestamp(),
    evaluated_count integer NOT NULL,
    selected_count integer NOT NULL,
    cash_weight_bps integer NOT NULL,
    items jsonb NOT NULL,
    CONSTRAINT owner_equity_daily_publications_settings_fkey
        FOREIGN KEY (setting_id, owner_user_id)
        REFERENCES public.owner_equity_daily_settings (id, owner_user_id)
        ON DELETE RESTRICT,
    CONSTRAINT owner_equity_daily_publications_snapshot_fkey
        FOREIGN KEY (signal_snapshot_id, owner_user_id)
        REFERENCES public.owner_equity_signal_snapshots (id, owner_user_id)
        ON DELETE RESTRICT,
    CONSTRAINT owner_equity_daily_publications_owner_setting_session_key
        UNIQUE (owner_user_id, setting_id, session_date),
    CONSTRAINT owner_equity_daily_publications_snapshot_hash_check
        CHECK (snapshot_universe_sha256 ~ '^sha256:[0-9a-f]{64}$'),
    CONSTRAINT owner_equity_daily_publications_signal_commit_check
        CHECK (signal_code_commit ~ '^[0-9a-f]{7,64}$'),
    CONSTRAINT owner_equity_daily_publications_factor_version_check
        CHECK (factor_version = 'owner-equity-v2-price-volume-factors-v1'),
    CONSTRAINT owner_equity_daily_publications_rule_version_check
        CHECK (rule_version = 'owner-equity-daily-bullish-top5-20pct-v1'),
    CONSTRAINT owner_equity_daily_publications_counts_check
        CHECK (
            evaluated_count > 0
            AND selected_count BETWEEN 0 AND 5
            AND evaluated_count = pg_catalog.jsonb_array_length(items)
            AND pg_catalog.jsonb_typeof(items) = 'array'
        ),
    CONSTRAINT owner_equity_daily_publications_cash_check
        CHECK (cash_weight_bps = 10000 - selected_count * 2000)
);

CREATE INDEX owner_equity_daily_publications_owner_date_idx
    ON public.owner_equity_daily_publications (
        owner_user_id, session_date DESC, published_at DESC, id DESC
    );

CREATE TABLE public.owner_equity_daily_attempts (
    owner_user_id uuid NOT NULL
        REFERENCES public.users (id) ON DELETE RESTRICT,
    session_date date NOT NULL,
    reason text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT pg_catalog.clock_timestamp(),
    PRIMARY KEY (owner_user_id, session_date),
    CONSTRAINT owner_equity_daily_attempts_reason_check CHECK (
        reason IN (
            'off', 'no_instruments', 'no_ready_instruments',
            'market_holiday', 'calendar_unverified', 'outside_window',
            'waiting_for_inputs', 'rights_unavailable', 'published', 'missed'
        )
    )
);

ALTER TABLE public.owner_equity_daily_settings OWNER TO migration_owner;
ALTER TABLE public.owner_equity_daily_setting_receipts OWNER TO migration_owner;
ALTER TABLE public.owner_equity_daily_publications OWNER TO migration_owner;
ALTER TABLE public.owner_equity_daily_attempts OWNER TO migration_owner;

ALTER TABLE public.owner_equity_daily_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_daily_settings FORCE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_daily_setting_receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_daily_setting_receipts FORCE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_daily_publications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_daily_publications FORCE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_daily_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.owner_equity_daily_attempts FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.owner_equity_daily_settings
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;
REVOKE ALL ON TABLE public.owner_equity_daily_setting_receipts
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;
REVOKE ALL ON TABLE public.owner_equity_daily_publications
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;
REVOKE ALL ON TABLE public.owner_equity_daily_attempts
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;

GRANT SELECT ON TABLE public.owner_equity_daily_settings TO app, worker;
GRANT SELECT ON TABLE public.owner_equity_daily_publications TO app, worker;
GRANT INSERT ON TABLE public.owner_equity_daily_publications TO worker;
GRANT SELECT, INSERT, UPDATE ON TABLE public.owner_equity_daily_attempts TO worker;
GRANT SELECT ON TABLE public.owner_equity_daily_attempts TO app;

CREATE POLICY owner_equity_daily_settings_app_select
    ON public.owner_equity_daily_settings FOR SELECT TO app
    USING (
        owner_user_id = NULLIF(
            pg_catalog.current_setting('app.actor_user_id', true), ''
        )::uuid
    );
CREATE POLICY owner_equity_daily_settings_worker_all
    ON public.owner_equity_daily_settings FOR ALL TO worker USING (true) WITH CHECK (true);
CREATE POLICY owner_equity_daily_settings_owner_all
    ON public.owner_equity_daily_settings FOR ALL TO migration_owner
    USING (
        owner_user_id = NULLIF(
            pg_catalog.current_setting('app.actor_user_id', true), ''
        )::uuid
    )
    WITH CHECK (
        owner_user_id = NULLIF(
            pg_catalog.current_setting('app.actor_user_id', true), ''
        )::uuid
    );

CREATE POLICY owner_equity_daily_setting_receipts_owner_all
    ON public.owner_equity_daily_setting_receipts FOR ALL TO migration_owner
    USING (
        owner_user_id = NULLIF(
            pg_catalog.current_setting('app.actor_user_id', true), ''
        )::uuid
    )
    WITH CHECK (
        owner_user_id = NULLIF(
            pg_catalog.current_setting('app.actor_user_id', true), ''
        )::uuid
    );

CREATE POLICY owner_equity_daily_publications_app_select
    ON public.owner_equity_daily_publications FOR SELECT TO app
    USING (
        owner_user_id = NULLIF(
            pg_catalog.current_setting('app.actor_user_id', true), ''
        )::uuid
    );
CREATE POLICY owner_equity_daily_publications_worker_all
    ON public.owner_equity_daily_publications FOR ALL TO worker USING (true) WITH CHECK (true);
CREATE POLICY owner_equity_daily_publications_owner_all
    ON public.owner_equity_daily_publications FOR ALL TO migration_owner
    USING (
        owner_user_id = NULLIF(
            pg_catalog.current_setting('app.actor_user_id', true), ''
        )::uuid
    )
    WITH CHECK (
        owner_user_id = NULLIF(
            pg_catalog.current_setting('app.actor_user_id', true), ''
        )::uuid
    );

CREATE POLICY owner_equity_daily_attempts_app_select
    ON public.owner_equity_daily_attempts FOR SELECT TO app
    USING (
        owner_user_id = NULLIF(
            pg_catalog.current_setting('app.actor_user_id', true), ''
        )::uuid
    );
CREATE POLICY owner_equity_daily_attempts_worker_all
    ON public.owner_equity_daily_attempts FOR ALL TO worker USING (true) WITH CHECK (true);
CREATE POLICY owner_equity_daily_attempts_owner_all
    ON public.owner_equity_daily_attempts FOR ALL TO migration_owner
    USING (
        owner_user_id = NULLIF(
            pg_catalog.current_setting('app.actor_user_id', true), ''
        )::uuid
    )
    WITH CHECK (
        owner_user_id = NULLIF(
            pg_catalog.current_setting('app.actor_user_id', true), ''
        )::uuid
    );

CREATE FUNCTION public.owner_equity_daily_mutable_guard()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $daily_mutable_guard$
BEGIN
    IF TG_OP = 'DELETE'
       OR NEW.owner_user_id IS DISTINCT FROM OLD.owner_user_id
       OR NEW.id IS DISTINCT FROM OLD.id
    THEN
        RAISE EXCEPTION 'owner equity daily setting identity is immutable'
            USING ERRCODE = '42501';
    END IF;
    RETURN NEW;
END
$daily_mutable_guard$;

ALTER FUNCTION public.owner_equity_daily_mutable_guard() OWNER TO migration_owner;
REVOKE ALL ON FUNCTION public.owner_equity_daily_mutable_guard()
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;

CREATE TRIGGER owner_equity_daily_settings_identity_immutable
    BEFORE UPDATE OR DELETE ON public.owner_equity_daily_settings
    FOR EACH ROW EXECUTE FUNCTION public.owner_equity_daily_mutable_guard();

CREATE FUNCTION public.owner_equity_daily_append_only_guard()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $daily_append_only_guard$
BEGIN
    RAISE EXCEPTION 'owner equity daily lineage is immutable'
        USING ERRCODE = '42501';
END
$daily_append_only_guard$;

ALTER FUNCTION public.owner_equity_daily_append_only_guard() OWNER TO migration_owner;
REVOKE ALL ON FUNCTION public.owner_equity_daily_append_only_guard()
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;

CREATE TRIGGER owner_equity_daily_setting_receipts_immutable
    BEFORE UPDATE OR DELETE ON public.owner_equity_daily_setting_receipts
    FOR EACH ROW EXECUTE FUNCTION public.owner_equity_daily_append_only_guard();

CREATE FUNCTION public.owner_equity_daily_publications_guard()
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

    NEW.published_at := pg_catalog.clock_timestamp();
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

CREATE TRIGGER owner_equity_daily_publications_immutable
    BEFORE INSERT OR UPDATE OR DELETE ON public.owner_equity_daily_publications
    FOR EACH ROW EXECUTE FUNCTION public.owner_equity_daily_publications_guard();

CREATE FUNCTION public.lock_owner_equity_daily_owner(p_owner_user_id uuid)
RETURNS boolean
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $daily_owner_lock$
BEGIN
    IF p_owner_user_id IS NULL THEN
        RETURN false;
    END IF;
    PERFORM 1 FROM public.users AS app_user
     WHERE app_user.id = p_owner_user_id
     FOR SHARE OF app_user;
    IF NOT FOUND THEN
        RETURN false;
    END IF;
    PERFORM 1 FROM public.user_roles AS user_role
     WHERE user_role.user_id = p_owner_user_id
       AND user_role.role_id = 'owner'
     FOR SHARE OF user_role;
    RETURN FOUND;
END
$daily_owner_lock$;

ALTER FUNCTION public.lock_owner_equity_daily_owner(uuid) OWNER TO migration_owner;
REVOKE ALL ON FUNCTION public.lock_owner_equity_daily_owner(uuid)
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;
GRANT EXECUTE ON FUNCTION public.lock_owner_equity_daily_owner(uuid) TO worker;

-- Both the status reader and publisher use the same current-session KRX evidence.
-- Match the retained version and Raw batch before trusting the mutable projection.
CREATE VIEW public.owner_equity_daily_verified_calendar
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
   AND calendar.retrieved_at BETWEEN statement_timestamp() - interval '36 hours' AND statement_timestamp()
   AND version.retrieved_at BETWEEN statement_timestamp() - interval '36 hours' AND statement_timestamp()
   AND batch.retrieved_at BETWEEN statement_timestamp() - interval '36 hours' AND statement_timestamp();

ALTER VIEW public.owner_equity_daily_verified_calendar OWNER TO migration_owner;
REVOKE ALL ON public.owner_equity_daily_verified_calendar
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;
GRANT SELECT ON public.owner_equity_daily_verified_calendar TO app;

CREATE FUNCTION public.lock_owner_equity_daily_calendar(p_session_date date)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $daily_calendar_lock$
DECLARE
    v_session_type text;
BEGIN
    IF p_session_date IS NULL THEN
        RETURN NULL;
    END IF;
    SELECT calendar.session_type
      INTO v_session_type
      FROM public.owner_equity_daily_verified_calendar AS calendar
     WHERE calendar.session_date = p_session_date
     FOR SHARE;
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;
    RETURN v_session_type;
END
$daily_calendar_lock$;

ALTER FUNCTION public.lock_owner_equity_daily_calendar(date) OWNER TO migration_owner;
REVOKE ALL ON FUNCTION public.lock_owner_equity_daily_calendar(date)
    FROM PUBLIC, app, worker, admin, audit_writer, research_writer;
GRANT EXECUTE ON FUNCTION public.lock_owner_equity_daily_calendar(date) TO worker;

CREATE FUNCTION public.lock_owner_equity_daily_entitlements(
    p_owner_user_id uuid,
    p_dataset_id text,
    p_contract_references text[],
    p_entitlement_sha256s text[],
    p_session_date date
)
RETURNS boolean
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $daily_entitlement_lock$
DECLARE
    v_authorized boolean;
BEGIN
    IF p_owner_user_id IS NULL
       OR p_dataset_id IS DISTINCT FROM 'krx_eod_bars'
       OR p_contract_references IS NULL
       OR p_entitlement_sha256s IS NULL
       OR p_session_date IS NULL
       OR pg_catalog.cardinality(p_contract_references) = 0
       OR pg_catalog.cardinality(p_contract_references) > 100
       OR pg_catalog.cardinality(p_contract_references)
            IS DISTINCT FROM pg_catalog.cardinality(p_entitlement_sha256s)
       OR EXISTS (
            SELECT 1
              FROM ROWS FROM (
                       pg_catalog.unnest(p_contract_references),
                       pg_catalog.unnest(p_entitlement_sha256s)
                   ) AS pins(contract_reference, entitlement_sha256)
             WHERE pins.contract_reference IS NULL
                OR pg_catalog.btrim(pins.contract_reference) = ''
                OR pg_catalog.length(pins.contract_reference) > 512
                OR pins.contract_reference ~ '[[:cntrl:]]'
                OR pins.entitlement_sha256 !~ '^sha256:[0-9a-f]{64}$'
       )
    THEN
        RETURN false;
    END IF;

    WITH requested_pairs AS MATERIALIZED (
        SELECT DISTINCT pins.contract_reference, pins.entitlement_sha256
          FROM ROWS FROM (
                   pg_catalog.unnest(p_contract_references),
                   pg_catalog.unnest(p_entitlement_sha256s)
               ) AS pins(contract_reference, entitlement_sha256)
    ),
    locked_entitlements AS MATERIALIZED (
        SELECT entitlement.contract_reference,
               entitlement.contract_document_sha256
          FROM public.data_entitlements AS entitlement
          JOIN requested_pairs AS requested
            ON requested.contract_reference = entitlement.contract_reference
           AND pg_catalog.substring(requested.entitlement_sha256, 8) =
               entitlement.contract_document_sha256
         WHERE entitlement.managed_by = p_owner_user_id
           AND entitlement.status = 'ACTIVE'
           AND entitlement.effective_from <= p_session_date
           AND entitlement.effective_until >= p_session_date
           AND entitlement.covered_datasets @>
               pg_catalog.jsonb_build_array(p_dataset_id)
           AND entitlement.covered_uses @> '["recommendation"]'::jsonb
         FOR SHARE OF entitlement
    )
    SELECT NOT EXISTS (
        SELECT 1
          FROM requested_pairs AS requested
         WHERE NOT EXISTS (
                SELECT 1
                  FROM locked_entitlements AS locked
                 WHERE locked.contract_reference = requested.contract_reference
                   AND locked.contract_document_sha256 =
                       pg_catalog.substring(requested.entitlement_sha256, 8)
         )
    )
      INTO v_authorized;
    RETURN v_authorized;
END
$daily_entitlement_lock$;

ALTER FUNCTION public.lock_owner_equity_daily_entitlements(
    uuid, text, text[], text[], date
) OWNER TO migration_owner;
REVOKE ALL ON FUNCTION public.lock_owner_equity_daily_entitlements(
    uuid, text, text[], text[], date
) FROM PUBLIC, app, admin, audit_writer, research_writer;
GRANT EXECUTE ON FUNCTION public.lock_owner_equity_daily_entitlements(
    uuid, text, text[], text[], date
) TO worker;

CREATE FUNCTION public.set_owner_equity_daily_enabled(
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

    IF p_enabled THEN
        v_today := (pg_catalog.clock_timestamp() AT TIME ZONE 'Asia/Seoul')::date;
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
    VALUES (v_owner_user_id, p_enabled, pg_catalog.clock_timestamp())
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

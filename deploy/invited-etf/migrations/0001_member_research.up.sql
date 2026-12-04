-- Member-only synthetic ETF research schema. The dedicated installer applies
-- this migration only to the isolated invited-member database.
DO $invited_database_guard$
BEGIN
    IF current_database() <> 'lagrange_invited_synthetic' THEN
        RAISE EXCEPTION 'invited ETF schema requires the isolated database'
            USING ERRCODE = '55000';
    END IF;
END
$invited_database_guard$;

CREATE TABLE public.invited_etf_seat_assignments (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slot smallint NOT NULL CHECK (slot BETWEEN 1 AND 5),
    user_id uuid NOT NULL REFERENCES public.users(id),
    granted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    granted_by_user_id uuid REFERENCES public.users(id),
    revoked_at timestamptz,
    revoked_by_user_id uuid REFERENCES public.users(id),
    CONSTRAINT invited_etf_seat_revocation_pair CHECK (
        (revoked_at IS NULL) = (revoked_by_user_id IS NULL)
    ),
    CONSTRAINT invited_etf_seat_identity UNIQUE (id, user_id)
);

CREATE UNIQUE INDEX invited_etf_one_active_user_per_slot
    ON public.invited_etf_seat_assignments(slot)
    WHERE revoked_at IS NULL;
CREATE UNIQUE INDEX invited_etf_one_active_slot_per_user
    ON public.invited_etf_seat_assignments(user_id)
    WHERE revoked_at IS NULL;

CREATE TABLE public.invited_etf_access_grants (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    seat_assignment_id uuid NOT NULL,
    user_id uuid NOT NULL,
    dataset_version text NOT NULL
        CHECK (dataset_version = 'invited-synthetic-etf-v1'),
    use_kind text NOT NULL CHECK (use_kind IN ('recommendation', 'backtest')),
    granted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    granted_by_user_id uuid REFERENCES public.users(id),
    revoked_at timestamptz,
    revoked_by_user_id uuid REFERENCES public.users(id),
    CONSTRAINT invited_etf_grant_revocation_pair CHECK (
        (revoked_at IS NULL) = (revoked_by_user_id IS NULL)
    ),
    CONSTRAINT invited_etf_grant_assignment_user_fk
        FOREIGN KEY (seat_assignment_id, user_id)
        REFERENCES public.invited_etf_seat_assignments(id, user_id)
);

CREATE UNIQUE INDEX invited_etf_one_active_grant_per_use
    ON public.invited_etf_access_grants(
        seat_assignment_id, dataset_version, use_kind
    )
    WHERE revoked_at IS NULL;
CREATE INDEX invited_etf_active_grants_by_user
    ON public.invited_etf_access_grants(user_id, dataset_version, use_kind)
    WHERE revoked_at IS NULL;

CREATE TABLE public.invited_etf_publications (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    as_of date NOT NULL,
    dataset_version text NOT NULL
        CHECK (dataset_version = 'invited-synthetic-etf-v1'),
    strategy_version text NOT NULL
        CHECK (strategy_version = 'inverse_volatility@1.0.0'),
    benchmark text NOT NULL
        CHECK (benchmark = 'equal_weight_buy_and_hold_synthetic_universe_v1'),
    generator_commit text NOT NULL CHECK (generator_commit ~ '^[0-9a-f]{40}$'),
    dataset_fingerprint text NOT NULL CHECK (dataset_fingerprint ~ '^[0-9a-f]{64}$'),
    engine_version text NOT NULL CHECK (engine_version = '1.231.0'),
    cost_assumption jsonb NOT NULL CHECK (
        jsonb_typeof(cost_assumption) = 'object'
        AND cost_assumption ?& ARRAY[
            'profile_id', 'version', 'commission_rate',
            'min_commission_krw', 'sell_tax_rate', 'slippage_bps'
        ]
        AND jsonb_typeof(cost_assumption->'profile_id') = 'string'
        AND jsonb_typeof(cost_assumption->'version') = 'string'
        AND jsonb_typeof(cost_assumption->'commission_rate') = 'number'
        AND jsonb_typeof(cost_assumption->'min_commission_krw') = 'number'
        AND jsonb_typeof(cost_assumption->'sell_tax_rate') = 'number'
        AND jsonb_typeof(cost_assumption->'slippage_bps') = 'number'
    ),
    earliest_start date NOT NULL,
    -- Exact immutable eligible-session set prevents the API from reimplementing
    -- even the synthetic calendar when validating requested periods.
    session_dates jsonb NOT NULL CHECK (
        jsonb_typeof(session_dates) = 'array'
        AND jsonb_array_length(session_dates) BETWEEN 2 AND 756
    ),
    targets jsonb NOT NULL CHECK (jsonb_typeof(targets) = 'array'),
    baseline jsonb NOT NULL CHECK (
        jsonb_typeof(baseline) = 'object'
        AND baseline ?& ARRAY[
            'start_date', 'end_date', 'total_return_pct', 'max_drawdown_pct'
        ]
    ),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT invited_etf_publication_start_check CHECK (earliest_start <= as_of),
    CONSTRAINT invited_etf_publication_as_of_dataset_strategy_key
        UNIQUE (as_of, dataset_version, strategy_version)
);

CREATE INDEX invited_etf_publications_latest
    ON public.invited_etf_publications(as_of DESC, created_at DESC);

CREATE TABLE public.invited_etf_runs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    publication_id uuid NOT NULL
        REFERENCES public.invited_etf_publications(id),
    owner_user_id uuid NOT NULL REFERENCES public.users(id),
    start_date date NOT NULL,
    end_date date NOT NULL,
    status text NOT NULL CHECK (status IN ('queued', 'running', 'completed', 'failed')),
    result jsonb,
    error_code text CHECK (
        error_code IS NULL OR error_code IN (
            'ENGINE_UNAVAILABLE', 'INPUT_INVALID',
            'CALCULATION_FAILED', 'WORKER_TIMEOUT', 'ACCESS_REVOKED'
        )
    ),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    started_at timestamptz,
    completed_at timestamptz,
    worker_claimed_at timestamptz,
    claim_token uuid,
    lease_until timestamptz,
    CONSTRAINT invited_etf_run_window_check CHECK (start_date <= end_date),
    CONSTRAINT invited_etf_run_result_shape CHECK (
        result IS NULL OR (
            jsonb_typeof(result) = 'object'
            AND result ?& ARRAY[
                'start_date', 'end_date', 'total_return_pct', 'max_drawdown_pct'
            ]
        )
    ),
    CONSTRAINT invited_etf_run_claim_token_status CHECK (
        (status = 'running') = (claim_token IS NOT NULL)
    ),
    CONSTRAINT invited_etf_run_lease_status CHECK (
        (status = 'running') = (lease_until IS NOT NULL)
    ),
    CONSTRAINT invited_etf_run_claim_timestamp CHECK (
        status <> 'running' OR worker_claimed_at IS NOT NULL
    ),
    CONSTRAINT invited_etf_run_terminal_shape CHECK (
        (status = 'completed' AND result IS NOT NULL AND error_code IS NULL AND completed_at IS NOT NULL)
        OR (status = 'failed' AND result IS NULL AND error_code IS NOT NULL AND completed_at IS NOT NULL)
        OR (status IN ('queued', 'running') AND result IS NULL AND error_code IS NULL AND completed_at IS NULL)
    ),
    CONSTRAINT invited_etf_run_publication_actor_window_key
        UNIQUE (publication_id, owner_user_id, start_date, end_date)
);

CREATE INDEX invited_etf_runs_owner_created
    ON public.invited_etf_runs(owner_user_id, created_at DESC);
CREATE INDEX invited_etf_runs_worker_claim
    ON public.invited_etf_runs(status, lease_until, created_at)
    WHERE status IN ('queued', 'running');

CREATE TABLE public.invited_etf_daily_state (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    dataset_version text NOT NULL
        CHECK (dataset_version = 'invited-synthetic-etf-v1'),
    expected_as_of date,
    expected_publication_due_at timestamptz,
    next_expected_as_of date,
    next_session_opens_at timestamptz,
    next_publication_due_at timestamptz,
    last_success_publication_id uuid
        REFERENCES public.invited_etf_publications(id),
    last_attempt_at timestamptz,
    last_error_code text CHECK (
        last_error_code IS NULL OR last_error_code IN (
            'ENGINE_UNAVAILABLE', 'INPUT_INVALID',
            'CALCULATION_FAILED', 'WORKER_TIMEOUT', 'ACCESS_REVOKED'
        )
    ),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT invited_etf_daily_expected_due_pair CHECK (
        (expected_as_of IS NULL) = (expected_publication_due_at IS NULL)
    ),
    CONSTRAINT invited_etf_daily_successor_schedule_pair CHECK (
        (next_expected_as_of IS NULL) = (next_session_opens_at IS NULL)
        AND (next_session_opens_at IS NULL) = (next_publication_due_at IS NULL)
        AND (
            next_expected_as_of IS NULL
            OR (
                expected_as_of IS NOT NULL
                AND next_expected_as_of > expected_as_of
                AND next_session_opens_at < next_publication_due_at
            )
        )
    )
);

INSERT INTO public.invited_etf_daily_state(singleton, dataset_version)
VALUES (true, 'invited-synthetic-etf-v1');

-- Shared immutable publication metadata. Only the isolated worker inserts it;
-- neither the app role nor the worker can rewrite or delete published facts.
ALTER TABLE public.invited_etf_publications ENABLE ROW LEVEL SECURITY;
CREATE POLICY invited_etf_publications_read
    ON public.invited_etf_publications FOR SELECT TO app, worker
    USING (true);
CREATE POLICY invited_etf_publications_worker_insert
    ON public.invited_etf_publications FOR INSERT TO worker
    WITH CHECK (
        dataset_version = 'invited-synthetic-etf-v1'
        AND strategy_version = 'inverse_volatility@1.0.0'
        AND benchmark = 'equal_weight_buy_and_hold_synthetic_universe_v1'
    );
GRANT SELECT ON TABLE public.invited_etf_publications TO app, worker;
GRANT INSERT ON TABLE public.invited_etf_publications TO worker;

-- The worker writes one status row. The API sees only the expected date and
-- last successful immutable publication, never provider/runtime diagnostics.
ALTER TABLE public.invited_etf_daily_state ENABLE ROW LEVEL SECURITY;
CREATE POLICY invited_etf_daily_state_read
    ON public.invited_etf_daily_state FOR SELECT TO app, worker
    USING (true);
CREATE POLICY invited_etf_daily_state_worker_update
    ON public.invited_etf_daily_state FOR UPDATE TO worker
    USING (true)
    WITH CHECK (dataset_version = 'invited-synthetic-etf-v1');
GRANT SELECT ON TABLE public.invited_etf_daily_state TO app, worker;
GRANT UPDATE (
    expected_as_of,
    expected_publication_due_at,
    next_expected_as_of,
    next_session_opens_at,
    next_publication_due_at,
    last_success_publication_id,
    last_attempt_at,
    last_error_code,
    updated_at
) ON TABLE public.invited_etf_daily_state TO worker;

-- Seat/grant rows are visible to their user only. Provisioning and revocation
-- stay in the isolated migration-owner/operator path; app receives no writes.
ALTER TABLE public.invited_etf_seat_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.invited_etf_seat_assignments FORCE ROW LEVEL SECURITY;
CREATE POLICY invited_etf_seats_app_read
    ON public.invited_etf_seat_assignments FOR SELECT TO app
    USING (user_id = NULLIF(current_setting('app.actor_user_id', true), '')::uuid);
CREATE POLICY invited_etf_seats_migration_owner
    ON public.invited_etf_seat_assignments FOR ALL TO migration_owner
    USING (true) WITH CHECK (true);
CREATE POLICY invited_etf_seats_worker_read
    ON public.invited_etf_seat_assignments FOR SELECT TO worker
    USING (true);
GRANT SELECT ON TABLE public.invited_etf_seat_assignments TO app;
GRANT SELECT ON TABLE public.invited_etf_seat_assignments TO worker;

ALTER TABLE public.invited_etf_access_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.invited_etf_access_grants FORCE ROW LEVEL SECURITY;
CREATE POLICY invited_etf_grants_app_read
    ON public.invited_etf_access_grants FOR SELECT TO app
    USING (user_id = NULLIF(current_setting('app.actor_user_id', true), '')::uuid);
CREATE POLICY invited_etf_grants_migration_owner
    ON public.invited_etf_access_grants FOR ALL TO migration_owner
    USING (true) WITH CHECK (true);
CREATE POLICY invited_etf_grants_worker_read
    ON public.invited_etf_access_grants FOR SELECT TO worker
    USING (true);
GRANT SELECT ON TABLE public.invited_etf_access_grants TO app;
GRANT SELECT ON TABLE public.invited_etf_access_grants TO worker;

-- Reruns are private tenant rows. The worker role is trusted only inside this
-- dedicated database and can read seat/grant rows only for authorization checks.
ALTER TABLE public.invited_etf_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.invited_etf_runs FORCE ROW LEVEL SECURITY;
CREATE POLICY invited_etf_runs_app
    ON public.invited_etf_runs FOR ALL TO app
    USING (owner_user_id = NULLIF(current_setting('app.actor_user_id', true), '')::uuid)
    WITH CHECK (owner_user_id = NULLIF(current_setting('app.actor_user_id', true), '')::uuid);
CREATE POLICY invited_etf_runs_migration_owner
    ON public.invited_etf_runs FOR ALL TO migration_owner
    USING (owner_user_id = NULLIF(current_setting('app.actor_user_id', true), '')::uuid)
    WITH CHECK (owner_user_id = NULLIF(current_setting('app.actor_user_id', true), '')::uuid);
CREATE POLICY invited_etf_runs_worker
    ON public.invited_etf_runs FOR ALL TO worker
    USING (true) WITH CHECK (true);
GRANT SELECT, INSERT ON TABLE public.invited_etf_runs TO app;
GRANT SELECT ON TABLE public.invited_etf_runs TO worker;
GRANT UPDATE (
    status,
    result,
    error_code,
    updated_at,
    started_at,
    completed_at,
    worker_claimed_at,
    claim_token,
    lease_until
) ON TABLE public.invited_etf_runs TO worker;

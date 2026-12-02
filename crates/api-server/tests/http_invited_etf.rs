//! Opt-in HTTP/PostgreSQL contract test for the isolated invited-member API.
//!
//! This test never reads DATABASE_URL and never creates or drops a database.
//! It runs only when INVITED_ETF_QA=1 and every role URL names the exact
//! loopback QA database. The parent-owned hosted job provisions that fresh DB.

use api_server::http::api_router;
use api_server::http::state::{
    ApiConfig, ApiState, InvitedEtfMode, OwnerBetaAccessMode, OwnerBetaEquitySignalsMode,
    OwnerBetaPaperMode, OwnerBetaPriceInputMode, OwnerIntradayQuoteReadConfig,
    system_candidate_eod_ready, system_intraday_now, system_seoul_today,
};
use auth::sessions::cookie;
use axum::body::{Body, to_bytes};
use axum::http::{Method, Request, StatusCode, header};
use chrono::{DateTime, NaiveDate, Utc};
use serde_json::Value;
use sqlx::migrate::Migrator;
use sqlx::postgres::{PgConnectOptions, PgPoolOptions};
use sqlx::{FromRow, PgPool};
use std::env;
use std::str::FromStr;
use std::time::Duration;
use tower::ServiceExt;
use uuid::Uuid;

static MIGRATOR: Migrator = sqlx::migrate!("../../migrations");
const MEMBER_MIGRATION: &str =
    include_str!("../../../deploy/invited-etf/migrations/0001_member_research.up.sql");
const QA_DATABASE: &str = "lagrange_invited_synthetic";
const SEAT_LOCK: &str = "SELECT pg_advisory_xact_lock(190345720, 2)";

#[derive(Clone)]
struct TestUser {
    id: Uuid,
    cookie_value: String,
    csrf_token: String,
}

struct Pools {
    app: PgPool,
    admin: PgPool,
    audit: PgPool,
    migration: PgPool,
    worker: PgPool,
}

#[derive(Debug, Clone, FromRow)]
struct DailyStateBackup {
    expected_as_of: Option<NaiveDate>,
    expected_publication_due_at: Option<DateTime<Utc>>,
    next_expected_as_of: Option<NaiveDate>,
    next_session_opens_at: Option<DateTime<Utc>>,
    next_publication_due_at: Option<DateTime<Utc>>,
    last_success_publication_id: Option<Uuid>,
    last_attempt_at: Option<DateTime<Utc>>,
    last_error_code: Option<String>,
    updated_at: DateTime<Utc>,
}

struct Fixture {
    publication_id: Uuid,
    users: Vec<TestUser>,
    seat_ids: Vec<Uuid>,
    prior_daily_state: DailyStateBackup,
}

#[tokio::test]
async fn invited_etf_http_contract_is_private_and_isolated() {
    if env::var("INVITED_ETF_QA").ok().as_deref() != Some("1") {
        eprintln!("skipping hosted invited ETF QA; set INVITED_ETF_QA=1 to opt in");
        return;
    }

    let run_id = Uuid::new_v4();
    let pools = qa_pools().await;
    MIGRATOR
        .run(&pools.migration)
        .await
        .unwrap_or_else(|_| panic!("canonical QA migrations failed"));
    install_member_schema(&pools.migration).await;
    verify_privileges(&pools.migration).await;
    let state = ApiState::from_pools(
        api_config(qa_url("INVITED_ETF_QA_DATABASE_URL")),
        pools.app.clone(),
        pools.admin.clone(),
        pools.audit.clone(),
    )
    .await
    .unwrap_or_else(|_| panic!("isolated QA API state failed"));
    let app = api_router(state.clone());
    let fixture = seed_fixture(&pools, run_id).await;

    let checks = exercise_http(&app, &pools, &fixture).await;
    let cleanup = cleanup_fixture(&pools, &fixture).await;
    drop(app);
    drop(state);
    pools.app.close().await;
    pools.admin.close().await;
    pools.audit.close().await;
    pools.worker.close().await;
    pools.migration.close().await;

    if let Err(error) = cleanup {
        panic!("invited ETF QA fixture cleanup failed: {error}");
    }
    if let Err(error) = checks {
        panic!("invited ETF HTTP contract failed: {error}");
    }
}

async fn qa_pools() -> Pools {
    let urls = [
        ("INVITED_ETF_QA_DATABASE_URL", "app"),
        ("INVITED_ETF_QA_ADMIN_DATABASE_URL", "admin"),
        ("INVITED_ETF_QA_AUDIT_DATABASE_URL", "audit_writer"),
        ("INVITED_ETF_QA_MIGRATION_DATABASE_URL", "migration_owner"),
        ("INVITED_ETF_QA_WORKER_DATABASE_URL", "worker"),
    ];
    let mut parsed = Vec::new();
    for (key, role) in urls {
        let value = env::var(key).unwrap_or_else(|_| panic!("missing {key}"));
        let options =
            PgConnectOptions::from_str(&value).unwrap_or_else(|_| panic!("invalid {key}"));
        assert!(
            matches!(
                options.get_host().to_ascii_lowercase().as_str(),
                "localhost" | "127.0.0.1" | "::1"
            ),
            "{key} must use loopback"
        );
        assert_eq!(options.get_database(), Some(QA_DATABASE), "{key} database");
        assert_eq!(options.get_username(), role, "{key} role");
        parsed.push((
            key,
            options.get_host().to_owned(),
            options.get_port(),
            value,
        ));
    }
    let (_, expected_host, expected_port, _) = &parsed[0];
    assert!(
        parsed
            .iter()
            .all(|(_, host, port, _)| host == expected_host && port == expected_port),
        "QA role URLs must share one loopback PostgreSQL instance"
    );

    let app = connect_pool("INVITED_ETF_QA_DATABASE_URL", &parsed[0].3, 4).await;
    let admin = connect_pool("INVITED_ETF_QA_ADMIN_DATABASE_URL", &parsed[1].3, 3).await;
    let audit = connect_pool("INVITED_ETF_QA_AUDIT_DATABASE_URL", &parsed[2].3, 2).await;
    let migration = connect_pool("INVITED_ETF_QA_MIGRATION_DATABASE_URL", &parsed[3].3, 4).await;
    let worker = connect_pool("INVITED_ETF_QA_WORKER_DATABASE_URL", &parsed[4].3, 3).await;
    for pool in [&app, &admin, &audit, &migration, &worker] {
        let database: String = sqlx::query_scalar("SELECT current_database()")
            .fetch_one(pool)
            .await
            .unwrap_or_else(|_| panic!("QA database identity query failed"));
        assert_eq!(database, QA_DATABASE, "connected to exact QA database");
    }
    Pools {
        app,
        admin,
        audit,
        migration,
        worker,
    }
}

async fn connect_pool(key: &'static str, url: &str, max_connections: u32) -> PgPool {
    PgPoolOptions::new()
        .max_connections(max_connections)
        .acquire_timeout(Duration::from_secs(10))
        .connect(url)
        .await
        .unwrap_or_else(|_| panic!("{key} QA database connection failed"))
}

fn qa_url(key: &str) -> String {
    env::var(key).unwrap_or_else(|_| panic!("missing {key}"))
}

async fn install_member_schema(pool: &PgPool) {
    let mut tx = pool
        .begin()
        .await
        .unwrap_or_else(|_| panic!("QA member migration transaction failed"));
    let existing: i64 = sqlx::query_scalar(
        "SELECT count(*)::bigint FROM pg_catalog.pg_tables \
         WHERE schemaname='public' AND tablename LIKE 'invited_etf_%'",
    )
    .fetch_one(&mut *tx)
    .await
    .unwrap_or_else(|_| panic!("QA member migration inventory failed"));
    match existing {
        0 => {
            sqlx::raw_sql(MEMBER_MIGRATION)
                .execute(&mut *tx)
                .await
                .unwrap_or_else(|_| panic!("isolated member migration failed"));
        }
        5 => {}
        _ => panic!("partial invited ETF schema found; refusing QA mutation"),
    }
    tx.commit()
        .await
        .unwrap_or_else(|_| panic!("QA member migration commit failed"));
}

async fn verify_privileges(pool: &PgPool) {
    let checks: (bool, bool, bool, bool, bool, bool, bool, bool, bool) = sqlx::query_as(
        "SELECT \
            has_table_privilege('app','public.invited_etf_seat_assignments','SELECT'), \
            NOT has_table_privilege('app','public.invited_etf_seat_assignments','INSERT'), \
            has_table_privilege('worker','public.invited_etf_seat_assignments','SELECT'), \
            NOT has_table_privilege('worker','public.invited_etf_access_grants','UPDATE'), \
            has_table_privilege('worker','public.invited_etf_publications','INSERT'), \
            NOT has_table_privilege('app','public.invited_etf_publications','INSERT'), \
            has_table_privilege('app','public.invited_etf_runs','INSERT'), \
            NOT has_table_privilege('app','public.invited_etf_runs','UPDATE'), \
            has_column_privilege('worker','public.invited_etf_runs','claim_token','UPDATE')",
    )
    .fetch_one(pool)
    .await
    .unwrap_or_else(|_| panic!("invited ETF privilege probe failed"));
    assert!(
        checks.0
            && checks.1
            && checks.2
            && checks.3
            && checks.4
            && checks.5
            && checks.6
            && checks.7
            && checks.8,
        "invited ETF role privileges are narrower than required"
    );
    let forced_rls: i64 = sqlx::query_scalar(
        "SELECT count(*)::bigint FROM pg_catalog.pg_class c \
         JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace \
         WHERE n.nspname='public' \
           AND c.relname IN ('invited_etf_seat_assignments','invited_etf_access_grants','invited_etf_runs') \
           AND c.relrowsecurity AND c.relforcerowsecurity",
    )
    .fetch_one(pool)
    .await
    .unwrap_or_else(|_| panic!("invited ETF RLS probe failed"));
    assert_eq!(forced_rls, 3, "private member tables require forced RLS");
}

fn api_config(app_url: String) -> ApiConfig {
    ApiConfig {
        cursor_secret: [0x19; 32],
        max_jobs_per_owner: 1,
        recommendation_dataset: job_queue::recommendation::input::DatasetPin {
            id: Uuid::from_u128(0x1901),
            dataset_id: "invited-synthetic-etf".to_owned(),
            version: "invited-synthetic-etf-v1".to_owned(),
            curated_version: 1,
            manifest_sha256: "a".repeat(64),
        },
        db_url: app_url,
        step_up_max_auth_age_secs: 900,
        artifact_root: std::path::PathBuf::from("/unused-invited-etf-qa"),
        seoul_today: system_seoul_today,
        candidate_eod_ready: system_candidate_eod_ready,
        code_commit: "1".repeat(40),
        owner_beta_access: OwnerBetaAccessMode::Disabled,
        invited_etf_mode: InvitedEtfMode::Synthetic,
        owner_beta_paper: OwnerBetaPaperMode::Disabled,
        owner_beta_paper_off_consent_enabled: false,
        owner_beta_price_input: OwnerBetaPriceInputMode::Disabled,
        owner_beta_daily: job_queue::owner_beta::runner::daily_runtime::DailyProcessMode::Disabled,
        owner_beta_equity_signals: OwnerBetaEquitySignalsMode::Disabled,
        stock_price_beta_artifact_root: std::path::PathBuf::from("/unused-invited-etf-qa"),
        owner_equity_v2_pins: None,
        owner_equity_v2_api_artifact_root: None,
        owner_intraday_quotes: OwnerIntradayQuoteReadConfig::Disabled,
        owner_market_stream:
            api_server::http::owner_market_stream_config::MarketStreamReadConfig::Disabled,
        intraday_now: system_intraday_now,
    }
}

async fn seed_fixture(pools: &Pools, run_id: Uuid) -> Fixture {
    let mut tx = pools
        .migration
        .begin()
        .await
        .unwrap_or_else(|_| panic!("QA fixture transaction failed"));
    let prior_daily_state = sqlx::query_as::<_, DailyStateBackup>(
        "SELECT expected_as_of, expected_publication_due_at, next_expected_as_of, \
                next_session_opens_at, next_publication_due_at, last_success_publication_id, \
                last_attempt_at, last_error_code, updated_at \
         FROM public.invited_etf_daily_state WHERE singleton=true FOR UPDATE",
    )
    .fetch_one(&mut *tx)
    .await
    .unwrap_or_else(|_| panic!("QA daily state row missing"));
    let active_seats: i64 = sqlx::query_scalar(
        "SELECT count(*)::bigint FROM public.invited_etf_seat_assignments WHERE revoked_at IS NULL",
    )
    .fetch_one(&mut *tx)
    .await
    .unwrap_or_else(|_| panic!("QA active seat check failed"));
    assert_eq!(
        active_seats, 0,
        "QA fixture requires no pre-existing active seats"
    );

    let mut users = Vec::new();
    for index in 0..6 {
        let id: Uuid = sqlx::query_scalar(
            "INSERT INTO public.users(issuer, subject, email, display_name) \
             VALUES ($1, $2, $3, $4) RETURNING id",
        )
        .bind("https://invited-etf-qa.invalid")
        .bind(format!("{run_id}-{index}"))
        .bind(format!("{run_id}-{index}@invited-etf-qa.invalid"))
        .bind(format!("Synthetic QA {index}"))
        .fetch_one(&mut *tx)
        .await
        .unwrap_or_else(|_| panic!("QA synthetic identity insert failed"));
        sqlx::query("INSERT INTO public.user_roles(user_id, role_id) VALUES ($1, 'member')")
            .bind(id)
            .execute(&mut *tx)
            .await
            .unwrap_or_else(|_| panic!("QA member role insert failed"));
        let cookie_value = format!("invited-etf-qa-{run_id}-{index}");
        let csrf_token = format!("csrf-invited-etf-qa-{run_id}-{index}");
        let session_hash = cookie::hash(&cookie_value);
        let csrf_hash = auth::csrf::hash_token(&csrf_token);
        sqlx::query("SELECT set_config('app.actor_user_id', $1, true)")
            .bind(id.to_string())
            .execute(&mut *tx)
            .await
            .unwrap_or_else(|_| panic!("QA session actor context failed"));
        sqlx::query(
            "INSERT INTO public.web_sessions(user_id, session_hash, csrf_hash, expires_at) \
             VALUES ($1, $2, $3, now() + interval '1 hour')",
        )
        .bind(id)
        .bind(session_hash)
        .bind(csrf_hash)
        .execute(&mut *tx)
        .await
        .unwrap_or_else(|_| panic!("QA session insert failed"));
        users.push(TestUser {
            id,
            cookie_value,
            csrf_token,
        });
    }

    let mut seat_ids = Vec::new();
    for (index, user) in users.iter().take(5).enumerate() {
        let seat_id: Uuid = sqlx::query_scalar(
            "INSERT INTO public.invited_etf_seat_assignments(slot, user_id) \
             VALUES ($1, $2) RETURNING id",
        )
        .bind((index + 1) as i16)
        .bind(user.id)
        .fetch_one(&mut *tx)
        .await
        .unwrap_or_else(|_| panic!("QA seat assignment failed"));
        for use_kind in ["recommendation", "backtest"] {
            sqlx::query(
                "INSERT INTO public.invited_etf_access_grants \
                 (seat_assignment_id, user_id, dataset_version, use_kind) \
                 VALUES ($1, $2, 'invited-synthetic-etf-v1', $3)",
            )
            .bind(seat_id)
            .bind(user.id)
            .bind(use_kind)
            .execute(&mut *tx)
            .await
            .unwrap_or_else(|_| panic!("QA use grant failed"));
        }
        seat_ids.push(seat_id);
    }

    let as_of = NaiveDate::from_ymd_opt(2020, 1, 6).unwrap();
    let earliest_start = NaiveDate::from_ymd_opt(2020, 1, 2).unwrap();
    let due_at = DateTime::parse_from_rfc3339("2020-01-06T06:30:00Z")
        .unwrap()
        .with_timezone(&Utc);
    let publication_id: Uuid = sqlx::query_scalar(
        "INSERT INTO public.invited_etf_publications \
         (as_of, dataset_version, strategy_version, benchmark, generator_commit, \
          dataset_fingerprint, engine_version, cost_assumption, earliest_start, session_dates, targets, baseline) \
         VALUES ($1, 'invited-synthetic-etf-v1', 'inverse_volatility@1.0.0', \
                 'equal_weight_buy_and_hold_synthetic_universe_v1', $2, $3, '1.231.0', \
                 $4, $5, $6, $7, $8) RETURNING id",
    )
    .bind(as_of)
    .bind("1".repeat(40))
    .bind("2".repeat(64))
    .bind(serde_json::json!({
        "profile_id": "KRX_ETF_DEFAULT",
        "version": "1",
        "commission_rate": 0.00015,
        "min_commission_krw": 1000,
        "sell_tax_rate": 0.0,
        "slippage_bps": 10
    }))
    .bind(earliest_start)
    .bind(serde_json::json!(["2020-01-02", "2020-01-03", "2020-01-06"]))
    .bind(serde_json::json!([{
        "symbol": "SIM001",
        "reason": "Synthetic allocation",
        "weight_pct": 100.0
    }]))
    .bind(serde_json::json!({
        "start_date": "2020-01-02",
        "end_date": "2020-01-06",
        "total_return_pct": 8.5,
        "max_drawdown_pct": -4.25
    }))
    .fetch_one(&mut *tx)
    .await
    .unwrap_or_else(|_| panic!("QA synthetic publication insert failed"));

    sqlx::query(
        "UPDATE public.invited_etf_daily_state \
         SET expected_as_of=$1, expected_publication_due_at=$2, \
             next_expected_as_of='2020-01-07', next_session_opens_at='2020-01-07 00:00:00+00', \
             next_publication_due_at='2020-01-07 06:30:00+00', \
             last_success_publication_id=$3, last_attempt_at=clock_timestamp(), \
             last_error_code=NULL, updated_at=clock_timestamp() WHERE singleton=true",
    )
    .bind(as_of)
    .bind(due_at)
    .bind(publication_id)
    .execute(&mut *tx)
    .await
    .unwrap_or_else(|_| panic!("QA daily publication state update failed"));
    tx.commit()
        .await
        .unwrap_or_else(|_| panic!("QA fixture commit failed"));

    Fixture {
        publication_id,
        users,
        seat_ids,
        prior_daily_state,
    }
}

async fn exercise_http(app: &axum::Router, pools: &Pools, fixture: &Fixture) -> Result<(), String> {
    let active_seats: i64 = sqlx::query_scalar(
        "SELECT count(*)::bigint FROM public.invited_etf_seat_assignments WHERE revoked_at IS NULL",
    )
    .fetch_one(&pools.migration)
    .await
    .map_err(|_| "QA active seat count failed")?;
    if active_seats != 5 {
        return Err("all five fixed seat slots were not provisionable".to_owned());
    }
    let worker_seats: i64 = sqlx::query_scalar(
        "SELECT count(*)::bigint FROM public.invited_etf_seat_assignments WHERE revoked_at IS NULL",
    )
    .fetch_one(&pools.worker)
    .await
    .map_err(|_| "worker cannot read active seats")?;
    if worker_seats != 5 {
        return Err("worker cannot see all active seats for claim-time checks".to_owned());
    }
    if !sixth_active_seat_rejected(pools, fixture.users.get(5).ok_or("QA outsider missing")?)
        .await?
    {
        return Err("schema accepted a sixth fixed seat".to_owned());
    }

    for member in fixture.users.iter().take(5) {
        let (status, body) = send(
            app,
            "GET",
            "/api/v1/invited-etf/today",
            Some(member),
            false,
            None,
        )
        .await?;
        if status != StatusCode::OK
            || body["publication"]["id"] != fixture.publication_id.to_string()
        {
            return Err("an active invited seat did not receive the shared publication".to_owned());
        }
    }
    let (outsider_status, _) = send(
        app,
        "GET",
        "/api/v1/invited-etf/today",
        fixture.users.get(5),
        false,
        None,
    )
    .await?;
    if outsider_status != StatusCode::FORBIDDEN {
        return Err("an unseated member read the shared publication".to_owned());
    }

    for use_kind in ["recommendation", "backtest"] {
        set_grant_revoked(pools, fixture, use_kind, true).await?;
        let (status, _) = send(
            app,
            "GET",
            "/api/v1/invited-etf/today",
            fixture.users.first(),
            false,
            None,
        )
        .await?;
        if status != StatusCode::FORBIDDEN {
            return Err(format!(
                "today read survived revocation of {use_kind} purpose"
            ));
        }
        set_grant_revoked(pools, fixture, use_kind, false).await?;
    }

    let no_csrf = send(
        app,
        "POST",
        &format!(
            "/api/v1/invited-etf/publications/{}/runs",
            fixture.publication_id
        ),
        fixture.users.first(),
        false,
        Some(serde_json::json!({"start_date":"2020-01-02","end_date":"2020-01-06"})),
    )
    .await?;
    if no_csrf.0 != StatusCode::FORBIDDEN || no_csrf.1["error"]["code"] != "CSRF_DENIED" {
        return Err("run submission did not enforce the real session CSRF token".to_owned());
    }

    let unsupported_window = send(
        app,
        "POST",
        &format!(
            "/api/v1/invited-etf/publications/{}/runs",
            fixture.publication_id
        ),
        fixture.users.first(),
        true,
        Some(serde_json::json!({"start_date":"2020-01-04","end_date":"2020-01-05"})),
    )
    .await?;
    if unsupported_window.0 != StatusCode::BAD_REQUEST
        || unsupported_window.1["error"]["code"] != "INVALID_DATE"
    {
        return Err("session-free period was queued instead of rejected".to_owned());
    }
    let one_session = send(
        app,
        "POST",
        &format!(
            "/api/v1/invited-etf/publications/{}/runs",
            fixture.publication_id
        ),
        fixture.users.first(),
        true,
        Some(serde_json::json!({"start_date":"2020-01-02","end_date":"2020-01-02"})),
    )
    .await?;
    if one_session.0 != StatusCode::BAD_REQUEST || one_session.1["error"]["code"] != "INVALID_DATE"
    {
        return Err("one-session window was queued instead of rejected".to_owned());
    }

    let override_body = send(
        app,
        "POST",
        &format!(
            "/api/v1/invited-etf/publications/{}/runs",
            fixture.publication_id
        ),
        fixture.users.first(),
        true,
        Some(serde_json::json!({
            "start_date":"2020-01-02",
            "end_date":"2020-01-06",
            "dataset_version":"owner-data"
        })),
    )
    .await?;
    if override_body.0 != StatusCode::BAD_REQUEST
        || override_body.1["error"]["code"] != "INVALID_PARAMETER"
    {
        return Err("run request accepted a dataset override".to_owned());
    }

    let run_path = format!(
        "/api/v1/invited-etf/publications/{}/runs",
        fixture.publication_id
    );
    let body = serde_json::json!({"start_date":"2020-01-02","end_date":"2020-01-06"});
    let (created_status, created) = send(
        app,
        "POST",
        &run_path,
        fixture.users.first(),
        true,
        Some(body.clone()),
    )
    .await?;
    if created_status != StatusCode::ACCEPTED || created["status"] != "queued" {
        return Err("period-only run was not queued".to_owned());
    }
    let run_id = created["id"].as_str().ok_or("run ID missing")?.to_owned();
    let (duplicate_status, duplicate) = send(
        app,
        "POST",
        &run_path,
        fixture.users.first(),
        true,
        Some(body),
    )
    .await?;
    if duplicate_status != StatusCode::OK || duplicate["id"] != run_id {
        return Err(
            "duplicate publication/actor/window did not return its existing run".to_owned(),
        );
    }

    let run_get = format!("/api/v1/invited-etf/runs/{run_id}");
    let (queued_status, queued) =
        send(app, "GET", &run_get, fixture.users.first(), false, None).await?;
    if queued_status != StatusCode::OK
        || queued["status"] != "queued"
        || !queued["result"].is_null()
    {
        return Err("actor could not read their queued run".to_owned());
    }
    let (foreign_status, _) = send(app, "GET", &run_get, fixture.users.get(1), false, None).await?;
    if foreign_status != StatusCode::NOT_FOUND {
        return Err("another invited member could read the private run".to_owned());
    }

    mark_worker_success(
        pools,
        &fixture.users[0],
        Uuid::parse_str(&run_id).map_err(|_| "run ID invalid")?,
    )
    .await?;
    let (completed_status, completed) =
        send(app, "GET", &run_get, fixture.users.first(), false, None).await?;
    if completed_status != StatusCode::OK
        || completed["status"] != "completed"
        || completed["result"]["start_date"] != "2020-01-02"
        || completed["result"]["end_date"] != "2020-01-06"
        || completed["result"]["total_return_pct"] != 4.5
        || completed["result"]["max_drawdown_pct"] != -2.25
    {
        return Err("worker result was not returned in the period-only response shape".to_owned());
    }

    let (generic_status, _) = send(
        app,
        "GET",
        "/api/v1/backtests",
        fixture.users.first(),
        false,
        None,
    )
    .await?;
    if generic_status != StatusCode::NOT_FOUND {
        return Err("generic backtest route is mounted in the invited API".to_owned());
    }

    set_grant_revoked(pools, fixture, "backtest", true).await?;
    let (revoked_status, _) =
        send(app, "GET", &run_get, fixture.users.first(), false, None).await?;
    if revoked_status != StatusCode::NOT_FOUND {
        return Err("revoked backtest grant did not hide the private run".to_owned());
    }
    Ok(())
}

async fn sixth_active_seat_rejected(pools: &Pools, user: &TestUser) -> Result<bool, String> {
    let mut tx = pools
        .migration
        .begin()
        .await
        .map_err(|_| "seat capacity probe begin failed")?;
    let result = sqlx::query(
        "INSERT INTO public.invited_etf_seat_assignments(slot, user_id) VALUES (6, $1)",
    )
    .bind(user.id)
    .execute(&mut *tx)
    .await;
    let rejected_by_check = result
        .err()
        .and_then(|error| {
            error
                .as_database_error()
                .and_then(|db| db.code().map(|code| code.into_owned()))
        })
        .is_some_and(|code| code == "23514");
    tx.rollback()
        .await
        .map_err(|_| "seat capacity probe rollback failed")?;
    Ok(rejected_by_check)
}

async fn send(
    app: &axum::Router,
    method: &str,
    path: &str,
    user: Option<&TestUser>,
    csrf: bool,
    payload: Option<Value>,
) -> Result<(StatusCode, Value), String> {
    let mut builder = Request::builder()
        .method(Method::from_bytes(method.as_bytes()).map_err(|_| "method invalid")?)
        .uri(path)
        .header(header::CONTENT_TYPE, "application/json")
        .header("x-request-id", "invited-etf-qa");
    if let Some(user) = user {
        builder = builder.header(
            header::COOKIE,
            format!("{}={}", cookie::NAME, user.cookie_value),
        );
        if csrf {
            builder = builder.header("x-csrf-token", &user.csrf_token);
        }
    }
    let body = payload
        .map(|value| Body::from(value.to_string()))
        .unwrap_or_else(Body::empty);
    let response = app
        .clone()
        .oneshot(
            builder
                .body(body)
                .map_err(|_| "request construction failed")?,
        )
        .await
        .map_err(|_| "HTTP request failed")?;
    let status = response.status();
    let bytes = to_bytes(response.into_body(), 64 * 1024)
        .await
        .map_err(|_| "HTTP response body failed")?;
    let body = serde_json::from_slice(&bytes).unwrap_or(Value::Null);
    Ok((status, body))
}

async fn set_grant_revoked(
    pools: &Pools,
    fixture: &Fixture,
    use_kind: &str,
    revoked: bool,
) -> Result<(), String> {
    let mut tx = pools
        .migration
        .begin()
        .await
        .map_err(|_| "grant transition begin failed")?;
    sqlx::query(SEAT_LOCK)
        .execute(&mut *tx)
        .await
        .map_err(|_| "grant transition lock failed")?;
    if revoked {
        sqlx::query(
            "UPDATE public.invited_etf_access_grants \
             SET revoked_at=clock_timestamp(), revoked_by_user_id=$1 \
             WHERE user_id=$1 AND use_kind=$2 AND revoked_at IS NULL",
        )
        .bind(fixture.users[0].id)
        .bind(use_kind)
        .execute(&mut *tx)
        .await
        .map_err(|_| "grant revocation failed")?;
    } else {
        sqlx::query(
            "UPDATE public.invited_etf_access_grants \
             SET revoked_at=NULL, revoked_by_user_id=NULL \
             WHERE user_id=$1 AND use_kind=$2 AND revoked_at IS NOT NULL",
        )
        .bind(fixture.users[0].id)
        .bind(use_kind)
        .execute(&mut *tx)
        .await
        .map_err(|_| "grant restoration failed")?;
    }
    tx.commit()
        .await
        .map_err(|_| "grant transition commit failed".to_owned())
}

async fn mark_worker_success(pools: &Pools, actor: &TestUser, run_id: Uuid) -> Result<(), String> {
    let token = Uuid::new_v4();
    let mut tx = pools
        .worker
        .begin()
        .await
        .map_err(|_| "worker claim begin failed")?;
    sqlx::query(SEAT_LOCK)
        .execute(&mut *tx)
        .await
        .map_err(|_| "worker seat lock failed")?;
    let active: bool = sqlx::query_scalar(
        "SELECT EXISTS(SELECT 1 FROM public.invited_etf_seat_assignments s \
         JOIN public.invited_etf_access_grants g ON g.seat_assignment_id=s.id \
             AND g.user_id=s.user_id \
         WHERE s.user_id=$1 AND s.revoked_at IS NULL \
           AND g.dataset_version='invited-synthetic-etf-v1' \
           AND g.use_kind='backtest' AND g.revoked_at IS NULL)",
    )
    .bind(actor.id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| "worker active grant probe failed")?;
    if !active {
        return Err("worker claim did not see active backtest grant".to_owned());
    }
    sqlx::query(
        "UPDATE public.invited_etf_runs SET status='running', \
             worker_claimed_at=clock_timestamp(), claim_token=$2, \
             lease_until=clock_timestamp()+interval '2 minutes', updated_at=clock_timestamp() \
         WHERE id=$1 AND status='queued'",
    )
    .bind(run_id)
    .bind(token)
    .execute(&mut *tx)
    .await
    .map_err(|_| "worker run claim failed")?;
    tx.commit()
        .await
        .map_err(|_| "worker claim commit failed")?;

    let result = serde_json::json!({
        "start_date": "2020-01-02",
        "end_date": "2020-01-06",
        "total_return_pct": 4.5,
        "max_drawdown_pct": -2.25
    });
    let mut tx = pools
        .worker
        .begin()
        .await
        .map_err(|_| "worker completion begin failed")?;
    sqlx::query(SEAT_LOCK)
        .execute(&mut *tx)
        .await
        .map_err(|_| "worker completion seat lock failed")?;
    let active: bool = sqlx::query_scalar(
        "SELECT EXISTS(SELECT 1 FROM public.invited_etf_seat_assignments s \
         JOIN public.invited_etf_access_grants g ON g.seat_assignment_id=s.id \
             AND g.user_id=s.user_id \
         WHERE s.user_id=$1 AND s.revoked_at IS NULL \
           AND g.dataset_version='invited-synthetic-etf-v1' \
           AND g.use_kind='backtest' AND g.revoked_at IS NULL)",
    )
    .bind(actor.id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| "worker completion grant probe failed")?;
    if !active {
        return Err("worker completion lost its active grant".to_owned());
    }
    let changed = sqlx::query(
        "UPDATE public.invited_etf_runs SET status='completed', result=$3, \
             completed_at=clock_timestamp(), lease_until=NULL, claim_token=NULL, \
             updated_at=clock_timestamp() WHERE id=$1 AND status='running' AND claim_token=$2",
    )
    .bind(run_id)
    .bind(token)
    .bind(result)
    .execute(&mut *tx)
    .await
    .map_err(|_| "worker completion update failed")?
    .rows_affected();
    if changed != 1 {
        return Err("worker claim token did not fence completion".to_owned());
    }
    tx.commit()
        .await
        .map_err(|_| "worker completion commit failed".to_owned())
}

async fn cleanup_fixture(pools: &Pools, fixture: &Fixture) -> Result<(), String> {
    let mut tx = pools
        .migration
        .begin()
        .await
        .map_err(|_| "fixture cleanup begin failed")?;
    sqlx::query(SEAT_LOCK)
        .execute(&mut *tx)
        .await
        .map_err(|_| "fixture cleanup seat lock failed")?;
    sqlx::query(
        "UPDATE public.invited_etf_daily_state SET \
             expected_as_of=$1, expected_publication_due_at=$2, next_expected_as_of=$3, \
             next_session_opens_at=$4, next_publication_due_at=$5, \
             last_success_publication_id=$6, last_attempt_at=$7, last_error_code=$8, updated_at=$9 \
         WHERE singleton=true AND last_success_publication_id=$10",
    )
    .bind(fixture.prior_daily_state.expected_as_of)
    .bind(fixture.prior_daily_state.expected_publication_due_at)
    .bind(fixture.prior_daily_state.next_expected_as_of)
    .bind(fixture.prior_daily_state.next_session_opens_at)
    .bind(fixture.prior_daily_state.next_publication_due_at)
    .bind(fixture.prior_daily_state.last_success_publication_id)
    .bind(fixture.prior_daily_state.last_attempt_at)
    .bind(fixture.prior_daily_state.last_error_code.as_deref())
    .bind(fixture.prior_daily_state.updated_at)
    .bind(fixture.publication_id)
    .execute(&mut *tx)
    .await
    .map_err(|_| "fixture daily state restore failed")?;

    for user in &fixture.users {
        sqlx::query("SELECT set_config('app.actor_user_id', $1, true)")
            .bind(user.id.to_string())
            .execute(&mut *tx)
            .await
            .map_err(|_| "fixture cleanup actor context failed")?;
        sqlx::query("DELETE FROM public.invited_etf_runs WHERE owner_user_id=$1")
            .bind(user.id)
            .execute(&mut *tx)
            .await
            .map_err(|_| "fixture run cleanup failed")?;
        sqlx::query("DELETE FROM public.web_sessions WHERE user_id=$1")
            .bind(user.id)
            .execute(&mut *tx)
            .await
            .map_err(|_| "fixture session cleanup failed")?;
    }
    sqlx::query("DELETE FROM public.invited_etf_access_grants WHERE seat_assignment_id = ANY($1)")
        .bind(&fixture.seat_ids)
        .execute(&mut *tx)
        .await
        .map_err(|_| "fixture grant cleanup failed")?;
    sqlx::query("DELETE FROM public.invited_etf_seat_assignments WHERE id = ANY($1)")
        .bind(&fixture.seat_ids)
        .execute(&mut *tx)
        .await
        .map_err(|_| "fixture seat cleanup failed")?;
    sqlx::query("DELETE FROM public.invited_etf_publications WHERE id=$1")
        .bind(fixture.publication_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| "fixture publication cleanup failed")?;
    for user in &fixture.users {
        sqlx::query("DELETE FROM public.user_roles WHERE user_id=$1")
            .bind(user.id)
            .execute(&mut *tx)
            .await
            .map_err(|_| "fixture role cleanup failed")?;
        sqlx::query("DELETE FROM public.users WHERE id=$1")
            .bind(user.id)
            .execute(&mut *tx)
            .await
            .map_err(|_| "fixture identity cleanup failed")?;
    }
    tx.commit()
        .await
        .map_err(|_| "fixture cleanup commit failed".to_owned())
}

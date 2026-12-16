//! HTTP & OpenAPI contract integration tests for D-08/3 & #169 Owner-registered
//! equity Daily settings, state, publication list, and publication detail routes.

mod common;

use std::collections::BTreeMap;
use std::sync::LazyLock;
use std::time::Duration;

use api_server::http::api_router;
use api_server::http::state::ApiState;
use auth::entitlement::Role;
use axum::http::StatusCode;
use axum::response::Response;
use chrono::NaiveDate;
use common::{Harness, UserCtx, actor_pool};
use domain::{
    BatchId, CodeCommit, ContentHash, InstrumentId, OwnerEquityAdmissionPins,
    OwnerEquityGeneration, TradingDate,
};
use factor_engine::owner_equity_v2::{
    OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1, OwnerEquityAdmittedCandidate,
    compute_owner_equity_signal_snapshot,
};
use job_queue::owner_equity_v2::run_owner_equity_daily_cycle;
use market_data::owner_equity_v2::{
    OWNER_EQUITY_V2_CANDIDATE_VERSION, OWNER_EQUITY_V2_CONTRACT_VERSION, OWNER_ONLY_WARNING,
    OwnerEquityBar, OwnerEquityCaptureKind, OwnerEquityGenerationCandidate, OwnerEquitySourcePins,
    PRICE_SEMANTICS, RESEARCH_ONLY_WARNING, STRICT_PIT_WARNING, VENDOR_SNAPSHOT_WARNING,
};
use serde_json::{Value, json};
use sqlx::PgPool;
use sqlx::postgres::PgPoolOptions;
use uuid::Uuid;

const DAILY_STATE_PATH: &str = "/api/v1/research/owner-beta/equity-universe-v2/daily/state";
const DAILY_SETTINGS_PATH: &str = "/api/v1/research/owner-beta/equity-universe-v2/daily/settings";
const DAILY_PUBLICATIONS_PATH: &str =
    "/api/v1/research/owner-beta/equity-universe-v2/daily/publications";
const SIGNALS_LATEST_PATH: &str = "/api/v1/research/owner-beta/equity-universe-v2/signals/latest";

const CODE_COMMIT: &str = "0123456789abcdef0123456789abcdef01234567";
const BASE_ENTITLEMENT_REF: &str = "krx-2026-01";
const BASE_ENTITLEMENT_HEX: &str =
    "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd";
const SECOND_ENTITLEMENT_REF: &str = "krx-2026-02";
const SECOND_ENTITLEMENT_HEX: &str =
    "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee";
const TARGET_SESSIONS: i32 = 261;
const MINIMUM_SESSIONS: i32 = 121;

static OPENAPI_SPEC: LazyLock<Value> = LazyLock::new(|| {
    serde_json::from_str(include_str!("../../../apps/api-server/openapi.json"))
        .expect("versioned OpenAPI specification parses")
});

fn assert_contract(schema_name: &str, value: &Value) {
    let schema = json!({
        "$ref": format!("#/components/schemas/{schema_name}"),
        "components": OPENAPI_SPEC["components"],
    });
    let validator = jsonschema::validator_for(&schema).expect("OpenAPI schema compiles");
    assert!(
        validator.is_valid(value),
        "HTTP response violates {schema_name}: {value}"
    );
}

fn assert_no_store(response: &Response) {
    assert_eq!(
        response
            .headers()
            .get("cache-control")
            .and_then(|value| value.to_str().ok()),
        Some("no-store"),
        "Daily responses must set Cache-Control: no-store"
    );
}

async fn set_daily_now(harness: &Harness, iso_timestamp: &str) {
    sqlx::raw_sql(sqlx::AssertSqlSafe(format!(
        "CREATE OR REPLACE FUNCTION public.owner_equity_daily_now() \
         RETURNS timestamptz \
         LANGUAGE sql \
         VOLATILE \
         SECURITY DEFINER \
         SET search_path = pg_catalog, pg_temp \
         AS $owner_equity_daily_now$ \
             SELECT '{iso_timestamp}'::timestamptz \
         $owner_equity_daily_now$;"
    )))
    .execute(&harness.owner_pool)
    .await
    .expect("override public.owner_equity_daily_now()");
}

async fn seed_calendar(
    harness: &Harness,
    session_date: NaiveDate,
    session_type: &str,
    retrieved_at_iso: &str,
) {
    assert!(matches!(session_type, "TRADING" | "CLOSED"));
    let batch_id = Uuid::new_v4();
    let hash = "c".repeat(64);
    let date = session_date.to_string();
    harness
        .seed_shared(&format!(
            "INSERT INTO public.data_batches ( \
                 provider, market, batch_date, kind, storage_path, content_sha256, \
                 bytes_size, retrieved_at, source_batch_id, source_file_name, fetch_mode \
             ) VALUES ( \
                 'KRX', 'KR', DATE '{date}', 'CALENDAR', \
                 'synthetic/http-daily-calendar/{date}', '{hash}', \
                 1, '{retrieved_at_iso}'::timestamptz, '{batch_id}', 'calendar.json', 'credentialed' \
             )"
        ))
        .await;
    harness
        .seed_shared(&format!(
            "INSERT INTO public.trading_calendar_versions ( \
                 exchange, session_date, session_type, timezone, source, source_version, \
                 source_batch_id, content_sha256, retrieved_at \
             ) VALUES ( \
                 'KRX', DATE '{date}', '{session_type}', 'Asia/Seoul', 'kis', \
                 'kis-chk-holiday-v1:schema-1', '{batch_id}', '{hash}', \
                 '{retrieved_at_iso}'::timestamptz \
             )"
        ))
        .await;
    harness
        .seed_shared(&format!(
            "INSERT INTO public.trading_calendars ( \
                 exchange, session_date, session_type, timezone, source, source_version, \
                 source_batch_id, content_sha256, retrieved_at \
             ) VALUES ( \
                 'KRX', DATE '{date}', '{session_type}', 'Asia/Seoul', 'kis', \
                 'kis-chk-holiday-v1:schema-1', '{batch_id}', '{hash}', \
                 '{retrieved_at_iso}'::timestamptz \
             )"
        ))
        .await;
}

async fn seed_entitlement(harness: &Harness, managed_by: Uuid, reference: &str, sha256_hex: &str) {
    sqlx::query(
        "INSERT INTO public.data_entitlements (
             id, contract_document_sha256, contract_reference, status,
             covered_datasets, covered_uses, effective_from, effective_until, managed_by
         ) VALUES (
             gen_random_uuid(), $1, $2, 'ACTIVE',
             '[\"krx_eod_bars\"]'::jsonb,
             '[\"dataset\",\"factor\",\"recommendation\",\"backtest\",\"report\",\"benchmark\",\"paper_view\",\"payload\",\"download\"]'::jsonb,
             DATE '2026-01-01', DATE '2026-12-31', $3
         )",
    )
    .bind(sha256_hex)
    .bind(reference)
    .bind(managed_by)
    .execute(&harness.owner_pool)
    .await
    .expect("seed active entitlement");
}

#[derive(Clone, Copy)]
struct EntitlementPin {
    reference: &'static str,
    sha256_hex: &'static str,
}

const BASE_ENTITLEMENT: EntitlementPin = EntitlementPin {
    reference: BASE_ENTITLEMENT_REF,
    sha256_hex: BASE_ENTITLEMENT_HEX,
};
const SECOND_ENTITLEMENT: EntitlementPin = EntitlementPin {
    reference: SECOND_ENTITLEMENT_REF,
    sha256_hex: SECOND_ENTITLEMENT_HEX,
};

#[derive(Clone)]
struct SeededGeneration {
    membership_id: Uuid,
    generation_id: Uuid,
    generation: u64,
    artifact_manifest_sha256: ContentHash,
    candidate: OwnerEquityGenerationCandidate,
}

fn fixture_close_for(symbol: &str, bullish_override: Option<bool>, offset: u64) -> u64 {
    let anchors: [i64; 4] = match (symbol, bullish_override) {
        (_, Some(true)) => [1_000, 3_000, 5_000, 7_000],
        (_, Some(false)) => [1_000, 1_450, 1_550, 1_550],
        ("110001", None) => [1_000, 4_000, 20_000, 20_000],
        ("110002", None) => [1_000, 3_000, 5_000, 7_000],
        ("110003", None) => [1_000, 1_900, 2_250, 3_500],
        ("110004", None) => [1_000, 1_800, 2_700, 2_200],
        ("110005", None) => [1_000, 1_450, 1_550, 1_550],
        ("110006", None) => [1_000, 1_000, 1_000, 1_021],
        _ => [1_000, 3_000, 5_000, 7_000],
    };
    let (left_idx, right_idx, left_close, right_close) = if offset <= 60 {
        (0_i64, 60_i64, anchors[0], anchors[1])
    } else if offset <= 100 {
        (60_i64, 100_i64, anchors[1], anchors[2])
    } else {
        (100_i64, 120_i64, anchors[2], anchors[3])
    };
    let offset = i64::try_from(offset).expect("bounded offset");
    let close =
        left_close + (right_close - left_close) * (offset - left_idx) / (right_idx - left_idx);
    u64::try_from(close).expect("positive close")
}

fn build_candidate(
    symbol: &str,
    generation: u64,
    requested_end: TradingDate,
    entitlement: EntitlementPin,
    bullish_override: Option<bool>,
) -> OwnerEquityGenerationCandidate {
    let instrument_id = InstrumentId::parse(&format!("{symbol}.KRX")).expect("KRX instrument");
    let requested_start = requested_end
        .checked_add_days(-120)
        .expect("121-session window start");
    let bars = (0..121_u64)
        .map(|offset| {
            let close = fixture_close_for(symbol, bullish_override, offset);
            OwnerEquityBar {
                session_date: requested_start
                    .checked_add_days(i64::try_from(offset).expect("offset"))
                    .expect("bar date"),
                open: close,
                high: close + 10,
                low: close - 10,
                close,
                volume: 100_000,
            }
        })
        .collect::<Vec<_>>();
    let code_commit = CodeCommit::parse(CODE_COMMIT).expect("code commit");
    let entitlement_sha256 = ContentHash::parse(&format!("sha256:{}", entitlement.sha256_hex))
        .expect("entitlement hash");
    let display_name = Some(format!("Fixture {symbol}"));
    OwnerEquityGenerationCandidate {
        candidate_version: OWNER_EQUITY_V2_CANDIDATE_VERSION.to_owned(),
        contract_version: OWNER_EQUITY_V2_CONTRACT_VERSION.to_owned(),
        capture_kind: OwnerEquityCaptureKind::Initial,
        instrument_id,
        display_name,
        requested_start,
        requested_end,
        target_observed_sessions: u32::try_from(TARGET_SESSIONS).expect("target"),
        minimum_observed_sessions: u32::try_from(MINIMUM_SESSIONS).expect("min"),
        observed_sessions: 121,
        first_observed_date: bars.first().expect("first bar").session_date,
        last_observed_date: bars.last().expect("last bar").session_date,
        bars,
        source_pins: OwnerEquitySourcePins {
            capture_identity_sha256: ContentHash::from_bytes(
                format!(
                    "identity:{symbol}.KRX:{generation}:{requested_end}:{}",
                    entitlement.reference
                )
                .as_bytes(),
            ),
            raw_batch_id: BatchId::from_uuid(Uuid::new_v4()),
            raw_manifest_sha256: ContentHash::from_bytes(
                format!(
                    "raw:{symbol}.KRX:{generation}:{requested_end}:{}",
                    entitlement.reference
                )
                .as_bytes(),
            ),
            batch_json_sha256: ContentHash::from_bytes(
                format!(
                    "batch:{symbol}.KRX:{generation}:{requested_end}:{}",
                    entitlement.reference
                )
                .as_bytes(),
            ),
            entitlement_reference: entitlement.reference.to_owned(),
            entitlement_sha256,
            capture_code_commit: code_commit.clone(),
            materializer_code_commit: code_commit,
            prior_candidate_sha256: None,
            prior_artifact_manifest_sha256: None,
            correction: None,
            files: Vec::new(),
        },
        price_semantics: PRICE_SEMANTICS.to_owned(),
        owner_only: true,
        vendor_snapshot: true,
        strict_pit: false,
        warnings: vec![
            OWNER_ONLY_WARNING.to_owned(),
            VENDOR_SNAPSHOT_WARNING.to_owned(),
            STRICT_PIT_WARNING.to_owned(),
            RESEARCH_ONLY_WARNING.to_owned(),
        ],
        claims_not_made: Vec::new(),
    }
}

async fn seed_ready_memberships(
    harness: &Harness,
    worker_pool: &PgPool,
    owner: &UserCtx,
    specs: &[(&str, TradingDate, Option<bool>)],
    entitlement: EntitlementPin,
) -> Vec<SeededGeneration> {
    let entitlement_sha256 = format!("sha256:{}", entitlement.sha256_hex);
    let app_pool = actor_pool(&harness.app_url, &owner.user_id.to_string(), 1).await;

    let mut membership_ids = Vec::with_capacity(specs.len());
    let mut app_tx = app_pool.begin().await.expect("seed memberships app tx");
    for (symbol, _, _) in specs {
        let membership_id = Uuid::new_v4();
        let instrument_id = format!("{symbol}.KRX");
        sqlx::query(
            "INSERT INTO public.owner_equity_memberships (
                 id, owner_user_id, instrument_id, transition_actor_user_id,
                 transition_code_commit, transition_entitlement_sha256
             ) VALUES ($1, $2, $3, $2, $4, $5)",
        )
        .bind(membership_id)
        .bind(owner.user_id)
        .bind(instrument_id)
        .bind(CODE_COMMIT)
        .bind(entitlement_sha256.as_str())
        .execute(&mut *app_tx)
        .await
        .expect("insert REQUESTED membership");
        membership_ids.push(membership_id);
    }
    app_tx.commit().await.expect("commit REQUESTED memberships");
    flush_single_conn_stats(&app_pool).await;
    app_pool.close().await;

    let mut wtx = worker_pool.begin().await.expect("promote memberships tx");
    for (from_state, to_state) in [
        ("REQUESTED", "VALIDATING"),
        ("VALIDATING", "BACKFILLING"),
        ("BACKFILLING", "MATERIALIZING"),
    ] {
        sqlx::query(
            "UPDATE public.owner_equity_memberships
                SET state = $3, transition_actor_user_id = $1,
                    transition_code_commit = $4,
                    transition_entitlement_sha256 = $5,
                    updated_at = now()
              WHERE owner_user_id = $1 AND state = $2",
        )
        .bind(owner.user_id)
        .bind(from_state)
        .bind(to_state)
        .bind(CODE_COMMIT)
        .bind(entitlement_sha256.as_str())
        .execute(&mut *wtx)
        .await
        .expect("transition memberships");
    }

    let mut seeded = Vec::with_capacity(specs.len());
    for (membership_id, (symbol, last_session, bullish_override)) in
        membership_ids.into_iter().zip(specs.iter())
    {
        let candidate = build_candidate(symbol, 1, *last_session, entitlement, *bullish_override);
        let generation_id = Uuid::new_v4();
        let artifact_manifest_sha256 = ContentHash::from_bytes(
            format!(
                "artifact:{membership_id}:{symbol}.KRX:1:{last_session}:{}",
                entitlement.reference
            )
            .as_bytes(),
        );
        sqlx::query(
            "INSERT INTO public.owner_equity_instrument_generations (
                 id, membership_id, owner_user_id, instrument_id, generation,
                 target_observed_sessions, minimum_observed_sessions, observed_sessions,
                 first_session, last_session
             ) VALUES ($1, $2, $3, $4, 1, $5, $6, 121, $7, $8)",
        )
        .bind(generation_id)
        .bind(membership_id)
        .bind(owner.user_id)
        .bind(candidate.instrument_id.to_string())
        .bind(TARGET_SESSIONS)
        .bind(MINIMUM_SESSIONS)
        .bind(candidate.first_observed_date.as_naive_date())
        .bind(candidate.last_observed_date.as_naive_date())
        .execute(&mut *wtx)
        .await
        .expect("insert generation");

        sqlx::query(
            "INSERT INTO public.owner_equity_generation_admissions (
                 generation_id, owner_user_id, membership_id, instrument_id, generation,
                 raw_manifest_sha256, artifact_manifest_sha256, entitlement_sha256,
                 capture_code_commit, materializer_code_commit
             ) VALUES ($1, $2, $3, $4, 1, $5, $6, $7, $8, $8)",
        )
        .bind(generation_id)
        .bind(owner.user_id)
        .bind(membership_id)
        .bind(candidate.instrument_id.to_string())
        .bind(candidate.source_pins.raw_manifest_sha256.as_str())
        .bind(artifact_manifest_sha256.as_str())
        .bind(candidate.source_pins.entitlement_sha256.as_str())
        .bind(CODE_COMMIT)
        .execute(&mut *wtx)
        .await
        .expect("insert admission");

        seeded.push(SeededGeneration {
            membership_id,
            generation_id,
            generation: 1,
            artifact_manifest_sha256,
            candidate,
        });
    }

    sqlx::query(
        "UPDATE public.owner_equity_memberships
            SET state = 'READY', transition_actor_user_id = $1,
                transition_code_commit = $2,
                transition_entitlement_sha256 = $3,
                updated_at = now()
          WHERE owner_user_id = $1 AND state = 'MATERIALIZING'",
    )
    .bind(owner.user_id)
    .bind(CODE_COMMIT)
    .bind(entitlement_sha256)
    .execute(&mut *wtx)
    .await
    .expect("promote memberships to READY");

    wtx.commit().await.expect("commit READY memberships");
    seeded
}

async fn seed_next_generation(
    worker_pool: &PgPool,
    owner: &UserCtx,
    prior: &SeededGeneration,
    last_session: TradingDate,
    entitlement: EntitlementPin,
) -> SeededGeneration {
    let symbol = prior.candidate.instrument_id.symbol();
    let generation = prior.generation + 1;
    let membership_id = prior.membership_id;
    let candidate = build_candidate(symbol, generation, last_session, entitlement, None);
    let generation_id = Uuid::new_v4();
    let artifact_manifest_sha256 = ContentHash::from_bytes(
        format!(
            "artifact:{membership_id}:{symbol}.KRX:{generation}:{last_session}:{}",
            entitlement.reference
        )
        .as_bytes(),
    );
    let gen_i64 = i64::try_from(generation).expect("small generation");
    let mut tx = worker_pool.begin().await.expect("seed next generation tx");
    sqlx::query(
        "INSERT INTO public.owner_equity_instrument_generations (
             id, membership_id, owner_user_id, instrument_id, generation,
             target_observed_sessions, minimum_observed_sessions, observed_sessions,
             first_session, last_session
         ) VALUES ($1, $2, $3, $4, $5, $6, $7, 121, $8, $9)",
    )
    .bind(generation_id)
    .bind(membership_id)
    .bind(owner.user_id)
    .bind(candidate.instrument_id.to_string())
    .bind(gen_i64)
    .bind(TARGET_SESSIONS)
    .bind(MINIMUM_SESSIONS)
    .bind(candidate.first_observed_date.as_naive_date())
    .bind(candidate.last_observed_date.as_naive_date())
    .execute(&mut *tx)
    .await
    .expect("insert next generation");

    sqlx::query(
        "INSERT INTO public.owner_equity_generation_admissions (
             generation_id, owner_user_id, membership_id, instrument_id, generation,
             raw_manifest_sha256, artifact_manifest_sha256, entitlement_sha256,
             capture_code_commit, materializer_code_commit
         ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $9)",
    )
    .bind(generation_id)
    .bind(owner.user_id)
    .bind(membership_id)
    .bind(candidate.instrument_id.to_string())
    .bind(gen_i64)
    .bind(candidate.source_pins.raw_manifest_sha256.as_str())
    .bind(artifact_manifest_sha256.as_str())
    .bind(candidate.source_pins.entitlement_sha256.as_str())
    .bind(CODE_COMMIT)
    .execute(&mut *tx)
    .await
    .expect("insert next admission");
    tx.commit().await.expect("commit next generation");

    SeededGeneration {
        membership_id,
        generation_id,
        generation,
        artifact_manifest_sha256,
        candidate,
    }
}

async fn publish_snapshot(
    worker_pool: &PgPool,
    owner: &UserCtx,
    as_of: TradingDate,
    generations: &[SeededGeneration],
    factor_version: Option<&str>,
) -> Uuid {
    let inputs = generations
        .iter()
        .map(|entry| {
            let pins = OwnerEquityAdmissionPins {
                raw_manifest_sha256: entry.candidate.source_pins.raw_manifest_sha256.clone(),
                artifact_manifest_sha256: entry.artifact_manifest_sha256.clone(),
                entitlement_sha256: entry.candidate.source_pins.entitlement_sha256.clone(),
                capture_code_commit: entry.candidate.source_pins.capture_code_commit.clone(),
                materializer_code_commit: entry
                    .candidate
                    .source_pins
                    .materializer_code_commit
                    .clone(),
            };
            OwnerEquityAdmittedCandidate::active_ready(
                entry.candidate.clone(),
                OwnerEquityGeneration::new(entry.generation).expect("positive generation"),
                pins,
            )
        })
        .collect::<Vec<_>>();
    let snapshot =
        compute_owner_equity_signal_snapshot(&inputs, as_of).expect("compute V2 snapshot");
    let by_instrument = generations
        .iter()
        .map(|entry| (entry.candidate.instrument_id.to_string(), entry))
        .collect::<BTreeMap<_, _>>();

    let snapshot_id = Uuid::new_v4();
    let mut tx = worker_pool.begin().await.expect("publish snapshot tx");
    sqlx::query(
        "INSERT INTO public.owner_equity_signal_snapshots (
             id, owner_user_id, as_of_session, universe_sha256,
             row_count, signal_code_commit, factor_version
         ) VALUES ($1, $2, $3, $4, $5, $6, $7)",
    )
    .bind(snapshot_id)
    .bind(owner.user_id)
    .bind(snapshot.as_of.as_naive_date())
    .bind(snapshot.universe_sha256.as_str())
    .bind(i32::try_from(snapshot.rows.len()).expect("row count"))
    .bind(CODE_COMMIT)
    .bind(factor_version)
    .execute(&mut *tx)
    .await
    .expect("insert snapshot header");

    for row in &snapshot.rows {
        let instrument = row.instrument_id.to_string();
        let entry = by_instrument
            .get(&instrument)
            .expect("generation matches snapshot row");
        sqlx::query(
            "INSERT INTO public.owner_equity_signal_snapshot_rows (
                 snapshot_id, owner_user_id, instrument_id, membership_id,
                 generation_id, generation, rank, signals_json, display_name
             ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
        )
        .bind(snapshot_id)
        .bind(owner.user_id)
        .bind(instrument)
        .bind(entry.membership_id)
        .bind(entry.generation_id)
        .bind(i64::try_from(entry.generation).expect("generation"))
        .bind(i32::try_from(row.rank).expect("rank"))
        .bind(serde_json::to_value(row).expect("serialize row"))
        .bind(entry.candidate.display_name.as_deref())
        .execute(&mut *tx)
        .await
        .expect("insert snapshot row");
    }

    sqlx::query(
        "UPDATE public.owner_equity_signal_snapshots
            SET published_at = now()
          WHERE id = $1 AND owner_user_id = $2 AND published_at IS NULL",
    )
    .bind(snapshot_id)
    .bind(owner.user_id)
    .execute(&mut *tx)
    .await
    .expect("publish snapshot");
    tx.commit().await.expect("commit published snapshot");
    snapshot_id
}

async fn disable_membership(harness: &Harness, owner: &UserCtx, membership_id: Uuid) {
    let app_pool = actor_pool(&harness.app_url, &owner.user_id.to_string(), 1).await;
    sqlx::query("SELECT public.disable_owner_equity_membership($1, $2, $3)")
        .bind(membership_id)
        .bind(CODE_COMMIT)
        .bind(format!("sha256:{BASE_ENTITLEMENT_HEX}"))
        .execute(&app_pool)
        .await
        .expect("disable membership");
    app_pool.close().await;
}

async fn put_settings(
    harness: &Harness,
    user: &UserCtx,
    csrf: bool,
    idem: Option<&str>,
    body: Value,
) -> Response {
    harness
        .send(
            "PUT",
            DAILY_SETTINGS_PATH,
            Some(user),
            csrf,
            Some(Harness::RID),
            idem,
            Some(body),
        )
        .await
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
struct TableStats {
    scans: i64,
    inserts: i64,
}

async fn flush_single_conn_stats(pool: &PgPool) {
    sqlx::query("SELECT pg_catalog.pg_stat_force_next_flush()")
        .execute(pool)
        .await
        .expect("flush single-connection stats");
}

async fn read_table_stats(owner_pool: &PgPool, tables: &[&str]) -> BTreeMap<String, TableStats> {
    let table_names = tables
        .iter()
        .map(|name| (*name).to_owned())
        .collect::<Vec<_>>();
    let mut conn = owner_pool.acquire().await.expect("acquire stats conn");
    sqlx::query("SELECT pg_catalog.pg_stat_clear_snapshot()")
        .execute(&mut *conn)
        .await
        .expect("clear stats snapshot");
    let rows: Vec<(String, i64, i64)> = sqlx::query_as(
        "SELECT relname::text,
                (COALESCE(seq_scan, 0) + COALESCE(idx_scan, 0))::bigint,
                COALESCE(n_tup_ins, 0)::bigint
           FROM pg_catalog.pg_stat_user_tables
          WHERE schemaname = 'public'
            AND relname = ANY($1::text[])",
    )
    .bind(table_names)
    .fetch_all(&mut *conn)
    .await
    .expect("read pg_stat_user_tables");
    let mut out = BTreeMap::new();
    for (name, scans, inserts) in rows {
        out.insert(name, TableStats { scans, inserts });
    }
    for &table in tables {
        out.entry(table.to_owned()).or_default();
    }
    out
}

fn diff_table_stats(
    before: &BTreeMap<String, TableStats>,
    after: &BTreeMap<String, TableStats>,
) -> BTreeMap<String, TableStats> {
    after
        .iter()
        .map(|(table, end)| {
            let start = before.get(table).copied().unwrap_or_default();
            (
                table.clone(),
                TableStats {
                    scans: end.scans - start.scans,
                    inserts: end.inserts - start.inserts,
                },
            )
        })
        .collect()
}

#[tokio::test]
async fn http_daily_settings_lifecycle_idempotency_csrf_and_same_day_toggle() {
    let Some(harness) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let settled = NaiveDate::from_ymd_opt(2026, 12, 15).expect("settled");
    let td_settled = TradingDate::parse("2026-12-15").expect("settled");
    let today = NaiveDate::from_ymd_opt(2026, 12, 16).expect("today");
    set_daily_now(&harness, "2026-12-16T17:00:00+09:00").await;
    seed_calendar(&harness, settled, "TRADING", "2026-12-15T16:00:00+09:00").await;
    seed_calendar(&harness, today, "TRADING", "2026-12-16T16:00:00+09:00").await;
    let worker_pool = PgPoolOptions::new()
        .max_connections(1)
        .acquire_timeout(Duration::from_secs(20))
        .connect(&harness.worker_url)
        .await
        .expect("single-connection worker pool");

    // 1. Default OFF state.
    let resp = harness.get(DAILY_STATE_PATH, Some(&harness.owner)).await;
    assert_eq!(resp.status(), StatusCode::OK);
    assert_no_store(&resp);
    let state = Harness::body_json(resp).await;
    assert_contract("OwnerEquityDailyState", &state);
    assert_eq!(state["enabled"], false);
    assert_eq!(state["status"], "off");
    assert!(state["waiting_reason"].is_null());
    assert!(state["latest_publication"].is_null());

    // 2. Missing CSRF -> 403; missing/invalid Idempotency-Key -> 400; invalid body -> 400.
    let no_csrf = put_settings(
        &harness,
        &harness.owner,
        false,
        Some("no-csrf-key"),
        json!({"enabled": true}),
    )
    .await;
    assert_eq!(no_csrf.status(), StatusCode::FORBIDDEN);
    assert_no_store(&no_csrf);

    let no_key = put_settings(
        &harness,
        &harness.owner,
        true,
        None,
        json!({"enabled": true}),
    )
    .await;
    assert_eq!(no_key.status(), StatusCode::BAD_REQUEST);
    assert_no_store(&no_key);
    assert_eq!(
        Harness::error_code(&Harness::body_json(no_key).await),
        "IDEMPOTENCY_KEY_REQUIRED"
    );

    let bad_key = put_settings(
        &harness,
        &harness.owner,
        true,
        Some("bad:key"),
        json!({"enabled": true}),
    )
    .await;
    assert_eq!(bad_key.status(), StatusCode::BAD_REQUEST);
    assert_no_store(&bad_key);
    assert_eq!(
        Harness::error_code(&Harness::body_json(bad_key).await),
        "INVALID_PARAMETER"
    );

    let bad_body = put_settings(
        &harness,
        &harness.owner,
        true,
        Some("bad-body-key"),
        json!({"enabled": true, "unexpected": 1}),
    )
    .await;
    assert_eq!(bad_body.status(), StatusCode::BAD_REQUEST);
    assert_no_store(&bad_body);

    // 3. Initial ON + identical replay (200) + mismatched body reuse (409 IDEMPOTENCY_KEY_MISMATCH).
    let on_resp = put_settings(
        &harness,
        &harness.owner,
        true,
        Some("initial-on"),
        json!({"enabled": true}),
    )
    .await;
    assert_eq!(on_resp.status(), StatusCode::OK);
    assert_no_store(&on_resp);
    let on_body = Harness::body_json(on_resp).await;
    assert_contract("OwnerEquityDailySettingsResponse", &on_body);
    assert_eq!(on_body, json!({"enabled": true}));

    let replay_resp = put_settings(
        &harness,
        &harness.owner,
        true,
        Some("initial-on"),
        json!({"enabled": true}),
    )
    .await;
    assert_eq!(replay_resp.status(), StatusCode::OK);
    assert_no_store(&replay_resp);
    let replay_body = Harness::body_json(replay_resp).await;
    assert_contract("OwnerEquityDailySettingsResponse", &replay_body);
    assert_eq!(replay_body, json!({"enabled": true}));

    let mismatch_resp = put_settings(
        &harness,
        &harness.owner,
        true,
        Some("initial-on"),
        json!({"enabled": false}),
    )
    .await;
    assert_eq!(mismatch_resp.status(), StatusCode::CONFLICT);
    assert_no_store(&mismatch_resp);
    assert_eq!(
        Harness::error_code(&Harness::body_json(mismatch_resp).await),
        "IDEMPOTENCY_KEY_MISMATCH"
    );

    // 4. Publish today from settled T-1 snapshot, toggle OFF -> ON same day:
    // existing publication ID stays visible & unchanged.
    let gens = seed_ready_memberships(
        &harness,
        &worker_pool,
        &harness.owner,
        &[("110002", td_settled, None), ("110004", td_settled, None)],
        BASE_ENTITLEMENT,
    )
    .await;
    publish_snapshot(
        &worker_pool,
        &harness.owner,
        td_settled,
        &gens,
        Some(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1),
    )
    .await;
    let report = run_owner_equity_daily_cycle(&worker_pool)
        .await
        .expect("publish same-day");
    assert_eq!(report.published, 1);

    let pub_state_resp = harness.get(DAILY_STATE_PATH, Some(&harness.owner)).await;
    assert_eq!(pub_state_resp.status(), StatusCode::OK);
    assert_no_store(&pub_state_resp);
    let pub_state = Harness::body_json(pub_state_resp).await;
    assert_contract("OwnerEquityDailyState", &pub_state);
    assert_eq!(pub_state["status"], "published");
    assert!(pub_state["waiting_reason"].is_null());
    let pub_id = pub_state["latest_publication"]["publication_id"]
        .as_str()
        .expect("publication_id string")
        .to_owned();

    let off_resp = put_settings(
        &harness,
        &harness.owner,
        true,
        Some("same-day-off"),
        json!({"enabled": false}),
    )
    .await;
    assert_eq!(off_resp.status(), StatusCode::OK);
    assert_no_store(&off_resp);
    let off_body = Harness::body_json(off_resp).await;
    assert_contract("OwnerEquityDailySettingsResponse", &off_body);
    assert_eq!(off_body, json!({"enabled": false}));

    let off_state_resp = harness.get(DAILY_STATE_PATH, Some(&harness.owner)).await;
    assert_eq!(off_state_resp.status(), StatusCode::OK);
    assert_no_store(&off_state_resp);
    let off_state = Harness::body_json(off_state_resp).await;
    assert_contract("OwnerEquityDailyState", &off_state);
    assert_eq!(off_state["enabled"], false);
    assert_eq!(off_state["status"], "off");
    assert_eq!(
        off_state["latest_publication"]["publication_id"],
        json!(pub_id)
    );

    let re_on_resp = put_settings(
        &harness,
        &harness.owner,
        true,
        Some("same-day-re-on"),
        json!({"enabled": true}),
    )
    .await;
    assert_eq!(re_on_resp.status(), StatusCode::OK);
    assert_no_store(&re_on_resp);
    assert_contract(
        "OwnerEquityDailySettingsResponse",
        &Harness::body_json(re_on_resp).await,
    );

    let second_cycle = run_owner_equity_daily_cycle(&worker_pool)
        .await
        .expect("re-enabled same-day cycle");
    assert_eq!(second_cycle.published, 0);
    assert_eq!(second_cycle.already_published, 1);

    let after_re_on_resp = harness.get(DAILY_STATE_PATH, Some(&harness.owner)).await;
    assert_eq!(after_re_on_resp.status(), StatusCode::OK);
    assert_no_store(&after_re_on_resp);
    let after_re_on = Harness::body_json(after_re_on_resp).await;
    assert_contract("OwnerEquityDailyState", &after_re_on);
    assert_eq!(after_re_on["status"], "published");
    assert_eq!(
        after_re_on["latest_publication"]["publication_id"],
        json!(pub_id)
    );

    worker_pool.close().await;
    harness.teardown().await;
}

#[tokio::test]
async fn http_daily_entitlement_filtering_expiry_and_owner_isolation() {
    let Some(harness) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let d0 = NaiveDate::from_ymd_opt(2026, 12, 14).expect("d0");
    let td0 = TradingDate::parse("2026-12-14").expect("td0");
    let d1 = NaiveDate::from_ymd_opt(2026, 12, 15).expect("d1");
    let td1 = TradingDate::parse("2026-12-15").expect("td1");
    let d2 = NaiveDate::from_ymd_opt(2026, 12, 16).expect("d2");
    let worker_pool = PgPoolOptions::new()
        .max_connections(1)
        .acquire_timeout(Duration::from_secs(20))
        .connect(&harness.worker_url)
        .await
        .expect("single-connection worker pool");
    let other_owner = harness
        .seed_user(
            Role::Owner,
            "other-daily-owner@lagrange.test",
            "other-iss",
            "other-sub",
        )
        .await;

    seed_entitlement(
        &harness,
        harness.owner.user_id,
        SECOND_ENTITLEMENT_REF,
        SECOND_ENTITLEMENT_HEX,
    )
    .await;

    // Publish pub_a on 2026-12-15 backed by settled 2026-12-14 (krx-2026-01).
    set_daily_now(&harness, "2026-12-15T17:00:00+09:00").await;
    seed_calendar(&harness, d0, "TRADING", "2026-12-14T16:00:00+09:00").await;
    seed_calendar(&harness, d1, "TRADING", "2026-12-15T16:00:00+09:00").await;
    let enable = put_settings(
        &harness,
        &harness.owner,
        true,
        Some("multi-ent-on"),
        json!({"enabled": true}),
    )
    .await;
    assert_eq!(enable.status(), StatusCode::OK);
    let gens_d1 = seed_ready_memberships(
        &harness,
        &worker_pool,
        &harness.owner,
        &[("110002", td0, None)],
        BASE_ENTITLEMENT,
    )
    .await;
    publish_snapshot(
        &worker_pool,
        &harness.owner,
        td0,
        &gens_d1,
        Some(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1),
    )
    .await;
    assert_eq!(
        run_owner_equity_daily_cycle(&worker_pool)
            .await
            .expect("publish d1")
            .published,
        1
    );

    // Publish pub_b on 2026-12-16 backed by settled 2026-12-15 (krx-2026-02).
    set_daily_now(&harness, "2026-12-16T17:00:00+09:00").await;
    seed_calendar(&harness, d2, "TRADING", "2026-12-16T16:00:00+09:00").await;
    let gen_d2 = seed_next_generation(
        &worker_pool,
        &harness.owner,
        &gens_d1[0],
        td1,
        SECOND_ENTITLEMENT,
    )
    .await;
    publish_snapshot(
        &worker_pool,
        &harness.owner,
        td1,
        &[gen_d2],
        Some(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1),
    )
    .await;
    assert_eq!(
        run_owner_equity_daily_cycle(&worker_pool)
            .await
            .expect("publish d2")
            .published,
        1
    );

    // Paginate through both publications while both entitlements are active.
    let page1_resp = harness
        .get(
            &format!("{DAILY_PUBLICATIONS_PATH}?limit=1"),
            Some(&harness.owner),
        )
        .await;
    assert_eq!(page1_resp.status(), StatusCode::OK);
    assert_no_store(&page1_resp);
    let page1 = Harness::body_json(page1_resp).await;
    assert_contract("OwnerEquityDailyPublicationPage", &page1);
    assert_eq!(page1["has_more"], true);
    let pub_b = page1["items"][0]["publication_id"]
        .as_str()
        .expect("pub_b id")
        .to_owned();
    let cursor_a = page1["next_cursor"].as_str().expect("cursor_a").to_owned();

    let page2_resp = harness
        .get(
            &format!("{DAILY_PUBLICATIONS_PATH}?limit=1&cursor={cursor_a}"),
            Some(&harness.owner),
        )
        .await;
    assert_eq!(page2_resp.status(), StatusCode::OK);
    assert_no_store(&page2_resp);
    let page2 = Harness::body_json(page2_resp).await;
    assert_contract("OwnerEquityDailyPublicationPage", &page2);
    assert_eq!(page2["has_more"], false);
    assert!(page2["next_cursor"].is_null());
    let pub_a = page2["items"][0]["publication_id"]
        .as_str()
        .expect("pub_a id")
        .to_owned();
    assert_ne!(pub_a, pub_b);

    // Member gets 403 on all 4 endpoints.
    for (method, path, body) in [
        ("GET", DAILY_STATE_PATH.to_owned(), None),
        (
            "PUT",
            DAILY_SETTINGS_PATH.to_owned(),
            Some(json!({"enabled": true})),
        ),
        ("GET", DAILY_PUBLICATIONS_PATH.to_owned(), None),
        ("GET", format!("{DAILY_PUBLICATIONS_PATH}/{pub_a}"), None),
    ] {
        let resp = harness
            .send(
                method,
                &path,
                Some(&harness.member),
                method == "PUT",
                Some(Harness::RID),
                (method == "PUT").then_some("member-try"),
                body,
            )
            .await;
        assert_eq!(
            resp.status(),
            StatusCode::FORBIDDEN,
            "member {method} {path}"
        );
        assert_no_store(&resp);
    }

    // Other Owner gets 404 on Owner A's publication ID and 400 INVALID_CURSOR on Owner A's cursor.
    let other_detail = harness
        .get(
            &format!("{DAILY_PUBLICATIONS_PATH}/{pub_a}"),
            Some(&other_owner),
        )
        .await;
    assert_eq!(other_detail.status(), StatusCode::NOT_FOUND);
    assert_no_store(&other_detail);
    assert_eq!(
        Harness::error_code(&Harness::body_json(other_detail).await),
        "RESOURCE_NOT_FOUND"
    );

    let other_cursor = harness
        .get(
            &format!("{DAILY_PUBLICATIONS_PATH}?cursor={cursor_a}"),
            Some(&other_owner),
        )
        .await;
    assert_eq!(other_cursor.status(), StatusCode::BAD_REQUEST);
    assert_no_store(&other_cursor);
    assert_eq!(
        Harness::error_code(&Harness::body_json(other_cursor).await),
        "INVALID_CURSOR"
    );

    // Revoke krx-2026-02 (pub_b's entitlement) while keeping krx-2026-01 (pub_a's entitlement) ACTIVE.
    harness
        .seed_shared(
            "UPDATE public.data_entitlements
                SET status = 'REVOKED'
              WHERE contract_reference = 'krx-2026-02'",
        )
        .await;

    let filtered_state_resp = harness.get(DAILY_STATE_PATH, Some(&harness.owner)).await;
    assert_eq!(filtered_state_resp.status(), StatusCode::OK);
    assert_no_store(&filtered_state_resp);
    let filtered_state = Harness::body_json(filtered_state_resp).await;
    assert_contract("OwnerEquityDailyState", &filtered_state);
    assert_eq!(
        filtered_state["latest_publication"]["publication_id"],
        json!(pub_a)
    );

    let filtered_list_resp = harness
        .get(DAILY_PUBLICATIONS_PATH, Some(&harness.owner))
        .await;
    assert_eq!(filtered_list_resp.status(), StatusCode::OK);
    assert_no_store(&filtered_list_resp);
    let filtered_list = Harness::body_json(filtered_list_resp).await;
    assert_contract("OwnerEquityDailyPublicationPage", &filtered_list);
    let listed = filtered_list["items"].as_array().expect("items array");
    assert_eq!(listed.len(), 1);
    assert_eq!(listed[0]["publication_id"], json!(pub_a));

    let detail_a = harness
        .get(
            &format!("{DAILY_PUBLICATIONS_PATH}/{pub_a}"),
            Some(&harness.owner),
        )
        .await;
    assert_eq!(detail_a.status(), StatusCode::OK);
    assert_no_store(&detail_a);
    let detail_a_body = Harness::body_json(detail_a).await;
    assert_contract("OwnerEquityDailyPublicationDetail", &detail_a_body);
    assert_eq!(detail_a_body["publication_id"], json!(pub_a));

    let detail_b = harness
        .get(
            &format!("{DAILY_PUBLICATIONS_PATH}/{pub_b}"),
            Some(&harness.owner),
        )
        .await;
    assert_eq!(detail_b.status(), StatusCode::NOT_FOUND);
    assert_no_store(&detail_b);
    assert_eq!(
        Harness::error_code(&Harness::body_json(detail_b).await),
        "RESOURCE_NOT_FOUND"
    );

    // Expire all active entitlements: ON, list, and detail fail with 403 DATA_ENTITLEMENT_REQUIRED,
    // state reports rights_unavailable with null waiting_reason, and OFF still succeeds with 200.
    harness
        .seed_shared(
            "UPDATE public.data_entitlements
                SET status = 'EXPIRED'
              WHERE status = 'ACTIVE'",
        )
        .await;

    let expired_state_resp = harness.get(DAILY_STATE_PATH, Some(&harness.owner)).await;
    assert_eq!(expired_state_resp.status(), StatusCode::OK);
    assert_no_store(&expired_state_resp);
    let expired_state = Harness::body_json(expired_state_resp).await;
    assert_contract("OwnerEquityDailyState", &expired_state);
    assert_eq!(expired_state["status"], "rights_unavailable");
    assert!(expired_state["waiting_reason"].is_null());
    assert!(expired_state["latest_publication"].is_null());

    let expired_on = put_settings(
        &harness,
        &harness.owner,
        true,
        Some("expired-try-on"),
        json!({"enabled": true}),
    )
    .await;
    assert_eq!(expired_on.status(), StatusCode::FORBIDDEN);
    assert_no_store(&expired_on);
    assert_eq!(
        Harness::error_code(&Harness::body_json(expired_on).await),
        "DATA_ENTITLEMENT_REQUIRED"
    );

    let expired_list = harness
        .get(DAILY_PUBLICATIONS_PATH, Some(&harness.owner))
        .await;
    assert_eq!(expired_list.status(), StatusCode::FORBIDDEN);
    assert_no_store(&expired_list);
    assert_eq!(
        Harness::error_code(&Harness::body_json(expired_list).await),
        "DATA_ENTITLEMENT_REQUIRED"
    );

    let expired_detail = harness
        .get(
            &format!("{DAILY_PUBLICATIONS_PATH}/{pub_a}"),
            Some(&harness.owner),
        )
        .await;
    assert_eq!(expired_detail.status(), StatusCode::FORBIDDEN);
    assert_no_store(&expired_detail);
    assert_eq!(
        Harness::error_code(&Harness::body_json(expired_detail).await),
        "DATA_ENTITLEMENT_REQUIRED"
    );

    let expired_off = put_settings(
        &harness,
        &harness.owner,
        true,
        Some("expired-allow-off"),
        json!({"enabled": false}),
    )
    .await;
    assert_eq!(expired_off.status(), StatusCode::OK);
    assert_no_store(&expired_off);
    let expired_off_body = Harness::body_json(expired_off).await;
    assert_contract("OwnerEquityDailySettingsResponse", &expired_off_body);
    assert_eq!(expired_off_body, json!({"enabled": false}));

    worker_pool.close().await;
    harness.teardown().await;
}

#[tokio::test]
async fn http_daily_state_waiting_reasons_and_legacy_signals_compatibility_169() {
    let Some(harness) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let settled = NaiveDate::from_ymd_opt(2026, 12, 15).expect("settled");
    let today = NaiveDate::from_ymd_opt(2026, 12, 16).expect("today");
    let td_stale = TradingDate::parse("2026-12-14").expect("stale");
    let td_settled = TradingDate::parse("2026-12-15").expect("settled");
    set_daily_now(&harness, "2026-12-16T16:45:00+09:00").await;
    seed_calendar(&harness, settled, "TRADING", "2026-12-15T16:00:00+09:00").await;
    seed_calendar(&harness, today, "TRADING", "2026-12-16T16:00:00+09:00").await;
    let worker_pool = PgPoolOptions::new()
        .max_connections(1)
        .acquire_timeout(Duration::from_secs(20))
        .connect(&harness.worker_url)
        .await
        .expect("single-connection worker pool");

    let on_resp = put_settings(
        &harness,
        &harness.owner,
        true,
        Some("waiting-169-on"),
        json!({"enabled": true}),
    )
    .await;
    assert_eq!(on_resp.status(), StatusCode::OK);

    let gens = seed_ready_memberships(
        &harness,
        &worker_pool,
        &harness.owner,
        &[
            ("110001", td_settled, None),
            ("110002", td_settled, None),
            ("110003", td_stale, None),
        ],
        BASE_ENTITLEMENT,
    )
    .await;

    // 1. Before any worker attempt -> evaluation_pending.
    let resp = harness.get(DAILY_STATE_PATH, Some(&harness.owner)).await;
    assert_eq!(resp.status(), StatusCode::OK);
    assert_no_store(&resp);
    let body = Harness::body_json(resp).await;
    assert_contract("OwnerEquityDailyState", &body);
    assert_eq!(body["status"], "waiting_for_inputs");
    assert_eq!(body["waiting_reason"], "evaluation_pending");

    // 2. Worker runs while 1 of 3 READY lags behind settled T-1 -> ready_bars_pending.
    run_owner_equity_daily_cycle(&worker_pool)
        .await
        .expect("ready_bars_pending cycle");
    let resp = harness.get(DAILY_STATE_PATH, Some(&harness.owner)).await;
    assert_eq!(resp.status(), StatusCode::OK);
    assert_no_store(&resp);
    let body = Harness::body_json(resp).await;
    assert_contract("OwnerEquityDailyState", &body);
    assert_eq!(body["status"], "waiting_for_inputs");
    assert_eq!(body["waiting_reason"], "ready_bars_pending");

    // 3. 3rd instrument reaches settled T-1, no snapshot yet -> snapshot_missing.
    let g3_settled = seed_next_generation(
        &worker_pool,
        &harness.owner,
        &gens[2],
        td_settled,
        BASE_ENTITLEMENT,
    )
    .await;
    run_owner_equity_daily_cycle(&worker_pool)
        .await
        .expect("snapshot_missing cycle");
    let resp = harness.get(DAILY_STATE_PATH, Some(&harness.owner)).await;
    assert_eq!(resp.status(), StatusCode::OK);
    assert_no_store(&resp);
    let body = Harness::body_json(resp).await;
    assert_contract("OwnerEquityDailyState", &body);
    assert_eq!(body["status"], "waiting_for_inputs");
    assert_eq!(body["waiting_reason"], "snapshot_missing");

    // 4. Snapshot published, then generation bumped -> snapshot_generation_mismatch.
    publish_snapshot(
        &worker_pool,
        &harness.owner,
        td_settled,
        &[gens[0].clone(), gens[1].clone(), g3_settled.clone()],
        Some(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1),
    )
    .await;
    let g1_v2 = seed_next_generation(
        &worker_pool,
        &harness.owner,
        &gens[0],
        td_settled,
        BASE_ENTITLEMENT,
    )
    .await;
    run_owner_equity_daily_cycle(&worker_pool)
        .await
        .expect("generation mismatch cycle");
    let resp = harness.get(DAILY_STATE_PATH, Some(&harness.owner)).await;
    assert_eq!(resp.status(), StatusCode::OK);
    assert_no_store(&resp);
    let body = Harness::body_json(resp).await;
    assert_contract("OwnerEquityDailyState", &body);
    assert_eq!(body["status"], "waiting_for_inputs");
    assert_eq!(body["waiting_reason"], "snapshot_generation_mismatch");

    // 5. Matching snapshot arrives before 18:30 -> published, waiting_reason null.
    publish_snapshot(
        &worker_pool,
        &harness.owner,
        td_settled,
        &[g1_v2, gens[1].clone(), g3_settled],
        Some(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1),
    )
    .await;
    run_owner_equity_daily_cycle(&worker_pool)
        .await
        .expect("published cycle");
    let resp = harness.get(DAILY_STATE_PATH, Some(&harness.owner)).await;
    assert_eq!(resp.status(), StatusCode::OK);
    assert_no_store(&resp);
    let body = Harness::body_json(resp).await;
    assert_contract("OwnerEquityDailyState", &body);
    assert_eq!(body["status"], "published");
    assert!(body["waiting_reason"].is_null());
    assert!(body["latest_publication"].is_object());

    // 6. Legacy account with factor_version IS NULL still reads GET /signals/latest
    //    while Daily /state reports waiting_for_inputs + snapshot_version_unsupported.
    let legacy_owner = harness
        .seed_user(
            Role::Owner,
            "legacy-owner@lagrange.test",
            "legacy-iss",
            "legacy-sub",
        )
        .await;
    seed_entitlement(
        &harness,
        legacy_owner.user_id,
        BASE_ENTITLEMENT_REF,
        BASE_ENTITLEMENT_HEX,
    )
    .await;
    let legacy_on = put_settings(
        &harness,
        &legacy_owner,
        true,
        Some("legacy-on"),
        json!({"enabled": true}),
    )
    .await;
    assert_eq!(legacy_on.status(), StatusCode::OK);
    let legacy_gens = seed_ready_memberships(
        &harness,
        &worker_pool,
        &legacy_owner,
        &[("110002", td_settled, None)],
        BASE_ENTITLEMENT,
    )
    .await;
    publish_snapshot(&worker_pool, &legacy_owner, td_settled, &legacy_gens, None).await;
    run_owner_equity_daily_cycle(&worker_pool)
        .await
        .expect("legacy unsupported version cycle");

    let legacy_signals_resp = harness.get(SIGNALS_LATEST_PATH, Some(&legacy_owner)).await;
    assert_eq!(legacy_signals_resp.status(), StatusCode::OK);
    let legacy_signals = Harness::body_json(legacy_signals_resp).await;
    assert_eq!(
        legacy_signals["rows"].as_array().expect("rows array").len(),
        1
    );

    let legacy_state_resp = harness.get(DAILY_STATE_PATH, Some(&legacy_owner)).await;
    assert_eq!(legacy_state_resp.status(), StatusCode::OK);
    assert_no_store(&legacy_state_resp);
    let legacy_state = Harness::body_json(legacy_state_resp).await;
    assert_contract("OwnerEquityDailyState", &legacy_state);
    assert_eq!(legacy_state["status"], "waiting_for_inputs");
    assert_eq!(
        legacy_state["waiting_reason"],
        "snapshot_version_unsupported"
    );

    // 7. Expire all active entitlements -> rights_unavailable with waiting_reason null.
    harness
        .seed_shared(
            "UPDATE public.data_entitlements
                SET status = 'EXPIRED'
              WHERE status = 'ACTIVE'",
        )
        .await;
    for user in [&harness.owner, &legacy_owner] {
        let resp = harness.get(DAILY_STATE_PATH, Some(user)).await;
        assert_eq!(resp.status(), StatusCode::OK);
        assert_no_store(&resp);
        let body = Harness::body_json(resp).await;
        assert_contract("OwnerEquityDailyState", &body);
        assert_eq!(body["status"], "rights_unavailable");
        assert!(body["waiting_reason"].is_null());
    }

    worker_pool.close().await;
    harness.teardown().await;
}

#[tokio::test]
async fn http_daily_past_publication_readback_survives_disable_and_reregistration() {
    let Some(harness) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let settled = NaiveDate::from_ymd_opt(2026, 12, 15).expect("settled");
    let td_settled = TradingDate::parse("2026-12-15").expect("settled");
    let today = NaiveDate::from_ymd_opt(2026, 12, 16).expect("today");
    set_daily_now(&harness, "2026-12-16T17:00:00+09:00").await;
    seed_calendar(&harness, settled, "TRADING", "2026-12-15T16:00:00+09:00").await;
    seed_calendar(&harness, today, "TRADING", "2026-12-16T16:00:00+09:00").await;
    let worker_pool = PgPoolOptions::new()
        .max_connections(1)
        .acquire_timeout(Duration::from_secs(20))
        .connect(&harness.worker_url)
        .await
        .expect("single-connection worker pool");

    let on_resp = put_settings(
        &harness,
        &harness.owner,
        true,
        Some("immut-on"),
        json!({"enabled": true}),
    )
    .await;
    assert_eq!(on_resp.status(), StatusCode::OK);

    let orig_gens = seed_ready_memberships(
        &harness,
        &worker_pool,
        &harness.owner,
        &[
            ("110001", td_settled, None),
            ("110002", td_settled, None),
            ("110003", td_settled, None),
        ],
        BASE_ENTITLEMENT,
    )
    .await;
    publish_snapshot(
        &worker_pool,
        &harness.owner,
        td_settled,
        &orig_gens,
        Some(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1),
    )
    .await;
    assert_eq!(
        run_owner_equity_daily_cycle(&worker_pool)
            .await
            .expect("publish original")
            .published,
        1
    );

    let state_body =
        Harness::body_json(harness.get(DAILY_STATE_PATH, Some(&harness.owner)).await).await;
    let pub_id = state_body["latest_publication"]["publication_id"]
        .as_str()
        .expect("pub_id")
        .to_owned();
    let detail_path = format!("{DAILY_PUBLICATIONS_PATH}/{pub_id}");
    let orig_detail_resp = harness.get(&detail_path, Some(&harness.owner)).await;
    assert_eq!(orig_detail_resp.status(), StatusCode::OK);
    assert_no_store(&orig_detail_resp);
    let orig_detail = Harness::body_json(orig_detail_resp).await;
    assert_contract("OwnerEquityDailyPublicationDetail", &orig_detail);

    // Mutate universe (disable + re-register 110002) and disable Daily.
    disable_membership(&harness, &harness.owner, orig_gens[1].membership_id).await;
    let _reregistered = seed_ready_memberships(
        &harness,
        &worker_pool,
        &harness.owner,
        &[("110002", td_settled, None)],
        BASE_ENTITLEMENT,
    )
    .await;
    let off_resp = put_settings(
        &harness,
        &harness.owner,
        true,
        Some("immut-off"),
        json!({"enabled": false}),
    )
    .await;
    assert_eq!(off_resp.status(), StatusCode::OK);

    let reread_resp = harness.get(&detail_path, Some(&harness.owner)).await;
    assert_eq!(reread_resp.status(), StatusCode::OK);
    assert_no_store(&reread_resp);
    let reread_detail = Harness::body_json(reread_resp).await;
    assert_contract("OwnerEquityDailyPublicationDetail", &reread_detail);
    assert_eq!(
        reread_detail, orig_detail,
        "past publication readback must remain identical after disable, re-registration, and Daily OFF"
    );

    worker_pool.close().await;
    harness.teardown().await;
}

#[tokio::test]
async fn http_daily_publication_detail_constant_query_scaling_1_vs_100() {
    const TRACKED_TABLES: [&str; 11] = [
        "instruments",
        "owner_equity_memberships",
        "owner_equity_instrument_generations",
        "owner_equity_generation_admissions",
        "owner_equity_signal_snapshots",
        "owner_equity_signal_snapshot_rows",
        "owner_equity_daily_settings",
        "owner_equity_daily_setting_receipts",
        "owner_equity_daily_attempts",
        "owner_equity_daily_publications",
        "data_entitlements",
    ];

    let Some(harness) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let settled = NaiveDate::from_ymd_opt(2026, 12, 15).expect("settled");
    let td_settled = TradingDate::parse("2026-12-15").expect("settled");
    let today = NaiveDate::from_ymd_opt(2026, 12, 16).expect("today");
    set_daily_now(&harness, "2026-12-16T17:00:00+09:00").await;
    seed_calendar(&harness, settled, "TRADING", "2026-12-15T16:00:00+09:00").await;
    seed_calendar(&harness, today, "TRADING", "2026-12-16T16:00:00+09:00").await;
    let worker_pool = PgPoolOptions::new()
        .max_connections(1)
        .acquire_timeout(Duration::from_secs(20))
        .connect(&harness.worker_url)
        .await
        .expect("single-connection worker pool");

    // Route ALL HTTP calls in this test through a single-connection app pool so
    // `harness.app_pool` never buffers background stats during measurement.
    let single_app_pool = PgPoolOptions::new()
        .max_connections(1)
        .acquire_timeout(Duration::from_secs(20))
        .connect(&harness.app_url)
        .await
        .expect("single-connection app pool");
    let measured_state = ApiState::from_pools(
        (*harness.state().cfg).clone(),
        single_app_pool.clone(),
        harness.admin_pool.clone(),
        harness.audit_pool.clone(),
    )
    .await
    .expect("measured api state");
    let measured_router = api_router(measured_state);

    let owner_1 = harness
        .seed_user(Role::Owner, "scale-1@lagrange.test", "scale-iss", "scale-1")
        .await;
    let owner_100 = harness
        .seed_user(
            Role::Owner,
            "scale-100@lagrange.test",
            "scale-iss",
            "scale-100",
        )
        .await;
    for user in [&owner_1, &owner_100] {
        seed_entitlement(
            &harness,
            user.user_id,
            BASE_ENTITLEMENT_REF,
            BASE_ENTITLEMENT_HEX,
        )
        .await;
        let resp = Harness::send_to(
            measured_router.clone(),
            "PUT",
            DAILY_SETTINGS_PATH,
            Some(user),
            true,
            Some(Harness::RID),
            Some("scale-on"),
            Some(json!({"enabled": true})),
        )
        .await;
        assert_eq!(resp.status(), StatusCode::OK);
    }

    let gens_1 = seed_ready_memberships(
        &harness,
        &worker_pool,
        &owner_1,
        &[("100001", td_settled, Some(true))],
        BASE_ENTITLEMENT,
    )
    .await;
    publish_snapshot(
        &worker_pool,
        &owner_1,
        td_settled,
        &gens_1,
        Some(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1),
    )
    .await;

    let symbols_100 = (0..100_usize)
        .map(|idx| format!("{:06}", 100_001 + idx))
        .collect::<Vec<_>>();
    let specs_100 = symbols_100
        .iter()
        .enumerate()
        .map(|(idx, symbol)| (symbol.as_str(), td_settled, Some(idx < 7)))
        .collect::<Vec<_>>();
    let gens_100 = seed_ready_memberships(
        &harness,
        &worker_pool,
        &owner_100,
        &specs_100,
        BASE_ENTITLEMENT,
    )
    .await;
    publish_snapshot(
        &worker_pool,
        &owner_100,
        td_settled,
        &gens_100,
        Some(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1),
    )
    .await;

    let scale_report = run_owner_equity_daily_cycle(&worker_pool)
        .await
        .expect("publish 1 and 100 scale publications");
    assert_eq!(scale_report.published, 2);

    let pub_1: Uuid = sqlx::query_scalar(
        "SELECT id FROM public.owner_equity_daily_publications WHERE owner_user_id = $1",
    )
    .bind(owner_1.user_id)
    .fetch_one(&worker_pool)
    .await
    .expect("pub_1 id");
    let pub_100: Uuid = sqlx::query_scalar(
        "SELECT id FROM public.owner_equity_daily_publications WHERE owner_user_id = $1",
    )
    .bind(owner_100.user_id)
    .fetch_one(&worker_pool)
    .await
    .expect("pub_100 id");

    flush_single_conn_stats(&worker_pool).await;
    worker_pool.close().await;
    flush_single_conn_stats(&harness.owner_pool).await;

    // Measure 1-instrument GET /publications/{pub_1}.
    flush_single_conn_stats(&single_app_pool).await;
    let before_1 = read_table_stats(&harness.owner_pool, &TRACKED_TABLES).await;
    let resp_1 = Harness::send_to(
        measured_router.clone(),
        "GET",
        &format!("{DAILY_PUBLICATIONS_PATH}/{pub_1}"),
        Some(&owner_1),
        false,
        Some(Harness::RID),
        None,
        None,
    )
    .await;
    assert_eq!(resp_1.status(), StatusCode::OK);
    assert_no_store(&resp_1);
    let body_1 = Harness::body_json(resp_1).await;
    assert_contract("OwnerEquityDailyPublicationDetail", &body_1);
    assert_eq!(body_1["evaluated_count"], 1);
    assert_eq!(body_1["selected_count"], 1);
    assert_eq!(body_1["cash_weight_bps"], 8_000);
    assert_eq!(body_1["items"].as_array().expect("items_1").len(), 1);
    flush_single_conn_stats(&single_app_pool).await;
    let after_1 = read_table_stats(&harness.owner_pool, &TRACKED_TABLES).await;
    let delta_1 = diff_table_stats(&before_1, &after_1);

    // Measure 100-instrument GET /publications/{pub_100}.
    flush_single_conn_stats(&single_app_pool).await;
    let before_100 = read_table_stats(&harness.owner_pool, &TRACKED_TABLES).await;
    let resp_100 = Harness::send_to(
        measured_router,
        "GET",
        &format!("{DAILY_PUBLICATIONS_PATH}/{pub_100}"),
        Some(&owner_100),
        false,
        Some(Harness::RID),
        None,
        None,
    )
    .await;
    assert_eq!(resp_100.status(), StatusCode::OK);
    assert_no_store(&resp_100);
    let body_100 = Harness::body_json(resp_100).await;
    assert_contract("OwnerEquityDailyPublicationDetail", &body_100);
    assert_eq!(body_100["evaluated_count"], 100);
    assert_eq!(body_100["selected_count"], 5);
    assert_eq!(body_100["cash_weight_bps"], 0);
    assert_eq!(body_100["items"].as_array().expect("items_100").len(), 100);
    flush_single_conn_stats(&single_app_pool).await;
    let after_100 = read_table_stats(&harness.owner_pool, &TRACKED_TABLES).await;
    let delta_100 = diff_table_stats(&before_100, &after_100);

    // Both 1 and 100 instruments perform exactly 1 scan on owner_equity_daily_publications,
    // 0 scans on every membership/generation/snapshot/instrument table, and 0 inserts on GET.
    assert_eq!(delta_1["owner_equity_daily_publications"].scans, 1);
    assert_eq!(delta_100["owner_equity_daily_publications"].scans, 1);
    for table in [
        "instruments",
        "owner_equity_memberships",
        "owner_equity_instrument_generations",
        "owner_equity_generation_admissions",
        "owner_equity_signal_snapshots",
        "owner_equity_signal_snapshot_rows",
        "owner_equity_daily_settings",
        "owner_equity_daily_attempts",
    ] {
        assert_eq!(delta_1[table].scans, 0, "1-item GET must not scan {table}");
        assert_eq!(
            delta_100[table].scans, 0,
            "100-item GET must not scan {table}"
        );
    }
    for table in [
        "owner_equity_daily_settings",
        "owner_equity_daily_setting_receipts",
        "owner_equity_daily_attempts",
        "owner_equity_daily_publications",
    ] {
        assert_eq!(
            delta_1[table].inserts, 0,
            "1-item GET must not insert into {table}"
        );
        assert_eq!(
            delta_100[table].inserts, 0,
            "100-item GET must not insert into {table}"
        );
    }

    single_app_pool.close().await;
    harness.teardown().await;
}

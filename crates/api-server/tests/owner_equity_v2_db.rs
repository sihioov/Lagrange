//! PostgreSQL-backed WP-4 publication and WP-5 scheduling contracts.
//!
//! The common harness creates a fresh database, applies the repository's
//! embedded migrations, and connects through the production `app` and
//! `worker` roles.  No provider is called: the adapter returns deterministic
//! in-memory candidates and the real WP-3 factor engine runs in the worker.

mod common;

use std::collections::{BTreeMap, BTreeSet};
use std::sync::Arc;
use std::time::Duration;

use api_server::repos::owner_equity_v2::{
    OwnerEquityMutationPins, OwnerEquityRepoError, OwnerEquityV2Repo,
};
use async_trait::async_trait;
use auth::entitlement::Role;
use axum::body::Body;
use axum::http::Request;
use chrono::{DateTime, FixedOffset, NaiveDate, TimeZone, Utc};
use common::{Harness, UserCtx, actor_pool};
use domain::{
    BatchId, CodeCommit, ContentHash, InstrumentId, OwnerEquityUniverseHash, RetryDisposition,
    TradingDate,
};
use factor_engine::{
    OwnerEquityDailySelectionError, OwnerEquityDailySelectionReason,
    OwnerEquitySignalSnapshotReplay, ResearchCondition, select_owner_equity_daily,
};
use job_queue::owner_equity_v2::{
    AdmittedGenerationDescriptor, OWNER_EQUITY_V2_JOB_TYPE, OwnerEquityCoverage,
    OwnerEquityJobAction, OwnerEquityJobPayload, OwnerEquityMaterialization,
    OwnerEquityPriorCandidate, OwnerEquityRunOutcome, OwnerEquityScheduleError,
    OwnerEquitySchedulePins, OwnerEquityWorkFailure, OwnerEquityWorkerAdapter,
    OwnerEquityWorkerError, PreparedOwnerEquityGeneration, eligible_schedule_date,
    process_owner_equity_claim, run_owner_equity_schedule_cycle,
};
use job_queue::{AttemptOutcome, JobQueue, JobStatus, QueueConfig};
use market_data::owner_equity_v2::merge_owner_equity_incremental_candidate;
use market_data::owner_equity_v2::{
    OWNER_EQUITY_V2_CANDIDATE_VERSION, OWNER_EQUITY_V2_CONTRACT_VERSION, OWNER_ONLY_WARNING,
    OwnerEquityBar, OwnerEquityBarField, OwnerEquityCaptureKind, OwnerEquityGenerationCandidate,
    OwnerEquityOverlapConflict, OwnerEquitySourcePins, PRICE_SEMANTICS, RESEARCH_ONLY_WARNING,
    STRICT_PIT_WARNING, VENDOR_SNAPSHOT_WARNING,
};
use std::sync::atomic::{AtomicUsize, Ordering};
use tokio::sync::{Mutex, Notify, RwLock};
use tower::ServiceExt;
use uuid::Uuid;

const CODE_COMMIT: &str = "0123456789abcdef0123456789abcdef01234567";
const ENTITLEMENT_REFERENCE: &str = "krx-2026-01";
const WP5_SCHEDULE_ENTITLEMENT_REFERENCE: &str = "wp5-owner-equity-scheduler-date-window";
const TARGET_SESSIONS: i32 = 130;
const MINIMUM_SESSIONS: i32 = 121;

#[derive(Clone, Default)]
struct FakeAdapter {
    candidates: Arc<RwLock<BTreeMap<String, OwnerEquityGenerationCandidate>>>,
    validate_calls: Arc<AtomicUsize>,
    backfill_calls: Arc<AtomicUsize>,
    materialize_calls: Arc<AtomicUsize>,
    loaded_candidates: Arc<AtomicUsize>,
    insufficient_once: Arc<Mutex<BTreeSet<String>>>,
    fail_incremental_once: Arc<Mutex<bool>>,
    fail_incremental_missing_once: Arc<Mutex<bool>>,
}

impl FakeAdapter {
    async fn make_insufficient_once(&self, instrument_id: &str) {
        self.insufficient_once
            .lock()
            .await
            .insert(instrument_id.to_owned());
    }

    fn call_counts(&self) -> (usize, usize, usize, usize) {
        (
            self.validate_calls.load(Ordering::Relaxed),
            self.backfill_calls.load(Ordering::Relaxed),
            self.materialize_calls.load(Ordering::Relaxed),
            self.loaded_candidates.load(Ordering::Relaxed),
        )
    }
}

#[async_trait]
impl OwnerEquityWorkerAdapter for FakeAdapter {
    async fn validate(
        &self,
        _payload: &OwnerEquityJobPayload,
    ) -> Result<(), OwnerEquityWorkFailure> {
        self.validate_calls.fetch_add(1, Ordering::Relaxed);
        Ok(())
    }

    async fn backfill(
        &self,
        _payload: &OwnerEquityJobPayload,
    ) -> Result<(), OwnerEquityWorkFailure> {
        self.backfill_calls.fetch_add(1, Ordering::Relaxed);
        Ok(())
    }

    async fn backfill_with_prior(
        &self,
        _owner_user_id: Uuid,
        payload: &OwnerEquityJobPayload,
        _prior: Option<&OwnerEquityPriorCandidate>,
    ) -> Result<(), OwnerEquityWorkFailure> {
        if payload.action == OwnerEquityJobAction::Incremental
            && std::mem::take(&mut *self.fail_incremental_missing_once.lock().await)
        {
            return Err(missing_evidence());
        }
        self.backfill(payload).await
    }

    async fn materialize(
        &self,
        payload: &OwnerEquityJobPayload,
    ) -> Result<OwnerEquityMaterialization, OwnerEquityWorkFailure> {
        self.materialize_calls.fetch_add(1, Ordering::Relaxed);
        if self
            .insufficient_once
            .lock()
            .await
            .remove(&payload.instrument_id)
        {
            return Ok(OwnerEquityMaterialization::InsufficientHistory(
                OwnerEquityCoverage {
                    observed_sessions: 120,
                    first_session: Some(
                        payload
                            .requested_through
                            .checked_add_days(-119)
                            .expect("fixture coverage start"),
                    ),
                    last_session: Some(payload.requested_through),
                },
            ));
        }
        let candidate = candidate_for(payload);
        self.candidates
            .write()
            .await
            .insert(payload.instrument_id.clone(), candidate.clone());
        Ok(OwnerEquityMaterialization::Ready(Box::new(
            PreparedOwnerEquityGeneration {
                artifact_manifest_sha256: ContentHash::from_bytes(
                    format!(
                        "artifact:{}:{}",
                        payload.instrument_id,
                        payload.expected_generation.expect("generation action")
                    )
                    .as_bytes(),
                ),
                candidate,
            },
        )))
    }

    async fn materialize_with_prior(
        &self,
        _owner_user_id: Uuid,
        payload: &OwnerEquityJobPayload,
        prior: Option<&OwnerEquityPriorCandidate>,
    ) -> Result<OwnerEquityMaterialization, OwnerEquityWorkFailure> {
        if payload.action != OwnerEquityJobAction::Incremental {
            return self.materialize(payload).await;
        }
        self.materialize_calls.fetch_add(1, Ordering::Relaxed);

        if std::mem::take(&mut *self.fail_incremental_once.lock().await) {
            return Err(OwnerEquityWorkFailure::incremental_overlap_changed(
                OwnerEquityOverlapConflict {
                    session_date: TradingDate::parse("2026-08-31").expect("fixture conflict date"),
                    changed_fields: vec![OwnerEquityBarField::Close],
                },
            ));
        }

        let prior = prior.ok_or_else(missing_evidence)?;
        let incremental = incremental_candidate_for(payload, prior);
        let prior_artifact = ContentHash::parse(&prior.descriptor.artifact_manifest_sha256)
            .map_err(|_| missing_evidence())?;
        let candidate = merge_owner_equity_incremental_candidate(
            &prior.candidate,
            prior_artifact,
            &incremental,
        )
        .map_err(|_| missing_evidence())?;
        let generation = payload.expected_generation.expect("incremental generation");
        self.candidates
            .write()
            .await
            .insert(payload.instrument_id.clone(), candidate.clone());
        Ok(OwnerEquityMaterialization::Ready(Box::new(
            PreparedOwnerEquityGeneration {
                artifact_manifest_sha256: ContentHash::from_bytes(
                    format!("artifact:{}:{generation}", payload.instrument_id).as_bytes(),
                ),
                candidate,
            },
        )))
    }

    async fn load_admitted_candidate(
        &self,
        descriptor: &AdmittedGenerationDescriptor,
    ) -> Result<OwnerEquityGenerationCandidate, OwnerEquityWorkFailure> {
        self.loaded_candidates.fetch_add(1, Ordering::Relaxed);
        self.candidates
            .read()
            .await
            .get(&descriptor.instrument_id)
            .cloned()
            .ok_or_else(missing_evidence)
    }
}

#[derive(Clone)]
struct PublicationGateAdapter {
    inner: FakeAdapter,
    materializing: Arc<Notify>,
    release: Arc<Notify>,
}

#[async_trait]
impl OwnerEquityWorkerAdapter for PublicationGateAdapter {
    async fn validate(
        &self,
        payload: &OwnerEquityJobPayload,
    ) -> Result<(), OwnerEquityWorkFailure> {
        self.inner.validate(payload).await
    }

    async fn backfill(
        &self,
        payload: &OwnerEquityJobPayload,
    ) -> Result<(), OwnerEquityWorkFailure> {
        self.inner.backfill(payload).await
    }

    async fn materialize(
        &self,
        payload: &OwnerEquityJobPayload,
    ) -> Result<OwnerEquityMaterialization, OwnerEquityWorkFailure> {
        self.materializing.notify_one();
        self.release.notified().await;
        self.inner.materialize(payload).await
    }

    async fn load_admitted_candidate(
        &self,
        descriptor: &AdmittedGenerationDescriptor,
    ) -> Result<OwnerEquityGenerationCandidate, OwnerEquityWorkFailure> {
        self.inner.load_admitted_candidate(descriptor).await
    }
}

fn missing_evidence() -> OwnerEquityWorkFailure {
    OwnerEquityWorkFailure::new("EVIDENCE_MISSING", RetryDisposition::Terminal)
        .expect("typed fixture failure")
}

fn pins() -> OwnerEquityMutationPins {
    OwnerEquityMutationPins {
        code_commit: CODE_COMMIT.to_owned(),
        entitlement_reference: ENTITLEMENT_REFERENCE.to_owned(),
        entitlement_sha256: format!("sha256:{}", "d".repeat(64)),
        requested_through: TradingDate::parse("2026-08-31").expect("fixture date"),
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct ScheduleFixtureDateWindow {
    eligible: NaiveDate,
    prior_close: NaiveDate,
    settled_prior: NaiveDate,
    initial_session: NaiveDate,
    initial_candidate_start: NaiveDate,
}

fn schedule_fixture_date_window(eligible: NaiveDate) -> ScheduleFixtureDateWindow {
    let prior_close = eligible.pred_opt().expect("prior fixture close");
    let settled_prior = prior_close.pred_opt().expect("settled prior fixture close");
    let initial_session = settled_prior.pred_opt().expect("initial fixture session");
    let initial_candidate_start = initial_session
        .checked_sub_signed(chrono::Duration::days(120))
        .expect("initial candidate coverage start");
    ScheduleFixtureDateWindow {
        eligible,
        prior_close,
        settled_prior,
        initial_session,
        initial_candidate_start,
    }
}

fn candidate_for(payload: &OwnerEquityJobPayload) -> OwnerEquityGenerationCandidate {
    let generation = payload.expected_generation.expect("generation action");
    let instrument_id = InstrumentId::parse(&payload.instrument_id).expect("fixture instrument");
    let requested_end = payload.requested_through;
    let requested_start = requested_end
        .checked_add_days(-120)
        .expect("fixture history start");
    let symbol_bias = instrument_id
        .symbol()
        .parse::<u64>()
        .expect("numeric KRX fixture")
        % 1_000;
    let bars = (0..121_u64)
        .map(|offset| {
            let fixture_close = selection_fixture_close(instrument_id.symbol(), offset);
            let close =
                fixture_close.unwrap_or_else(|| 10_000 + symbol_bias + offset * (generation + 1));
            let volume = if fixture_close.is_some() {
                100_000
            } else {
                100_000 + symbol_bias + offset * 100
            };
            OwnerEquityBar {
                session_date: requested_start
                    .checked_add_days(i64::try_from(offset).expect("small fixture offset"))
                    .expect("fixture session"),
                open: close,
                high: close + 10,
                low: close - 10,
                close,
                volume,
            }
        })
        .collect::<Vec<_>>();
    let code_commit = CodeCommit::parse(&payload.code_commit).expect("fixture commit");
    let entitlement_sha256 =
        ContentHash::parse(&payload.entitlement_sha256).expect("fixture entitlement hash");
    let display_name = match instrument_id.symbol() {
        "005930" => Some("Fixture 005930".to_owned()),
        "110001" => Some("Fixture A".to_owned()),
        "110002" => Some("Fixture B".to_owned()),
        "110003" => Some("Fixture C".to_owned()),
        "110004" => Some("Fixture D".to_owned()),
        "110005" => Some("Fixture E".to_owned()),
        "110006" => Some("Fixture F".to_owned()),
        _ => None,
    };
    OwnerEquityGenerationCandidate {
        candidate_version: OWNER_EQUITY_V2_CANDIDATE_VERSION.to_owned(),
        contract_version: OWNER_EQUITY_V2_CONTRACT_VERSION.to_owned(),
        capture_kind: if payload.action == OwnerEquityJobAction::Incremental {
            OwnerEquityCaptureKind::Incremental
        } else {
            OwnerEquityCaptureKind::Initial
        },
        instrument_id,
        display_name,
        requested_start,
        requested_end,
        target_observed_sessions: u32::try_from(TARGET_SESSIONS).expect("positive target"),
        minimum_observed_sessions: u32::try_from(MINIMUM_SESSIONS).expect("positive minimum"),
        observed_sessions: 121,
        first_observed_date: bars.first().expect("bars").session_date,
        last_observed_date: bars.last().expect("bars").session_date,
        bars,
        source_pins: OwnerEquitySourcePins {
            capture_identity_sha256: ContentHash::from_bytes(
                format!("identity:{}:{generation}", payload.instrument_id).as_bytes(),
            ),
            raw_batch_id: BatchId::from_uuid(Uuid::new_v4()),
            raw_manifest_sha256: ContentHash::from_bytes(
                format!("raw:{}:{generation}", payload.instrument_id).as_bytes(),
            ),
            batch_json_sha256: ContentHash::from_bytes(
                format!("batch:{}:{generation}", payload.instrument_id).as_bytes(),
            ),
            entitlement_reference: payload.entitlement_reference.clone(),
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

fn selection_fixture_close(symbol: &str, offset: u64) -> Option<u64> {
    let anchors: [i64; 4] = match symbol {
        "110001" => [1_000, 4_000, 20_000, 20_000],
        "110002" => [1_000, 3_000, 5_000, 7_000],
        "110003" => [1_000, 1_900, 2_250, 3_500],
        "110004" => [1_000, 1_800, 2_700, 2_200],
        "110005" => [1_000, 1_450, 1_550, 1_550],
        "110006" => [1_000, 1_000, 1_000, 1_021],
        _ => return None,
    };
    let (left_index, right_index, left_close, right_close) = if offset <= 60 {
        (0_i64, 60_i64, anchors[0], anchors[1])
    } else if offset <= 100 {
        (60_i64, 100_i64, anchors[1], anchors[2])
    } else {
        (100_i64, 120_i64, anchors[2], anchors[3])
    };
    let offset = i64::try_from(offset).expect("fixture offset is bounded");
    let close = left_close
        + (right_close - left_close) * (offset - left_index) / (right_index - left_index);
    Some(u64::try_from(close).expect("piecewise fixture closes stay positive"))
}

fn incremental_candidate_for(
    payload: &OwnerEquityJobPayload,
    prior: &OwnerEquityPriorCandidate,
) -> OwnerEquityGenerationCandidate {
    let mut candidate = candidate_for(payload);
    let prior_last = prior.candidate.last_observed_date;
    let mut bars = vec![
        prior
            .candidate
            .bars
            .last()
            .expect("admitted prior has bars")
            .clone(),
    ];
    let symbol_bias = InstrumentId::parse(&payload.instrument_id)
        .expect("fixture instrument")
        .symbol()
        .parse::<u64>()
        .expect("numeric KRX fixture")
        % 1_000;
    let generation = payload.expected_generation.expect("generation action");
    let mut date = prior_last.checked_add_days(1).expect("next fixture date");
    let mut offset = 0_u64;
    while date <= payload.requested_through {
        let close = 20_000 + symbol_bias + generation * 100 + offset;
        bars.push(OwnerEquityBar {
            session_date: date,
            open: close,
            high: close + 10,
            low: close - 10,
            close,
            volume: 200_000 + symbol_bias + offset * 100,
        });
        date = date.checked_add_days(1).expect("next fixture date");
        offset += 1;
    }

    candidate.requested_start = prior_last;
    candidate.observed_sessions = u32::try_from(bars.len()).expect("small fixture range");
    candidate.first_observed_date = bars.first().expect("overlap bar").session_date;
    candidate.last_observed_date = bars.last().expect("new fixture bar").session_date;
    candidate.bars = bars;
    candidate
}

async fn provision_policy(harness: &Harness, owner: &UserCtx, maximum: i32) {
    let repo = OwnerEquityV2Repo::new(harness.app_pool.clone());
    let (policy, memberships) = repo
        .list(&owner.actor())
        .await
        .expect("migration-provisioned owner policy exists");
    assert_eq!(policy.max_active_instruments, 100);
    assert_eq!(policy.target_observed_sessions, 261);
    assert_eq!(policy.minimum_observed_sessions, MINIMUM_SESSIONS);
    assert!(memberships.is_empty());

    harness
        .seed_migration_owner(
            owner,
            &format!(
                "UPDATE owner_equity_universe_policies \
                 SET max_active_instruments = {maximum}, \
                     target_observed_sessions = {TARGET_SESSIONS}, \
                     minimum_observed_sessions = {MINIMUM_SESSIONS} \
                 WHERE owner_user_id = '{}'",
                owner.user_id
            ),
        )
        .await;

    let (policy, memberships) = repo
        .list(&owner.actor())
        .await
        .expect("updated owner policy remains visible to its actor");
    assert_eq!(policy.max_active_instruments, maximum);
    assert_eq!(policy.target_observed_sessions, TARGET_SESSIONS);
    assert_eq!(policy.minimum_observed_sessions, MINIMUM_SESSIONS);
    assert!(memberships.is_empty());
}

async fn seed_owner(harness: &Harness, suffix: &str, maximum: i32) -> UserCtx {
    let owner = harness
        .seed_user(
            Role::Owner,
            &format!("oev2-{suffix}@lagrange.test"),
            "owner-equity-v2-db",
            suffix,
        )
        .await;
    provision_policy(harness, &owner, maximum).await;
    owner
}

async fn seed_schedule_calendar(harness: &Harness, session_date: NaiveDate, session_type: &str) {
    assert!(matches!(session_type, "TRADING" | "CLOSED"));
    let batch_id = Uuid::new_v4();
    let date = session_date.to_string();
    let hash = "c".repeat(64);
    harness
        .seed_shared(&format!(
            "INSERT INTO data_batches \
             (provider, market, batch_date, kind, storage_path, content_sha256, \
              bytes_size, retrieved_at, source_batch_id, source_file_name, fetch_mode) \
             VALUES ('KRX', 'KR', DATE '{date}', 'CALENDAR', \
                     'synthetic/wp5-owner-v2-calendar', '{hash}', 1, \
                     pg_catalog.clock_timestamp(), '{batch_id}', 'calendar.json', 'credentialed')"
        ))
        .await;
    harness
        .seed_shared(&format!(
            "INSERT INTO trading_calendar_versions \
             (exchange, session_date, session_type, timezone, source, source_version, \
              source_batch_id, content_sha256, retrieved_at) \
             VALUES ('KRX', DATE '{date}', '{session_type}', 'Asia/Seoul', 'kis', \
                     'kis-chk-holiday-v1:schema-1', '{batch_id}', '{hash}', \
                     pg_catalog.clock_timestamp())"
        ))
        .await;
    harness
        .seed_shared(&format!(
            "INSERT INTO trading_calendars \
             (exchange, session_date, session_type, timezone, source, source_version, \
              source_batch_id, content_sha256, retrieved_at) \
             VALUES ('KRX', DATE '{date}', '{session_type}', 'Asia/Seoul', 'kis', \
                     'kis-chk-holiday-v1:schema-1', '{batch_id}', '{hash}', \
                     pg_catalog.clock_timestamp())"
        ))
        .await;
}

async fn seed_wp5_schedule_entitlement(harness: &Harness, window: ScheduleFixtureDateWindow) {
    let effective_from = window.initial_candidate_start;
    let effective_until = window.eligible;
    let sql = format!(
        "INSERT INTO data_entitlements \
         (id, contract_document_sha256, contract_reference, status, covered_datasets, \
          covered_uses, effective_from, effective_until, managed_by) \
         VALUES (gen_random_uuid(), repeat('d',64), \
                 '{WP5_SCHEDULE_ENTITLEMENT_REFERENCE}', 'ACTIVE', \
                 '[\"krx_eod_bars\"]'::jsonb, \
                 '[\"dataset\",\"factor\",\"recommendation\",\"backtest\",\"report\",\"benchmark\",\"paper_view\",\"payload\",\"download\"]'::jsonb, \
                 DATE '{effective_from}', DATE '{effective_until}', \
                 (SELECT id FROM users WHERE email='owner@lagrange.test'))"
    );
    harness.seed_shared(&sql).await;
}

#[test]
fn schedule_fixture_entitlement_window_covers_year_boundary_candidates() {
    let cases = [
        (
            NaiveDate::from_ymd_opt(2026, 12, 31).expect("2026 boundary"),
            NaiveDate::from_ymd_opt(2026, 12, 30).expect("2026 prior close"),
            NaiveDate::from_ymd_opt(2026, 12, 29).expect("2026 settled prior"),
            NaiveDate::from_ymd_opt(2026, 12, 28).expect("2026 initial session"),
            NaiveDate::from_ymd_opt(2026, 8, 30).expect("2026 initial coverage"),
        ),
        (
            NaiveDate::from_ymd_opt(2027, 1, 1).expect("2027 boundary"),
            NaiveDate::from_ymd_opt(2026, 12, 31).expect("2027 prior close"),
            NaiveDate::from_ymd_opt(2026, 12, 30).expect("2027 settled prior"),
            NaiveDate::from_ymd_opt(2026, 12, 29).expect("2027 initial session"),
            NaiveDate::from_ymd_opt(2026, 8, 31).expect("2027 initial coverage"),
        ),
    ];

    for (
        eligible,
        expected_prior_close,
        expected_settled_prior,
        expected_initial_session,
        expected_start,
    ) in cases
    {
        let window = schedule_fixture_date_window(eligible);
        assert_eq!(window.prior_close, expected_prior_close);
        assert_eq!(window.settled_prior, expected_settled_prior);
        assert_eq!(window.initial_session, expected_initial_session);
        assert_eq!(window.initial_candidate_start, expected_start);
        let current_candidate_start = window
            .eligible
            .checked_sub_signed(chrono::Duration::days(120))
            .expect("current candidate coverage start");
        for candidate_date in [
            window.initial_candidate_start,
            window.initial_session,
            window.settled_prior,
            window.prior_close,
            current_candidate_start,
            window.eligible,
        ] {
            assert!(
                window.initial_candidate_start <= candidate_date
                    && candidate_date <= window.eligible
            );
        }
    }
}

async fn table_count(pool: &sqlx::PgPool, table: &str, owner: Uuid) -> i64 {
    sqlx::query_scalar(sqlx::AssertSqlSafe(format!(
        "SELECT count(*) FROM public.{table} WHERE owner_user_id = $1"
    )))
    .bind(owner)
    .fetch_one(pool)
    .await
    .expect("fixture table count")
}

async fn persisted_signal_snapshot_replay(
    pool: &sqlx::PgPool,
    snapshot: &api_server::repos::owner_equity_v2::OwnerEquityLatestSnapshot,
    owner_user_id: Uuid,
) -> OwnerEquitySignalSnapshotReplay {
    let factor_version: Option<String> = sqlx::query_scalar(
        "SELECT factor_version
           FROM public.owner_equity_signal_snapshots
          WHERE id = $1 AND owner_user_id = $2 AND published_at IS NOT NULL",
    )
    .bind(snapshot.snapshot.id)
    .bind(owner_user_id)
    .fetch_one(pool)
    .await
    .expect("persisted factor version query");
    let rows = snapshot
        .rows
        .iter()
        .map(|row| row.signal.clone())
        .collect::<Vec<_>>();
    let universe_sha256 =
        OwnerEquityUniverseHash::from_active_ready(rows.iter().map(|row| &row.instrument_id))
            .expect("persisted row identities form a canonical universe");
    assert_eq!(
        universe_sha256.as_str(),
        snapshot.snapshot.universe_sha256,
        "persisted typed rows retain the header universe hash"
    );
    OwnerEquitySignalSnapshotReplay {
        factor_version,
        as_of: TradingDate::parse(&snapshot.snapshot.as_of_session.to_string())
            .expect("persisted snapshot date"),
        universe_sha256,
        row_count: usize::try_from(snapshot.snapshot.row_count)
            .expect("nonnegative persisted row count"),
        rows,
    }
}

#[tokio::test]
async fn owner_equity_v2_repository_queue_and_publication_are_atomic_and_actor_scoped() {
    let Some(harness) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    provision_policy(&harness, &harness.owner, 2).await;
    let other_owner = seed_owner(&harness, "other-owner", 2).await;
    let retry_owner = seed_owner(&harness, "retry-owner", 1).await;
    let crash_owner = seed_owner(&harness, "crash-owner", 1).await;
    let disabled_owner = seed_owner(&harness, "disabled-owner", 1).await;
    let atomic_owner = seed_owner(&harness, "atomic-owner", 1).await;

    let repo = OwnerEquityV2Repo::new(harness.app_pool.clone());
    let worker_pool = harness.worker_pool().await;
    for (table, column) in [
        ("public.owner_equity_signal_snapshots", "factor_version"),
        ("public.owner_equity_signal_snapshot_rows", "display_name"),
    ] {
        let grants: (bool, bool, bool) = sqlx::query_as(
            "SELECT has_column_privilege('worker', $1::text, $2::text, 'INSERT'),
                    has_table_privilege('worker', $1::text, 'INSERT'),
                    has_column_privilege('app', $1::text, $2::text, 'INSERT')",
        )
        .bind(table)
        .bind(column)
        .fetch_one(&worker_pool)
        .await
        .expect("read effective snapshot privileges");
        assert_eq!(
            grants,
            (true, false, false),
            "INSERT rights for {table}.{column}"
        );
    }
    let queue = JobQueue::new(
        worker_pool.clone(),
        None,
        QueueConfig {
            lease: Duration::from_secs(5),
            backoff_base: Duration::from_millis(1),
        },
    );
    let adapter = FakeAdapter::default();
    let owner_actor = harness.owner.actor();
    let other_actor = other_owner.actor();
    let body_a = "a".repeat(64);
    let body_b = "b".repeat(64);
    let mutation_pins = pins();

    // Policy provisioning is owner scoped. Member and unscoped sessions see
    // neither the policy nor any future membership through database RLS.
    let (policy, memberships) = repo.list(&owner_actor).await.expect("owner policy");
    assert_eq!(policy.max_active_instruments, 2);
    assert_eq!(policy.target_observed_sessions, TARGET_SESSIONS);
    assert_eq!(policy.minimum_observed_sessions, MINIMUM_SESSIONS);
    assert!(memberships.is_empty());
    assert!(matches!(
        repo.list(&harness.member.actor()).await,
        Err(OwnerEquityRepoError::NotFound)
    ));
    let unscoped: i64 = sqlx::query_scalar("SELECT count(*) FROM owner_equity_universe_policies")
        .fetch_one(&harness.app_pool)
        .await
        .expect("unscoped RLS read");
    assert_eq!(unscoped, 0);

    // Same-key concurrent adds serialize to one membership/job. The durable
    // replay survives another call, while a different body fails closed.
    let (same_one, same_two) = tokio::join!(
        repo.add(
            &owner_actor,
            "005930",
            "concurrent-same-key",
            &body_a,
            &mutation_pins
        ),
        repo.add(
            &owner_actor,
            "005930",
            "concurrent-same-key",
            &body_a,
            &mutation_pins
        )
    );
    let same_one = same_one.expect("first same-key add");
    let same_two = same_two.expect("second same-key add");
    assert_eq!(same_one.membership.id, same_two.membership.id);
    assert_eq!(same_one.job_id, same_two.job_id);
    assert_ne!(same_one.replayed, same_two.replayed);
    let mut owner_lock = harness.app_pool.begin().await.expect("owner lock tx");
    sqlx::query(
        "SELECT pg_catalog.pg_advisory_xact_lock(\
             pg_catalog.hashtextextended($1::text, 0))",
    )
    .bind(harness.owner.user_id.to_string())
    .execute(&mut *owner_lock)
    .await
    .expect("hold owner advisory lock");
    let replay_repo = repo.clone();
    let replay_actor = owner_actor.clone();
    let replay_body = body_a.clone();
    let replay_pins = mutation_pins.clone();
    let replay_task = tokio::spawn(async move {
        replay_repo
            .add(
                &replay_actor,
                "005930",
                "concurrent-same-key",
                &replay_body,
                &replay_pins,
            )
            .await
    });
    tokio::time::sleep(Duration::from_millis(25)).await;
    assert!(
        !replay_task.is_finished(),
        "durable replay must share the owner mutation lock"
    );
    owner_lock.rollback().await.expect("release owner lock");
    let durable_replay = replay_task
        .await
        .expect("durable replay task")
        .expect("durable replay");
    assert!(durable_replay.replayed);
    assert_eq!(durable_replay.job_id, same_one.job_id);
    assert!(matches!(
        repo.add(
            &owner_actor,
            "005930",
            "concurrent-same-key",
            &body_b,
            &mutation_pins
        )
        .await,
        Err(OwnerEquityRepoError::IdempotencyMismatch)
    ));

    // With one slot remaining, two different-key/instrument transactions
    // race under the locked policy row: exactly one commits.
    let (capacity_one, capacity_two) = tokio::join!(
        repo.add(
            &owner_actor,
            "000660",
            "capacity-key-one",
            &body_a,
            &mutation_pins
        ),
        repo.add(
            &owner_actor,
            "035420",
            "capacity-key-two",
            &body_a,
            &mutation_pins
        )
    );
    let capacity_result = match (capacity_one, capacity_two) {
        (Ok(result), Err(OwnerEquityRepoError::CapacityExceeded))
        | (Err(OwnerEquityRepoError::CapacityExceeded), Ok(result)) => result,
        unexpected => panic!("capacity serialization failed: {unexpected:?}"),
    };
    let duplicate = repo
        .add(
            &owner_actor,
            "005930",
            "duplicate-active-key",
            &body_a,
            &mutation_pins,
        )
        .await
        .expect("duplicate active receipt");
    assert!(duplicate.duplicate_active);
    assert_eq!(duplicate.membership.id, same_one.membership.id);
    assert_ne!(duplicate.job_id, same_one.job_id);
    assert_eq!(
        table_count(
            &worker_pool,
            "owner_equity_instrument_generations",
            harness.owner.user_id
        )
        .await,
        0,
        "API transactions never create a generation"
    );

    // Different actors cannot read or mutate the owner's row, and direct RLS
    // reads under Member/different-owner GUCs are empty.
    assert!(matches!(
        repo.get(&other_actor, same_one.membership.id).await,
        Err(OwnerEquityRepoError::NotFound)
    ));
    assert!(matches!(
        repo.retry(
            &other_actor,
            same_one.membership.id,
            "other-owner-retry",
            &body_a,
            &mutation_pins
        )
        .await,
        Err(OwnerEquityRepoError::NotFound)
    ));
    assert!(matches!(
        repo.disable(
            &other_actor,
            same_one.membership.id,
            "other-owner-disable",
            &body_a,
            &mutation_pins
        )
        .await,
        Err(OwnerEquityRepoError::NotFound)
    ));
    let member_pool = harness.member_pool().await;
    let different_owner_pool =
        actor_pool(&harness.app_url, &other_owner.user_id.to_string(), 2).await;
    for pool in [&member_pool, &different_owner_pool] {
        let count: i64 = sqlx::query_scalar("SELECT count(*) FROM owner_equity_memberships")
            .fetch_one(pool)
            .await
            .expect("RLS membership read");
        assert_eq!(count, 0);
    }

    // Two real worker publications commit exact 1-row then 2-row universes.
    // The duplicate receipt has a job but never reaches an adapter/generation.
    let first_claim = queue
        .claim_next_for("oev2-main-one", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim first add")
        .expect("first add queued");
    assert_eq!(first_claim.job.id, same_one.job_id);
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &first_claim, &adapter)
            .await
            .expect("publish first add"),
        OwnerEquityRunOutcome::Published
    );
    let first_snapshot = repo
        .latest_snapshot(&owner_actor)
        .await
        .expect("first snapshot read")
        .expect("first snapshot present");
    assert_eq!(first_snapshot.rows.len(), 1);
    assert_eq!(first_snapshot.rows[0].rank, 1);

    let second_claim = queue
        .claim_next_for("oev2-main-two", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim second add")
        .expect("second add queued");
    assert_eq!(second_claim.job.id, capacity_result.job_id);
    let admitted_candidate_loads_before = adapter.loaded_candidates.load(Ordering::Relaxed);
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &second_claim, &adapter)
            .await
            .expect("publish second add"),
        OwnerEquityRunOutcome::Published
    );
    assert_eq!(
        adapter.loaded_candidates.load(Ordering::Relaxed) - admitted_candidate_loads_before,
        1,
        "publishing names reuses the one admitted candidate already loaded for factors"
    );
    let latest = repo
        .latest_snapshot(&owner_actor)
        .await
        .expect("latest snapshot read")
        .expect("latest snapshot present");
    assert_eq!(latest.rows.len(), 2);
    assert_eq!(
        latest.rows.iter().map(|row| row.rank).collect::<Vec<_>>(),
        vec![1, 2]
    );
    let expected_universe = OwnerEquityUniverseHash::from_active_ready(
        latest.rows.iter().map(|row| &row.signal.instrument_id),
    )
    .expect("exact universe hash");
    assert_eq!(latest.snapshot.universe_sha256, expected_universe.as_str());
    assert_eq!(latest.snapshot.row_count, 2);
    assert_ne!(latest.snapshot.id, first_snapshot.snapshot.id);

    let source_rows: Vec<(String, Option<String>, i64, serde_json::Value)> = sqlx::query_as(
        "SELECT instrument_id, display_name, generation, signals_json
           FROM public.owner_equity_signal_snapshot_rows
          WHERE owner_user_id = $1 AND snapshot_id = $2
          ORDER BY rank",
    )
    .bind(harness.owner.user_id)
    .bind(latest.snapshot.id)
    .fetch_all(&worker_pool)
    .await
    .expect("persisted source metadata rows");
    assert_eq!(source_rows.len(), latest.rows.len());
    for ((instrument_id, display_name, generation, signals_json), api_row) in
        source_rows.iter().zip(&latest.rows)
    {
        assert_eq!(instrument_id, &api_row.instrument_id);
        assert_eq!(*generation, api_row.generation);
        assert_eq!(
            signals_json,
            &serde_json::to_value(&api_row.signal).expect("canonical signal row JSON"),
            "display metadata stays outside the factor JSON"
        );
        assert!(signals_json.get("display_name").is_none());
        let candidate = adapter
            .candidates
            .read()
            .await
            .get(instrument_id)
            .cloned()
            .expect("same admitted or prepared candidate used for factors");
        assert_eq!(display_name.as_deref(), candidate.display_name.as_deref());
    }
    assert_eq!(
        source_rows
            .iter()
            .find(|row| row.0.as_str() == "005930.KRX")
            .expect("preexisting admitted candidate row exists")
            .1
            .as_deref(),
        Some("Fixture 005930"),
        "the existing admitted candidate's name is retained"
    );
    assert_eq!(
        source_rows
            .iter()
            .find(|row| { row.0.as_str() == capacity_result.membership.instrument_id.as_str() })
            .expect("current prepared candidate row exists")
            .1
            .as_deref(),
        None,
        "a prepared candidate with no source name remains nullable"
    );

    let first_replay =
        persisted_signal_snapshot_replay(&worker_pool, &latest, harness.owner.user_id).await;
    assert_eq!(
        first_replay.factor_version.as_deref(),
        Some(factor_engine::owner_equity_v2::OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION)
    );
    let second_read = repo
        .latest_snapshot(&owner_actor)
        .await
        .expect("second persisted snapshot read")
        .expect("second persisted snapshot remains present");
    assert_eq!(second_read.snapshot.id, latest.snapshot.id);
    let second_replay =
        persisted_signal_snapshot_replay(&worker_pool, &second_read, harness.owner.user_id).await;
    let first_selection = select_owner_equity_daily(&first_replay, first_replay.as_of)
        .expect("selection from persisted V2 header and rows");
    let second_selection = select_owner_equity_daily(&second_replay, second_replay.as_of)
        .expect("repeat selection from persisted V2 header and rows");
    assert_eq!(first_selection, second_selection);
    assert_eq!(first_selection.evaluated_count, 2);
    assert_eq!(
        first_selection
            .rows
            .iter()
            .map(|row| row.rank)
            .collect::<Vec<_>>(),
        vec![1, 2]
    );
    let allocated_bps = first_selection
        .rows
        .iter()
        .map(|row| u32::from(row.target_weight_bps))
        .sum::<u32>();
    assert_eq!(
        allocated_bps + u32::from(first_selection.cash_weight_bps),
        10_000
    );
    assert_eq!(
        u32::from(first_selection.cash_weight_bps),
        10_000 - 2_000 * u32::try_from(first_selection.selected_count).expect("small count")
    );

    assert_eq!(
        table_count(
            &worker_pool,
            "owner_equity_instrument_generations",
            harness.owner.user_id
        )
        .await,
        2
    );
    assert_eq!(
        table_count(
            &worker_pool,
            "owner_equity_generation_admissions",
            harness.owner.user_id
        )
        .await,
        2
    );
    assert_eq!(
        table_count(
            &worker_pool,
            "owner_equity_signal_snapshots",
            harness.owner.user_id
        )
        .await,
        2,
        "the last valid snapshot remains while the next exact snapshot publishes"
    );
    let duplicate_status: JobStatus = sqlx::query_scalar("SELECT status FROM jobs WHERE id = $1")
        .bind(duplicate.job_id)
        .fetch_one(&worker_pool)
        .await
        .expect("duplicate receipt status");
    assert_eq!(duplicate_status, JobStatus::Succeeded);
    assert!(
        queue
            .claim_next_for("oev2-duplicate", OWNER_EQUITY_V2_JOB_TYPE)
            .await
            .expect("scan after duplicate receipt")
            .is_none(),
        "terminal duplicate receipt is never claimable",
    );
    assert_eq!(
        table_count(
            &worker_pool,
            "owner_equity_instrument_generations",
            harness.owner.user_id
        )
        .await,
        2,
        "duplicate add never creates a backfill generation"
    );

    // Insufficient history persists generation 1 without admission. Retry is
    // a new durable job/generation 2 and publishes the first admitted row.
    let retry_actor = retry_owner.actor();
    adapter.make_insufficient_once("123456.KRX").await;
    let retry_add = repo
        .add(
            &retry_actor,
            "123456",
            "insufficient-add",
            &body_a,
            &mutation_pins,
        )
        .await
        .expect("insufficient add");
    let insufficient_claim = queue
        .claim_next_for("oev2-insufficient", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim insufficient")
        .expect("insufficient job queued");
    assert_eq!(insufficient_claim.job.id, retry_add.job_id);
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &insufficient_claim, &adapter)
            .await
            .expect("persist insufficient"),
        OwnerEquityRunOutcome::InsufficientHistory
    );
    let retry_status = repo
        .get(&retry_actor, retry_add.membership.id)
        .await
        .expect("insufficient status")
        .1;
    assert_eq!(retry_status.state, "INSUFFICIENT_HISTORY");
    assert_eq!(retry_status.generation, 1);
    let retry_mutation = repo
        .retry(
            &retry_actor,
            retry_add.membership.id,
            "insufficient-retry",
            &body_a,
            &mutation_pins,
        )
        .await
        .expect("retry mutation");
    let retry_claim = queue
        .claim_next_for("oev2-retry", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim retry")
        .expect("retry queued");
    assert_eq!(retry_claim.job.id, retry_mutation.job_id);
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &retry_claim, &adapter)
            .await
            .expect("publish retry"),
        OwnerEquityRunOutcome::Published
    );
    assert_eq!(
        table_count(
            &worker_pool,
            "owner_equity_instrument_generations",
            retry_owner.user_id
        )
        .await,
        2
    );
    assert_eq!(
        table_count(
            &worker_pool,
            "owner_equity_generation_admissions",
            retry_owner.user_id
        )
        .await,
        1
    );
    let retry_latest = repo
        .latest_snapshot(&retry_actor)
        .await
        .expect("retry latest")
        .expect("retry snapshot");
    assert_eq!(retry_latest.rows[0].generation, 2);

    // A crashed claim is orphaned and requeued. The zombie claim is rejected
    // before adapter/publication work; the recovered claim publishes once.
    let crash_actor = crash_owner.actor();
    let crash_add = repo
        .add(&crash_actor, "222222", "crash-add", &body_a, &mutation_pins)
        .await
        .expect("crash add");
    let crash_queue = JobQueue::new(
        worker_pool.clone(),
        None,
        QueueConfig {
            lease: Duration::from_millis(25),
            backoff_base: Duration::from_millis(1),
        },
    );
    let stale_claim = crash_queue
        .claim_next_for("oev2-crashed", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim crash job")
        .expect("crash job queued");
    assert_eq!(stale_claim.job.id, crash_add.job_id);
    tokio::time::sleep(Duration::from_millis(60)).await;
    let swept = crash_queue.sweep().await.expect("sweep expired claim");
    assert_eq!(swept.attempts_orphaned, 1);
    assert_eq!(swept.jobs_requeued, 1);
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &crash_queue, &stale_claim, &adapter).await,
        Err(OwnerEquityWorkerError::StaleClaim)
    );
    let orphaned: AttemptOutcome =
        sqlx::query_scalar("SELECT outcome FROM job_attempts WHERE id = $1")
            .bind(stale_claim.attempt.id)
            .fetch_one(&worker_pool)
            .await
            .expect("orphaned attempt");
    assert_eq!(orphaned, AttemptOutcome::Orphaned);
    assert_eq!(
        table_count(
            &worker_pool,
            "owner_equity_generation_admissions",
            crash_owner.user_id
        )
        .await,
        0
    );
    tokio::time::sleep(Duration::from_millis(5)).await;
    // The 25ms queue above forces the crashed attempt to expire. Recovery uses
    // the ordinary lease so real database checkpoints do not race that fixture.
    let recovered = queue
        .claim_next_for("oev2-recovered", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim recovered")
        .expect("recovered job available");
    assert_eq!(recovered.job.id, crash_add.job_id);
    assert_ne!(recovered.attempt.id, stale_claim.attempt.id);
    assert_eq!(
        recovered.attempt.attempt_no,
        stale_claim.attempt.attempt_no + 1
    );
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &stale_claim, &adapter).await,
        Err(OwnerEquityWorkerError::StaleClaim)
    );
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &recovered, &adapter)
            .await
            .expect("publish recovered"),
        OwnerEquityRunOutcome::Published
    );
    assert_eq!(
        table_count(
            &worker_pool,
            "owner_equity_generation_admissions",
            crash_owner.user_id
        )
        .await,
        1
    );

    // Pause an add after MATERIALIZING, disable it through the owner API repo,
    // then release the stale worker. The publication lock sees DISABLED and
    // no generation/admission/snapshot can escape.
    let disabled_actor = disabled_owner.actor();
    let disable_add = repo
        .add(
            &disabled_actor,
            "333333",
            "disable-race-add",
            &body_a,
            &mutation_pins,
        )
        .await
        .expect("disable race add");
    let disable_claim = queue
        .claim_next_for("oev2-disable-race", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim disable race")
        .expect("disable race queued");
    assert_eq!(disable_claim.job.id, disable_add.job_id);
    let materializing = Arc::new(Notify::new());
    let release = Arc::new(Notify::new());
    let gated_adapter = PublicationGateAdapter {
        inner: adapter.clone(),
        materializing: materializing.clone(),
        release: release.clone(),
    };
    let task_pool = worker_pool.clone();
    let task_queue = queue.clone();
    let task_claim = disable_claim.clone();
    let worker = tokio::spawn(async move {
        process_owner_equity_claim(&task_pool, &task_queue, &task_claim, &gated_adapter).await
    });
    materializing.notified().await;
    let disable_mutation = repo
        .disable(
            &disabled_actor,
            disable_add.membership.id,
            "disable-race-mutation",
            &body_a,
            &mutation_pins,
        )
        .await
        .expect("disable while materializing");
    assert_eq!(disable_mutation.membership.state, "DISABLED");
    release.notify_one();
    assert_eq!(
        worker
            .await
            .expect("disable worker joins")
            .expect("disable outcome"),
        OwnerEquityRunOutcome::Disabled
    );
    for table in [
        "owner_equity_instrument_generations",
        "owner_equity_generation_admissions",
        "owner_equity_signal_snapshots",
        "owner_equity_signal_snapshot_rows",
    ] {
        assert_eq!(
            table_count(&worker_pool, table, disabled_owner.user_id).await,
            0
        );
    }
    let disable_snapshot_claim = queue
        .claim_next_for("oev2-disable-snapshot", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim disable snapshot")
        .expect("disable snapshot queued");
    assert_eq!(disable_snapshot_claim.job.id, disable_mutation.job_id);
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &disable_snapshot_claim, &adapter)
            .await
            .expect("publish empty disabled universe"),
        OwnerEquityRunOutcome::Published
    );
    let disabled_latest = repo
        .latest_snapshot(&disabled_actor)
        .await
        .expect("disabled latest")
        .expect("empty snapshot is published");
    assert_eq!(disabled_latest.snapshot.row_count, 0);
    assert!(disabled_latest.rows.is_empty());

    // A test-only trigger aborts the last snapshot-row insert. Generation,
    // admission, READY, snapshot, rows, published pointer, and SUCCEEDED job
    // must roll back together; the worker then records a separate FAILED
    // settlement without claiming that publication committed.
    harness
        .seed_shared(
            "CREATE FUNCTION public.wp4_reject_owner_equity_snapshot_row() \
             RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN \
             RAISE EXCEPTION 'wp4 injected rollback' USING ERRCODE = '23514'; END; $$",
        )
        .await;
    harness
        .seed_shared(
            "CREATE TRIGGER wp4_reject_owner_equity_snapshot_row \
             BEFORE INSERT ON public.owner_equity_signal_snapshot_rows \
             FOR EACH ROW EXECUTE FUNCTION public.wp4_reject_owner_equity_snapshot_row()",
        )
        .await;
    let atomic_actor = atomic_owner.actor();
    let atomic_add = repo
        .add(
            &atomic_actor,
            "444444",
            "atomic-rollback-add",
            &body_a,
            &mutation_pins,
        )
        .await
        .expect("atomic rollback add");
    let atomic_claim = queue
        .claim_next_for("oev2-atomic-rollback", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim atomic rollback")
        .expect("atomic rollback queued");
    assert_eq!(atomic_claim.job.id, atomic_add.job_id);
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &atomic_claim, &adapter)
            .await
            .expect("atomic rollback settles"),
        OwnerEquityRunOutcome::Failed
    );
    harness
        .seed_shared(
            "DROP TRIGGER wp4_reject_owner_equity_snapshot_row \
             ON public.owner_equity_signal_snapshot_rows",
        )
        .await;
    harness
        .seed_shared("DROP FUNCTION public.wp4_reject_owner_equity_snapshot_row()")
        .await;
    for table in [
        "owner_equity_instrument_generations",
        "owner_equity_generation_admissions",
        "owner_equity_signal_snapshots",
        "owner_equity_signal_snapshot_rows",
    ] {
        assert_eq!(
            table_count(&worker_pool, table, atomic_owner.user_id).await,
            0
        );
    }
    let atomic_status = repo
        .get(&atomic_actor, atomic_add.membership.id)
        .await
        .expect("atomic failure status")
        .1;
    assert_eq!(atomic_status.state, "FAILED");
    let atomic_job: JobStatus = sqlx::query_scalar("SELECT status FROM jobs WHERE id = $1")
        .bind(atomic_add.job_id)
        .fetch_one(&worker_pool)
        .await
        .expect("atomic job status");
    assert_eq!(atomic_job, JobStatus::Failed);
    assert!(
        repo.latest_snapshot(&atomic_actor)
            .await
            .expect("atomic latest read")
            .is_none()
    );

    // An old worker writer may omit the nullable metadata columns. The
    // published row remains readable through the unchanged V2 API and cannot
    // enter D-08 selection without a recorded factor version.
    let legacy_snapshot_id = Uuid::new_v4();
    let mut legacy_tx = worker_pool.begin().await.expect("legacy writer tx");
    let legacy_header = sqlx::query(
        "INSERT INTO public.owner_equity_signal_snapshots
         (id, owner_user_id, as_of_session, universe_sha256, row_count,
          signal_code_commit)
         SELECT $1, owner_user_id, as_of_session, universe_sha256, row_count,
                signal_code_commit
           FROM public.owner_equity_signal_snapshots
          WHERE id = $2 AND owner_user_id = $3 AND published_at IS NOT NULL",
    )
    .bind(legacy_snapshot_id)
    .bind(latest.snapshot.id)
    .bind(harness.owner.user_id)
    .execute(&mut *legacy_tx)
    .await
    .expect("legacy header insert omits new nullable column");
    assert_eq!(legacy_header.rows_affected(), 1);
    let legacy_rows = sqlx::query(
        "INSERT INTO public.owner_equity_signal_snapshot_rows
         (snapshot_id, owner_user_id, instrument_id, membership_id,
          generation_id, generation, rank, signals_json)
         SELECT $1, owner_user_id, instrument_id, membership_id,
                generation_id, generation, rank, signals_json
           FROM public.owner_equity_signal_snapshot_rows
          WHERE owner_user_id = $2 AND snapshot_id = $3",
    )
    .bind(legacy_snapshot_id)
    .bind(harness.owner.user_id)
    .bind(latest.snapshot.id)
    .execute(&mut *legacy_tx)
    .await
    .expect("legacy row insert omits new nullable column");
    assert_eq!(legacy_rows.rows_affected(), 2);
    let legacy_published = sqlx::query(
        "UPDATE public.owner_equity_signal_snapshots
            SET published_at = pg_catalog.now()
          WHERE id = $1 AND owner_user_id = $2 AND published_at IS NULL",
    )
    .bind(legacy_snapshot_id)
    .bind(harness.owner.user_id)
    .execute(&mut *legacy_tx)
    .await
    .expect("legacy header publishes with NULL factor version");
    assert_eq!(legacy_published.rows_affected(), 1);
    legacy_tx
        .commit()
        .await
        .expect("legacy publication commits");

    let legacy_factor_version: Option<String> = sqlx::query_scalar(
        "SELECT factor_version FROM public.owner_equity_signal_snapshots WHERE id = $1",
    )
    .bind(legacy_snapshot_id)
    .fetch_one(&worker_pool)
    .await
    .expect("legacy factor version readback");
    assert_eq!(legacy_factor_version, None);
    let legacy_named_rows: i64 = sqlx::query_scalar(
        "SELECT count(*)
           FROM public.owner_equity_signal_snapshot_rows
          WHERE snapshot_id = $1 AND display_name IS NOT NULL",
    )
    .bind(legacy_snapshot_id)
    .fetch_one(&worker_pool)
    .await
    .expect("legacy display name readback");
    assert_eq!(legacy_named_rows, 0);
    let legacy_read = repo
        .latest_snapshot(&owner_actor)
        .await
        .expect("old API reader accepts NULL source metadata")
        .expect("legacy published snapshot remains visible");
    assert_eq!(legacy_read.snapshot.id, legacy_snapshot_id);
    assert_eq!(
        legacy_read
            .rows
            .iter()
            .map(|row| row.signal.clone())
            .collect::<Vec<_>>(),
        latest
            .rows
            .iter()
            .map(|row| row.signal.clone())
            .collect::<Vec<_>>(),
        "the old reader still returns the same canonical factor rows"
    );
    let legacy_replay =
        persisted_signal_snapshot_replay(&worker_pool, &legacy_read, harness.owner.user_id).await;
    assert!(matches!(
        select_owner_equity_daily(&legacy_replay, legacy_replay.as_of),
        Err(OwnerEquityDailySelectionError::MissingFactorVersion)
    ));

    let mut header_guard_tx = harness
        .owner_pool
        .begin()
        .await
        .expect("factor-version guard tx");
    sqlx::query_scalar::<_, String>("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
        .bind(harness.owner.user_id.to_string())
        .fetch_one(&mut *header_guard_tx)
        .await
        .expect("factor-version guard actor");
    let error = sqlx::query(
        "UPDATE public.owner_equity_signal_snapshots
            SET factor_version = 'changed'
          WHERE id = $1 AND owner_user_id = $2",
    )
    .bind(latest.snapshot.id)
    .bind(harness.owner.user_id)
    .execute(&mut *header_guard_tx)
    .await
    .expect_err("published factor version is immutable");
    assert_eq!(
        error
            .as_database_error()
            .and_then(|database| database.code())
            .as_deref(),
        Some("42501")
    );
    header_guard_tx
        .rollback()
        .await
        .expect("factor-version guard rollback");

    let mut row_guard_tx = harness
        .owner_pool
        .begin()
        .await
        .expect("display-name guard tx");
    sqlx::query_scalar::<_, String>("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
        .bind(harness.owner.user_id.to_string())
        .fetch_one(&mut *row_guard_tx)
        .await
        .expect("display-name guard actor");
    let error = sqlx::query(
        "UPDATE public.owner_equity_signal_snapshot_rows
            SET display_name = 'changed'
          WHERE snapshot_id = $1 AND owner_user_id = $2 AND instrument_id = '005930.KRX'",
    )
    .bind(latest.snapshot.id)
    .bind(harness.owner.user_id)
    .execute(&mut *row_guard_tx)
    .await
    .expect_err("published display name is immutable");
    assert_eq!(
        error
            .as_database_error()
            .and_then(|database| database.code())
            .as_deref(),
        Some("42501")
    );
    row_guard_tx
        .rollback()
        .await
        .expect("display-name guard rollback");

    member_pool.close().await;
    different_owner_pool.close().await;
    worker_pool.close().await;
    harness.teardown().await;
}

#[tokio::test]
async fn owner_equity_daily_selection_replays_six_persisted_v2_rows() {
    let Some(harness) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    let owner = seed_owner(&harness, "selection-owner", 6).await;
    let actor = owner.actor();
    let repo = OwnerEquityV2Repo::new(harness.app_pool.clone());
    let worker_pool = harness.worker_pool().await;
    let queue = JobQueue::new(
        worker_pool.clone(),
        None,
        QueueConfig {
            lease: Duration::from_secs(30),
            backoff_base: Duration::from_millis(1),
        },
    );
    let adapter = FakeAdapter::default();
    let body = "a".repeat(64);
    let mutation_pins = pins();
    let symbols = ["110001", "110002", "110003", "110004", "110005", "110006"];
    let loaded_before = adapter.loaded_candidates.load(Ordering::Relaxed);

    for (index, symbol) in symbols.iter().enumerate() {
        let idempotency_key = format!("selection-fixture-add-{index}");
        let add = repo
            .add(&actor, symbol, &idempotency_key, &body, &mutation_pins)
            .await
            .expect("selection fixture member is added");
        let worker_id = format!("selection-fixture-worker-{index}");
        let claim = queue
            .claim_next_for(&worker_id, OWNER_EQUITY_V2_JOB_TYPE)
            .await
            .expect("selection fixture job is claimed")
            .expect("selection fixture job exists");
        assert_eq!(claim.job.id, add.job_id);
        assert_eq!(
            process_owner_equity_claim(&worker_pool, &queue, &claim, &adapter)
                .await
                .expect("selection fixture publication"),
            OwnerEquityRunOutcome::Published
        );
    }
    assert_eq!(
        adapter.loaded_candidates.load(Ordering::Relaxed) - loaded_before,
        15,
        "metadata persistence reuses the already-loaded candidate for every existing member"
    );

    let first_read = repo
        .latest_snapshot(&actor)
        .await
        .expect("first persisted snapshot read")
        .expect("six-row persisted snapshot exists");
    assert_eq!(first_read.snapshot.row_count, 6);
    let first_replay =
        persisted_signal_snapshot_replay(&worker_pool, &first_read, owner.user_id).await;
    assert_eq!(
        first_replay.factor_version.as_deref(),
        Some(factor_engine::owner_equity_v2::OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION)
    );
    assert_eq!(first_replay.as_of, mutation_pins.requested_through);
    let first_selection = select_owner_equity_daily(&first_replay, mutation_pins.requested_through)
        .expect("selection from persisted production writer output");

    let second_read = repo
        .latest_snapshot(&actor)
        .await
        .expect("second persisted snapshot read")
        .expect("six-row persisted snapshot remains present");
    assert_eq!(second_read.snapshot.id, first_read.snapshot.id);
    let second_replay =
        persisted_signal_snapshot_replay(&worker_pool, &second_read, owner.user_id).await;
    let second_selection =
        select_owner_equity_daily(&second_replay, mutation_pins.requested_through)
            .expect("repeat selection from persisted production writer output");
    assert_eq!(first_selection, second_selection);
    assert_eq!(first_selection.evaluated_count, 6);
    assert_eq!(first_selection.selected_count, 3);
    assert_eq!(first_selection.cash_weight_bps, 4_000);

    let actual = first_selection
        .rows
        .iter()
        .map(|row| {
            (
                row.instrument_id.to_string(),
                row.rank,
                row.condition,
                row.reason,
                row.recommendation_order,
                row.target_weight_bps,
            )
        })
        .collect::<Vec<_>>();
    assert_eq!(
        actual,
        vec![
            (
                "110001.KRX".to_owned(),
                1,
                ResearchCondition::Neutral,
                OwnerEquityDailySelectionReason::ConditionNotBullish,
                None,
                0,
            ),
            (
                "110002.KRX".to_owned(),
                2,
                ResearchCondition::Bullish,
                OwnerEquityDailySelectionReason::Selected,
                Some(1),
                2_000,
            ),
            (
                "110003.KRX".to_owned(),
                3,
                ResearchCondition::Bullish,
                OwnerEquityDailySelectionReason::Selected,
                Some(2),
                2_000,
            ),
            (
                "110004.KRX".to_owned(),
                4,
                ResearchCondition::Bearish,
                OwnerEquityDailySelectionReason::ConditionNotBullish,
                None,
                0,
            ),
            (
                "110005.KRX".to_owned(),
                5,
                ResearchCondition::Neutral,
                OwnerEquityDailySelectionReason::ConditionNotBullish,
                None,
                0,
            ),
            (
                "110006.KRX".to_owned(),
                6,
                ResearchCondition::Bullish,
                OwnerEquityDailySelectionReason::Selected,
                Some(3),
                2_000,
            ),
        ]
    );

    let names: Vec<(String, Option<String>)> = sqlx::query_as(
        "SELECT instrument_id, display_name
           FROM public.owner_equity_signal_snapshot_rows
          WHERE owner_user_id = $1 AND snapshot_id = $2
          ORDER BY rank",
    )
    .bind(owner.user_id)
    .bind(first_read.snapshot.id)
    .fetch_all(&worker_pool)
    .await
    .expect("six source display names are persisted");
    assert_eq!(
        names,
        vec![
            ("110001.KRX".to_owned(), Some("Fixture A".to_owned())),
            ("110002.KRX".to_owned(), Some("Fixture B".to_owned())),
            ("110003.KRX".to_owned(), Some("Fixture C".to_owned())),
            ("110004.KRX".to_owned(), Some("Fixture D".to_owned())),
            ("110005.KRX".to_owned(), Some("Fixture E".to_owned())),
            ("110006.KRX".to_owned(), Some("Fixture F".to_owned())),
        ]
    );

    worker_pool.close().await;
    harness.teardown().await;
}

#[tokio::test]
async fn owner_equity_schedule_rechecks_late_calendar_after_older_job_settles() {
    let Some(harness) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    provision_policy(&harness, &harness.owner, 2).await;

    let repo = OwnerEquityV2Repo::new(harness.app_pool.clone());
    let worker_pool = harness.worker_pool().await;
    let queue = JobQueue::new(
        worker_pool.clone(),
        None,
        QueueConfig {
            lease: Duration::from_secs(30),
            backoff_base: Duration::from_millis(1),
        },
    );
    let adapter = FakeAdapter::default();
    let actor = harness.owner.actor();
    let body = "a".repeat(64);
    let seoul = FixedOffset::east_opt(9 * 60 * 60).expect("KST offset");
    let database_now: DateTime<Utc> = sqlx::query_scalar("SELECT pg_catalog.clock_timestamp()")
        .fetch_one(&worker_pool)
        .await
        .expect("database clock");
    let date_window = schedule_fixture_date_window(
        eligible_schedule_date(database_now.with_timezone(&seoul))
            .expect("prior eligible date exists"),
    );
    let ScheduleFixtureDateWindow {
        eligible,
        prior_close,
        settled_prior,
        initial_session,
        ..
    } = date_window;
    let at_close = |date: NaiveDate| {
        seoul
            .from_local_datetime(&date.and_hms_opt(16, 30, 0).expect("close time"))
            .single()
            .expect("fixed-offset date")
    };

    seed_wp5_schedule_entitlement(&harness, date_window).await;

    let mut mutation_pins = pins();
    mutation_pins.entitlement_reference = WP5_SCHEDULE_ENTITLEMENT_REFERENCE.to_owned();
    mutation_pins.entitlement_sha256 = format!("sha256:{}", "d".repeat(64));
    mutation_pins.requested_through =
        TradingDate::parse(&initial_session.to_string()).expect("initial session pin");
    let add = repo
        .add(
            &actor,
            "005930",
            "wp5-schedule-cadence-add",
            &body,
            &mutation_pins,
        )
        .await
        .expect("seed ready membership");
    let initial_claim = queue
        .claim_next_for("wp5-initial", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim initial membership")
        .expect("initial membership queued");
    assert_eq!(initial_claim.job.id, add.job_id);
    let initial_payload: OwnerEquityJobPayload =
        serde_json::from_value(initial_claim.job.payload_json.clone())
            .expect("initial membership payload");
    assert_eq!(
        initial_payload.entitlement_reference,
        WP5_SCHEDULE_ENTITLEMENT_REFERENCE
    );
    assert_eq!(
        initial_payload.entitlement_sha256,
        format!("sha256:{}", "d".repeat(64))
    );
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &initial_claim, &adapter)
            .await
            .expect("publish initial generation"),
        OwnerEquityRunOutcome::Published
    );

    let schedule_pins = OwnerEquitySchedulePins::new(
        CODE_COMMIT.to_owned(),
        WP5_SCHEDULE_ENTITLEMENT_REFERENCE.to_owned(),
        format!("sha256:{}", "d".repeat(64)),
    )
    .expect("valid scheduler pins");
    seed_schedule_calendar(&harness, settled_prior, "TRADING").await;
    assert_eq!(
        run_owner_equity_schedule_cycle(&worker_pool, &schedule_pins, at_close(eligible)).await,
        Err(OwnerEquityScheduleError::NoConfirmedClose),
        "single trading session cannot resolve a T-1 settled session"
    );
    seed_schedule_calendar(&harness, prior_close, "TRADING").await;

    let bad_rights_pins = OwnerEquitySchedulePins::new(
        CODE_COMMIT.to_owned(),
        "krx-unregistered-fixture".to_owned(),
        format!("sha256:{}", "d".repeat(64)),
    )
    .expect("syntactically valid but unregistered rights pin");
    assert!(matches!(
        run_owner_equity_schedule_cycle(&worker_pool, &bad_rights_pins, at_close(eligible)).await,
        Err(OwnerEquityScheduleError::Database)
    ));

    let first = run_owner_equity_schedule_cycle(&worker_pool, &schedule_pins, at_close(eligible))
        .await
        .expect("schedule prior settled T-1 close");
    assert_eq!(first.as_of, settled_prior);
    assert_eq!(first.scheduled, 1);

    // The current eligible date becomes available later during this same
    // civil key, advancing the settled T-1 target to prior_close (not eligible).
    // The older incremental remains active and blocks duplication.
    seed_schedule_calendar(&harness, eligible, "TRADING").await;
    let blocked = run_owner_equity_schedule_cycle(&worker_pool, &schedule_pins, at_close(eligible))
        .await
        .expect("recheck after late calendar publication");
    assert_eq!(blocked.as_of, prior_close);
    assert_eq!(blocked.scheduled, 0);
    let active_incrementals: i64 = sqlx::query_scalar(
        "SELECT count(*) FROM public.jobs \
          WHERE owner_user_id = $1 AND job_type = $2 \
            AND payload_json ->> 'action' = 'INCREMENTAL' \
            AND status IN ('QUEUED', 'RUNNING')",
    )
    .bind(harness.owner.user_id)
    .bind(OWNER_EQUITY_V2_JOB_TYPE)
    .fetch_one(&worker_pool)
    .await
    .expect("active incremental count");
    assert_eq!(active_incrementals, 1);

    let older_claim = queue
        .claim_next_for("wp5-older-incremental", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim older incremental")
        .expect("older incremental remains queued");
    let older_payload: OwnerEquityJobPayload =
        serde_json::from_value(older_claim.job.payload_json.clone())
            .expect("older incremental payload");
    assert_eq!(older_payload.action, OwnerEquityJobAction::Incremental);
    assert_eq!(
        older_payload.requested_through.to_string(),
        settled_prior.to_string()
    );
    assert_eq!(older_payload.code_commit, CODE_COMMIT);
    assert_eq!(
        older_payload.entitlement_reference,
        WP5_SCHEDULE_ENTITLEMENT_REFERENCE
    );
    assert_eq!(
        older_payload.entitlement_sha256,
        format!("sha256:{}", "d".repeat(64))
    );
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &older_claim, &adapter)
            .await
            .expect("settle older incremental"),
        OwnerEquityRunOutcome::Published
    );

    let (first_poll, concurrent_poll) = tokio::join!(
        run_owner_equity_schedule_cycle(&worker_pool, &schedule_pins, at_close(eligible)),
        run_owner_equity_schedule_cycle(&worker_pool, &schedule_pins, at_close(eligible)),
    );
    let first_poll = first_poll.expect("schedule after older job settles");
    let concurrent_poll = concurrent_poll.expect("concurrent same-key schedule");
    assert_eq!(first_poll.as_of, prior_close);
    assert_eq!(concurrent_poll.as_of, prior_close);
    let mut inserted = [first_poll.scheduled, concurrent_poll.scheduled];
    inserted.sort();
    assert_eq!(inserted, [0, 1]);
    let duplicate_poll =
        run_owner_equity_schedule_cycle(&worker_pool, &schedule_pins, at_close(eligible))
            .await
            .expect("repeat same-key active poll");
    assert_eq!(duplicate_poll.scheduled, 0);

    let current_claim = queue
        .claim_next_for("wp5-current-incremental", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim current incremental")
        .expect("current incremental queued");
    let current_payload: OwnerEquityJobPayload =
        serde_json::from_value(current_claim.job.payload_json.clone())
            .expect("current incremental payload");
    assert_eq!(current_payload.action, OwnerEquityJobAction::Incremental);
    assert_eq!(
        current_payload.requested_through.to_string(),
        prior_close.to_string()
    );
    assert_eq!(current_payload.code_commit, CODE_COMMIT);
    assert_eq!(
        current_payload.entitlement_reference,
        WP5_SCHEDULE_ENTITLEMENT_REFERENCE
    );
    assert_eq!(
        current_payload.entitlement_sha256,
        format!("sha256:{}", "d".repeat(64))
    );
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &current_claim, &adapter)
            .await
            .expect("publish current generation"),
        OwnerEquityRunOutcome::Published
    );

    let complete =
        run_owner_equity_schedule_cycle(&worker_pool, &schedule_pins, at_close(eligible))
            .await
            .expect("current generation has no missing coverage");
    assert_eq!(complete.as_of, prior_close);
    assert_eq!(complete.scheduled, 0);
    let admitted_current_coverage: NaiveDate = sqlx::query_scalar(
        "SELECT generation.last_session \
           FROM public.owner_equity_instrument_generations AS generation \
           JOIN public.owner_equity_generation_admissions AS admission \
             ON admission.generation_id = generation.id \
            AND admission.owner_user_id = generation.owner_user_id \
            AND admission.membership_id = generation.membership_id \
            AND admission.instrument_id = generation.instrument_id \
            AND admission.generation = generation.generation \
          WHERE generation.owner_user_id = $1 AND generation.membership_id = $2 \
          ORDER BY generation.generation DESC LIMIT 1",
    )
    .bind(harness.owner.user_id)
    .bind(add.membership.id)
    .fetch_one(&worker_pool)
    .await
    .expect("latest fully admitted coverage");
    assert_eq!(admitted_current_coverage, prior_close);

    // Simulate an incomplete immutable lineage row: the highest stored
    // generation has no admission. The real scheduler must continue to use
    // the latest generation joined on all admission identity columns.
    let unadmitted_generation_id = Uuid::new_v4();
    harness
        .seed_migration_owner(
            &harness.owner,
            &format!(
                "INSERT INTO public.owner_equity_instrument_generations \
                 (id, membership_id, owner_user_id, instrument_id, generation, \
                  target_observed_sessions, minimum_observed_sessions, observed_sessions, \
                  first_session, last_session) \
                 VALUES ('{unadmitted_generation_id}', '{}', '{}', '005930.KRX', 4, \
                         {TARGET_SESSIONS}, {MINIMUM_SESSIONS}, 121, \
                         DATE '{initial_session}', DATE '{settled_prior}')",
                add.membership.id, harness.owner.user_id
            ),
        )
        .await;
    let unadmitted_rows: i64 = sqlx::query_scalar(
        "SELECT count(*) FROM public.owner_equity_instrument_generations AS generation \
           LEFT JOIN public.owner_equity_generation_admissions AS admission \
             ON admission.generation_id = generation.id \
            AND admission.owner_user_id = generation.owner_user_id \
            AND admission.membership_id = generation.membership_id \
            AND admission.instrument_id = generation.instrument_id \
            AND admission.generation = generation.generation \
          WHERE generation.id = $1 AND admission.generation_id IS NULL",
    )
    .bind(unadmitted_generation_id)
    .fetch_one(&worker_pool)
    .await
    .expect("unadmitted lineage count");
    assert_eq!(unadmitted_rows, 1);
    let (_, displayed) = repo
        .get(&actor, add.membership.id)
        .await
        .expect("READY coverage");
    assert_eq!(displayed.generation, 3);
    assert_eq!(displayed.last_session, Some(prior_close));
    let no_lineage =
        run_owner_equity_schedule_cycle(&worker_pool, &schedule_pins, at_close(eligible))
            .await
            .expect("scheduler ignores the unadmitted generation");
    assert_eq!(no_lineage.as_of, prior_close);
    assert_eq!(no_lineage.scheduled, 0);

    let closed_day = eligible.succ_opt().expect("closed fixture date");
    seed_schedule_calendar(&harness, closed_day, "CLOSED").await;
    let closed =
        run_owner_equity_schedule_cycle(&worker_pool, &schedule_pins, at_close(closed_day))
            .await
            .expect("closed day recheck");
    assert_eq!(closed.as_of, prior_close);
    assert_eq!(closed.scheduled, 0);

    let total_incrementals: i64 = sqlx::query_scalar(
        "SELECT count(*) FROM public.jobs \
          WHERE owner_user_id = $1 AND job_type = $2 \
            AND payload_json ->> 'action' = 'INCREMENTAL'",
    )
    .bind(harness.owner.user_id)
    .bind(OWNER_EQUITY_V2_JOB_TYPE)
    .fetch_one(&worker_pool)
    .await
    .expect("incremental job count");
    assert_eq!(total_incrementals, 2);
    for session_date in [settled_prior, prior_close] {
        let jobs_for_date: i64 = sqlx::query_scalar(
            "SELECT count(*) FROM public.jobs \
              WHERE owner_user_id = $1 AND job_type = $2 \
                AND payload_json ->> 'action' = 'INCREMENTAL' \
                AND payload_json ->> 'requested_through' = $3",
        )
        .bind(harness.owner.user_id)
        .bind(OWNER_EQUITY_V2_JOB_TYPE)
        .bind(session_date.to_string())
        .fetch_one(&worker_pool)
        .await
        .expect("one job per settled T-1 close");
        assert_eq!(jobs_for_date, 1);
    }

    worker_pool.close().await;
    harness.teardown().await;
}

// Synthetic jobs only, in the harness-owned disposable database. Production
// refresh state is read-only and never changes a membership or retries a job.
async fn seed_refresh_job(
    harness: &Harness,
    owner: &UserCtx,
    payload: &serde_json::Value,
    status: &str,
    job_type: &str,
) -> Uuid {
    assert!(matches!(status, "QUEUED" | "FAILED"));
    assert!(matches!(job_type, "owner_equity_v2" | "backtest"));
    let id = Uuid::new_v4();
    let payload = payload.to_string().replace('\'', "''");
    let terminal = if status == "FAILED" {
        "now(), 'UNRELATED_FAILURE'"
    } else {
        "NULL, NULL"
    };
    harness.seed_migration_owner(owner, &format!(
        "INSERT INTO public.jobs(id, owner_user_id, job_type, payload_json, status, finished_at, error_code, created_at)
         VALUES ('{id}', '{}', '{job_type}', '{payload}'::jsonb, '{status}', {terminal}, clock_timestamp())",
        owner.user_id
    )).await;
    id
}

async fn seed_refresh_failure_with_message(
    harness: &Harness,
    owner: &UserCtx,
    payload: &serde_json::Value,
    error_code: &str,
    error_message: &str,
) -> Uuid {
    assert!(
        error_code
            .bytes()
            .all(|byte| { byte.is_ascii_uppercase() || byte.is_ascii_digit() || byte == b'_' })
    );
    let id = Uuid::new_v4();
    let payload = payload.to_string().replace('\'', "''");
    let error_message = error_message.replace('\'', "''");
    harness
        .seed_migration_owner(
            owner,
            &format!(
                "INSERT INTO public.jobs(id, owner_user_id, job_type, payload_json, status, finished_at, error_code, error_message, created_at)
                 VALUES ('{id}', '{}', '{OWNER_EQUITY_V2_JOB_TYPE}', '{payload}'::jsonb, 'FAILED', clock_timestamp(), '{error_code}', '{error_message}', clock_timestamp())",
                owner.user_id
            ),
        )
        .await;
    id
}

async fn owner_get_with_prefer(
    harness: &Harness,
    path: &str,
    actor: &UserCtx,
    prefer: &str,
) -> axum::response::Response {
    let request = Request::builder()
        .method("GET")
        .uri(path)
        .header(
            "cookie",
            format!("{}={}", auth::sessions::cookie::NAME, actor.cookie_value),
        )
        .header("x-request-id", "test-rid-1")
        .header("prefer", prefer)
        .body(Body::empty())
        .expect("GET request builds");
    harness
        .app
        .clone()
        .oneshot(request)
        .await
        .expect("router handles request")
}

#[tokio::test]
async fn missing_incremental_target_preserves_admitted_generation_and_signal() {
    let Some(harness) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    provision_policy(&harness, &harness.owner, 2).await;
    let repo = OwnerEquityV2Repo::new(harness.app_pool.clone());
    let worker_pool = harness.worker_pool().await;
    let queue = JobQueue::new(worker_pool.clone(), None, QueueConfig::default());
    let adapter = FakeAdapter::default();
    let actor = harness.owner.actor();
    let add = repo
        .add(
            &actor,
            "005930",
            "missing-target-preserves-admission",
            &"a".repeat(64),
            &pins(),
        )
        .await
        .expect("add fixture membership");
    let initial = queue
        .claim_next_for("missing-target-initial", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim initial")
        .expect("initial job");
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &initial, &adapter)
            .await
            .expect("publish initial"),
        OwnerEquityRunOutcome::Published
    );
    let (_, prior_membership) = repo
        .get(&actor, add.membership.id)
        .await
        .expect("prior membership");
    let prior_snapshot = repo
        .latest_snapshot(&actor)
        .await
        .expect("prior snapshot read")
        .expect("prior snapshot present");
    let prior_signal = prior_snapshot
        .rows
        .iter()
        .find(|row| row.instrument_id == "005930.KRX")
        .expect("prior admitted signal")
        .signal
        .clone();

    let mut payload = initial.job.payload_json.clone();
    payload["action"] = serde_json::json!("INCREMENTAL");
    payload["expected_generation"] = serde_json::json!(2);
    payload["requested_through"] = serde_json::json!("2026-09-01");
    seed_refresh_job(
        &harness,
        &harness.owner,
        &payload,
        "QUEUED",
        OWNER_EQUITY_V2_JOB_TYPE,
    )
    .await;
    *adapter.fail_incremental_missing_once.lock().await = true;
    let failed = queue
        .claim_next_for("missing-target-failed", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim failed refresh")
        .expect("incremental job");
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &failed, &adapter)
            .await
            .expect("settle missing target failure"),
        OwnerEquityRunOutcome::Failed
    );
    let settled: (String, Option<String>) =
        sqlx::query_as("SELECT status::text, error_code FROM public.jobs WHERE id = $1")
            .bind(failed.job.id)
            .fetch_one(&worker_pool)
            .await
            .expect("missing target job row is settled");
    assert_eq!(settled.0, "FAILED");
    assert_eq!(settled.1.as_deref(), Some("EVIDENCE_MISSING"));

    let (_, current_membership) = repo
        .get(&actor, add.membership.id)
        .await
        .expect("failed refresh keeps membership");
    assert_eq!(current_membership.state, "READY");
    assert_eq!(current_membership.generation, prior_membership.generation);
    assert_eq!(
        current_membership.last_session,
        prior_membership.last_session
    );
    assert_eq!(
        current_membership.refresh_failure_code.as_deref(),
        Some("EVIDENCE_MISSING")
    );
    let current_snapshot = repo
        .latest_snapshot(&actor)
        .await
        .expect("current snapshot read")
        .expect("admitted snapshot remains present");
    assert_eq!(current_snapshot.snapshot.id, prior_snapshot.snapshot.id);
    let current_signal = current_snapshot
        .rows
        .iter()
        .find(|row| row.instrument_id == "005930.KRX")
        .expect("prior admitted signal remains present");
    assert_eq!(current_signal.signal, prior_signal);
    worker_pool.close().await;
    harness.teardown().await;
}

#[tokio::test]
async fn incremental_failure_is_visible_without_revoking_ready_and_clears_on_recovery() {
    let Some(harness) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    provision_policy(&harness, &harness.owner, 2).await;
    let other = seed_owner(&harness, "refresh-other", 2).await;
    let repo = OwnerEquityV2Repo::new(harness.app_pool.clone());
    let worker_pool = harness.worker_pool().await;
    let queue = JobQueue::new(worker_pool.clone(), None, QueueConfig::default());
    let adapter = FakeAdapter::default();
    let actor = harness.owner.actor();
    let add = repo
        .add(
            &actor,
            "005930",
            "refresh-visibility",
            &"a".repeat(64),
            &pins(),
        )
        .await
        .expect("add fixture membership");
    let claim = queue
        .claim_next_for("refresh-initial", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim")
        .expect("initial job");
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &claim, &adapter)
            .await
            .expect("publish initial"),
        OwnerEquityRunOutcome::Published
    );
    let (_, prior) = repo
        .get(&actor, add.membership.id)
        .await
        .expect("prior membership");
    assert_eq!(prior.state, "READY");
    assert!(prior.refresh_failure_code.is_none());
    let mut payload = claim.job.payload_json.clone();
    payload["action"] = serde_json::json!("INCREMENTAL");
    payload["expected_generation"] = serde_json::json!(2);
    payload["requested_through"] = serde_json::json!("2026-09-01");
    seed_refresh_job(
        &harness,
        &harness.owner,
        &payload,
        "QUEUED",
        OWNER_EQUITY_V2_JOB_TYPE,
    )
    .await;
    *adapter.fail_incremental_once.lock().await = true;
    let failed = queue
        .claim_next_for("refresh-failed", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim")
        .expect("incremental job");
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &failed, &adapter)
            .await
            .expect("settle failure"),
        OwnerEquityRunOutcome::Failed
    );
    let settled_job: (String, Option<String>, Option<String>) = sqlx::query_as(
        "SELECT status::text, error_code, error_message FROM public.jobs WHERE id = $1",
    )
    .bind(failed.job.id)
    .fetch_one(&worker_pool)
    .await
    .expect("failed job row is settled");
    assert_eq!(settled_job.0, "FAILED");
    assert_eq!(
        settled_job.1.as_deref(),
        Some("INCREMENTAL_OVERLAP_CHANGED")
    );
    assert_eq!(
        settled_job.2.as_deref(),
        Some("V2_OVERLAP_1|2026-08-31|close")
    );
    let settled_attempt: (String, Option<String>, Option<String>) = sqlx::query_as(
        "SELECT outcome::text, error_code, error_message
           FROM public.job_attempts
          WHERE job_id = $1
          ORDER BY attempt_no DESC
          LIMIT 1",
    )
    .bind(failed.job.id)
    .fetch_one(&worker_pool)
    .await
    .expect("failed attempt row is settled");
    assert_eq!(settled_attempt.0, "FAILED");
    assert_eq!(
        settled_attempt.1.as_deref(),
        Some("INCREMENTAL_OVERLAP_CHANGED")
    );
    assert_eq!(
        settled_attempt.2.as_deref(),
        Some("V2_OVERLAP_1|2026-08-31|close")
    );
    let (_, persisted_diagnostic) = repo
        .get_with_overlap_details(&actor, add.membership.id)
        .await
        .expect("worker overlap diagnostic persisted");
    assert_eq!(persisted_diagnostic.refresh_overlap_failure_count, Some(1));
    assert_eq!(
        persisted_diagnostic
            .refresh_failure_diagnostic_message
            .as_deref(),
        Some("V2_OVERLAP_1|2026-08-31|close")
    );

    // Newer unrelated failures must not mask the exact outstanding failure.
    seed_refresh_job(
        &harness,
        &other,
        &payload,
        "FAILED",
        OWNER_EQUITY_V2_JOB_TYPE,
    )
    .await;
    for (field, value) in [
        ("membership_id", serde_json::json!(Uuid::new_v4())),
        ("instrument_id", serde_json::json!("000660.KRX")),
        ("expected_generation", serde_json::json!(1)),
        ("action", serde_json::json!("ADD")),
        ("schema_version", serde_json::json!(2)),
    ] {
        let mut unrelated = payload.clone();
        unrelated[field] = value;
        seed_refresh_job(
            &harness,
            &harness.owner,
            &unrelated,
            "FAILED",
            OWNER_EQUITY_V2_JOB_TYPE,
        )
        .await;
    }
    seed_refresh_job(&harness, &harness.owner, &payload, "FAILED", "backtest").await;
    seed_refresh_failure_with_message(
        &harness,
        &harness.owner,
        &payload,
        "INCREMENTAL_OVERLAP_CHANGED",
        "owner equity work failed",
    )
    .await;
    let (_, legacy_overlap) = repo
        .get_with_overlap_details(&actor, add.membership.id)
        .await
        .expect("legacy overlap failure remains counted");
    assert_eq!(legacy_overlap.refresh_overlap_failure_count, Some(2));
    assert!(legacy_overlap.refresh_failure_diagnostic_message.is_none());
    let (_, current) = repo
        .get(&actor, add.membership.id)
        .await
        .expect("failure visible");
    assert_eq!(current.state, "READY");
    assert_eq!(current.generation, prior.generation);
    assert_eq!(current.last_session, prior.last_session);
    assert!(current.error_code.is_none());
    assert_eq!(
        current.refresh_failure_code.as_deref(),
        Some("INCREMENTAL_OVERLAP_CHANGED")
    );
    assert_eq!(
        current.refresh_requested_through.as_deref(),
        Some("2026-09-01")
    );
    assert!(current.refresh_failed_at.is_some());
    let (_, listed) = repo
        .list(&actor)
        .await
        .expect("list uses same scoped query");
    assert_eq!(listed, vec![current]);
    assert!(matches!(
        repo.get(&other.actor(), add.membership.id).await,
        Err(OwnerEquityRepoError::NotFound)
    ));

    let path = format!(
        "/api/v1/research/owner-beta/equity-universe-v2/memberships/{}",
        add.membership.id
    );
    let response = harness.get(&path, Some(&harness.owner)).await;
    assert_eq!(response.status(), axum::http::StatusCode::OK);
    let body = Harness::body_json(response).await;
    assert_eq!(body["membership"]["lifecycle"], "READY");
    assert_eq!(
        body["membership"]["refresh_failure"]["code"],
        "INCREMENTAL_OVERLAP_CHANGED"
    );
    assert_eq!(
        body["membership"]["refresh_failure"]["requested_through"],
        "2026-09-01"
    );
    assert!(body["membership"].get("failure").is_none());
    assert!(
        body["membership"]["refresh_failure"]
            .get("overlap_failure_count")
            .is_none()
    );
    assert!(
        body["membership"]["refresh_failure"]
            .get("first_conflict")
            .is_none()
    );
    assert!(!body.to_string().contains("V2_OVERLAP_1"));

    let member_response = owner_get_with_prefer(
        &harness,
        &path,
        &harness.member,
        "include=\"overlap-details\"",
    )
    .await;
    assert_eq!(
        member_response.status(),
        axum::http::StatusCode::FORBIDDEN,
        "diagnostic opt-in preserves owner authorization"
    );

    seed_refresh_failure_with_message(
        &harness,
        &harness.owner,
        &payload,
        "INCREMENTAL_OVERLAP_CHANGED",
        "V2_OVERLAP_1|2026-08-31|close,volume",
    )
    .await;
    let (_, detailed) = repo
        .get_with_overlap_details(&actor, add.membership.id)
        .await
        .expect("detailed overlap failure");
    assert_eq!(detailed.refresh_overlap_failure_count, Some(3));
    assert_eq!(
        detailed.refresh_failure_diagnostic_message.as_deref(),
        Some("V2_OVERLAP_1|2026-08-31|close,volume")
    );
    let response = owner_get_with_prefer(
        &harness,
        &path,
        &harness.owner,
        "include=\"overlap-details\"",
    )
    .await;
    assert_eq!(response.status(), axum::http::StatusCode::OK);
    let body = Harness::body_json(response).await;
    assert_eq!(
        body["membership"]["refresh_failure"]["overlap_failure_count"],
        3
    );
    assert_eq!(
        body["membership"]["refresh_failure"]["first_conflict"]["session_date"],
        "2026-08-31"
    );
    assert_eq!(
        body["membership"]["refresh_failure"]["first_conflict"]["changed_fields"],
        serde_json::json!(["close", "volume"])
    );
    assert!(!body.to_string().contains("V2_OVERLAP_1"));

    seed_refresh_failure_with_message(
        &harness,
        &harness.owner,
        &payload,
        "OTHER_FAILURE",
        "untrusted message text",
    )
    .await;
    let (_, unrelated_latest) = repo
        .get_with_overlap_details(&actor, add.membership.id)
        .await
        .expect("new unrelated failure is latest");
    assert_eq!(
        unrelated_latest.refresh_failure_code.as_deref(),
        Some("OTHER_FAILURE")
    );
    assert!(unrelated_latest.refresh_overlap_failure_count.is_none());
    assert!(
        unrelated_latest
            .refresh_failure_diagnostic_message
            .is_none()
    );
    let response = owner_get_with_prefer(
        &harness,
        &path,
        &harness.owner,
        "include=\"overlap-details\"",
    )
    .await;
    let body = Harness::body_json(response).await;
    assert_eq!(
        body["membership"]["refresh_failure"]["code"],
        "OTHER_FAILURE"
    );
    assert!(
        body["membership"]["refresh_failure"]
            .get("overlap_failure_count")
            .is_none()
    );
    assert!(!body.to_string().contains("untrusted message text"));

    seed_refresh_failure_with_message(
        &harness,
        &harness.owner,
        &payload,
        "INCREMENTAL_OVERLAP_CHANGED",
        "untrusted message text",
    )
    .await;
    let (_, invalid_wire) = repo
        .get_with_overlap_details(&actor, add.membership.id)
        .await
        .expect("closed message wire is rejected");
    assert_eq!(invalid_wire.refresh_overlap_failure_count, Some(4));
    assert!(invalid_wire.refresh_failure_diagnostic_message.is_none());
    let response = owner_get_with_prefer(
        &harness,
        &path,
        &harness.owner,
        "include=\"overlap-details\"",
    )
    .await;
    let body = Harness::body_json(response).await;
    assert_eq!(
        body["membership"]["refresh_failure"]["overlap_failure_count"],
        4
    );
    assert!(
        body["membership"]["refresh_failure"]
            .get("first_conflict")
            .is_none()
    );
    assert!(!body.to_string().contains("untrusted message text"));

    // A newly queued attempt supersedes the previous failure, and actual
    // publication advances the generation without rewriting the old job.
    seed_refresh_job(
        &harness,
        &harness.owner,
        &payload,
        "QUEUED",
        OWNER_EQUITY_V2_JOB_TYPE,
    )
    .await;
    let pending = repo
        .get_with_overlap_details(&actor, add.membership.id)
        .await
        .expect("pending attempt")
        .1;
    assert!(pending.refresh_failure_code.is_none());
    assert!(pending.refresh_overlap_failure_count.is_none());
    assert!(pending.refresh_failure_diagnostic_message.is_none());
    let retry = queue
        .claim_next_for("refresh-recovered", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim")
        .expect("new incremental");
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &retry, &adapter)
            .await
            .expect("publish incremental"),
        OwnerEquityRunOutcome::Published
    );
    // Even a late failure from the now-obsolete generation cannot reappear.
    seed_refresh_job(
        &harness,
        &harness.owner,
        &payload,
        "FAILED",
        OWNER_EQUITY_V2_JOB_TYPE,
    )
    .await;
    let (_, recovered) = repo
        .get_with_overlap_details(&actor, add.membership.id)
        .await
        .expect("recovered");
    assert_eq!(recovered.generation, 2);
    assert_eq!(
        recovered.last_session,
        Some(NaiveDate::from_ymd_opt(2026, 9, 1).unwrap())
    );
    assert!(recovered.refresh_failure_code.is_none());
    let original_status: String = sqlx::query_scalar("SELECT status FROM jobs WHERE id = $1")
        .bind(failed.job.id)
        .fetch_one(&worker_pool)
        .await
        .expect("original job retained");
    assert_eq!(original_status, "FAILED");
    payload["expected_generation"] = serde_json::json!(3);
    seed_refresh_job(
        &harness,
        &harness.owner,
        &payload,
        "FAILED",
        OWNER_EQUITY_V2_JOB_TYPE,
    )
    .await;
    assert!(
        repo.get(&actor, add.membership.id)
            .await
            .expect("next failure")
            .1
            .refresh_failure_code
            .is_some()
    );
    repo.disable(
        &actor,
        add.membership.id,
        "refresh-disable",
        &"b".repeat(64),
        &pins(),
    )
    .await
    .expect("disable membership");
    assert!(
        repo.get(&actor, add.membership.id)
            .await
            .expect("disabled")
            .1
            .refresh_failure_code
            .is_none()
    );
    worker_pool.close().await;
    harness.teardown().await;
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
struct TableStats {
    scans: i64,
    inserts: i64,
}

async fn flush_single_conn_stats(pool: &sqlx::PgPool) {
    sqlx::query("SELECT pg_catalog.pg_stat_force_next_flush()")
        .execute(pool)
        .await
        .expect("flush single-connection stats");
}

async fn read_table_stats(
    owner_pool: &sqlx::PgPool,
    tables: &[&str],
) -> BTreeMap<String, TableStats> {
    let mut conn = owner_pool
        .acquire()
        .await
        .expect("acquire owner stats connection");
    sqlx::query("SELECT pg_catalog.pg_stat_clear_snapshot()")
        .execute(&mut *conn)
        .await
        .expect("clear stats snapshot");
    let table_names = tables
        .iter()
        .map(|name| (*name).to_owned())
        .collect::<Vec<_>>();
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

fn diff_adapter_calls(
    before: (usize, usize, usize, usize),
    after: (usize, usize, usize, usize),
) -> (usize, usize, usize, usize) {
    (
        after.0 - before.0,
        after.1 - before.1,
        after.2 - before.2,
        after.3 - before.3,
    )
}

#[tokio::test]
async fn owner_equity_v2_snapshot_publication_has_zero_extra_provider_calls_and_constant_table_scans()
 {
    const TRACKED_TABLES: [&str; 8] = [
        "instruments",
        "owner_equity_universe_policies",
        "owner_equity_memberships",
        "owner_equity_instrument_generations",
        "owner_equity_generation_admissions",
        "owner_equity_signal_snapshots",
        "owner_equity_signal_snapshot_rows",
        "data_entitlements",
    ];

    let Some(harness) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    // Warm every V2 table to >=1 physical heap page via a separate owner so
    // PostgreSQL's 0-page SeqScan fast path cannot skew 1-vs-6 scan deltas.
    let warmup_owner = harness
        .seed_user(
            Role::Owner,
            "oev2-call-count-warmup@lagrange.test",
            "owner-equity-v2-db",
            "call-count-warmup",
        )
        .await;
    for (owner_ctx, max_active) in [(&warmup_owner, 1_i32), (&harness.owner, 6_i32)] {
        harness
            .seed_migration_owner(
                owner_ctx,
                &format!(
                    "UPDATE owner_equity_universe_policies \
                     SET max_active_instruments = {max_active}, \
                         target_observed_sessions = {TARGET_SESSIONS}, \
                         minimum_observed_sessions = {MINIMUM_SESSIONS} \
                     WHERE owner_user_id = '{}'",
                    owner_ctx.user_id
                ),
            )
            .await;
    }
    flush_single_conn_stats(&harness.owner_pool).await;

    let single_app_pool = sqlx::postgres::PgPoolOptions::new()
        .max_connections(1)
        .acquire_timeout(Duration::from_secs(20))
        .connect(&harness.app_url)
        .await
        .expect("single-connection app pool");
    let single_worker_pool = sqlx::postgres::PgPoolOptions::new()
        .max_connections(1)
        .acquire_timeout(Duration::from_secs(20))
        .connect(&harness.worker_url)
        .await
        .expect("single-connection worker pool");

    let repo = OwnerEquityV2Repo::new(single_app_pool.clone());
    let queue = JobQueue::new(
        single_worker_pool.clone(),
        None,
        QueueConfig {
            lease: Duration::from_secs(5),
            backoff_base: Duration::from_millis(1),
        },
    );
    let warmup_adapter = FakeAdapter::default();
    let mutation_pins = pins();
    let body_hash = "a".repeat(64);
    repo.add(
        &warmup_owner.actor(),
        "005930",
        "d08-1-warmup",
        &body_hash,
        &mutation_pins,
    )
    .await
    .expect("add warmup instrument");
    let warmup_claim = queue
        .claim_next_for("d08-1-worker", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim warmup job")
        .expect("warmup job present");
    assert_eq!(
        process_owner_equity_claim(&single_worker_pool, &queue, &warmup_claim, &warmup_adapter)
            .await
            .expect("publish warmup snapshot"),
        OwnerEquityRunOutcome::Published
    );

    let adapter = FakeAdapter::default();
    let owner_actor = harness.owner.actor();
    let symbols = ["110001", "110002", "110003", "110004", "110005", "110006"];

    // Measure publishing the 1st READY instrument (0 prior READY -> 1 row).
    repo.add(
        &owner_actor,
        symbols[0],
        "d08-1-call-count-1",
        &body_hash,
        &mutation_pins,
    )
    .await
    .expect("add 1st instrument");
    let claim_1 = queue
        .claim_next_for("d08-1-worker", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim 1st job")
        .expect("1st job present");
    flush_single_conn_stats(&single_app_pool).await;
    flush_single_conn_stats(&single_worker_pool).await;
    let publish_before_1 = read_table_stats(&harness.owner_pool, &TRACKED_TABLES).await;
    let adapter_before_1 = adapter.call_counts();

    let outcome_1 = process_owner_equity_claim(&single_worker_pool, &queue, &claim_1, &adapter)
        .await
        .expect("publish 1st snapshot");
    assert_eq!(outcome_1, OwnerEquityRunOutcome::Published);

    flush_single_conn_stats(&single_worker_pool).await;
    let publish_after_1 = read_table_stats(&harness.owner_pool, &TRACKED_TABLES).await;
    let publish_delta_1 = diff_table_stats(&publish_before_1, &publish_after_1);
    let publish_adapter_1 = diff_adapter_calls(adapter_before_1, adapter.call_counts());

    // Measure reading the 1-instrument snapshot and running pure D-08/1 selection.
    flush_single_conn_stats(&single_app_pool).await;
    flush_single_conn_stats(&single_worker_pool).await;
    let read_before_1 = read_table_stats(&harness.owner_pool, &TRACKED_TABLES).await;
    let adapter_read_before_1 = adapter.call_counts();

    let latest_1 = repo
        .latest_snapshot(&owner_actor)
        .await
        .expect("read 1-instrument snapshot")
        .expect("1-instrument snapshot published");
    let replay_1 =
        persisted_signal_snapshot_replay(&single_worker_pool, &latest_1, harness.owner.user_id)
            .await;
    let selection_1 =
        select_owner_equity_daily(&replay_1, replay_1.as_of).expect("1-instrument daily selection");
    assert_eq!(selection_1.evaluated_count, 1);

    flush_single_conn_stats(&single_app_pool).await;
    flush_single_conn_stats(&single_worker_pool).await;
    let read_after_1 = read_table_stats(&harness.owner_pool, &TRACKED_TABLES).await;
    let read_delta_1 = diff_table_stats(&read_before_1, &read_after_1);
    let read_adapter_1 = diff_adapter_calls(adapter_read_before_1, adapter.call_counts());

    // Advance to 5 READY instruments before measuring the 6th publication.
    for (idx, symbol) in symbols[1..5].iter().enumerate() {
        let key = format!("d08-1-call-count-{}", idx + 2);
        repo.add(&owner_actor, symbol, &key, &body_hash, &mutation_pins)
            .await
            .expect("add intermediate instrument");
        let claim = queue
            .claim_next_for("d08-1-worker", OWNER_EQUITY_V2_JOB_TYPE)
            .await
            .expect("claim intermediate job")
            .expect("intermediate job present");
        let outcome = process_owner_equity_claim(&single_worker_pool, &queue, &claim, &adapter)
            .await
            .expect("publish intermediate snapshot");
        assert_eq!(outcome, OwnerEquityRunOutcome::Published);
    }

    // Measure publishing the 6th READY instrument (5 prior READY -> 6 rows).
    repo.add(
        &owner_actor,
        symbols[5],
        "d08-1-call-count-6",
        &body_hash,
        &mutation_pins,
    )
    .await
    .expect("add 6th instrument");
    let claim_6 = queue
        .claim_next_for("d08-1-worker", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim 6th job")
        .expect("6th job present");
    flush_single_conn_stats(&single_app_pool).await;
    flush_single_conn_stats(&single_worker_pool).await;
    let publish_before_6 = read_table_stats(&harness.owner_pool, &TRACKED_TABLES).await;
    let adapter_before_6 = adapter.call_counts();

    let outcome_6 = process_owner_equity_claim(&single_worker_pool, &queue, &claim_6, &adapter)
        .await
        .expect("publish 6th snapshot");
    assert_eq!(outcome_6, OwnerEquityRunOutcome::Published);

    flush_single_conn_stats(&single_worker_pool).await;
    let publish_after_6 = read_table_stats(&harness.owner_pool, &TRACKED_TABLES).await;
    let publish_delta_6 = diff_table_stats(&publish_before_6, &publish_after_6);
    let publish_adapter_6 = diff_adapter_calls(adapter_before_6, adapter.call_counts());

    // Measure reading the 6-instrument snapshot and running pure D-08/1 selection.
    flush_single_conn_stats(&single_app_pool).await;
    flush_single_conn_stats(&single_worker_pool).await;
    let read_before_6 = read_table_stats(&harness.owner_pool, &TRACKED_TABLES).await;
    let adapter_read_before_6 = adapter.call_counts();

    let latest_6 = repo
        .latest_snapshot(&owner_actor)
        .await
        .expect("read 6-instrument snapshot")
        .expect("6-instrument snapshot published");
    let replay_6 =
        persisted_signal_snapshot_replay(&single_worker_pool, &latest_6, harness.owner.user_id)
            .await;
    let selection_6 =
        select_owner_equity_daily(&replay_6, replay_6.as_of).expect("6-instrument daily selection");
    assert_eq!(selection_6.evaluated_count, 6);
    assert_eq!(selection_6.selected_count, 3);
    assert_eq!(selection_6.cash_weight_bps, 4_000);

    flush_single_conn_stats(&single_app_pool).await;
    flush_single_conn_stats(&single_worker_pool).await;
    let read_after_6 = read_table_stats(&harness.owner_pool, &TRACKED_TABLES).await;
    let read_delta_6 = diff_table_stats(&read_before_6, &read_after_6);
    let read_adapter_6 = diff_adapter_calls(adapter_read_before_6, adapter.call_counts());

    // Publishing 1 vs 6 instruments triggers +0 extra provider calls
    // (validate/backfill/materialize stay 1 each; prior admitted candidates
    // are read locally without re-fetching metadata).
    assert_eq!(publish_adapter_1, (1, 1, 1, 0));
    assert_eq!(publish_adapter_6, (1, 1, 1, 5));

    // Display names and factor metadata are carried from already-loaded
    // candidates, never looked up per instrument in `instruments`, and core
    // metadata/membership/snapshot-row scan counts stay constant from 1 to 6.
    assert_eq!(publish_delta_1["instruments"].scans, 0);
    assert_eq!(publish_delta_6["instruments"].scans, 0);
    assert_eq!(
        publish_delta_1["owner_equity_signal_snapshot_rows"].inserts,
        1
    );
    assert_eq!(
        publish_delta_6["owner_equity_signal_snapshot_rows"].inserts,
        6
    );
    for table in [
        "owner_equity_universe_policies",
        "owner_equity_memberships",
        "owner_equity_instrument_generations",
        "owner_equity_signal_snapshot_rows",
        "data_entitlements",
    ] {
        assert!(
            publish_delta_1[table].scans > 0,
            "expected measured scan activity on {table}"
        );
        assert_eq!(
            publish_delta_6[table].scans, publish_delta_1[table].scans,
            "publish scan count on {table} must stay constant between 1 and 6 instruments"
        );
    }

    // Reading the published snapshot and computing D-08/1 selection makes 0
    // provider/adapter calls, 0 writes, a single batched scan of
    // owner_equity_signal_snapshot_rows for 1 vs 6, and 0 scans on every
    // instrument/membership/generation/entitlement table. (RLS on
    // owner_equity_signal_snapshot_rows references owner_equity_signal_snapshots,
    // whose scan count depends on planner semi-join choice, so assert >= 2.)
    assert_eq!(read_adapter_1, (0, 0, 0, 0));
    assert_eq!(read_adapter_6, (0, 0, 0, 0));
    assert_eq!(read_delta_1["owner_equity_signal_snapshot_rows"].scans, 1);
    assert_eq!(read_delta_6["owner_equity_signal_snapshot_rows"].scans, 1);
    assert!(read_delta_1["owner_equity_signal_snapshots"].scans >= 2);
    assert!(read_delta_6["owner_equity_signal_snapshots"].scans >= 2);
    for table in TRACKED_TABLES {
        assert_eq!(
            read_delta_1[table].inserts, 0,
            "1-instrument snapshot read + D-08/1 selection must not insert into {table}"
        );
        assert_eq!(
            read_delta_6[table].inserts, 0,
            "6-instrument snapshot read + D-08/1 selection must not insert into {table}"
        );
    }
    for table in [
        "instruments",
        "owner_equity_universe_policies",
        "owner_equity_memberships",
        "owner_equity_instrument_generations",
        "owner_equity_generation_admissions",
        "data_entitlements",
    ] {
        assert_eq!(
            read_delta_1[table].scans, 0,
            "1-instrument snapshot read + D-08/1 selection must not scan {table}"
        );
        assert_eq!(
            read_delta_6[table].scans, 0,
            "6-instrument snapshot read + D-08/1 selection must not scan {table}"
        );
    }

    single_worker_pool.close().await;
    single_app_pool.close().await;
    harness.teardown().await;
}

#[tokio::test]
async fn http_intake_and_schedule_cap_at_t1_settled_session_and_disable_stays_unblocked() {
    use api_server::http::api_router;
    use api_server::http::state::{ApiState, OwnerEquityV2RuntimePins};

    const MEMBERSHIPS_PATH: &str = "/api/v1/research/owner-beta/equity-universe-v2/memberships";
    fn sunday_2026_12_13() -> NaiveDate {
        NaiveDate::from_ymd_opt(2026, 12, 13).expect("Sunday 2026-12-13")
    }
    fn eod_ready_true() -> bool {
        true
    }

    let Some(harness) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    provision_policy(&harness, &harness.owner, 6).await;

    let repo = OwnerEquityV2Repo::new(harness.app_pool.clone());
    let worker_pool = harness.worker_pool().await;
    let queue = JobQueue::new(
        worker_pool.clone(),
        None,
        QueueConfig {
            lease: Duration::from_secs(30),
            backoff_base: Duration::from_millis(1),
        },
    );
    let adapter = FakeAdapter::default();
    let actor = harness.owner.actor();
    let body_hash = "a".repeat(64);
    let seed_pins = pins();

    // Seed one INSUFFICIENT_HISTORY membership (for RETRY) and one READY membership (for DISABLE).
    adapter.make_insufficient_once("123456.KRX").await;
    let retry_seed = repo
        .add(&actor, "123456", "t1-seed-retry", &body_hash, &seed_pins)
        .await
        .expect("seed retry membership");
    let retry_seed_claim = queue
        .claim_next_for("t1-seed-retry", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim retry seed")
        .expect("retry seed queued");
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &retry_seed_claim, &adapter)
            .await
            .expect("settle insufficient seed"),
        OwnerEquityRunOutcome::InsufficientHistory
    );

    let disable_seed = repo
        .add(&actor, "000660", "t1-seed-disable", &body_hash, &seed_pins)
        .await
        .expect("seed disable membership");
    let disable_seed_claim = queue
        .claim_next_for("t1-seed-disable", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim disable seed")
        .expect("disable seed queued");
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &disable_seed_claim, &adapter)
            .await
            .expect("publish disable seed"),
        OwnerEquityRunOutcome::Published
    );

    let mut cfg = (*harness.state().cfg).clone();
    cfg.seoul_today = sunday_2026_12_13;
    cfg.candidate_eod_ready = eod_ready_true;
    cfg.code_commit = CODE_COMMIT.to_owned();
    cfg.owner_equity_v2_pins = Some(OwnerEquityV2RuntimePins {
        entitlement_reference: ENTITLEMENT_REFERENCE.to_owned(),
        entitlement_sha256: format!("sha256:{}", "d".repeat(64)),
    });
    let pinned_state = ApiState::from_pools(
        cfg,
        harness.app_pool.clone(),
        harness.admin_pool.clone(),
        harness.audit_pool.clone(),
    )
    .await
    .expect("pinned API state");
    let router = api_router(pinned_state);

    let thu = NaiveDate::from_ymd_opt(2026, 12, 10).expect("Thu 2026-12-10");
    let fri = NaiveDate::from_ymd_opt(2026, 12, 11).expect("Fri 2026-12-11");

    // 1. With 0 and then only 1 verified trading session, ADD and RETRY fail closed with 503.
    for (stage, idem_suffix) in [(0_u8, "zero-cal"), (1_u8, "one-cal")] {
        if stage == 1 {
            seed_schedule_calendar(&harness, thu, "TRADING").await;
        }
        let add_resp = Harness::send_to(
            router.clone(),
            "POST",
            MEMBERSHIPS_PATH,
            Some(&harness.owner),
            true,
            Some(Harness::RID),
            Some(&format!("t1-add-{idem_suffix}")),
            Some(serde_json::json!({"instrument_code": "005930"})),
        )
        .await;
        assert_eq!(
            add_resp.status(),
            axum::http::StatusCode::SERVICE_UNAVAILABLE
        );
        assert_eq!(
            Harness::error_code(&Harness::body_json(add_resp).await),
            "OWNER_EQUITY_POLICY_UNAVAILABLE"
        );

        let retry_resp = Harness::send_to(
            router.clone(),
            "POST",
            &format!("{MEMBERSHIPS_PATH}/{}/retry", retry_seed.membership.id),
            Some(&harness.owner),
            true,
            Some(Harness::RID),
            Some(&format!("t1-retry-{idem_suffix}")),
            Some(serde_json::json!({})),
        )
        .await;
        assert_eq!(
            retry_resp.status(),
            axum::http::StatusCode::SERVICE_UNAVAILABLE
        );
        assert_eq!(
            Harness::error_code(&Harness::body_json(retry_resp).await),
            "OWNER_EQUITY_POLICY_UNAVAILABLE"
        );
    }

    // 2. DISABLE must never be blocked when calendar lacks 2 trading sessions.
    let disable_resp = Harness::send_to(
        router.clone(),
        "POST",
        &format!("{MEMBERSHIPS_PATH}/{}/disable", disable_seed.membership.id),
        Some(&harness.owner),
        true,
        Some(Harness::RID),
        Some("t1-disable-one-cal"),
        Some(serde_json::json!({})),
    )
    .await;
    assert_eq!(disable_resp.status(), axum::http::StatusCode::ACCEPTED);
    let disable_body = Harness::body_json(disable_resp).await;
    assert_eq!(disable_body["resource"]["lifecycle"], "DISABLED");

    // 3. With Thu 2026-12-10 and Fri 2026-12-11 seeded on Sun 2026-12-13,
    // ADD and RETRY both pin requested_through = 2026-12-10 (Thu T-1, NOT Fri 2026-12-11).
    seed_schedule_calendar(&harness, fri, "TRADING").await;

    let add_ok = Harness::send_to(
        router.clone(),
        "POST",
        MEMBERSHIPS_PATH,
        Some(&harness.owner),
        true,
        Some(Harness::RID),
        Some("t1-add-weekend"),
        Some(serde_json::json!({"instrument_code": "005930"})),
    )
    .await;
    assert_eq!(add_ok.status(), axum::http::StatusCode::ACCEPTED);
    let add_body = Harness::body_json(add_ok).await;
    let add_job_id = Uuid::parse_str(add_body["job_id"].as_str().expect("add job_id"))
        .expect("valid add job uuid");
    let add_requested_through: String = sqlx::query_scalar(
        "SELECT payload_json ->> 'requested_through' FROM public.jobs WHERE id = $1",
    )
    .bind(add_job_id)
    .fetch_one(&worker_pool)
    .await
    .expect("add job requested_through");
    assert_eq!(add_requested_through, "2026-12-10");

    let retry_ok = Harness::send_to(
        router,
        "POST",
        &format!("{MEMBERSHIPS_PATH}/{}/retry", retry_seed.membership.id),
        Some(&harness.owner),
        true,
        Some(Harness::RID),
        Some("t1-retry-weekend"),
        Some(serde_json::json!({})),
    )
    .await;
    assert_eq!(retry_ok.status(), axum::http::StatusCode::ACCEPTED);
    let retry_body = Harness::body_json(retry_ok).await;
    let retry_job_id = Uuid::parse_str(retry_body["job_id"].as_str().expect("retry job_id"))
        .expect("valid retry job uuid");
    let retry_requested_through: String = sqlx::query_scalar(
        "SELECT payload_json ->> 'requested_through' FROM public.jobs WHERE id = $1",
    )
    .bind(retry_job_id)
    .fetch_one(&worker_pool)
    .await
    .expect("retry job requested_through");
    assert_eq!(retry_requested_through, "2026-12-10");

    worker_pool.close().await;
    harness.teardown().await;

    // 4. Scheduler weekend-to-Monday progression relative to the real DB clock:
    // with [thu, fri] confirmed (no mon yet), schedule targets thu (T-1);
    // once mon is confirmed at 16:30 KST, schedule advances to fri (NOT mon).
    let Some(sched_harness) = Harness::new().await else {
        return;
    };
    provision_policy(&sched_harness, &sched_harness.owner, 2).await;
    let sched_repo = OwnerEquityV2Repo::new(sched_harness.app_pool.clone());
    let sched_worker = sched_harness.worker_pool().await;
    let sched_queue = JobQueue::new(
        sched_worker.clone(),
        None,
        QueueConfig {
            lease: Duration::from_secs(30),
            backoff_base: Duration::from_millis(1),
        },
    );
    let sched_adapter = FakeAdapter::default();
    let sched_actor = sched_harness.owner.actor();
    let seoul = FixedOffset::east_opt(9 * 60 * 60).expect("KST offset");
    let db_now: DateTime<Utc> = sqlx::query_scalar("SELECT pg_catalog.clock_timestamp()")
        .fetch_one(&sched_worker)
        .await
        .expect("schedule db clock");
    let mon = eligible_schedule_date(db_now.with_timezone(&seoul)).expect("eligible date");
    let fri = mon
        .checked_sub_signed(chrono::Duration::days(3))
        .expect("fri-like date");
    let thu = fri.pred_opt().expect("thu-like date");
    let init = thu.pred_opt().expect("initial session");
    let init_start = init
        .checked_sub_signed(chrono::Duration::days(120))
        .expect("entitlement start");
    let at_close = |date: NaiveDate| {
        seoul
            .from_local_datetime(&date.and_hms_opt(16, 30, 0).expect("close time"))
            .single()
            .expect("fixed-offset close")
    };

    sched_harness
        .seed_shared(&format!(
            "INSERT INTO data_entitlements \
             (id, contract_document_sha256, contract_reference, status, covered_datasets, \
              covered_uses, effective_from, effective_until, managed_by) \
             VALUES (gen_random_uuid(), repeat('d',64), \
                     '{WP5_SCHEDULE_ENTITLEMENT_REFERENCE}', 'ACTIVE', \
                     '[\"krx_eod_bars\"]'::jsonb, \
                     '[\"dataset\",\"factor\",\"recommendation\",\"backtest\",\"report\",\"benchmark\",\"paper_view\",\"payload\",\"download\"]'::jsonb, \
                     DATE '{init_start}', DATE '{mon}', \
                     (SELECT id FROM users WHERE email='owner@lagrange.test'))"
        ))
        .await;

    let mut init_pins = pins();
    init_pins.entitlement_reference = WP5_SCHEDULE_ENTITLEMENT_REFERENCE.to_owned();
    init_pins.requested_through = TradingDate::parse(&init.to_string()).expect("init date");
    let seeded = sched_repo
        .add(
            &sched_actor,
            "005930",
            "t1-sched-init",
            &body_hash,
            &init_pins,
        )
        .await
        .expect("add initial membership");
    let init_claim = sched_queue
        .claim_next_for("t1-sched-init", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim init")
        .expect("init queued");
    assert_eq!(init_claim.job.id, seeded.job_id);
    assert_eq!(
        process_owner_equity_claim(&sched_worker, &sched_queue, &init_claim, &sched_adapter)
            .await
            .expect("publish init"),
        OwnerEquityRunOutcome::Published
    );

    seed_schedule_calendar(&sched_harness, thu, "TRADING").await;
    seed_schedule_calendar(&sched_harness, fri, "TRADING").await;
    let schedule_pins = OwnerEquitySchedulePins::new(
        CODE_COMMIT.to_owned(),
        WP5_SCHEDULE_ENTITLEMENT_REFERENCE.to_owned(),
        format!("sha256:{}", "d".repeat(64)),
    )
    .expect("schedule pins");

    let weekend_report =
        run_owner_equity_schedule_cycle(&sched_worker, &schedule_pins, at_close(mon))
            .await
            .expect("schedule before Monday confirmation");
    assert_eq!(weekend_report.as_of, thu);
    assert_eq!(weekend_report.scheduled, 1);

    let thu_claim = sched_queue
        .claim_next_for("t1-sched-thu", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim thu")
        .expect("thu queued");
    let thu_payload: OwnerEquityJobPayload =
        serde_json::from_value(thu_claim.job.payload_json.clone()).expect("thu payload");
    assert_eq!(thu_payload.requested_through.to_string(), thu.to_string());
    assert_eq!(
        process_owner_equity_claim(&sched_worker, &sched_queue, &thu_claim, &sched_adapter)
            .await
            .expect("publish thu"),
        OwnerEquityRunOutcome::Published
    );

    seed_schedule_calendar(&sched_harness, mon, "TRADING").await;
    let monday_report =
        run_owner_equity_schedule_cycle(&sched_worker, &schedule_pins, at_close(mon))
            .await
            .expect("schedule after Monday 16:30 KST confirmation");
    assert_eq!(monday_report.as_of, fri);
    assert_eq!(monday_report.scheduled, 1);

    let fri_claim = sched_queue
        .claim_next_for("t1-sched-fri", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim fri")
        .expect("fri queued");
    let fri_payload: OwnerEquityJobPayload =
        serde_json::from_value(fri_claim.job.payload_json.clone()).expect("fri payload");
    assert_eq!(fri_payload.requested_through.to_string(), fri.to_string());

    sched_worker.close().await;
    sched_harness.teardown().await;
}

#[tokio::test]
async fn single_symbol_overlap_conflict_is_isolated_from_scheduler_and_snapshot() {
    let Some(harness) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    provision_policy(&harness, &harness.owner, 4).await;

    let repo = OwnerEquityV2Repo::new(harness.app_pool.clone());
    let worker_pool = harness.worker_pool().await;
    let queue = JobQueue::new(
        worker_pool.clone(),
        None,
        QueueConfig {
            lease: Duration::from_secs(30),
            backoff_base: Duration::from_millis(1),
        },
    );
    let adapter = FakeAdapter::default();
    let actor = harness.owner.actor();
    let body_hash = "a".repeat(64);
    let seoul = FixedOffset::east_opt(9 * 60 * 60).expect("KST offset");
    let db_now: DateTime<Utc> = sqlx::query_scalar("SELECT pg_catalog.clock_timestamp()")
        .fetch_one(&worker_pool)
        .await
        .expect("isolation db clock");
    let t_day = eligible_schedule_date(db_now.with_timezone(&seoul)).expect("eligible T");
    let t_minus_1 = t_day.pred_opt().expect("settled T-1");
    let prior_healthy = t_day
        .checked_sub_signed(chrono::Duration::days(5))
        .expect("healthy prior session");
    let stuck_old = t_day
        .checked_sub_signed(chrono::Duration::days(70))
        .expect("stuck old session");
    let entitlement_from = stuck_old
        .checked_sub_signed(chrono::Duration::days(120))
        .expect("entitlement start");
    let at_close = |date: NaiveDate| {
        seoul
            .from_local_datetime(&date.and_hms_opt(16, 30, 0).expect("close time"))
            .single()
            .expect("fixed-offset close")
    };

    harness
        .seed_shared(&format!(
            "INSERT INTO data_entitlements \
             (id, contract_document_sha256, contract_reference, status, covered_datasets, \
              covered_uses, effective_from, effective_until, managed_by) \
             VALUES (gen_random_uuid(), repeat('d',64), \
                     '{WP5_SCHEDULE_ENTITLEMENT_REFERENCE}', 'ACTIVE', \
                     '[\"krx_eod_bars\"]'::jsonb, \
                     '[\"dataset\",\"factor\",\"recommendation\",\"backtest\",\"report\",\"benchmark\",\"paper_view\",\"payload\",\"download\"]'::jsonb, \
                     DATE '{entitlement_from}', DATE '{t_day}', \
                     (SELECT id FROM users WHERE email='owner@lagrange.test'))"
        ))
        .await;
    seed_schedule_calendar(&harness, t_minus_1, "TRADING").await;
    seed_schedule_calendar(&harness, t_day, "TRADING").await;

    // 1. Seed 005930 READY at gen 1 / stuck_old and record its FAILED
    // INCREMENTAL_OVERLAP_CHANGED job for expected_generation = 2.
    let mut stuck_pins = pins();
    stuck_pins.entitlement_reference = WP5_SCHEDULE_ENTITLEMENT_REFERENCE.to_owned();
    stuck_pins.requested_through =
        TradingDate::parse(&stuck_old.to_string()).expect("stuck old date");
    let stuck_add = repo
        .add(&actor, "005930", "iso-add-005930", &body_hash, &stuck_pins)
        .await
        .expect("add 005930");
    let stuck_claim = queue
        .claim_next_for("iso-init-005930", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim 005930")
        .expect("005930 queued");
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &stuck_claim, &adapter)
            .await
            .expect("publish 005930 gen1"),
        OwnerEquityRunOutcome::Published
    );

    let overlap_payload = serde_json::json!({
        "schema_version": 1,
        "action": "INCREMENTAL",
        "membership_id": stuck_add.membership.id,
        "instrument_id": "005930.KRX",
        "expected_generation": 2,
        "request_body_sha256": body_hash,
        "requested_through": t_minus_1.to_string(),
        "max_active_instruments": 4,
        "target_observed_sessions": TARGET_SESSIONS,
        "minimum_observed_sessions": MINIMUM_SESSIONS,
        "code_commit": CODE_COMMIT,
        "entitlement_reference": WP5_SCHEDULE_ENTITLEMENT_REFERENCE,
        "entitlement_sha256": format!("sha256:{}", "d".repeat(64)),
    });
    seed_refresh_failure_with_message(
        &harness,
        &harness.owner,
        &overlap_payload,
        "INCREMENTAL_OVERLAP_CHANGED",
        &format!("V2_OVERLAP_1|{stuck_old}|close"),
    )
    .await;

    // 2. Seed healthy 005380 READY at gen 1 / prior_healthy.
    let mut healthy_pins = pins();
    healthy_pins.entitlement_reference = WP5_SCHEDULE_ENTITLEMENT_REFERENCE.to_owned();
    healthy_pins.requested_through =
        TradingDate::parse(&prior_healthy.to_string()).expect("prior healthy date");
    let healthy_add = repo
        .add(
            &actor,
            "005380",
            "iso-add-005380",
            &body_hash,
            &healthy_pins,
        )
        .await
        .expect("add 005380");
    let healthy_init_claim = queue
        .claim_next_for("iso-init-005380", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim 005380")
        .expect("005380 queued");
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &healthy_init_claim, &adapter)
            .await
            .expect("publish 005380 gen1"),
        OwnerEquityRunOutcome::Published
    );

    // 3. Run scheduler: 0 jobs for overlap-isolated 005930, 1 job for healthy 005380 at T-1.
    let schedule_pins = OwnerEquitySchedulePins::new(
        CODE_COMMIT.to_owned(),
        WP5_SCHEDULE_ENTITLEMENT_REFERENCE.to_owned(),
        format!("sha256:{}", "d".repeat(64)),
    )
    .expect("schedule pins");
    let report = run_owner_equity_schedule_cycle(&worker_pool, &schedule_pins, at_close(t_day))
        .await
        .expect("run scheduler with one isolated symbol");
    assert_eq!(report.as_of, t_minus_1);
    assert_eq!(report.scheduled, 1);

    let stuck_queued: i64 = sqlx::query_scalar(
        "SELECT count(*) FROM public.jobs
          WHERE owner_user_id = $1 AND job_type = $2
            AND status IN ('QUEUED', 'RUNNING')
            AND payload_json ->> 'action' = 'INCREMENTAL'
            AND payload_json ->> 'membership_id' = $3",
    )
    .bind(harness.owner.user_id)
    .bind(OWNER_EQUITY_V2_JOB_TYPE)
    .bind(stuck_add.membership.id.to_string())
    .fetch_one(&worker_pool)
    .await
    .expect("stuck queued count");
    assert_eq!(stuck_queued, 0);

    let healthy_claim = queue
        .claim_next_for("iso-inc-005380", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim 005380 incremental")
        .expect("005380 incremental queued");
    let healthy_payload: OwnerEquityJobPayload =
        serde_json::from_value(healthy_claim.job.payload_json.clone())
            .expect("005380 incremental payload");
    assert_eq!(healthy_payload.membership_id, healthy_add.membership.id);
    assert_eq!(healthy_payload.instrument_id, "005380.KRX");
    assert_eq!(healthy_payload.expected_generation, Some(2));
    assert_eq!(
        healthy_payload.requested_through.to_string(),
        t_minus_1.to_string()
    );

    // 4. Worker advances 005380 and publishes a 1-row snapshot at T-1 for [005380].
    assert_eq!(
        process_owner_equity_claim(&worker_pool, &queue, &healthy_claim, &adapter)
            .await
            .expect("publish 005380 gen2 snapshot"),
        OwnerEquityRunOutcome::Published
    );

    let latest = repo
        .latest_snapshot(&actor)
        .await
        .expect("read latest snapshot")
        .expect("latest snapshot exists");
    assert_eq!(latest.snapshot.as_of_session, t_minus_1);
    assert_eq!(latest.snapshot.row_count, 1);
    assert_eq!(latest.rows.len(), 1);
    assert_eq!(latest.rows[0].instrument_id, "005380.KRX");
    assert_eq!(latest.rows[0].generation, 2);

    // 5. GET /memberships keeps 005930 READY with its refresh_failure visible
    // alongside healthy 005380 at gen 2 / T-1.
    let list_resp = harness
        .get(
            "/api/v1/research/owner-beta/equity-universe-v2/memberships",
            Some(&harness.owner),
        )
        .await;
    assert_eq!(list_resp.status(), axum::http::StatusCode::OK);
    let list_body = Harness::body_json(list_resp).await;
    let memberships = list_body["memberships"]
        .as_array()
        .expect("memberships array");
    assert_eq!(memberships.len(), 2);
    let row_005930 = memberships
        .iter()
        .find(|row| row["instrument_id"] == "005930.KRX")
        .expect("005930 row in GET /memberships");
    assert_eq!(row_005930["lifecycle"], "READY");
    assert_eq!(row_005930["generation"], 1);
    assert_eq!(
        row_005930["coverage"]["last_session"],
        stuck_old.to_string()
    );
    assert_eq!(
        row_005930["refresh_failure"]["code"],
        "INCREMENTAL_OVERLAP_CHANGED"
    );
    assert_eq!(
        row_005930["refresh_failure"]["requested_through"],
        t_minus_1.to_string()
    );

    let row_005380 = memberships
        .iter()
        .find(|row| row["instrument_id"] == "005380.KRX")
        .expect("005380 row in GET /memberships");
    assert_eq!(row_005380["lifecycle"], "READY");
    assert_eq!(row_005380["generation"], 2);
    assert_eq!(
        row_005380["coverage"]["last_session"],
        t_minus_1.to_string()
    );
    assert!(row_005380.get("refresh_failure").is_none());

    worker_pool.close().await;
    harness.teardown().await;
}

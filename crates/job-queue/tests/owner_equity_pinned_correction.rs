//! Real-PostgreSQL integration tests for #189 / R2-05B pinned owner-equity
//! correction admission (`apply_pinned_owner_equity_correction`).
//!
//! Each test gets a disposable database with all embedded migrations applied,
//! connects through the production `migration_owner`, `app`, and `worker` roles,
//! uses immutable `RawStore` and artifact directories on disk, and exercises
//! zero-GET pinned generation admission, snapshot un-isolation, idempotent
//! replay, fail-closed rejection, and post-artifact crash recovery.

mod common;

use std::collections::BTreeMap;
use std::path::PathBuf;
use std::time::Duration;

use async_trait::async_trait;
use chrono::NaiveDate;
use collectors::owner_equity_v2::{
    OwnerEquityPinnedRawRequest, load_owner_equity_raw_evidence,
    load_pinned_owner_equity_raw_evidence,
};
use common::ScratchDb;
use domain::{
    BatchId, CodeCommit, ContentHash, InstrumentId, OwnerEquityAdmissionPins,
    OwnerEquityGeneration, OwnerEquityUniversePolicy, RetryDisposition, TradingDate, UtcTimestamp,
};
use factor_engine::owner_equity_v2::{
    OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1, OwnerEquityAdmittedCandidate,
    compute_owner_equity_signal_snapshot,
};
use job_queue::owner_equity_v2::{
    AdmittedGenerationDescriptor, OWNER_EQUITY_V2_JOB_SCHEMA_VERSION, OWNER_EQUITY_V2_JOB_TYPE,
    OWNER_EQUITY_V2_MAX_ATTEMPTS, OwnerEquityJobAction, OwnerEquityJobPayload,
    OwnerEquityMaterialization, OwnerEquityPinnedCorrectionOutcome,
    OwnerEquityPinnedCorrectionRequest, OwnerEquityRunOutcome, OwnerEquityWorkFailure,
    OwnerEquityWorkerAdapter, OwnerEquityWorkerError, apply_pinned_owner_equity_correction,
    durable_idempotency_key, process_owner_equity_claim,
};
use job_queue::{JobQueue, QueueConfig};
use market_data::owner_equity_v2::artifact::{
    OwnerEquityArtifactInput, read_owner_equity_artifact, write_owner_equity_artifact,
};
use market_data::owner_equity_v2::{
    DAILY_BARS_PATH, DAILY_BARS_TR_ID, FID_ORG_ADJ_PRC, OWNER_EQUITY_V2_CANDIDATE_VERSION,
    OWNER_EQUITY_V2_CONTRACT_VERSION, OWNER_EQUITY_V2_MARKET, OWNER_EQUITY_V2_PROVIDER_SCOPE,
    OWNER_ONLY_WARNING, OwnerEquityBar, OwnerEquityBarField, OwnerEquityCaptureIdentity,
    OwnerEquityCaptureKind, OwnerEquityCapturePlan, OwnerEquityCorrectionPin,
    OwnerEquityGenerationCandidate, OwnerEquityOverlapConflict, OwnerEquityPinnedCorrectionInput,
    OwnerEquitySourcePins, PRICE_SEMANTICS, REFERENCE_PATH, REFERENCE_TR_ID, RESEARCH_ONLY_WARNING,
    STRICT_PIT_WARNING, VENDOR_SNAPSHOT_WARNING, materialize_owner_equity_pinned_correction,
};
use market_data::storage::{BatchSpec, RawStore};
use market_data::{FetchMode, RawEnvelope, RequestMetadata, ResponseKind};
use serde_json::json;
use sqlx::PgPool;
use sqlx::postgres::PgPoolOptions;
use tempfile::TempDir;
use uuid::Uuid;

const CAPTURE_COMMIT: &str = "0123456789abcdef0123456789abcdef01234567";
const MATERIALIZER_COMMIT: &str = "fedcba9876543210fedcba9876543210fedcba98";
const ENTITLEMENT_REFERENCE: &str = "krx-2026-01";
const REVOKED_ENTITLEMENT_REFERENCE: &str = "krx-2025-revoked";
const MAX_ACTIVE: i32 = 10;
const TARGET_SESSIONS: i32 = 261;
const MINIMUM_SESSIONS: i32 = 121;

struct CorrectionWorld {
    db: ScratchDb,
    owner_pool: PgPool,
    app_pool: PgPool,
    worker_pool: PgPool,
    _raw_dir: TempDir,
    _artifact_dir: TempDir,
    raw_root: PathBuf,
    artifact_root: PathBuf,
}

#[derive(Clone)]
struct SeededSymbol {
    membership_id: Uuid,
    generation_id: Uuid,
    artifact_manifest_sha256: ContentHash,
    candidate: OwnerEquityGenerationCandidate,
}

#[derive(Clone)]
struct CommittedRawBatch {
    raw_batch_id: BatchId,
    raw_manifest_sha256: ContentHash,
    batch_json_sha256: ContentHash,
    raw_file_hashes: BTreeMap<String, ContentHash>,
}

#[derive(Debug, sqlx::FromRow)]
struct AdmissionRow {
    generation_id: Uuid,
    generation: i64,
    observed_sessions: i32,
    first_session: Option<NaiveDate>,
    last_session: Option<NaiveDate>,
    raw_manifest_sha256: String,
    artifact_manifest_sha256: String,
    entitlement_sha256: String,
    capture_code_commit: String,
    materializer_code_commit: String,
}

#[derive(Debug)]
struct PublishedSnapshotSummary {
    as_of_session: NaiveDate,
    row_count: i32,
    signal_code_commit: String,
    rows: Vec<(String, i64, Uuid)>,
}

struct SeededScenario {
    owner: Uuid,
    samsung: SeededSymbol,
    hyundai: SeededSymbol,
    raw_batch: CommittedRawBatch,
    request: OwnerEquityPinnedCorrectionRequest,
}

impl CorrectionWorld {
    async fn create() -> Option<Self> {
        let db = ScratchDb::create().await?;
        let owner_pool = role_pool(&db.role_url("migration_owner"), 4).await;
        let app_pool = role_pool(&db.role_url("app"), 4).await;
        let worker_pool = role_pool(&db.role_url("worker"), 6).await;

        sqlx::query(
            "INSERT INTO public.roles (id, description)
             VALUES ('owner', 'Owner'), ('member', 'Member')
             ON CONFLICT (id) DO NOTHING",
        )
        .execute(&owner_pool)
        .await
        .expect("seed roles");

        let raw_dir = tempfile::tempdir().expect("create raw tempdir");
        let artifact_dir = tempfile::tempdir().expect("create artifact tempdir");
        secure_dir(raw_dir.path());
        secure_dir(artifact_dir.path());
        let raw_root = raw_dir.path().canonicalize().expect("canonical raw root");
        let artifact_root = artifact_dir
            .path()
            .canonicalize()
            .expect("canonical artifact root");

        Some(Self {
            db,
            owner_pool,
            app_pool,
            worker_pool,
            _raw_dir: raw_dir,
            _artifact_dir: artifact_dir,
            raw_root,
            artifact_root,
        })
    }

    async fn teardown(self) {
        self.worker_pool.close().await;
        self.app_pool.close().await;
        self.owner_pool.close().await;
        self.db.drop_db().await;
    }

    async fn seed_owner(&self, tag: &str) -> Uuid {
        let owner_id = Uuid::new_v4();
        let email = format!("pinned-correction-{tag}@lagrange.test");
        sqlx::query(
            "INSERT INTO public.users (id, issuer, subject, email)
             VALUES ($1, 'pinned-correction-test', $2, $3)",
        )
        .bind(owner_id)
        .bind(tag)
        .bind(email)
        .execute(&self.owner_pool)
        .await
        .expect("insert owner user");

        sqlx::query(
            "INSERT INTO public.user_roles (user_id, role_id, granted_by)
             VALUES ($1, 'owner', $1)",
        )
        .bind(owner_id)
        .execute(&self.owner_pool)
        .await
        .expect("grant owner role");

        let mut tx = self
            .owner_pool
            .begin()
            .await
            .expect("owner policy update tx");
        sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
            .bind(owner_id.to_string())
            .execute(&mut *tx)
            .await
            .expect("set actor GUC for policy update");
        sqlx::query(
            "UPDATE public.owner_equity_universe_policies
                SET max_active_instruments = $2,
                    target_observed_sessions = $3,
                    minimum_observed_sessions = $4
              WHERE owner_user_id = $1",
        )
        .bind(owner_id)
        .bind(MAX_ACTIVE)
        .bind(TARGET_SESSIONS)
        .bind(MINIMUM_SESSIONS)
        .execute(&mut *tx)
        .await
        .expect("update owner policy");
        tx.commit().await.expect("commit owner policy");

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
        .bind(active_entitlement_hex())
        .bind(ENTITLEMENT_REFERENCE)
        .bind(owner_id)
        .execute(&self.owner_pool)
        .await
        .expect("seed active entitlement");

        sqlx::query(
            "INSERT INTO public.data_entitlements (
                 id, contract_document_sha256, contract_reference, status,
                 covered_datasets, covered_uses, effective_from, effective_until, managed_by
             ) VALUES (
                 gen_random_uuid(), $1, $2, 'REVOKED',
                 '[\"krx_eod_bars\"]'::jsonb,
                 '[\"dataset\",\"factor\"]'::jsonb,
                 DATE '2026-01-01', DATE '2026-12-31', $3
             )",
        )
        .bind(revoked_entitlement_hex())
        .bind(REVOKED_ENTITLEMENT_REFERENCE)
        .bind(owner_id)
        .execute(&self.owner_pool)
        .await
        .expect("seed revoked entitlement");

        owner_id
    }

    async fn seed_ready_symbol(
        &self,
        owner: Uuid,
        candidate: OwnerEquityGenerationCandidate,
    ) -> SeededSymbol {
        let membership_id = Uuid::new_v4();
        let instrument_id = candidate.instrument_id.to_string();
        let entitlement_sha256 = active_entitlement_hash_str();

        let mut app_tx = self.app_pool.begin().await.expect("seed membership app tx");
        sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
            .bind(owner.to_string())
            .execute(&mut *app_tx)
            .await
            .expect("set actor GUC");
        sqlx::query(
            "INSERT INTO public.owner_equity_memberships (
                 id, owner_user_id, instrument_id, transition_actor_user_id,
                 transition_code_commit, transition_entitlement_sha256
             ) VALUES ($1, $2, $3, $2, $4, $5)",
        )
        .bind(membership_id)
        .bind(owner)
        .bind(&instrument_id)
        .bind(CAPTURE_COMMIT)
        .bind(&entitlement_sha256)
        .execute(&mut *app_tx)
        .await
        .expect("insert REQUESTED membership");
        app_tx.commit().await.expect("commit REQUESTED membership");

        let verified = write_owner_equity_artifact(
            &self.artifact_root,
            OwnerEquityArtifactInput {
                owner_user_id: owner,
                membership_id,
                generation: 1,
                candidate: &candidate,
            },
        )
        .expect("write immutable gen1 artifact");

        let generation_id = Uuid::new_v4();
        let mut wtx = self
            .worker_pool
            .begin()
            .await
            .expect("seed ready symbol worker tx");
        for (from_state, to_state) in [
            ("REQUESTED", "VALIDATING"),
            ("VALIDATING", "BACKFILLING"),
            ("BACKFILLING", "MATERIALIZING"),
        ] {
            sqlx::query(
                "UPDATE public.owner_equity_memberships
                    SET state = $4, transition_actor_user_id = $2,
                        transition_code_commit = $5,
                        transition_entitlement_sha256 = $6,
                        updated_at = now()
                  WHERE id = $1 AND owner_user_id = $2 AND state = $3",
            )
            .bind(membership_id)
            .bind(owner)
            .bind(from_state)
            .bind(to_state)
            .bind(CAPTURE_COMMIT)
            .bind(&entitlement_sha256)
            .execute(&mut *wtx)
            .await
            .expect("transition membership");
        }

        sqlx::query(
            "INSERT INTO public.owner_equity_instrument_generations (
                 id, membership_id, owner_user_id, instrument_id, generation,
                 target_observed_sessions, minimum_observed_sessions, observed_sessions,
                 first_session, last_session
             ) VALUES ($1, $2, $3, $4, 1, $5, $6, $7, $8, $9)",
        )
        .bind(generation_id)
        .bind(membership_id)
        .bind(owner)
        .bind(&instrument_id)
        .bind(TARGET_SESSIONS)
        .bind(MINIMUM_SESSIONS)
        .bind(i32::try_from(verified.candidate.observed_sessions).expect("observed"))
        .bind(verified.candidate.first_observed_date.as_naive_date())
        .bind(verified.candidate.last_observed_date.as_naive_date())
        .execute(&mut *wtx)
        .await
        .expect("insert gen1 row");

        sqlx::query(
            "INSERT INTO public.owner_equity_generation_admissions (
                 generation_id, owner_user_id, membership_id, instrument_id, generation,
                 raw_manifest_sha256, artifact_manifest_sha256, entitlement_sha256,
                 capture_code_commit, materializer_code_commit
             ) VALUES ($1, $2, $3, $4, 1, $5, $6, $7, $8, $9)",
        )
        .bind(generation_id)
        .bind(owner)
        .bind(membership_id)
        .bind(&instrument_id)
        .bind(verified.candidate.source_pins.raw_manifest_sha256.as_str())
        .bind(verified.manifest_sha256.as_str())
        .bind(verified.candidate.source_pins.entitlement_sha256.as_str())
        .bind(verified.candidate.source_pins.capture_code_commit.as_str())
        .bind(
            verified
                .candidate
                .source_pins
                .materializer_code_commit
                .as_str(),
        )
        .execute(&mut *wtx)
        .await
        .expect("insert gen1 admission");

        sqlx::query(
            "UPDATE public.owner_equity_memberships
                SET state = 'READY', transition_actor_user_id = $2,
                    transition_code_commit = $3,
                    transition_entitlement_sha256 = $4,
                    updated_at = now()
              WHERE id = $1 AND owner_user_id = $2 AND state = 'MATERIALIZING'",
        )
        .bind(membership_id)
        .bind(owner)
        .bind(CAPTURE_COMMIT)
        .bind(&entitlement_sha256)
        .execute(&mut *wtx)
        .await
        .expect("mark membership READY");

        wtx.commit().await.expect("commit ready symbol");

        SeededSymbol {
            membership_id,
            generation_id,
            artifact_manifest_sha256: verified.manifest_sha256,
            candidate: verified.candidate,
        }
    }

    async fn enqueue_incremental_job(
        &self,
        owner: Uuid,
        symbol: &SeededSymbol,
        expected_generation: u64,
        requested_through: TradingDate,
        key: &str,
    ) {
        let payload = OwnerEquityJobPayload {
            schema_version: OWNER_EQUITY_V2_JOB_SCHEMA_VERSION,
            action: OwnerEquityJobAction::Incremental,
            membership_id: symbol.membership_id,
            instrument_id: symbol.candidate.instrument_id.to_string(),
            expected_generation: Some(expected_generation),
            request_body_sha256: "a".repeat(64),
            requested_through,
            max_active_instruments: u32::try_from(MAX_ACTIVE).expect("max active"),
            target_observed_sessions: u32::try_from(TARGET_SESSIONS).expect("target"),
            minimum_observed_sessions: u32::try_from(MINIMUM_SESSIONS).expect("min"),
            code_commit: CAPTURE_COMMIT.to_owned(),
            entitlement_reference: ENTITLEMENT_REFERENCE.to_owned(),
            entitlement_sha256: active_entitlement_hash_str(),
        };
        payload.validate().expect("valid incremental payload");
        let queue_key = durable_idempotency_key(key).expect("durable key");

        let mut tx = self.app_pool.begin().await.expect("enqueue incremental tx");
        sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
            .bind(owner.to_string())
            .execute(&mut *tx)
            .await
            .expect("set actor GUC for incremental");
        sqlx::query(
            "INSERT INTO public.jobs (
                 id, owner_user_id, job_type, status, priority, idempotency_key,
                 payload_json, max_attempts
             ) VALUES ($1, $2, $3, 'QUEUED', 20, $4, $5, $6)",
        )
        .bind(Uuid::new_v4())
        .bind(owner)
        .bind(OWNER_EQUITY_V2_JOB_TYPE)
        .bind(queue_key)
        .bind(serde_json::to_value(&payload).expect("serialize payload"))
        .bind(OWNER_EQUITY_V2_MAX_ATTEMPTS)
        .execute(&mut *tx)
        .await
        .expect("insert incremental job");
        tx.commit().await.expect("commit incremental job");
    }

    async fn fail_incremental_overlap(
        &self,
        owner: Uuid,
        symbol: &SeededSymbol,
        requested_through: TradingDate,
        conflict_session: TradingDate,
        key: &str,
    ) {
        self.enqueue_incremental_job(owner, symbol, 2, requested_through, key)
            .await;
        let queue = JobQueue::new(
            self.worker_pool.clone(),
            None,
            QueueConfig {
                lease: Duration::from_secs(10),
                backoff_base: Duration::from_millis(1),
            },
        );
        let claim = queue
            .claim_next_for("pinned-correction-test-worker", OWNER_EQUITY_V2_JOB_TYPE)
            .await
            .expect("claim incremental job")
            .expect("incremental job exists");
        let adapter = OverlapRejectingAdapter {
            artifact_root: self.artifact_root.clone(),
            conflict_session,
        };
        let outcome = process_owner_equity_claim(&self.worker_pool, &queue, &claim, &adapter)
            .await
            .expect("settle overlap conflict failure");
        assert_eq!(outcome, OwnerEquityRunOutcome::Failed);
    }

    async fn publish_snapshot_for(
        &self,
        owner: Uuid,
        as_of: TradingDate,
        symbols: &[&SeededSymbol],
    ) -> Uuid {
        let inputs = symbols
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
                    OwnerEquityGeneration::new(1).expect("gen 1"),
                    pins,
                )
            })
            .collect::<Vec<_>>();
        let snapshot = compute_owner_equity_signal_snapshot(&inputs, as_of)
            .expect("compute initial isolated snapshot");
        let by_instrument = symbols
            .iter()
            .map(|entry| (entry.candidate.instrument_id.to_string(), *entry))
            .collect::<BTreeMap<_, _>>();

        let snapshot_id = Uuid::new_v4();
        let mut tx = self
            .worker_pool
            .begin()
            .await
            .expect("publish initial snapshot tx");
        sqlx::query(
            "INSERT INTO public.owner_equity_signal_snapshots (
                 id, owner_user_id, as_of_session, universe_sha256,
                 row_count, signal_code_commit, factor_version
             ) VALUES ($1, $2, $3, $4, $5, $6, $7)",
        )
        .bind(snapshot_id)
        .bind(owner)
        .bind(snapshot.as_of.as_naive_date())
        .bind(snapshot.universe_sha256.as_str())
        .bind(i32::try_from(snapshot.rows.len()).expect("row count"))
        .bind(CAPTURE_COMMIT)
        .bind(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1)
        .execute(&mut *tx)
        .await
        .expect("insert initial snapshot header");

        for row in &snapshot.rows {
            let instrument = row.instrument_id.to_string();
            let entry = by_instrument
                .get(&instrument)
                .expect("seeded symbol exists");
            sqlx::query(
                "INSERT INTO public.owner_equity_signal_snapshot_rows (
                     snapshot_id, owner_user_id, instrument_id, membership_id,
                     generation_id, generation, rank, signals_json, display_name
                 ) VALUES ($1, $2, $3, $4, $5, 1, $6, $7, $8)",
            )
            .bind(snapshot_id)
            .bind(owner)
            .bind(&instrument)
            .bind(entry.membership_id)
            .bind(entry.generation_id)
            .bind(i32::try_from(row.rank).expect("rank"))
            .bind(serde_json::to_value(row).expect("serialize row"))
            .bind(entry.candidate.display_name.as_deref())
            .execute(&mut *tx)
            .await
            .expect("insert initial snapshot row");
        }

        sqlx::query(
            "UPDATE public.owner_equity_signal_snapshots
                SET published_at = now()
              WHERE id = $1 AND owner_user_id = $2 AND published_at IS NULL",
        )
        .bind(snapshot_id)
        .bind(owner)
        .execute(&mut *tx)
        .await
        .expect("publish initial snapshot");
        tx.commit().await.expect("commit initial snapshot");
        snapshot_id
    }

    fn commit_raw_incremental(
        &self,
        instrument_id: &str,
        display_name: &str,
        requested_start: TradingDate,
        requested_end: TradingDate,
        bars: &[OwnerEquityBar],
    ) -> CommittedRawBatch {
        let policy = OwnerEquityUniversePolicy::new(
            u32::try_from(MAX_ACTIVE).expect("max active"),
            u32::try_from(TARGET_SESSIONS).expect("target"),
            u32::try_from(MINIMUM_SESSIONS).expect("min"),
        )
        .expect("valid policy");
        let plan = OwnerEquityCapturePlan::build(
            instrument_id,
            policy,
            OwnerEquityCaptureKind::Incremental,
            requested_start,
            requested_end,
        )
        .expect("valid incremental plan");
        assert_eq!(plan.windows.len(), 1);
        let raw_identity = OwnerEquityCaptureIdentity::new(
            plan,
            ENTITLEMENT_REFERENCE.to_owned(),
            active_entitlement_hash(),
            CodeCommit::parse(CAPTURE_COMMIT).expect("capture commit"),
        )
        .expect("valid capture identity");
        let window = &raw_identity.plan.windows[0];
        let symbol = raw_identity.plan.instrument_id.symbol().to_owned();
        let batch_id = raw_identity.batch_id().expect("batch id");
        let retrieved_at =
            UtcTimestamp::parse_rfc3339("2026-12-16T08:00:00Z").expect("retrieved_at");

        let reference_bytes = serde_json::to_vec(&json!({
            "rt_cd": "0",
            "output": { "stck_shrn_iscd": symbol }
        }))
        .expect("serialize reference");
        let reference_envelope = RawEnvelope::new(
            batch_id,
            ResponseKind::Reference,
            format!("reference-{symbol}-page-01.json"),
            reference_bytes,
            retrieved_at,
            RequestMetadata {
                endpoint: REFERENCE_PATH.to_owned(),
                query: vec![
                    ("FID_COND_MRKT_DIV_CODE".to_owned(), "J".to_owned()),
                    ("FID_INPUT_ISCD".to_owned(), symbol.clone()),
                ],
                headers: kis_redacted_headers(REFERENCE_TR_ID),
                mode: FetchMode::Credentialed,
            },
        );

        let output2 = bars
            .iter()
            .rev()
            .map(|bar| {
                json!({
                    "stck_bsop_date": bar.session_date.to_iso().replace('-', ""),
                    "stck_oprc": bar.open.to_string(),
                    "stck_hgpr": bar.high.to_string(),
                    "stck_lwpr": bar.low.to_string(),
                    "stck_clpr": bar.close.to_string(),
                    "acml_vol": bar.volume.to_string(),
                })
            })
            .collect::<Vec<_>>();
        let daily_bytes = serde_json::to_vec(&json!({
            "rt_cd": "0",
            "output1": {
                "stck_shrn_iscd": symbol,
                "hts_kor_isnm": display_name,
            },
            "output2": output2,
        }))
        .expect("serialize daily bars");
        let daily_envelope = RawEnvelope::new(
            batch_id,
            ResponseKind::Bars,
            format!(
                "daily-bars-window-{:04}-{symbol}-page-01.json",
                window.sequence
            ),
            daily_bytes,
            retrieved_at,
            RequestMetadata {
                endpoint: DAILY_BARS_PATH.to_owned(),
                query: vec![
                    ("FID_COND_MRKT_DIV_CODE".to_owned(), "J".to_owned()),
                    ("FID_INPUT_ISCD".to_owned(), symbol),
                    (
                        "FID_INPUT_DATE_1".to_owned(),
                        window.start.to_iso().replace('-', ""),
                    ),
                    (
                        "FID_INPUT_DATE_2".to_owned(),
                        window.end.to_iso().replace('-', ""),
                    ),
                    ("FID_PERIOD_DIV_CODE".to_owned(), "D".to_owned()),
                    ("FID_ORG_ADJ_PRC".to_owned(), FID_ORG_ADJ_PRC.to_owned()),
                ],
                headers: kis_redacted_headers(DAILY_BARS_TR_ID),
                mode: FetchMode::Credentialed,
            },
        );

        let store = RawStore::new(&self.raw_root);
        let spec = BatchSpec {
            provider: OWNER_EQUITY_V2_PROVIDER_SCOPE,
            market: OWNER_EQUITY_V2_MARKET,
            date: &raw_identity.plan.requested_start,
            batch_id,
            entitlement_reference: Some(ENTITLEMENT_REFERENCE),
            mode: FetchMode::Credentialed,
        };
        let entry = store
            .store_batch(&spec, &[reference_envelope, daily_envelope])
            .expect("commit synthetic raw batch");
        let committed = load_owner_equity_raw_evidence(&store, &raw_identity, &entry)
            .expect("read back committed raw evidence");
        let raw_file_hashes = committed
            .files
            .iter()
            .map(|file| (file.file_name.clone(), file.content_hash.clone()))
            .collect::<BTreeMap<_, _>>();
        CommittedRawBatch {
            raw_batch_id: committed.batch_id,
            raw_manifest_sha256: committed.raw_manifest_sha256,
            batch_json_sha256: committed.batch_json_sha256,
            raw_file_hashes,
        }
    }

    async fn seed_isolated_two_symbol_scenario(&self, tag: &str) -> SeededScenario {
        let owner = self.seed_owner(tag).await;
        let oct06 = TradingDate::parse("2026-10-06").expect("oct06");
        let dec15 = TradingDate::parse("2026-12-15").expect("dec15");
        let dec16 = TradingDate::parse("2026-12-16").expect("dec16");

        let samsung_gen1 = build_samsung_gen1_candidate(oct06);
        let hyundai_gen1 = build_hyundai_gen1_candidate(oct06, dec15);

        let samsung = self.seed_ready_symbol(owner, samsung_gen1).await;
        let hyundai = self.seed_ready_symbol(owner, hyundai_gen1).await;

        self.fail_incremental_overlap(owner, &samsung, dec15, oct06, &format!("overlap-{tag}"))
            .await;

        // Publish 1-row snapshot for [005380.KRX] at 2026-12-15 (proving 005930.KRX is isolated).
        self.publish_snapshot_for(owner, dec15, &[&hyundai]).await;

        let raw_bars = build_samsung_raw_incremental_bars(oct06, dec16);
        let raw_batch =
            self.commit_raw_incremental("005930.KRX", "삼성전자", oct06, dec16, &raw_bars);

        let request = OwnerEquityPinnedCorrectionRequest {
            owner_user_id: owner,
            membership_id: samsung.membership_id,
            instrument_id: InstrumentId::parse("005930.KRX").expect("samsung id"),
            prior_generation: 1,
            prior_artifact_manifest_sha256: samsung.artifact_manifest_sha256.clone(),
            raw_capture_kind: OwnerEquityCaptureKind::Incremental,
            raw_requested_start: oct06,
            raw_requested_end: dec16,
            raw_batch_id: raw_batch.raw_batch_id,
            raw_manifest_sha256: raw_batch.raw_manifest_sha256.clone(),
            batch_json_sha256: raw_batch.batch_json_sha256.clone(),
            raw_file_hashes: raw_batch.raw_file_hashes.clone(),
            capture_code_commit: CodeCommit::parse(CAPTURE_COMMIT).expect("capture commit"),
            capture_entitlement_reference: ENTITLEMENT_REFERENCE.to_owned(),
            capture_entitlement_sha256: active_entitlement_hash(),
            materializer_code_commit: CodeCommit::parse(MATERIALIZER_COMMIT)
                .expect("materializer commit"),
            active_entitlement_reference: ENTITLEMENT_REFERENCE.to_owned(),
            active_entitlement_sha256: active_entitlement_hash(),
            target_through: dec15,
            authorized_conflicts: vec![OwnerEquityOverlapConflict {
                session_date: oct06,
                changed_fields: vec![OwnerEquityBarField::Close],
            }],
        };

        SeededScenario {
            owner,
            samsung,
            hyundai,
            raw_batch,
            request,
        }
    }

    async fn generation_count(&self, owner: Uuid) -> i64 {
        sqlx::query_scalar(
            "SELECT count(*) FROM public.owner_equity_instrument_generations
             WHERE owner_user_id = $1",
        )
        .bind(owner)
        .fetch_one(&self.worker_pool)
        .await
        .expect("count generations")
    }

    async fn snapshot_count(&self, owner: Uuid) -> i64 {
        sqlx::query_scalar(
            "SELECT count(*) FROM public.owner_equity_signal_snapshots
             WHERE owner_user_id = $1",
        )
        .bind(owner)
        .fetch_one(&self.worker_pool)
        .await
        .expect("count snapshots")
    }

    async fn read_membership_state(&self, owner: Uuid, membership_id: Uuid) -> String {
        sqlx::query_scalar(
            "SELECT state FROM public.owner_equity_memberships
             WHERE owner_user_id = $1 AND id = $2",
        )
        .bind(owner)
        .bind(membership_id)
        .fetch_one(&self.worker_pool)
        .await
        .expect("read membership state")
    }

    async fn read_admission_row(
        &self,
        owner: Uuid,
        membership_id: Uuid,
        generation: i64,
    ) -> AdmissionRow {
        sqlx::query_as(
            "SELECT g.id AS generation_id, g.generation, g.observed_sessions,
                    g.first_session, g.last_session,
                    a.raw_manifest_sha256, a.artifact_manifest_sha256,
                    a.entitlement_sha256, a.capture_code_commit,
                    a.materializer_code_commit
             FROM public.owner_equity_instrument_generations AS g
             JOIN public.owner_equity_generation_admissions AS a
               ON a.generation_id = g.id
              AND a.owner_user_id = g.owner_user_id
              AND a.membership_id = g.membership_id
              AND a.instrument_id = g.instrument_id
              AND a.generation = g.generation
             WHERE g.owner_user_id = $1
               AND g.membership_id = $2
               AND g.generation = $3",
        )
        .bind(owner)
        .bind(membership_id)
        .bind(generation)
        .fetch_one(&self.worker_pool)
        .await
        .expect("read admission row")
    }

    async fn latest_published_snapshot(&self, owner: Uuid) -> PublishedSnapshotSummary {
        let (snapshot_id, as_of_session, row_count, signal_code_commit): (
            Uuid,
            NaiveDate,
            i32,
            String,
        ) = sqlx::query_as(
            "SELECT id, as_of_session, row_count, signal_code_commit
             FROM public.owner_equity_signal_snapshots
             WHERE owner_user_id = $1 AND published_at IS NOT NULL
             ORDER BY published_at DESC, id DESC
             LIMIT 1",
        )
        .bind(owner)
        .fetch_one(&self.worker_pool)
        .await
        .expect("read latest published snapshot");

        let rows: Vec<(String, i64, Uuid)> = sqlx::query_as(
            "SELECT instrument_id, generation, generation_id
             FROM public.owner_equity_signal_snapshot_rows
             WHERE owner_user_id = $1 AND snapshot_id = $2
             ORDER BY instrument_id",
        )
        .bind(owner)
        .bind(snapshot_id)
        .fetch_all(&self.worker_pool)
        .await
        .expect("read latest snapshot rows");

        PublishedSnapshotSummary {
            as_of_session,
            row_count,
            signal_code_commit,
            rows,
        }
    }
}

struct OverlapRejectingAdapter {
    artifact_root: PathBuf,
    conflict_session: TradingDate,
}

#[async_trait]
impl OwnerEquityWorkerAdapter for OverlapRejectingAdapter {
    async fn validate(
        &self,
        _payload: &OwnerEquityJobPayload,
    ) -> Result<(), OwnerEquityWorkFailure> {
        Ok(())
    }

    async fn backfill(
        &self,
        _payload: &OwnerEquityJobPayload,
    ) -> Result<(), OwnerEquityWorkFailure> {
        Ok(())
    }

    async fn materialize(
        &self,
        _payload: &OwnerEquityJobPayload,
    ) -> Result<OwnerEquityMaterialization, OwnerEquityWorkFailure> {
        Err(OwnerEquityWorkFailure::incremental_overlap_changed(
            OwnerEquityOverlapConflict {
                session_date: self.conflict_session,
                changed_fields: vec![OwnerEquityBarField::Close],
            },
        ))
    }

    async fn load_admitted_candidate(
        &self,
        descriptor: &AdmittedGenerationDescriptor,
    ) -> Result<OwnerEquityGenerationCandidate, OwnerEquityWorkFailure> {
        let hash = ContentHash::parse(&descriptor.artifact_manifest_sha256).map_err(|_| {
            OwnerEquityWorkFailure::new("ARTIFACT_PIN_INVALID", RetryDisposition::Terminal)
                .expect("code")
        })?;
        read_owner_equity_artifact(&self.artifact_root, &hash)
            .map(|verified| verified.candidate)
            .map_err(|_| {
                OwnerEquityWorkFailure::new("ARTIFACT_MISSING", RetryDisposition::Terminal)
                    .expect("code")
            })
    }
}

async fn role_pool(url: &str, max_connections: u32) -> PgPool {
    PgPoolOptions::new()
        .max_connections(max_connections)
        .acquire_timeout(Duration::from_secs(15))
        .connect(url)
        .await
        .expect("connect role pool")
}

fn secure_dir(path: &std::path::Path) {
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o750))
            .expect("set secure dir mode");
    }
}

fn active_entitlement_hex() -> String {
    "d".repeat(64)
}

fn active_entitlement_hash_str() -> String {
    format!("sha256:{}", active_entitlement_hex())
}

fn active_entitlement_hash() -> ContentHash {
    ContentHash::parse(&active_entitlement_hash_str()).expect("active entitlement hash")
}

fn revoked_entitlement_hex() -> String {
    "e".repeat(64)
}

fn revoked_entitlement_hash() -> ContentHash {
    ContentHash::parse(&format!("sha256:{}", revoked_entitlement_hex()))
        .expect("revoked entitlement hash")
}

fn kis_redacted_headers(tr_id: &str) -> Vec<(String, String)> {
    vec![
        ("authorization".to_owned(), "[REDACTED]".to_owned()),
        ("appkey".to_owned(), "[REDACTED]".to_owned()),
        ("appsecret".to_owned(), "[REDACTED]".to_owned()),
        ("tr_id".to_owned(), tr_id.to_owned()),
        ("tr_cont".to_owned(), String::new()),
    ]
}

fn build_samsung_gen1_candidate(oct06: TradingDate) -> OwnerEquityGenerationCandidate {
    let start = oct06.checked_add_days(-124).expect("125-day window start");
    let mut bars = Vec::with_capacity(125);
    for offset in 0..124_u64 {
        let date = start
            .checked_add_days(i64::try_from(offset).expect("offset"))
            .expect("bar date");
        let close = 200_000 + offset * 500;
        bars.push(OwnerEquityBar {
            session_date: date,
            open: close,
            high: close + 1_000,
            low: close - 1_000,
            close,
            volume: 100_000,
        });
    }
    bars.push(OwnerEquityBar {
        session_date: oct06,
        open: 272_500,
        high: 274_000,
        low: 271_000,
        close: 273_000,
        volume: 100_000,
    });
    build_initial_candidate("005930.KRX", "삼성전자", start, oct06, bars)
}

fn build_samsung_raw_incremental_bars(
    oct06: TradingDate,
    dec16: TradingDate,
) -> Vec<OwnerEquityBar> {
    let mut bars = vec![OwnerEquityBar {
        session_date: oct06,
        open: 272_500,
        high: 274_000,
        low: 271_000,
        close: 272_000,
        volume: 100_000,
    }];
    let mut offset = 1_u64;
    loop {
        let date = oct06
            .checked_add_days(i64::try_from(offset).expect("offset"))
            .expect("raw bar date");
        if date > dec16 {
            break;
        }
        let close = 272_000 + offset * 200;
        bars.push(OwnerEquityBar {
            session_date: date,
            open: close,
            high: close + 1_000,
            low: close - 1_000,
            close,
            volume: 100_000,
        });
        offset += 1;
    }
    bars
}

fn build_hyundai_gen1_candidate(
    oct06: TradingDate,
    dec15: TradingDate,
) -> OwnerEquityGenerationCandidate {
    let start = oct06.checked_add_days(-124).expect("hyundai start");
    let mut bars = Vec::new();
    let mut offset = 0_u64;
    loop {
        let date = start
            .checked_add_days(i64::try_from(offset).expect("offset"))
            .expect("hyundai bar date");
        if date > dec15 {
            break;
        }
        let close = 150_000 + offset * 300;
        bars.push(OwnerEquityBar {
            session_date: date,
            open: close,
            high: close + 1_000,
            low: close - 1_000,
            close,
            volume: 120_000,
        });
        offset += 1;
    }
    build_initial_candidate("005380.KRX", "현대차", start, dec15, bars)
}

fn build_initial_candidate(
    instrument_id: &str,
    display_name: &str,
    requested_start: TradingDate,
    requested_end: TradingDate,
    bars: Vec<OwnerEquityBar>,
) -> OwnerEquityGenerationCandidate {
    let code_commit = CodeCommit::parse(CAPTURE_COMMIT).expect("capture commit");
    let first_observed_date = bars.first().expect("first bar").session_date;
    let last_observed_date = bars.last().expect("last bar").session_date;
    let observed_sessions = u32::try_from(bars.len()).expect("observed count");
    OwnerEquityGenerationCandidate {
        candidate_version: OWNER_EQUITY_V2_CANDIDATE_VERSION.to_owned(),
        contract_version: OWNER_EQUITY_V2_CONTRACT_VERSION.to_owned(),
        capture_kind: OwnerEquityCaptureKind::Initial,
        instrument_id: InstrumentId::parse(instrument_id).expect("instrument"),
        display_name: Some(display_name.to_owned()),
        requested_start,
        requested_end,
        target_observed_sessions: u32::try_from(TARGET_SESSIONS).expect("target"),
        minimum_observed_sessions: u32::try_from(MINIMUM_SESSIONS).expect("min"),
        observed_sessions,
        first_observed_date,
        last_observed_date,
        bars,
        source_pins: OwnerEquitySourcePins {
            capture_identity_sha256: ContentHash::from_bytes(
                format!("identity:{instrument_id}:1:{requested_end}").as_bytes(),
            ),
            raw_batch_id: BatchId::from_uuid(Uuid::new_v4()),
            raw_manifest_sha256: ContentHash::from_bytes(
                format!("raw:{instrument_id}:1:{requested_end}").as_bytes(),
            ),
            batch_json_sha256: ContentHash::from_bytes(
                format!("batch:{instrument_id}:1:{requested_end}").as_bytes(),
            ),
            entitlement_reference: ENTITLEMENT_REFERENCE.to_owned(),
            entitlement_sha256: active_entitlement_hash(),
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

#[tokio::test]
async fn pinned_correction_admits_gen2_preserves_gen1_and_unisolates_symbol() {
    let Some(world) = CorrectionWorld::create().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let scenario = world.seed_isolated_two_symbol_scenario("admit").await;
    let oct06 = TradingDate::parse("2026-10-06").expect("oct06");
    let dec15 = TradingDate::parse("2026-12-15").expect("dec15");
    let dec16 = TradingDate::parse("2026-12-16").expect("dec16");

    // Pre-condition: snapshot has only [005380.KRX] at 2026-12-15 (005930.KRX isolated).
    let before_snapshot = world.latest_published_snapshot(scenario.owner).await;
    assert_eq!(before_snapshot.as_of_session, dec15.as_naive_date());
    assert_eq!(before_snapshot.row_count, 1);
    assert_eq!(before_snapshot.rows.len(), 1);
    assert_eq!(before_snapshot.rows[0].0, "005380.KRX");
    assert_eq!(world.generation_count(scenario.owner).await, 2);
    assert_eq!(world.snapshot_count(scenario.owner).await, 1);

    let outcome = apply_pinned_owner_equity_correction(
        &world.worker_pool,
        &world.raw_root,
        &world.artifact_root,
        &scenario.request,
    )
    .await
    .expect("apply pinned correction");

    let gen2_manifest_sha256 = match outcome {
        OwnerEquityPinnedCorrectionOutcome::Applied {
            generation,
            artifact_manifest_sha256,
            snapshot_as_of,
            snapshot_row_count,
        } => {
            assert_eq!(generation, 2);
            assert_eq!(snapshot_as_of, dec15);
            assert_eq!(snapshot_row_count, 2);
            artifact_manifest_sha256
        }
        other => panic!("expected Applied outcome, got {other:?}"),
    };
    assert_ne!(
        gen2_manifest_sha256,
        scenario.samsung.artifact_manifest_sha256
    );

    // (a) Gen1 artifact on disk and gen1 DB row remain untouched and readable.
    let gen1_disk = read_owner_equity_artifact(
        &world.artifact_root,
        &scenario.samsung.artifact_manifest_sha256,
    )
    .expect("gen1 artifact remains untouched and readable");
    assert_eq!(gen1_disk.generation, 1);
    assert_eq!(gen1_disk.candidate.last_observed_date, oct06);
    assert_eq!(
        gen1_disk
            .candidate
            .bars
            .iter()
            .find(|bar| bar.session_date == oct06)
            .expect("gen1 oct06 bar")
            .close,
        273_000
    );
    let gen1_db = world
        .read_admission_row(scenario.owner, scenario.samsung.membership_id, 1)
        .await;
    let jun04 = oct06.checked_add_days(-124).expect("jun04");
    assert_eq!(gen1_db.generation_id, scenario.samsung.generation_id);
    assert_eq!(gen1_db.observed_sessions, 125);
    assert_eq!(gen1_db.first_session, Some(jun04.as_naive_date()));
    assert_eq!(gen1_db.last_session, Some(oct06.as_naive_date()));
    assert_eq!(
        gen1_db.artifact_manifest_sha256,
        scenario.samsung.artifact_manifest_sha256.as_str()
    );

    // (b) Gen2 artifact has corrected close, truncated unsettled tail, correction pin,
    // and independent capture_code_commit vs materializer_code_commit.
    let gen2_disk = read_owner_equity_artifact(&world.artifact_root, &gen2_manifest_sha256)
        .expect("gen2 artifact is readable");
    assert_eq!(gen2_disk.generation, 2);
    assert_eq!(gen2_disk.owner_user_id, scenario.owner);
    assert_eq!(gen2_disk.membership_id, scenario.samsung.membership_id);
    assert_eq!(
        gen2_disk.candidate.capture_kind,
        OwnerEquityCaptureKind::PinnedCorrection
    );
    assert_eq!(gen2_disk.candidate.last_observed_date, dec15);
    assert!(
        !gen2_disk
            .candidate
            .bars
            .iter()
            .any(|bar| bar.session_date == dec16),
        "unsettled 2026-12-16 tail must be truncated"
    );
    assert_eq!(
        gen2_disk
            .candidate
            .bars
            .iter()
            .find(|bar| bar.session_date == oct06)
            .expect("gen2 oct06 bar")
            .close,
        272_000
    );
    assert_eq!(
        gen2_disk.candidate.source_pins.correction,
        Some(OwnerEquityCorrectionPin {
            target_through: dec15,
            raw_requested_end: dec16,
            authorized_conflicts: vec![OwnerEquityOverlapConflict {
                session_date: oct06,
                changed_fields: vec![OwnerEquityBarField::Close],
            }],
        })
    );
    assert_eq!(
        gen2_disk.candidate.source_pins.capture_code_commit.as_str(),
        CAPTURE_COMMIT
    );
    assert_eq!(
        gen2_disk
            .candidate
            .source_pins
            .materializer_code_commit
            .as_str(),
        MATERIALIZER_COMMIT
    );
    assert_eq!(
        gen2_disk
            .candidate
            .source_pins
            .prior_artifact_manifest_sha256,
        Some(scenario.samsung.artifact_manifest_sha256.clone())
    );

    let gen2_db = world
        .read_admission_row(scenario.owner, scenario.samsung.membership_id, 2)
        .await;
    assert_eq!(gen2_db.generation, 2);
    assert_eq!(gen2_db.first_session, Some(jun04.as_naive_date()));
    assert_eq!(gen2_db.last_session, Some(dec15.as_naive_date()));
    assert_eq!(gen2_db.observed_sessions, 195);
    assert_eq!(
        gen2_db.raw_manifest_sha256,
        scenario.raw_batch.raw_manifest_sha256.as_str()
    );
    assert_eq!(
        gen2_db.artifact_manifest_sha256,
        gen2_manifest_sha256.as_str()
    );
    assert_eq!(gen2_db.entitlement_sha256, active_entitlement_hash_str());
    assert_eq!(gen2_db.capture_code_commit, CAPTURE_COMMIT);
    assert_eq!(gen2_db.materializer_code_commit, MATERIALIZER_COMMIT);
    assert_eq!(
        world
            .read_membership_state(scenario.owner, scenario.samsung.membership_id)
            .await,
        "READY"
    );

    // (c) Published snapshot now includes BOTH 005380.KRX (gen1) and 005930.KRX (gen2) at 2026-12-15.
    let after_snapshot = world.latest_published_snapshot(scenario.owner).await;
    assert_eq!(after_snapshot.as_of_session, dec15.as_naive_date());
    assert_eq!(after_snapshot.row_count, 2);
    assert_eq!(after_snapshot.signal_code_commit, MATERIALIZER_COMMIT);
    assert_eq!(
        after_snapshot.rows,
        vec![
            ("005380.KRX".to_owned(), 1, scenario.hyundai.generation_id),
            ("005930.KRX".to_owned(), 2, gen2_db.generation_id),
        ]
    );
    assert_eq!(world.generation_count(scenario.owner).await, 3);
    assert_eq!(world.snapshot_count(scenario.owner).await, 2);

    // (d) Exact replay returns Replayed with 0 new generations and 0 new snapshots.
    let replay = apply_pinned_owner_equity_correction(
        &world.worker_pool,
        &world.raw_root,
        &world.artifact_root,
        &scenario.request,
    )
    .await
    .expect("idempotent replay succeeds");
    assert_eq!(
        replay,
        OwnerEquityPinnedCorrectionOutcome::Replayed {
            generation: 2,
            artifact_manifest_sha256: gen2_manifest_sha256,
        }
    );
    assert_eq!(world.generation_count(scenario.owner).await, 3);
    assert_eq!(world.snapshot_count(scenario.owner).await, 2);

    // (e) Mismatched replay against already-admitted gen2 fails with StaleGeneration
    // and writes zero orphan artifact directories to disk.
    let artifact_dir_count = || {
        std::fs::read_dir(world.artifact_root.join("owner-equity-v2"))
            .expect("read artifact base")
            .count()
    };
    let artifact_dirs_before = artifact_dir_count();
    let mut mismatched_replay = scenario.request.clone();
    mismatched_replay.materializer_code_commit =
        CodeCommit::parse("ffffffffffffffffffffffffffffffffffffffff").expect("alt commit");
    assert_eq!(
        apply_pinned_owner_equity_correction(
            &world.worker_pool,
            &world.raw_root,
            &world.artifact_root,
            &mismatched_replay,
        )
        .await,
        Err(OwnerEquityWorkerError::StaleGeneration)
    );
    assert_eq!(artifact_dir_count(), artifact_dirs_before);
    assert_eq!(world.generation_count(scenario.owner).await, 3);
    assert_eq!(world.snapshot_count(scenario.owner).await, 2);

    world.teardown().await;
}

#[tokio::test]
async fn pinned_correction_rejects_unapproved_conflict_unused_approval_bad_pins_and_active_job() {
    let Some(world) = CorrectionWorld::create().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let scenario = world.seed_isolated_two_symbol_scenario("reject").await;
    let oct05 = TradingDate::parse("2026-10-05").expect("oct05");
    let oct06 = TradingDate::parse("2026-10-06").expect("oct06");
    let dec15 = TradingDate::parse("2026-12-15").expect("dec15");

    let assert_unchanged = || async {
        assert_eq!(world.generation_count(scenario.owner).await, 2);
        assert_eq!(world.snapshot_count(scenario.owner).await, 1);
    };

    // (a) Unapproved field changed: empty approvals, or wrong field approved.
    let mut no_approval = scenario.request.clone();
    no_approval.authorized_conflicts.clear();
    assert_eq!(
        apply_pinned_owner_equity_correction(
            &world.worker_pool,
            &world.raw_root,
            &world.artifact_root,
            &no_approval,
        )
        .await,
        Err(OwnerEquityWorkerError::EvidenceMismatch)
    );
    assert_unchanged().await;

    let mut wrong_field = scenario.request.clone();
    wrong_field.authorized_conflicts = vec![OwnerEquityOverlapConflict {
        session_date: oct06,
        changed_fields: vec![OwnerEquityBarField::High],
    }];
    assert_eq!(
        apply_pinned_owner_equity_correction(
            &world.worker_pool,
            &world.raw_root,
            &world.artifact_root,
            &wrong_field,
        )
        .await,
        Err(OwnerEquityWorkerError::EvidenceMismatch)
    );
    assert_unchanged().await;

    // (b) Approved field did not change (over-broad approval).
    let mut unused_field = scenario.request.clone();
    unused_field.authorized_conflicts = vec![OwnerEquityOverlapConflict {
        session_date: oct06,
        changed_fields: vec![OwnerEquityBarField::Close, OwnerEquityBarField::Volume],
    }];
    assert_eq!(
        apply_pinned_owner_equity_correction(
            &world.worker_pool,
            &world.raw_root,
            &world.artifact_root,
            &unused_field,
        )
        .await,
        Err(OwnerEquityWorkerError::EvidenceMismatch)
    );
    assert_unchanged().await;

    let mut unused_date = scenario.request.clone();
    unused_date.authorized_conflicts = vec![
        OwnerEquityOverlapConflict {
            session_date: oct05,
            changed_fields: vec![OwnerEquityBarField::Close],
        },
        OwnerEquityOverlapConflict {
            session_date: oct06,
            changed_fields: vec![OwnerEquityBarField::Close],
        },
    ];
    assert_eq!(
        apply_pinned_owner_equity_correction(
            &world.worker_pool,
            &world.raw_root,
            &world.artifact_root,
            &unused_date,
        )
        .await,
        Err(OwnerEquityWorkerError::EvidenceMismatch)
    );
    assert_unchanged().await;

    // (c) Wrong prior_artifact_manifest_sha256, raw_manifest_sha256, batch_json_sha256, raw_file_hashes.
    let mut bad_prior_artifact = scenario.request.clone();
    bad_prior_artifact.prior_artifact_manifest_sha256 =
        ContentHash::from_bytes(b"wrong-prior-artifact");
    assert_eq!(
        apply_pinned_owner_equity_correction(
            &world.worker_pool,
            &world.raw_root,
            &world.artifact_root,
            &bad_prior_artifact,
        )
        .await,
        Err(OwnerEquityWorkerError::EvidenceMismatch)
    );
    assert_unchanged().await;

    let mut bad_raw_manifest = scenario.request.clone();
    bad_raw_manifest.raw_manifest_sha256 = ContentHash::from_bytes(b"wrong-raw-manifest");
    assert_eq!(
        apply_pinned_owner_equity_correction(
            &world.worker_pool,
            &world.raw_root,
            &world.artifact_root,
            &bad_raw_manifest,
        )
        .await,
        Err(OwnerEquityWorkerError::EvidenceMismatch)
    );
    assert_unchanged().await;

    let mut bad_batch_json = scenario.request.clone();
    bad_batch_json.batch_json_sha256 = ContentHash::from_bytes(b"wrong-batch-json");
    assert_eq!(
        apply_pinned_owner_equity_correction(
            &world.worker_pool,
            &world.raw_root,
            &world.artifact_root,
            &bad_batch_json,
        )
        .await,
        Err(OwnerEquityWorkerError::EvidenceMismatch)
    );
    assert_unchanged().await;

    let mut bad_file_hashes = scenario.request.clone();
    let first_key = bad_file_hashes
        .raw_file_hashes
        .keys()
        .next()
        .cloned()
        .expect("at least one raw file hash");
    bad_file_hashes
        .raw_file_hashes
        .insert(first_key, ContentHash::from_bytes(b"tampered-file-hash"));
    assert_eq!(
        apply_pinned_owner_equity_correction(
            &world.worker_pool,
            &world.raw_root,
            &world.artifact_root,
            &bad_file_hashes,
        )
        .await,
        Err(OwnerEquityWorkerError::EvidenceMismatch)
    );
    assert_unchanged().await;

    // (d) Inactive (REVOKED) entitlement.
    let mut inactive_entitlement = scenario.request.clone();
    inactive_entitlement.active_entitlement_reference = REVOKED_ENTITLEMENT_REFERENCE.to_owned();
    inactive_entitlement.active_entitlement_sha256 = revoked_entitlement_hash();
    assert_eq!(
        apply_pinned_owner_equity_correction(
            &world.worker_pool,
            &world.raw_root,
            &world.artifact_root,
            &inactive_entitlement,
        )
        .await,
        Err(OwnerEquityWorkerError::EntitlementMismatch)
    );
    assert_unchanged().await;

    // (f) Wrong prior_generation (stale generation race).
    let mut stale_generation = scenario.request.clone();
    stale_generation.prior_generation = 2;
    assert_eq!(
        apply_pinned_owner_equity_correction(
            &world.worker_pool,
            &world.raw_root,
            &world.artifact_root,
            &stale_generation,
        )
        .await,
        Err(OwnerEquityWorkerError::StaleGeneration)
    );
    assert_unchanged().await;

    // (e) Active QUEUED owner_equity_v2 job exists for that membership.
    world
        .enqueue_incremental_job(scenario.owner, &scenario.samsung, 2, dec15, "active-queued")
        .await;
    assert_eq!(
        apply_pinned_owner_equity_correction(
            &world.worker_pool,
            &world.raw_root,
            &world.artifact_root,
            &scenario.request,
        )
        .await,
        Err(OwnerEquityWorkerError::UniverseChanged)
    );
    assert_unchanged().await;

    world.teardown().await;
}

#[tokio::test]
async fn pinned_correction_recovers_idempotently_after_artifact_write_crash() {
    let Some(world) = CorrectionWorld::create().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let scenario = world
        .seed_isolated_two_symbol_scenario("crash-recover")
        .await;
    let dec15 = TradingDate::parse("2026-12-15").expect("dec15");

    // Pre-write the exact gen2 artifact on disk to simulate a crash after
    // artifact persistence and before DB admission commit.
    let policy = OwnerEquityUniversePolicy::new(
        u32::try_from(MAX_ACTIVE).expect("max active"),
        u32::try_from(TARGET_SESSIONS).expect("target"),
        u32::try_from(MINIMUM_SESSIONS).expect("min"),
    )
    .expect("policy");
    let plan = OwnerEquityCapturePlan::build(
        &scenario.request.instrument_id.to_string(),
        policy,
        scenario.request.raw_capture_kind,
        scenario.request.raw_requested_start,
        scenario.request.raw_requested_end,
    )
    .expect("plan");
    let raw_identity = OwnerEquityCaptureIdentity::new(
        plan,
        scenario.request.capture_entitlement_reference.clone(),
        scenario.request.capture_entitlement_sha256.clone(),
        scenario.request.capture_code_commit.clone(),
    )
    .expect("raw identity");
    let raw_evidence = load_pinned_owner_equity_raw_evidence(
        &RawStore::new(&world.raw_root),
        &OwnerEquityPinnedRawRequest {
            raw_identity: raw_identity.clone(),
            expected_raw_batch_id: scenario.request.raw_batch_id,
            expected_raw_manifest_sha256: scenario.request.raw_manifest_sha256.clone(),
            expected_batch_json_sha256: scenario.request.batch_json_sha256.clone(),
            expected_file_hashes: scenario.request.raw_file_hashes.clone(),
            target_through: scenario.request.target_through,
        },
    )
    .expect("load pinned raw evidence");
    let pre_candidate =
        materialize_owner_equity_pinned_correction(OwnerEquityPinnedCorrectionInput {
            prior: &scenario.samsung.candidate,
            prior_artifact_manifest_sha256: scenario.request.prior_artifact_manifest_sha256.clone(),
            raw_identity: &raw_identity,
            raw_evidence: &raw_evidence,
            materializer_code_commit: scenario.request.materializer_code_commit.clone(),
            entitlement_reference: scenario.request.active_entitlement_reference.clone(),
            entitlement_sha256: scenario.request.active_entitlement_sha256.clone(),
            target_through: scenario.request.target_through,
            authorized_conflicts: scenario.request.authorized_conflicts.clone(),
        })
        .expect("pre-materialize corrected gen2");
    let prewritten = write_owner_equity_artifact(
        &world.artifact_root,
        OwnerEquityArtifactInput {
            owner_user_id: scenario.owner,
            membership_id: scenario.samsung.membership_id,
            generation: 2,
            candidate: &pre_candidate,
        },
    )
    .expect("pre-write gen2 artifact");
    assert!(!prewritten.replayed);
    assert_eq!(world.generation_count(scenario.owner).await, 2);
    assert_eq!(world.snapshot_count(scenario.owner).await, 1);

    let outcome = apply_pinned_owner_equity_correction(
        &world.worker_pool,
        &world.raw_root,
        &world.artifact_root,
        &scenario.request,
    )
    .await
    .expect("recover cleanly after pre-written artifact");

    assert_eq!(
        outcome,
        OwnerEquityPinnedCorrectionOutcome::Applied {
            generation: 2,
            artifact_manifest_sha256: prewritten.manifest_sha256,
            snapshot_as_of: dec15,
            snapshot_row_count: 2,
        }
    );
    assert_eq!(world.generation_count(scenario.owner).await, 3);
    assert_eq!(world.snapshot_count(scenario.owner).await, 2);
    let snapshot = world.latest_published_snapshot(scenario.owner).await;
    assert_eq!(snapshot.as_of_session, dec15.as_naive_date());
    assert_eq!(snapshot.row_count, 2);
    assert_eq!(snapshot.rows.len(), 2);
    assert_eq!(snapshot.rows[0].0, "005380.KRX");
    assert_eq!(snapshot.rows[1].0, "005930.KRX");
    assert_eq!(snapshot.rows[1].1, 2);

    world.teardown().await;
}

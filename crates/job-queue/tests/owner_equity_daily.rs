//! Real-PostgreSQL integration tests for D-08/2 & #169 Owner-registered equity
//! daily publication worker (`run_owner_equity_daily_cycle`).
//!
//! Each test gets a disposable database with all embedded migrations applied,
//! connects through the production `migration_owner`, `app`, and `worker`
//! roles, and deterministically controls the database trading clock by
//! replacing `public.owner_equity_daily_now()` as `migration_owner`.

mod common;

use std::collections::BTreeMap;
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Duration;

use async_trait::async_trait;
use chrono::NaiveDate;
use common::ScratchDb;
use domain::{
    BatchId, CodeCommit, ContentHash, InstrumentId, OwnerEquityAdmissionPins,
    OwnerEquityGeneration, RetryDisposition, TradingDate,
};
use factor_engine::owner_equity_v2::{
    OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1, OwnerEquityAdmittedCandidate,
    compute_owner_equity_signal_snapshot,
};
use job_queue::owner_equity_v2::{
    AdmittedGenerationDescriptor, OWNER_EQUITY_V2_JOB_SCHEMA_VERSION, OWNER_EQUITY_V2_JOB_TYPE,
    OWNER_EQUITY_V2_MAX_ATTEMPTS, OwnerEquityDailyCycleReport, OwnerEquityJobAction,
    OwnerEquityJobPayload, OwnerEquityMaterialization, OwnerEquityRunOutcome,
    OwnerEquityWorkFailure, OwnerEquityWorkerAdapter, PreparedOwnerEquityGeneration,
    durable_idempotency_key, process_owner_equity_claim, run_owner_equity_daily_cycle,
};
use job_queue::{JobQueue, QueueConfig};
use market_data::owner_equity_v2::{
    OWNER_EQUITY_V2_CANDIDATE_VERSION, OWNER_EQUITY_V2_CONTRACT_VERSION, OWNER_ONLY_WARNING,
    OwnerEquityBar, OwnerEquityBarField, OwnerEquityCaptureKind, OwnerEquityGenerationCandidate,
    OwnerEquityOverlapConflict, OwnerEquitySourcePins, PRICE_SEMANTICS, RESEARCH_ONLY_WARNING,
    STRICT_PIT_WARNING, VENDOR_SNAPSHOT_WARNING,
};
use serde_json::Value;
use sqlx::PgPool;
use sqlx::postgres::PgPoolOptions;
use tokio::sync::{Notify, RwLock};
use uuid::Uuid;

const CODE_COMMIT: &str = "0123456789abcdef0123456789abcdef01234567";
const ENTITLEMENT_REFERENCE: &str = "krx-2026-01";
const TARGET_SESSIONS: i32 = 130;
const MINIMUM_SESSIONS: i32 = 121;

struct DailyWorld {
    db: ScratchDb,
    owner_pool: PgPool,
    app_pool: PgPool,
    worker_pool: PgPool,
}

impl DailyWorld {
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

        Some(Self {
            db,
            owner_pool,
            app_pool,
            worker_pool,
        })
    }

    async fn teardown(self) {
        self.worker_pool.close().await;
        self.app_pool.close().await;
        self.owner_pool.close().await;
        self.db.drop_db().await;
    }

    async fn set_daily_now(&self, iso_timestamp: &str) {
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
        .execute(&self.owner_pool)
        .await
        .expect("override public.owner_equity_daily_now()");
    }

    async fn seed_owner(&self, tag: &str) -> Uuid {
        let owner_id = Uuid::new_v4();
        let email = format!("daily-{tag}@lagrange.test");
        sqlx::query(
            "INSERT INTO public.users (id, issuer, subject, email)
             VALUES ($1, 'daily-worker-test', $2, $3)",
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
                SET max_active_instruments = 10,
                    target_observed_sessions = $2,
                    minimum_observed_sessions = $3
              WHERE owner_user_id = $1",
        )
        .bind(owner_id)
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
        .bind("d".repeat(64))
        .bind(ENTITLEMENT_REFERENCE)
        .bind(owner_id)
        .execute(&self.owner_pool)
        .await
        .expect("seed owner entitlement");

        owner_id
    }

    async fn set_daily_enabled(&self, owner: Uuid, enabled: bool, key: &str) -> bool {
        let mut tx = self.app_pool.begin().await.expect("daily settings tx");
        sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
            .bind(owner.to_string())
            .execute(&mut *tx)
            .await
            .expect("set actor GUC for settings");
        let effective: bool =
            sqlx::query_scalar("SELECT public.set_owner_equity_daily_enabled($1, $2)")
                .bind(enabled)
                .bind(key)
                .fetch_one(&mut *tx)
                .await
                .expect("set_owner_equity_daily_enabled");
        tx.commit().await.expect("commit daily settings");
        effective
    }

    async fn seed_calendar(
        &self,
        session_date: NaiveDate,
        session_type: &str,
        retrieved_at_iso: &str,
        mismatched_calendar_hash: Option<&str>,
    ) {
        assert!(matches!(session_type, "TRADING" | "CLOSED"));
        let batch_id = Uuid::new_v4();
        let batch_hash = "c".repeat(64);
        let calendar_hash = mismatched_calendar_hash.unwrap_or(&batch_hash);
        let date = session_date.to_string();

        sqlx::query(sqlx::AssertSqlSafe(format!(
            "INSERT INTO public.data_batches (
                 provider, market, batch_date, kind, storage_path, content_sha256,
                 bytes_size, retrieved_at, source_batch_id, source_file_name, fetch_mode
             ) VALUES (
                 'KRX', 'KR', DATE '{date}', 'CALENDAR',
                 'synthetic/daily-worker-calendar/{date}', '{batch_hash}',
                 1, '{retrieved_at_iso}'::timestamptz, '{batch_id}', 'calendar.json', 'credentialed'
             )"
        )))
        .execute(&self.owner_pool)
        .await
        .expect("insert calendar data_batch");

        sqlx::query(sqlx::AssertSqlSafe(format!(
            "INSERT INTO public.trading_calendar_versions (
                 exchange, session_date, session_type, timezone, source, source_version,
                 source_batch_id, content_sha256, retrieved_at
             ) VALUES (
                 'KRX', DATE '{date}', '{session_type}', 'Asia/Seoul', 'kis',
                 'kis-chk-holiday-v1:schema-1', '{batch_id}', '{calendar_hash}',
                 '{retrieved_at_iso}'::timestamptz
             )"
        )))
        .execute(&self.owner_pool)
        .await
        .expect("insert trading_calendar_versions");

        sqlx::query(sqlx::AssertSqlSafe(format!(
            "INSERT INTO public.trading_calendars (
                 exchange, session_date, session_type, timezone, source, source_version,
                 source_batch_id, content_sha256, retrieved_at
             ) VALUES (
                 'KRX', DATE '{date}', '{session_type}', 'Asia/Seoul', 'kis',
                 'kis-chk-holiday-v1:schema-1', '{batch_id}', '{calendar_hash}',
                 '{retrieved_at_iso}'::timestamptz
             )"
        )))
        .execute(&self.owner_pool)
        .await
        .expect("insert trading_calendars");
    }

    async fn enqueue_add_job(
        &self,
        owner: Uuid,
        symbol: &str,
        requested_through: TradingDate,
        key: &str,
    ) -> Uuid {
        let membership_id = Uuid::new_v4();
        let instrument_id = format!("{symbol}.KRX");
        let entitlement_sha256 = entitlement_hash_str();
        let queue_key = durable_idempotency_key(key).expect("durable key");
        let payload = OwnerEquityJobPayload {
            schema_version: OWNER_EQUITY_V2_JOB_SCHEMA_VERSION,
            action: OwnerEquityJobAction::Add,
            membership_id,
            instrument_id: instrument_id.clone(),
            expected_generation: Some(1),
            request_body_sha256: "a".repeat(64),
            requested_through,
            max_active_instruments: 10,
            target_observed_sessions: u32::try_from(TARGET_SESSIONS).expect("target"),
            minimum_observed_sessions: u32::try_from(MINIMUM_SESSIONS).expect("min"),
            code_commit: CODE_COMMIT.to_owned(),
            entitlement_reference: ENTITLEMENT_REFERENCE.to_owned(),
            entitlement_sha256: entitlement_sha256.clone(),
        };
        payload.validate().expect("valid job payload");

        let mut tx = self.app_pool.begin().await.expect("enqueue add tx");
        sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
            .bind(owner.to_string())
            .execute(&mut *tx)
            .await
            .expect("set actor GUC for add");
        sqlx::query(
            "INSERT INTO public.owner_equity_memberships (
                 id, owner_user_id, instrument_id, transition_actor_user_id,
                 transition_code_commit, transition_entitlement_sha256
             ) VALUES ($1, $2, $3, $2, $4, $5)",
        )
        .bind(membership_id)
        .bind(owner)
        .bind(instrument_id)
        .bind(CODE_COMMIT)
        .bind(entitlement_sha256)
        .execute(&mut *tx)
        .await
        .expect("insert membership");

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
        .bind(serde_json::to_value(&payload).expect("serialize job payload"))
        .bind(OWNER_EQUITY_V2_MAX_ATTEMPTS)
        .execute(&mut *tx)
        .await
        .expect("insert add job");

        tx.commit().await.expect("commit enqueue add");
        membership_id
    }

    async fn add_and_publish_ready<A: OwnerEquityWorkerAdapter>(
        &self,
        queue: &JobQueue,
        adapter: &A,
        owner: Uuid,
        symbol: &str,
        requested_through: TradingDate,
        key: &str,
    ) -> Uuid {
        let membership_id = self
            .enqueue_add_job(owner, symbol, requested_through, key)
            .await;
        let claim = queue
            .claim_next_for("daily-v2-worker", OWNER_EQUITY_V2_JOB_TYPE)
            .await
            .expect("claim v2 add job")
            .expect("queued v2 add job exists");
        assert_eq!(claim.job.owner_user_id, owner);
        assert_eq!(
            claim.job.payload_json["membership_id"].as_str(),
            Some(membership_id.to_string().as_str())
        );
        let outcome = process_owner_equity_claim(&self.worker_pool, queue, &claim, adapter)
            .await
            .expect("process v2 add job");
        assert_eq!(outcome, OwnerEquityRunOutcome::Published);
        membership_id
    }

    async fn enqueue_incremental_job(
        &self,
        owner: Uuid,
        membership_id: Uuid,
        symbol: &str,
        expected_generation: u64,
        requested_through: TradingDate,
        key: &str,
    ) {
        let instrument_id = format!("{symbol}.KRX");
        let entitlement_sha256 = entitlement_hash_str();
        let queue_key = durable_idempotency_key(key).expect("durable key");
        let payload = OwnerEquityJobPayload {
            schema_version: OWNER_EQUITY_V2_JOB_SCHEMA_VERSION,
            action: OwnerEquityJobAction::Incremental,
            membership_id,
            instrument_id,
            expected_generation: Some(expected_generation),
            request_body_sha256: "a".repeat(64),
            requested_through,
            max_active_instruments: 10,
            target_observed_sessions: u32::try_from(TARGET_SESSIONS).expect("target"),
            minimum_observed_sessions: u32::try_from(MINIMUM_SESSIONS).expect("min"),
            code_commit: CODE_COMMIT.to_owned(),
            entitlement_reference: ENTITLEMENT_REFERENCE.to_owned(),
            entitlement_sha256,
        };
        payload.validate().expect("valid incremental job payload");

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
        .bind(serde_json::to_value(&payload).expect("serialize incremental payload"))
        .bind(OWNER_EQUITY_V2_MAX_ATTEMPTS)
        .execute(&mut *tx)
        .await
        .expect("insert incremental job");
        tx.commit().await.expect("commit enqueue incremental");
    }

    async fn disable_membership(&self, owner: Uuid, membership_id: Uuid) {
        let mut tx = self.app_pool.begin().await.expect("disable membership tx");
        sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
            .bind(owner.to_string())
            .execute(&mut *tx)
            .await
            .expect("set actor GUC for disable");
        sqlx::query("SELECT public.disable_owner_equity_membership($1, $2, $3)")
            .bind(membership_id)
            .bind(CODE_COMMIT)
            .bind(entitlement_hash_str())
            .execute(&mut *tx)
            .await
            .expect("disable membership");
        tx.commit().await.expect("commit disable membership");
    }

    /// Creates a READY membership + admitted generation WITHOUT publishing a V2
    /// signal snapshot, so tests can verify waiting states like
    /// `ready_bars_pending`, `snapshot_missing`, and `snapshot_generation_mismatch`.
    async fn seed_ready_membership_without_snapshot(
        &self,
        owner: Uuid,
        symbol: &str,
        last_session: TradingDate,
    ) -> SeededGeneration {
        let membership_id = Uuid::new_v4();
        let instrument_id = format!("{symbol}.KRX");
        let entitlement_sha256 = entitlement_hash_str();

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
        .bind(instrument_id)
        .bind(CODE_COMMIT)
        .bind(entitlement_sha256.as_str())
        .execute(&mut *app_tx)
        .await
        .expect("insert REQUESTED membership");
        app_tx.commit().await.expect("commit REQUESTED membership");

        let mut wtx = self
            .worker_pool
            .begin()
            .await
            .expect("promote membership worker tx");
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
            .bind(CODE_COMMIT)
            .bind(entitlement_sha256.as_str())
            .execute(&mut *wtx)
            .await
            .expect("transition membership");
        }
        wtx.commit().await.expect("commit transitions");

        let seeded = self
            .seed_admitted_generation(owner, membership_id, symbol, 1, last_session)
            .await;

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
        .bind(CODE_COMMIT)
        .bind(entitlement_sha256)
        .execute(&self.worker_pool)
        .await
        .expect("mark membership READY");

        seeded
    }

    async fn seed_admitted_generation(
        &self,
        owner: Uuid,
        membership_id: Uuid,
        symbol: &str,
        generation: u64,
        last_session: TradingDate,
    ) -> SeededGeneration {
        let candidate = build_candidate(symbol, generation, last_session);
        let generation_id = Uuid::new_v4();
        let artifact_manifest_sha256 = ContentHash::from_bytes(
            format!("artifact:{membership_id}:{symbol}.KRX:{generation}:{last_session}").as_bytes(),
        );
        let gen_i64 = i64::try_from(generation).expect("small generation");
        let observed = i32::try_from(candidate.observed_sessions).expect("observed");

        let mut tx = self
            .worker_pool
            .begin()
            .await
            .expect("seed generation worker tx");
        sqlx::query(
            "INSERT INTO public.owner_equity_instrument_generations (
                 id, membership_id, owner_user_id, instrument_id, generation,
                 target_observed_sessions, minimum_observed_sessions, observed_sessions,
                 first_session, last_session
             ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)",
        )
        .bind(generation_id)
        .bind(membership_id)
        .bind(owner)
        .bind(candidate.instrument_id.to_string())
        .bind(gen_i64)
        .bind(TARGET_SESSIONS)
        .bind(MINIMUM_SESSIONS)
        .bind(observed)
        .bind(candidate.first_observed_date.as_naive_date())
        .bind(candidate.last_observed_date.as_naive_date())
        .execute(&mut *tx)
        .await
        .expect("insert generation");

        sqlx::query(
            "INSERT INTO public.owner_equity_generation_admissions (
                 generation_id, owner_user_id, membership_id, instrument_id, generation,
                 raw_manifest_sha256, artifact_manifest_sha256, entitlement_sha256,
                 capture_code_commit, materializer_code_commit
             ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)",
        )
        .bind(generation_id)
        .bind(owner)
        .bind(membership_id)
        .bind(candidate.instrument_id.to_string())
        .bind(gen_i64)
        .bind(candidate.source_pins.raw_manifest_sha256.as_str())
        .bind(artifact_manifest_sha256.as_str())
        .bind(candidate.source_pins.entitlement_sha256.as_str())
        .bind(candidate.source_pins.capture_code_commit.as_str())
        .bind(candidate.source_pins.materializer_code_commit.as_str())
        .execute(&mut *tx)
        .await
        .expect("insert admission");

        tx.commit().await.expect("commit generation + admission");

        SeededGeneration {
            membership_id,
            generation_id,
            generation,
            artifact_manifest_sha256,
            candidate,
        }
    }

    async fn publish_custom_snapshot(
        &self,
        owner: Uuid,
        as_of: TradingDate,
        generations: &[SeededGeneration],
        factor_version: Option<&str>,
        tamper_first_raw_pin: bool,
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
        let snapshot = compute_owner_equity_signal_snapshot(&inputs, as_of)
            .expect("compute valid V2 snapshot");
        let by_instrument = generations
            .iter()
            .map(|entry| (entry.candidate.instrument_id.to_string(), entry))
            .collect::<BTreeMap<_, _>>();

        let snapshot_id = Uuid::new_v4();
        let mut tx = self
            .worker_pool
            .begin()
            .await
            .expect("publish custom snapshot tx");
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
        .bind(CODE_COMMIT)
        .bind(factor_version)
        .execute(&mut *tx)
        .await
        .expect("insert snapshot header");

        for (index, row) in snapshot.rows.iter().enumerate() {
            let instrument = row.instrument_id.to_string();
            let entry = by_instrument
                .get(&instrument)
                .expect("seeded generation exists for row");
            let mut row_to_store = row.clone();
            if tamper_first_raw_pin && index == 0 {
                row_to_store.source_pins.raw_manifest_sha256 =
                    ContentHash::from_bytes(b"tampered-raw-manifest-pin");
            }
            sqlx::query(
                "INSERT INTO public.owner_equity_signal_snapshot_rows (
                     snapshot_id, owner_user_id, instrument_id, membership_id,
                     generation_id, generation, rank, signals_json, display_name
                 ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
            )
            .bind(snapshot_id)
            .bind(owner)
            .bind(instrument)
            .bind(entry.membership_id)
            .bind(entry.generation_id)
            .bind(i64::try_from(entry.generation).expect("generation"))
            .bind(i32::try_from(row.rank).expect("rank"))
            .bind(serde_json::to_value(&row_to_store).expect("serialize row"))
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
        .bind(owner)
        .execute(&mut *tx)
        .await
        .expect("publish snapshot header");

        tx.commit().await.expect("commit custom snapshot");
        snapshot_id
    }

    async fn read_attempt(
        &self,
        owner: Uuid,
        session_date: NaiveDate,
    ) -> Option<(String, Option<String>)> {
        sqlx::query_as(
            "SELECT reason, waiting_reason
               FROM public.owner_equity_daily_attempts
              WHERE owner_user_id = $1 AND session_date = $2",
        )
        .bind(owner)
        .bind(session_date)
        .fetch_optional(&self.worker_pool)
        .await
        .expect("read daily attempt")
    }

    async fn list_publications(&self, owner: Uuid) -> Vec<DailyPublicationRow> {
        sqlx::query_as(
            "SELECT p.id, p.session_date, s.as_of_session AS snapshot_as_of_session,
                    p.evaluated_count, p.selected_count, p.cash_weight_bps, p.items
               FROM public.owner_equity_daily_publications AS p
               JOIN public.owner_equity_signal_snapshots AS s
                 ON s.id = p.signal_snapshot_id
                AND s.owner_user_id = p.owner_user_id
              WHERE p.owner_user_id = $1
              ORDER BY p.session_date, p.published_at, p.id",
        )
        .bind(owner)
        .fetch_all(&self.worker_pool)
        .await
        .expect("list daily publications")
    }
}

#[derive(Debug, sqlx::FromRow)]
struct DailyPublicationRow {
    id: Uuid,
    session_date: NaiveDate,
    snapshot_as_of_session: NaiveDate,
    evaluated_count: i32,
    selected_count: i32,
    cash_weight_bps: i32,
    items: Value,
}

#[derive(Clone)]
struct SeededGeneration {
    membership_id: Uuid,
    generation_id: Uuid,
    generation: u64,
    artifact_manifest_sha256: ContentHash,
    candidate: OwnerEquityGenerationCandidate,
}

#[derive(Clone, Default)]
struct CountingAdapter {
    candidates: Arc<RwLock<BTreeMap<String, OwnerEquityGenerationCandidate>>>,
    validate_calls: Arc<AtomicUsize>,
    backfill_calls: Arc<AtomicUsize>,
    materialize_calls: Arc<AtomicUsize>,
    loaded_candidates: Arc<AtomicUsize>,
}

impl CountingAdapter {
    fn counts(&self) -> (usize, usize, usize, usize) {
        (
            self.validate_calls.load(Ordering::Relaxed),
            self.backfill_calls.load(Ordering::Relaxed),
            self.materialize_calls.load(Ordering::Relaxed),
            self.loaded_candidates.load(Ordering::Relaxed),
        )
    }
}

#[async_trait]
impl OwnerEquityWorkerAdapter for CountingAdapter {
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

    async fn materialize(
        &self,
        payload: &OwnerEquityJobPayload,
    ) -> Result<OwnerEquityMaterialization, OwnerEquityWorkFailure> {
        self.materialize_calls.fetch_add(1, Ordering::Relaxed);
        let instrument = InstrumentId::parse(&payload.instrument_id).expect("instrument");
        let generation = payload.expected_generation.expect("generation");
        let candidate = build_candidate(instrument.symbol(), generation, payload.requested_through);
        self.candidates.write().await.insert(
            candidate
                .source_pins
                .raw_manifest_sha256
                .as_str()
                .to_owned(),
            candidate.clone(),
        );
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
            .get(&descriptor.raw_manifest_sha256)
            .cloned()
            .ok_or_else(|| {
                OwnerEquityWorkFailure::new("EVIDENCE_MISSING", RetryDisposition::Terminal)
                    .expect("typed failure")
            })
    }
}

#[derive(Clone)]
struct BlockingBackfillAdapter {
    inner: CountingAdapter,
    backfill_started: Arc<Notify>,
    release_backfill: Arc<Notify>,
}

#[async_trait]
impl OwnerEquityWorkerAdapter for BlockingBackfillAdapter {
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
        self.backfill_started.notify_one();
        self.release_backfill.notified().await;
        self.inner.backfill(payload).await
    }

    async fn materialize(
        &self,
        payload: &OwnerEquityJobPayload,
    ) -> Result<OwnerEquityMaterialization, OwnerEquityWorkFailure> {
        self.inner.materialize(payload).await
    }

    async fn load_admitted_candidate(
        &self,
        descriptor: &AdmittedGenerationDescriptor,
    ) -> Result<OwnerEquityGenerationCandidate, OwnerEquityWorkFailure> {
        self.inner.load_admitted_candidate(descriptor).await
    }
}

#[derive(Clone)]
struct OverlapFailingAdapter {
    inner: CountingAdapter,
    conflict_session: TradingDate,
}

#[async_trait]
impl OwnerEquityWorkerAdapter for OverlapFailingAdapter {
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
        self.inner.load_admitted_candidate(descriptor).await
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

fn entitlement_hash_str() -> String {
    format!("sha256:{}", "d".repeat(64))
}

fn build_queue(worker_pool: &PgPool) -> JobQueue {
    JobQueue::new(
        worker_pool.clone(),
        None,
        QueueConfig {
            lease: Duration::from_secs(10),
            backoff_base: Duration::from_millis(1),
        },
    )
}

fn build_candidate(
    symbol: &str,
    generation: u64,
    requested_end: TradingDate,
) -> OwnerEquityGenerationCandidate {
    let instrument_id = InstrumentId::parse(&format!("{symbol}.KRX")).expect("KRX instrument");
    let requested_start = requested_end
        .checked_add_days(-120)
        .expect("121-session window start");
    let bars = (0..121_u64)
        .map(|offset| {
            let close = fixture_close(symbol, offset);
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
    let entitlement_sha256 = ContentHash::parse(&entitlement_hash_str()).expect("entitlement hash");
    let display_name = match symbol {
        "110001" => Some("Fixture A".to_owned()),
        "110002" => Some("Fixture B".to_owned()),
        "110003" => Some("Fixture C".to_owned()),
        "110004" => Some("Fixture D".to_owned()),
        "110005" => Some("Fixture E".to_owned()),
        "110006" => Some("Fixture F".to_owned()),
        _ => Some(format!("Fixture {symbol}")),
    };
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
                format!("identity:{symbol}.KRX:{generation}:{requested_end}").as_bytes(),
            ),
            raw_batch_id: BatchId::from_uuid(Uuid::new_v4()),
            raw_manifest_sha256: ContentHash::from_bytes(
                format!("raw:{symbol}.KRX:{generation}:{requested_end}").as_bytes(),
            ),
            batch_json_sha256: ContentHash::from_bytes(
                format!("batch:{symbol}.KRX:{generation}:{requested_end}").as_bytes(),
            ),
            entitlement_reference: ENTITLEMENT_REFERENCE.to_owned(),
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

fn fixture_close(symbol: &str, offset: u64) -> u64 {
    let anchors: [i64; 4] = match symbol {
        // Neutral (rank 1, return_20 = 0%)
        "110001" => [1_000, 4_000, 20_000, 20_000],
        // Bullish
        "110002" => [1_000, 3_000, 5_000, 7_000],
        // Bullish
        "110003" => [1_000, 1_900, 2_250, 3_500],
        // Bearish
        "110004" => [1_000, 1_800, 2_700, 2_200],
        // Neutral
        "110005" => [1_000, 1_450, 1_550, 1_550],
        // Bullish
        "110006" => [1_000, 1_000, 1_000, 1_021],
        _ => [1_000, 2_000, 3_000, 4_000],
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

#[tokio::test]
async fn daily_window_boundaries_holiday_and_calendar_verification() {
    let Some(world) = DailyWorld::create().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let queue = build_queue(&world.worker_pool);
    let adapter = CountingAdapter::default();

    // Only T seeded with no prior verified T-1 trading session -> calendar_unverified.
    let d0 = NaiveDate::from_ymd_opt(2026, 12, 15).expect("d0");
    let td0 = TradingDate::parse("2026-12-15").expect("td0");
    world.set_daily_now("2026-12-15T17:00:00+09:00").await;
    world
        .seed_calendar(d0, "TRADING", "2026-12-15T16:00:00+09:00", None)
        .await;
    let owner_open = world.seed_owner("window-open").await;
    assert!(world.set_daily_enabled(owner_open, true, "open-on").await);
    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("missing T-1 settled session cycle");
    assert_eq!(report.published, 0);
    assert_eq!(report.deferred, 1);
    assert_eq!(
        world.read_attempt(owner_open, d0).await,
        Some(("calendar_unverified".to_owned(), None))
    );
    assert!(world.list_publications(owner_open).await.is_empty());

    // Session 1: 16:29:59 KST -> outside_window, 16:30:00 KST -> published (session_date = T, snapshot = T-1).
    let d1 = NaiveDate::from_ymd_opt(2026, 12, 16).expect("d1");
    let td1 = TradingDate::parse("2026-12-16").expect("td1");
    world.set_daily_now("2026-12-16T16:29:59+09:00").await;
    world
        .seed_calendar(d1, "TRADING", "2026-12-16T16:00:00+09:00", None)
        .await;
    for (idx, sym) in ["110001", "110002", "110003"].iter().enumerate() {
        world
            .add_and_publish_ready(
                &queue,
                &adapter,
                owner_open,
                sym,
                td0,
                &format!("open-{idx}"),
            )
            .await;
    }

    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("16:29:59 cycle");
    assert_eq!(
        report,
        OwnerEquityDailyCycleReport {
            enabled_owners: 1,
            published: 0,
            already_published: 0,
            deferred: 1,
            failed: 0,
        }
    );
    assert_eq!(
        world.read_attempt(owner_open, d1).await,
        Some(("outside_window".to_owned(), None))
    );
    assert!(world.list_publications(owner_open).await.is_empty());

    world.set_daily_now("2026-12-16T16:30:00+09:00").await;
    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("16:30:00 cycle");
    assert_eq!(report.published, 1);
    assert_eq!(
        world.read_attempt(owner_open, d1).await,
        Some(("published".to_owned(), None))
    );
    let pubs = world.list_publications(owner_open).await;
    assert_eq!(pubs.len(), 1);
    assert_eq!(pubs[0].session_date, d1);
    assert_eq!(pubs[0].snapshot_as_of_session, d0);
    assert_eq!(pubs[0].evaluated_count, 3);
    assert_eq!(pubs[0].selected_count, 2);
    assert_eq!(pubs[0].cash_weight_bps, 6_000);
    world.set_daily_enabled(owner_open, false, "open-off").await;

    // Session 2: 18:29:59 KST -> still inside window, published from T-1 (d1).
    let d2 = NaiveDate::from_ymd_opt(2026, 12, 17).expect("d2");
    let td2 = TradingDate::parse("2026-12-17").expect("td2");
    world.set_daily_now("2026-12-17T18:29:59+09:00").await;
    world
        .seed_calendar(d2, "TRADING", "2026-12-17T16:00:00+09:00", None)
        .await;
    let owner_before_cutoff = world.seed_owner("before-cutoff").await;
    assert!(
        world
            .set_daily_enabled(owner_before_cutoff, true, "before-cutoff-on")
            .await
    );
    world
        .add_and_publish_ready(
            &queue,
            &adapter,
            owner_before_cutoff,
            "110002",
            td1,
            "before-cutoff-1",
        )
        .await;
    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("18:29:59 cycle");
    assert_eq!(report.published, 1);
    assert_eq!(
        world.read_attempt(owner_before_cutoff, d2).await,
        Some(("published".to_owned(), None))
    );
    let before_cutoff_pubs = world.list_publications(owner_before_cutoff).await;
    assert_eq!(before_cutoff_pubs.len(), 1);
    assert_eq!(before_cutoff_pubs[0].session_date, d2);
    assert_eq!(before_cutoff_pubs[0].snapshot_as_of_session, d1);
    world
        .set_daily_enabled(owner_before_cutoff, false, "before-cutoff-off")
        .await;

    // Session 3: 18:30:00 KST -> missed cutoff, 0 publications.
    let d3 = NaiveDate::from_ymd_opt(2026, 12, 18).expect("d3");
    world.set_daily_now("2026-12-18T18:30:00+09:00").await;
    world
        .seed_calendar(d3, "TRADING", "2026-12-18T16:00:00+09:00", None)
        .await;
    let owner_cutoff = world.seed_owner("at-cutoff").await;
    assert!(
        world
            .set_daily_enabled(owner_cutoff, true, "cutoff-on")
            .await
    );
    world
        .add_and_publish_ready(&queue, &adapter, owner_cutoff, "110002", td2, "cutoff-1")
        .await;
    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("18:30:00 cycle");
    assert_eq!(report.published, 0);
    assert_eq!(report.deferred, 1);
    assert_eq!(
        world.read_attempt(owner_cutoff, d3).await,
        Some(("missed".to_owned(), None))
    );
    assert!(world.list_publications(owner_cutoff).await.is_empty());

    // Holiday (CLOSED) and calendar verification failures on distinct dates.
    let d_holiday = NaiveDate::from_ymd_opt(2026, 12, 21).expect("holiday");
    world.set_daily_now("2026-12-21T17:00:00+09:00").await;
    world
        .seed_calendar(d_holiday, "CLOSED", "2026-12-21T16:00:00+09:00", None)
        .await;
    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("holiday cycle");
    assert_eq!(report.deferred, 1);
    assert_eq!(
        world.read_attempt(owner_cutoff, d_holiday).await,
        Some(("market_holiday".to_owned(), None))
    );

    // Missing calendar row -> calendar_unverified.
    let d_missing = NaiveDate::from_ymd_opt(2026, 12, 22).expect("missing");
    world.set_daily_now("2026-12-22T17:00:00+09:00").await;
    run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("missing calendar cycle");
    assert_eq!(
        world.read_attempt(owner_cutoff, d_missing).await,
        Some(("calendar_unverified".to_owned(), None))
    );

    // Mismatched content hash between data_batches and calendar tables -> calendar_unverified.
    let d_mismatch = NaiveDate::from_ymd_opt(2026, 12, 23).expect("mismatch");
    world.set_daily_now("2026-12-23T17:00:00+09:00").await;
    let bad_hash = "f".repeat(64);
    world
        .seed_calendar(
            d_mismatch,
            "TRADING",
            "2026-12-23T16:00:00+09:00",
            Some(&bad_hash),
        )
        .await;
    run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("mismatched hash cycle");
    assert_eq!(
        world.read_attempt(owner_cutoff, d_mismatch).await,
        Some(("calendar_unverified".to_owned(), None))
    );

    // Future retrieved_at (> owner_equity_daily_now()) -> calendar_unverified.
    let d_future = NaiveDate::from_ymd_opt(2026, 12, 24).expect("future");
    world.set_daily_now("2026-12-24T17:00:00+09:00").await;
    world
        .seed_calendar(d_future, "TRADING", "2026-12-24T17:00:01+09:00", None)
        .await;
    run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("future calendar cycle");
    assert_eq!(
        world.read_attempt(owner_cutoff, d_future).await,
        Some(("calendar_unverified".to_owned(), None))
    );

    // >36h stale retrieved_at -> calendar_unverified.
    let d_stale = NaiveDate::from_ymd_opt(2026, 12, 25).expect("stale");
    world.set_daily_now("2026-12-25T17:00:00+09:00").await;
    world
        .seed_calendar(d_stale, "TRADING", "2026-12-24T04:59:59+09:00", None)
        .await;
    run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("stale calendar cycle");
    assert_eq!(
        world.read_attempt(owner_cutoff, d_stale).await,
        Some(("calendar_unverified".to_owned(), None))
    );
    assert!(world.list_publications(owner_cutoff).await.is_empty());

    world.teardown().await;
}

#[tokio::test]
async fn daily_waiting_reason_transitions_and_same_day_recovery_169() {
    let Some(world) = DailyWorld::create().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let today = NaiveDate::from_ymd_opt(2026, 12, 16).expect("today");
    let settled = NaiveDate::from_ymd_opt(2026, 12, 15).expect("settled");
    let td_stale = TradingDate::parse("2026-12-14").expect("stale");
    let td_settled = TradingDate::parse("2026-12-15").expect("settled");
    world.set_daily_now("2026-12-16T16:40:00+09:00").await;
    world
        .seed_calendar(settled, "TRADING", "2026-12-15T16:00:00+09:00", None)
        .await;
    world
        .seed_calendar(today, "TRADING", "2026-12-16T16:00:00+09:00", None)
        .await;

    let owner = world.seed_owner("waiting-169").await;
    assert!(world.set_daily_enabled(owner, true, "waiting-on").await);

    // 3 READY instruments: 2 have T-1 settled bar, 1 still has T-2 stale bar -> ready_bars_pending.
    let g1 = world
        .seed_ready_membership_without_snapshot(owner, "110001", td_settled)
        .await;
    let g2 = world
        .seed_ready_membership_without_snapshot(owner, "110002", td_settled)
        .await;
    let g3_stale = world
        .seed_ready_membership_without_snapshot(owner, "110003", td_stale)
        .await;

    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("ready_bars_pending cycle");
    assert_eq!(report.deferred, 1);
    assert_eq!(
        world.read_attempt(owner, today).await,
        Some((
            "waiting_for_inputs".to_owned(),
            Some("ready_bars_pending".to_owned())
        ))
    );
    assert!(world.list_publications(owner).await.is_empty());

    // 3rd READY instrument catches up to T-1 settled session, but no snapshot yet -> snapshot_missing.
    let g3_settled = world
        .seed_admitted_generation(owner, g3_stale.membership_id, "110003", 2, td_settled)
        .await;
    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("snapshot_missing cycle");
    assert_eq!(report.deferred, 1);
    assert_eq!(
        world.read_attempt(owner, today).await,
        Some((
            "waiting_for_inputs".to_owned(),
            Some("snapshot_missing".to_owned())
        ))
    );

    // Publish snapshot for (g1, g2, g3_settled), then bump g1 to generation 2 -> snapshot_generation_mismatch.
    world
        .publish_custom_snapshot(
            owner,
            td_settled,
            &[g1.clone(), g2.clone(), g3_settled.clone()],
            Some(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1),
            false,
        )
        .await;
    let _g1_gen2 = world
        .seed_admitted_generation(owner, g1.membership_id, "110001", 2, td_settled)
        .await;
    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("generation bump mismatch cycle");
    assert_eq!(report.deferred, 1);
    assert_eq!(
        world.read_attempt(owner, today).await,
        Some((
            "waiting_for_inputs".to_owned(),
            Some("snapshot_generation_mismatch".to_owned())
        ))
    );

    // Re-register 110001 under a brand-new membership_id -> still snapshot_generation_mismatch.
    world.disable_membership(owner, g1.membership_id).await;
    let g1_reregistered = world
        .seed_ready_membership_without_snapshot(owner, "110001", td_settled)
        .await;
    assert_ne!(g1_reregistered.membership_id, g1.membership_id);
    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("re-registration mismatch cycle");
    assert_eq!(report.deferred, 1);
    assert_eq!(
        world.read_attempt(owner, today).await,
        Some((
            "waiting_for_inputs".to_owned(),
            Some("snapshot_generation_mismatch".to_owned())
        ))
    );

    // Matching T-1 snapshot arrives before 18:30 -> same-day recovery to published, waiting_reason cleared.
    world.set_daily_now("2026-12-16T17:45:00+09:00").await;
    world
        .publish_custom_snapshot(
            owner,
            td_settled,
            &[g1_reregistered.clone(), g2, g3_settled],
            Some(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1),
            false,
        )
        .await;
    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("same-day recovery cycle");
    assert_eq!(report.published, 1);
    assert_eq!(
        world.read_attempt(owner, today).await,
        Some(("published".to_owned(), None))
    );
    let pubs = world.list_publications(owner).await;
    assert_eq!(pubs.len(), 1);
    assert_eq!(pubs[0].session_date, today);
    assert_eq!(pubs[0].snapshot_as_of_session, settled);
    assert_eq!(pubs[0].evaluated_count, 3);
    assert_eq!(pubs[0].selected_count, 2);
    assert_eq!(pubs[0].cash_weight_bps, 6_000);
    let items = pubs[0].items.as_array().expect("items array");
    let item_110001 = items
        .iter()
        .find(|item| item["instrument_id"] == "110001.KRX")
        .expect("110001 item present");
    assert_eq!(
        item_110001["membership_id"],
        g1_reregistered.membership_id.to_string()
    );

    // Second owner whose inputs only complete AT 18:30:00 KST -> missed, 0 publications.
    let owner_late = world.seed_owner("late-after-cutoff").await;
    assert!(world.set_daily_enabled(owner_late, true, "late-on").await);
    let late_g = world
        .seed_ready_membership_without_snapshot(owner_late, "110002", td_stale)
        .await;
    world.set_daily_now("2026-12-16T18:20:00+09:00").await;
    run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("late waiting cycle");
    assert_eq!(
        world.read_attempt(owner_late, today).await,
        Some((
            "waiting_for_inputs".to_owned(),
            Some("ready_bars_pending".to_owned())
        ))
    );
    let late_g_settled = world
        .seed_admitted_generation(owner_late, late_g.membership_id, "110002", 2, td_settled)
        .await;
    world
        .publish_custom_snapshot(
            owner_late,
            td_settled,
            &[late_g_settled],
            Some(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1),
            false,
        )
        .await;
    world.set_daily_now("2026-12-16T18:30:00+09:00").await;
    run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("late after cutoff cycle");
    assert_eq!(
        world.read_attempt(owner_late, today).await,
        Some(("missed".to_owned(), None))
    );
    assert!(world.list_publications(owner_late).await.is_empty());

    world.teardown().await;
}

#[tokio::test]
async fn daily_waiting_reason_unsupported_version_and_verification_failed_169() {
    let Some(world) = DailyWorld::create().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let today = NaiveDate::from_ymd_opt(2026, 12, 16).expect("today");
    let settled = NaiveDate::from_ymd_opt(2026, 12, 15).expect("settled");
    let td_settled = TradingDate::parse("2026-12-15").expect("settled");
    let td_unsettled_today = TradingDate::parse("2026-12-16").expect("today");
    world.set_daily_now("2026-12-16T17:00:00+09:00").await;
    world
        .seed_calendar(settled, "TRADING", "2026-12-15T16:00:00+09:00", None)
        .await;
    world
        .seed_calendar(today, "TRADING", "2026-12-16T16:00:00+09:00", None)
        .await;

    // Legacy snapshot with factor_version IS NULL -> snapshot_version_unsupported.
    let owner_legacy = world.seed_owner("legacy-null-version").await;
    assert!(
        world
            .set_daily_enabled(owner_legacy, true, "legacy-on")
            .await
    );
    let legacy_gen = world
        .seed_ready_membership_without_snapshot(owner_legacy, "110002", td_settled)
        .await;
    world
        .publish_custom_snapshot(owner_legacy, td_settled, &[legacy_gen], None, false)
        .await;

    // Tampered source_pins.raw_manifest_sha256 -> snapshot_verification_failed.
    let owner_tampered = world.seed_owner("tampered-pin").await;
    assert!(
        world
            .set_daily_enabled(owner_tampered, true, "tampered-on")
            .await
    );
    let tampered_gen = world
        .seed_ready_membership_without_snapshot(owner_tampered, "110002", td_settled)
        .await;
    world
        .publish_custom_snapshot(
            owner_tampered,
            td_settled,
            &[tampered_gen],
            Some(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1),
            true,
        )
        .await;

    // Unsettled last_session (> T-1 settled session) -> snapshot_verification_failed.
    let owner_future = world.seed_owner("future-session").await;
    assert!(
        world
            .set_daily_enabled(owner_future, true, "future-on")
            .await
    );
    world
        .seed_ready_membership_without_snapshot(owner_future, "110002", td_unsettled_today)
        .await;

    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("version and integrity failure cycle");
    assert_eq!(
        report,
        OwnerEquityDailyCycleReport {
            enabled_owners: 3,
            published: 0,
            already_published: 0,
            deferred: 3,
            failed: 0,
        }
    );
    assert_eq!(
        world.read_attempt(owner_legacy, today).await,
        Some((
            "waiting_for_inputs".to_owned(),
            Some("snapshot_version_unsupported".to_owned())
        ))
    );
    assert_eq!(
        world.read_attempt(owner_tampered, today).await,
        Some((
            "waiting_for_inputs".to_owned(),
            Some("snapshot_verification_failed".to_owned())
        ))
    );
    assert_eq!(
        world.read_attempt(owner_future, today).await,
        Some((
            "waiting_for_inputs".to_owned(),
            Some("snapshot_verification_failed".to_owned())
        ))
    );
    for owner in [owner_legacy, owner_tampered, owner_future] {
        assert!(world.list_publications(owner).await.is_empty());
    }

    world.teardown().await;
}

#[tokio::test]
async fn daily_zero_bullish_publishes_full_cash_distinct_from_waiting() {
    let Some(world) = DailyWorld::create().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let today = NaiveDate::from_ymd_opt(2026, 12, 16).expect("today");
    let settled = NaiveDate::from_ymd_opt(2026, 12, 15).expect("settled");
    let td_settled = TradingDate::parse("2026-12-15").expect("settled");
    world.set_daily_now("2026-12-16T17:00:00+09:00").await;
    world
        .seed_calendar(settled, "TRADING", "2026-12-15T16:00:00+09:00", None)
        .await;
    world
        .seed_calendar(today, "TRADING", "2026-12-16T16:00:00+09:00", None)
        .await;

    // 0 instruments -> no_instruments.
    let owner_empty = world.seed_owner("no-inst").await;
    assert!(world.set_daily_enabled(owner_empty, true, "empty-on").await);

    // 2 READY non-bullish instruments (110004 Bearish, 110005 Neutral) -> valid 0-selected 100% cash publication.
    let owner_cash = world.seed_owner("full-cash").await;
    assert!(world.set_daily_enabled(owner_cash, true, "cash-on").await);
    let queue = build_queue(&world.worker_pool);
    let adapter = CountingAdapter::default();
    world
        .add_and_publish_ready(&queue, &adapter, owner_cash, "110004", td_settled, "cash-d")
        .await;
    world
        .add_and_publish_ready(&queue, &adapter, owner_cash, "110005", td_settled, "cash-e")
        .await;

    // 1 REQUESTED (non-READY) instrument -> no_ready_instruments (enqueued after owner_cash claims its jobs).
    let owner_unready = world.seed_owner("no-ready").await;
    assert!(
        world
            .set_daily_enabled(owner_unready, true, "unready-on")
            .await
    );
    world
        .enqueue_add_job(owner_unready, "110002", td_settled, "unready-add")
        .await;

    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("zero bullish cycle");
    assert_eq!(
        report,
        OwnerEquityDailyCycleReport {
            enabled_owners: 3,
            published: 1,
            already_published: 0,
            deferred: 2,
            failed: 0,
        }
    );
    assert_eq!(
        world.read_attempt(owner_empty, today).await,
        Some(("no_instruments".to_owned(), None))
    );
    assert_eq!(
        world.read_attempt(owner_unready, today).await,
        Some(("no_ready_instruments".to_owned(), None))
    );
    assert_eq!(
        world.read_attempt(owner_cash, today).await,
        Some(("published".to_owned(), None))
    );

    let pubs = world.list_publications(owner_cash).await;
    assert_eq!(pubs.len(), 1);
    assert_eq!(pubs[0].session_date, today);
    assert_eq!(pubs[0].snapshot_as_of_session, settled);
    assert_eq!(pubs[0].evaluated_count, 2);
    assert_eq!(pubs[0].selected_count, 0);
    assert_eq!(pubs[0].cash_weight_bps, 10_000);
    let items = pubs[0].items.as_array().expect("items array");
    assert_eq!(items.len(), 2);
    for item in items {
        assert_eq!(item["reason"], "CONDITION_NOT_BULLISH");
        assert!(item["recommendation_order"].is_null());
        assert_eq!(item["target_weight_bps"], 0);
    }

    world.teardown().await;
}

#[tokio::test]
async fn daily_concurrent_cycles_restart_and_same_day_immutability() {
    let Some(world) = DailyWorld::create().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let today = NaiveDate::from_ymd_opt(2026, 12, 16).expect("today");
    let settled = NaiveDate::from_ymd_opt(2026, 12, 15).expect("settled");
    let td_settled = TradingDate::parse("2026-12-15").expect("settled");
    world.set_daily_now("2026-12-16T17:00:00+09:00").await;
    world
        .seed_calendar(settled, "TRADING", "2026-12-15T16:00:00+09:00", None)
        .await;
    world
        .seed_calendar(today, "TRADING", "2026-12-16T16:00:00+09:00", None)
        .await;

    let owner = world.seed_owner("concurrent-restart").await;
    assert!(world.set_daily_enabled(owner, true, "conc-on").await);
    let queue = build_queue(&world.worker_pool);
    let adapter = CountingAdapter::default();
    for (idx, sym) in ["110001", "110002", "110003"].iter().enumerate() {
        world
            .add_and_publish_ready(
                &queue,
                &adapter,
                owner,
                sym,
                td_settled,
                &format!("conc-{idx}"),
            )
            .await;
    }

    // Pre-commit abort check: an invalid publication attempt rolled back leaves
    // zero partial publication or attempt rows before the real cycle runs.
    let setting_id: Uuid = sqlx::query_scalar(
        "SELECT id FROM public.owner_equity_daily_settings WHERE owner_user_id = $1",
    )
    .bind(owner)
    .fetch_one(&world.worker_pool)
    .await
    .expect("setting id");
    let snapshot_id: Uuid = sqlx::query_scalar(
        "SELECT id FROM public.owner_equity_signal_snapshots
          WHERE owner_user_id = $1 AND as_of_session = $2 AND published_at IS NOT NULL
          ORDER BY published_at DESC LIMIT 1",
    )
    .bind(owner)
    .bind(settled)
    .fetch_one(&world.worker_pool)
    .await
    .expect("snapshot id");
    let mut aborted_tx = world.worker_pool.begin().await.expect("abort tx");
    let insert_err = sqlx::query(
        "INSERT INTO public.owner_equity_daily_publications (
             id, owner_user_id, setting_id, session_date,
             signal_snapshot_id, snapshot_published_at, snapshot_universe_sha256,
             signal_code_commit, factor_version, rule_version,
             evaluated_count, selected_count, cash_weight_bps, items
         ) VALUES (
             gen_random_uuid(), $1, $2, $3,
             $4, now(), $5, $6,
             'owner-equity-v2-price-volume-factors-v1',
             'owner-equity-daily-bullish-top5-20pct-v1',
             1, 0, 10000, '[{}]'::jsonb
         )",
    )
    .bind(owner)
    .bind(setting_id)
    .bind(today)
    .bind(snapshot_id)
    .bind(format!("sha256:{}", "a".repeat(64)))
    .bind(CODE_COMMIT)
    .execute(&mut *aborted_tx)
    .await
    .expect_err("tampered insert rejected by trigger");
    assert_eq!(
        insert_err
            .as_database_error()
            .and_then(|db_err| db_err.code())
            .as_deref(),
        Some("23514")
    );
    aborted_tx.rollback().await.expect("rollback aborted tx");
    assert!(world.list_publications(owner).await.is_empty());
    assert!(world.read_attempt(owner, today).await.is_none());

    // Two concurrent cycles serialize via owner advisory lock: 1 published, 1 already_published, 1 DB row.
    let (r1, r2) = tokio::join!(
        run_owner_equity_daily_cycle(&world.worker_pool),
        run_owner_equity_daily_cycle(&world.worker_pool)
    );
    let r1 = r1.expect("first concurrent cycle");
    let r2 = r2.expect("second concurrent cycle");
    assert_eq!(r1.failed, 0);
    assert_eq!(r2.failed, 0);
    assert_eq!(r1.published + r2.published, 1);
    assert_eq!(r1.already_published + r2.already_published, 1);

    let pubs_after_first = world.list_publications(owner).await;
    assert_eq!(pubs_after_first.len(), 1);
    assert_eq!(pubs_after_first[0].session_date, today);
    assert_eq!(pubs_after_first[0].snapshot_as_of_session, settled);
    let original_id = pubs_after_first[0].id;
    let original_items = pubs_after_first[0].items.clone();

    // Post-commit restart after a later same-day snapshot update preserves the exact original publication_id and items.
    world.set_daily_now("2026-12-16T17:30:00+09:00").await;
    world
        .add_and_publish_ready(&queue, &adapter, owner, "110006", td_settled, "conc-late-4")
        .await;
    let restart_report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("same-day restart cycle");
    assert_eq!(
        restart_report,
        OwnerEquityDailyCycleReport {
            enabled_owners: 1,
            published: 0,
            already_published: 1,
            deferred: 0,
            failed: 0,
        }
    );
    let pubs_after_restart = world.list_publications(owner).await;
    assert_eq!(pubs_after_restart.len(), 1);
    assert_eq!(pubs_after_restart[0].id, original_id);
    assert_eq!(pubs_after_restart[0].evaluated_count, 3);
    assert_eq!(pubs_after_restart[0].items, original_items);

    world.teardown().await;
}

async fn wait_for_worker_lock(admin_pool: &PgPool, wait_events: &[&str]) {
    let expected: Vec<String> = wait_events
        .iter()
        .map(|event| (*event).to_owned())
        .collect();
    let deadline = tokio::time::Instant::now() + Duration::from_secs(5);
    loop {
        let waiting: bool = sqlx::query_scalar(
            "SELECT EXISTS (
                 SELECT 1
                   FROM pg_catalog.pg_stat_activity
                  WHERE datname = current_database()
                    AND usename = 'worker'
                    AND state = 'active'
                    AND wait_event_type = 'Lock'
                    AND wait_event = ANY($1)
             )",
        )
        .bind(&expected)
        .fetch_one(admin_pool)
        .await
        .expect("query worker lock wait_event");
        if waiting {
            return;
        }
        assert!(
            tokio::time::Instant::now() < deadline,
            "timed out waiting for worker Lock wait_event in {expected:?}"
        );
        tokio::time::sleep(Duration::from_millis(10)).await;
    }
}

#[tokio::test]
async fn daily_concurrent_disable_and_entitlement_revocation_block_publish() {
    let Some(world) = DailyWorld::create().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let today = NaiveDate::from_ymd_opt(2026, 12, 16).expect("today");
    let settled = NaiveDate::from_ymd_opt(2026, 12, 15).expect("settled");
    let td_settled = TradingDate::parse("2026-12-15").expect("settled");
    world.set_daily_now("2026-12-16T17:00:00+09:00").await;
    world
        .seed_calendar(settled, "TRADING", "2026-12-15T16:00:00+09:00", None)
        .await;
    world
        .seed_calendar(today, "TRADING", "2026-12-16T16:00:00+09:00", None)
        .await;

    let queue = build_queue(&world.worker_pool);
    let adapter = CountingAdapter::default();

    // Race A: concurrent disable commits before worker finishes -> 0 publications, attempt 'off'.
    let owner_disable = world.seed_owner("race-disable").await;
    assert!(
        world
            .set_daily_enabled(owner_disable, true, "race-disable-on")
            .await
    );
    world
        .add_and_publish_ready(
            &queue,
            &adapter,
            owner_disable,
            "110002",
            td_settled,
            "race-disable-inst",
        )
        .await;

    let mut disable_tx = world.app_pool.begin().await.expect("disable race tx");
    sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
        .bind(owner_disable.to_string())
        .execute(&mut *disable_tx)
        .await
        .expect("set actor GUC for race disable");
    let effective: bool = sqlx::query_scalar(
        "SELECT public.set_owner_equity_daily_enabled(false, 'race-disable-off')",
    )
    .fetch_one(&mut *disable_tx)
    .await
    .expect("uncommitted disable acquires owner lock");
    assert!(!effective);

    let worker_pool_a = world.worker_pool.clone();
    let cycle_a = tokio::spawn(async move { run_owner_equity_daily_cycle(&worker_pool_a).await });
    wait_for_worker_lock(&world.db.pool, &["advisory"]).await;
    assert!(
        !cycle_a.is_finished(),
        "daily cycle must serialize behind the owner advisory lock held by concurrent disable"
    );
    disable_tx.commit().await.expect("commit disable race tx");

    let report_a = cycle_a
        .await
        .expect("cycle_a join")
        .expect("cycle_a succeeds");
    assert_eq!(report_a.published, 0);
    assert_eq!(report_a.deferred, 1);
    assert_eq!(
        world.read_attempt(owner_disable, today).await,
        Some(("off".to_owned(), None))
    );
    assert!(world.list_publications(owner_disable).await.is_empty());

    // Race B: concurrent entitlement revocation commits before worker locks entitlements -> 0 publications, attempt 'rights_unavailable'.
    let owner_revoke = world.seed_owner("race-revoke").await;
    assert!(
        world
            .set_daily_enabled(owner_revoke, true, "race-revoke-on")
            .await
    );
    world
        .add_and_publish_ready(
            &queue,
            &adapter,
            owner_revoke,
            "110002",
            td_settled,
            "race-revoke-inst",
        )
        .await;

    let mut revoke_tx = world.owner_pool.begin().await.expect("revoke race tx");
    sqlx::query(
        "UPDATE public.data_entitlements
            SET status = 'REVOKED'
          WHERE managed_by = $1",
    )
    .bind(owner_revoke)
    .execute(&mut *revoke_tx)
    .await
    .expect("uncommitted revocation locks entitlement row");

    let worker_pool_b = world.worker_pool.clone();
    let cycle_b = tokio::spawn(async move { run_owner_equity_daily_cycle(&worker_pool_b).await });
    wait_for_worker_lock(&world.db.pool, &["transactionid", "tuple"]).await;
    assert!(
        !cycle_b.is_finished(),
        "daily cycle must wait on FOR SHARE OF entitlement when revocation is in flight"
    );
    revoke_tx.commit().await.expect("commit revoke race tx");

    let report_b = cycle_b
        .await
        .expect("cycle_b join")
        .expect("cycle_b succeeds");
    assert_eq!(report_b.published, 0);
    assert_eq!(report_b.deferred, 1);
    assert_eq!(
        world.read_attempt(owner_revoke, today).await,
        Some(("rights_unavailable".to_owned(), None))
    );
    assert!(world.list_publications(owner_revoke).await.is_empty());

    world.teardown().await;
}

#[tokio::test]
async fn daily_off_account_zero_publications_zero_extra_provider_gets_and_nonblocking_capture() {
    let Some(world) = DailyWorld::create().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let today = NaiveDate::from_ymd_opt(2026, 12, 16).expect("today");
    let settled = NaiveDate::from_ymd_opt(2026, 12, 15).expect("settled");
    let td_settled = TradingDate::parse("2026-12-15").expect("settled");
    world.set_daily_now("2026-12-16T17:00:00+09:00").await;
    world
        .seed_calendar(settled, "TRADING", "2026-12-15T16:00:00+09:00", None)
        .await;
    world
        .seed_calendar(today, "TRADING", "2026-12-16T16:00:00+09:00", None)
        .await;

    let queue = build_queue(&world.worker_pool);

    // Compare identical V2 collection for OFF (default) vs ON accounts -> +0 extra provider calls.
    let owner_off = world.seed_owner("off-default").await;
    let owner_explicit_off = world.seed_owner("off-explicit").await;
    assert!(
        world
            .set_daily_enabled(owner_explicit_off, true, "exp-on")
            .await
    );
    assert!(
        !world
            .set_daily_enabled(owner_explicit_off, false, "exp-off")
            .await
    );
    let owner_on = world.seed_owner("on-compare").await;
    assert!(world.set_daily_enabled(owner_on, true, "on-cmp").await);

    let off_adapter = CountingAdapter::default();
    let on_adapter = CountingAdapter::default();
    for (idx, sym) in ["110001", "110002", "110003"].iter().enumerate() {
        world
            .add_and_publish_ready(
                &queue,
                &off_adapter,
                owner_off,
                sym,
                td_settled,
                &format!("off-v2-{idx}"),
            )
            .await;
        world
            .add_and_publish_ready(
                &queue,
                &on_adapter,
                owner_on,
                sym,
                td_settled,
                &format!("on-v2-{idx}"),
            )
            .await;
    }
    let explicit_off_adapter = CountingAdapter::default();
    world
        .add_and_publish_ready(
            &queue,
            &explicit_off_adapter,
            owner_explicit_off,
            "110002",
            td_settled,
            "exp-off-v2",
        )
        .await;

    let off_counts = off_adapter.counts();
    assert_eq!(off_counts, (3, 3, 3, 3));
    assert_eq!(
        on_adapter.counts(),
        off_counts,
        "V2 collection with Daily ON must perform +0 additional provider calls vs OFF"
    );

    let report = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("on vs off daily cycle");
    assert_eq!(
        report,
        OwnerEquityDailyCycleReport {
            enabled_owners: 1,
            published: 1,
            already_published: 0,
            deferred: 0,
            failed: 0,
        }
    );
    assert_eq!(
        on_adapter.counts(),
        off_counts,
        "daily publication must perform +0 provider calls"
    );
    assert!(world.list_publications(owner_off).await.is_empty());
    assert!(world.list_publications(owner_explicit_off).await.is_empty());
    let on_pubs = world.list_publications(owner_on).await;
    assert_eq!(on_pubs.len(), 1);
    assert_eq!(on_pubs[0].session_date, today);
    assert_eq!(on_pubs[0].snapshot_as_of_session, settled);
    world.set_daily_enabled(owner_on, false, "on-cmp-off").await;

    // Slow in-flight V2 capture for a 3rd instrument must NOT block Daily publication of the 2 READY instruments.
    let owner_slow = world.seed_owner("slow-capture").await;
    assert!(world.set_daily_enabled(owner_slow, true, "slow-on").await);
    let fast_adapter = CountingAdapter::default();
    world
        .add_and_publish_ready(
            &queue,
            &fast_adapter,
            owner_slow,
            "110001",
            td_settled,
            "slow-1",
        )
        .await;
    world
        .add_and_publish_ready(
            &queue,
            &fast_adapter,
            owner_slow,
            "110002",
            td_settled,
            "slow-2",
        )
        .await;

    world
        .enqueue_add_job(owner_slow, "110003", td_settled, "slow-3")
        .await;
    let slow_claim = queue
        .claim_next_for("slow-v2-worker", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim slow v2 job")
        .expect("slow v2 job exists");
    let backfill_started = Arc::new(Notify::new());
    let release_backfill = Arc::new(Notify::new());
    let blocking_adapter = BlockingBackfillAdapter {
        inner: fast_adapter,
        backfill_started: Arc::clone(&backfill_started),
        release_backfill: Arc::clone(&release_backfill),
    };
    let slow_pool = world.worker_pool.clone();
    let slow_queue = build_queue(&slow_pool);
    let slow_task = tokio::spawn(async move {
        process_owner_equity_claim(&slow_pool, &slow_queue, &slow_claim, &blocking_adapter).await
    });

    tokio::time::timeout(Duration::from_secs(5), backfill_started.notified())
        .await
        .expect("slow V2 capture entered backfill");

    let nonblocking_report = tokio::time::timeout(
        Duration::from_secs(5),
        run_owner_equity_daily_cycle(&world.worker_pool),
    )
    .await
    .expect("daily cycle must not block on slow in-flight V2 capture")
    .expect("daily cycle succeeds during slow V2 capture");
    assert_eq!(nonblocking_report.published, 1);

    let pubs_during_capture = world.list_publications(owner_slow).await;
    assert_eq!(pubs_during_capture.len(), 1);
    assert_eq!(pubs_during_capture[0].evaluated_count, 2);
    let published_id = pubs_during_capture[0].id;

    release_backfill.notify_one();
    let slow_outcome = slow_task
        .await
        .expect("slow task join")
        .expect("slow V2 capture finishes cleanly");
    assert_eq!(slow_outcome, OwnerEquityRunOutcome::Published);

    let pubs_after_capture = world.list_publications(owner_slow).await;
    assert_eq!(pubs_after_capture.len(), 1);
    assert_eq!(pubs_after_capture[0].id, published_id);
    assert_eq!(pubs_after_capture[0].evaluated_count, 2);

    world.teardown().await;
}

#[tokio::test]
async fn daily_isolates_overlap_conflicted_symbol_and_defers_when_all_ready_are_isolated() {
    let Some(world) = DailyWorld::create().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };

    let today = NaiveDate::from_ymd_opt(2026, 12, 16).expect("today");
    let settled = NaiveDate::from_ymd_opt(2026, 12, 15).expect("settled");
    let td_settled = TradingDate::parse("2026-12-15").expect("settled");
    let td_t5 = TradingDate::parse("2026-12-10").expect("t-5");
    world.set_daily_now("2026-12-16T17:00:00+09:00").await;
    world
        .seed_calendar(settled, "TRADING", "2026-12-15T16:00:00+09:00", None)
        .await;
    world
        .seed_calendar(today, "TRADING", "2026-12-16T16:00:00+09:00", None)
        .await;

    let queue = build_queue(&world.worker_pool);

    // Case 1: Stock A (110003) and Stock B (110002) both start READY at T-5.
    // Stock B fails incremental gen 2 with INCREMENTAL_OVERLAP_CHANGED, while Stock A
    // advances to T-1. V2 snapshot and Daily both isolate Stock B and publish Stock A only.
    let owner_partial = world.seed_owner("overlap-partial").await;
    assert!(
        world
            .set_daily_enabled(owner_partial, true, "partial-on")
            .await
    );
    let partial_adapter = CountingAdapter::default();
    let membership_a = world
        .add_and_publish_ready(
            &queue,
            &partial_adapter,
            owner_partial,
            "110003",
            td_t5,
            "partial-a-gen1",
        )
        .await;
    let membership_b = world
        .add_and_publish_ready(
            &queue,
            &partial_adapter,
            owner_partial,
            "110002",
            td_t5,
            "partial-b-gen1",
        )
        .await;

    world
        .enqueue_incremental_job(
            owner_partial,
            membership_b,
            "110002",
            2,
            td_settled,
            "partial-b-gen2-conflict",
        )
        .await;
    let conflict_claim = queue
        .claim_next_for("overlap-v2-worker", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim overlap conflict job")
        .expect("overlap conflict job exists");
    assert_eq!(
        conflict_claim.job.payload_json["membership_id"].as_str(),
        Some(membership_b.to_string().as_str())
    );
    let conflict_adapter = OverlapFailingAdapter {
        inner: partial_adapter.clone(),
        conflict_session: td_t5,
    };
    let conflict_outcome = process_owner_equity_claim(
        &world.worker_pool,
        &queue,
        &conflict_claim,
        &conflict_adapter,
    )
    .await
    .expect("process overlap conflict job");
    assert_eq!(conflict_outcome, OwnerEquityRunOutcome::Failed);
    let settled_conflict: (String, Option<String>) =
        sqlx::query_as("SELECT status::text, error_code FROM public.jobs WHERE id = $1")
            .bind(conflict_claim.job.id)
            .fetch_one(&world.worker_pool)
            .await
            .expect("conflict job settled");
    assert_eq!(
        settled_conflict,
        (
            "FAILED".to_owned(),
            Some("INCREMENTAL_OVERLAP_CHANGED".to_owned())
        )
    );

    world
        .enqueue_incremental_job(
            owner_partial,
            membership_a,
            "110003",
            2,
            td_settled,
            "partial-a-gen2-settled",
        )
        .await;
    let healthy_claim = queue
        .claim_next_for("overlap-v2-worker", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim healthy incremental job")
        .expect("healthy incremental job exists");
    assert_eq!(
        healthy_claim.job.payload_json["membership_id"].as_str(),
        Some(membership_a.to_string().as_str())
    );
    let healthy_outcome =
        process_owner_equity_claim(&world.worker_pool, &queue, &healthy_claim, &partial_adapter)
            .await
            .expect("process healthy incremental job");
    assert_eq!(healthy_outcome, OwnerEquityRunOutcome::Published);

    let report_partial = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("daily cycle with single isolated symbol");
    assert_eq!(
        report_partial,
        OwnerEquityDailyCycleReport {
            enabled_owners: 1,
            published: 1,
            already_published: 0,
            deferred: 0,
            failed: 0,
        }
    );
    assert_eq!(
        world.read_attempt(owner_partial, today).await,
        Some(("published".to_owned(), None))
    );
    let pubs_partial = world.list_publications(owner_partial).await;
    assert_eq!(pubs_partial.len(), 1);
    assert_eq!(pubs_partial[0].session_date, today);
    assert_eq!(pubs_partial[0].snapshot_as_of_session, settled);
    assert_eq!(pubs_partial[0].evaluated_count, 1);
    assert_eq!(pubs_partial[0].selected_count, 1);
    assert_eq!(pubs_partial[0].cash_weight_bps, 8_000);
    let items_partial = pubs_partial[0].items.as_array().expect("items array");
    assert_eq!(items_partial.len(), 1);
    assert_eq!(items_partial[0]["instrument_id"], "110003.KRX");
    assert_eq!(items_partial[0]["membership_id"], membership_a.to_string());
    assert_eq!(items_partial[0]["generation"], 2);

    world
        .set_daily_enabled(owner_partial, false, "partial-off")
        .await;

    // Case 2: ALL READY stocks are overlap-isolated -> Daily defers with
    // waiting_for_inputs / ready_bars_pending and publishes 0 rows.
    let owner_all_isolated = world.seed_owner("overlap-all-isolated").await;
    assert!(
        world
            .set_daily_enabled(owner_all_isolated, true, "all-isolated-on")
            .await
    );
    let isolated_adapter = CountingAdapter::default();
    let only_membership = world
        .add_and_publish_ready(
            &queue,
            &isolated_adapter,
            owner_all_isolated,
            "110002",
            td_t5,
            "all-isolated-gen1",
        )
        .await;
    world
        .enqueue_incremental_job(
            owner_all_isolated,
            only_membership,
            "110002",
            2,
            td_settled,
            "all-isolated-gen2-conflict",
        )
        .await;
    let only_conflict_claim = queue
        .claim_next_for("overlap-v2-worker", OWNER_EQUITY_V2_JOB_TYPE)
        .await
        .expect("claim all-isolated overlap conflict job")
        .expect("all-isolated overlap conflict job exists");
    assert_eq!(
        only_conflict_claim.job.payload_json["membership_id"].as_str(),
        Some(only_membership.to_string().as_str())
    );
    let all_conflict_adapter = OverlapFailingAdapter {
        inner: isolated_adapter,
        conflict_session: td_t5,
    };
    let only_conflict_outcome = process_owner_equity_claim(
        &world.worker_pool,
        &queue,
        &only_conflict_claim,
        &all_conflict_adapter,
    )
    .await
    .expect("process all-isolated overlap conflict job");
    assert_eq!(only_conflict_outcome, OwnerEquityRunOutcome::Failed);

    let report_all_isolated = run_owner_equity_daily_cycle(&world.worker_pool)
        .await
        .expect("daily cycle with all READY symbols isolated");
    assert_eq!(
        report_all_isolated,
        OwnerEquityDailyCycleReport {
            enabled_owners: 1,
            published: 0,
            already_published: 0,
            deferred: 1,
            failed: 0,
        }
    );
    assert_eq!(
        world.read_attempt(owner_all_isolated, today).await,
        Some((
            "waiting_for_inputs".to_owned(),
            Some("ready_bars_pending".to_owned())
        ))
    );
    assert!(world.list_publications(owner_all_isolated).await.is_empty());

    world.teardown().await;
}

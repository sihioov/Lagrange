//! Owner-only registered-equity daily publication from immutable V2 signal rows.
//!
//! This path is provider-free. It shares the existing V2 runner pool, serializes
//! with Owner membership changes, and writes one complete publication per
//! enabled setting and KRX session date.

use std::collections::{BTreeMap, BTreeSet};

use chrono::{NaiveDate, NaiveTime, Utc};
use domain::{OwnerEquityUniverseHash, TradingDate};
use factor_engine::{
    OWNER_EQUITY_DAILY_SELECTION_VERSION, OwnerEquityDailySelectionReason,
    OwnerEquitySignalSnapshotReplay, owner_equity_v2::OwnerEquitySignalRow,
    select_owner_equity_daily,
};
use serde_json::{Value, json};
use sqlx::{FromRow, PgPool, Postgres, Transaction};
use uuid::Uuid;

const DAILY_OPEN: NaiveTime = NaiveTime::from_hms_opt(16, 30, 0).expect("valid daily start");
const DAILY_CUTOFF: NaiveTime = NaiveTime::from_hms_opt(18, 30, 0).expect("valid daily cutoff");
const DAILY_ENTITLEMENT_DATASET: &str = "krx_eod_bars";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum WaitingReason {
    ReadyBarsPending,
    SnapshotMissing,
    SnapshotGenerationMismatch,
    SnapshotVersionUnsupported,
    SnapshotVerificationFailed,
}

impl WaitingReason {
    const fn as_str(self) -> &'static str {
        match self {
            Self::ReadyBarsPending => "ready_bars_pending",
            Self::SnapshotMissing => "snapshot_missing",
            Self::SnapshotGenerationMismatch => "snapshot_generation_mismatch",
            Self::SnapshotVersionUnsupported => "snapshot_version_unsupported",
            Self::SnapshotVerificationFailed => "snapshot_verification_failed",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum AttemptReason {
    Off,
    NoInstruments,
    NoReadyInstruments,
    MarketHoliday,
    CalendarUnverified,
    OutsideWindow,
    WaitingForInputs(WaitingReason),
    RightsUnavailable,
    Published,
    Missed,
}

impl AttemptReason {
    const fn as_str(self) -> &'static str {
        match self {
            Self::Off => "off",
            Self::NoInstruments => "no_instruments",
            Self::NoReadyInstruments => "no_ready_instruments",
            Self::MarketHoliday => "market_holiday",
            Self::CalendarUnverified => "calendar_unverified",
            Self::OutsideWindow => "outside_window",
            Self::WaitingForInputs(_) => "waiting_for_inputs",
            Self::RightsUnavailable => "rights_unavailable",
            Self::Published => "published",
            Self::Missed => "missed",
        }
    }

    const fn waiting_reason(self) -> Option<&'static str> {
        match self {
            Self::WaitingForInputs(waiting_reason) => Some(waiting_reason.as_str()),
            _ => None,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum OwnerCycleOutcome {
    Published,
    AlreadyPublished,
    Deferred,
}

#[derive(Debug, Default, Clone, Copy, PartialEq, Eq)]
pub struct OwnerEquityDailyCycleReport {
    pub enabled_owners: usize,
    pub published: usize,
    pub already_published: usize,
    pub deferred: usize,
    pub failed: usize,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, thiserror::Error)]
pub enum OwnerEquityDailyError {
    #[error("owner equity daily publication database is unavailable")]
    Database,
}

#[derive(Debug, FromRow)]
struct DailyClock {
    session_date: NaiveDate,
    session_time: NaiveTime,
}

#[derive(Debug, FromRow)]
struct SettingRow {
    id: Uuid,
    enabled: bool,
}

#[derive(Debug, FromRow)]
struct MembershipRow {
    id: Uuid,
    instrument_id: String,
    state: String,
}

#[derive(Debug, FromRow)]
struct CurrentReadyGeneration {
    membership_id: Uuid,
    instrument_id: String,
    generation_id: Uuid,
    generation: i64,
    last_session: Option<NaiveDate>,
    observed_sessions: i32,
    minimum_observed_sessions: i32,
    raw_manifest_sha256: String,
    artifact_manifest_sha256: String,
    entitlement_sha256: String,
    capture_code_commit: String,
    materializer_code_commit: String,
}

#[derive(Debug, FromRow)]
struct SignalSnapshotHeader {
    id: Uuid,
    as_of_session: NaiveDate,
    published_at: Option<chrono::DateTime<Utc>>,
    universe_sha256: String,
    row_count: i32,
    signal_code_commit: String,
    factor_version: Option<String>,
}

#[derive(Debug, FromRow)]
struct SignalSnapshotRow {
    instrument_id: String,
    membership_id: Uuid,
    generation_id: Uuid,
    generation: i64,
    rank: i32,
    signals_json: Value,
    display_name: Option<String>,
}

#[derive(Debug, Clone)]
struct DailyItemContext {
    membership_id: Uuid,
    generation_id: Uuid,
    generation: i64,
    display_name: Option<String>,
}

#[derive(Debug)]
struct ValidatedDailySnapshot {
    header: SignalSnapshotHeader,
    signal_rows: Vec<OwnerEquitySignalRow>,
    source_pairs: BTreeSet<(String, String)>,
    universe_sha256: OwnerEquityUniverseHash,
    item_contexts: Vec<DailyItemContext>,
}

/// Run one sequential pass over enabled settings. The daemon invokes this from
/// a separate timer task so an in-progress provider capture does not delay it.
pub async fn run_owner_equity_daily_cycle(
    pool: &PgPool,
) -> Result<OwnerEquityDailyCycleReport, OwnerEquityDailyError> {
    let owners: Vec<Uuid> = sqlx::query_scalar(
        "SELECT owner_user_id
           FROM public.owner_equity_daily_settings
          WHERE enabled
          ORDER BY owner_user_id",
    )
    .fetch_all(pool)
    .await
    .map_err(|_| OwnerEquityDailyError::Database)?;

    let mut report = OwnerEquityDailyCycleReport {
        enabled_owners: owners.len(),
        ..OwnerEquityDailyCycleReport::default()
    };
    for owner in owners {
        match run_owner_equity_daily_once(pool, owner).await {
            Ok(OwnerCycleOutcome::Published) => report.published += 1,
            Ok(OwnerCycleOutcome::AlreadyPublished) => report.already_published += 1,
            Ok(OwnerCycleOutcome::Deferred) => report.deferred += 1,
            Err(OwnerEquityDailyError::Database) => report.failed += 1,
        }
    }
    Ok(report)
}

async fn run_owner_equity_daily_once(
    pool: &PgPool,
    owner: Uuid,
) -> Result<OwnerCycleOutcome, OwnerEquityDailyError> {
    let mut tx = pool
        .begin()
        .await
        .map_err(|_| OwnerEquityDailyError::Database)?;
    prepare_transaction(&mut tx, owner).await?;

    let is_owner: bool = sqlx::query_scalar("SELECT public.lock_owner_equity_daily_owner($1)")
        .bind(owner)
        .fetch_one(&mut *tx)
        .await
        .map_err(|_| OwnerEquityDailyError::Database)?;
    if !is_owner {
        tx.rollback()
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
        return Ok(OwnerCycleOutcome::Deferred);
    }

    let setting: Option<SettingRow> = sqlx::query_as(
        "SELECT id, enabled
           FROM public.owner_equity_daily_settings
          WHERE owner_user_id = $1",
    )
    .bind(owner)
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| OwnerEquityDailyError::Database)?;
    let Some(setting) = setting else {
        tx.rollback()
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
        return Ok(OwnerCycleOutcome::Deferred);
    };

    let clock = database_clock(&mut tx).await?;
    let previous_publication =
        publication_exists(&mut tx, owner, setting.id, clock.session_date).await?;
    if previous_publication {
        record_attempt(&mut tx, owner, clock.session_date, AttemptReason::Published).await?;
        tx.commit()
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
        return Ok(OwnerCycleOutcome::AlreadyPublished);
    }

    let reason = if !setting.enabled {
        Some(AttemptReason::Off)
    } else {
        None
    };
    if let Some(reason) = reason {
        record_attempt(&mut tx, owner, clock.session_date, reason).await?;
        tx.commit()
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
        return Ok(OwnerCycleOutcome::Deferred);
    }

    let calendar_session: Option<String> =
        sqlx::query_scalar("SELECT public.lock_owner_equity_daily_calendar($1)")
            .bind(clock.session_date)
            .fetch_one(&mut *tx)
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
    let reason = match calendar_session.as_deref() {
        None => Some(AttemptReason::CalendarUnverified),
        Some("CLOSED") => Some(AttemptReason::MarketHoliday),
        Some("TRADING") if clock.session_time < DAILY_OPEN => Some(AttemptReason::OutsideWindow),
        Some("TRADING") if clock.session_time >= DAILY_CUTOFF => Some(AttemptReason::Missed),
        Some("TRADING") => None,
        Some(_) => Some(AttemptReason::CalendarUnverified),
    };
    if let Some(reason) = reason {
        record_attempt(&mut tx, owner, clock.session_date, reason).await?;
        tx.commit()
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
        return Ok(OwnerCycleOutcome::Deferred);
    }

    let signal_as_of: Option<NaiveDate> =
        sqlx::query_scalar("SELECT public.owner_equity_v2_settled_session($1)")
            .bind(clock.session_date)
            .fetch_one(&mut *tx)
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
    let Some(signal_as_of) = signal_as_of else {
        record_attempt(
            &mut tx,
            owner,
            clock.session_date,
            AttemptReason::CalendarUnverified,
        )
        .await?;
        tx.commit()
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
        return Ok(OwnerCycleOutcome::Deferred);
    };

    let memberships: Vec<MembershipRow> = sqlx::query_as(
        "SELECT id, instrument_id, state
           FROM public.owner_equity_memberships
          WHERE owner_user_id = $1
            AND state <> 'DISABLED'
          ORDER BY id
          FOR UPDATE",
    )
    .bind(owner)
    .fetch_all(&mut *tx)
    .await
    .map_err(|_| OwnerEquityDailyError::Database)?;
    let active_instruments = memberships
        .iter()
        .map(|membership| membership.instrument_id.as_str())
        .collect::<BTreeSet<_>>();
    let active_count = memberships.len();
    let ready_count = memberships
        .iter()
        .filter(|membership| membership.state == "READY")
        .count();
    let reason = if active_instruments.len() != active_count {
        Some(AttemptReason::WaitingForInputs(
            WaitingReason::SnapshotVerificationFailed,
        ))
    } else if active_count == 0 {
        Some(AttemptReason::NoInstruments)
    } else if ready_count == 0 {
        Some(AttemptReason::NoReadyInstruments)
    } else {
        None
    };
    if let Some(reason) = reason {
        record_attempt(&mut tx, owner, clock.session_date, reason).await?;
        tx.commit()
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
        return Ok(OwnerCycleOutcome::Deferred);
    }

    let isolated_memberships = isolated_ready_memberships(&mut tx, owner).await?;
    let eligible_ready_count = memberships
        .iter()
        .filter(|membership| {
            membership.state == "READY" && !isolated_memberships.contains(&membership.id)
        })
        .count();
    if eligible_ready_count == 0 {
        record_attempt(
            &mut tx,
            owner,
            clock.session_date,
            AttemptReason::WaitingForInputs(WaitingReason::ReadyBarsPending),
        )
        .await?;
        tx.commit()
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
        return Ok(OwnerCycleOutcome::Deferred);
    }

    let current_generations = current_ready_generations(&mut tx, owner).await?;
    if let Some(waiting_reason) =
        classify_ready_generations(&current_generations, eligible_ready_count, signal_as_of)
    {
        record_attempt(
            &mut tx,
            owner,
            clock.session_date,
            AttemptReason::WaitingForInputs(waiting_reason),
        )
        .await?;
        tx.commit()
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
        return Ok(OwnerCycleOutcome::Deferred);
    }

    let header = latest_signal_snapshot(&mut tx, owner, signal_as_of).await?;
    let Some(header) = header else {
        record_attempt(
            &mut tx,
            owner,
            clock.session_date,
            AttemptReason::WaitingForInputs(WaitingReason::SnapshotMissing),
        )
        .await?;
        tx.commit()
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
        return Ok(OwnerCycleOutcome::Deferred);
    };
    let snapshot_rows = signal_snapshot_rows(&mut tx, owner, header.id).await?;
    let validated =
        match validate_daily_snapshot(header, snapshot_rows, &current_generations, signal_as_of) {
            Ok(snapshot) => snapshot,
            Err(waiting_reason) => {
                record_attempt(
                    &mut tx,
                    owner,
                    clock.session_date,
                    AttemptReason::WaitingForInputs(waiting_reason),
                )
                .await?;
                tx.commit()
                    .await
                    .map_err(|_| OwnerEquityDailyError::Database)?;
                return Ok(OwnerCycleOutcome::Deferred);
            }
        };

    let references = validated
        .source_pairs
        .iter()
        .map(|(reference, _)| reference.clone())
        .collect::<Vec<_>>();
    let entitlement_hashes = validated
        .source_pairs
        .iter()
        .map(|(_, sha256)| sha256.clone())
        .collect::<Vec<_>>();
    let authorized: bool = sqlx::query_scalar(
        "SELECT public.lock_owner_equity_daily_entitlements(
            $1, $2, $3, $4, $5
         )",
    )
    .bind(owner)
    .bind(DAILY_ENTITLEMENT_DATASET)
    .bind(references)
    .bind(entitlement_hashes)
    .bind(clock.session_date)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| OwnerEquityDailyError::Database)?;
    if !authorized {
        record_attempt(
            &mut tx,
            owner,
            clock.session_date,
            AttemptReason::RightsUnavailable,
        )
        .await?;
        tx.commit()
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
        return Ok(OwnerCycleOutcome::Deferred);
    }

    let signal_trading_date = TradingDate::parse(&signal_as_of.to_string())
        .map_err(|_| OwnerEquityDailyError::Database)?;
    let selection = match select_owner_equity_daily(
        &OwnerEquitySignalSnapshotReplay {
            factor_version: validated.header.factor_version.clone(),
            as_of: signal_trading_date,
            universe_sha256: validated.universe_sha256.clone(),
            row_count: validated.signal_rows.len(),
            rows: validated.signal_rows.clone(),
        },
        signal_trading_date,
    ) {
        Ok(selection) => selection,
        Err(_) => {
            record_attempt(
                &mut tx,
                owner,
                clock.session_date,
                AttemptReason::WaitingForInputs(WaitingReason::SnapshotVerificationFailed),
            )
            .await?;
            tx.commit()
                .await
                .map_err(|_| OwnerEquityDailyError::Database)?;
            return Ok(OwnerCycleOutcome::Deferred);
        }
    };

    let items = build_items(
        &selection.rows,
        &validated.signal_rows,
        &validated.item_contexts,
    )
    .map_err(|_| OwnerEquityDailyError::Database)?;

    let final_clock = database_clock(&mut tx).await?;
    if final_clock.session_date != clock.session_date
        || final_clock.session_time < DAILY_OPEN
        || final_clock.session_time >= DAILY_CUTOFF
    {
        record_attempt(&mut tx, owner, clock.session_date, AttemptReason::Missed).await?;
        tx.commit()
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
        return Ok(OwnerCycleOutcome::Deferred);
    }

    let publication_id = Uuid::new_v4();
    let insert = sqlx::query(
        "INSERT INTO public.owner_equity_daily_publications (
             id, owner_user_id, setting_id, session_date,
             signal_snapshot_id, snapshot_published_at, snapshot_universe_sha256,
             signal_code_commit, factor_version, rule_version,
             evaluated_count, selected_count, cash_weight_bps, items
         )
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)",
    )
    .bind(publication_id)
    .bind(owner)
    .bind(setting.id)
    .bind(clock.session_date)
    .bind(validated.header.id)
    .bind(
        validated
            .header
            .published_at
            .ok_or(OwnerEquityDailyError::Database)?,
    )
    .bind(&validated.header.universe_sha256)
    .bind(&validated.header.signal_code_commit)
    .bind(
        validated
            .header
            .factor_version
            .as_deref()
            .ok_or(OwnerEquityDailyError::Database)?,
    )
    .bind(OWNER_EQUITY_DAILY_SELECTION_VERSION)
    .bind(i32::try_from(selection.evaluated_count).map_err(|_| OwnerEquityDailyError::Database)?)
    .bind(i32::try_from(selection.selected_count).map_err(|_| OwnerEquityDailyError::Database)?)
    .bind(i32::from(selection.cash_weight_bps))
    .bind(items)
    .execute(&mut *tx)
    .await;

    if let Err(error) = insert {
        let missed_window = error
            .as_database_error()
            .and_then(|database| database.code())
            .is_some_and(|code| code == "55000");
        tx.rollback()
            .await
            .map_err(|_| OwnerEquityDailyError::Database)?;
        if missed_window {
            record_attempt_in_new_transaction(
                pool,
                owner,
                setting.id,
                clock.session_date,
                AttemptReason::Missed,
            )
            .await?;
            return Ok(OwnerCycleOutcome::Deferred);
        }
        return Err(OwnerEquityDailyError::Database);
    }

    record_attempt(&mut tx, owner, clock.session_date, AttemptReason::Published).await?;
    tx.commit()
        .await
        .map_err(|_| OwnerEquityDailyError::Database)?;
    Ok(OwnerCycleOutcome::Published)
}

async fn prepare_transaction(
    tx: &mut Transaction<'_, Postgres>,
    owner: Uuid,
) -> Result<(), OwnerEquityDailyError> {
    sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
        .bind(owner.to_string())
        .execute(&mut **tx)
        .await
        .map_err(|_| OwnerEquityDailyError::Database)?;
    sqlx::query("SET LOCAL lock_timeout = '5s'")
        .execute(&mut **tx)
        .await
        .map_err(|_| OwnerEquityDailyError::Database)?;
    sqlx::query("SET LOCAL statement_timeout = '30s'")
        .execute(&mut **tx)
        .await
        .map_err(|_| OwnerEquityDailyError::Database)?;
    sqlx::query(
        "SELECT pg_catalog.pg_advisory_xact_lock(
             pg_catalog.hashtextextended($1::text, 0)
         )",
    )
    .bind(owner.to_string())
    .execute(&mut **tx)
    .await
    .map_err(|_| OwnerEquityDailyError::Database)?;
    Ok(())
}

async fn database_clock(
    tx: &mut Transaction<'_, Postgres>,
) -> Result<DailyClock, OwnerEquityDailyError> {
    sqlx::query_as(
        "SELECT local_clock::date AS session_date,
                local_clock::time AS session_time
           FROM (
                SELECT public.owner_equity_daily_now() AT TIME ZONE 'Asia/Seoul'
                       AS local_clock
           ) AS clock",
    )
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| OwnerEquityDailyError::Database)
}

async fn publication_exists(
    tx: &mut Transaction<'_, Postgres>,
    owner: Uuid,
    setting_id: Uuid,
    session_date: NaiveDate,
) -> Result<bool, OwnerEquityDailyError> {
    sqlx::query_scalar(
        "SELECT EXISTS (
             SELECT 1
               FROM public.owner_equity_daily_publications
              WHERE owner_user_id = $1
                AND setting_id = $2
                AND session_date = $3
         )",
    )
    .bind(owner)
    .bind(setting_id)
    .bind(session_date)
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| OwnerEquityDailyError::Database)
}

async fn record_attempt(
    tx: &mut Transaction<'_, Postgres>,
    owner: Uuid,
    session_date: NaiveDate,
    reason: AttemptReason,
) -> Result<(), OwnerEquityDailyError> {
    sqlx::query(
        "INSERT INTO public.owner_equity_daily_attempts AS attempt (
             owner_user_id, session_date, reason, waiting_reason, updated_at
         )
         VALUES ($1, $2, $3, $4, public.owner_equity_daily_now())
         ON CONFLICT (owner_user_id, session_date) DO UPDATE
            SET reason = EXCLUDED.reason,
                waiting_reason = EXCLUDED.waiting_reason,
                updated_at = public.owner_equity_daily_now()
          WHERE attempt.reason IS DISTINCT FROM EXCLUDED.reason
             OR attempt.waiting_reason IS DISTINCT FROM EXCLUDED.waiting_reason",
    )
    .bind(owner)
    .bind(session_date)
    .bind(reason.as_str())
    .bind(reason.waiting_reason())
    .execute(&mut **tx)
    .await
    .map_err(|_| OwnerEquityDailyError::Database)?;
    Ok(())
}

async fn record_attempt_in_new_transaction(
    pool: &PgPool,
    owner: Uuid,
    setting_id: Uuid,
    session_date: NaiveDate,
    reason: AttemptReason,
) -> Result<(), OwnerEquityDailyError> {
    let mut tx = pool
        .begin()
        .await
        .map_err(|_| OwnerEquityDailyError::Database)?;
    prepare_transaction(&mut tx, owner).await?;
    let current_setting: Option<SettingRow> = sqlx::query_as(
        "SELECT id, enabled
           FROM public.owner_equity_daily_settings
          WHERE owner_user_id = $1",
    )
    .bind(owner)
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| OwnerEquityDailyError::Database)?;
    let effective_reason =
        if current_setting.is_some_and(|current| current.id == setting_id && !current.enabled) {
            AttemptReason::Off
        } else if publication_exists(&mut tx, owner, setting_id, session_date).await? {
            AttemptReason::Published
        } else {
            reason
        };
    record_attempt(&mut tx, owner, session_date, effective_reason).await?;
    tx.commit()
        .await
        .map_err(|_| OwnerEquityDailyError::Database)
}

async fn isolated_ready_memberships(
    tx: &mut Transaction<'_, Postgres>,
    owner: Uuid,
) -> Result<BTreeSet<Uuid>, OwnerEquityDailyError> {
    let rows: Vec<Uuid> = sqlx::query_scalar(super::ISOLATED_READY_MEMBERSHIPS_SQL)
        .bind(owner)
        .fetch_all(&mut **tx)
        .await
        .map_err(|_| OwnerEquityDailyError::Database)?;
    Ok(rows.into_iter().collect())
}

async fn current_ready_generations(
    tx: &mut Transaction<'_, Postgres>,
    owner: Uuid,
) -> Result<Vec<CurrentReadyGeneration>, OwnerEquityDailyError> {
    sqlx::query_as(
        "WITH ready_memberships AS MATERIALIZED (
              SELECT membership.id, membership.owner_user_id, membership.instrument_id
                FROM public.owner_equity_memberships AS membership
               WHERE membership.owner_user_id = $1
                 AND membership.state = 'READY'
         ),
         latest_admissions AS MATERIALIZED (
              SELECT DISTINCT ON (admission.membership_id)
                     admission.generation_id, admission.owner_user_id,
                     admission.membership_id, admission.instrument_id,
                     admission.generation, admission.raw_manifest_sha256,
                     admission.artifact_manifest_sha256, admission.entitlement_sha256,
                     admission.capture_code_commit, admission.materializer_code_commit
                FROM public.owner_equity_generation_admissions AS admission
               WHERE admission.owner_user_id = $1
               ORDER BY admission.membership_id, admission.generation DESC
         ),
         overlap_jobs AS MATERIALIZED (
              SELECT DISTINCT
                     overlap_job.payload_json ->> 'membership_id' AS membership_id,
                     overlap_job.payload_json ->> 'expected_generation' AS expected_generation
                FROM public.jobs AS overlap_job
               WHERE overlap_job.owner_user_id = $1
                 AND overlap_job.job_type = 'owner_equity_v2'
                 AND overlap_job.status = 'FAILED'
                 AND overlap_job.error_code = 'INCREMENTAL_OVERLAP_CHANGED'
                 AND overlap_job.payload_json ->> 'action' = 'INCREMENTAL'
         )
         SELECT admission.membership_id, admission.instrument_id, admission.generation_id,
                admission.generation, generation.last_session, generation.observed_sessions,
                generation.minimum_observed_sessions, admission.raw_manifest_sha256,
                admission.artifact_manifest_sha256, admission.entitlement_sha256,
                admission.capture_code_commit, admission.materializer_code_commit
           FROM ready_memberships AS membership
           JOIN latest_admissions AS admission
             ON admission.membership_id = membership.id
            AND admission.owner_user_id = membership.owner_user_id
            AND admission.instrument_id = membership.instrument_id
           JOIN public.owner_equity_instrument_generations AS generation
             ON generation.id = admission.generation_id
            AND generation.owner_user_id = admission.owner_user_id
            AND generation.membership_id = admission.membership_id
            AND generation.instrument_id = admission.instrument_id
            AND generation.generation = admission.generation
          WHERE NOT EXISTS (
                SELECT 1
                  FROM overlap_jobs AS overlap_job
                 WHERE overlap_job.membership_id = membership.id::text
                   AND overlap_job.expected_generation = (admission.generation + 1)::text
          )
          ORDER BY admission.instrument_id",
    )
    .bind(owner)
    .fetch_all(&mut **tx)
    .await
    .map_err(|_| OwnerEquityDailyError::Database)
}

async fn latest_signal_snapshot(
    tx: &mut Transaction<'_, Postgres>,
    owner: Uuid,
    session_date: NaiveDate,
) -> Result<Option<SignalSnapshotHeader>, OwnerEquityDailyError> {
    sqlx::query_as(
        "SELECT id, as_of_session, published_at, universe_sha256, row_count,
                signal_code_commit, factor_version
           FROM public.owner_equity_signal_snapshots
          WHERE owner_user_id = $1
            AND as_of_session = $2
            AND published_at IS NOT NULL
          ORDER BY published_at DESC, id DESC
          LIMIT 1",
    )
    .bind(owner)
    .bind(session_date)
    .fetch_optional(&mut **tx)
    .await
    .map_err(|_| OwnerEquityDailyError::Database)
}

async fn signal_snapshot_rows(
    tx: &mut Transaction<'_, Postgres>,
    owner: Uuid,
    snapshot_id: Uuid,
) -> Result<Vec<SignalSnapshotRow>, OwnerEquityDailyError> {
    sqlx::query_as(
        "SELECT instrument_id, membership_id, generation_id, generation,
                rank, signals_json, display_name
           FROM public.owner_equity_signal_snapshot_rows
          WHERE owner_user_id = $1 AND snapshot_id = $2
          ORDER BY rank",
    )
    .bind(owner)
    .bind(snapshot_id)
    .fetch_all(&mut **tx)
    .await
    .map_err(|_| OwnerEquityDailyError::Database)
}

fn classify_ready_generations(
    current_generations: &[CurrentReadyGeneration],
    eligible_ready_count: usize,
    session_date: NaiveDate,
) -> Option<WaitingReason> {
    if eligible_ready_count == 0 {
        return Some(WaitingReason::ReadyBarsPending);
    }
    if current_generations.iter().any(|generation| {
        generation
            .last_session
            .is_some_and(|date| date > session_date)
    }) {
        return Some(WaitingReason::SnapshotVerificationFailed);
    }
    if current_generations.len() != eligible_ready_count
        || current_generations.iter().any(|generation| {
            generation.last_session != Some(session_date)
                || generation.observed_sessions < generation.minimum_observed_sessions
        })
    {
        return Some(WaitingReason::ReadyBarsPending);
    }
    None
}

fn validate_daily_snapshot(
    header: SignalSnapshotHeader,
    snapshot_rows: Vec<SignalSnapshotRow>,
    current_generations: &[CurrentReadyGeneration],
    session_date: NaiveDate,
) -> Result<ValidatedDailySnapshot, WaitingReason> {
    if header.as_of_session != session_date || header.published_at.is_none() {
        return Err(WaitingReason::SnapshotVerificationFailed);
    }
    if header.factor_version.as_deref() != Some("owner-equity-v2-price-volume-factors-v1") {
        return Err(WaitingReason::SnapshotVersionUnsupported);
    }
    if header.row_count < 0
        || usize::try_from(header.row_count).ok() != Some(snapshot_rows.len())
        || domain::CodeCommit::parse(&header.signal_code_commit).is_err()
    {
        return Err(WaitingReason::SnapshotVerificationFailed);
    }
    if let Some(waiting_reason) =
        classify_ready_generations(current_generations, current_generations.len(), session_date)
    {
        return Err(waiting_reason);
    }
    if snapshot_rows.len() != current_generations.len() {
        return Err(WaitingReason::SnapshotGenerationMismatch);
    }

    let current_by_instrument = current_generations
        .iter()
        .map(|generation| (generation.instrument_id.as_str(), generation))
        .collect::<BTreeMap<_, _>>();
    let mut signal_rows = Vec::with_capacity(snapshot_rows.len());
    let mut source_pairs = BTreeSet::new();
    let mut item_contexts = Vec::with_capacity(snapshot_rows.len());
    let mut seen = BTreeSet::new();

    for (position, snapshot_row) in snapshot_rows.iter().enumerate() {
        let expected_rank =
            i32::try_from(position + 1).map_err(|_| WaitingReason::SnapshotVerificationFailed)?;
        if snapshot_row.rank != expected_rank || !seen.insert(snapshot_row.instrument_id.as_str()) {
            return Err(WaitingReason::SnapshotVerificationFailed);
        }

        let current = current_by_instrument
            .get(snapshot_row.instrument_id.as_str())
            .ok_or(WaitingReason::SnapshotGenerationMismatch)?;
        if snapshot_row.membership_id != current.membership_id
            || snapshot_row.generation_id != current.generation_id
            || snapshot_row.generation != current.generation
        {
            return Err(WaitingReason::SnapshotGenerationMismatch);
        }

        let signal_row: OwnerEquitySignalRow =
            serde_json::from_value(snapshot_row.signals_json.clone())
                .map_err(|_| WaitingReason::SnapshotVerificationFailed)?;
        if signal_row.instrument_id.to_string() != snapshot_row.instrument_id
            || i64::try_from(signal_row.generation.get()).ok() != Some(snapshot_row.generation)
            || signal_row.rank != position + 1
            || signal_row.admission_pins.raw_manifest_sha256.as_str() != current.raw_manifest_sha256
            || signal_row.admission_pins.artifact_manifest_sha256.as_str()
                != current.artifact_manifest_sha256
            || signal_row.admission_pins.entitlement_sha256.as_str() != current.entitlement_sha256
            || signal_row.admission_pins.capture_code_commit.as_str() != current.capture_code_commit
            || signal_row.admission_pins.materializer_code_commit.as_str()
                != current.materializer_code_commit
            || signal_row.source_pins.raw_manifest_sha256.as_str() != current.raw_manifest_sha256
            || signal_row.source_pins.entitlement_sha256.as_str() != current.entitlement_sha256
            || signal_row.source_pins.capture_code_commit.as_str() != current.capture_code_commit
            || signal_row.source_pins.materializer_code_commit.as_str()
                != current.materializer_code_commit
        {
            return Err(WaitingReason::SnapshotVerificationFailed);
        }
        source_pairs.insert((
            signal_row.source_pins.entitlement_reference.clone(),
            signal_row
                .source_pins
                .entitlement_sha256
                .as_str()
                .to_owned(),
        ));
        item_contexts.push(DailyItemContext {
            membership_id: snapshot_row.membership_id,
            generation_id: snapshot_row.generation_id,
            generation: snapshot_row.generation,
            display_name: snapshot_row.display_name.clone(),
        });
        signal_rows.push(signal_row);
    }

    let computed_hash = universe_hash(&signal_rows)?;
    if computed_hash.as_str() != header.universe_sha256 {
        return Err(WaitingReason::SnapshotVerificationFailed);
    }

    Ok(ValidatedDailySnapshot {
        header,
        signal_rows,
        source_pairs,
        universe_sha256: computed_hash,
        item_contexts,
    })
}

fn universe_hash(rows: &[OwnerEquitySignalRow]) -> Result<OwnerEquityUniverseHash, WaitingReason> {
    OwnerEquityUniverseHash::from_active_ready(rows.iter().map(|row| &row.instrument_id))
        .map_err(|_| WaitingReason::SnapshotVerificationFailed)
}

fn build_items(
    selection_rows: &[factor_engine::OwnerEquityDailySelectionRow],
    signal_rows: &[OwnerEquitySignalRow],
    item_contexts: &[DailyItemContext],
) -> Result<Value, ()> {
    if selection_rows.len() != signal_rows.len() || selection_rows.len() != item_contexts.len() {
        return Err(());
    }
    let mut items = Vec::with_capacity(selection_rows.len());
    for ((selection, signal), context) in selection_rows.iter().zip(signal_rows).zip(item_contexts)
    {
        if selection.instrument_id != signal.instrument_id
            || selection.rank != signal.rank
            || context.generation != i64::try_from(signal.generation.get()).map_err(|_| ())?
            || context.membership_id.is_nil()
            || context.generation_id.is_nil()
        {
            return Err(());
        }
        let reason = match selection.reason {
            OwnerEquityDailySelectionReason::Selected => "SELECTED",
            OwnerEquityDailySelectionReason::ConditionNotBullish => "CONDITION_NOT_BULLISH",
            OwnerEquityDailySelectionReason::SelectionLimitReached => "SELECTION_LIMIT_REACHED",
        };
        items.push(json!({
            "instrument_id": signal.instrument_id.to_string(),
            "display_name": context.display_name.clone(),
            "rank": selection.rank,
            "condition": selection.condition,
            "reason": reason,
            "recommendation_order": selection.recommendation_order,
            "target_weight_bps": selection.target_weight_bps,
            "return_20": signal.return_20,
            "sma_20": signal.sma_20,
            "sma_60": signal.sma_60,
            "volatility_120": signal.volatility_120,
            "membership_id": context.membership_id,
            "generation_id": context.generation_id,
            "generation": context.generation,
            "source": signal.source_pins,
        }));
    }
    Ok(Value::Array(items))
}

#[cfg(test)]
mod tests {
    use chrono::TimeZone;
    use domain::{
        BatchId, CodeCommit, ContentHash, InstrumentId, OwnerEquityAdmissionPins,
        OwnerEquityGeneration,
    };
    use factor_engine::fixed_stock_price_beta::ResearchCondition;
    use market_data::owner_equity_v2::{OwnerEquityRawFilePin, OwnerEquitySourcePins};

    use super::*;

    const TEST_COMMIT: &str = "0123456789abcdef0123456789abcdef01234567";
    const TEST_MATERIALIZER: &str = "fedcba9876543210fedcba9876543210fedcba98";

    fn hash(label: &str) -> ContentHash {
        ContentHash::from_bytes(label.as_bytes())
    }

    fn fixture_generation(
        symbol: &str,
        membership_id: Uuid,
        generation_id: Uuid,
        generation: i64,
        last_session: Option<NaiveDate>,
        observed_sessions: i32,
    ) -> (
        CurrentReadyGeneration,
        OwnerEquityAdmissionPins,
        OwnerEquitySourcePins,
    ) {
        let raw = hash(&format!("raw-{symbol}"));
        let artifact = hash(&format!("artifact-{symbol}"));
        let entitlement = hash("owner-entitlement");
        let capture = CodeCommit::parse(TEST_COMMIT).unwrap();
        let materializer = CodeCommit::parse(TEST_MATERIALIZER).unwrap();
        let admission = OwnerEquityAdmissionPins {
            raw_manifest_sha256: raw.clone(),
            artifact_manifest_sha256: artifact.clone(),
            entitlement_sha256: entitlement.clone(),
            capture_code_commit: capture.clone(),
            materializer_code_commit: materializer.clone(),
        };
        let source = OwnerEquitySourcePins {
            capture_identity_sha256: hash(&format!("identity-{symbol}")),
            raw_batch_id: "00000000-0000-0000-0000-000000000001"
                .parse::<BatchId>()
                .unwrap(),
            raw_manifest_sha256: raw.clone(),
            batch_json_sha256: hash(&format!("batch-{symbol}")),
            entitlement_reference: "owner-approved-fixture".to_owned(),
            entitlement_sha256: entitlement.clone(),
            capture_code_commit: capture,
            materializer_code_commit: materializer,
            prior_candidate_sha256: None,
            prior_artifact_manifest_sha256: None,
            correction: None,
            files: vec![OwnerEquityRawFilePin {
                kind: market_data::ResponseKind::Bars,
                window_sequence: Some(1),
                file_name: format!("{symbol}-bars.json"),
                sha256: hash(&format!("file-{symbol}")),
                size_bytes: 1,
            }],
        };
        let current = CurrentReadyGeneration {
            membership_id,
            instrument_id: symbol.to_owned(),
            generation_id,
            generation,
            last_session,
            observed_sessions,
            minimum_observed_sessions: 121,
            raw_manifest_sha256: raw.as_str().to_owned(),
            artifact_manifest_sha256: artifact.as_str().to_owned(),
            entitlement_sha256: entitlement.as_str().to_owned(),
            capture_code_commit: TEST_COMMIT.to_owned(),
            materializer_code_commit: TEST_MATERIALIZER.to_owned(),
        };
        (current, admission, source)
    }

    fn fixture_snapshot_row(
        symbol: &str,
        membership_id: Uuid,
        generation_id: Uuid,
        generation: i64,
        rank: usize,
        admission: OwnerEquityAdmissionPins,
        source: OwnerEquitySourcePins,
    ) -> SignalSnapshotRow {
        let signal = OwnerEquitySignalRow {
            instrument_id: InstrumentId::parse(symbol).unwrap(),
            generation: OwnerEquityGeneration::new(u64::try_from(generation).unwrap()).unwrap(),
            admission_pins: admission,
            source_pins: source,
            return_20: 0.05,
            return_60: 0.10,
            return_120: 0.15,
            volatility_20: 0.20,
            volatility_60: 0.22,
            volatility_120: 0.25,
            max_drawdown_120: -0.08,
            sma_20: 105.0,
            sma_60: 100.0,
            trend_20_60: 0.05,
            average_volume_20: 1_000.0,
            volume_ratio_20_60: 1.1,
            average_trading_value_20: 105_000.0,
            score: 0.9,
            rank,
            condition: ResearchCondition::Bullish,
        };
        SignalSnapshotRow {
            instrument_id: symbol.to_owned(),
            membership_id,
            generation_id,
            generation,
            rank: i32::try_from(rank).unwrap(),
            signals_json: serde_json::to_value(signal).unwrap(),
            display_name: Some("Fixture Equity".to_owned()),
        }
    }

    fn fixture_header(
        session_date: NaiveDate,
        instruments: &[&str],
        row_count: i32,
        factor_version: Option<&str>,
    ) -> SignalSnapshotHeader {
        let parsed = instruments
            .iter()
            .map(|symbol| InstrumentId::parse(symbol).unwrap())
            .collect::<Vec<_>>();
        let universe = OwnerEquityUniverseHash::from_active_ready(parsed.iter()).unwrap();
        SignalSnapshotHeader {
            id: Uuid::from_u128(99),
            as_of_session: session_date,
            published_at: Some(Utc.with_ymd_and_hms(2026, 12, 16, 7, 35, 0).unwrap()),
            universe_sha256: universe.as_str().to_owned(),
            row_count,
            signal_code_commit: TEST_COMMIT.to_owned(),
            factor_version: factor_version.map(str::to_owned),
        }
    }

    #[test]
    fn attempt_reason_exposes_waiting_reason_only_when_waiting() {
        assert_eq!(AttemptReason::Off.waiting_reason(), None);
        assert_eq!(AttemptReason::Published.waiting_reason(), None);
        assert_eq!(AttemptReason::Missed.waiting_reason(), None);
        assert_eq!(AttemptReason::RightsUnavailable.waiting_reason(), None);
        for (reason, expected) in [
            (WaitingReason::ReadyBarsPending, "ready_bars_pending"),
            (WaitingReason::SnapshotMissing, "snapshot_missing"),
            (
                WaitingReason::SnapshotGenerationMismatch,
                "snapshot_generation_mismatch",
            ),
            (
                WaitingReason::SnapshotVersionUnsupported,
                "snapshot_version_unsupported",
            ),
            (
                WaitingReason::SnapshotVerificationFailed,
                "snapshot_verification_failed",
            ),
        ] {
            let attempt = AttemptReason::WaitingForInputs(reason);
            assert_eq!(attempt.as_str(), "waiting_for_inputs");
            assert_eq!(attempt.waiting_reason(), Some(expected));
        }
    }

    #[test]
    fn classify_ready_generations_distinguishes_pending_bars_from_future_session() {
        let settled = NaiveDate::from_ymd_opt(2026, 12, 15).unwrap();
        let older = NaiveDate::from_ymd_opt(2026, 12, 14).unwrap();
        let unsettled_today = NaiveDate::from_ymd_opt(2026, 12, 16).unwrap();

        assert_eq!(
            classify_ready_generations(&[], 0, settled),
            Some(WaitingReason::ReadyBarsPending)
        );

        let (ready_settled, _, _) = fixture_generation(
            "005930.KRX",
            Uuid::from_u128(1),
            Uuid::from_u128(11),
            1,
            Some(settled),
            121,
        );
        assert_eq!(
            classify_ready_generations(std::slice::from_ref(&ready_settled), 1, settled),
            None
        );
        assert_eq!(
            classify_ready_generations(std::slice::from_ref(&ready_settled), 2, settled),
            Some(WaitingReason::ReadyBarsPending)
        );

        let (stale, _, _) = fixture_generation(
            "005380.KRX",
            Uuid::from_u128(2),
            Uuid::from_u128(12),
            1,
            Some(older),
            121,
        );
        assert_eq!(
            classify_ready_generations(&[ready_settled, stale], 2, settled),
            Some(WaitingReason::ReadyBarsPending)
        );

        let (short_history, _, _) = fixture_generation(
            "005930.KRX",
            Uuid::from_u128(1),
            Uuid::from_u128(11),
            1,
            Some(settled),
            120,
        );
        assert_eq!(
            classify_ready_generations(&[short_history], 1, settled),
            Some(WaitingReason::ReadyBarsPending)
        );

        let (future, _, _) = fixture_generation(
            "005930.KRX",
            Uuid::from_u128(1),
            Uuid::from_u128(11),
            1,
            Some(unsettled_today),
            121,
        );
        assert_eq!(
            classify_ready_generations(&[future], 1, settled),
            Some(WaitingReason::SnapshotVerificationFailed)
        );
    }

    #[test]
    fn validate_daily_snapshot_classifies_version_generation_and_integrity_failures() {
        let settled = NaiveDate::from_ymd_opt(2026, 12, 15).unwrap();
        let unsettled_today = NaiveDate::from_ymd_opt(2026, 12, 16).unwrap();
        let m1 = Uuid::from_u128(1);
        let g1 = Uuid::from_u128(11);
        let (current, admission, source) =
            fixture_generation("005930.KRX", m1, g1, 1, Some(settled), 121);
        let row = fixture_snapshot_row(
            "005930.KRX",
            m1,
            g1,
            1,
            1,
            admission.clone(),
            source.clone(),
        );
        let header = fixture_header(
            settled,
            &["005930.KRX"],
            1,
            Some("owner-equity-v2-price-volume-factors-v1"),
        );
        assert!(
            validate_daily_snapshot(header, vec![row], std::slice::from_ref(&current), settled)
                .is_ok()
        );

        let wrong_date_row = fixture_snapshot_row(
            "005930.KRX",
            m1,
            g1,
            1,
            1,
            admission.clone(),
            source.clone(),
        );
        let wrong_date_header = fixture_header(
            unsettled_today,
            &["005930.KRX"],
            1,
            Some("owner-equity-v2-price-volume-factors-v1"),
        );
        assert_eq!(
            validate_daily_snapshot(
                wrong_date_header,
                vec![wrong_date_row],
                std::slice::from_ref(&current),
                settled,
            )
            .unwrap_err(),
            WaitingReason::SnapshotVerificationFailed
        );

        for bad_version in [None, Some("owner-equity-v2-price-volume-factors-v2")] {
            let row = fixture_snapshot_row(
                "005930.KRX",
                m1,
                g1,
                1,
                1,
                admission.clone(),
                source.clone(),
            );
            let header = fixture_header(settled, &["005930.KRX"], 1, bad_version);
            assert_eq!(
                validate_daily_snapshot(header, vec![row], std::slice::from_ref(&current), settled)
                    .unwrap_err(),
                WaitingReason::SnapshotVersionUnsupported
            );
        }

        let (re_registered_current, _, _) =
            fixture_generation("005930.KRX", Uuid::from_u128(2), g1, 1, Some(settled), 121);
        let stale_member_row = fixture_snapshot_row(
            "005930.KRX",
            m1,
            g1,
            1,
            1,
            admission.clone(),
            source.clone(),
        );
        let header = fixture_header(
            settled,
            &["005930.KRX"],
            1,
            Some("owner-equity-v2-price-volume-factors-v1"),
        );
        assert_eq!(
            validate_daily_snapshot(
                header,
                vec![stale_member_row],
                &[re_registered_current],
                settled,
            )
            .unwrap_err(),
            WaitingReason::SnapshotGenerationMismatch
        );

        let (bumped_generation_current, _, _) =
            fixture_generation("005930.KRX", m1, Uuid::from_u128(22), 2, Some(settled), 121);
        let stale_gen_row = fixture_snapshot_row(
            "005930.KRX",
            m1,
            g1,
            1,
            1,
            admission.clone(),
            source.clone(),
        );
        let header = fixture_header(
            settled,
            &["005930.KRX"],
            1,
            Some("owner-equity-v2-price-volume-factors-v1"),
        );
        assert_eq!(
            validate_daily_snapshot(
                header,
                vec![stale_gen_row],
                &[bumped_generation_current],
                settled,
            )
            .unwrap_err(),
            WaitingReason::SnapshotGenerationMismatch
        );

        let mut tampered_source = source;
        tampered_source.raw_manifest_sha256 = hash("tampered-raw");
        let tampered_row =
            fixture_snapshot_row("005930.KRX", m1, g1, 1, 1, admission, tampered_source);
        let header = fixture_header(
            settled,
            &["005930.KRX"],
            1,
            Some("owner-equity-v2-price-volume-factors-v1"),
        );
        assert_eq!(
            validate_daily_snapshot(header, vec![tampered_row], &[current], settled).unwrap_err(),
            WaitingReason::SnapshotVerificationFailed
        );
    }
}

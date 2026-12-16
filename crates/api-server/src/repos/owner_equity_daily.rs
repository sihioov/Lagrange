//! Owner-scoped read and settings persistence for the registered-equity Daily strategy.
//!
//! Publication rows are immutable. Reads run in repeatable-read actor transactions so a
//! publication header and its evaluated rows are observed from one database snapshot.

use chrono::{DateTime, NaiveDate, NaiveTime, Utc};
use serde_json::Value;
use sqlx::{Postgres, Transaction};
use thiserror::Error;
use uuid::Uuid;

use crate::actor_tx::{actor_uuid, set_actor_guc};
use auth::entitlement::Actor;

const ELIGIBLE_PUBLICATION_PREDICATE: &str = r#"
  AND CASE
        WHEN jsonb_typeof(p.items) = 'array' THEN
          jsonb_array_length(p.items) > 0
          AND NOT EXISTS (
              SELECT 1
                FROM jsonb_array_elements(p.items) AS item
               WHERE jsonb_typeof(item->'source') IS DISTINCT FROM 'object'
                  OR NOT EXISTS (
                      SELECT 1
                        FROM public.data_entitlements entitlement
                       WHERE entitlement.managed_by = p.owner_user_id
                         AND entitlement.contract_reference = item->'source'->>'entitlement_reference'
                         AND entitlement.contract_document_sha256 =
                               substring(item->'source'->>'entitlement_sha256' FROM 8)
                         AND entitlement.status = 'ACTIVE'
                         AND entitlement.effective_from <= p.session_date
                         AND entitlement.effective_until >= p.session_date
                         AND entitlement.effective_from <= d.today
                         AND entitlement.effective_until >= d.today
                         AND entitlement.covered_datasets @> '["krx_eod_bars"]'::jsonb
                         AND entitlement.covered_uses @> '["recommendation"]'::jsonb
                  )
          )
        ELSE false
      END
"#;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct OwnerEquityDailyPublicationSummaryRecord {
    pub publication_id: Uuid,
    pub session_date: NaiveDate,
    pub published_at: DateTime<Utc>,
    pub evaluated_count: u32,
    pub selected_count: u32,
    pub cash_weight_bps: u16,
}

#[derive(Debug, Clone, PartialEq)]
pub struct OwnerEquityDailyPublicationRecord {
    pub summary: OwnerEquityDailyPublicationSummaryRecord,
    pub signal_snapshot_id: Uuid,
    pub factor_version: String,
    pub rule_version: String,
    pub items: Value,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct OwnerEquityDailyStateRecord {
    pub session_date: NaiveDate,
    pub enabled: bool,
    pub status: String,
    pub waiting_reason: Option<String>,
    pub active_count: u32,
    pub ready_count: u32,
    pub cutoff_at: DateTime<Utc>,
    pub latest_publication: Option<OwnerEquityDailyPublicationSummaryRecord>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct OwnerEquityDailyPublicationPageRecord {
    pub current_session_date: NaiveDate,
    pub items: Vec<OwnerEquityDailyPublicationSummaryRecord>,
}

#[derive(Debug, Error)]
pub enum OwnerEquityDailyRepoError {
    #[error("owner equity daily request is invalid")]
    InvalidRequest,
    #[error("owner equity daily publication does not exist")]
    NotFound,
    #[error("owner equity daily idempotency key has a different request")]
    IdempotencyMismatch,
    #[error("owner equity daily recommendation entitlement is required")]
    EntitlementRequired,
    #[error("owner equity daily stored data failed validation")]
    Integrity,
    #[error("owner equity daily storage is unavailable")]
    Database(#[from] sqlx::Error),
}

#[derive(Clone)]
pub struct OwnerEquityDailyRepo {
    pool: sqlx::PgPool,
}

impl OwnerEquityDailyRepo {
    pub fn new(pool: sqlx::PgPool) -> Self {
        Self { pool }
    }

    pub async fn read_state(
        &self,
        actor: &Actor,
    ) -> Result<OwnerEquityDailyStateRecord, OwnerEquityDailyRepoError> {
        let owner = owner_actor_uuid(actor)?;
        let mut tx = begin_repeatable_actor_tx(&self.pool, actor).await?;
        let query = r#"
            WITH sampled AS MATERIALIZED (
                SELECT public.owner_equity_daily_now() AS observed_at
            ), clock AS MATERIALIZED (
                SELECT observed_at,
                       (observed_at AT TIME ZONE 'Asia/Seoul')::date AS today,
                       (observed_at AT TIME ZONE 'Asia/Seoul')::time AS local_time
                  FROM sampled
            ), setting AS (
                SELECT COALESCE((
                    SELECT s.enabled
                      FROM public.owner_equity_daily_settings s
                     WHERE s.owner_user_id = $1
                ), false) AS enabled
            ), counts AS (
                SELECT count(*) FILTER (
                           WHERE m.state <> 'DISABLED' AND m.disabled_at IS NULL
                       ) AS active_count,
                       count(*) FILTER (
                           WHERE m.state = 'READY' AND m.disabled_at IS NULL
                       ) AS ready_count
                  FROM public.owner_equity_memberships m
                 WHERE m.owner_user_id = $1
            ), attempt AS (
                SELECT a.reason, a.waiting_reason
                  FROM public.owner_equity_daily_attempts a
                  JOIN clock c ON a.session_date = c.today
                 WHERE a.owner_user_id = $1
                 ORDER BY a.updated_at DESC
                 LIMIT 1
            ), calendar AS (
                SELECT c.session_type
                  FROM public.owner_equity_daily_verified_calendar c
                  JOIN clock d ON d.today = c.session_date
                 LIMIT 1
            ), latest AS (
                SELECT p.id, p.session_date, p.published_at, p.evaluated_count,
                       p.selected_count, p.cash_weight_bps
                  FROM public.owner_equity_daily_publications p
                  CROSS JOIN clock d
                 WHERE p.owner_user_id = $1
                   AND p.session_date <= d.today
                   {ELIGIBLE_PUB}
                 ORDER BY p.published_at DESC, p.id DESC
                 LIMIT 1
            )
            SELECT c.today AS session_date, c.local_time, setting.enabled,
                   counts.active_count, counts.ready_count,
                   attempt.reason AS attempt_reason,
                   attempt.waiting_reason AS attempt_waiting_reason,
                   calendar.session_type AS calendar_session_type,
                   ((c.today + TIME '18:30') AT TIME ZONE 'Asia/Seoul') AS cutoff_at,
                   latest.id AS latest_publication_id,
                   latest.session_date AS latest_session_date,
                   latest.published_at AS latest_published_at,
                   latest.evaluated_count AS latest_evaluated_count,
                   latest.selected_count AS latest_selected_count,
                   latest.cash_weight_bps AS latest_cash_weight_bps
              FROM clock c
              CROSS JOIN setting
              CROSS JOIN counts
              LEFT JOIN attempt ON true
              LEFT JOIN calendar ON true
              LEFT JOIN latest ON true
            "#
        .replace("{ELIGIBLE_PUB}", ELIGIBLE_PUBLICATION_PREDICATE);
        let row: StateRow = sqlx::query_as::<_, StateRow>(sqlx::AssertSqlSafe(query))
            .bind(owner)
            .fetch_one(&mut *tx)
            .await?;
        tx.commit().await?;

        let active_count = nonnegative_count(row.active_count)?;
        let ready_count = nonnegative_count(row.ready_count)?;
        if ready_count > active_count {
            return Err(OwnerEquityDailyRepoError::Integrity);
        }
        let latest_publication = summary_from_optional(
            row.latest_publication_id,
            row.latest_session_date,
            row.latest_published_at,
            row.latest_evaluated_count,
            row.latest_selected_count,
            row.latest_cash_weight_bps,
        )?;
        let status = state_status(&row, active_count, ready_count, latest_publication.as_ref())?;
        let waiting_reason = state_waiting_reason(&row, &status)?;
        Ok(OwnerEquityDailyStateRecord {
            session_date: row.session_date,
            enabled: row.enabled,
            status,
            waiting_reason,
            active_count,
            ready_count,
            cutoff_at: row.cutoff_at,
            latest_publication,
        })
    }

    pub async fn set_enabled(
        &self,
        actor: &Actor,
        enabled: bool,
        idempotency_key: &str,
    ) -> Result<bool, OwnerEquityDailyRepoError> {
        let _owner = owner_actor_uuid(actor)?;
        let mut tx = crate::actor_tx::begin_actor_tx(&self.pool, actor)
            .await
            .map_err(map_tenancy)?;
        let original_effective_value: bool =
            sqlx::query_scalar("SELECT public.set_owner_equity_daily_enabled($1, $2)")
                .bind(enabled)
                .bind(idempotency_key)
                .fetch_one(&mut *tx)
                .await
                .map_err(map_set_error)?;
        tx.commit().await?;
        Ok(original_effective_value)
    }

    pub async fn list_publications(
        &self,
        actor: &Actor,
        cursor: Option<&DailyPublicationCursor>,
        limit: usize,
    ) -> Result<OwnerEquityDailyPublicationPageRecord, OwnerEquityDailyRepoError> {
        let owner = owner_actor_uuid(actor)?;
        if !(1..=50).contains(&limit) {
            return Err(OwnerEquityDailyRepoError::InvalidRequest);
        }
        let mut tx = begin_repeatable_actor_tx(&self.pool, actor).await?;
        let current_session_date: NaiveDate = sqlx::query_scalar(
            "SELECT (public.owner_equity_daily_now() AT TIME ZONE 'Asia/Seoul')::date",
        )
        .fetch_one(&mut *tx)
        .await?;
        let query = r#"
            WITH clock AS MATERIALIZED (
                SELECT (public.owner_equity_daily_now() AT TIME ZONE 'Asia/Seoul')::date AS today
            )
            SELECT p.id AS publication_id, p.session_date, p.published_at,
                   p.evaluated_count, p.selected_count, p.cash_weight_bps
              FROM public.owner_equity_daily_publications p
              CROSS JOIN clock d
             WHERE p.owner_user_id = $1
               AND p.session_date <= d.today
               {ELIGIBLE_PUB}
               AND ($2::timestamptz IS NULL OR (p.published_at, p.id) < ($2, $3::uuid))
             ORDER BY p.published_at DESC, p.id DESC
             LIMIT $4
            "#
        .replace("{ELIGIBLE_PUB}", ELIGIBLE_PUBLICATION_PREDICATE);
        let rows: Vec<SummaryRow> = sqlx::query_as::<_, SummaryRow>(sqlx::AssertSqlSafe(query))
            .bind(owner)
            .bind(cursor.map(|value| value.published_at))
            .bind(cursor.map(|value| value.publication_id))
            .bind(i64::try_from(limit + 1).map_err(|_| OwnerEquityDailyRepoError::InvalidRequest)?)
            .fetch_all(&mut *tx)
            .await?;
        tx.commit().await?;
        let items = rows
            .into_iter()
            .map(summary_from_row)
            .collect::<Result<_, _>>()?;
        Ok(OwnerEquityDailyPublicationPageRecord {
            current_session_date,
            items,
        })
    }

    pub async fn get_publication(
        &self,
        actor: &Actor,
        publication_id: Uuid,
    ) -> Result<(NaiveDate, Option<OwnerEquityDailyPublicationRecord>), OwnerEquityDailyRepoError>
    {
        let owner = owner_actor_uuid(actor)?;
        if publication_id.is_nil() {
            return Err(OwnerEquityDailyRepoError::NotFound);
        }
        let mut tx = begin_repeatable_actor_tx(&self.pool, actor).await?;
        let query = r#"
            WITH clock AS MATERIALIZED (
                SELECT (public.owner_equity_daily_now() AT TIME ZONE 'Asia/Seoul')::date AS today
            ), eligible AS (
                SELECT p.*
                  FROM public.owner_equity_daily_publications p
                  CROSS JOIN clock d
                 WHERE p.owner_user_id = $1
                   AND p.id = $2
                   AND p.session_date <= d.today
                   {ELIGIBLE_PUB}
            )
            SELECT clock.today AS current_session_date,
                   p.id AS publication_id, p.session_date, p.published_at,
                   p.evaluated_count, p.selected_count, p.cash_weight_bps,
                   p.signal_snapshot_id, p.factor_version, p.rule_version, p.items
              FROM clock
              LEFT JOIN eligible p ON true
            "#
        .replace("{ELIGIBLE_PUB}", ELIGIBLE_PUBLICATION_PREDICATE);
        let row: PublicationLookupRow =
            sqlx::query_as::<_, PublicationLookupRow>(sqlx::AssertSqlSafe(query))
                .bind(owner)
                .bind(publication_id)
                .fetch_one(&mut *tx)
                .await?;
        tx.commit().await?;
        let Some(publication_id) = row.publication_id else {
            return Ok((row.current_session_date, None));
        };
        let (
            Some(session_date),
            Some(published_at),
            Some(evaluated_count),
            Some(selected_count),
            Some(cash_weight_bps),
            Some(signal_snapshot_id),
            Some(factor_version),
            Some(rule_version),
            Some(items),
        ) = (
            row.session_date,
            row.published_at,
            row.evaluated_count,
            row.selected_count,
            row.cash_weight_bps,
            row.signal_snapshot_id,
            row.factor_version,
            row.rule_version,
            row.items,
        )
        else {
            return Err(OwnerEquityDailyRepoError::Integrity);
        };
        let summary = summary_from_fields(
            publication_id,
            session_date,
            published_at,
            evaluated_count,
            selected_count,
            cash_weight_bps,
        )?;
        if signal_snapshot_id.is_nil() || factor_version.is_empty() || rule_version.is_empty() {
            return Err(OwnerEquityDailyRepoError::Integrity);
        }
        Ok((
            row.current_session_date,
            Some(OwnerEquityDailyPublicationRecord {
                summary,
                signal_snapshot_id,
                factor_version,
                rule_version,
                items,
            }),
        ))
    }
}

#[derive(Debug, Clone)]
pub struct DailyPublicationCursor {
    pub published_at: DateTime<Utc>,
    pub publication_id: Uuid,
}

#[derive(Debug, sqlx::FromRow)]
struct StateRow {
    session_date: NaiveDate,
    local_time: NaiveTime,
    enabled: bool,
    active_count: i64,
    ready_count: i64,
    attempt_reason: Option<String>,
    attempt_waiting_reason: Option<String>,
    calendar_session_type: Option<String>,
    cutoff_at: DateTime<Utc>,
    latest_publication_id: Option<Uuid>,
    latest_session_date: Option<NaiveDate>,
    latest_published_at: Option<DateTime<Utc>>,
    latest_evaluated_count: Option<i32>,
    latest_selected_count: Option<i32>,
    latest_cash_weight_bps: Option<i32>,
}

#[derive(Debug, sqlx::FromRow)]
struct SummaryRow {
    publication_id: Uuid,
    session_date: NaiveDate,
    published_at: DateTime<Utc>,
    evaluated_count: i32,
    selected_count: i32,
    cash_weight_bps: i32,
}

#[derive(Debug, sqlx::FromRow)]
struct PublicationLookupRow {
    current_session_date: NaiveDate,
    publication_id: Option<Uuid>,
    session_date: Option<NaiveDate>,
    published_at: Option<DateTime<Utc>>,
    evaluated_count: Option<i32>,
    selected_count: Option<i32>,
    cash_weight_bps: Option<i32>,
    signal_snapshot_id: Option<Uuid>,
    factor_version: Option<String>,
    rule_version: Option<String>,
    items: Option<Value>,
}

fn state_status(
    row: &StateRow,
    active_count: u32,
    ready_count: u32,
    latest: Option<&OwnerEquityDailyPublicationSummaryRecord>,
) -> Result<String, OwnerEquityDailyRepoError> {
    let attempt_reason = row.attempt_reason.as_deref();
    if let Some(reason) = attempt_reason {
        recognized_reason(reason)?;
    }
    let status = if !row.enabled {
        "off"
    } else if latest.is_some_and(|publication| publication.session_date == row.session_date) {
        "published"
    } else if active_count == 0 {
        "no_instruments"
    } else if ready_count == 0 {
        "no_ready_instruments"
    } else {
        match row.calendar_session_type.as_deref() {
            None => "calendar_unverified",
            Some("CLOSED") => "market_holiday",
            Some("TRADING") => {
                let start = NaiveTime::from_hms_opt(16, 30, 0).expect("valid Daily start");
                let end = NaiveTime::from_hms_opt(18, 30, 0).expect("valid Daily cutoff");
                if row.local_time < start {
                    "outside_window"
                } else if row.local_time >= end || attempt_reason == Some("missed") {
                    "missed"
                } else if attempt_reason == Some("rights_unavailable") {
                    "rights_unavailable"
                } else {
                    "waiting_for_inputs"
                }
            }
            Some(_) => "calendar_unverified",
        }
    };
    Ok(status.to_owned())
}

fn state_waiting_reason(
    row: &StateRow,
    status: &str,
) -> Result<Option<String>, OwnerEquityDailyRepoError> {
    let persisted = match row.attempt_waiting_reason.as_deref() {
        Some(value) => Some(recognized_persisted_waiting_reason(value)?),
        None => None,
    };
    if persisted.is_some() && row.attempt_reason.as_deref() != Some("waiting_for_inputs") {
        return Err(OwnerEquityDailyRepoError::Integrity);
    }
    if status != "waiting_for_inputs" {
        return Ok(None);
    }
    let effective = if row.attempt_reason.as_deref() == Some("waiting_for_inputs") {
        persisted.unwrap_or("evaluation_pending")
    } else {
        "evaluation_pending"
    };
    Ok(Some(effective.to_owned()))
}

fn recognized_persisted_waiting_reason(
    value: &str,
) -> Result<&'static str, OwnerEquityDailyRepoError> {
    match value {
        "ready_bars_pending" => Ok("ready_bars_pending"),
        "snapshot_missing" => Ok("snapshot_missing"),
        "snapshot_generation_mismatch" => Ok("snapshot_generation_mismatch"),
        "snapshot_version_unsupported" => Ok("snapshot_version_unsupported"),
        "snapshot_verification_failed" => Ok("snapshot_verification_failed"),
        _ => Err(OwnerEquityDailyRepoError::Integrity),
    }
}

fn recognized_reason(value: &str) -> Result<&'static str, OwnerEquityDailyRepoError> {
    match value {
        "off" => Ok("off"),
        "no_instruments" => Ok("no_instruments"),
        "no_ready_instruments" => Ok("no_ready_instruments"),
        "market_holiday" => Ok("market_holiday"),
        "calendar_unverified" => Ok("calendar_unverified"),
        "outside_window" => Ok("outside_window"),
        "waiting_for_inputs" => Ok("waiting_for_inputs"),
        "rights_unavailable" => Ok("rights_unavailable"),
        "published" => Ok("published"),
        "missed" => Ok("missed"),
        _ => Err(OwnerEquityDailyRepoError::Integrity),
    }
}

fn summary_from_optional(
    id: Option<Uuid>,
    session_date: Option<NaiveDate>,
    published_at: Option<DateTime<Utc>>,
    evaluated_count: Option<i32>,
    selected_count: Option<i32>,
    cash_weight_bps: Option<i32>,
) -> Result<Option<OwnerEquityDailyPublicationSummaryRecord>, OwnerEquityDailyRepoError> {
    match (
        id,
        session_date,
        published_at,
        evaluated_count,
        selected_count,
        cash_weight_bps,
    ) {
        (None, None, None, None, None, None) => Ok(None),
        (Some(id), Some(date), Some(at), Some(evaluated), Some(selected), Some(cash)) => {
            summary_from_fields(id, date, at, evaluated, selected, cash).map(Some)
        }
        _ => Err(OwnerEquityDailyRepoError::Integrity),
    }
}

fn summary_from_row(
    row: SummaryRow,
) -> Result<OwnerEquityDailyPublicationSummaryRecord, OwnerEquityDailyRepoError> {
    summary_from_fields(
        row.publication_id,
        row.session_date,
        row.published_at,
        row.evaluated_count,
        row.selected_count,
        row.cash_weight_bps,
    )
}

fn summary_from_fields(
    publication_id: Uuid,
    session_date: NaiveDate,
    published_at: DateTime<Utc>,
    evaluated_count: i32,
    selected_count: i32,
    cash_weight_bps: i32,
) -> Result<OwnerEquityDailyPublicationSummaryRecord, OwnerEquityDailyRepoError> {
    let evaluated_count =
        u32::try_from(evaluated_count).map_err(|_| OwnerEquityDailyRepoError::Integrity)?;
    let selected_count =
        u32::try_from(selected_count).map_err(|_| OwnerEquityDailyRepoError::Integrity)?;
    let cash_weight_bps =
        u16::try_from(cash_weight_bps).map_err(|_| OwnerEquityDailyRepoError::Integrity)?;
    if publication_id.is_nil()
        || evaluated_count == 0
        || selected_count > evaluated_count
        || selected_count > 5
        || cash_weight_bps > 10_000
        || u32::from(cash_weight_bps) + selected_count * 2_000 != 10_000
    {
        return Err(OwnerEquityDailyRepoError::Integrity);
    }
    Ok(OwnerEquityDailyPublicationSummaryRecord {
        publication_id,
        session_date,
        published_at,
        evaluated_count,
        selected_count,
        cash_weight_bps,
    })
}

fn nonnegative_count(value: i64) -> Result<u32, OwnerEquityDailyRepoError> {
    u32::try_from(value).map_err(|_| OwnerEquityDailyRepoError::Integrity)
}

async fn begin_repeatable_actor_tx(
    pool: &sqlx::PgPool,
    actor: &Actor,
) -> Result<Transaction<'static, Postgres>, OwnerEquityDailyRepoError> {
    owner_actor_uuid(actor)?;
    let mut tx = pool.begin().await?;
    sqlx::query("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        .execute(&mut *tx)
        .await?;
    set_actor_guc(&mut tx, actor).await.map_err(map_tenancy)?;
    job_queue::paper_execution::set_paper_transaction_timeouts(&mut tx).await?;
    Ok(tx)
}

fn owner_actor_uuid(actor: &Actor) -> Result<Uuid, OwnerEquityDailyRepoError> {
    if !actor.is_owner() {
        return Err(OwnerEquityDailyRepoError::NotFound);
    }
    actor_uuid(actor).map_err(|_| OwnerEquityDailyRepoError::NotFound)
}

fn map_set_error(error: sqlx::Error) -> OwnerEquityDailyRepoError {
    if let sqlx::Error::Database(database) = &error {
        match database.code().as_deref() {
            Some("23505") => return OwnerEquityDailyRepoError::IdempotencyMismatch,
            Some("42501") => return OwnerEquityDailyRepoError::NotFound,
            Some("23514" | "22023") => return OwnerEquityDailyRepoError::InvalidRequest,
            Some("55000") => return OwnerEquityDailyRepoError::EntitlementRequired,
            _ => {}
        }
    }
    OwnerEquityDailyRepoError::Database(error)
}

fn map_tenancy(error: crate::error::TenancyError) -> OwnerEquityDailyRepoError {
    match error {
        crate::error::TenancyError::NotFound | crate::error::TenancyError::Forbidden => {
            OwnerEquityDailyRepoError::NotFound
        }
        crate::error::TenancyError::Database(error) => OwnerEquityDailyRepoError::Database(error),
        _ => OwnerEquityDailyRepoError::Integrity,
    }
}

#[cfg(test)]
mod tests {
    use chrono::TimeZone;

    use super::*;

    fn base_state_row() -> StateRow {
        StateRow {
            session_date: NaiveDate::from_ymd_opt(2026, 12, 16).unwrap(),
            local_time: NaiveTime::from_hms_opt(17, 0, 0).unwrap(),
            enabled: true,
            active_count: 2,
            ready_count: 2,
            attempt_reason: None,
            attempt_waiting_reason: None,
            calendar_session_type: Some("TRADING".to_owned()),
            cutoff_at: Utc.with_ymd_and_hms(2026, 12, 16, 9, 30, 0).unwrap(),
            latest_publication_id: None,
            latest_session_date: None,
            latest_published_at: None,
            latest_evaluated_count: None,
            latest_selected_count: None,
            latest_cash_weight_bps: None,
        }
    }

    #[test]
    fn state_waiting_reason_surfaces_every_persisted_worker_reason() {
        for expected in [
            "ready_bars_pending",
            "snapshot_missing",
            "snapshot_generation_mismatch",
            "snapshot_version_unsupported",
            "snapshot_verification_failed",
        ] {
            let mut row = base_state_row();
            row.attempt_reason = Some("waiting_for_inputs".to_owned());
            row.attempt_waiting_reason = Some(expected.to_owned());
            let status = state_status(&row, 2, 2, None).unwrap();
            assert_eq!(status, "waiting_for_inputs");
            assert_eq!(
                state_waiting_reason(&row, &status).unwrap().as_deref(),
                Some(expected)
            );
        }
    }

    #[test]
    fn state_waiting_reason_falls_back_to_evaluation_pending_inside_window() {
        for (attempt_reason, attempt_waiting_reason) in [
            (None, None),
            (Some("outside_window".to_owned()), None),
            (Some("waiting_for_inputs".to_owned()), None),
        ] {
            let mut row = base_state_row();
            row.attempt_reason = attempt_reason;
            row.attempt_waiting_reason = attempt_waiting_reason;
            let status = state_status(&row, 2, 2, None).unwrap();
            assert_eq!(status, "waiting_for_inputs");
            assert_eq!(
                state_waiting_reason(&row, &status).unwrap().as_deref(),
                Some("evaluation_pending")
            );
        }
    }

    #[test]
    fn state_waiting_reason_clears_when_status_moves_past_waiting() {
        let mut after_cutoff = base_state_row();
        after_cutoff.local_time = NaiveTime::from_hms_opt(18, 30, 0).unwrap();
        after_cutoff.attempt_reason = Some("waiting_for_inputs".to_owned());
        after_cutoff.attempt_waiting_reason = Some("snapshot_missing".to_owned());
        let missed = state_status(&after_cutoff, 2, 2, None).unwrap();
        assert_eq!(missed, "missed");
        assert_eq!(state_waiting_reason(&after_cutoff, &missed).unwrap(), None);

        let mut turned_off = base_state_row();
        turned_off.enabled = false;
        turned_off.attempt_reason = Some("waiting_for_inputs".to_owned());
        turned_off.attempt_waiting_reason = Some("ready_bars_pending".to_owned());
        let off = state_status(&turned_off, 2, 2, None).unwrap();
        assert_eq!(off, "off");
        assert_eq!(state_waiting_reason(&turned_off, &off).unwrap(), None);

        let published = OwnerEquityDailyPublicationSummaryRecord {
            publication_id: Uuid::from_u128(1),
            session_date: NaiveDate::from_ymd_opt(2026, 12, 16).unwrap(),
            published_at: Utc.with_ymd_and_hms(2026, 12, 16, 8, 5, 0).unwrap(),
            evaluated_count: 2,
            selected_count: 1,
            cash_weight_bps: 8_000,
        };
        let mut published_row = base_state_row();
        published_row.attempt_reason = Some("published".to_owned());
        let published_status = state_status(&published_row, 2, 2, Some(&published)).unwrap();
        assert_eq!(published_status, "published");
        assert_eq!(
            state_waiting_reason(&published_row, &published_status).unwrap(),
            None
        );
    }

    #[test]
    fn state_waiting_reason_rejects_unknown_or_misattached_values() {
        let mut unknown = base_state_row();
        unknown.attempt_reason = Some("waiting_for_inputs".to_owned());
        unknown.attempt_waiting_reason = Some("unexpected_reason".to_owned());
        assert!(matches!(
            state_waiting_reason(&unknown, "waiting_for_inputs"),
            Err(OwnerEquityDailyRepoError::Integrity)
        ));

        let mut misattached = base_state_row();
        misattached.attempt_reason = Some("missed".to_owned());
        misattached.attempt_waiting_reason = Some("snapshot_missing".to_owned());
        assert!(matches!(
            state_waiting_reason(&misattached, "missed"),
            Err(OwnerEquityDailyRepoError::Integrity)
        ));
    }
}

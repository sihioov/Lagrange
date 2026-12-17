//! Typed, transactional calendar and session-proof reads for the owner market
//! stream runtime.
//!
//! This module is deliberately provider-free. It reads the existing KRX/KIS
//! calendar lineage (`trading_calendars`, `trading_calendar_versions`,
//! `data_batches`) inside bounded `SET LOCAL` transactions.

use chrono::{DateTime, FixedOffset, NaiveDate, Utc};
use sqlx::{FromRow, PgPool, Postgres, Transaction};
use thiserror::Error;
use uuid::Uuid;

const KRX_SOURCE: &str = "kis";
const KRX_SOURCE_VERSION: &str = "kis-chk-holiday-v1:schema-1";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum IntradayCalendarReadPolicy {
    Standard,
    MarketStreamRuntime,
}

impl IntradayCalendarReadPolicy {
    const fn transaction_local_limits(self) -> (&'static str, &'static str) {
        match self {
            Self::Standard => (
                "SET LOCAL lock_timeout = '5s'",
                "SET LOCAL statement_timeout = '30s'",
            ),
            Self::MarketStreamRuntime => (
                "SET LOCAL lock_timeout = '1s'",
                "SET LOCAL statement_timeout = '1s'",
            ),
        }
    }
}

/// Broad failure category for typed calendar storage errors.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MarketStreamCalendarErrorClass {
    Transient,
    DataBlocked,
    Integrity,
}

/// Typed calendar storage failures. No variant carries SQL text, provider
/// prose, a response body, or a caller credential.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Error)]
pub enum MarketStreamCalendarError {
    #[error("INTRADAY_INPUT_INVALID")]
    InvalidInput,
    #[error("INTRADAY_SESSION_PROOF_INVALID")]
    SessionProofInvalid,
    #[error("INTRADAY_CALENDAR_PROOF_UNAVAILABLE")]
    CalendarProofUnavailable,
    #[error("INTRADAY_DATABASE_UNAVAILABLE")]
    DatabaseUnavailable,
    #[error("INTRADAY_COMMIT_OUTCOME_UNKNOWN")]
    CommitUnknown,
}

impl MarketStreamCalendarError {
    pub const fn code(self) -> &'static str {
        match self {
            Self::InvalidInput => "INTRADAY_INPUT_INVALID",
            Self::SessionProofInvalid => "INTRADAY_SESSION_PROOF_INVALID",
            Self::CalendarProofUnavailable => "INTRADAY_CALENDAR_PROOF_UNAVAILABLE",
            Self::DatabaseUnavailable => "INTRADAY_DATABASE_UNAVAILABLE",
            Self::CommitUnknown => "INTRADAY_COMMIT_OUTCOME_UNKNOWN",
        }
    }

    pub const fn class(self) -> MarketStreamCalendarErrorClass {
        match self {
            Self::DatabaseUnavailable | Self::CommitUnknown => {
                MarketStreamCalendarErrorClass::Transient
            }
            Self::CalendarProofUnavailable => MarketStreamCalendarErrorClass::DataBlocked,
            Self::InvalidInput | Self::SessionProofInvalid => {
                MarketStreamCalendarErrorClass::Integrity
            }
        }
    }
}

/// The exact KIS calendar lineage and the explicit, commit-pinned session
/// window digest required by the market stream runtime. The storage layer
/// never invents a default window digest.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct IntradaySessionProof {
    pub session_date: NaiveDate,
    pub calendar_source_batch_id: Uuid,
    pub calendar_content_sha256: String,
    pub window_contract_sha256: String,
}

impl IntradaySessionProof {
    pub fn new(
        session_date: NaiveDate,
        calendar_source_batch_id: Uuid,
        calendar_content_sha256: String,
        window_contract_sha256: String,
    ) -> Result<Self, MarketStreamCalendarError> {
        let proof = Self {
            session_date,
            calendar_source_batch_id,
            calendar_content_sha256,
            window_contract_sha256,
        };
        proof.validate()?;
        Ok(proof)
    }

    fn validate(&self) -> Result<(), MarketStreamCalendarError> {
        if self.calendar_source_batch_id.is_nil()
            || !canonical_unprefixed_sha256(&self.calendar_content_sha256)
            || !canonical_prefixed_sha256(&self.window_contract_sha256)
        {
            return Err(MarketStreamCalendarError::SessionProofInvalid);
        }
        Ok(())
    }

    pub fn calendar_source(&self) -> &'static str {
        KRX_SOURCE
    }

    pub fn calendar_source_version(&self) -> &'static str {
        KRX_SOURCE_VERSION
    }
}

/// UTC bounds derived from the closed, hash-pinned KRX session-window file.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct IntradaySessionWindow {
    pub session_date: NaiveDate,
    pub open_at: DateTime<Utc>,
    pub close_at: DateTime<Utc>,
}

impl IntradaySessionWindow {
    pub fn new(
        session_date: NaiveDate,
        open_at: DateTime<Utc>,
        close_at: DateTime<Utc>,
    ) -> Result<Self, MarketStreamCalendarError> {
        if open_at >= close_at
            || (open_at
                .with_timezone(&FixedOffset::east_opt(9 * 60 * 60).expect("valid KST offset")))
            .date_naive()
                != session_date
            || (close_at
                .with_timezone(&FixedOffset::east_opt(9 * 60 * 60).expect("valid KST offset")))
            .date_naive()
                != session_date
        {
            return Err(MarketStreamCalendarError::SessionProofInvalid);
        }
        Ok(Self {
            session_date,
            open_at,
            close_at,
        })
    }
}

#[derive(Debug, Clone)]
pub struct OwnerMarketStreamCalendarRepository {
    pool: PgPool,
}

impl OwnerMarketStreamCalendarRepository {
    pub fn new(pool: PgPool) -> Self {
        Self { pool }
    }

    pub fn pool(&self) -> &PgPool {
        &self.pool
    }

    /// Read the database wall clock used by stream day resolution.
    pub async fn current_database_time(&self) -> Result<DateTime<Utc>, MarketStreamCalendarError> {
        self.current_database_time_with_calendar_policy(IntradayCalendarReadPolicy::Standard)
            .await
    }

    async fn current_database_time_with_calendar_policy(
        &self,
        policy: IntradayCalendarReadPolicy,
    ) -> Result<DateTime<Utc>, MarketStreamCalendarError> {
        let mut tx = self
            .begin_worker_transaction_with_calendar_policy(policy)
            .await?;
        let now = fresh_database_time(&mut tx).await?;
        tx.commit()
            .await
            .map_err(|_| MarketStreamCalendarError::CommitUnknown)?;
        Ok(now)
    }

    /// Resolve the exact current KIS calendar lineage for the supplied,
    /// already hash-pinned window contract. Missing evidence is an ordinary
    /// empty result so the runtime can remain closed without a provider GET.
    pub async fn resolve_current_session_proof(
        &self,
        owner_user_id: Uuid,
        window_contract_sha256: &str,
    ) -> Result<Option<IntradaySessionProof>, MarketStreamCalendarError> {
        self.resolve_current_session_proof_with_calendar_policy(
            owner_user_id,
            window_contract_sha256,
            IntradayCalendarReadPolicy::Standard,
        )
        .await
    }

    async fn resolve_current_session_proof_with_calendar_policy(
        &self,
        owner_user_id: Uuid,
        window_contract_sha256: &str,
        policy: IntradayCalendarReadPolicy,
    ) -> Result<Option<IntradaySessionProof>, MarketStreamCalendarError> {
        if owner_user_id.is_nil() || !canonical_prefixed_sha256(window_contract_sha256) {
            return Err(MarketStreamCalendarError::SessionProofInvalid);
        }
        let mut tx = self
            .begin_actor_transaction_with_calendar_policy(owner_user_id, policy)
            .await?;
        let fresh_now = fresh_database_time(&mut tx).await?;
        let rows: Vec<SessionProofDbRow> = sqlx::query_as(
            "SELECT calendar.session_date, calendar.source_batch_id,
                    calendar.content_sha256
               FROM public.trading_calendars AS calendar
               JOIN public.trading_calendar_versions AS version
                 ON version.exchange = calendar.exchange
                AND version.session_date = calendar.session_date
                AND version.session_type = calendar.session_type
                AND version.source_version = calendar.source_version
                AND version.source = $2
                AND version.timezone = 'Asia/Seoul'
                AND version.source_batch_id = calendar.source_batch_id
                AND version.content_sha256 = calendar.content_sha256
               JOIN public.data_batches AS batch
                 ON batch.source_batch_id = calendar.source_batch_id
                AND batch.provider = 'KRX'
                AND batch.market = 'KR'
                AND batch.kind = 'CALENDAR'
                AND batch.batch_date = calendar.session_date
                AND batch.content_sha256 = calendar.content_sha256
                AND batch.source_file_name = 'calendar.json'
                AND batch.fetch_mode = 'credentialed'
              WHERE calendar.exchange = 'KRX'
                AND calendar.session_date =
                    ($1::timestamptz AT TIME ZONE 'Asia/Seoul')::date
                AND calendar.session_type = 'TRADING'
                AND calendar.timezone = 'Asia/Seoul'
                AND calendar.source = $2
                AND calendar.source_version = $3
                AND calendar.retrieved_at <= $1
                AND calendar.retrieved_at >= $1 - INTERVAL '36 hours'
                AND version.retrieved_at <= $1
                AND version.retrieved_at >= $1 - INTERVAL '36 hours'
                AND batch.retrieved_at <= $1
                AND batch.retrieved_at >= $1 - INTERVAL '36 hours'
              ORDER BY calendar.session_date, calendar.source_batch_id,
                       calendar.content_sha256",
        )
        .bind(fresh_now)
        .bind(KRX_SOURCE)
        .bind(KRX_SOURCE_VERSION)
        .fetch_all(&mut *tx)
        .await
        .map_err(map_database_error)?;
        if rows.len() > 1 {
            return Err(MarketStreamCalendarError::CalendarProofUnavailable);
        }
        let proof = rows
            .into_iter()
            .next()
            .map(|row| row.into_proof(window_contract_sha256))
            .transpose()?;
        tx.commit()
            .await
            .map_err(|_| MarketStreamCalendarError::CommitUnknown)?;
        Ok(proof)
    }

    pub fn market_stream_calendar_reader(&self) -> MarketStreamCalendarReader<'_> {
        MarketStreamCalendarReader { repository: self }
    }

    async fn begin_actor_transaction_with_calendar_policy(
        &self,
        owner_user_id: Uuid,
        policy: IntradayCalendarReadPolicy,
    ) -> Result<Transaction<'_, Postgres>, MarketStreamCalendarError> {
        let mut tx = self.pool.begin().await.map_err(map_database_error)?;
        sqlx::query("SELECT pg_catalog.set_config('app.actor_user_id', $1, true)")
            .bind(owner_user_id.to_string())
            .execute(&mut *tx)
            .await
            .map_err(map_database_error)?;
        let (lock_timeout, statement_timeout) = policy.transaction_local_limits();
        sqlx::query(lock_timeout)
            .execute(&mut *tx)
            .await
            .map_err(map_database_error)?;
        sqlx::query(statement_timeout)
            .execute(&mut *tx)
            .await
            .map_err(map_database_error)?;
        Ok(tx)
    }

    async fn begin_worker_transaction_with_calendar_policy(
        &self,
        policy: IntradayCalendarReadPolicy,
    ) -> Result<Transaction<'_, Postgres>, MarketStreamCalendarError> {
        let mut tx = self.pool.begin().await.map_err(map_database_error)?;
        let (lock_timeout, statement_timeout) = policy.transaction_local_limits();
        sqlx::query(lock_timeout)
            .execute(&mut *tx)
            .await
            .map_err(map_database_error)?;
        sqlx::query(statement_timeout)
            .execute(&mut *tx)
            .await
            .map_err(map_database_error)?;
        Ok(tx)
    }
}

pub struct MarketStreamCalendarReader<'a> {
    repository: &'a OwnerMarketStreamCalendarRepository,
}

impl MarketStreamCalendarReader<'_> {
    pub async fn current_database_time(&self) -> Result<DateTime<Utc>, MarketStreamCalendarError> {
        self.repository
            .current_database_time_with_calendar_policy(
                IntradayCalendarReadPolicy::MarketStreamRuntime,
            )
            .await
    }

    pub async fn resolve_current_session_proof(
        &self,
        owner_user_id: Uuid,
        window_contract_sha256: &str,
    ) -> Result<Option<IntradaySessionProof>, MarketStreamCalendarError> {
        self.repository
            .resolve_current_session_proof_with_calendar_policy(
                owner_user_id,
                window_contract_sha256,
                IntradayCalendarReadPolicy::MarketStreamRuntime,
            )
            .await
    }
}

async fn fresh_database_time(
    tx: &mut Transaction<'_, Postgres>,
) -> Result<DateTime<Utc>, MarketStreamCalendarError> {
    sqlx::query_scalar("SELECT pg_catalog.clock_timestamp()")
        .fetch_one(&mut **tx)
        .await
        .map_err(map_database_error)
}

#[derive(Debug, FromRow)]
struct SessionProofDbRow {
    session_date: NaiveDate,
    source_batch_id: Uuid,
    content_sha256: String,
}

impl SessionProofDbRow {
    fn into_proof(
        self,
        window_contract_sha256: &str,
    ) -> Result<IntradaySessionProof, MarketStreamCalendarError> {
        IntradaySessionProof::new(
            self.session_date,
            self.source_batch_id,
            self.content_sha256,
            window_contract_sha256.to_owned(),
        )
    }
}

pub(super) async fn validate_session_lineage(
    tx: &mut Transaction<'_, Postgres>,
    session: &IntradaySessionProof,
    fresh_now: DateTime<Utc>,
) -> Result<(), MarketStreamCalendarError> {
    session.validate()?;
    let row: Option<(Uuid, i64)> = sqlx::query_as(
        "SELECT calendar.id, version.id
           FROM public.trading_calendars AS calendar
           JOIN public.trading_calendar_versions AS version
            ON version.exchange = calendar.exchange
            AND version.session_date = calendar.session_date
            AND version.session_type = calendar.session_type
            AND version.source_version = calendar.source_version
            AND version.source = $2
            AND version.timezone = 'Asia/Seoul'
            AND version.source_batch_id = calendar.source_batch_id
            AND version.content_sha256 = calendar.content_sha256
          JOIN public.data_batches AS batch
            ON batch.source_batch_id = calendar.source_batch_id
           AND batch.provider = 'KRX'
           AND batch.market = 'KR'
           AND batch.kind = 'CALENDAR'
           AND batch.batch_date = calendar.session_date
           AND batch.content_sha256 = calendar.content_sha256
           AND batch.source_file_name = 'calendar.json'
           AND batch.fetch_mode = 'credentialed'
          WHERE calendar.exchange = 'KRX'
            AND calendar.session_date = $1
            AND calendar.session_type = 'TRADING'
            AND calendar.timezone = 'Asia/Seoul'
            AND calendar.source = $2
            AND calendar.source_version = $3
            AND calendar.source_batch_id = $4
            AND calendar.content_sha256 = $5
            AND calendar.retrieved_at <= $6
            AND calendar.retrieved_at >= $6
                - INTERVAL '36 hours'
            AND version.retrieved_at <= $6
            AND version.retrieved_at >= $6
                - INTERVAL '36 hours'
            AND batch.retrieved_at <= $6
            AND batch.retrieved_at >= $6
                - INTERVAL '36 hours'
          ",
    )
    .bind(session.session_date)
    .bind(session.calendar_source())
    .bind(session.calendar_source_version())
    .bind(session.calendar_source_batch_id)
    .bind(&session.calendar_content_sha256)
    .bind(fresh_now)
    .fetch_optional(&mut **tx)
    .await
    .map_err(map_database_error)?;
    if row.is_none() {
        return Err(MarketStreamCalendarError::CalendarProofUnavailable);
    }
    let current_date: NaiveDate =
        sqlx::query_scalar("SELECT ($1::timestamptz AT TIME ZONE 'Asia/Seoul')::date")
            .bind(fresh_now)
            .fetch_one(&mut **tx)
            .await
            .map_err(map_database_error)?;
    if current_date != session.session_date {
        return Err(MarketStreamCalendarError::CalendarProofUnavailable);
    }
    Ok(())
}

fn canonical_unprefixed_sha256(value: &str) -> bool {
    value.len() == 64
        && value
            .bytes()
            .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
}

fn canonical_prefixed_sha256(value: &str) -> bool {
    value
        .strip_prefix("sha256:")
        .is_some_and(canonical_unprefixed_sha256)
}

fn map_database_error(_error: sqlx::Error) -> MarketStreamCalendarError {
    MarketStreamCalendarError::DatabaseUnavailable
}

#[cfg(test)]
mod tests {
    use super::{IntradayCalendarReadPolicy, IntradaySessionProof, IntradaySessionWindow};
    use chrono::{NaiveDate, TimeZone, Utc};
    use uuid::Uuid;

    #[test]
    fn calendar_policies_keep_standard_and_runtime_limits() {
        let (standard_lock, standard_statement) =
            IntradayCalendarReadPolicy::Standard.transaction_local_limits();
        let (runtime_lock, runtime_statement) =
            IntradayCalendarReadPolicy::MarketStreamRuntime.transaction_local_limits();

        assert_eq!(standard_lock, "SET LOCAL lock_timeout = '5s'");
        assert_eq!(standard_statement, "SET LOCAL statement_timeout = '30s'");
        assert_eq!(runtime_lock, "SET LOCAL lock_timeout = '1s'");
        assert_eq!(runtime_statement, "SET LOCAL statement_timeout = '1s'");
        for statement in [
            standard_lock,
            standard_statement,
            runtime_lock,
            runtime_statement,
        ] {
            assert!(statement.starts_with("SET LOCAL "));
            assert!(!statement.starts_with("SET SESSION "));
        }
    }

    #[test]
    fn session_proof_and_window_validate_canonical_inputs() {
        let date = NaiveDate::from_ymd_opt(2026, 9, 8).unwrap();
        let proof = IntradaySessionProof::new(
            date,
            Uuid::new_v4(),
            "a".repeat(64),
            format!("sha256:{}", "b".repeat(64)),
        )
        .unwrap();
        assert_eq!(proof.calendar_source(), "kis");
        assert_eq!(
            proof.calendar_source_version(),
            "kis-chk-holiday-v1:schema-1"
        );

        let window = IntradaySessionWindow::new(
            date,
            Utc.with_ymd_and_hms(2026, 9, 8, 0, 0, 0).unwrap(),
            Utc.with_ymd_and_hms(2026, 9, 8, 6, 30, 0).unwrap(),
        )
        .unwrap();
        assert_eq!(window.session_date, date);
    }
}

//! Isolated storage for invited members' synthetic ETF publications and
//! actor-private period reruns. These rows do not use generic report tables.

use crate::actor_tx::{actor_uuid, begin_actor_tx};
use crate::error::{TenancyError, TenancyResult};
use auth::entitlement::Actor;
use serde_json::Value;
use sqlx::{FromRow, PgPool};
use uuid::Uuid;

pub const DATASET_VERSION: &str = "invited-synthetic-etf-v1";
pub const STRATEGY_VERSION: &str = "inverse_volatility@1.0.0";
pub const BENCHMARK: &str = "equal_weight_buy_and_hold_synthetic_universe_v1";
const SEAT_REVOCATION_LOCK: &str = "SELECT pg_advisory_xact_lock(190345720, 2)";

#[derive(Debug, Clone, FromRow)]
struct TodayRow {
    expected_as_of: Option<chrono::NaiveDate>,
    expected_publication_due_at: Option<chrono::DateTime<chrono::Utc>>,
    next_expected_as_of: Option<chrono::NaiveDate>,
    next_session_opens_at: Option<chrono::DateTime<chrono::Utc>>,
    next_publication_due_at: Option<chrono::DateTime<chrono::Utc>>,
    publication_id: Option<Uuid>,
    as_of: Option<chrono::NaiveDate>,
    dataset_version: Option<String>,
    strategy_version: Option<String>,
    benchmark: Option<String>,
    cost_assumption: Option<Value>,
    earliest_start: Option<chrono::NaiveDate>,
    targets: Option<Value>,
    baseline: Option<Value>,
    publication_created_at: Option<chrono::DateTime<chrono::Utc>>,
}

#[derive(Debug, Clone)]
pub struct PublicationRow {
    pub id: Uuid,
    pub as_of: chrono::NaiveDate,
    pub dataset_version: String,
    pub strategy_version: String,
    pub benchmark: String,
    pub cost_assumption: Value,
    pub earliest_start: chrono::NaiveDate,
    pub targets: Value,
    pub baseline: Value,
    pub created_at: chrono::DateTime<chrono::Utc>,
}

#[derive(Debug, Clone)]
pub struct TodaySnapshot {
    pub expected_as_of: Option<chrono::NaiveDate>,
    pub expected_publication_due_at: Option<chrono::DateTime<chrono::Utc>>,
    pub next_expected_as_of: Option<chrono::NaiveDate>,
    pub next_session_opens_at: Option<chrono::DateTime<chrono::Utc>>,
    pub next_publication_due_at: Option<chrono::DateTime<chrono::Utc>>,
    pub publication: Option<PublicationRow>,
}

#[derive(Debug, Clone, FromRow)]
pub struct RunRow {
    pub id: Uuid,
    pub status: String,
    pub result: Option<Value>,
    pub requested_start_date: chrono::NaiveDate,
    pub requested_end_date: chrono::NaiveDate,
}

#[derive(Debug, Clone)]
pub struct RunSubmission {
    pub run: RunRow,
    pub created: bool,
}

#[derive(Debug, Clone, FromRow)]
struct PublicationWindow {
    earliest_start: chrono::NaiveDate,
    as_of: chrono::NaiveDate,
    session_dates: Value,
}

#[derive(Debug, Clone)]
pub struct InvitedEtfRepo {
    pool: PgPool,
}

impl InvitedEtfRepo {
    pub fn new(pool: PgPool) -> Self {
        Self { pool }
    }

    /// Load today's shared synthetic publication only when the actor has both
    /// exact-version recommendation and backtest grants on an active seat.
    pub async fn today(&self, actor: &Actor) -> TenancyResult<TodaySnapshot> {
        let user_id = actor_uuid(actor)?;
        let mut tx = begin_actor_tx(&self.pool, actor).await?;
        lock_seat_transitions(&mut tx).await?;
        let row = sqlx::query_as::<_, TodayRow>(
            "SELECT state.expected_as_of, state.expected_publication_due_at, \
                    state.next_expected_as_of, state.next_session_opens_at, \
                    state.next_publication_due_at, publication.id AS publication_id, \
                    publication.as_of, publication.dataset_version, \
                    publication.strategy_version, publication.benchmark, \
                    publication.cost_assumption, publication.earliest_start, \
                    publication.targets, publication.baseline, \
                    publication.created_at AS publication_created_at \
             FROM public.invited_etf_daily_state AS state \
             LEFT JOIN public.invited_etf_publications AS publication \
               ON publication.id = state.last_success_publication_id \
              AND publication.dataset_version = state.dataset_version \
             WHERE state.singleton = true \
               AND state.dataset_version = $2 \
               AND EXISTS (SELECT 1 FROM public.user_roles member_role \
                           WHERE member_role.user_id = $1 AND member_role.role_id = 'member') \
               AND NOT EXISTS (SELECT 1 FROM public.user_roles owner_role \
                               WHERE owner_role.user_id = $1 AND owner_role.role_id = 'owner') \
               AND EXISTS (SELECT 1 \
                           FROM public.invited_etf_seat_assignments AS seat \
                           JOIN public.invited_etf_access_grants AS g \
                             ON g.seat_assignment_id = seat.id \
                            AND g.user_id = seat.user_id \
                           WHERE seat.user_id = $1 AND seat.revoked_at IS NULL \
                             AND g.dataset_version = state.dataset_version \
                             AND g.use_kind = 'recommendation' \
                             AND g.revoked_at IS NULL) \
               AND EXISTS (SELECT 1 \
                           FROM public.invited_etf_seat_assignments AS seat \
                           JOIN public.invited_etf_access_grants AS g \
                             ON g.seat_assignment_id = seat.id \
                            AND g.user_id = seat.user_id \
                           WHERE seat.user_id = $1 AND seat.revoked_at IS NULL \
                             AND g.dataset_version = state.dataset_version \
                             AND g.use_kind = 'backtest' \
                             AND g.revoked_at IS NULL)",
        )
        .bind(user_id)
        .bind(DATASET_VERSION)
        .fetch_optional(&mut *tx)
        .await
        .map_err(TenancyError::from_sqlx)?
        .ok_or(TenancyError::Forbidden)?;
        tx.commit().await.map_err(TenancyError::from_sqlx)?;

        let publication = match (
            row.publication_id,
            row.as_of,
            row.dataset_version,
            row.strategy_version,
            row.benchmark,
            row.cost_assumption,
            row.earliest_start,
            row.targets,
            row.baseline,
            row.publication_created_at,
        ) {
            (
                Some(id),
                Some(as_of),
                Some(dataset_version),
                Some(strategy_version),
                Some(benchmark),
                Some(cost_assumption),
                Some(earliest_start),
                Some(targets),
                Some(baseline),
                Some(created_at),
            ) => Some(PublicationRow {
                id,
                as_of,
                dataset_version,
                strategy_version,
                benchmark,
                cost_assumption,
                earliest_start,
                targets,
                baseline,
                created_at,
            }),
            _ => None,
        };
        Ok(TodaySnapshot {
            expected_as_of: row.expected_as_of,
            expected_publication_due_at: row.expected_publication_due_at,
            next_expected_as_of: row.next_expected_as_of,
            next_session_opens_at: row.next_session_opens_at,
            next_publication_due_at: row.next_publication_due_at,
            publication,
        })
    }

    /// Insert one period-only run. The unique publication/actor/window key
    /// makes retries converge on the same private row.
    pub async fn submit_run(
        &self,
        actor: &Actor,
        publication_id: Uuid,
        start_date: chrono::NaiveDate,
        end_date: chrono::NaiveDate,
    ) -> TenancyResult<RunSubmission> {
        let user_id = actor_uuid(actor)?;
        let mut tx = begin_actor_tx(&self.pool, actor).await?;
        lock_seat_transitions(&mut tx).await?;
        let publication = sqlx::query_as::<_, PublicationWindow>(
            "SELECT publication.earliest_start, publication.as_of, publication.session_dates \
             FROM public.invited_etf_publications AS publication \
             WHERE publication.id = $1 AND publication.dataset_version = $2 \
               AND EXISTS (SELECT 1 FROM public.user_roles member_role \
                           WHERE member_role.user_id = $3 AND member_role.role_id = 'member') \
               AND NOT EXISTS (SELECT 1 FROM public.user_roles owner_role \
                               WHERE owner_role.user_id = $3 AND owner_role.role_id = 'owner') \
               AND EXISTS (SELECT 1 \
                           FROM public.invited_etf_seat_assignments AS seat \
                           JOIN public.invited_etf_access_grants AS g \
                             ON g.seat_assignment_id = seat.id \
                            AND g.user_id = seat.user_id \
                           WHERE seat.user_id = $3 AND seat.revoked_at IS NULL \
                             AND g.dataset_version = publication.dataset_version \
                             AND g.use_kind = 'backtest' \
                             AND g.revoked_at IS NULL)",
        )
        .bind(publication_id)
        .bind(DATASET_VERSION)
        .bind(user_id)
        .fetch_optional(&mut *tx)
        .await
        .map_err(TenancyError::from_sqlx)?
        .ok_or(TenancyError::NotFound)?;

        if start_date < publication.earliest_start || end_date > publication.as_of {
            return Err(TenancyError::InvalidState(
                "period is outside the publication's synthetic history".to_owned(),
            ));
        }
        let session_dates = parse_publication_sessions(
            publication.session_dates,
            publication.earliest_start,
            publication.as_of,
        )
        .ok_or_else(|| {
            TenancyError::ResultIntegrity("publication synthetic session set is invalid".to_owned())
        })?;
        let included_sessions = session_dates
            .iter()
            .filter(|day| **day >= start_date && **day <= end_date)
            .count();
        if !(2..=756).contains(&included_sessions) {
            return Err(TenancyError::InvalidState(
                "period must include between two and 756 synthetic sessions".to_owned(),
            ));
        }

        let inserted = sqlx::query_as::<_, RunRow>(
            "INSERT INTO public.invited_etf_runs \
                (publication_id, owner_user_id, start_date, end_date, status) \
             VALUES ($1, $2, $3, $4, 'queued') \
             ON CONFLICT (publication_id, owner_user_id, start_date, end_date) \
             DO NOTHING \
                RETURNING id, status, result, start_date AS requested_start_date, \
                          end_date AS requested_end_date",
        )
        .bind(publication_id)
        .bind(user_id)
        .bind(start_date)
        .bind(end_date)
        .fetch_optional(&mut *tx)
        .await
        .map_err(TenancyError::from_sqlx)?;

        let (run, created) = match inserted {
            Some(run) => (run, true),
            None => {
                let run = sqlx::query_as::<_, RunRow>(
                    "SELECT id, status, result, start_date AS requested_start_date, \
                            end_date AS requested_end_date \
                     FROM public.invited_etf_runs \
                     WHERE publication_id = $1 AND owner_user_id = $2 \
                       AND start_date = $3 AND end_date = $4",
                )
                .bind(publication_id)
                .bind(user_id)
                .bind(start_date)
                .bind(end_date)
                .fetch_optional(&mut *tx)
                .await
                .map_err(TenancyError::from_sqlx)?
                .ok_or(TenancyError::NotFound)?;
                (run, false)
            }
        };
        tx.commit().await.map_err(TenancyError::from_sqlx)?;
        Ok(RunSubmission { run, created })
    }

    /// Return one run only while the caller still owns an active backtest
    /// grant for the exact publication version.
    pub async fn get_run(&self, actor: &Actor, run_id: Uuid) -> TenancyResult<Option<RunRow>> {
        let user_id = actor_uuid(actor)?;
        let mut tx = begin_actor_tx(&self.pool, actor).await?;
        lock_seat_transitions(&mut tx).await?;
        let run = sqlx::query_as::<_, RunRow>(
            "SELECT run.id, run.status, run.result, \
                    run.start_date AS requested_start_date, \
                    run.end_date AS requested_end_date \
             FROM public.invited_etf_runs AS run \
             JOIN public.invited_etf_publications AS publication \
               ON publication.id = run.publication_id \
             WHERE run.id = $1 AND run.owner_user_id = $2 \
               AND EXISTS (SELECT 1 FROM public.user_roles member_role \
                           WHERE member_role.user_id = $2 AND member_role.role_id = 'member') \
               AND NOT EXISTS (SELECT 1 FROM public.user_roles owner_role \
                               WHERE owner_role.user_id = $2 AND owner_role.role_id = 'owner') \
               AND EXISTS (SELECT 1 \
                           FROM public.invited_etf_seat_assignments AS seat \
                           JOIN public.invited_etf_access_grants AS g \
                             ON g.seat_assignment_id = seat.id \
                            AND g.user_id = seat.user_id \
                           WHERE seat.user_id = $2 AND seat.revoked_at IS NULL \
                             AND g.dataset_version = publication.dataset_version \
                             AND g.use_kind = 'backtest' \
                             AND g.revoked_at IS NULL)",
        )
        .bind(run_id)
        .bind(user_id)
        .fetch_optional(&mut *tx)
        .await
        .map_err(TenancyError::from_sqlx)?;
        tx.commit().await.map_err(TenancyError::from_sqlx)?;
        Ok(run)
    }
}

async fn lock_seat_transitions(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
) -> TenancyResult<()> {
    sqlx::query(SEAT_REVOCATION_LOCK)
        .execute(&mut **tx)
        .await
        .map_err(TenancyError::from_sqlx)?;
    Ok(())
}

fn parse_publication_sessions(
    value: Value,
    earliest_start: chrono::NaiveDate,
    as_of: chrono::NaiveDate,
) -> Option<Vec<chrono::NaiveDate>> {
    let values = value.as_array()?;
    if !(2..=756).contains(&values.len()) {
        return None;
    }
    let sessions = values
        .iter()
        .map(|value| {
            let date = value.as_str()?;
            let parsed = chrono::NaiveDate::parse_from_str(date, "%Y-%m-%d").ok()?;
            (parsed.format("%Y-%m-%d").to_string() == date).then_some(parsed)
        })
        .collect::<Option<Vec<_>>>()?;
    if sessions.first() != Some(&earliest_start)
        || sessions.last() != Some(&as_of)
        || sessions.windows(2).any(|pair| pair[0] >= pair[1])
    {
        return None;
    }
    Some(sessions)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn publication_calendar_must_be_ordered_canonical_and_bounded() {
        let start = chrono::NaiveDate::from_ymd_opt(2026, 1, 2).unwrap();
        let end = chrono::NaiveDate::from_ymd_opt(2026, 1, 5).unwrap();
        let valid = serde_json::json!(["2026-01-02", "2026-01-05"]);
        assert_eq!(
            parse_publication_sessions(valid, start, end),
            Some(vec![start, end])
        );
        assert!(
            parse_publication_sessions(serde_json::json!(["2026-1-2", "2026-01-05"]), start, end)
                .is_none()
        );
        assert!(
            parse_publication_sessions(serde_json::json!(["2026-01-02", "2026-01-02"]), start, end)
                .is_none()
        );
    }
}

//! Narrow HTTP surface for invited members' synthetic ETF publications and
//! their private period-only reruns.

use crate::http::error::{api_error, request_id};
use crate::http::session::{Session, require_csrf};
use crate::http::state::{ApiState, InvitedEtfMode};
use crate::http::{JsonBody, tenancy_response};
use crate::repos::invited_etf::{
    BENCHMARK, DATASET_VERSION, InvitedEtfRepo, PublicationRow, STRATEGY_VERSION,
};
use axum::Json;
use axum::extract::{Path, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::{IntoResponse, Response};
use chrono::{DateTime, Duration, FixedOffset, NaiveDate, Utc};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::BTreeSet;
use uuid::Uuid;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
enum TodayStatus {
    Current,
    Stale,
    PendingClose,
    Unavailable,
    Closed,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
enum RunStatus {
    Queued,
    Running,
    Completed,
    Failed,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct TargetDto {
    symbol: String,
    reason: String,
    weight_pct: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct CostAssumptionDto {
    profile_id: String,
    version: String,
    /// Decimal fraction of notional; 0.00015 is 0.015% (1.5 bps).
    commission_rate: f64,
    min_commission_krw: u64,
    /// Decimal fraction of notional, not percentage points or basis points.
    sell_tax_rate: f64,
    /// Basis points.
    slippage_bps: u32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct BaselineDto {
    start_date: String,
    end_date: String,
    total_return_pct: f64,
    max_drawdown_pct: f64,
}

#[derive(Debug, Clone, Serialize)]
struct PublicationDto {
    id: Uuid,
    as_of: NaiveDate,
    dataset_version: String,
    strategy_version: String,
    benchmark: String,
    cost_assumption: CostAssumptionDto,
    earliest_start: NaiveDate,
    targets: Vec<TargetDto>,
    baseline: BaselineDto,
}

#[derive(Debug, Serialize)]
struct TodayResponse {
    status: TodayStatus,
    publication: Option<PublicationDto>,
}

#[derive(Debug, Serialize)]
struct RunResponse {
    id: Uuid,
    status: RunStatus,
    result: Option<BaselineDto>,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct CreateRunBody {
    start_date: String,
    end_date: String,
}

pub async fn today(
    State(state): State<ApiState>,
    session: Session,
    headers: HeaderMap,
) -> Response {
    if state.cfg.invited_etf_mode != InvitedEtfMode::Synthetic {
        return Json(TodayResponse {
            status: TodayStatus::Closed,
            publication: None,
        })
        .into_response();
    }

    let repo = InvitedEtfRepo::new(state.app_pool.clone());
    match repo.today(&session.actor()).await {
        Ok(snapshot) => {
            let now = (state.cfg.intraday_now)();
            let status = today_status(now, &snapshot);
            let publication = match snapshot.publication {
                Some(row) => match publication_dto(row) {
                    Ok(publication) => Some(publication),
                    Err(()) => return internal_error(&headers),
                },
                None => None,
            };
            (
                StatusCode::OK,
                Json(TodayResponse {
                    status,
                    publication,
                }),
            )
                .into_response()
        }
        Err(error) => tenancy_response(error, &request_id(&headers), "RESOURCE_NOT_FOUND"),
    }
}

pub(super) async fn create_run(
    State(state): State<ApiState>,
    Path(publication_id): Path<Uuid>,
    session: Session,
    headers: HeaderMap,
    JsonBody(body): JsonBody<CreateRunBody>,
) -> Response {
    if let Err(response) = require_csrf(&headers, &session.0) {
        return response;
    }
    if state.cfg.invited_etf_mode != InvitedEtfMode::Synthetic {
        return closed_error(&headers);
    }
    let Some(start_date) = crate::http::validation::parse_date(&body.start_date) else {
        return invalid_date(&headers);
    };
    let Some(end_date) = crate::http::validation::parse_date(&body.end_date) else {
        return invalid_date(&headers);
    };
    if start_date > end_date {
        return invalid_date(&headers);
    }

    let repo = InvitedEtfRepo::new(state.app_pool.clone());
    match repo
        .submit_run(&session.actor(), publication_id, start_date, end_date)
        .await
    {
        Ok(submission) => match run_response(submission.run) {
            Ok(body) => {
                let status = if submission.created {
                    StatusCode::ACCEPTED
                } else {
                    StatusCode::OK
                };
                (status, Json(body)).into_response()
            }
            Err(()) => internal_error(&headers),
        },
        Err(crate::error::TenancyError::InvalidState(_)) => invalid_date(&headers),
        Err(crate::error::TenancyError::ResultIntegrity(_)) => internal_error(&headers),
        Err(error) => tenancy_response(error, &request_id(&headers), "RESOURCE_NOT_FOUND"),
    }
}

pub async fn get_run(
    State(state): State<ApiState>,
    Path(run_id): Path<Uuid>,
    session: Session,
    headers: HeaderMap,
) -> Response {
    if state.cfg.invited_etf_mode != InvitedEtfMode::Synthetic {
        return resource_not_found(&headers);
    }
    let repo = InvitedEtfRepo::new(state.app_pool.clone());
    match repo.get_run(&session.actor(), run_id).await {
        Ok(Some(row)) => match run_response(row) {
            Ok(body) => (StatusCode::OK, Json(body)).into_response(),
            Err(()) => internal_error(&headers),
        },
        Ok(None) => resource_not_found(&headers),
        Err(crate::error::TenancyError::Forbidden | crate::error::TenancyError::NotFound) => {
            resource_not_found(&headers)
        }
        Err(error) => tenancy_response(error, &request_id(&headers), "RESOURCE_NOT_FOUND"),
    }
}

fn publication_dto(row: PublicationRow) -> Result<PublicationDto, ()> {
    if row.dataset_version != DATASET_VERSION
        || row.strategy_version != STRATEGY_VERSION
        || row.benchmark != BENCHMARK
    {
        return Err(());
    }
    let cost_assumption =
        serde_json::from_value::<CostAssumptionDto>(row.cost_assumption).map_err(|_| ())?;
    if cost_assumption.profile_id != "KRX_ETF_DEFAULT"
        || cost_assumption.version != "1"
        || cost_assumption.commission_rate != 0.00015
        || cost_assumption.min_commission_krw != 1_000
        || cost_assumption.sell_tax_rate != 0.0
        || cost_assumption.slippage_bps != 10
    {
        return Err(());
    }
    let targets = serde_json::from_value::<Vec<TargetDto>>(row.targets).map_err(|_| ())?;
    let unique_symbols = targets
        .iter()
        .map(|target| target.symbol.as_str())
        .collect::<BTreeSet<_>>();
    if targets.is_empty()
        || targets.len() > 11
        || unique_symbols.len() != targets.len()
        || targets.iter().any(|target| {
            !is_synthetic_symbol(&target.symbol)
                || target.reason.trim().is_empty()
                || target.reason.len() > 280
                || !target.weight_pct.is_finite()
                || !(0.0..=100.0).contains(&target.weight_pct)
        })
    {
        return Err(());
    }
    let baseline = parse_baseline(row.baseline).map_err(|_| ())?;
    let Some(baseline_start) = crate::http::validation::parse_date(&baseline.start_date) else {
        return Err(());
    };
    let Some(baseline_end) = crate::http::validation::parse_date(&baseline.end_date) else {
        return Err(());
    };
    if baseline_start < row.earliest_start
        || baseline_end > row.as_of
        || baseline_start > baseline_end
    {
        return Err(());
    }
    Ok(PublicationDto {
        id: row.id,
        as_of: row.as_of,
        dataset_version: row.dataset_version,
        strategy_version: row.strategy_version,
        benchmark: row.benchmark,
        cost_assumption,
        earliest_start: row.earliest_start,
        targets,
        baseline,
    })
}

/// Interpret only the worker-persisted session schedule. The API does not
/// reproduce the synthetic trading calendar; missing, expired, or malformed
/// schedule data can never keep an old publication current or imply a closure.
fn today_status(
    now: DateTime<Utc>,
    snapshot: &crate::repos::invited_etf::TodaySnapshot,
) -> TodayStatus {
    let seoul = FixedOffset::east_opt(9 * 60 * 60).expect("fixed Seoul offset");
    let today_seoul = now.with_timezone(&seoul).date_naive();

    let current_target_pending = snapshot
        .expected_as_of
        .zip(snapshot.expected_publication_due_at)
        .is_some_and(|(expected_as_of, due_at)| {
            let session_opens_at =
                due_at.checked_sub_signed(Duration::hours(6) + Duration::minutes(30));
            expected_as_of == today_seoul
                && due_at.with_timezone(&seoul).date_naive() == expected_as_of
                && session_opens_at.is_some_and(|opens_at| now >= opens_at)
                && now < due_at
        });
    let successor_session_pending = snapshot
        .next_expected_as_of
        .zip(snapshot.next_session_opens_at)
        .zip(snapshot.next_publication_due_at)
        .is_some_and(|((next_as_of, opens_at), due_at)| {
            next_as_of == today_seoul
                && opens_at.with_timezone(&seoul).date_naive() == next_as_of
                && due_at.with_timezone(&seoul).date_naive() == next_as_of
                && opens_at < due_at
                && now >= opens_at
                && now < due_at
        });
    if current_target_pending || successor_session_pending {
        return TodayStatus::PendingClose;
    }

    let Some(publication) = snapshot.publication.as_ref() else {
        return TodayStatus::Unavailable;
    };
    let Some(expected_as_of) = snapshot.expected_as_of else {
        return TodayStatus::Stale;
    };
    let Some(expected_due_at) = snapshot.expected_publication_due_at else {
        return TodayStatus::Stale;
    };
    if expected_due_at.with_timezone(&seoul).date_naive() != expected_as_of {
        return TodayStatus::Stale;
    }

    if publication.as_of == expected_as_of
        && today_seoul == expected_as_of
        && now >= expected_due_at
        && publication.created_at >= expected_due_at
        && now >= publication.created_at
    {
        return TodayStatus::Current;
    }

    let known_closure = snapshot
        .next_expected_as_of
        .zip(snapshot.next_session_opens_at)
        .zip(snapshot.next_publication_due_at)
        .is_some_and(|((next_as_of, next_open), next_due)| {
            publication.as_of == expected_as_of
                && expected_due_at <= publication.created_at
                && today_seoul > expected_as_of
                && next_as_of >= today_seoul
                && next_open.with_timezone(&seoul).date_naive() == next_as_of
                && next_due.with_timezone(&seoul).date_naive() == next_as_of
                && next_open < next_due
                && next_open - publication.created_at <= Duration::days(7)
                && now >= publication.created_at
                && now < next_open
                && now < next_due
        });
    if known_closure {
        return TodayStatus::Closed;
    }

    TodayStatus::Stale
}

fn run_response(row: crate::repos::invited_etf::RunRow) -> Result<RunResponse, ()> {
    let status = match row.status.as_str() {
        "queued" => RunStatus::Queued,
        "running" => RunStatus::Running,
        "completed" => RunStatus::Completed,
        "failed" => RunStatus::Failed,
        _ => return Err(()),
    };
    let result = row.result.map(parse_baseline).transpose().map_err(|_| ())?;
    if (status == RunStatus::Completed) != result.is_some() {
        return Err(());
    }
    if let Some(result) = result.as_ref() {
        let Some(start) = crate::http::validation::parse_date(&result.start_date) else {
            return Err(());
        };
        let Some(end) = crate::http::validation::parse_date(&result.end_date) else {
            return Err(());
        };
        if start > end
            || start < row.requested_start_date
            || end > row.requested_end_date
            || result.max_drawdown_pct > 0.0
        {
            return Err(());
        }
    }
    Ok(RunResponse {
        id: row.id,
        status,
        result,
    })
}

fn is_synthetic_symbol(symbol: &str) -> bool {
    let Some(suffix) = symbol.strip_prefix("SIM") else {
        return false;
    };
    if suffix.len() != 3 || !suffix.bytes().all(|byte| byte.is_ascii_digit()) {
        return false;
    }
    suffix
        .parse::<u8>()
        .is_ok_and(|index| (1..=11).contains(&index))
}

fn parse_baseline(value: Value) -> Result<BaselineDto, ()> {
    let baseline = serde_json::from_value::<BaselineDto>(value).map_err(|_| ())?;
    if !baseline.total_return_pct.is_finite()
        || !baseline.max_drawdown_pct.is_finite()
        || baseline.max_drawdown_pct > 0.0
    {
        return Err(());
    }
    Ok(baseline)
}

fn invalid_date(headers: &HeaderMap) -> Response {
    api_error(
        StatusCode::BAD_REQUEST,
        "INVALID_DATE",
        "start_date and end_date must be ordered ISO dates within the publication history",
        &request_id(headers),
        None,
    )
}

fn closed_error(headers: &HeaderMap) -> Response {
    api_error(
        StatusCode::FORBIDDEN,
        "FORBIDDEN",
        "invited ETF surface is closed",
        &request_id(headers),
        None,
    )
}

fn resource_not_found(headers: &HeaderMap) -> Response {
    api_error(
        StatusCode::NOT_FOUND,
        "RESOURCE_NOT_FOUND",
        "resource not found",
        &request_id(headers),
        None,
    )
}

fn internal_error(headers: &HeaderMap) -> Response {
    api_error(
        StatusCode::INTERNAL_SERVER_ERROR,
        "INTERNAL",
        "invited ETF data is unavailable",
        &request_id(headers),
        None,
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::repos::invited_etf::{PublicationRow, TodaySnapshot};

    #[test]
    fn baseline_requires_finite_percent_points_and_nonpositive_drawdown() {
        let valid = serde_json::json!({
            "start_date": "2026-01-02",
            "end_date": "2026-12-02",
            "total_return_pct": 12.5,
            "max_drawdown_pct": -8.25
        });
        assert!(parse_baseline(valid).is_ok());

        let positive_drawdown = serde_json::json!({
            "start_date": "2026-01-02",
            "end_date": "2026-12-02",
            "total_return_pct": 12.5,
            "max_drawdown_pct": 0.1
        });
        assert!(parse_baseline(positive_drawdown).is_err());
    }

    #[test]
    fn request_shape_rejects_private_or_strategy_overrides() {
        assert!(
            serde_json::from_value::<CreateRunBody>(serde_json::json!({
                "start_date": "2026-01-02",
                "end_date": "2026-12-02",
                "dataset_version": "owner-data"
            }))
            .is_err()
        );
    }

    fn sample_snapshot(
        expected_as_of: Option<NaiveDate>,
        expected_due_at: Option<DateTime<Utc>>,
        next_expected_as_of: Option<NaiveDate>,
        next_session_opens_at: Option<DateTime<Utc>>,
        next_publication_due_at: Option<DateTime<Utc>>,
        publication: Option<(NaiveDate, DateTime<Utc>)>,
    ) -> TodaySnapshot {
        let publication = publication.map(|(as_of, created_at)| PublicationRow {
            id: Uuid::from_u128(1),
            as_of,
            dataset_version: DATASET_VERSION.to_owned(),
            strategy_version: STRATEGY_VERSION.to_owned(),
            benchmark: BENCHMARK.to_owned(),
            cost_assumption: serde_json::json!({}),
            earliest_start: as_of,
            targets: serde_json::json!([]),
            baseline: serde_json::json!({}),
            created_at,
        });
        TodaySnapshot {
            expected_as_of,
            expected_publication_due_at: expected_due_at,
            next_expected_as_of,
            next_session_opens_at,
            next_publication_due_at,
            publication,
        }
    }

    fn utc(year: i32, month: u32, day: u32, hour: u32, minute: u32) -> DateTime<Utc> {
        NaiveDate::from_ymd_opt(year, month, day)
            .unwrap()
            .and_hms_opt(hour, minute, 0)
            .unwrap()
            .and_utc()
    }

    #[test]
    fn current_requires_the_due_publication_for_the_current_kst_date() {
        let as_of = NaiveDate::from_ymd_opt(2026, 12, 3).unwrap();
        let due = utc(2026, 12, 3, 6, 30); // 15:30 KST
        let snapshot = sample_snapshot(
            Some(as_of),
            Some(due),
            Some(NaiveDate::from_ymd_opt(2026, 12, 4).unwrap()),
            Some(utc(2026, 12, 4, 0, 0)),
            Some(utc(2026, 12, 4, 6, 30)),
            Some((as_of, due + Duration::minutes(1))),
        );
        assert_eq!(
            today_status(due + Duration::minutes(2), &snapshot),
            TodayStatus::Current
        );
    }

    #[test]
    fn worker_stopped_before_a_later_session_is_pending_until_close_then_stale() {
        let prior = NaiveDate::from_ymd_opt(2026, 12, 3).unwrap();
        let next = NaiveDate::from_ymd_opt(2026, 12, 4).unwrap();
        let due = utc(2026, 12, 3, 6, 30);
        let created = due + Duration::minutes(1);
        let snapshot = sample_snapshot(
            Some(prior),
            Some(due),
            Some(next),
            Some(utc(2026, 12, 4, 0, 0)),
            Some(utc(2026, 12, 4, 6, 30)),
            Some((prior, created)),
        );
        assert_eq!(
            today_status(utc(2026, 12, 4, 1, 0), &snapshot),
            TodayStatus::PendingClose,
            "an open synthetic session before close is pending, not stale"
        );
        assert_eq!(
            today_status(utc(2026, 12, 4, 7, 0), &snapshot),
            TodayStatus::Stale,
            "a missed EOD publication is stale after the due instant"
        );
        assert_eq!(
            today_status(utc(2026, 12, 7, 7, 0), &snapshot),
            TodayStatus::Stale,
            "a worker offline beyond the next due session remains stale"
        );
    }

    #[test]
    fn weekend_closure_may_show_the_last_success_only_within_a_known_interval() {
        let prior = NaiveDate::from_ymd_opt(2026, 12, 4).unwrap();
        let next = NaiveDate::from_ymd_opt(2026, 12, 7).unwrap();
        let due = utc(2026, 12, 4, 6, 30);
        let created = due + Duration::minutes(1);
        let snapshot = sample_snapshot(
            Some(prior),
            Some(due),
            Some(next),
            Some(utc(2026, 12, 7, 0, 0)),
            Some(utc(2026, 12, 7, 6, 30)),
            Some((prior, created)),
        );
        assert_eq!(
            today_status(utc(2026, 12, 5, 3, 0), &snapshot),
            TodayStatus::Closed
        );

        let expired_schedule = sample_snapshot(
            Some(prior),
            Some(due),
            None,
            None,
            None,
            Some((prior, created)),
        );
        assert_eq!(
            today_status(utc(2026, 12, 5, 3, 0), &expired_schedule),
            TodayStatus::Stale
        );
    }

    #[test]
    fn before_close_without_a_publication_is_pending_when_schedule_is_known() {
        let today = NaiveDate::from_ymd_opt(2026, 12, 4).unwrap();
        let previous = NaiveDate::from_ymd_opt(2026, 12, 3).unwrap();
        let due = utc(2026, 12, 4, 6, 30);
        let snapshot = sample_snapshot(
            Some(previous),
            Some(utc(2026, 12, 3, 6, 30)),
            Some(today),
            Some(utc(2026, 12, 4, 0, 0)),
            Some(due),
            None,
        );
        assert_eq!(
            today_status(utc(2026, 12, 4, 3, 0), &snapshot),
            TodayStatus::PendingClose
        );
        let same_day_target = sample_snapshot(
            Some(today),
            Some(due),
            Some(NaiveDate::from_ymd_opt(2026, 12, 7).unwrap()),
            Some(utc(2026, 12, 7, 0, 0)),
            Some(utc(2026, 12, 7, 6, 30)),
            None,
        );
        assert_eq!(
            today_status(utc(2026, 12, 4, 3, 0), &same_day_target),
            TodayStatus::PendingClose
        );
        let no_schedule = sample_snapshot(None, None, None, None, None, None);
        assert_eq!(
            today_status(utc(2026, 12, 4, 3, 0), &no_schedule),
            TodayStatus::Unavailable
        );
    }

    #[test]
    fn publication_targets_are_limited_to_the_fixed_synthetic_universe() {
        assert!(is_synthetic_symbol("SIM001"));
        assert!(is_synthetic_symbol("SIM011"));
        assert!(!is_synthetic_symbol("SIM000"));
        assert!(!is_synthetic_symbol("SIM012"));
        assert!(!is_synthetic_symbol("069500.KRX"));
    }

    #[test]
    fn completed_run_result_must_stay_inside_its_requested_period() {
        let requested_start_date = NaiveDate::from_ymd_opt(2026, 1, 1).unwrap();
        let requested_end_date = NaiveDate::from_ymd_opt(2026, 12, 31).unwrap();
        let row = crate::repos::invited_etf::RunRow {
            id: Uuid::from_u128(2),
            status: "completed".to_owned(),
            result: Some(serde_json::json!({
                "start_date": "2025-12-31",
                "end_date": "2026-12-31",
                "total_return_pct": 1.0,
                "max_drawdown_pct": -2.0
            })),
            requested_start_date,
            requested_end_date,
        };
        assert!(run_response(row).is_err());
    }
}

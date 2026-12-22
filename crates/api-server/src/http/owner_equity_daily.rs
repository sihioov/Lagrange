//! Owner-only settings and read API for registered-equity Daily publications.

use std::collections::BTreeSet;

use auth::entitlement::{AccessRequest, CalendarDate, DatasetId, EntitlementService, KrUse};
use axum::Json;
use axum::extract::rejection::QueryRejection;
use axum::extract::{Path, Query, State};
use axum::http::{HeaderMap, HeaderValue, StatusCode};
use axum::response::{IntoResponse, Response};
use chrono::{DateTime, NaiveDate, SecondsFormat, Utc};
use factor_engine::fixed_stock_price_beta::ResearchCondition;
use factor_engine::owner_equity_daily::OwnerEquityDailySelectionReason;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use uuid::Uuid;

use crate::http::entitlement::{KRX_EOD_DATASET, fresh_service};
use crate::http::error::{api_error, code_error, request_id};
use crate::http::idempotency;
use crate::http::pagination::Cursor;
use crate::http::session::{Session, require_csrf};
use crate::http::state::ApiState;
use crate::http::{JsonBody, audit};
use crate::repos::owner_equity_daily::{
    DailyPublicationCursor, OwnerEquityDailyPublicationRecord,
    OwnerEquityDailyPublicationSummaryRecord, OwnerEquityDailyRepoError,
};

const DEFAULT_PAGE_LIMIT: u32 = 20;
const MAX_PAGE_LIMIT: u32 = 50;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum OwnerEquityDailyStatus {
    Off,
    NoInstruments,
    NoReadyInstruments,
    MarketHoliday,
    CalendarUnverified,
    OutsideWindow,
    WaitingForInputs,
    RightsUnavailable,
    Published,
    Missed,
}

impl OwnerEquityDailyStatus {
    fn parse(value: &str) -> Option<Self> {
        match value {
            "off" => Some(Self::Off),
            "no_instruments" => Some(Self::NoInstruments),
            "no_ready_instruments" => Some(Self::NoReadyInstruments),
            "market_holiday" => Some(Self::MarketHoliday),
            "calendar_unverified" => Some(Self::CalendarUnverified),
            "outside_window" => Some(Self::OutsideWindow),
            "waiting_for_inputs" => Some(Self::WaitingForInputs),
            "rights_unavailable" => Some(Self::RightsUnavailable),
            "published" => Some(Self::Published),
            "missed" => Some(Self::Missed),
            _ => None,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum OwnerEquityDailyWaitingReason {
    EvaluationPending,
    ReadyBarsPending,
    SnapshotMissing,
    SnapshotGenerationMismatch,
    SnapshotVersionUnsupported,
    SnapshotVerificationFailed,
}

impl OwnerEquityDailyWaitingReason {
    fn parse(value: &str) -> Option<Self> {
        match value {
            "evaluation_pending" => Some(Self::EvaluationPending),
            "ready_bars_pending" => Some(Self::ReadyBarsPending),
            "snapshot_missing" => Some(Self::SnapshotMissing),
            "snapshot_generation_mismatch" => Some(Self::SnapshotGenerationMismatch),
            "snapshot_version_unsupported" => Some(Self::SnapshotVersionUnsupported),
            "snapshot_verification_failed" => Some(Self::SnapshotVerificationFailed),
            _ => None,
        }
    }
}

#[derive(Debug, Clone, Serialize)]
pub struct OwnerEquityDailyPublicationSummaryDto {
    pub publication_id: Uuid,
    pub session_date: NaiveDate,
    pub published_at: DateTime<Utc>,
    pub evaluated_count: u32,
    pub selected_count: u32,
    pub cash_weight_bps: u16,
}

#[derive(Debug, Clone, Serialize)]
pub struct OwnerEquityDailyStateDto {
    pub session_date: NaiveDate,
    pub enabled: bool,
    pub status: OwnerEquityDailyStatus,
    pub waiting_reason: Option<OwnerEquityDailyWaitingReason>,
    pub active_count: u32,
    pub ready_count: u32,
    pub cutoff_at: DateTime<Utc>,
    pub latest_publication: Option<OwnerEquityDailyPublicationSummaryDto>,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct OwnerEquityDailySettingsBody {
    pub enabled: bool,
}

#[derive(Debug, Clone, Serialize)]
pub struct OwnerEquityDailySettingsResponse {
    pub enabled: bool,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub(super) struct PublicationsQuery {
    cursor: Option<String>,
    limit: Option<u32>,
}

#[derive(Debug, Clone, Serialize)]
pub struct OwnerEquityDailyPublicationPageDto {
    pub items: Vec<OwnerEquityDailyPublicationSummaryDto>,
    pub next_cursor: Option<String>,
    pub has_more: bool,
}

#[derive(Debug, Clone, Serialize)]
pub struct OwnerEquityDailyItemDto {
    pub instrument_id: String,
    pub display_name: Option<String>,
    pub rank: u32,
    pub condition: ResearchCondition,
    pub reason: OwnerEquityDailySelectionReason,
    pub recommendation_order: Option<u32>,
    pub target_weight_bps: u16,
    pub return_20: f64,
    pub sma_20: f64,
    pub sma_60: f64,
    pub volatility_120: f64,
    pub membership_id: Uuid,
    pub generation_id: Uuid,
    pub generation: u64,
}

#[derive(Debug, Clone, Serialize)]
pub struct OwnerEquityDailyPublicationDetailDto {
    pub publication_id: Uuid,
    pub session_date: NaiveDate,
    pub published_at: DateTime<Utc>,
    pub evaluated_count: u32,
    pub selected_count: u32,
    pub cash_weight_bps: u16,
    pub signal_snapshot_id: Uuid,
    pub factor_version: String,
    pub rule_version: String,
    pub items: Vec<OwnerEquityDailyItemDto>,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
struct StoredDailyItem {
    instrument_id: String,
    display_name: Option<String>,
    rank: u32,
    condition: ResearchCondition,
    reason: OwnerEquityDailySelectionReason,
    recommendation_order: Option<u32>,
    target_weight_bps: u16,
    return_20: f64,
    sma_20: f64,
    sma_60: f64,
    volatility_120: f64,
    membership_id: Uuid,
    generation_id: Uuid,
    generation: u64,
    source: Value,
}

pub async fn get_state(
    State(state): State<ApiState>,
    session: Session,
    headers: HeaderMap,
) -> Response {
    let rid = request_id(&headers);
    if let Some(response) = require_owner(&session, &rid) {
        return no_store(response);
    }
    let record = match state
        .owner_equity_daily()
        .read_state(&session.actor())
        .await
    {
        Ok(value) => value,
        Err(error) => return no_store(repo_error(error, &rid)),
    };
    let service = match fresh_service(&state).await {
        Ok(value) => value,
        Err(response) => return no_store(response),
    };
    let today_allowed = service_allows_recommendation(&service, &session, record.session_date);
    let latest_publication = record.latest_publication.and_then(|latest| {
        service_allows_recommendation(&service, &session, latest.session_date)
            .then(|| summary_dto(latest))
    });
    let Some(mut status) = OwnerEquityDailyStatus::parse(&record.status) else {
        return no_store(integrity_error(&rid));
    };
    let mut waiting_reason = match record.waiting_reason.as_deref() {
        Some(value) => match OwnerEquityDailyWaitingReason::parse(value) {
            Some(parsed) => Some(parsed),
            None => return no_store(integrity_error(&rid)),
        },
        None => None,
    };
    if (status == OwnerEquityDailyStatus::WaitingForInputs) != waiting_reason.is_some() {
        return no_store(integrity_error(&rid));
    }
    if !today_allowed
        && matches!(
            status,
            OwnerEquityDailyStatus::WaitingForInputs
                | OwnerEquityDailyStatus::Published
                | OwnerEquityDailyStatus::RightsUnavailable
        )
    {
        status = OwnerEquityDailyStatus::RightsUnavailable;
        waiting_reason = None;
    }
    no_store(
        (
            StatusCode::OK,
            Json(OwnerEquityDailyStateDto {
                session_date: record.session_date,
                enabled: record.enabled,
                status,
                waiting_reason,
                active_count: record.active_count,
                ready_count: record.ready_count,
                cutoff_at: record.cutoff_at,
                latest_publication,
            }),
        )
            .into_response(),
    )
}

pub async fn update_settings(
    State(state): State<ApiState>,
    session: Session,
    headers: HeaderMap,
    JsonBody(body): JsonBody<OwnerEquityDailySettingsBody>,
) -> Response {
    let rid = request_id(&headers);
    if let Some(response) = mutation_guard(&session, &headers, &rid) {
        return no_store(response);
    }
    let Some(key) = validated_idempotency_key(&headers) else {
        return no_store(idempotency_key_error(&headers, &rid));
    };
    match state
        .owner_equity_daily()
        .set_enabled(&session.actor(), body.enabled, &key)
        .await
    {
        Ok(enabled) => {
            audit(
                &state,
                &session,
                &headers,
                "owner_equity.daily_settings.update",
                "owner_equity_daily_settings",
                &session.0.user_id.0,
                None,
                Some(json!({ "enabled": enabled })),
                None,
            )
            .await;
            no_store(
                (
                    StatusCode::OK,
                    Json(OwnerEquityDailySettingsResponse { enabled }),
                )
                    .into_response(),
            )
        }
        Err(error) => no_store(repo_error(error, &rid)),
    }
}

pub(super) async fn list_publications(
    State(state): State<ApiState>,
    session: Session,
    headers: HeaderMap,
    query: Result<Query<PublicationsQuery>, QueryRejection>,
) -> Response {
    let rid = request_id(&headers);
    if let Some(response) = require_owner(&session, &rid) {
        return no_store(response);
    }
    let Query(query) = match query {
        Ok(value) => value,
        Err(_) => {
            return no_store(invalid_parameter("cursor or limit is invalid", &rid));
        }
    };
    let limit = query.limit.unwrap_or(DEFAULT_PAGE_LIMIT);
    if !(1..=MAX_PAGE_LIMIT).contains(&limit)
        || query.cursor.as_ref().is_some_and(|value| value.len() > 512)
    {
        return no_store(invalid_parameter("cursor or limit is invalid", &rid));
    }
    let cursor = match decode_cursor(&state, query.cursor.as_deref(), &session.0.user_id.0) {
        Ok(value) => value,
        Err(InvalidDailyPublicationCursor) => {
            return no_store(code_error("INVALID_CURSOR", "cursor is invalid", &rid));
        }
    };
    let page = match state
        .owner_equity_daily()
        .list_publications(&session.actor(), cursor.as_ref(), limit as usize)
        .await
    {
        Ok(value) => value,
        Err(error) => return no_store(repo_error(error, &rid)),
    };
    let (rows, has_more) = if page.items.len() > limit as usize {
        let (visible, _) = page.items.split_at(limit as usize);
        (visible.to_vec(), true)
    } else {
        (page.items, false)
    };
    let mut dates = BTreeSet::from([page.current_session_date]);
    dates.extend(rows.iter().map(|row| row.session_date));
    if let Err(response) = require_recommendation_dates(&state, &session, &headers, dates).await {
        return no_store(response);
    }
    let next_cursor = if has_more {
        rows.last().map(|row| {
            Cursor {
                k: row
                    .published_at
                    .to_rfc3339_opts(SecondsFormat::Micros, true),
                i: row.publication_id.to_string(),
            }
            .encode(&owner_cursor_secret(&state, &session.0.user_id.0))
        })
    } else {
        None
    };
    no_store(
        (
            StatusCode::OK,
            Json(OwnerEquityDailyPublicationPageDto {
                items: rows.into_iter().map(summary_dto).collect(),
                next_cursor,
                has_more,
            }),
        )
            .into_response(),
    )
}

pub async fn get_publication(
    State(state): State<ApiState>,
    session: Session,
    headers: HeaderMap,
    Path(publication_id): Path<String>,
) -> Response {
    let rid = request_id(&headers);
    if let Some(response) = require_owner(&session, &rid) {
        return no_store(response);
    }
    let publication_id = match Uuid::parse_str(&publication_id) {
        Ok(value) if !value.is_nil() => value,
        _ => return no_store(code_error("RESOURCE_NOT_FOUND", "resource not found", &rid)),
    };
    let (current_session_date, publication) = match state
        .owner_equity_daily()
        .get_publication(&session.actor(), publication_id)
        .await
    {
        Ok(value) => value,
        Err(error) => return no_store(repo_error(error, &rid)),
    };
    if let Err(response) = require_recommendation_dates(
        &state,
        &session,
        &headers,
        BTreeSet::from([current_session_date]),
    )
    .await
    {
        return no_store(response);
    }
    let Some(publication) = publication else {
        return no_store(code_error("RESOURCE_NOT_FOUND", "resource not found", &rid));
    };
    if let Err(response) = require_recommendation_dates(
        &state,
        &session,
        &headers,
        BTreeSet::from([publication.summary.session_date]),
    )
    .await
    {
        return no_store(response);
    }
    let items = match publication_items(&publication) {
        Ok(value) => value,
        Err(()) => return no_store(integrity_error(&rid)),
    };
    no_store(
        (
            StatusCode::OK,
            Json(OwnerEquityDailyPublicationDetailDto {
                publication_id: publication.summary.publication_id,
                session_date: publication.summary.session_date,
                published_at: publication.summary.published_at,
                evaluated_count: publication.summary.evaluated_count,
                selected_count: publication.summary.selected_count,
                cash_weight_bps: publication.summary.cash_weight_bps,
                signal_snapshot_id: publication.signal_snapshot_id,
                factor_version: publication.factor_version,
                rule_version: publication.rule_version,
                items,
            }),
        )
            .into_response(),
    )
}

fn publication_items(
    publication: &OwnerEquityDailyPublicationRecord,
) -> Result<Vec<OwnerEquityDailyItemDto>, ()> {
    let stored: Vec<StoredDailyItem> =
        serde_json::from_value(publication.items.clone()).map_err(|_| ())?;
    if stored.len() != publication.summary.evaluated_count as usize {
        return Err(());
    }
    let mut selected = 0u32;
    let mut allocated = 0u32;
    let mut prior_rank = 0u32;
    let mut items = Vec::with_capacity(stored.len());
    for row in stored {
        if !canonical_instrument(&row.instrument_id)
            || row.rank == 0
            || row.rank <= prior_rank
            || row.membership_id.is_nil()
            || row.generation_id.is_nil()
            || row.generation == 0
            || row.display_name.as_ref().is_some_and(|name| {
                name.is_empty() || name.len() > 256 || name.chars().any(char::is_control)
            })
            || !row.return_20.is_finite()
            || !row.sma_20.is_finite()
            || !row.sma_60.is_finite()
            || !row.volatility_120.is_finite()
            || row.volatility_120 < 0.0
            || row.source.as_object().is_none()
        {
            return Err(());
        }
        match row.reason {
            OwnerEquityDailySelectionReason::Selected => {
                selected += 1;
                if row.condition != ResearchCondition::Bullish
                    || row.recommendation_order != Some(selected)
                    || row.target_weight_bps != 2_000
                {
                    return Err(());
                }
            }
            OwnerEquityDailySelectionReason::ConditionNotBullish => {
                if row.condition == ResearchCondition::Bullish
                    || row.recommendation_order.is_some()
                    || row.target_weight_bps != 0
                {
                    return Err(());
                }
            }
            OwnerEquityDailySelectionReason::SelectionLimitReached => {
                if row.condition != ResearchCondition::Bullish
                    || row.recommendation_order.is_some()
                    || row.target_weight_bps != 0
                {
                    return Err(());
                }
            }
        }
        if row.target_weight_bps > 10_000 {
            return Err(());
        }
        allocated += u32::from(row.target_weight_bps);
        prior_rank = row.rank;
        items.push(OwnerEquityDailyItemDto {
            instrument_id: row.instrument_id,
            display_name: row.display_name,
            rank: row.rank,
            condition: row.condition,
            reason: row.reason,
            recommendation_order: row.recommendation_order,
            target_weight_bps: row.target_weight_bps,
            return_20: row.return_20,
            sma_20: row.sma_20,
            sma_60: row.sma_60,
            volatility_120: row.volatility_120,
            membership_id: row.membership_id,
            generation_id: row.generation_id,
            generation: row.generation,
        });
    }
    if selected != publication.summary.selected_count
        || allocated + u32::from(publication.summary.cash_weight_bps) != 10_000
        || selected > 5
    {
        return Err(());
    }
    Ok(items)
}

async fn require_recommendation_dates(
    state: &ApiState,
    session: &Session,
    headers: &HeaderMap,
    dates: BTreeSet<NaiveDate>,
) -> Result<(), Response> {
    let rid = request_id(headers);
    let service = fresh_service(state).await?;
    for date in dates {
        if !service_allows_recommendation(&service, session, date) {
            return Err(api_error(
                StatusCode::FORBIDDEN,
                "DATA_ENTITLEMENT_REQUIRED",
                "an ACTIVE KRX entitlement covering use recommendation is required",
                &rid,
                None,
            ));
        }
    }
    Ok(())
}

fn service_allows_recommendation(
    service: &EntitlementService,
    session: &Session,
    date: NaiveDate,
) -> bool {
    let Ok(as_of) = CalendarDate::parse(&date.format("%Y-%m-%d").to_string()) else {
        return false;
    };
    service
        .authorize_use(
            KrUse::Recommendation,
            &AccessRequest {
                actor: session.actor(),
                dataset: DatasetId::new(KRX_EOD_DATASET),
                as_of,
            },
        )
        .is_ok()
}

fn summary_dto(
    record: OwnerEquityDailyPublicationSummaryRecord,
) -> OwnerEquityDailyPublicationSummaryDto {
    OwnerEquityDailyPublicationSummaryDto {
        publication_id: record.publication_id,
        session_date: record.session_date,
        published_at: record.published_at,
        evaluated_count: record.evaluated_count,
        selected_count: record.selected_count,
        cash_weight_bps: record.cash_weight_bps,
    }
}

#[derive(Debug)]
struct InvalidDailyPublicationCursor;

fn decode_cursor(
    state: &ApiState,
    raw: Option<&str>,
    owner_user_id: &str,
) -> Result<Option<DailyPublicationCursor>, InvalidDailyPublicationCursor> {
    let Some(raw) = raw else {
        return Ok(None);
    };
    let cursor = Cursor::decode(raw, &owner_cursor_secret(state, owner_user_id))
        .map_err(|_| InvalidDailyPublicationCursor)?;
    let published_at = DateTime::parse_from_rfc3339(&cursor.k)
        .map_err(|_| InvalidDailyPublicationCursor)?
        .with_timezone(&Utc);
    let publication_id = Uuid::parse_str(&cursor.i)
        .ok()
        .filter(|value| !value.is_nil())
        .ok_or(InvalidDailyPublicationCursor)?;
    Ok(Some(DailyPublicationCursor {
        published_at,
        publication_id,
    }))
}

fn owner_cursor_secret(state: &ApiState, owner_user_id: &str) -> Vec<u8> {
    let mut secret = Vec::with_capacity(state.cfg.cursor_secret.len() + 48);
    secret.extend_from_slice(&state.cfg.cursor_secret);
    secret.extend_from_slice(b"\0owner-equity-daily-cursor-v1\0");
    secret.extend_from_slice(owner_user_id.as_bytes());
    secret
}

fn require_owner(session: &Session, rid: &str) -> Option<Response> {
    (!session.actor().is_owner()).then(|| code_error("FORBIDDEN", "forbidden", rid))
}

fn mutation_guard(session: &Session, headers: &HeaderMap, rid: &str) -> Option<Response> {
    require_owner(session, rid).or_else(|| require_csrf(headers, &session.0).err())
}

fn validated_idempotency_key(headers: &HeaderMap) -> Option<String> {
    let key = idempotency::key_from(headers)?;
    job_queue::owner_equity_v2::durable_idempotency_key(&key)
        .ok()
        .map(|_| key)
}

fn idempotency_key_error(headers: &HeaderMap, rid: &str) -> Response {
    if idempotency::key_from(headers).is_none() {
        code_error(
            "IDEMPOTENCY_KEY_REQUIRED",
            "mutating routes require an Idempotency-Key header",
            rid,
        )
    } else {
        code_error("INVALID_PARAMETER", "Idempotency-Key is invalid", rid)
    }
}

fn invalid_parameter(message: &str, rid: &str) -> Response {
    api_error(
        StatusCode::BAD_REQUEST,
        "INVALID_PARAMETER",
        message,
        rid,
        None,
    )
}

fn integrity_error(rid: &str) -> Response {
    code_error(
        "OWNER_EQUITY_INTEGRITY_FAILED",
        "owner equity daily result failed verification",
        rid,
    )
}

fn repo_error(error: OwnerEquityDailyRepoError, rid: &str) -> Response {
    match error {
        OwnerEquityDailyRepoError::InvalidRequest => code_error(
            "INVALID_PARAMETER",
            "owner equity daily request is invalid",
            rid,
        ),
        OwnerEquityDailyRepoError::NotFound => {
            code_error("RESOURCE_NOT_FOUND", "resource not found", rid)
        }
        OwnerEquityDailyRepoError::IdempotencyMismatch => code_error(
            "IDEMPOTENCY_KEY_MISMATCH",
            "the same Idempotency-Key was already used with a different request",
            rid,
        ),
        OwnerEquityDailyRepoError::EntitlementRequired => code_error(
            "DATA_ENTITLEMENT_REQUIRED",
            "an ACTIVE KRX entitlement covering use recommendation is required",
            rid,
        ),
        OwnerEquityDailyRepoError::Integrity => integrity_error(rid),
        OwnerEquityDailyRepoError::Database(error) => {
            crate::observability::log::LogEvent::critical("db.error")
                .correlation(rid)
                .message(format!("database: {error}"))
                .error_code("INTERNAL")
                .emit();
            code_error("INTERNAL", "internal error", rid)
        }
    }
}

fn canonical_instrument(value: &str) -> bool {
    value.len() == 10
        && value.ends_with(".KRX")
        && value.as_bytes()[..6]
            .iter()
            .all(|byte| byte.is_ascii_digit())
}

fn no_store(mut response: Response) -> Response {
    response
        .headers_mut()
        .insert("Cache-Control", HeaderValue::from_static("no-store"));
    response
}

//! Owner-authorized, read-only handoff of one current Daily ETF target.

use crate::http::error::{api_error, code_error, request_id};
use crate::http::session::{Session, require_csrf};
use crate::http::state::{ApiState, OwnerBetaAccessMode};
use crate::http::{JsonBody, tenancy_response};
use axum::http::{HeaderMap, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::{Json, extract::State};
use chrono::{DateTime, Duration, NaiveDate, Utc};
use hmac::{Hmac, Mac};
use reqwest::redirect::Policy;
use serde::{Deserialize, Serialize};
use sha2::Sha256;
use std::fmt;
use std::sync::Arc;
use uuid::Uuid;

const RECIPIENT_PATH: &str = "/api/v1/integrations/lagrange/recommendation-handoff";
const AUDIENCE: &str = "vts-recommendation-v1";
const TARGET_INSTRUMENT: &str = "069500.KRX";
const TARGET_BROKER_CODE: &str = "069500";
const HANDOFF_TTL: Duration = Duration::seconds(120);

type HmacSha256 = Hmac<Sha256>;

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum VtsHandoffPurpose {
    Preview,
    FinalIntent {
        order_intent_id: Uuid,
        order_intent_version: u64,
    },
}

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct CreateVtsHandoffBody {
    pub strategy_config_id: Uuid,
    pub published_run_id: Uuid,
    pub recommendation_as_of: NaiveDate,
    pub published_at: DateTime<Utc>,
    pub target_instrument_id: String,
    pub purpose: VtsHandoffPurpose,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct VtsHandoffPublication {
    pub strategy_config_id: Uuid,
    pub published_run_id: Uuid,
    pub strategy_id: String,
    pub strategy_version: String,
    pub recommendation_as_of: NaiveDate,
    pub published_at: DateTime<Utc>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct VtsHandoffTarget {
    pub instrument_id: String,
    pub broker_code: String,
    pub target_weight: String,
}

/// Only the approved Daily publication reference and one ETF target cross the boundary.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct VtsRecommendationHandoff {
    pub schema: String,
    pub request_id: Uuid,
    pub audience: String,
    pub owner_binding: String,
    pub purpose: VtsHandoffPurpose,
    pub issued_at: DateTime<Utc>,
    pub expires_at: DateTime<Utc>,
    pub publication: VtsHandoffPublication,
    pub target: VtsHandoffTarget,
    pub order_authority: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct VtsHandoffAccepted {
    pub request_id: Uuid,
    pub expires_at: DateTime<Utc>,
    pub status: &'static str,
}

#[derive(Clone)]
pub struct SignedVtsHandoff {
    body: Vec<u8>,
    signature: String,
    pub request_id: Uuid,
    pub expires_at: DateTime<Utc>,
}

impl fmt::Debug for SignedVtsHandoff {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("SignedVtsHandoff")
            .field("request_id", &self.request_id)
            .field("expires_at", &self.expires_at)
            .field("body", &"[redacted]")
            .field("signature", &"[redacted]")
            .finish()
    }
}

impl SignedVtsHandoff {
    pub fn sign(
        handoff: &VtsRecommendationHandoff,
        key: &[u8; 32],
    ) -> Result<Self, VtsHandoffDeliveryError> {
        let body = serde_json::to_vec(handoff).map_err(|_| VtsHandoffDeliveryError::Unavailable)?;
        let mut mac =
            HmacSha256::new_from_slice(key).map_err(|_| VtsHandoffDeliveryError::Unavailable)?;
        mac.update(b"POST\n");
        mac.update(RECIPIENT_PATH.as_bytes());
        mac.update(b"\n");
        mac.update(&body);
        let signature = hex::encode(mac.finalize().into_bytes());
        Ok(Self {
            body,
            signature,
            request_id: handoff.request_id,
            expires_at: handoff.expires_at,
        })
    }

    /// Verify exactly the bytes and fixed route that the HTTP transport sends.
    pub fn verify(
        body: &[u8],
        signature: &str,
        key: &[u8; 32],
    ) -> Result<VtsRecommendationHandoff, VtsHandoffDeliveryError> {
        let signature = hex::decode(signature).map_err(|_| VtsHandoffDeliveryError::Rejected)?;
        let mut mac =
            HmacSha256::new_from_slice(key).map_err(|_| VtsHandoffDeliveryError::Unavailable)?;
        mac.update(b"POST\n");
        mac.update(RECIPIENT_PATH.as_bytes());
        mac.update(b"\n");
        mac.update(body);
        mac.verify_slice(&signature)
            .map_err(|_| VtsHandoffDeliveryError::Rejected)?;
        serde_json::from_slice(body).map_err(|_| VtsHandoffDeliveryError::Rejected)
    }

    pub fn body(&self) -> &[u8] {
        &self.body
    }

    pub fn signature(&self) -> &str {
        &self.signature
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum VtsHandoffDeliveryError {
    Unavailable,
    Rejected,
}

#[async_trait::async_trait]
pub trait VtsHandoffTransport: fmt::Debug + Send + Sync {
    async fn send(&self, signed: SignedVtsHandoff) -> Result<(), VtsHandoffDeliveryError>;
}

#[derive(Clone)]
pub struct VtsHandoffRuntime {
    key: [u8; 32],
    transport: Arc<dyn VtsHandoffTransport>,
}

impl fmt::Debug for VtsHandoffRuntime {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("VtsHandoffRuntime")
            .field("key", &"[redacted]")
            .field("transport", &self.transport)
            .finish()
    }
}

impl VtsHandoffRuntime {
    pub fn https(origin: &str, key: [u8; 32]) -> Result<Self, VtsHandoffConfigError> {
        let url = reqwest::Url::parse(origin).map_err(|_| VtsHandoffConfigError)?;
        let authority = url
            .host_str()
            .filter(|host| !host.is_empty())
            .ok_or(VtsHandoffConfigError)?;
        let authority = match url.port() {
            Some(port) => format!("{authority}:{port}"),
            None => authority.to_owned(),
        };
        if origin.len() > 256
            || url.scheme() != "https"
            || !url.username().is_empty()
            || url.password().is_some()
            || url.path() != "/"
            || url.query().is_some()
            || url.fragment().is_some()
            || origin != format!("https://{authority}")
        {
            return Err(VtsHandoffConfigError);
        }
        let endpoint = format!("{origin}{RECIPIENT_PATH}");
        let client = reqwest::Client::builder()
            .retry(reqwest::retry::never())
            .redirect(Policy::none())
            .no_proxy()
            .connect_timeout(std::time::Duration::from_secs(3))
            .timeout(std::time::Duration::from_secs(5))
            .build()
            .map_err(|_| VtsHandoffConfigError)?;
        Ok(Self {
            key,
            transport: Arc::new(HttpsVtsHandoffTransport { endpoint, client }),
        })
    }

    pub fn with_transport(key: [u8; 32], transport: Arc<dyn VtsHandoffTransport>) -> Self {
        Self { key, transport }
    }

    fn owner_binding(&self, user_id: &str) -> String {
        let mut mac = HmacSha256::new_from_slice(&self.key).expect("fixed-size HMAC key");
        mac.update(b"lagrange-vts-owner-binding-v1\n");
        mac.update(user_id.as_bytes());
        hex::encode(mac.finalize().into_bytes())
    }

    pub async fn deliver(
        &self,
        handoff: &VtsRecommendationHandoff,
    ) -> Result<(), VtsHandoffDeliveryError> {
        let signed = SignedVtsHandoff::sign(handoff, &self.key)?;
        self.transport.send(signed).await
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct VtsHandoffConfigError;

#[derive(Debug)]
struct HttpsVtsHandoffTransport {
    endpoint: String,
    client: reqwest::Client,
}

#[async_trait::async_trait]
impl VtsHandoffTransport for HttpsVtsHandoffTransport {
    async fn send(&self, signed: SignedVtsHandoff) -> Result<(), VtsHandoffDeliveryError> {
        let response = self
            .client
            .post(&self.endpoint)
            .header("content-type", "application/json")
            .header("x-lagrange-handoff-signature", signed.signature())
            .header("idempotency-key", signed.request_id.to_string())
            .body(signed.body)
            .send()
            .await
            .map_err(|_| VtsHandoffDeliveryError::Unavailable)?;
        if response.status() == StatusCode::ACCEPTED {
            Ok(())
        } else {
            Err(VtsHandoffDeliveryError::Rejected)
        }
    }
}

pub async fn create(
    State(state): State<ApiState>,
    session: Session,
    headers: HeaderMap,
    JsonBody(body): JsonBody<CreateVtsHandoffBody>,
) -> Response {
    let rid = request_id(&headers);
    if state.cfg.owner_beta_access != OwnerBetaAccessMode::OwnerOnly || !session.actor().is_owner()
    {
        return code_error("FORBIDDEN", "forbidden", &rid);
    }
    if let Err(denial) = auth::stepup::require_owner_step_up(
        &session.0,
        Utc::now().timestamp(),
        state.cfg.step_up_max_auth_age_secs,
    ) {
        let code = denial.code();
        return api_error(
            StatusCode::FORBIDDEN,
            code,
            "this action requires a fresh multi-factor authentication",
            &rid,
            None,
        );
    }
    if let Err(response) = require_csrf(&headers, &session.0) {
        return response;
    }
    let idempotency_key = match handoff_request_id(&headers) {
        Some(value) => value,
        None => {
            return api_error(
                StatusCode::BAD_REQUEST,
                "INVALID_PARAMETER",
                "Idempotency-Key must be a non-nil uuid",
                &rid,
                None,
            );
        }
    };
    if body.strategy_config_id.is_nil()
        || body.published_run_id.is_nil()
        || body.target_instrument_id != TARGET_INSTRUMENT
        || matches!(
            &body.purpose,
            VtsHandoffPurpose::FinalIntent {
                order_intent_id,
                order_intent_version,
            } if order_intent_id.is_nil() || *order_intent_version == 0
        )
    {
        return api_error(
            StatusCode::BAD_REQUEST,
            "INVALID_PARAMETER",
            "handoff identifiers and final intent version must be valid",
            &rid,
            None,
        );
    }
    let Some(delivery) = state.cfg.owner_beta_vts_handoff.clone() else {
        return code_error(
            "OWNER_BETA_VTS_HANDOFF_UNAVAILABLE",
            "VTS handoff is not configured",
            &rid,
        );
    };
    let body_hash = crate::http::idempotency::body_hash(&serde_json::json!({
        "strategy_config_id": body.strategy_config_id,
        "published_run_id": body.published_run_id,
        "recommendation_as_of": body.recommendation_as_of,
        "published_at": body.published_at,
        "target_instrument_id": body.target_instrument_id,
        "purpose": body.purpose,
    }));
    if state.cfg.owner_beta_daily
        != job_queue::owner_beta::runner::daily_runtime::DailyProcessMode::OwnerOnly
    {
        return code_error(
            "OWNER_BETA_VTS_HANDOFF_UNAVAILABLE",
            "Owner Daily is unavailable",
            &rid,
        );
    }
    for date in [
        crate::http::entitlement::today_iso(),
        body.recommendation_as_of.format("%Y-%m-%d").to_string(),
    ] {
        if let Err(response) = crate::http::entitlement::require_use(
            &state,
            &session,
            &headers,
            auth::entitlement::KrUse::Recommendation,
            &date,
        )
        .await
        {
            return response;
        }
    }
    let actor = session.actor();
    if let Err(response) = ensure_current_daily_publication(&state, &actor, &body, &rid).await {
        return response;
    }
    let mut idempotency_headers = headers.clone();
    idempotency_headers.insert(
        crate::http::idempotency::HEADER,
        idempotency_key
            .to_string()
            .parse()
            .expect("UUID header value"),
    );
    let response = crate::http::idempotent(
        &state,
        &session,
        &idempotency_headers,
        &body_hash,
        dispatch(
            state.clone(),
            session.clone(),
            headers.clone(),
            body.clone(),
            delivery,
            idempotency_key,
        ),
    )
    .await;
    if response.headers().contains_key("X-Idempotent-Replay")
        && let Err(stale) = ensure_current_daily_publication(&state, &actor, &body, &rid).await
    {
        return stale;
    }
    response
}

async fn ensure_current_daily_publication(
    state: &ApiState,
    actor: &auth::entitlement::Actor,
    body: &CreateVtsHandoffBody,
    rid: &str,
) -> Result<(), Response> {
    let daily = state
        .owner_beta_recommendations()
        .read_daily_state(actor, body.strategy_config_id, state.cfg.owner_beta_daily)
        .await
        .map_err(|error| tenancy_response(error, rid, "RESOURCE_NOT_FOUND"))?;
    if !requested_publication_is_current(
        daily.state,
        daily.published_run_id,
        daily.recommendation_as_of,
        daily.published_at,
        body,
    ) {
        return Err(code_error(
            "OWNER_BETA_DAILY_NOT_CURRENT",
            "the requested Daily publication is no longer current",
            rid,
        ));
    }
    Ok(())
}

fn requested_publication_is_current(
    state: crate::repos::owner_beta::daily::DailyStateCode,
    published_run_id: Option<Uuid>,
    recommendation_as_of: Option<NaiveDate>,
    published_at: Option<DateTime<Utc>>,
    body: &CreateVtsHandoffBody,
) -> bool {
    state == crate::repos::owner_beta::daily::DailyStateCode::Current
        && published_run_id == Some(body.published_run_id)
        && recommendation_as_of == Some(body.recommendation_as_of)
        && published_at == Some(body.published_at)
}

async fn dispatch(
    state: ApiState,
    session: Session,
    headers: HeaderMap,
    body: CreateVtsHandoffBody,
    delivery: Arc<VtsHandoffRuntime>,
    handoff_id: Uuid,
) -> Response {
    let rid = request_id(&headers);
    let actor = session.actor();
    if let Err(response) = ensure_current_daily_publication(&state, &actor, &body, &rid).await {
        return response;
    }
    let header = match state
        .owner_beta_recommendations()
        .get_price_only_run_header(&actor, body.published_run_id)
        .await
    {
        Ok(header) => header,
        Err(error) => return tenancy_response(error, &rid, "RESOURCE_NOT_FOUND"),
    };
    if header.strategy_config_id != body.strategy_config_id
        || header.status != "SUCCEEDED"
        || header.trigger_kind != "DAILY"
        || header.input_kind != "owner_beta_daily_etf11_price_only_v1"
        || header.as_of != body.recommendation_as_of
        || header.finished_at != Some(body.published_at)
    {
        return code_error(
            "OWNER_BETA_DAILY_NOT_CURRENT",
            "the requested Daily publication does not match its run",
            &rid,
        );
    }
    let (run, items) = match state
        .owner_beta_recommendations()
        .get_price_only_run(&actor, body.published_run_id)
        .await
    {
        Ok(value) => value,
        Err(error) => return tenancy_response(error, &rid, "RESOURCE_NOT_FOUND"),
    };
    let Some(target) = selected_target(&items, &body.target_instrument_id) else {
        return code_error(
            "OWNER_BETA_VTS_TARGET_EXCLUDED",
            "the selected ETF target is excluded or incomplete",
            &rid,
        );
    };
    if run.id != body.published_run_id
        || run.strategy_config_id != body.strategy_config_id
        || run.status != "SUCCEEDED"
        || run.trigger_kind != "DAILY"
        || run.as_of != body.recommendation_as_of
        || run.finished_at != Some(body.published_at)
    {
        return code_error(
            "OWNER_BETA_DAILY_NOT_CURRENT",
            "the Daily run changed during handoff validation",
            &rid,
        );
    }
    let issued_at = Utc::now();
    let handoff = VtsRecommendationHandoff {
        schema: "lagrange-vts-recommendation-handoff-v1".to_owned(),
        request_id: handoff_id,
        audience: AUDIENCE.to_owned(),
        owner_binding: delivery.owner_binding(&actor.user_id.0),
        purpose: body.purpose,
        issued_at,
        expires_at: issued_at + HANDOFF_TTL,
        publication: VtsHandoffPublication {
            strategy_config_id: run.strategy_config_id,
            published_run_id: run.id,
            strategy_id: run.strategy_id,
            strategy_version: run.strategy_version,
            recommendation_as_of: run.as_of,
            published_at: body.published_at,
        },
        target: VtsHandoffTarget {
            instrument_id: TARGET_INSTRUMENT.to_owned(),
            broker_code: TARGET_BROKER_CODE.to_owned(),
            target_weight: target
                .target_weight
                .clone()
                .expect("checked non-null above"),
        },
        order_authority: false,
    };
    if let Err(error) = delivery.deliver(&handoff).await {
        return match error {
            VtsHandoffDeliveryError::Unavailable => code_error(
                "OWNER_BETA_VTS_HANDOFF_UNAVAILABLE",
                "VTS handoff delivery failed",
                &rid,
            ),
            VtsHandoffDeliveryError::Rejected => code_error(
                "OWNER_BETA_VTS_HANDOFF_REJECTED",
                "VTS rejected the one-time handoff request",
                &rid,
            ),
        };
    }
    crate::http::audit(
        &state,
        &session,
        &headers,
        "owner_beta.vts_handoff.dispatch",
        "owner_beta_recommendation_run",
        &run.id.to_string(),
        None,
        Some(serde_json::json!({
            "request_id": handoff_id,
            "strategy_config_id": run.strategy_config_id,
            "published_run_id": run.id,
            "recommendation_as_of": run.as_of,
            "published_at": body.published_at,
            "purpose": match &handoff.purpose {
                VtsHandoffPurpose::Preview => serde_json::json!({"kind": "preview"}),
                VtsHandoffPurpose::FinalIntent { order_intent_id, order_intent_version } => serde_json::json!({
                    "kind": "final_intent",
                    "order_intent_id": order_intent_id,
                    "order_intent_version": order_intent_version,
                }),
            },
            "target": TARGET_INSTRUMENT,
        })),
        None,
    )
    .await;
    let mut response = (
        StatusCode::ACCEPTED,
        Json(VtsHandoffAccepted {
            request_id: handoff_id,
            expires_at: handoff.expires_at,
            status: "accepted",
        }),
    )
        .into_response();
    response.headers_mut().insert(
        axum::http::header::CACHE_CONTROL,
        axum::http::HeaderValue::from_static("no-store"),
    );
    response
}

fn handoff_request_id(headers: &HeaderMap) -> Option<Uuid> {
    let values = headers.get_all(crate::http::idempotency::HEADER);
    let mut iter = values.iter();
    let raw = iter
        .next()
        .and_then(|value| value.to_str().ok())
        .filter(|value| {
            !value.is_empty()
                && value.len() <= crate::http::idempotency::MAX_KEY_BYTES
                && value.bytes().all(|byte| byte.is_ascii_graphic())
        })?;
    if iter.next().is_some() {
        return None;
    }
    Uuid::parse_str(raw).ok().filter(|id| !id.is_nil())
}

fn selected_target<'a>(
    items: &'a [crate::repos::owner_beta::OwnerBetaPriceOnlyReadItemRow],
    instrument_id: &str,
) -> Option<&'a crate::repos::owner_beta::OwnerBetaPriceOnlyReadItemRow> {
    let mut selected = items
        .iter()
        .filter(|item| item.instrument_id == instrument_id);
    let item = selected.next()?;
    if selected.next().is_some() || item.excluded || item.target_weight.is_none() {
        return None;
    }
    Some(item)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashSet;

    #[derive(Debug)]
    struct IsolatedVtsRecipient {
        key: [u8; 32],
        owner_binding: String,
        consumed: HashSet<Uuid>,
    }

    impl IsolatedVtsRecipient {
        fn consume(
            &mut self,
            signed: SignedVtsHandoff,
            now: DateTime<Utc>,
        ) -> Result<VtsRecommendationHandoff, VtsHandoffDeliveryError> {
            let handoff = SignedVtsHandoff::verify(signed.body(), signed.signature(), &self.key)?;
            if handoff.audience != AUDIENCE
                || handoff.schema != "lagrange-vts-recommendation-handoff-v1"
                || handoff.owner_binding != self.owner_binding
                || handoff.request_id.is_nil()
                || handoff.issued_at > now
                || handoff.expires_at <= now
                || handoff.expires_at <= handoff.issued_at
                || handoff.expires_at - handoff.issued_at > HANDOFF_TTL
                || handoff.order_authority
                || handoff.target.instrument_id != TARGET_INSTRUMENT
                || handoff.target.broker_code != TARGET_BROKER_CODE
                || matches!(
                    &handoff.purpose,
                    VtsHandoffPurpose::FinalIntent {
                        order_intent_id,
                        order_intent_version,
                    } if order_intent_id.is_nil() || *order_intent_version == 0
                )
                || !self.consumed.insert(handoff.request_id)
            {
                return Err(VtsHandoffDeliveryError::Rejected);
            }
            Ok(handoff)
        }
    }

    fn payload(request_id: Uuid) -> VtsRecommendationHandoff {
        VtsRecommendationHandoff {
            schema: "lagrange-vts-recommendation-handoff-v1".to_owned(),
            request_id,
            audience: AUDIENCE.to_owned(),
            owner_binding: "d7d1f00f".repeat(8),
            purpose: VtsHandoffPurpose::FinalIntent {
                order_intent_id: Uuid::from_u128(10),
                order_intent_version: 3,
            },
            issued_at: DateTime::parse_from_rfc3339("2026-12-04T10:00:00Z")
                .unwrap()
                .with_timezone(&Utc),
            expires_at: DateTime::parse_from_rfc3339("2026-12-04T10:02:00Z")
                .unwrap()
                .with_timezone(&Utc),
            publication: VtsHandoffPublication {
                strategy_config_id: Uuid::from_u128(20),
                published_run_id: Uuid::from_u128(30),
                strategy_id: "buy_and_hold".to_owned(),
                strategy_version: "1.0.0".to_owned(),
                recommendation_as_of: NaiveDate::from_ymd_opt(2026, 12, 3).unwrap(),
                published_at: DateTime::parse_from_rfc3339("2026-12-04T09:30:00Z")
                    .unwrap()
                    .with_timezone(&Utc),
            },
            target: VtsHandoffTarget {
                instrument_id: TARGET_INSTRUMENT.to_owned(),
                broker_code: TARGET_BROKER_CODE.to_owned(),
                target_weight: "0.500000".to_owned(),
            },
            order_authority: false,
        }
    }

    fn read_item(
        instrument_id: &str,
        excluded: bool,
        target_weight: Option<&str>,
    ) -> crate::repos::owner_beta::OwnerBetaPriceOnlyReadItemRow {
        crate::repos::owner_beta::OwnerBetaPriceOnlyReadItemRow {
            recommendation_run_id: Uuid::from_u128(30),
            instrument_id: instrument_id.to_owned(),
            instrument_name: None,
            instrument_asset_class: Some("ETF".to_owned()),
            rank: Some(1),
            target_weight: target_weight.map(str::to_owned),
            reason_codes: serde_json::json!([]),
            factors_json: serde_json::json!({}),
            excluded,
            exclusion_reason: excluded.then(|| "not selected".to_owned()),
        }
    }

    #[test]
    fn isolated_recipient_accepts_one_signed_target_and_rejects_replay() {
        let key = [0x5a; 32];
        let handoff = payload(Uuid::from_u128(40));
        let signed = SignedVtsHandoff::sign(&handoff, &key).unwrap();
        let mut recipient = IsolatedVtsRecipient {
            key,
            owner_binding: handoff.owner_binding.clone(),
            consumed: HashSet::new(),
        };
        let now = DateTime::parse_from_rfc3339("2026-12-04T10:01:00Z")
            .unwrap()
            .with_timezone(&Utc);
        let accepted = recipient.consume(signed.clone(), now).unwrap();
        assert_eq!(accepted.request_id, Uuid::from_u128(40));
        assert_eq!(accepted.owner_binding, recipient.owner_binding);
        assert_eq!(
            accepted.purpose,
            VtsHandoffPurpose::FinalIntent {
                order_intent_id: Uuid::from_u128(10),
                order_intent_version: 3,
            }
        );
        assert_eq!(accepted.publication.strategy_config_id, Uuid::from_u128(20));
        assert_eq!(accepted.target.instrument_id, "069500.KRX");
        assert_eq!(accepted.target.broker_code, "069500");
        assert_eq!(accepted.target.target_weight, "0.500000");
        assert_eq!(accepted.publication.published_run_id, Uuid::from_u128(30));
        assert_eq!(
            accepted.publication.recommendation_as_of,
            NaiveDate::from_ymd_opt(2026, 12, 3).unwrap()
        );
        assert_eq!(
            accepted.publication.published_at,
            DateTime::parse_from_rfc3339("2026-12-04T09:30:00Z")
                .unwrap()
                .with_timezone(&Utc)
        );
        assert_eq!(accepted.expires_at - accepted.issued_at, HANDOFF_TTL);
        assert!(!accepted.order_authority);
        assert!(recipient.consume(signed, now).is_err());
    }

    #[test]
    fn isolated_recipient_rejects_wrong_owner_audience_target_authority_and_expiry() {
        let key = [0x5a; 32];
        let owner_binding = payload(Uuid::from_u128(39)).owner_binding;
        let now = DateTime::parse_from_rfc3339("2026-12-04T10:01:00Z")
            .unwrap()
            .with_timezone(&Utc);

        let mut cases = Vec::new();
        let mut wrong_owner = payload(Uuid::from_u128(50));
        wrong_owner.owner_binding = "wrong-owner-binding".to_owned();
        cases.push(wrong_owner);
        let mut wrong_audience = payload(Uuid::from_u128(51));
        wrong_audience.audience = "other-recipient".to_owned();
        cases.push(wrong_audience);
        let mut wrong_target = payload(Uuid::from_u128(52));
        wrong_target.target.instrument_id = "005930.KRX".to_owned();
        cases.push(wrong_target);
        let mut order_authority = payload(Uuid::from_u128(53));
        order_authority.order_authority = true;
        cases.push(order_authority);
        let mut expired = payload(Uuid::from_u128(54));
        expired.expires_at = now;
        cases.push(expired);
        let mut too_long = payload(Uuid::from_u128(55));
        too_long.expires_at = too_long.issued_at + HANDOFF_TTL + Duration::seconds(1);
        cases.push(too_long);
        let mut invalid_intent = payload(Uuid::from_u128(56));
        invalid_intent.purpose = VtsHandoffPurpose::FinalIntent {
            order_intent_id: Uuid::nil(),
            order_intent_version: 0,
        };
        cases.push(invalid_intent);
        let mut future_issue = payload(Uuid::from_u128(57));
        future_issue.issued_at = now + Duration::seconds(1);
        future_issue.expires_at = future_issue.issued_at + HANDOFF_TTL;
        cases.push(future_issue);
        let mut wrong_schema = payload(Uuid::from_u128(58));
        wrong_schema.schema = "other-schema".to_owned();
        cases.push(wrong_schema);

        for handoff in cases {
            let signed = SignedVtsHandoff::sign(&handoff, &key).unwrap();
            let mut recipient = IsolatedVtsRecipient {
                key,
                owner_binding: owner_binding.clone(),
                consumed: HashSet::new(),
            };
            assert!(recipient.consume(signed, now).is_err());
        }
    }

    #[test]
    fn signed_body_excludes_session_tokens_and_unrelated_market_rows() {
        let signed = SignedVtsHandoff::sign(&payload(Uuid::from_u128(41)), &[0x5a; 32]).unwrap();
        let text = std::str::from_utf8(signed.body()).unwrap();
        for forbidden in [
            "cookie",
            "session",
            "access_token",
            "items",
            "factors",
            "cash_weight",
            "prices",
        ] {
            assert!(!text.contains(forbidden));
        }
        let value: serde_json::Value = serde_json::from_slice(signed.body()).unwrap();
        assert_eq!(value["audience"], AUDIENCE);
        assert_eq!(value["target"]["instrument_id"], TARGET_INSTRUMENT);
        assert_eq!(value["order_authority"], false);
        assert_eq!(value.as_object().unwrap().len(), 10);
    }

    #[test]
    fn signature_binds_fixed_method_path_and_exact_body_bytes() {
        let signed = SignedVtsHandoff::sign(&payload(Uuid::from_u128(42)), &[0x5a; 32]).unwrap();
        assert!(SignedVtsHandoff::verify(signed.body(), signed.signature(), &[0x5a; 32]).is_ok());
        assert!(SignedVtsHandoff::verify(signed.body(), signed.signature(), &[0x6b; 32]).is_err());
        let mut changed = signed.body().to_vec();
        changed.push(b' ');
        assert!(SignedVtsHandoff::verify(&changed, signed.signature(), &[0x5a; 32]).is_err());
    }

    #[test]
    fn final_intent_requires_a_non_nil_id_and_positive_version_at_boundary() {
        let invalid = r#"{"strategy_config_id":"00000000-0000-4000-8000-000000000020","published_run_id":"00000000-0000-4000-8000-000000000030","recommendation_as_of":"2026-12-03","published_at":"2026-12-04T09:30:00Z","target_instrument_id":"069500.KRX","purpose":{"kind":"final_intent","order_intent_id":"00000000-0000-0000-0000-000000000000","order_intent_version":0}}"#;
        let body: CreateVtsHandoffBody = serde_json::from_str(invalid).unwrap();
        assert!(
            matches!(body.purpose, VtsHandoffPurpose::FinalIntent { order_intent_id, order_intent_version } if order_intent_id.is_nil() || order_intent_version == 0)
        );
    }

    #[test]
    fn successful_handoff_replay_is_rejected_after_a_new_daily_publication() {
        let body = request_body();
        assert!(requested_publication_is_current(
            crate::repos::owner_beta::daily::DailyStateCode::Current,
            Some(body.published_run_id),
            Some(body.recommendation_as_of),
            Some(body.published_at),
            &body,
        ));
        assert!(!requested_publication_is_current(
            crate::repos::owner_beta::daily::DailyStateCode::Current,
            Some(Uuid::from_u128(31)),
            Some(body.recommendation_as_of),
            Some(body.published_at),
            &body,
        ));
        assert!(!requested_publication_is_current(
            crate::repos::owner_beta::daily::DailyStateCode::Stale,
            Some(body.published_run_id),
            Some(body.recommendation_as_of),
            Some(body.published_at),
            &body,
        ));
        assert!(!requested_publication_is_current(
            crate::repos::owner_beta::daily::DailyStateCode::Current,
            Some(body.published_run_id),
            Some(body.recommendation_as_of),
            Some(body.published_at + chrono::Duration::seconds(1)),
            &body,
        ));
    }

    #[test]
    fn selected_target_rejects_missing_excluded_null_and_duplicate_rows() {
        let accepted = vec![read_item(TARGET_INSTRUMENT, false, Some("0.250000"))];
        assert_eq!(
            selected_target(&accepted, TARGET_INSTRUMENT)
                .unwrap()
                .target_weight
                .as_deref(),
            Some("0.250000")
        );
        for excluded in [
            vec![],
            vec![read_item(TARGET_INSTRUMENT, true, None)],
            vec![read_item(TARGET_INSTRUMENT, false, None)],
            vec![
                read_item(TARGET_INSTRUMENT, false, Some("0.250000")),
                read_item(TARGET_INSTRUMENT, false, Some("0.250000")),
            ],
        ] {
            assert!(selected_target(&excluded, TARGET_INSTRUMENT).is_none());
        }
    }

    #[test]
    fn owner_binding_is_keyed_and_differs_between_owner_sessions() {
        let runtime = VtsHandoffRuntime::with_transport([0x5a; 32], Arc::new(RejectingTransport));
        let first = runtime.owner_binding("synthetic-owner-1");
        assert_eq!(first, runtime.owner_binding("synthetic-owner-1"));
        assert_ne!(first, runtime.owner_binding("synthetic-owner-2"));
        assert_ne!(first, "synthetic-owner-1");
    }

    fn session(role: auth::entitlement::Role, auth_time_secs: i64) -> Session {
        Session(auth::sessions::SessionInfo {
            user_id: auth::entitlement::UserId::new("synthetic-owner"),
            role,
            auth_time_secs,
            amr: vec!["mfa".to_owned()],
            expires_at_secs: Utc::now().timestamp() + 1800,
            csrf_token_hash: String::new(),
        })
    }

    fn request_body() -> CreateVtsHandoffBody {
        CreateVtsHandoffBody {
            strategy_config_id: Uuid::from_u128(20),
            published_run_id: Uuid::from_u128(30),
            recommendation_as_of: NaiveDate::from_ymd_opt(2026, 12, 3).unwrap(),
            published_at: DateTime::parse_from_rfc3339("2026-12-04T09:30:00Z")
                .unwrap()
                .with_timezone(&Utc),
            target_instrument_id: TARGET_INSTRUMENT.to_owned(),
            purpose: VtsHandoffPurpose::Preview,
        }
    }

    async fn error_code(response: Response) -> String {
        let bytes = axum::body::to_bytes(response.into_body(), 4096)
            .await
            .unwrap();
        serde_json::from_slice::<serde_json::Value>(&bytes).unwrap()["error"]["code"]
            .as_str()
            .unwrap()
            .to_owned()
    }

    #[tokio::test]
    async fn owner_and_fresh_mfa_are_required_before_any_database_or_delivery_work() {
        let state = ApiState::test_without_database(OwnerBetaAccessMode::OwnerOnly);
        let member = create(
            State(state.clone()),
            session(auth::entitlement::Role::Member, Utc::now().timestamp()),
            HeaderMap::new(),
            JsonBody(request_body()),
        )
        .await;
        assert_eq!(error_code(member).await, "FORBIDDEN");

        let stale_owner = create(
            State(state),
            session(
                auth::entitlement::Role::Owner,
                Utc::now().timestamp() - 3600,
            ),
            HeaderMap::new(),
            JsonBody(request_body()),
        )
        .await;
        assert_eq!(error_code(stale_owner).await, "STEP_UP_AUTH_TIME_STALE");
    }

    #[tokio::test]
    async fn owner_handoff_requires_csrf_before_database_or_delivery_work() {
        let state = ApiState::test_without_database(OwnerBetaAccessMode::OwnerOnly);
        let response = create(
            State(state),
            session(auth::entitlement::Role::Owner, Utc::now().timestamp()),
            HeaderMap::new(),
            JsonBody(request_body()),
        )
        .await;
        assert_eq!(error_code(response).await, "CSRF_DENIED");
    }

    #[derive(Debug)]
    struct RejectingTransport;

    #[async_trait::async_trait]
    impl VtsHandoffTransport for RejectingTransport {
        async fn send(&self, _signed: SignedVtsHandoff) -> Result<(), VtsHandoffDeliveryError> {
            Err(VtsHandoffDeliveryError::Unavailable)
        }
    }
}

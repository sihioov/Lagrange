//! Explicit, Owner-only read of the private VTS paper-balance snapshot.
//!
//! The API has no cache or persistence for this response. The only outbound
//! destination is a fixed IPv4 loopback endpoint selected by a numeric port.

use crate::http::error::{api_error, code_error, request_id};
use crate::http::session::{Session, require_csrf};
use crate::http::state::{ApiState, OwnerBetaAccessMode};
use axum::Json;
use axum::extract::State;
use axum::http::{HeaderMap, StatusCode, header};
use axum::response::{IntoResponse, Response};
use chrono::{DateTime, FixedOffset};
use reqwest::redirect::Policy;
use serde::{Deserialize, Serialize};
use std::collections::HashSet;
use std::fmt;
use std::sync::Arc;
use std::time::Duration;
use uuid::Uuid;

const SERVICE_PATH: &str = "/internal/v1/paper-balance/read";
// 200 holdings × 80 Unicode code points × up to 12 escaped bytes per
// non-BMP code point is 192,000 bytes, leaving bounded room for JSON fields.
const MAX_RESPONSE_BYTES: usize = 256 * 1024;
const SERVICE_READ_TIMEOUT: Duration = Duration::from_secs(58);

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "kebab-case")]
pub enum BalanceSource {
    Fixture,
    KisVts,
}

#[derive(Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
#[serde(rename_all = "camelCase")]
pub struct Holding {
    pub code: String,
    pub name: String,
    pub quantity: String,
    pub orderable_quantity: String,
}

#[derive(Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
#[serde(rename_all = "camelCase")]
pub struct BalanceSnapshot {
    pub observed_at: DateTime<FixedOffset>,
    pub deposit_krw: String,
    pub holdings: Vec<Holding>,
}

/// Use a field-level deserializer so a missing Option field is rejected while
/// an explicit JSON null still means that no successful snapshot exists.
fn deserialize_present_nullable<'de, D, T>(deserializer: D) -> Result<Option<T>, D::Error>
where
    D: serde::Deserializer<'de>,
    T: Deserialize<'de>,
{
    Option::<T>::deserialize(deserializer)
}

#[derive(Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
#[serde(rename_all = "camelCase")]
pub struct PaperBalanceResponse {
    pub state: String,
    pub source: BalanceSource,
    #[serde(deserialize_with = "deserialize_present_nullable")]
    pub last_success: Option<BalanceSnapshot>,
}

impl PaperBalanceResponse {
    fn validate(self) -> Result<Self, BalanceReadError> {
        match (self.state.as_str(), self.last_success.as_ref()) {
            ("current" | "stale", Some(snapshot)) => validate_snapshot(snapshot)?,
            ("unavailable", None) => {}
            _ => return Err(BalanceReadError::InvalidResponse),
        }
        Ok(self)
    }
}

fn canonical_integer(value: &str, signed: bool) -> bool {
    if value == "0" {
        return true;
    }
    let digits = value.strip_prefix('-').filter(|_| signed).unwrap_or(value);
    !digits.is_empty()
        && !digits.starts_with('0')
        && digits.bytes().all(|byte| byte.is_ascii_digit())
        && !(signed && value == "-0")
}

fn validate_snapshot(snapshot: &BalanceSnapshot) -> Result<(), BalanceReadError> {
    if !canonical_integer(&snapshot.deposit_krw, true) || snapshot.holdings.len() > 200 {
        return Err(BalanceReadError::InvalidResponse);
    }
    let mut codes = HashSet::with_capacity(snapshot.holdings.len());
    for holding in &snapshot.holdings {
        if holding.code.len() != 6
            || !holding
                .code
                .bytes()
                .all(|byte| byte.is_ascii_alphanumeric())
            || holding.name.chars().count() > 80
            || !canonical_integer(&holding.quantity, false)
            || !canonical_integer(&holding.orderable_quantity, false)
            || !codes.insert(holding.code.as_str())
        {
            return Err(BalanceReadError::InvalidResponse);
        }
    }
    Ok(())
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BalanceReadError {
    Unavailable,
    InvalidResponse,
}

#[async_trait::async_trait]
pub trait PaperBalanceTransport: fmt::Debug + Send + Sync {
    async fn read(&self) -> Result<PaperBalanceResponse, BalanceReadError>;
}

#[derive(Clone)]
pub struct VtsPaperBalanceRuntime {
    owner_user_id: Uuid,
    transport: Arc<dyn PaperBalanceTransport>,
}

impl fmt::Debug for VtsPaperBalanceRuntime {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("VtsPaperBalanceRuntime")
            .field("owner_user_id", &"[redacted]")
            .field("transport", &self.transport)
            .finish()
    }
}

impl VtsPaperBalanceRuntime {
    pub fn loopback(
        port: u16,
        token: [u8; 32],
        owner_user_id: Uuid,
    ) -> Result<Self, VtsPaperBalanceConfigError> {
        let endpoint = format!("http://127.0.0.1:{port}{SERVICE_PATH}")
            .parse::<reqwest::Url>()
            .map_err(|_| VtsPaperBalanceConfigError)?;
        if endpoint.host_str() != Some("127.0.0.1") || endpoint.port() != Some(port) {
            return Err(VtsPaperBalanceConfigError);
        }
        let client = reqwest::Client::builder()
            .redirect(Policy::none())
            .no_proxy()
            .connect_timeout(Duration::from_secs(3))
            // Allows ten serial one-Hz pages (~21 s), one 30 s Retry-After,
            // and bounded headroom inside the shared 60 s proxy deadline.
            .timeout(SERVICE_READ_TIMEOUT)
            .build()
            .map_err(|_| VtsPaperBalanceConfigError)?;
        Ok(Self {
            owner_user_id,
            transport: Arc::new(LoopbackPaperBalanceTransport {
                client,
                endpoint,
                token,
            }),
        })
    }

    #[cfg(test)]
    pub(crate) fn with_transport(
        owner_user_id: Uuid,
        transport: Arc<dyn PaperBalanceTransport>,
    ) -> Self {
        Self {
            owner_user_id,
            transport,
        }
    }

    pub fn is_bound_owner(&self, user_id: &str) -> bool {
        Uuid::parse_str(user_id).is_ok_and(|user_id| self.owner_user_id == user_id)
    }

    async fn read(&self) -> Result<PaperBalanceResponse, BalanceReadError> {
        self.transport.read().await?.validate()
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct VtsPaperBalanceConfigError;

struct LoopbackPaperBalanceTransport {
    client: reqwest::Client,
    endpoint: reqwest::Url,
    token: [u8; 32],
}

impl fmt::Debug for LoopbackPaperBalanceTransport {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("LoopbackPaperBalanceTransport")
            .field("endpoint", &self.endpoint)
            .field("token", &"[redacted]")
            .finish()
    }
}

#[async_trait::async_trait]
impl PaperBalanceTransport for LoopbackPaperBalanceTransport {
    async fn read(&self) -> Result<PaperBalanceResponse, BalanceReadError> {
        let bearer = hex::encode(self.token);
        let response = self
            .client
            .post(self.endpoint.clone())
            .header(header::AUTHORIZATION, format!("Bearer {bearer}"))
            .header(header::ACCEPT, "application/json")
            .send()
            .await
            .map_err(|_| BalanceReadError::Unavailable)?;
        if response.status() != StatusCode::OK
            || response
                .headers()
                .get(header::CONTENT_TYPE)
                .and_then(|value| value.to_str().ok())
                .is_none_or(|value| {
                    !value.split(';').next().is_some_and(|media_type| {
                        media_type.trim().eq_ignore_ascii_case("application/json")
                    })
                })
        {
            return Err(BalanceReadError::Unavailable);
        }
        if response
            .content_length()
            .is_some_and(|length| length > MAX_RESPONSE_BYTES as u64)
        {
            return Err(BalanceReadError::InvalidResponse);
        }
        let mut response = response;
        let mut bytes = Vec::new();
        while let Some(chunk) = response
            .chunk()
            .await
            .map_err(|_| BalanceReadError::Unavailable)?
        {
            if bytes.len().saturating_add(chunk.len()) > MAX_RESPONSE_BYTES {
                return Err(BalanceReadError::InvalidResponse);
            }
            bytes.extend_from_slice(&chunk);
        }
        parse_response(&bytes)
    }
}

fn parse_response(bytes: &[u8]) -> Result<PaperBalanceResponse, BalanceReadError> {
    if bytes.len() > MAX_RESPONSE_BYTES {
        return Err(BalanceReadError::InvalidResponse);
    }
    serde_json::from_slice(bytes).map_err(|_| BalanceReadError::InvalidResponse)
}

pub async fn read(
    State(state): State<ApiState>,
    session: Session,
    headers: HeaderMap,
    body: axum::body::Bytes,
) -> Response {
    let rid = request_id(&headers);
    if state.cfg.owner_beta_access != OwnerBetaAccessMode::OwnerOnly || !session.actor().is_owner()
    {
        return code_error("FORBIDDEN", "forbidden", &rid);
    }
    let Some(runtime) = state.cfg.owner_vts_paper_balance.as_ref() else {
        return code_error(
            "OWNER_PAPER_BALANCE_DISABLED",
            "paper balance read is disabled",
            &rid,
        );
    };
    if !runtime.is_bound_owner(&session.0.user_id.0) {
        return code_error("FORBIDDEN", "forbidden", &rid);
    }
    if let Err(denial) = auth::stepup::require_owner_step_up(
        &session.0,
        chrono::Utc::now().timestamp(),
        state.cfg.step_up_max_auth_age_secs,
    ) {
        return api_error(
            StatusCode::FORBIDDEN,
            denial.code(),
            "this action requires a fresh multi-factor authentication",
            &rid,
            None,
        );
    }
    if let Err(response) = require_csrf(&headers, &session.0) {
        return response;
    }
    if !body.is_empty() {
        return api_error(
            StatusCode::BAD_REQUEST,
            "INVALID_PARAMETER",
            "request body must be empty",
            &rid,
            None,
        );
    }
    match runtime.read().await {
        Ok(snapshot) => (StatusCode::OK, Json(snapshot)).into_response(),
        Err(_) => code_error(
            "OWNER_PAPER_BALANCE_UNAVAILABLE",
            "paper balance is unavailable",
            &rid,
        ),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn response(value: serde_json::Value) -> Result<PaperBalanceResponse, BalanceReadError> {
        serde_json::from_value::<PaperBalanceResponse>(value)
            .map_err(|_| BalanceReadError::InvalidResponse)?
            .validate()
    }

    #[test]
    fn accepts_zero_cash_and_empty_holdings() {
        let value = serde_json::json!({
            "state": "current",
            "source": "fixture",
            "lastSuccess": {
                "observedAt": "2026-12-05T09:00:00+09:00",
                "depositKrw": "0",
                "holdings": []
            }
        });
        assert!(response(value).is_ok());
    }

    #[test]
    fn enforces_state_snapshot_pair_and_exact_shape() {
        let valid =
            serde_json::json!({"state":"unavailable","source":"fixture","lastSuccess":null});
        assert!(response(valid).is_ok());
        for invalid in [
            serde_json::json!({"state":"current","source":"fixture","lastSuccess":null}),
            serde_json::json!({"state":"unavailable","source":"fixture","lastSuccess":null,"extra":1}),
            serde_json::json!({"state":"unavailable","source":"fixture"}),
        ] {
            assert!(response(invalid).is_err());
        }
    }

    #[test]
    fn unavailable_requires_a_present_nullable_last_success_key() {
        assert!(
            response(serde_json::json!({
                "state": "unavailable",
                "source": "fixture"
            }))
            .is_err()
        );
        assert!(
            response(serde_json::json!({
                "state": "unavailable",
                "source": "fixture",
                "lastSuccess": null
            }))
            .is_ok()
        );
    }

    #[test]
    fn accepts_stale_full_snapshot_from_either_source() {
        let stale = serde_json::json!({
            "state": "stale",
            "source": "kis-vts",
            "lastSuccess": {
                "observedAt": "2026-12-05T09:00:00+09:00",
                "depositKrw": "321000",
                "holdings": [{
                    "code": "069500",
                    "name": "Synthetic ETF",
                    "quantity": "8",
                    "orderableQuantity": "4"
                }, {
                    "code": "123456",
                    "name": "Synthetic common stock",
                    "quantity": "2",
                    "orderableQuantity": "1"
                }]
            }
        });
        assert!(response(stale).is_ok());
    }

    #[test]
    fn accepts_two_hundred_max_length_escaped_korean_names() {
        let name = "한".repeat(80);
        let holdings = (0..200)
            .map(|index| {
                serde_json::json!({
                    "code": format!("{index:06}"),
                    "name": name.clone(),
                    "quantity": "8",
                    "orderableQuantity": "4"
                })
            })
            .collect::<Vec<_>>();
        let value = serde_json::json!({
            "state": "current",
            "source": "fixture",
            "lastSuccess": {
                "observedAt": "2026-12-05T09:00:00+09:00",
                "depositKrw": "321000",
                "holdings": holdings
            }
        });
        let encoded = serde_json::to_string(&value)
            .unwrap()
            .replace(&name, &"\\uD55C".repeat(80));
        assert!(encoded.len() <= MAX_RESPONSE_BYTES);

        let parsed = parse_response(encoded.as_bytes())
            .unwrap()
            .validate()
            .unwrap();
        let snapshot = parsed.last_success.unwrap();
        assert_eq!(snapshot.holdings.len(), 200);
        assert!(
            snapshot
                .holdings
                .iter()
                .all(|holding| holding.name.chars().count() == 80)
        );
    }

    #[test]
    fn rejects_oversized_response_and_names_over_eighty_code_points() {
        let valid = serde_json::to_vec(&serde_json::json!({
            "state": "unavailable",
            "source": "fixture",
            "lastSuccess": null
        }))
        .unwrap();
        let mut oversized = valid;
        oversized.resize(MAX_RESPONSE_BYTES + 1, b' ');
        assert!(matches!(
            parse_response(&oversized),
            Err(BalanceReadError::InvalidResponse)
        ));

        let too_long = serde_json::json!({
            "state": "current",
            "source": "fixture",
            "lastSuccess": {
                "observedAt": "2026-12-05T09:00:00+09:00",
                "depositKrw": "0",
                "holdings": [{
                    "code": "123456",
                    "name": "한".repeat(81),
                    "quantity": "0",
                    "orderableQuantity": "0"
                }]
            }
        });
        assert!(response(too_long).is_err());
    }

    #[test]
    fn validates_canonical_numbers_and_symbols() {
        assert!(canonical_integer("-321000", true));
        assert!(!canonical_integer("-0", true));
        assert!(!canonical_integer("0321", true));
        assert!(!canonical_integer("-1", false));
        let invalid = serde_json::json!({
            "state":"stale","source":"kis-vts","lastSuccess":{
                "observedAt":"2026-12-05T09:00:00+09:00","depositKrw":"321000",
                "holdings":[{"code":"69-500","name":"synthetic","quantity":"8","orderableQuantity":"4"}]
            }
        });
        assert!(response(invalid).is_err());

        let duplicate = serde_json::json!({
            "state": "current",
            "source": "fixture",
            "lastSuccess": {
                "observedAt": "2026-12-05T09:00:00+09:00",
                "depositKrw": "0",
                "holdings": [{
                    "code": "069500",
                    "name": "Synthetic ETF",
                    "quantity": "8",
                    "orderableQuantity": "4"
                }, {
                    "code": "069500",
                    "name": "Duplicate",
                    "quantity": "1",
                    "orderableQuantity": "1"
                }]
            }
        });
        assert!(response(duplicate).is_err());
    }
}

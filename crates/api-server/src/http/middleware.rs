//! Correlation-id middleware: normalizes the `X-Request-Id` header (generate
//! a uuid when absent), echoes it on every response, records the request in
//! the Prometheus counters (status class only — no PII labels), and emits a
//! structured JSON log line with the correlation id (design §15.1). All
//! authenticated responses also carry `Cache-Control: no-store` (no shared
//! caching of authenticated data - the plan's Must-NOT list).

use crate::contract::{OwnerBetaProduct, owner_beta_product};
use crate::http::error::{code_error, request_id};
use crate::http::session::session_from_headers;
use crate::http::state::{ApiState, OwnerBetaPaperMode};
use crate::observability::{log, metrics};
use axum::extract::{Request, State};
use axum::http::HeaderValue;
use axum::middleware::Next;
use axum::response::Response;
use std::time::Instant;

pub const HEADER: &str = "x-request-id";

const OWNER_BETA_LIVE_PREFIX: &str = "/api/v1/admin/live";
const OWNER_BETA_PAPER_PREFIX: &str = "/api/v1/paper/owner-beta";

fn owner_beta_live_excluded(path: &str) -> bool {
    path == OWNER_BETA_LIVE_PREFIX
        || path
            .strip_prefix(OWNER_BETA_LIVE_PREFIX)
            .is_some_and(|suffix| suffix.starts_with('/'))
}

fn owner_beta_paper_handler_path(path: &str) -> bool {
    path == OWNER_BETA_PAPER_PREFIX
        || path
            .strip_prefix(OWNER_BETA_PAPER_PREFIX)
            .is_some_and(|suffix| suffix.starts_with('/'))
}

fn owner_beta_paper_state_path(method: &axum::http::Method, path: &str) -> bool {
    method.as_str() == "GET" && path == "/api/v1/paper/owner-beta/state"
}

fn owner_beta_paper_off_consent_path(method: &axum::http::Method, path: &str) -> bool {
    *method == axum::http::Method::POST && path == "/api/v1/paper/owner-beta/consent"
}

/// The middleware fn mounted around the whole `/api/v1` router.
pub async fn correlation(req: Request, next: Next) -> Response {
    let started = Instant::now();
    let rid = match req.headers().get(HEADER) {
        Some(v) => v.clone(),
        None => HeaderValue::from_str(&uuid::Uuid::new_v4().to_string())
            .expect("uuid is a valid header value"),
    };
    let rid_str = rid.to_str().unwrap_or_default().to_string();
    let method = req.method().clone();
    let path = req.uri().path().to_string();
    let mut req = req;
    req.headers_mut().insert(HEADER, rid.clone());
    let mut resp = next.run(req).await;
    resp.headers_mut().insert(HEADER, rid);
    resp.headers_mut()
        .insert("Cache-Control", HeaderValue::from_static("no-store"));
    let status = resp.status();
    let status_class = status.as_u16() / 100;
    let class = format!("{status_class}");
    metrics::record_response(&class);
    if status_class == 4 || status_class == 5 {
        metrics::record_error(&class);
    }
    metrics::record_latency(started.elapsed().as_secs_f64());
    log::LogEvent::info("http.request")
        .correlation(&rid_str)
        .message(format!("{method} {path} -> {status}"))
        .emit();
    resp
}

/// One central admission boundary for the explicitly configured owner-only
/// beta.  It deliberately precedes product handlers, so direct API callers
/// cannot bypass a Web navigation restriction.  It has no effect unless the
/// non-secret runtime mode is exactly `owner_only`.
pub async fn owner_beta_admission(
    State(state): State<ApiState>,
    req: Request,
    next: Next,
) -> Response {
    if !state.cfg.owner_beta_access.requires_owner() {
        return next.run(req).await;
    }
    if owner_beta_live_excluded(req.uri().path()) {
        // Live is intentionally outside the owner-beta release surface. Keep
        // this denial before session and handler extraction: an Owner-only
        // beta must not reach connection, node, kill-switch, or order logic.
        let rid = request_id(req.headers());
        return code_error("FORBIDDEN", "forbidden", &rid);
    }
    let Some(product) = owner_beta_product(req.uri().path()) else {
        return next.run(req).await;
    };

    let rid = request_id(req.headers());
    let session = match session_from_headers(&state, req.headers()).await {
        Ok(session) => session,
        Err(response) => return response,
    };
    let is_owner = session.actor().is_owner();
    let beta_paper_handler =
        product == OwnerBetaProduct::Paper && owner_beta_paper_handler_path(req.uri().path());
    if beta_paper_handler && is_owner {
        if !state.cfg.owner_beta_paper.is_enabled()
            && !owner_beta_paper_state_path(req.method(), req.uri().path())
            && !(state.cfg.allows_paper_off_consent()
                && owner_beta_paper_off_consent_path(req.method(), req.uri().path()))
        {
            return code_error("PAPER_DISABLED", "Owner-beta Paper is disabled", &rid);
        }
        return next.run(req).await;
    }
    if !owner_beta_product_allowed(product, is_owner, state.cfg.owner_beta_paper) {
        return code_error("FORBIDDEN", "forbidden", &rid);
    }
    next.run(req).await
}

fn owner_beta_product_allowed(
    product: OwnerBetaProduct,
    is_owner: bool,
    paper_mode: OwnerBetaPaperMode,
) -> bool {
    is_owner && (product != OwnerBetaProduct::Paper || paper_mode.is_enabled())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn separate_paper_lock_is_closed_for_every_role_and_mode() {
        for product in [
            OwnerBetaProduct::Recommendations,
            OwnerBetaProduct::Backtests,
            OwnerBetaProduct::Paper,
            OwnerBetaProduct::EquitySignals,
            OwnerBetaProduct::EquityUniverseV2,
        ] {
            assert!(!owner_beta_product_allowed(
                product,
                false,
                OwnerBetaPaperMode::Enabled
            ));
        }
        assert!(owner_beta_product_allowed(
            OwnerBetaProduct::Recommendations,
            true,
            OwnerBetaPaperMode::Disabled
        ));
        assert!(owner_beta_product_allowed(
            OwnerBetaProduct::Backtests,
            true,
            OwnerBetaPaperMode::Disabled
        ));
        assert!(owner_beta_product_allowed(
            OwnerBetaProduct::EquitySignals,
            true,
            OwnerBetaPaperMode::Disabled
        ));
        assert!(!owner_beta_product_allowed(
            OwnerBetaProduct::Paper,
            true,
            OwnerBetaPaperMode::Disabled
        ));
        assert!(owner_beta_product_allowed(
            OwnerBetaProduct::Paper,
            true,
            OwnerBetaPaperMode::Enabled
        ));
    }

    #[test]
    fn only_the_new_beta_paper_namespace_reaches_typed_disabled_handlers() {
        assert!(owner_beta_paper_handler_path(
            "/api/v1/paper/owner-beta/state"
        ));
        assert!(owner_beta_paper_handler_path(
            "/api/v1/paper/owner-beta/previews/00000000-0000-0000-0000-000000000001"
        ));
        assert!(!owner_beta_paper_handler_path("/api/v1/paper/accounts"));
        assert!(!owner_beta_paper_handler_path(
            "/api/v1/paper/owner-betaish/state"
        ));
    }

    #[test]
    fn off_paper_consent_exempts_only_the_exact_mutation() {
        use axum::http::Method;
        assert!(owner_beta_paper_off_consent_path(
            &Method::POST,
            "/api/v1/paper/owner-beta/consent"
        ));
        for (method, path) in [
            (Method::GET, "/api/v1/paper/owner-beta/consent"),
            (Method::POST, "/api/v1/paper/owner-beta/consent/"),
            (Method::POST, "/api/v1/paper/owner-beta/previews"),
            (Method::POST, "/api/v1/paper/owner-beta/state"),
            (Method::POST, "/api/v1/paper/accounts"),
        ] {
            assert!(!owner_beta_paper_off_consent_path(&method, path));
        }
    }

    #[test]
    fn only_the_state_get_is_exempt_from_disabled_beta_paper_admission() {
        assert!(owner_beta_paper_state_path(
            &axum::http::Method::GET,
            "/api/v1/paper/owner-beta/state"
        ));
        assert!(!owner_beta_paper_state_path(
            &axum::http::Method::POST,
            "/api/v1/paper/owner-beta/state"
        ));
        assert!(!owner_beta_paper_state_path(
            &axum::http::Method::GET,
            "/api/v1/paper/owner-beta/previews/00000000-0000-0000-0000-000000000001"
        ));
    }
}

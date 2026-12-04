mod common;

use api_server::http::owner_paper_balance::VtsPaperBalanceRuntime;
use api_server::http::state::{ApiState, OwnerBetaAccessMode};
use axum::body::{Body, to_bytes};
use axum::extract::State;
use axum::http::{Method, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::routing::post;
use axum::{Json, Router};
use common::{Harness, UserCtx, status};
use serde_json::json;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};

const PUBLIC_PATH: &str = "/api/v1/recommendations/owner-beta/paper-balance/read";
const VTS_PATH: &str = "/internal/v1/paper-balance/read";
const TOKEN: &str = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";

#[derive(Clone)]
struct FixtureState {
    calls: Arc<AtomicUsize>,
    fail: Arc<AtomicBool>,
    requests: Arc<Mutex<Vec<SeenRequest>>>,
}

#[derive(Debug)]
struct SeenRequest {
    method: Method,
    path: String,
    authorization: Option<String>,
    cookie: Option<String>,
    origin: Option<String>,
    body: Vec<u8>,
}

async fn vts_fixture(
    State(state): State<FixtureState>,
    request: axum::http::Request<Body>,
) -> Response {
    let method = request.method().clone();
    let path = request.uri().path().to_owned();
    let headers = request.headers().clone();
    let body = to_bytes(request.into_body(), 1024).await.unwrap().to_vec();
    state.calls.fetch_add(1, Ordering::SeqCst);
    state.requests.lock().unwrap().push(SeenRequest {
        method,
        path,
        authorization: headers
            .get("authorization")
            .and_then(|v| v.to_str().ok())
            .map(str::to_owned),
        cookie: headers
            .get("cookie")
            .and_then(|v| v.to_str().ok())
            .map(str::to_owned),
        origin: headers
            .get("origin")
            .and_then(|v| v.to_str().ok())
            .map(str::to_owned),
        body,
    });
    if state.fail.load(Ordering::SeqCst) {
        return (
            StatusCode::SERVICE_UNAVAILABLE,
            "synthetic provider unavailable",
        )
            .into_response();
    }
    (
        StatusCode::OK,
        [("content-type", "application/json")],
        Json(json!({
            "state": "current",
            "source": "fixture",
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
        })),
    )
        .into_response()
}

async fn fresh_owner(h: &Harness, suffix: &str) -> UserCtx {
    h.seed_user_with_amr(
        auth::entitlement::Role::Owner,
        &format!("balance-{suffix}@lagrange.test"),
        "owner-iss",
        &format!("owner-balance-{suffix}"),
        &["pwd", "mfa"],
        chrono::Utc::now().timestamp(),
    )
    .await
}

#[tokio::test]
async fn owner_paper_balance_http_is_explicit_bound_and_no_store() {
    let Some(mut h) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    let owner = fresh_owner(&h, "bound").await;
    let other_owner = fresh_owner(&h, "other").await;
    let fixture = FixtureState {
        calls: Arc::new(AtomicUsize::new(0)),
        fail: Arc::new(AtomicBool::new(false)),
        requests: Arc::new(Mutex::new(Vec::new())),
    };
    let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
    let port = listener.local_addr().unwrap().port();
    let fixture_task = tokio::spawn({
        let fixture = fixture.clone();
        async move {
            axum::serve(
                listener,
                Router::new()
                    .route(VTS_PATH, post(vts_fixture))
                    .with_state(fixture),
            )
            .await
            .unwrap();
        }
    });

    let mut cfg = (*h.state().cfg).clone();
    cfg.owner_beta_access = OwnerBetaAccessMode::OwnerOnly;
    cfg.owner_vts_paper_balance = Some(Arc::new(
        VtsPaperBalanceRuntime::loopback(port, [0xaa; 32], owner.user_id).unwrap(),
    ));
    let mut disabled_cfg = cfg.clone();
    let state = ApiState::from_pools(
        cfg,
        h.app_pool.clone(),
        h.admin_pool.clone(),
        h.audit_pool.clone(),
    )
    .await
    .unwrap();
    h.app = api_server::http::api_router(state);

    let session = h.get("/api/v1/auth/session", Some(&owner)).await;
    assert_eq!(status(&session), StatusCode::OK);
    assert_eq!(
        Harness::body_json(session).await["owner_vts_paper_balance_enabled"],
        true
    );

    h.seed_tenant(
        &owner,
        &format!(
            "UPDATE web_sessions SET amr = ARRAY[]::text[], auth_time = to_timestamp({}) WHERE user_id = '{}'",
            chrono::Utc::now().timestamp(),
            owner.user_id
        ),
    )
    .await;
    let no_mfa = h
        .send("POST", PUBLIC_PATH, Some(&owner), true, None, None, None)
        .await;
    assert_eq!(status(&no_mfa), StatusCode::FORBIDDEN);
    assert_eq!(no_mfa.headers()["cache-control"], "no-store");
    assert_eq!(
        Harness::body_json(no_mfa).await["error"]["code"],
        "STEP_UP_MFA_REQUIRED"
    );
    assert_eq!(fixture.calls.load(Ordering::SeqCst), 0);
    refresh_owner_step_up(&h, &owner).await;

    let no_session = h
        .send("POST", PUBLIC_PATH, None, false, None, None, None)
        .await;
    assert_eq!(status(&no_session), StatusCode::UNAUTHORIZED);
    assert_eq!(no_session.headers()["cache-control"], "no-store");

    for (user, csrf, body) in [
        (Some(&h.member), true, None),
        (Some(&other_owner), true, None),
        (Some(&owner), false, None),
        (Some(&owner), true, Some(json!({"unexpected": "body"}))),
    ] {
        let response = h
            .send("POST", PUBLIC_PATH, user, csrf, None, None, body)
            .await;
        assert!(response.status().is_client_error());
        assert_eq!(response.headers()["cache-control"], "no-store");
    }
    assert_eq!(fixture.calls.load(Ordering::SeqCst), 0);

    let response = h
        .send("POST", PUBLIC_PATH, Some(&owner), true, None, None, None)
        .await;
    assert_eq!(status(&response), StatusCode::OK);
    assert_eq!(response.headers()["cache-control"], "no-store");
    let payload = Harness::body_json(response).await;
    assert_eq!(payload["state"], "current");
    assert_eq!(payload["source"], "fixture");
    assert_eq!(payload["lastSuccess"]["depositKrw"], "321000");
    assert_eq!(
        payload["lastSuccess"]["holdings"].as_array().unwrap().len(),
        2
    );
    assert_eq!(payload["lastSuccess"]["holdings"][0]["quantity"], "8");
    assert_eq!(
        payload["lastSuccess"]["holdings"][0]["orderableQuantity"],
        "4"
    );
    assert_eq!(payload["lastSuccess"]["holdings"][1]["code"], "123456");
    assert_eq!(
        payload["lastSuccess"]["holdings"][1]["name"],
        "Synthetic common stock"
    );
    assert_eq!(fixture.calls.load(Ordering::SeqCst), 1);
    {
        let seen = fixture.requests.lock().unwrap();
        assert_eq!(seen.len(), 1);
        assert_eq!(seen[0].method, Method::POST);
        assert_eq!(seen[0].path, VTS_PATH);
        assert_eq!(
            seen[0].authorization.as_deref(),
            Some(format!("Bearer {TOKEN}").as_str())
        );
        assert_eq!(seen[0].cookie, None);
        assert_eq!(seen[0].origin, None);
        assert!(seen[0].body.is_empty());
    }

    fixture.fail.store(true, Ordering::SeqCst);
    let unavailable = h
        .send("POST", PUBLIC_PATH, Some(&owner), true, None, None, None)
        .await;
    assert_eq!(status(&unavailable), StatusCode::SERVICE_UNAVAILABLE);
    assert_eq!(unavailable.headers()["cache-control"], "no-store");
    let error = Harness::body_json(unavailable).await;
    assert_eq!(error["error"]["code"], "OWNER_PAPER_BALANCE_UNAVAILABLE");
    assert_eq!(error["error"]["message"], "paper balance is unavailable");
    assert_eq!(fixture.calls.load(Ordering::SeqCst), 2);
    h.seed_tenant(
        &owner,
        &format!(
            "UPDATE web_sessions SET amr = ARRAY['pwd','mfa']::text[], auth_time = to_timestamp({}) WHERE user_id = '{}'",
            chrono::Utc::now().timestamp() - 3600,
            owner.user_id
        ),
    )
    .await;
    let stale_mfa = h
        .send("POST", PUBLIC_PATH, Some(&owner), true, None, None, None)
        .await;
    assert_eq!(status(&stale_mfa), StatusCode::FORBIDDEN);
    assert_eq!(stale_mfa.headers()["cache-control"], "no-store");
    assert_eq!(
        Harness::body_json(stale_mfa).await["error"]["code"],
        "STEP_UP_AUTH_TIME_STALE"
    );
    assert_eq!(fixture.calls.load(Ordering::SeqCst), 2);

    disabled_cfg.owner_vts_paper_balance = None;
    let disabled_state = ApiState::from_pools(
        disabled_cfg,
        h.app_pool.clone(),
        h.admin_pool.clone(),
        h.audit_pool.clone(),
    )
    .await
    .unwrap();
    h.app = api_server::http::api_router(disabled_state);
    let disabled_session = h.get("/api/v1/auth/session", Some(&owner)).await;
    assert_eq!(status(&disabled_session), StatusCode::OK);
    assert!(
        Harness::body_json(disabled_session)
            .await
            .get("owner_vts_paper_balance_enabled")
            .is_none()
    );
    let disabled_read = h
        .send("POST", PUBLIC_PATH, Some(&owner), true, None, None, None)
        .await;
    assert_eq!(status(&disabled_read), StatusCode::FORBIDDEN);
    assert_eq!(disabled_read.headers()["cache-control"], "no-store");
    assert_eq!(
        Harness::body_json(disabled_read).await["error"]["code"],
        "OWNER_PAPER_BALANCE_DISABLED"
    );
    assert_eq!(fixture.calls.load(Ordering::SeqCst), 2);
    fixture_task.abort();
}

async fn refresh_owner_step_up(h: &Harness, owner: &UserCtx) {
    h.seed_tenant(
        owner,
        &format!(
            "UPDATE web_sessions SET amr = ARRAY['pwd','mfa']::text[], auth_time = to_timestamp({}) WHERE user_id = '{}'",
            chrono::Utc::now().timestamp(),
            owner.user_id
        ),
    )
    .await;
}

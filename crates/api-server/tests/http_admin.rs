//! Todo 24 admin / live / licensing-status / authorized-artifact routes:
//! Owner-only gating with audited denials, stable codes, no member exposure
//! of Phase 3 surfaces.

mod common;
use axum::http::StatusCode;
use common::{Harness, status};
use serde_json::json;

/// Seed an owner-owned artifact row + parent run; the on-disk file matches
/// the manifest hash. Returns (run_id, artifact_id).
async fn seed_artifact(h: &Harness, actor: &common::UserCtx) -> (String, String) {
    h.seed_tenant(
        actor,
        &format!(
            "INSERT INTO backtest_runs (id, owner_user_id, strategy_id, strategy_version, dataset_version, engine_version, config_sha256, code_commit, random_seed, status, summary_json) VALUES \
             (gen_random_uuid(), '{owner}', 'buy_and_hold', '1.0.0', 'krx_eod_bars@2026-01-01', '1.231.0', repeat('1',64), '0123456789abcdef0123456789abcdef01234567', 42, 'SUCCEEDED', '{{}}'::jsonb)",
            owner = actor.user_id
        ),
    )
    .await;
    let run_id: String = sqlx::query_scalar(
        "SELECT id::text FROM backtest_runs WHERE owner_user_id = $1::uuid ORDER BY created_at DESC LIMIT 1",
    )
    .bind(actor.user_id.to_string())
    .fetch_one(&h.member_pool().await)
    .await
    .unwrap();
    let rel = format!("runs/{run_id}/equity.parquet");
    let bytes = b"PAR1\x00\x00\x00\x00admin-equity-curve\x00\x00";
    let sha = h.write_artifact(&rel, bytes);
    h.seed_tenant(
        actor,
        &format!(
            "INSERT INTO result_artifacts (id, backtest_run_id, owner_user_id, artifact_type, parquet_path, row_count, sha256, size_bytes, summary_json) VALUES \
             (gen_random_uuid(), '{run_id}', '{owner}', 'EQUITY_CURVE', '{rel}', 5, '{sha}', {size}, '{{\"points\":[{{\"date\":\"2026-01-05\",\"equity\":\"100000000\"}}]}}'::jsonb)",
            owner = actor.user_id,
            sha = sha,
            size = bytes.len(),
        ),
    )
    .await;
    let artifact_id: String = sqlx::query_scalar(
        "SELECT a.id::text FROM result_artifacts a WHERE a.backtest_run_id = $1::uuid LIMIT 1",
    )
    .bind(&run_id)
    .fetch_one(&h.member_pool().await)
    .await
    .unwrap();
    (run_id, artifact_id)
}

#[tokio::test]
async fn http_admin_jobs_and_workers_owner_only() {
    let Some(h) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    // Member -> 403 FORBIDDEN (audited denial).
    let resp = h.get("/api/v1/admin/jobs", Some(&h.member)).await;
    assert_eq!(status(&resp), StatusCode::FORBIDDEN);
    let body = Harness::body_json(resp).await;
    assert_eq!(Harness::error_code(&body), "FORBIDDEN");

    // Owner sees the (empty) queue.
    let resp = h.get("/api/v1/admin/jobs", Some(&h.owner)).await;
    assert_eq!(status(&resp), StatusCode::OK);
    let body = Harness::body_json(resp).await;
    assert!(body["items"].is_array());

    // Seed a running claim and check the derived worker view.
    h.seed_tenant(
        &h.member,
        &format!(
            "INSERT INTO jobs (id, owner_user_id, job_type, status, locked_by, locked_at, payload_json) VALUES \
             (gen_random_uuid(), '{owner}', 'backtest', 'RUNNING', 'worker-1', now(), '{{}}'::jsonb)",
            owner = h.member.user_id
        ),
    )
    .await;
    let resp = h.get("/api/v1/admin/workers", Some(&h.owner)).await;
    assert_eq!(status(&resp), StatusCode::OK);
    let body = Harness::body_json(resp).await;
    let workers = body["items"].as_array().expect("workers");
    assert_eq!(workers.len(), 1);
    assert_eq!(workers[0]["worker_id"], "worker-1");
    assert_eq!(workers[0]["active_job_count"], 1);
    h.teardown().await;
}

#[tokio::test]
async fn admin_job_dto_redacts_owner_equity_overlap_wire_only() {
    let Some(h) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    let v2_id = uuid::Uuid::new_v4();
    let unrelated_id = uuid::Uuid::new_v4();
    let wire = "V2_OVERLAP_1|2026-08-28|open,close";
    h.seed_tenant(
        &h.member,
        &format!(
            "INSERT INTO jobs (id, owner_user_id, job_type, status, error_code, error_message, payload_json) VALUES \
             ('{v2_id}', '{owner}', 'owner_equity_v2', 'FAILED', 'INCREMENTAL_OVERLAP_CHANGED', '{wire}', '{{}}'::jsonb), \
             ('{unrelated_id}', '{owner}', 'backtest', 'FAILED', 'INCREMENTAL_OVERLAP_CHANGED', '{wire}', '{{}}'::jsonb)",
            owner = h.member.user_id,
        ),
    )
    .await;

    let response = h.get("/api/v1/admin/jobs", Some(&h.owner)).await;
    assert_eq!(status(&response), StatusCode::OK);
    let body = Harness::body_json(response).await;
    let jobs = body["items"].as_array().expect("job page");
    let v2 = jobs
        .iter()
        .find(|job| job["id"] == v2_id.to_string())
        .expect("V2 job is listed");
    assert_eq!(v2["error_message"], "owner equity work failed");
    let unrelated = jobs
        .iter()
        .find(|job| job["id"] == unrelated_id.to_string())
        .expect("unrelated job is listed");
    assert_eq!(unrelated["error_message"], wire);
    h.teardown().await;
}

#[tokio::test]
async fn http_admin_retry_and_datasets() {
    let Some(h) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    // Seed a FAILED job for the member.
    h.seed_tenant(
        &h.member,
        &format!(
            "INSERT INTO jobs (id, owner_user_id, job_type, status, error_code, error_message, payload_json) VALUES \
             (gen_random_uuid(), '{owner}', 'backtest', 'FAILED', 'RESULT_INTEGRITY_FAILED', 'integrity', '{{}}'::jsonb)",
            owner = h.member.user_id
        ),
    )
    .await;
    let job_id: String = sqlx::query_scalar(
        "SELECT id::text FROM jobs WHERE owner_user_id=$1::uuid AND status='FAILED' LIMIT 1",
    )
    .bind(h.member.user_id.to_string())
    .fetch_one(&h.member_pool().await)
    .await
    .unwrap();

    // Member cannot retry.
    let resp = h
        .send(
            "POST",
            &format!("/api/v1/admin/jobs/{job_id}/retry"),
            Some(&h.member),
            true,
            Some("test-rid-1"),
            Some("retry-member-denied"),
            Some(json!({})),
        )
        .await;
    assert_eq!(status(&resp), StatusCode::FORBIDDEN);

    // Owner retries (cross-user, audited) -> job returns to QUEUED.
    let resp = h
        .send(
            "POST",
            &format!("/api/v1/admin/jobs/{job_id}/retry"),
            Some(&h.owner),
            true,
            Some("test-rid-1"),
            Some("retry-owner-001"),
            Some(json!({})),
        )
        .await;
    assert_eq!(status(&resp), StatusCode::OK);
    let body = Harness::body_json(resp).await;
    assert_eq!(body["status"], "QUEUED");
    let state: String = sqlx::query_scalar("SELECT status FROM jobs WHERE id=$1::uuid")
        .bind(&job_id)
        .fetch_one(&h.member_pool().await)
        .await
        .unwrap();
    assert_eq!(state, "QUEUED");

    // Datasets view (owner).
    let resp = h.get("/api/v1/admin/datasets", Some(&h.owner)).await;
    assert_eq!(status(&resp), StatusCode::OK);
    let body = Harness::body_json(resp).await;
    let items = body["items"].as_array().expect("datasets");
    assert_eq!(items.len(), 3);
    let blocked = items
        .iter()
        .find(|d| d["status"] == "BLOCKED")
        .expect("blocked dataset present");
    assert!(!blocked["blocking_issues"].as_array().unwrap().is_empty());

    // Approve a BLOCKED dataset -> 422 DATASET_BLOCKED (needs a new version).
    let blocked_id = blocked["id"].as_str().unwrap();
    let resp = h
        .send(
            "POST",
            &format!("/api/v1/admin/datasets/{blocked_id}/approve"),
            Some(&h.owner),
            true,
            Some("test-rid-1"),
            Some("approve-blocked-001"),
            Some(json!({})),
        )
        .await;
    assert_eq!(status(&resp), StatusCode::UNPROCESSABLE_ENTITY);
    let body = Harness::body_json(resp).await;
    assert_eq!(Harness::error_code(&body), "DATASET_BLOCKED");
    assert!(
        body["error"]["message"]
            .as_str()
            .unwrap()
            .contains("NEW dataset version")
    );

    // Approve a WARNING dataset -> approved verdict + audit row.
    let warning_id: String =
        sqlx::query_scalar("SELECT id::text FROM dataset_versions WHERE status='WARNING' LIMIT 1")
            .fetch_one(&h.member_pool().await)
            .await
            .unwrap();
    let resp = h
        .send(
            "POST",
            &format!("/api/v1/admin/datasets/{warning_id}/approve"),
            Some(&h.owner),
            true,
            Some("test-rid-1"),
            Some("approve-warning-001"),
            Some(json!({})),
        )
        .await;
    assert_eq!(status(&resp), StatusCode::OK);
    let body = Harness::body_json(resp).await;
    assert_eq!(body["verdict"], "APPROVED");
    let audit: i64 = sqlx::query_scalar(
        "SELECT count(*) FROM audit_logs WHERE action='admin.dataset.approve' AND target_id=$1",
    )
    .bind(&warning_id)
    .fetch_one(&h.admin_pool)
    .await
    .unwrap();
    assert_eq!(audit, 1, "approval is audited");

    // Member approve -> 403.
    let resp = h
        .send(
            "POST",
            &format!("/api/v1/admin/datasets/{warning_id}/approve"),
            Some(&h.member),
            true,
            Some("test-rid-1"),
            Some("approve-member-denied"),
            Some(json!({})),
        )
        .await;
    assert_eq!(status(&resp), StatusCode::FORBIDDEN);
    h.teardown().await;
}

#[tokio::test]
async fn http_admin_audit_logs_and_phase3_live_gating() {
    let Some(h) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    // Member -> 403 on audit logs.
    let resp = h.get("/api/v1/admin/audit-logs", Some(&h.member)).await;
    assert_eq!(status(&resp), StatusCode::FORBIDDEN);
    // Owner -> 200 (empty list ok).
    let resp = h.get("/api/v1/admin/audit-logs", Some(&h.owner)).await;
    assert_eq!(status(&resp), StatusCode::OK);

    // Phase 3 Live routes. These expectations CHANGED in Todo 37, when the
    // placeholder handlers became the real Owner-only boundary:
    //
    //   Member: was 403 FORBIDDEN, now 404 RESOURCE_NOT_FOUND. A 403 confirms
    //   the route exists, which is the discovery Todo 37 forbids; to a Member,
    //   Live must be indistinguishable from something never built.
    //
    //   Owner: was 501 NOT_IMPLEMENTED, now 403 STEP_UP_* — the route IS
    //   implemented, and this Owner simply has no fresh MFA claim.
    //
    // See crates/api-server/tests/live_rbac.rs for the full boundary.
    let resp = h
        .post(
            "/api/v1/admin/live/kill-switch/enable",
            Some(&h.member),
            true,
            json!({"reason": "member attempt"}),
        )
        .await;
    assert_eq!(status(&resp), StatusCode::NOT_FOUND);
    let body = Harness::body_json(resp).await;
    assert_eq!(Harness::error_code(&body), "RESOURCE_NOT_FOUND");

    let resp = h
        .post(
            "/api/v1/admin/live/kill-switch/enable",
            Some(&h.owner),
            true,
            json!({"reason": "owner without fresh mfa"}),
        )
        .await;
    assert_eq!(status(&resp), StatusCode::FORBIDDEN);
    let code = Harness::error_code(&Harness::body_json(resp).await);
    assert!(code.starts_with("STEP_UP_"), "expected step-up, got {code}");

    let audit: i64 =
        sqlx::query_scalar("SELECT count(*) FROM audit_logs WHERE action LIKE 'admin.live.%'")
            .fetch_one(&h.admin_pool)
            .await
            .unwrap();
    assert!(audit >= 1, "Phase 3 attempts are audited");
    h.teardown().await;
}

#[tokio::test]
async fn http_licensing_status_fail_closed() {
    let Some(h) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    let resp = h.get("/api/v1/licensing-status", Some(&h.member)).await;
    assert_eq!(status(&resp), StatusCode::OK);
    let body = Harness::body_json(resp).await;
    assert_eq!(body["as_of"].as_str().unwrap().len(), 10);
    let datasets = body["datasets"].as_array().expect("datasets");
    let krx = datasets
        .iter()
        .find(|d| d["dataset_id"] == "krx_eod_bars" && d["use_kind"] == "backtest")
        .expect("krx backtest licensing row");
    assert_eq!(krx["state"], "ACTIVE");
    assert_eq!(krx["covered"], true);
    assert!(krx["effective_until"].is_string());

    // After revocation, the same surface reports fail-closed state.
    h.seed_shared("UPDATE data_entitlements SET status='REVOKED' WHERE status='ACTIVE'")
        .await;
    let resp = h.get("/api/v1/licensing-status", Some(&h.member)).await;
    let body = Harness::body_json(resp).await;
    let krx = body["datasets"]
        .as_array()
        .unwrap()
        .iter()
        .find(|d| d["dataset_id"] == "krx_eod_bars" && d["use_kind"] == "backtest")
        .unwrap();
    assert_eq!(krx["state"], "REVOKED");
    assert_eq!(krx["covered"], false);
    h.teardown().await;
}

#[tokio::test]
async fn http_artifacts_authorized_download() {
    let Some(h) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    let (_run_id, artifact_id) = seed_artifact(&h, &h.member).await;

    // Metadata (owner of the parent run only).
    let resp = h
        .get(&format!("/api/v1/artifacts/{artifact_id}"), Some(&h.member))
        .await;
    assert_eq!(status(&resp), StatusCode::OK);
    let body = Harness::body_json(resp).await;
    assert_eq!(body["artifact_type"], "EQUITY_CURVE");
    assert_eq!(body["row_count"], 5);
    assert_eq!(
        body["download_path"],
        format!("/api/v1/artifacts/{artifact_id}/download")
    );
    assert!(
        !body.to_string().contains("parquet_path"),
        "no filesystem path leak"
    );

    // The owner (foreign actor) cannot see it: 404.
    let resp = h
        .get(&format!("/api/v1/artifacts/{artifact_id}"), Some(&h.owner))
        .await;
    assert_eq!(status(&resp), StatusCode::NOT_FOUND);

    // Authorized download issues the INTERNAL redirect only (no inline
    // payload, no filesystem path).
    let resp = h
        .get(
            &format!("/api/v1/artifacts/{artifact_id}/download"),
            Some(&h.member),
        )
        .await;
    assert_eq!(status(&resp), StatusCode::OK);
    let redirect = resp
        .headers()
        .get("x-accel-redirect")
        .and_then(|v| v.to_str().ok())
        .expect("authorized download must carry X-Accel-Redirect");
    assert_eq!(
        redirect,
        format!("/internal-artifacts/runs/{_run_id}/equity.parquet"),
        "redirect targets the internal alias path only"
    );
    let body = Harness::body_text(resp).await;
    assert!(
        !body.contains("points") && !body.contains("parquet_path"),
        "no inline payload or path may be returned"
    );

    // Foreign download -> 404 (no bytes).
    let resp = h
        .get(
            &format!("/api/v1/artifacts/{artifact_id}/download"),
            Some(&h.owner),
        )
        .await;
    assert_eq!(status(&resp), StatusCode::NOT_FOUND);
    assert!(resp.headers().get("x-accel-redirect").is_none());
    h.teardown().await;
}

#[tokio::test]
async fn http_auth_session_routes() {
    let Some(h) = Harness::new().await else {
        eprintln!("SKIP: DATABASE_URL not set");
        return;
    };
    // GET /api/v1/auth/session -> actor identity (no DB model leak).
    let resp = h.get("/api/v1/auth/session", Some(&h.member)).await;
    assert_eq!(status(&resp), StatusCode::OK);
    let body = Harness::body_json(resp).await;
    assert_eq!(body["role"], "member");
    assert!(body["expires_at_secs"].is_number());
    assert_eq!(body["owner_beta_access_mode"], "disabled");
    assert_eq!(body["owner_beta_paper_mode"], "disabled");

    // An otherwise valid session whose expiry is in the past must be
    // distinguishable from an unknown or revoked cookie.  Set created_at as
    // well so the table's expiry check remains satisfied, and use PostgreSQL
    // `now()` for both values so the fixture follows the database clock.
    let expired = h
        .seed_user(
            auth::entitlement::Role::Member,
            "expired@lagrange.test",
            "expired-iss",
            "expired-sub",
        )
        .await;
    h.seed_tenant(
        &expired,
        &format!(
            "UPDATE web_sessions SET created_at = now() - interval '2 hours', \
                    expires_at = now() - interval '1 second' \
             WHERE user_id = '{}'",
            expired.user_id
        ),
    )
    .await;
    let resp = h.get("/api/v1/auth/session", Some(&expired)).await;
    assert_eq!(status(&resp), StatusCode::UNAUTHORIZED);
    let body = Harness::body_json(resp).await;
    assert_eq!(Harness::error_code(&body), "SESSION_EXPIRED");

    // GET /api/v1/auth/csrf -> rotates the synchronizer token.
    let resp = h.get("/api/v1/auth/csrf", Some(&h.member)).await;
    assert_eq!(status(&resp), StatusCode::OK);
    let body = Harness::body_json(resp).await;
    let rotated_csrf = body["csrf_token"].as_str().unwrap().to_owned();
    assert!(rotated_csrf.len() >= 32);

    // Rotation must update the FORCE-RLS session row.  The old synchronizer
    // token is invalid immediately, while the returned token authorizes the
    // next mutation.  A response-only assertion missed a production bug where
    // the UPDATE ran without the actor GUC, touched zero rows, and still
    // returned 200.
    let resp = h
        .post("/api/v1/auth/logout", Some(&h.member), true, json!({}))
        .await;
    assert_eq!(status(&resp), StatusCode::FORBIDDEN);
    let body = Harness::body_json(resp).await;
    assert_eq!(Harness::error_code(&body), "CSRF_DENIED");

    // Owner step-up is fail-closed for DB-resolved sessions (no amr column).
    let resp = h.get("/api/v1/auth/step-up-check", Some(&h.owner)).await;
    assert_eq!(status(&resp), StatusCode::FORBIDDEN);
    let body = Harness::body_json(resp).await;
    assert_eq!(Harness::error_code(&body), "STEP_UP_MFA_REQUIRED");

    // Logout (CSRF) revokes the session; the cookie no longer resolves.
    let mut rotated_member = h.member.clone();
    rotated_member.csrf_token = rotated_csrf;
    let resp = h
        .post(
            "/api/v1/auth/logout",
            Some(&rotated_member),
            true,
            json!({}),
        )
        .await;
    assert_eq!(status(&resp), StatusCode::NO_CONTENT);
    let resp = h.get("/api/v1/auth/session", Some(&h.member)).await;
    assert_eq!(status(&resp), StatusCode::UNAUTHORIZED);
    let body = Harness::body_json(resp).await;
    assert_eq!(Harness::error_code(&body), "SESSION_UNKNOWN");
    h.teardown().await;
}

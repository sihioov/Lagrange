//! End-to-end binary check for an isolated PG16 fixture with an admitted
//! historical V3 artifact and sealed Daily chain. Fixture paths and database
//! settings stay outside the repository because their contents include prices.
mod common;
mod owner_beta_daily_support;

use axum::http::StatusCode;
use chrono::NaiveTime;
use domain::ContentHash;
use job_queue::owner_beta::{
    OWNER_BETA_PRICE_RECOMMENDATION_JOB_TYPE, runner::daily_runtime::DailyProcessMode,
};
use job_queue::{JobQueue, JobStatus};
use serde_json::Value;
use sqlx::{
    ConnectOptions, PgPool,
    postgres::{PgConnectOptions, PgPoolOptions},
};
#[cfg(unix)]
use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
use std::{
    error::Error,
    fs::{self, OpenOptions},
    io::{Read, Write},
    path::{Path, PathBuf},
    process::{Command, Output, Stdio},
};

const SIGNAL_BIN: &str = env!("CARGO_BIN_EXE_vts-strategy-signal");
const DEFAULT_VTS_REPO: &str = "/data/worktrees/14txh1j0/vts-ci-and-db-e2e";

fn required(name: &str) -> Option<String> {
    std::env::var(name).ok().filter(|value| !value.is_empty())
}

fn weight_ppm(value: &str) -> Option<i64> {
    let (whole, fraction) = value.split_once('.')?;
    if fraction.len() != 6 || !fraction.bytes().all(|byte| byte.is_ascii_digit()) {
        return None;
    }
    let whole = whole.parse::<i64>().ok()?;
    if !(0..=1).contains(&whole) {
        return None;
    }
    Some(whole * 1_000_000 + fraction.parse::<i64>().ok()?)
}

fn write_private_file(path: &Path, bytes: &[u8]) -> Result<(), Box<dyn Error + Send + Sync>> {
    let mut options = OpenOptions::new();
    options.write(true).create_new(true);
    #[cfg(unix)]
    options.mode(0o600);
    let mut file = options.open(path)?;
    file.write_all(bytes)?;
    file.sync_all()?;
    #[cfg(unix)]
    fs::set_permissions(path, fs::Permissions::from_mode(0o600))?;
    Ok(())
}

fn create_private_dir(path: &Path) -> Result<(), Box<dyn Error + Send + Sync>> {
    fs::create_dir(path)?;
    #[cfg(unix)]
    fs::set_permissions(path, fs::Permissions::from_mode(0o700))?;
    Ok(())
}

async fn write_daily_process_config(
    h: &common::Harness,
    root: &Path,
) -> Result<(PathBuf, String), Box<dyn Error + Send + Sync>> {
    let (policy_json, policy_sha256, entitlement_reference, entitlement_sha256, first_auto_session): (
        Value,
        String,
        String,
        String,
        chrono::NaiveDate,
    ) = sqlx::query_as(
        "SELECT policy_json,policy_sha256,entitlement_reference,entitlement_sha256,first_auto_session \
         FROM owner_beta_daily_control WHERE owner_user_id=$1 AND id='etf11'",
    )
    .bind(h.owner.user_id)
    .fetch_one(&h.owner_pool)
    .await?;
    let policy_wire: market_data::daily_price_only::DailyPricePolicyV1Wire =
        serde_json::from_value(policy_json)?;
    let policy_bytes = market_data::daily_price_only::encode_daily_price_policy_v1(&policy_wire)?;
    let encoded_policy_sha256 = ContentHash::from_bytes(&policy_bytes).to_string();
    assert_eq!(policy_sha256, encoded_policy_sha256);

    let policy_path = root.join("policy.json");
    write_private_file(&policy_path, &policy_bytes)?;

    let roots = [
        ("historical", root.join("historical")),
        ("raw", root.join("raw")),
        ("candidate", root.join("candidate")),
        ("admission", root.join("admission")),
        ("frontier", root.join("frontier")),
        ("producer-state", root.join("producer-state")),
        ("admitter-state", root.join("admitter-state")),
        ("health", root.join("health")),
    ];
    for (_, path) in &roots {
        create_private_dir(path)?;
    }
    let path = |name: &str| {
        roots
            .iter()
            .find(|(candidate, _)| *candidate == name)
            .expect("configured private root exists")
            .1
            .to_string_lossy()
            .into_owned()
    };
    let config = serde_json::json!({
        "schema": "owner-beta-daily-process-v1",
        "owner": h.owner.user_id,
        "policy_sha256": policy_sha256,
        "policy_path": policy_path,
        "historical_root": path("historical"),
        "raw_root": path("raw"),
        "candidate_root": path("candidate"),
        "admitted_root": path("admission"),
        "frontier_root": path("frontier"),
        "producer_state_root": path("producer-state"),
        "admitter_state_root": path("admitter-state"),
        "raw_owner_uid": 10002,
        "scan": {
            "max_manifest_bytes": 1024,
            "max_manifest_records": 8,
            "max_batches": 8,
            "max_files_per_batch": 8,
            "max_files": 16,
            "max_batch_metadata_bytes": 4096,
            "max_source_file_bytes": 4096,
            "max_retained_bytes": 65536,
            "max_open_descriptors": 64,
            "max_data_root_bytes": 4096,
            "max_data_root_components": 64,
            "max_metadata_json_depth": 32
        },
        "max_artifact_entries": 100,
        "max_replay_admissions": 100,
        "max_cycle_seconds": 60,
        "code_commit": "0000000000000000000000000000000000000000",
        "entitlement_reference": entitlement_reference,
        "entitlement_sha256": entitlement_sha256,
        "first_auto_session": first_auto_session,
    });
    let config_bytes = serde_json::to_vec(&config)?;
    let config_path = root.join("config.json");
    write_private_file(&config_path, &config_bytes)?;
    let config_sha256 = ContentHash::from_bytes(&config_bytes).to_string();
    Ok((config_path, config_sha256))
}

fn check_current_command(
    h: &common::Harness,
    config_path: &Path,
    config_sha256: &str,
    config_id: uuid::Uuid,
    schema: &str,
    run_id: uuid::Uuid,
) -> Output {
    Command::new(SIGNAL_BIN)
        .args(["--schema", schema, "--check-current", &run_id.to_string()])
        .env_clear()
        .env("DATABASE_URL", &h.app_url)
        .env(
            "VTS_STRATEGY_SIGNAL_OWNER_USER_ID",
            h.owner.user_id.to_string(),
        )
        .env(
            "VTS_STRATEGY_SIGNAL_STRATEGY_CONFIG_ID",
            config_id.to_string(),
        )
        .env("PRICE_BETA_DAILY_CONFIG_FILE", config_path)
        .env("PRICE_BETA_DAILY_CONFIG_SHA256", config_sha256)
        .env("OWNER_BETA_ACCESS_MODE", "owner_only")
        .env("OWNER_BETA_PRICE_INPUT_MODE", "sealed_v1")
        .env("OWNER_BETA_DAILY_MODE", "owner_only")
        .env("PRICE_BETA_DAILY_MODE", "owner_only")
        .output()
        .expect("compiled vts-strategy-signal check-current starts")
}

async fn publish_relative_momentum_fixture(
    h: &common::Harness,
    worker: &PgPool,
    queue: &JobQueue,
    reserved_run: uuid::Uuid,
) -> Result<uuid::Uuid, Box<dyn Error + Send + Sync>> {
    let claim = queue
        .claim_next_for(
            "vts-signal-v2-check-current",
            OWNER_BETA_PRICE_RECOMMENDATION_JOB_TYPE,
        )
        .await?
        .ok_or("daily recommendation job was not queued")?;
    let run_id = claim.job.payload_json["run_id"]
        .as_str()
        .ok_or("queued recommendation has no run id")?
        .parse::<uuid::Uuid>()?;
    assert_eq!(run_id, reserved_run);

    let selected_symbols = ["069500", "102110", "114260"];
    let mut tx = worker.begin().await?;
    queue.lock_claim_in(&mut tx, &claim).await?;
    let allowed: bool = sqlx::query_scalar("SELECT public.lock_owner_beta_daily_run_gate($1)")
        .bind(run_id)
        .fetch_one(&mut *tx)
        .await?;
    assert!(allowed);
    for symbol in market_data::KR_ETF_CORE_SYMBOLS {
        let rank = selected_symbols
            .iter()
            .position(|selected| *selected == symbol)
            .map(|index| index as i32 + 1);
        let selected = rank.is_some();
        let weight = if selected { "0.333300" } else { "0.000000" };
        let reason = if selected {
            "SELECTED_TOP_N"
        } else {
            "NOT_SELECTED_BEYOND_TOP_N"
        };
        sqlx::query(
            "INSERT INTO owner_beta_recommendation_items(\
               recommendation_run_id,owner_user_id,instrument_id,rank,target_weight,reason_codes,\
               factors_json,excluded,exclusion_reason\
             ) VALUES($1,$2,$3,$4,$5::numeric,$6,'{}',$7,$8)",
        )
        .bind(run_id)
        .bind(h.owner.user_id)
        .bind(format!("{symbol}.KRX"))
        .bind(rank)
        .bind(weight)
        .bind(serde_json::json!([reason]))
        .bind(!selected)
        .bind((!selected).then_some(reason))
        .execute(&mut *tx)
        .await?;
    }
    sqlx::query(
        "UPDATE owner_beta_recommendation_runs \
         SET status='SUCCEEDED',factor_snapshot_sha256=$2,target_snapshot_sha256=$3,\
             cash_weight=$4::numeric,error_code=NULL WHERE id=$1",
    )
    .bind(run_id)
    .bind(format!("sha256:{}", "7".repeat(64)))
    .bind(format!("sha256:{}", "8".repeat(64)))
    .bind("0.000100")
    .execute(&mut *tx)
    .await?;
    let settled = queue.settle_success_in(&mut tx, &claim).await?;
    assert!(
        matches!(settled, job_queue::SettleResult::Committed(job) if job.status == JobStatus::Succeeded)
    );
    tx.commit().await?;
    Ok(run_id)
}

#[tokio::test]
async fn real_pg16_v2_check_current_accepts_multi_etf_relative_momentum_and_rejects_v1() {
    owner_beta_daily_support::run(
        "vts_signal_v2_check_current",
        DailyProcessMode::OwnerOnly,
        |h| async move {
            let server_version: String = sqlx::query_scalar("SHOW server_version")
                .fetch_one(&h.owner_pool)
                .await?;
            assert!(
                server_version.starts_with("16."),
                "integration DB must be PostgreSQL 16"
            );
            let migration_count: i64 =
                sqlx::query_scalar("SELECT count(*) FROM public._sqlx_migrations WHERE success")
                    .fetch_one(&h.owner_pool)
                    .await?;
            assert!(
                migration_count >= 76,
                "integration DB has current migrations"
            );

            h.seed_shared(
                "INSERT INTO strategies(id,display_name,description,risk_description,state) \
                 VALUES('relative_momentum','Relative Momentum','top ETF momentum','momentum risk','Validated') \
                 ON CONFLICT(id) DO NOTHING",
            )
            .await;
            h.seed_shared(
                "INSERT INTO strategy_versions(id,strategy_id,version,required_factors,min_lookback,supported_market,cadence) \
                 VALUES(gen_random_uuid(),'relative_momentum','1.0.0','[\"momentum\"]'::jsonb,12,'KRX','daily') \
                 ON CONFLICT(strategy_id,version) DO NOTHING",
            )
            .await;
            h.seed_shared(
                "INSERT INTO strategy_parameter_schemas(id,strategy_id,version,schema_json) \
                 VALUES(gen_random_uuid(),'relative_momentum','1.0.0', \
                   '{\"type\":\"object\",\"properties\":{\"lookback_months\":{\"type\":\"integer\",\"minimum\":1,\"maximum\":120},\"top_n\":{\"type\":\"integer\",\"minimum\":2,\"maximum\":11}},\"additionalProperties\":false,\"required\":[\"lookback_months\",\"top_n\"]}'::jsonb) \
                 ON CONFLICT(strategy_id,version) DO NOTHING",
            )
            .await;

            let response = h
                .post(
                    "/api/v1/strategies/relative_momentum/configs",
                    Some(&h.owner),
                    true,
                    serde_json::json!({
                        "strategy_version": "1.0.0",
                        "config": {"lookback_months": 12, "top_n": 3},
                        "is_active": true,
                        "owner_beta_daily_enabled": true
                    }),
                )
                .await;
            assert_eq!(response.status(), StatusCode::CREATED);
            let config_body = common::Harness::body_json(response).await;
            let config_id = config_body["id"]
                .as_str()
                .expect("created strategy config id")
                .parse::<uuid::Uuid>()?;

            let as_of = owner_beta_daily_support::ready_input(&h).await?;
            let (worker, queue, reserved_run) = owner_beta_daily_support::reserve(&h).await?;
            let run_id =
                publish_relative_momentum_fixture(&h, &worker, &queue, reserved_run).await?;

            let config_root = tempfile::tempdir()?;
            #[cfg(unix)]
            fs::set_permissions(config_root.path(), fs::Permissions::from_mode(0o700))?;
            let (config_path, config_sha256) =
                write_daily_process_config(&h, config_root.path()).await?;

            let policy_sha256: String = sqlx::query_scalar(
                "SELECT policy_sha256 FROM owner_beta_daily_control \
                 WHERE owner_user_id=$1 AND id='etf11'",
            )
            .bind(h.owner.user_id)
            .fetch_one(&h.owner_pool)
            .await?;
            let repository =
                api_server::repos::owner_beta::OwnerBetaRecommendationRepo::new(h.app_pool.clone());
            let calendar = repository
                .read_vts_signal_calendar(&h.owner.actor(), &policy_sha256, as_of)
                .await?;
            let seoul = chrono::FixedOffset::east_opt(9 * 60 * 60).expect("Seoul offset");
            let local = calendar.observed_at.with_timezone(&seoul);
            let cutoff = NaiveTime::from_hms_opt(16, 30, 0).expect("calendar cutoff");
            let expected_execution_date = as_of.succ_opt().expect("next session date");
            assert_eq!(calendar.execution_date, expected_execution_date);

            let v2 =
                check_current_command(&h, &config_path, &config_sha256, config_id, "v2", run_id);
            let after_check = repository
                .read_vts_signal_calendar(&h.owner.actor(), &policy_sha256, as_of)
                .await?;
            let after_local = after_check.observed_at.with_timezone(&seoul);
            let cutoff_crossed = calendar.today != after_check.today
                || (local.time() < cutoff && after_local.time() >= cutoff);
            if calendar.execution_date == calendar.today
                && local.time() < cutoff
                && !cutoff_crossed
            {
                assert!(v2.status.success(), "v2 check-current failed: {v2:?}");
                assert!(v2.stdout.is_empty());
                assert!(v2.stderr.is_empty());
            } else if cutoff_crossed {
                assert!(
                    v2.status.success()
                        || (v2.status.code() == Some(1)
                            && v2.stdout.is_empty()
                            && v2.stderr == b"VTS_SIGNAL_UNAVAILABLE\n"),
                    "cutoff-crossing check has an invalid result: {v2:?}"
                );
            } else {
                assert_eq!(v2.status.code(), Some(1));
                assert!(v2.stdout.is_empty());
                assert_eq!(v2.stderr, b"VTS_SIGNAL_UNAVAILABLE\n");
            }

            let v1 =
                check_current_command(&h, &config_path, &config_sha256, config_id, "v1", run_id);
            assert_eq!(v1.status.code(), Some(1));
            assert!(v1.stdout.is_empty());
            assert_eq!(v1.stderr, b"VTS_SIGNAL_UNAVAILABLE\n");

            let wrong_run = uuid::Uuid::new_v4();
            let wrong =
                check_current_command(&h, &config_path, &config_sha256, config_id, "v2", wrong_run);
            assert_eq!(wrong.status.code(), Some(1));
            assert!(wrong.stdout.is_empty());
            assert_eq!(wrong.stderr, b"VTS_SIGNAL_UNAVAILABLE\n");

            drop(queue);
            worker.close().await;
            Ok(())
        },
    )
    .await;
}

#[tokio::test]
/// Full schema-v2 replay calls `approve_historical_price_only_artifact`, which enforces the compiled-in V3 base SHA-256 pin.
/// This test remains for Owner-mounted V3 artifacts and sealed Daily-chain environments.
async fn real_pg16_sealed_chain_emits_multi_etf_positive_v2_and_passes_vts_parser() {
    let names = [
        "VTS_STRATEGY_SIGNAL_V2_TEST_DATABASE_URL",
        "VTS_STRATEGY_SIGNAL_V2_TEST_OWNER_USER_ID",
        "VTS_STRATEGY_SIGNAL_V2_TEST_STRATEGY_CONFIG_ID",
        "VTS_STRATEGY_SIGNAL_V2_TEST_DAILY_CONFIG_FILE",
        "VTS_STRATEGY_SIGNAL_V2_TEST_DAILY_CONFIG_SHA256",
        "VTS_STRATEGY_SIGNAL_V2_TEST_PUBLISHED_RUN_ID",
    ];
    let Some(values) = names
        .iter()
        .map(|name| required(name))
        .collect::<Option<Vec<_>>>()
    else {
        eprintln!(
            "SKIP: isolated PG16 and sealed Daily-chain fixture variables are not configured"
        );
        return;
    };
    let [
        database_url,
        owner_id,
        config_id,
        daily_config,
        daily_config_sha,
        run_id,
    ] = values.as_slice()
    else {
        panic!("fixture variable set is invalid");
    };
    let owner_id = uuid::Uuid::parse_str(owner_id).expect("fixture Owner UUID is valid");
    let config_id = uuid::Uuid::parse_str(config_id).expect("fixture strategy UUID is valid");
    let run_id = uuid::Uuid::parse_str(run_id).expect("fixture publication UUID is valid");

    let options = database_url
        .parse::<PgConnectOptions>()
        .unwrap_or_else(|_| panic!("fixture database URL parses"))
        .log_statements(tracing::log::LevelFilter::Off);
    let pool = PgPoolOptions::new()
        .max_connections(1)
        .connect_with(options)
        .await
        .unwrap_or_else(|_| panic!("isolated fixture PostgreSQL is reachable"));
    let version: String = sqlx::query_scalar("SHOW server_version")
        .fetch_one(&pool)
        .await
        .expect("fixture PostgreSQL version is readable");
    assert!(version.starts_with("16."), "fixture must use PostgreSQL 16");
    let migrations: i64 =
        sqlx::query_scalar("SELECT count(*) FROM public._sqlx_migrations WHERE success")
            .fetch_one(&pool)
            .await
            .expect("fixture migration ledger is readable");
    assert!(
        migrations >= 76,
        "fixture must include the current migrations"
    );
    pool.close().await;

    let mut signal = Command::new(SIGNAL_BIN)
        .args(["--schema", "v2"])
        .env_clear()
        .env("DATABASE_URL", database_url)
        .env("VTS_STRATEGY_SIGNAL_OWNER_USER_ID", owner_id.to_string())
        .env(
            "VTS_STRATEGY_SIGNAL_STRATEGY_CONFIG_ID",
            config_id.to_string(),
        )
        .env("PRICE_BETA_DAILY_CONFIG_FILE", daily_config)
        .env("PRICE_BETA_DAILY_CONFIG_SHA256", daily_config_sha)
        .env("OWNER_BETA_ACCESS_MODE", "owner_only")
        .env("OWNER_BETA_PRICE_INPUT_MODE", "sealed_v1")
        .env("OWNER_BETA_DAILY_MODE", "owner_only")
        .env("PRICE_BETA_DAILY_MODE", "owner_only")
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .expect("compiled vts-strategy-signal binary starts");
    let mut signal_stdout = Vec::new();
    signal
        .stdout
        .take()
        .expect("signal stdout is captured")
        .read_to_end(&mut signal_stdout)
        .expect("signal stdout is captured without displaying it");
    let status = signal.wait().expect("vts-strategy-signal child is reaped");
    assert!(
        status.success(),
        "schema v2 binary signal execution succeeds"
    );

    let wire: Value =
        serde_json::from_slice(&signal_stdout).expect("schema v2 binary emits one JSON signal");
    assert_eq!(wire["schema"], "lagrange-vts-strategy-signal-v2");
    assert_eq!(wire["strategy_config_id"], config_id.to_string());
    assert_eq!(wire["published_run_id"], run_id.to_string());
    assert_eq!(wire["strategy_id"], "relative_momentum");
    let targets = wire["targets"]
        .as_array()
        .expect("ETF11 targets are an array");
    assert_eq!(targets.len(), 11);
    let positive = targets
        .iter()
        .filter(|target| {
            target["weight"]
                .as_str()
                .and_then(weight_ppm)
                .is_some_and(|weight| weight > 0)
        })
        .count();
    assert!(
        positive >= 2,
        "fixture publication has multi-ETF positive weights"
    );
    let invested_ppm: i64 = targets
        .iter()
        .map(|target| {
            weight_ppm(target["weight"].as_str().expect("target weight is text"))
                .expect("target weight uses six decimal places")
        })
        .sum();
    let cash_ppm = weight_ppm(wire["cash_weight"].as_str().expect("cash weight is text"))
        .expect("cash weight uses six decimal places");
    assert_eq!(invested_ppm + cash_ppm, 1_000_000);

    let vts_repo = required("VTS_STRATEGY_SIGNAL_V2_TEST_VTS_REPO")
        .unwrap_or_else(|| DEFAULT_VTS_REPO.to_owned());
    let parser_module = PathBuf::from(&vts_repo).join("vts/auto_signal.py");
    assert!(
        parser_module.is_file(),
        "cross-repository VTS parser is present"
    );

    let mut parser = Command::new("python3")
        .arg("-c")
        .arg("import sys; sys.path.insert(0, sys.argv[1]); from vts.auto_signal import parse_portfolio_signal; parse_portfolio_signal(sys.stdin.buffer.read()); print('VTS_PARSE_PORTFOLIO_SIGNAL_PASS')")
        .arg(&vts_repo)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .expect("cross-repository portfolio parser starts");
    parser
        .stdin
        .take()
        .expect("parser stdin is available")
        .write_all(&signal_stdout)
        .expect("captured signal bytes are sent only to the parser");
    let parsed = parser
        .wait_with_output()
        .expect("cross-repository parser is reaped");
    assert!(
        parsed.status.success(),
        "cross-repository VTS parser accepts the signal"
    );
    assert_eq!(parsed.stdout, b"VTS_PARSE_PORTFOLIO_SIGNAL_PASS\n");

    let current = Command::new(SIGNAL_BIN)
        .args(["--schema", "v2", "--check-current", &run_id.to_string()])
        .env_clear()
        .env("DATABASE_URL", database_url)
        .env("VTS_STRATEGY_SIGNAL_OWNER_USER_ID", owner_id.to_string())
        .env(
            "VTS_STRATEGY_SIGNAL_STRATEGY_CONFIG_ID",
            config_id.to_string(),
        )
        .env("PRICE_BETA_DAILY_CONFIG_FILE", daily_config)
        .env("PRICE_BETA_DAILY_CONFIG_SHA256", daily_config_sha)
        .env("OWNER_BETA_ACCESS_MODE", "owner_only")
        .env("OWNER_BETA_PRICE_INPUT_MODE", "sealed_v1")
        .env("OWNER_BETA_DAILY_MODE", "owner_only")
        .env("PRICE_BETA_DAILY_MODE", "owner_only")
        .output()
        .expect("compiled vts-strategy-signal current-publication check starts");
    assert!(
        current.status.success(),
        "schema v2 check-current accepts the publication"
    );
    assert!(
        current.stdout.is_empty(),
        "check-current emits no signal payload"
    );
}

//! End-to-end binary check for an isolated PG16 fixture with an admitted
//! historical V3 artifact and sealed Daily chain. Fixture paths and database
//! settings stay outside the repository because their contents include prices.
use serde_json::Value;
use sqlx::{
    ConnectOptions,
    postgres::{PgConnectOptions, PgPoolOptions},
};
use std::{
    io::{Read, Write},
    path::PathBuf,
    process::{Command, Stdio},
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

#[tokio::test]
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

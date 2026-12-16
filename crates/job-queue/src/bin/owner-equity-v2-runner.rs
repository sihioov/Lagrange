//! Production queue daemon for owner-managed equity universe V2.

use std::collections::{BTreeMap, BTreeSet};
use std::ffi::OsString;
use std::future::Future;
use std::io::Write;
use std::path::{Component, Path, PathBuf};
use std::process::ExitCode;
use std::sync::Arc;
use std::time::{Duration, Instant};

use chrono::{DateTime, FixedOffset, NaiveDate, Utc};
use collectors::intraday_quotes::{
    INTRADAY_SESSION_WINDOWS_SOURCE_ENV, IntradaySessionWindowContract, IntradaySessionWindowSource,
};
use domain::{BatchId, CodeCommit, ContentHash, InstrumentId, OwnerEquityGeneration, TradingDate};
use job_queue::owner_equity_v2::{
    IntradayProducer, IntradayProducerConfig, MarketStreamRuntimeExit,
    OwnerEquityPinnedCorrectionOutcome, OwnerEquityPinnedCorrectionRequest, OwnerEquityRunOutcome,
    OwnerEquityRunnerConfig, OwnerEquityRuntimeLimits, OwnerEquityScheduleError,
    OwnerEquitySchedulePins, OwnerIntradayQuoteRepository, OwnerMarketStreamRuntime,
    OwnerMarketStreamRuntimeConfig, ProductionOwnerEquityAdapter,
    apply_pinned_owner_equity_correction, eligible_schedule_date, recover_owner_equity_claims,
    run_owner_equity_daily_cycle, run_owner_equity_runner_once, run_owner_equity_schedule_cycle,
};
use job_queue::{JobQueue, QueueConfig};
use kis_client::clock::Clock;
use kis_client::live_transport::LiveTransport;
use kis_client::secret::SystemCredentialSource;
use kis_client::token_issuer::KisTokenIssuer;
use kis_client::{
    BucketKey, CoordinatedReadAuth, CredentialRef, IntradayQuoteTransport, IntradayQuotesMode,
    KisMarketDataClient, ProductionReadCoordination, Quota, RateLimiter, ReadCoordinationMode,
    ReadCredentialSnapshot, SystemClock, TokenIssuer, TokenManager, TokioSleeper,
};
use market_data::owner_equity_v2::{
    DAILY_BARS_PATH, DAILY_BARS_TR_ID, OwnerEquityBarField, OwnerEquityCaptureKind,
    OwnerEquityOverlapConflict, REFERENCE_PATH, REFERENCE_TR_ID,
};
use serde::{Deserialize, Serialize};
use serde_json::json;
use sqlx::postgres::{PgConnectOptions, PgPoolOptions};
use tokio::sync::watch;

const DEFAULT_POLL: Duration = Duration::from_secs(2);
const DEFAULT_RECOVERY: Duration = Duration::from_secs(30);
const DEFAULT_HEARTBEAT: Duration = Duration::from_secs(10);
const DEFAULT_LEASE: Duration = Duration::from_secs(60);
const DEFAULT_BACKOFF: Duration = Duration::from_secs(30);
const DEFAULT_WORK_TIMEOUT: Duration = Duration::from_secs(900);
const DEFAULT_HEALTH_MAX_AGE: Duration = Duration::from_secs(180);
const DAILY_PUBLICATION_POLL: Duration = Duration::from_secs(60);
const KIS_HTTP_TIMEOUT: Duration = Duration::from_secs(30);

type LiveReader = KisMarketDataClient<LiveTransport, TokioSleeper, SystemCredentialSource>;

#[derive(Debug, Clone, PartialEq, Eq)]
struct CorrectGenerationArgs {
    owner_user_id: uuid::Uuid,
    membership_id: uuid::Uuid,
    instrument_id: InstrumentId,
    prior_generation: u64,
    prior_artifact_manifest_sha256: ContentHash,
    raw_capture_kind: OwnerEquityCaptureKind,
    raw_requested_start: TradingDate,
    raw_requested_end: TradingDate,
    raw_batch_id: BatchId,
    raw_manifest_sha256: ContentHash,
    batch_json_sha256: ContentHash,
    raw_file_hashes: BTreeMap<String, ContentHash>,
    capture_code_commit: CodeCommit,
    capture_entitlement_reference: Option<String>,
    capture_entitlement_sha256: Option<ContentHash>,
    target_through: TradingDate,
    authorized_conflicts: Vec<OwnerEquityOverlapConflict>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum Mode {
    Daemon,
    Once,
    Healthcheck,
    CorrectGeneration(Box<CorrectGenerationArgs>),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Environment {
    Development,
    Qa,
    Production,
}

fn system_env_var_os(name: &str) -> Option<OsString> {
    std::env::var_os(name)
}

impl Environment {
    fn read() -> Result<Self, ConfigError> {
        Self::read_with(system_env_var_os)
    }

    fn read_with(env: impl Fn(&str) -> Option<OsString>) -> Result<Self, ConfigError> {
        match env("APP_ENV")
            .and_then(|value| value.into_string().ok())
            .as_deref()
        {
            Some("development") => Ok(Self::Development),
            Some("qa") => Ok(Self::Qa),
            Some("production") => Ok(Self::Production),
            _ => Err(ConfigError::Invalid),
        }
    }

    const fn production(self) -> bool {
        matches!(self, Self::Production)
    }
}

#[derive(Debug, Clone)]
struct CorrectGenerationConfig {
    production: bool,
    raw_root: PathBuf,
    artifact_root: PathBuf,
    request: OwnerEquityPinnedCorrectionRequest,
}

enum StartupConfig {
    Runner(Box<Config>),
    CorrectGeneration(Box<CorrectGenerationConfig>),
}

#[derive(Debug, Clone)]
struct Config {
    mode: Mode,
    intraday_mode: IntradayQuotesMode,
    intraday_transport: IntradayQuoteTransport,
    read_coordination: Option<ProductionReadCoordination>,
    market_ws_pins: Option<MarketWsStartupPins>,
    session_window_source: IntradaySessionWindowSource,
    production: bool,
    raw_root: PathBuf,
    artifact_root: PathBuf,
    app_key_file: PathBuf,
    app_secret_file: PathBuf,
    health_path: Option<PathBuf>,
    worker_id: String,
    poll: Duration,
    recovery: Duration,
    heartbeat: Duration,
    lease: Duration,
    backoff: Duration,
    work_timeout: Duration,
    health_max_age: Duration,
    limits: OwnerEquityRuntimeLimits,
    schedule_pins: Option<OwnerEquitySchedulePins>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum ConfigError {
    Invalid,
}

fn valid_entitlement_reference(value: &str) -> bool {
    !value.trim().is_empty() && value.len() <= 512 && !value.chars().any(char::is_control)
}

fn canonical_krx_instrument(value: &str) -> Result<InstrumentId, ConfigError> {
    if value.len() != 10
        || !value.ends_with(".KRX")
        || !value.as_bytes()[..6]
            .iter()
            .all(|byte| byte.is_ascii_digit())
    {
        return Err(ConfigError::Invalid);
    }
    InstrumentId::parse(value).map_err(|_| ConfigError::Invalid)
}

fn set_once<T>(slot: &mut Option<T>, value: T) -> Result<(), ConfigError> {
    if slot.replace(value).is_some() {
        Err(ConfigError::Invalid)
    } else {
        Ok(())
    }
}

fn parse_raw_file_hash(value: &str) -> Result<(String, ContentHash), ConfigError> {
    let (file_name, hash_str) = value.split_once('=').ok_or(ConfigError::Invalid)?;
    if file_name.is_empty()
        || file_name == "."
        || file_name == ".."
        || file_name.contains(['/', '\\'])
        || file_name.chars().any(char::is_control)
    {
        return Err(ConfigError::Invalid);
    }
    let hash = ContentHash::parse(hash_str).map_err(|_| ConfigError::Invalid)?;
    Ok((file_name.to_owned(), hash))
}

fn parse_allow_conflict(value: &str) -> Result<OwnerEquityOverlapConflict, ConfigError> {
    let (date_str, fields_str) = value.split_once(':').ok_or(ConfigError::Invalid)?;
    if fields_str.is_empty() {
        return Err(ConfigError::Invalid);
    }
    let session_date = TradingDate::parse(date_str).map_err(|_| ConfigError::Invalid)?;
    let mut unique_fields = BTreeSet::new();
    for field_name in fields_str.split(',') {
        let field = OwnerEquityBarField::parse_name(field_name).ok_or(ConfigError::Invalid)?;
        if !unique_fields.insert(field) {
            return Err(ConfigError::Invalid);
        }
    }
    if unique_fields.is_empty() {
        return Err(ConfigError::Invalid);
    }
    Ok(OwnerEquityOverlapConflict {
        session_date,
        changed_fields: unique_fields.into_iter().collect(),
    })
}

fn parse_correct_generation_args(rest: &[OsString]) -> Result<CorrectGenerationArgs, ConfigError> {
    let mut owner_user_id: Option<uuid::Uuid> = None;
    let mut membership_id: Option<uuid::Uuid> = None;
    let mut instrument_id: Option<InstrumentId> = None;
    let mut prior_generation: Option<u64> = None;
    let mut prior_artifact_manifest_sha256: Option<ContentHash> = None;
    let mut raw_capture_kind: Option<OwnerEquityCaptureKind> = None;
    let mut raw_requested_start: Option<TradingDate> = None;
    let mut raw_requested_end: Option<TradingDate> = None;
    let mut raw_batch_id: Option<BatchId> = None;
    let mut raw_manifest_sha256: Option<ContentHash> = None;
    let mut batch_json_sha256: Option<ContentHash> = None;
    let mut raw_file_hashes: BTreeMap<String, ContentHash> = BTreeMap::new();
    let mut capture_code_commit: Option<CodeCommit> = None;
    let mut capture_entitlement_reference: Option<String> = None;
    let mut capture_entitlement_sha256: Option<ContentHash> = None;
    let mut target_through: Option<TradingDate> = None;
    let mut authorized_conflicts_by_date: BTreeMap<TradingDate, Vec<OwnerEquityBarField>> =
        BTreeMap::new();

    let mut index = 0usize;
    while index < rest.len() {
        let token = rest[index].to_str().ok_or(ConfigError::Invalid)?;
        if !token.starts_with("--") {
            return Err(ConfigError::Invalid);
        }
        let (flag, value) = if let Some((flag, value)) = token.split_once('=') {
            index += 1;
            (flag, value)
        } else {
            let value = rest
                .get(index + 1)
                .and_then(|item| item.to_str())
                .ok_or(ConfigError::Invalid)?;
            if value.starts_with("--") {
                return Err(ConfigError::Invalid);
            }
            index += 2;
            (token, value)
        };
        if value.is_empty() {
            return Err(ConfigError::Invalid);
        }
        match flag {
            "--owner-user-id" => {
                let parsed = uuid::Uuid::parse_str(value)
                    .ok()
                    .filter(|id| !id.is_nil())
                    .ok_or(ConfigError::Invalid)?;
                set_once(&mut owner_user_id, parsed)?;
            }
            "--membership-id" => {
                let parsed = uuid::Uuid::parse_str(value)
                    .ok()
                    .filter(|id| !id.is_nil())
                    .ok_or(ConfigError::Invalid)?;
                set_once(&mut membership_id, parsed)?;
            }
            "--instrument-id" => {
                set_once(&mut instrument_id, canonical_krx_instrument(value)?)?;
            }
            "--prior-generation" => {
                let parsed = value.parse::<u64>().map_err(|_| ConfigError::Invalid)?;
                OwnerEquityGeneration::new(parsed).map_err(|_| ConfigError::Invalid)?;
                set_once(&mut prior_generation, parsed)?;
            }
            "--prior-artifact-manifest-sha256" => {
                let parsed = ContentHash::parse(value).map_err(|_| ConfigError::Invalid)?;
                set_once(&mut prior_artifact_manifest_sha256, parsed)?;
            }
            "--raw-capture-kind" => {
                let parsed = match value {
                    "initial" => OwnerEquityCaptureKind::Initial,
                    "incremental" => OwnerEquityCaptureKind::Incremental,
                    _ => return Err(ConfigError::Invalid),
                };
                set_once(&mut raw_capture_kind, parsed)?;
            }
            "--raw-requested-start" => {
                let parsed = TradingDate::parse(value).map_err(|_| ConfigError::Invalid)?;
                set_once(&mut raw_requested_start, parsed)?;
            }
            "--raw-requested-end" => {
                let parsed = TradingDate::parse(value).map_err(|_| ConfigError::Invalid)?;
                set_once(&mut raw_requested_end, parsed)?;
            }
            "--raw-batch-id" => {
                let parsed = value
                    .parse::<BatchId>()
                    .ok()
                    .filter(|id| !id.as_uuid().is_nil())
                    .ok_or(ConfigError::Invalid)?;
                set_once(&mut raw_batch_id, parsed)?;
            }
            "--raw-manifest-sha256" => {
                let parsed = ContentHash::parse(value).map_err(|_| ConfigError::Invalid)?;
                set_once(&mut raw_manifest_sha256, parsed)?;
            }
            "--batch-json-sha256" => {
                let parsed = ContentHash::parse(value).map_err(|_| ConfigError::Invalid)?;
                set_once(&mut batch_json_sha256, parsed)?;
            }
            "--raw-file-sha256" => {
                let (file_name, hash) = parse_raw_file_hash(value)?;
                if raw_file_hashes.insert(file_name, hash).is_some() {
                    return Err(ConfigError::Invalid);
                }
            }
            "--capture-code-commit" => {
                let parsed = CodeCommit::parse(value).map_err(|_| ConfigError::Invalid)?;
                set_once(&mut capture_code_commit, parsed)?;
            }
            "--capture-entitlement-reference" => {
                if !valid_entitlement_reference(value) {
                    return Err(ConfigError::Invalid);
                }
                set_once(&mut capture_entitlement_reference, value.to_owned())?;
            }
            "--capture-entitlement-sha256" => {
                let parsed = ContentHash::parse(value).map_err(|_| ConfigError::Invalid)?;
                set_once(&mut capture_entitlement_sha256, parsed)?;
            }
            "--target-through" => {
                let parsed = TradingDate::parse(value).map_err(|_| ConfigError::Invalid)?;
                set_once(&mut target_through, parsed)?;
            }
            "--allow-conflict" => {
                let conflict = parse_allow_conflict(value)?;
                if authorized_conflicts_by_date
                    .insert(conflict.session_date, conflict.changed_fields)
                    .is_some()
                {
                    return Err(ConfigError::Invalid);
                }
            }
            _ => return Err(ConfigError::Invalid),
        }
    }

    let raw_requested_start = raw_requested_start.ok_or(ConfigError::Invalid)?;
    let raw_requested_end = raw_requested_end.ok_or(ConfigError::Invalid)?;
    let target_through = target_through.ok_or(ConfigError::Invalid)?;
    if raw_requested_end < raw_requested_start
        || target_through < raw_requested_start
        || target_through > raw_requested_end
        || raw_file_hashes.len() < 2
    {
        return Err(ConfigError::Invalid);
    }

    let authorized_conflicts = authorized_conflicts_by_date
        .into_iter()
        .map(
            |(session_date, changed_fields)| OwnerEquityOverlapConflict {
                session_date,
                changed_fields,
            },
        )
        .collect();

    Ok(CorrectGenerationArgs {
        owner_user_id: owner_user_id.ok_or(ConfigError::Invalid)?,
        membership_id: membership_id.ok_or(ConfigError::Invalid)?,
        instrument_id: instrument_id.ok_or(ConfigError::Invalid)?,
        prior_generation: prior_generation.ok_or(ConfigError::Invalid)?,
        prior_artifact_manifest_sha256: prior_artifact_manifest_sha256
            .ok_or(ConfigError::Invalid)?,
        raw_capture_kind: raw_capture_kind.unwrap_or(OwnerEquityCaptureKind::Incremental),
        raw_requested_start,
        raw_requested_end,
        raw_batch_id: raw_batch_id.ok_or(ConfigError::Invalid)?,
        raw_manifest_sha256: raw_manifest_sha256.ok_or(ConfigError::Invalid)?,
        batch_json_sha256: batch_json_sha256.ok_or(ConfigError::Invalid)?,
        raw_file_hashes,
        capture_code_commit: capture_code_commit.ok_or(ConfigError::Invalid)?,
        capture_entitlement_reference,
        capture_entitlement_sha256,
        target_through,
        authorized_conflicts,
    })
}

fn parse_args_from(values: Vec<OsString>) -> Result<Mode, ConfigError> {
    let values = values.into_iter().skip(1).collect::<Vec<_>>();
    match values.as_slice() {
        [] => Ok(Mode::Daemon),
        [mode] if mode == "--once" => Ok(Mode::Once),
        [mode] if mode == "healthcheck" => Ok(Mode::Healthcheck),
        [mode, rest @ ..] if mode == "correct-generation" => {
            parse_correct_generation_args(rest).map(|args| Mode::CorrectGeneration(Box::new(args)))
        }
        _ => Err(ConfigError::Invalid),
    }
}

fn should_start_intraday(mode: &Mode, intraday_mode: IntradayQuotesMode) -> bool {
    matches!(mode, Mode::Daemon) && intraday_mode == IntradayQuotesMode::OwnerOnly
}

fn effective_intraday_mode(mode: &Mode, configured: IntradayQuotesMode) -> IntradayQuotesMode {
    if matches!(mode, Mode::Daemon) {
        configured
    } else {
        IntradayQuotesMode::Disabled
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum IntradayQuoteStartup {
    Disabled,
    Unavailable(collectors::intraday_quotes::IntradaySessionWindowError),
    Ready(Arc<IntradaySessionWindowContract>),
}

fn prepare_intraday_quote_startup<F>(
    mode: &Mode,
    intraday_mode: IntradayQuotesMode,
    load_windows: F,
) -> IntradayQuoteStartup
where
    F: FnOnce() -> Result<
        IntradaySessionWindowContract,
        collectors::intraday_quotes::IntradaySessionWindowError,
    >,
{
    if !should_start_intraday(mode, intraday_mode) {
        return IntradayQuoteStartup::Disabled;
    }
    match load_windows() {
        Ok(windows) => IntradayQuoteStartup::Ready(Arc::new(windows)),
        Err(error) => IntradayQuoteStartup::Unavailable(error),
    }
}

async fn run_intraday_quote_startup<
    LoadWindows,
    StartQuote,
    ContinueEod,
    QuoteTask,
    EodFuture,
    EodResult,
>(
    mode: &Mode,
    intraday_mode: IntradayQuotesMode,
    load_windows: LoadWindows,
    start_quote: StartQuote,
    continue_eod: ContinueEod,
) -> EodResult
where
    LoadWindows: FnOnce() -> Result<
        IntradaySessionWindowContract,
        collectors::intraday_quotes::IntradaySessionWindowError,
    >,
    StartQuote: FnOnce(Arc<IntradaySessionWindowContract>) -> Option<QuoteTask>,
    ContinueEod: FnOnce(Option<QuoteTask>) -> EodFuture,
    EodFuture: Future<Output = EodResult>,
{
    let intraday_task = match prepare_intraday_quote_startup(mode, intraday_mode, load_windows) {
        IntradayQuoteStartup::Ready(windows) => start_quote(windows),
        IntradayQuoteStartup::Unavailable(_) => {
            eprintln!(
                "{}",
                json!({
                    "event":"owner_equity_v2_intraday",
                    "code":"SESSION_WINDOWS_UNAVAILABLE"
                })
            );
            None
        }
        IntradayQuoteStartup::Disabled => None,
    };
    continue_eod(intraday_task).await
}

fn positive_duration(name: &str, default: Duration) -> Result<Duration, ConfigError> {
    let seconds = optional_u64(name)?.unwrap_or(default.as_secs());
    if seconds == 0 {
        Err(ConfigError::Invalid)
    } else {
        Ok(Duration::from_secs(seconds))
    }
}

fn optional_u64(name: &str) -> Result<Option<u64>, ConfigError> {
    match std::env::var(name) {
        Ok(value) => value.parse().map(Some).map_err(|_| ConfigError::Invalid),
        Err(std::env::VarError::NotPresent) => Ok(None),
        Err(std::env::VarError::NotUnicode(_)) => Err(ConfigError::Invalid),
    }
}

fn required_path(name: &str) -> Result<PathBuf, ConfigError> {
    required_path_with(&system_env_var_os, name)
}

fn required_path_with(
    env: &impl Fn(&str) -> Option<OsString>,
    name: &str,
) -> Result<PathBuf, ConfigError> {
    env(name)
        .filter(|value| !value.is_empty())
        .map(PathBuf::from)
        .ok_or(ConfigError::Invalid)
}

fn required_string(name: &str) -> Result<String, ConfigError> {
    required_string_with(&system_env_var_os, name)
}

fn required_string_with(
    env: &impl Fn(&str) -> Option<OsString>,
    name: &str,
) -> Result<String, ConfigError> {
    env(name)
        .and_then(|value| value.into_string().ok())
        .filter(|value| !value.is_empty())
        .ok_or(ConfigError::Invalid)
}

fn intraday_session_window_source() -> Result<IntradaySessionWindowSource, ConfigError> {
    let value = std::env::var_os(INTRADAY_SESSION_WINDOWS_SOURCE_ENV)
        .map(|value| value.into_string().map_err(|_| ConfigError::Invalid))
        .transpose()?;
    IntradaySessionWindowSource::from_optional_str(value.as_deref())
        .map_err(|_| ConfigError::Invalid)
}

fn valid_root(path: &Path, production: bool) -> bool {
    (!production || path.is_absolute())
        && path != Path::new("/")
        && !path
            .components()
            .any(|component| matches!(component, Component::ParentDir | Component::CurDir))
        && std::fs::symlink_metadata(path)
            .map(|metadata| {
                if !metadata.is_dir() || metadata.file_type().is_symlink() {
                    return false;
                }
                #[cfg(unix)]
                {
                    use std::os::unix::fs::MetadataExt;
                    if metadata.uid() != unsafe { libc::geteuid() } || metadata.mode() & 0o022 != 0
                    {
                        return false;
                    }
                }
                path.canonicalize().is_ok_and(|canonical| canonical == path)
            })
            .unwrap_or(false)
}

fn valid_secret_reference(path: &Path, production: bool) -> bool {
    (!production || path.is_absolute())
        && path != Path::new("/")
        && !path
            .components()
            .any(|component| matches!(component, Component::ParentDir | Component::CurDir))
        && std::fs::symlink_metadata(path)
            .map(|metadata| metadata.is_file() && !metadata.file_type().is_symlink())
            .unwrap_or(false)
}

fn valid_worker_id(value: &str) -> bool {
    !value.is_empty()
        && value.len() <= 128
        && value
            .bytes()
            .all(|byte| byte.is_ascii_alphanumeric() || matches!(byte, b'.' | b'_' | b'-'))
}

fn reject_forbidden_environment() -> Result<(), ConfigError> {
    reject_forbidden_environment_with(system_env_var_os)
}

fn reject_forbidden_environment_with(
    env: impl Fn(&str) -> Option<OsString>,
) -> Result<(), ConfigError> {
    const FORBIDDEN: &[&str] = &[
        "KIS_APP_KEY",
        "KIS_APP_SECRET",
        "DB_PASSWORD",
        concat!("CA", "NO"),
        concat!("ACNT_", "PRDT_CD"),
        concat!("KIS_", "ACCOUNT_REF"),
    ];
    if FORBIDDEN.iter().any(|name| env(name).is_some()) {
        Err(ConfigError::Invalid)
    } else {
        Ok(())
    }
}

fn load_correct_generation_config_with(
    args: CorrectGenerationArgs,
    env: impl Fn(&str) -> Option<OsString>,
) -> Result<CorrectGenerationConfig, ConfigError> {
    reject_forbidden_environment_with(&env)?;
    let environment = Environment::read_with(&env)?;
    let production = environment.production();
    let raw_root = required_path_with(&env, "OWNER_EQUITY_V2_RAW_ROOT")?;
    let artifact_root = required_path_with(&env, "OWNER_EQUITY_V2_ARTIFACT_ROOT")?;
    if !valid_root(&raw_root, production) || !valid_root(&artifact_root, production) {
        return Err(ConfigError::Invalid);
    }
    let materializer_code_commit =
        CodeCommit::parse(&required_string_with(&env, "LAGRANGE_CODE_COMMIT")?)
            .map_err(|_| ConfigError::Invalid)?;
    let active_entitlement_reference =
        required_string_with(&env, "OWNER_EQUITY_V2_ENTITLEMENT_REFERENCE")?;
    if !valid_entitlement_reference(&active_entitlement_reference) {
        return Err(ConfigError::Invalid);
    }
    let active_entitlement_sha256 = ContentHash::parse(&required_string_with(
        &env,
        "OWNER_EQUITY_V2_ENTITLEMENT_SHA256",
    )?)
    .map_err(|_| ConfigError::Invalid)?;
    let capture_entitlement_reference = args
        .capture_entitlement_reference
        .unwrap_or_else(|| active_entitlement_reference.clone());
    let capture_entitlement_sha256 = args
        .capture_entitlement_sha256
        .unwrap_or_else(|| active_entitlement_sha256.clone());
    Ok(CorrectGenerationConfig {
        production,
        raw_root,
        artifact_root,
        request: OwnerEquityPinnedCorrectionRequest {
            owner_user_id: args.owner_user_id,
            membership_id: args.membership_id,
            instrument_id: args.instrument_id,
            prior_generation: args.prior_generation,
            prior_artifact_manifest_sha256: args.prior_artifact_manifest_sha256,
            raw_capture_kind: args.raw_capture_kind,
            raw_requested_start: args.raw_requested_start,
            raw_requested_end: args.raw_requested_end,
            raw_batch_id: args.raw_batch_id,
            raw_manifest_sha256: args.raw_manifest_sha256,
            batch_json_sha256: args.batch_json_sha256,
            raw_file_hashes: args.raw_file_hashes,
            capture_code_commit: args.capture_code_commit,
            capture_entitlement_reference,
            capture_entitlement_sha256,
            materializer_code_commit,
            active_entitlement_reference,
            active_entitlement_sha256,
            target_through: args.target_through,
            authorized_conflicts: args.authorized_conflicts,
        },
    })
}

fn load_startup_config() -> Result<StartupConfig, ConfigError> {
    reject_forbidden_environment()?;
    let mode = parse_args_from(std::env::args_os().collect())?;
    if let Mode::CorrectGeneration(args) = mode {
        let config = load_correct_generation_config_with(*args, system_env_var_os)?;
        return Ok(StartupConfig::CorrectGeneration(Box::new(config)));
    }
    load_config_for_mode(mode).map(|config| StartupConfig::Runner(Box::new(config)))
}

fn load_config_for_mode(mode: Mode) -> Result<Config, ConfigError> {
    let environment = Environment::read()?;
    let production = environment.production();
    let session_window_source = intraday_session_window_source()?;
    let heartbeat = positive_duration("OWNER_EQUITY_V2_HEARTBEAT_SECS", DEFAULT_HEARTBEAT)?;
    let lease = positive_duration("OWNER_EQUITY_V2_LEASE_SECS", DEFAULT_LEASE)?;
    if heartbeat >= lease {
        return Err(ConfigError::Invalid);
    }
    let health_path = std::env::var_os("OWNER_EQUITY_V2_HEALTH_STATE_PATH").map(PathBuf::from);
    if production
        && health_path
            .as_deref()
            .is_none_or(|path| !path.is_absolute())
    {
        return Err(ConfigError::Invalid);
    }
    if let Some(parent) = health_path.as_deref().and_then(Path::parent)
        && !valid_root(parent, production)
    {
        return Err(ConfigError::Invalid);
    }
    if matches!(mode, Mode::Healthcheck) {
        return Ok(Config {
            mode,
            intraday_mode: IntradayQuotesMode::Disabled,
            intraday_transport: IntradayQuoteTransport::Rest,
            read_coordination: None,
            market_ws_pins: None,
            session_window_source,
            production,
            raw_root: PathBuf::new(),
            artifact_root: PathBuf::new(),
            app_key_file: PathBuf::new(),
            app_secret_file: PathBuf::new(),
            health_path,
            worker_id: "owner-equity-v2-healthcheck".to_owned(),
            poll: DEFAULT_POLL,
            recovery: DEFAULT_RECOVERY,
            heartbeat,
            lease,
            backoff: DEFAULT_BACKOFF,
            work_timeout: DEFAULT_WORK_TIMEOUT,
            health_max_age: positive_duration(
                "OWNER_EQUITY_V2_HEALTH_MAX_AGE_SECS",
                DEFAULT_HEALTH_MAX_AGE,
            )?,
            limits: OwnerEquityRuntimeLimits::default(),
            schedule_pins: None,
        });
    }
    let read_coordination =
        ProductionReadCoordination::from_env().map_err(|_| ConfigError::Invalid)?;
    let intraday_mode = effective_intraday_mode(&mode, read_coordination.intraday_mode());
    let intraday_transport = intraday_quote_transport_from_env(intraday_mode)?;
    let backend = quote_backend(&mode, intraday_mode, intraday_transport);
    let market_ws_pins = selected_market_ws_config(backend, || {
        let slot = required_string("KIS_MARKET_STREAM_CREDENTIAL_SLOT_ID")?;
        let grant = required_string("KIS_MARKET_STREAM_GRANT_ID")?;
        let contract_sha256 = required_string("KIS_MARKET_STREAM_CONTRACT_SHA256")?;
        market_ws_pins_from_values(
            &slot,
            &grant,
            &contract_sha256,
            read_coordination.generation(),
            uuid::Uuid::new_v4(),
        )
    })?;
    let max_active = optional_u64("OWNER_EQUITY_V2_MAX_ACTIVE")?.unwrap_or(100);
    let initial_gets = optional_u64("OWNER_EQUITY_V2_INITIAL_GET_CEILING")?.unwrap_or(7);
    let incremental_gets = optional_u64("OWNER_EQUITY_V2_INCREMENTAL_GET_CEILING")?.unwrap_or(2);
    let total_gets = optional_u64("OWNER_EQUITY_V2_TOTAL_BACKFILL_GET_CEILING")?.unwrap_or(700);
    let concurrency = optional_u64("OWNER_EQUITY_V2_CONCURRENCY")?.unwrap_or(1);
    let estimated_bytes =
        optional_u64("OWNER_EQUITY_V2_ESTIMATED_BYTES_PER_GET")?.unwrap_or(1_048_576);
    let limits = OwnerEquityRuntimeLimits {
        maximum_active_instruments: u32::try_from(max_active).map_err(|_| ConfigError::Invalid)?,
        initial_get_ceiling_per_job: usize::try_from(initial_gets)
            .map_err(|_| ConfigError::Invalid)?,
        incremental_get_ceiling_per_job: usize::try_from(incremental_gets)
            .map_err(|_| ConfigError::Invalid)?,
        total_initial_backfill_get_ceiling: usize::try_from(total_gets)
            .map_err(|_| ConfigError::Invalid)?,
        concurrency: usize::try_from(concurrency).map_err(|_| ConfigError::Invalid)?,
        estimated_bytes_per_get: estimated_bytes,
    }
    .validate()
    .map_err(|_| ConfigError::Invalid)?;
    let worker_id = match std::env::var("OWNER_EQUITY_V2_WORKER_ID") {
        Ok(value) => value,
        Err(_) if !production => "owner-equity-v2-local".to_owned(),
        Err(_) => return Err(ConfigError::Invalid),
    };
    if !valid_worker_id(&worker_id) {
        return Err(ConfigError::Invalid);
    }
    let raw_root = required_path("OWNER_EQUITY_V2_RAW_ROOT")?;
    let artifact_root = required_path("OWNER_EQUITY_V2_ARTIFACT_ROOT")?;
    if !valid_root(&raw_root, production) || !valid_root(&artifact_root, production) {
        return Err(ConfigError::Invalid);
    }
    let app_key_file = required_path("KIS_APP_KEY_FILE")?;
    let app_secret_file = required_path("KIS_APP_SECRET_FILE")?;
    if !valid_secret_reference(&app_key_file, production)
        || !valid_secret_reference(&app_secret_file, production)
    {
        return Err(ConfigError::Invalid);
    }
    let schedule_pins = OwnerEquitySchedulePins::new(
        required_string("LAGRANGE_CODE_COMMIT")?,
        required_string("OWNER_EQUITY_V2_ENTITLEMENT_REFERENCE")?,
        required_string("OWNER_EQUITY_V2_ENTITLEMENT_SHA256")?,
    )
    .map_err(|_| ConfigError::Invalid)?;
    Ok(Config {
        mode,
        intraday_mode,
        intraday_transport,
        read_coordination: Some(read_coordination),
        market_ws_pins,
        session_window_source,
        production,
        raw_root,
        artifact_root,
        app_key_file,
        app_secret_file,
        health_path,
        worker_id,
        poll: positive_duration("OWNER_EQUITY_V2_POLL_SECS", DEFAULT_POLL)?,
        recovery: positive_duration("OWNER_EQUITY_V2_RECOVERY_SECS", DEFAULT_RECOVERY)?,
        heartbeat,
        lease,
        backoff: positive_duration("OWNER_EQUITY_V2_BACKOFF_SECS", DEFAULT_BACKOFF)?,
        work_timeout: positive_duration("OWNER_EQUITY_V2_WORK_TIMEOUT_SECS", DEFAULT_WORK_TIMEOUT)?,
        health_max_age: positive_duration(
            "OWNER_EQUITY_V2_HEALTH_MAX_AGE_SECS",
            DEFAULT_HEALTH_MAX_AGE,
        )?,
        limits,
        schedule_pins: Some(schedule_pins),
    })
}

#[derive(Debug, Default)]
struct ScheduleCadence {
    next_attempt_at: Option<Instant>,
}

impl ScheduleCadence {
    const RETRY_INTERVAL: Duration = Duration::from_secs(60);

    fn pending_key(
        &self,
        now_kst: DateTime<FixedOffset>,
        monotonic_now: Instant,
    ) -> Option<NaiveDate> {
        if self
            .next_attempt_at
            .is_some_and(|next_attempt_at| monotonic_now < next_attempt_at)
        {
            return None;
        }
        eligible_schedule_date(now_kst)
    }

    fn record_attempt_finished(&mut self, monotonic_finished: Instant) {
        self.next_attempt_at = Some(monotonic_finished + Self::RETRY_INTERVAL);
    }
}

fn read_secret_file(path: PathBuf) -> Result<String, ConfigError> {
    let metadata = std::fs::symlink_metadata(&path).map_err(|_| ConfigError::Invalid)?;
    if metadata.file_type().is_symlink() || !metadata.is_file() {
        return Err(ConfigError::Invalid);
    }
    let value = std::fs::read_to_string(path).map_err(|_| ConfigError::Invalid)?;
    if value.is_empty() || value.contains(['\r', '\n']) {
        Err(ConfigError::Invalid)
    } else {
        Ok(value)
    }
}

fn database_options(production: bool) -> Result<PgConnectOptions, ConfigError> {
    let direct = std::env::var("DATABASE_URL").ok();
    let direct_file = std::env::var_os("DATABASE_URL_FILE").map(PathBuf::from);
    let component_names = [
        "DB_HOST",
        "DB_PORT",
        "DB_NAME",
        "DB_USER",
        "DB_PASSWORD_FILE",
    ];
    let components = component_names.map(|name| (name, std::env::var_os(name)));
    let any_components = components.iter().any(|(_, value)| value.is_some());
    if production && (direct.is_some() || direct_file.is_some()) {
        return Err(ConfigError::Invalid);
    }
    if (direct.is_some() || direct_file.is_some()) && any_components {
        return Err(ConfigError::Invalid);
    }
    match (direct, direct_file, any_components) {
        (Some(_), Some(_), _) => Err(ConfigError::Invalid),
        (Some(url), None, false) => url.parse().map_err(|_| ConfigError::Invalid),
        (None, Some(path), false) => read_secret_file(path)?
            .parse()
            .map_err(|_| ConfigError::Invalid),
        (None, None, true) => {
            let value = |name| {
                components
                    .iter()
                    .find(|(key, _)| *key == name)
                    .and_then(|(_, value)| value.clone())
                    .and_then(|value| value.into_string().ok())
                    .filter(|value| !value.is_empty())
                    .ok_or(ConfigError::Invalid)
            };
            let port = value("DB_PORT")?
                .parse::<u16>()
                .ok()
                .filter(|port| *port > 0)
                .ok_or(ConfigError::Invalid)?;
            Ok(PgConnectOptions::new()
                .host(&value("DB_HOST")?)
                .port(port)
                .database(&value("DB_NAME")?)
                .username(&value("DB_USER")?)
                .password(&read_secret_file(PathBuf::from(value(
                    "DB_PASSWORD_FILE",
                )?))?))
        }
        _ => Err(ConfigError::Invalid),
    }
}

fn build_live_reader(
    config: &Config,
) -> Result<(LiveReader, Option<ReadCredentialSnapshot>), ConfigError> {
    let coordination = config.read_coordination.ok_or(ConfigError::Invalid)?;
    let (app_key, app_secret) = live_credential_refs(config);
    let token_transport =
        LiveTransport::live(KIS_HTTP_TIMEOUT).map_err(|_| ConfigError::Invalid)?;
    let read_transport = LiveTransport::live(KIS_HTTP_TIMEOUT).map_err(|_| ConfigError::Invalid)?;
    let clock = Arc::new(SystemClock);
    let snapshot = match coordination.mode() {
        ReadCoordinationMode::Legacy => None,
        ReadCoordinationMode::SharedRequired => Some(
            ReadCredentialSnapshot::resolve(
                &SystemCredentialSource,
                app_key.clone(),
                app_secret.clone(),
                coordination.generation().expect("shared generation parsed"),
            )
            .map_err(|_| ConfigError::Invalid)?,
        ),
    };
    let issuer: Arc<dyn TokenIssuer> = match snapshot.as_ref() {
        Some(snapshot) => Arc::new(KisTokenIssuer::new(
            token_transport,
            snapshot.clone(),
            app_key.clone(),
            app_secret.clone(),
            kis_system_now_ms,
        )),
        None => Arc::new(KisTokenIssuer::new(
            token_transport,
            SystemCredentialSource,
            app_key.clone(),
            app_secret.clone(),
            kis_system_now_ms,
        )),
    };
    let tokens = Arc::new(TokenManager::new(clock.clone(), Arc::clone(&issuer)));
    let quota = Quota::new(1, 1);
    let limiter = RateLimiter::new(clock, quota)
        .with_quota(BucketKey::new(REFERENCE_PATH, REFERENCE_TR_ID), quota)
        .with_quota(BucketKey::new(DAILY_BARS_PATH, DAILY_BARS_TR_ID), quota);
    let mut client = KisMarketDataClient::new(
        read_transport,
        TokioSleeper,
        tokens,
        Arc::new(limiter),
        SystemCredentialSource,
        app_key,
        app_secret,
    );
    if let Some(snapshot) = snapshot.as_ref() {
        let auth = CoordinatedReadAuth::new(
            coordination
                .production_config()
                .expect("shared production config"),
            snapshot.clone(),
            Arc::new(SystemClock),
            issuer,
        )
        .map_err(|_| ConfigError::Invalid)?;
        let intraday_transport =
            LiveTransport::live(Duration::from_secs(3)).map_err(|_| ConfigError::Invalid)?;
        client = client.with_shared_read_coordination(auth, intraday_transport);
    }
    Ok((client, snapshot))
}
fn kis_system_now_ms() -> i64 {
    SystemClock.now_ms()
}

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Health {
    pid: u32,
    heartbeat_unix_seconds: u64,
}

fn write_health(path: &Path) -> Result<(), ConfigError> {
    let parent = path.parent().ok_or(ConfigError::Invalid)?;
    if !valid_root(parent, false) {
        return Err(ConfigError::Invalid);
    }
    if path.exists() {
        let metadata = std::fs::symlink_metadata(path).map_err(|_| ConfigError::Invalid)?;
        if metadata.file_type().is_symlink() || !metadata.is_file() {
            return Err(ConfigError::Invalid);
        }
    }
    let state = Health {
        pid: std::process::id(),
        heartbeat_unix_seconds: std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_err(|_| ConfigError::Invalid)?
            .as_secs(),
    };
    let temporary = parent.join(format!(".owner-equity-v2-health-{}.tmp", state.pid));
    let mut options = std::fs::OpenOptions::new();
    options.create_new(true).write(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.mode(0o600);
    }
    let mut file = options.open(&temporary).map_err(|_| ConfigError::Invalid)?;
    let result = (|| {
        file.write_all(&serde_json::to_vec(&state).map_err(|_| ConfigError::Invalid)?)
            .map_err(|_| ConfigError::Invalid)?;
        file.sync_all().map_err(|_| ConfigError::Invalid)?;
        drop(file);
        std::fs::rename(&temporary, path).map_err(|_| ConfigError::Invalid)
    })();
    if result.is_err() {
        let _ = std::fs::remove_file(&temporary);
    }
    result
}

fn healthcheck(path: Option<&Path>, max_age: Duration) -> Result<(), ConfigError> {
    let path = path.ok_or(ConfigError::Invalid)?;
    let metadata = std::fs::symlink_metadata(path).map_err(|_| ConfigError::Invalid)?;
    if metadata.file_type().is_symlink() || !metadata.is_file() {
        return Err(ConfigError::Invalid);
    }
    let state: Health =
        serde_json::from_slice(&std::fs::read(path).map_err(|_| ConfigError::Invalid)?)
            .map_err(|_| ConfigError::Invalid)?;
    let now = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_err(|_| ConfigError::Invalid)?
        .as_secs();
    if now.saturating_sub(state.heartbeat_unix_seconds) > max_age.as_secs() {
        return Err(ConfigError::Invalid);
    }
    #[cfg(unix)]
    if !Path::new("/proc").join(state.pid.to_string()).is_dir() {
        return Err(ConfigError::Invalid);
    }
    Ok(())
}

async fn daily_publication_writer(pool: sqlx::PgPool, mut shutdown: watch::Receiver<bool>) {
    let mut ticker = tokio::time::interval(DAILY_PUBLICATION_POLL);
    ticker.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Skip);
    loop {
        tokio::select! {
            _ = ticker.tick() => match run_owner_equity_daily_cycle(&pool).await {
                Ok(report) if report.failed == 0 && report.published == 0 => {}
                Ok(report) if report.failed == 0 => {
                    println!(
                        "{}",
                        json!({
                            "event":"owner_equity_daily",
                            "enabled_owners":report.enabled_owners,
                            "published":report.published,
                            "already_published":report.already_published,
                            "deferred":report.deferred
                        })
                    );
                }
                Ok(report) => {
                    eprintln!(
                        "{}",
                        json!({
                            "event":"owner_equity_daily",
                            "code":"OWNER_CYCLE_UNAVAILABLE",
                            "failed":report.failed,
                            "enabled_owners":report.enabled_owners
                        })
                    );
                }
                Err(_) => {
                    eprintln!(
                        "{}",
                        json!({"event":"owner_equity_daily","code":"DATABASE_UNAVAILABLE"})
                    );
                }
            },
            changed = shutdown.changed() => {
                if changed.is_err() || *shutdown.borrow() {
                    return;
                }
            }
        }
    }
}

async fn health_writer(path: PathBuf, mut shutdown: watch::Receiver<bool>) -> Result<(), ()> {
    let mut ticker = tokio::time::interval(Duration::from_secs(10));
    loop {
        tokio::select! {
            _ = ticker.tick() => {
                let write_path = path.clone();
                tokio::task::spawn_blocking(move || write_health(&write_path))
                    .await.map_err(|_| ())?.map_err(|_| ())?;
            }
            changed = shutdown.changed() => {
                if changed.is_err() || *shutdown.borrow() { return Ok(()); }
            }
        }
    }
}

#[cfg(unix)]
async fn shutdown_signal() {
    let Ok(mut terminate) =
        tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate())
    else {
        let _ = tokio::signal::ctrl_c().await;
        return;
    };
    tokio::select! {
        _ = tokio::signal::ctrl_c() => {}
        _ = terminate.recv() => {}
    }
}

#[cfg(not(unix))]
async fn shutdown_signal() {
    let _ = tokio::signal::ctrl_c().await;
}

fn outcome_label(outcome: OwnerEquityRunOutcome) -> &'static str {
    match outcome {
        OwnerEquityRunOutcome::Idle => "IDLE",
        OwnerEquityRunOutcome::Published => "PUBLISHED",
        OwnerEquityRunOutcome::InsufficientHistory => "INSUFFICIENT_HISTORY",
        OwnerEquityRunOutcome::Retrying => "RETRYING",
        OwnerEquityRunOutcome::Failed => "FAILED",
        OwnerEquityRunOutcome::Disabled => "DISABLED",
        OwnerEquityRunOutcome::Canceled => "CANCELED",
    }
}

async fn run_correct_generation(config: CorrectGenerationConfig) -> ExitCode {
    let options = match database_options(config.production) {
        Ok(options) => options,
        Err(_) => {
            eprintln!(
                "{}",
                json!({"event":"owner_equity_v2_startup","code":"DATABASE_CONFIG_INVALID"})
            );
            return ExitCode::FAILURE;
        }
    };
    let pool = match PgPoolOptions::new()
        .max_connections(2)
        .acquire_timeout(Duration::from_secs(10))
        .connect_with(options)
        .await
    {
        Ok(pool) => pool,
        Err(_) => {
            eprintln!(
                "{}",
                json!({"event":"owner_equity_v2_startup","code":"DATABASE_UNAVAILABLE"})
            );
            return ExitCode::FAILURE;
        }
    };
    match apply_pinned_owner_equity_correction(
        &pool,
        &config.raw_root,
        &config.artifact_root,
        &config.request,
    )
    .await
    {
        Ok(OwnerEquityPinnedCorrectionOutcome::Applied {
            generation,
            artifact_manifest_sha256,
            snapshot_as_of,
            snapshot_row_count,
        }) => {
            println!(
                "{}",
                json!({
                    "event": "owner_equity_v2_correct_generation",
                    "outcome": "applied",
                    "generation": generation,
                    "artifact_manifest_sha256": artifact_manifest_sha256.as_str(),
                    "snapshot_as_of": snapshot_as_of.to_iso(),
                    "snapshot_row_count": snapshot_row_count
                })
            );
            ExitCode::SUCCESS
        }
        Ok(OwnerEquityPinnedCorrectionOutcome::Replayed {
            generation,
            artifact_manifest_sha256,
        }) => {
            println!(
                "{}",
                json!({
                    "event": "owner_equity_v2_correct_generation",
                    "outcome": "replayed",
                    "generation": generation,
                    "artifact_manifest_sha256": artifact_manifest_sha256.as_str()
                })
            );
            ExitCode::SUCCESS
        }
        Err(error) => {
            eprintln!(
                "{}",
                json!({
                    "event": "owner_equity_v2_correct_generation",
                    "code": error.code()
                })
            );
            ExitCode::FAILURE
        }
    }
}

#[tokio::main]
async fn main() -> ExitCode {
    let config = match load_startup_config() {
        Ok(StartupConfig::CorrectGeneration(correct)) => {
            return run_correct_generation(*correct).await;
        }
        Ok(StartupConfig::Runner(config)) => *config,
        Err(_) => {
            eprintln!(
                "{}",
                json!({"event":"owner_equity_v2_startup","code":"CONFIG_INVALID"})
            );
            return ExitCode::FAILURE;
        }
    };
    if matches!(config.mode, Mode::Healthcheck) {
        return if healthcheck(config.health_path.as_deref(), config.health_max_age).is_ok() {
            ExitCode::SUCCESS
        } else {
            eprintln!(
                "{}",
                json!({"event":"owner_equity_v2_health","code":"UNHEALTHY"})
            );
            ExitCode::FAILURE
        };
    }
    let options = match database_options(config.production) {
        Ok(options) => options,
        Err(_) => {
            eprintln!(
                "{}",
                json!({"event":"owner_equity_v2_startup","code":"DATABASE_CONFIG_INVALID"})
            );
            return ExitCode::FAILURE;
        }
    };
    let pool = match PgPoolOptions::new()
        .max_connections(2)
        .acquire_timeout(Duration::from_secs(10))
        .connect_with(options)
        .await
    {
        Ok(pool) => pool,
        Err(_) => {
            eprintln!(
                "{}",
                json!({"event":"owner_equity_v2_startup","code":"DATABASE_UNAVAILABLE"})
            );
            return ExitCode::FAILURE;
        }
    };
    let (reader, credential_snapshot) = match build_live_reader(&config) {
        Ok(reader) => reader,
        Err(_) => {
            eprintln!(
                "{}",
                json!({"event":"owner_equity_v2_startup","code":"PROVIDER_CONFIG_INVALID"})
            );
            return ExitCode::FAILURE;
        }
    };
    let adapter = match ProductionOwnerEquityAdapter::new(
        &config.raw_root,
        &config.artifact_root,
        reader,
        config.limits,
    ) {
        Ok(adapter) => adapter,
        Err(_) => {
            eprintln!(
                "{}",
                json!({"event":"owner_equity_v2_startup","code":"STORAGE_CONFIG_INVALID"})
            );
            return ExitCode::FAILURE;
        }
    };
    let queue = JobQueue::new(
        pool.clone(),
        None,
        QueueConfig {
            lease: config.lease,
            backoff_base: config.backoff,
        },
    );
    let runner = OwnerEquityRunnerConfig::new(config.heartbeat, config.lease, config.work_timeout)
        .expect("validated runner configuration");
    let (shutdown_tx, mut shutdown_rx) = watch::channel(false);
    let health_task = config
        .health_path
        .clone()
        .map(|path| tokio::spawn(health_writer(path, shutdown_rx.clone())));
    let daily_task = matches!(config.mode, Mode::Daemon)
        .then(|| tokio::spawn(daily_publication_writer(pool.clone(), shutdown_rx.clone())));
    if matches!(config.mode, Mode::Daemon) {
        let signal_tx = shutdown_tx.clone();
        tokio::spawn(async move {
            shutdown_signal().await;
            let _ = signal_tx.send(true);
        });
    }
    let quote_shutdown_rx = shutdown_rx.clone();
    let session_window_source = config.session_window_source;
    run_selected_quote_startup(
        &config.mode,
        config.intraday_mode,
        config.intraday_transport,
        move || IntradaySessionWindowContract::from_source(session_window_source),
        |windows| {
            let producer_config = match IntradayProducerConfig::for_worker(&config.worker_id) {
                Ok(config) => Some(config),
                Err(_) => {
                    eprintln!(
                        "{}",
                        json!({
                            "event":"owner_equity_v2_intraday",
                            "code":"PRODUCER_CONFIG_INVALID"
                        })
                    );
                    None
                }
            };
            producer_config.map(|producer_config| {
                let producer = IntradayProducer::new(
                    OwnerIntradayQuoteRepository::new(pool.clone()),
                    adapter.intraday_reader(),
                    windows,
                    producer_config,
                );
                let intraday_shutdown = quote_shutdown_rx.clone();
                tokio::spawn(async move {
                    producer
                        .run_daemon(intraday_shutdown)
                        .await
                        .map_err(|_| QuoteTaskError::RestUnavailable)
                })
            })
        },
        || {
            match build_market_stream_runtime(&config, &pool, credential_snapshot.as_ref()) {
                Ok(runtime) => {
                    let market_ws_shutdown = quote_shutdown_rx.clone();
                    Some(tokio::spawn(async move {
                        runtime
                            .run_daemon(market_ws_shutdown)
                            .await
                            .map(|exit| match exit {
                                MarketStreamRuntimeExit::Shutdown => (),
                            })
                            .map_err(|error| QuoteTaskError::MarketWs { _error: error })
                    }))
                }
                Err(_) => {
                    eprintln!(
                        "{}",
                        json!({"event":"owner_equity_v2_market_ws","code":"RUNTIME_CONFIG_UNAVAILABLE"})
                    );
                    None
                }
            }
        },
        |mut intraday_task| async {
            let mut next_recovery = tokio::time::Instant::now();
            let seoul = FixedOffset::east_opt(9 * 60 * 60).expect("fixed Seoul offset");
            let mut schedule_cadence = ScheduleCadence::default();
            let mut exit = ExitCode::SUCCESS;
            loop {
                if *shutdown_rx.borrow() {
                    break;
                }
                if health_task
                    .as_ref()
                    .is_some_and(tokio::task::JoinHandle::is_finished)
                {
                    eprintln!(
                        "{}",
                        json!({"event":"owner_equity_v2_health","code":"WRITER_UNAVAILABLE"})
                    );
                    exit = ExitCode::FAILURE;
                    break;
                }
                if daily_task
                    .as_ref()
                    .is_some_and(tokio::task::JoinHandle::is_finished)
                {
                    eprintln!(
                        "{}",
                        json!({"event":"owner_equity_daily","code":"WRITER_UNAVAILABLE"})
                    );
                    exit = ExitCode::FAILURE;
                    break;
                }
                let intraday_finished = intraday_task
                    .as_ref()
                    .is_some_and(tokio::task::JoinHandle::is_finished);
                if intraday_finished {
                    let task = intraday_task
                        .take()
                        .expect("finished intraday task remains owned by runner");
                    match task.await {
                        Ok(Ok(())) => {}
                        Ok(Err(_)) | Err(_) => {
                            eprintln!(
                                "{}",
                                json!({"event":"owner_equity_v2_intraday","code":"PRODUCER_UNAVAILABLE"})
                            );
                            // The quote task is intentionally independent: its
                            // failure must not cancel or block the EOD worker.
                            exit = ExitCode::FAILURE;
                        }
                    }
                }
                let now = tokio::time::Instant::now();
                let now_kst = Utc::now().with_timezone(&seoul);
                if schedule_cadence
                    .pending_key(now_kst, Instant::now())
                    .is_some()
                {
                    let pins = config
                        .schedule_pins
                        .as_ref()
                        .expect("non-healthcheck configuration has schedule pins");
                    let schedule_result =
                        run_owner_equity_schedule_cycle(&pool, pins, now_kst).await;
                    // Apply one interval after every completed attempt, including
                    // successful no-work cycles and slow failures. This keeps the
                    // scheduler bounded without making a civil key permanent.
                    schedule_cadence.record_attempt_finished(Instant::now());
                    match schedule_result {
                        Ok(report) => {
                            println!(
                                "{}",
                                json!({
                                    "event":"owner_equity_v2_schedule",
                                    "as_of":report.as_of,
                                    "scheduled":report.scheduled
                                })
                            );
                        }
                        Err(OwnerEquityScheduleError::NoConfirmedClose) => {
                            eprintln!(
                                "{}",
                                json!({
                                    "event":"owner_equity_v2_schedule",
                                    "code":"CONFIRMED_CLOSE_UNAVAILABLE"
                                })
                            );
                        }
                        Err(
                            OwnerEquityScheduleError::Database
                            | OwnerEquityScheduleError::InvalidPins,
                        ) => {
                            eprintln!(
                                "{}",
                                json!({
                                    "event":"owner_equity_v2_schedule",
                                    "code":"SCHEDULER_UNAVAILABLE"
                                })
                            );
                        }
                    }
                }
                if now >= next_recovery {
                    if recover_owner_equity_claims(&queue).await.is_err() {
                        eprintln!(
                            "{}",
                            json!({"event":"owner_equity_v2_recovery","code":"RECOVERY_UNAVAILABLE"})
                        );
                        exit = ExitCode::FAILURE;
                        break;
                    }
                    next_recovery = now + config.recovery;
                }
                let work =
                    run_owner_equity_runner_once(&pool, &queue, &config.worker_id, &adapter, runner);
                tokio::pin!(work);
                let outcome = tokio::select! {
                    result = &mut work => result,
                    changed = shutdown_rx.changed(), if config.mode == Mode::Daemon => {
                        if changed.is_err() || *shutdown_rx.borrow() {
                            work.await
                        } else {
                            continue;
                        }
                    }
                };
                match outcome {
                    Ok(outcome) => {
                        println!(
                            "{}",
                            json!({"event":"owner_equity_v2_run","outcome":outcome_label(outcome)})
                        );
                        if config.mode == Mode::Once {
                            break;
                        }
                    }
                    Err(_) => {
                        eprintln!(
                            "{}",
                            json!({"event":"owner_equity_v2_run","code":"WORKER_UNAVAILABLE"})
                        );
                        exit = ExitCode::FAILURE;
                        break;
                    }
                }
                tokio::select! {
                    _ = tokio::time::sleep(config.poll) => {}
                    changed = shutdown_rx.changed(), if config.mode == Mode::Daemon => {
                        if changed.is_err() || *shutdown_rx.borrow() { break; }
                    }
                }
            }
            let _ = shutdown_tx.send(true);
            if let Some(task) = health_task
                && task.await.is_err()
            {
                exit = ExitCode::FAILURE;
            }
            if let Some(task) = daily_task
                && task.await.is_err()
            {
                exit = ExitCode::FAILURE;
            }
            if let Some(task) = intraday_task {
                match task.await {
                    Ok(Ok(())) => {}
                    Ok(Err(_)) | Err(_) => {
                        eprintln!(
                            "{}",
                            json!({
                                "event":"owner_equity_v2_intraday",
                                "code":"PRODUCER_UNAVAILABLE"
                            })
                        );
                        exit = ExitCode::FAILURE;
                    }
                }
            }
            exit
        },
    )
    .await
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::TimeZone;
    use sha2::{Digest, Sha256};
    use std::{cell::RefCell, rc::Rc};

    fn args(values: &[&str]) -> Vec<std::ffi::OsString> {
        std::iter::once("owner-equity-v2-runner")
            .chain(values.iter().copied())
            .map(Into::into)
            .collect()
    }

    #[test]
    fn modes_are_exact_and_once_is_distinct() {
        assert_eq!(parse_args_from(args(&[])), Ok(Mode::Daemon));
        assert_eq!(parse_args_from(args(&["--once"])), Ok(Mode::Once));
        assert_eq!(
            parse_args_from(args(&["healthcheck"])),
            Ok(Mode::Healthcheck)
        );
        assert_eq!(
            parse_args_from(args(&["--once", "healthcheck"])),
            Err(ConfigError::Invalid)
        );
        assert!(!should_start_intraday(
            &Mode::Once,
            IntradayQuotesMode::OwnerOnly
        ));
        assert!(!should_start_intraday(
            &Mode::Daemon,
            IntradayQuotesMode::Disabled
        ));
        assert!(should_start_intraday(
            &Mode::Daemon,
            IntradayQuotesMode::OwnerOnly
        ));
    }

    #[test]
    fn session_window_source_is_explicit_and_legacy_compatible() {
        assert_eq!(
            IntradaySessionWindowSource::from_optional_str(None).unwrap(),
            IntradaySessionWindowSource::ReleaseV1
        );
        assert_eq!(
            IntradaySessionWindowSource::from_optional_str(Some("release_v1")).unwrap(),
            IntradaySessionWindowSource::ReleaseV1
        );
        assert_eq!(
            IntradaySessionWindowSource::from_optional_str(Some("operational_v1")).unwrap(),
            IntradaySessionWindowSource::OperationalV1
        );
        assert!(IntradaySessionWindowSource::from_optional_str(Some("unknown")).is_err());
    }

    fn valid_window_contract_fixture() -> IntradaySessionWindowContract {
        let bytes = br#"{
            "schema_version":1,
            "exchange":"KRX",
            "timezone":"Asia/Seoul",
            "entries":[]
        }"#;
        let hash = format!("sha256:{:x}", Sha256::digest(bytes));
        IntradaySessionWindowContract::from_bytes(bytes, &hash)
            .expect("valid injected window fixture")
    }

    #[derive(Debug, Clone, Copy, PartialEq, Eq)]
    enum StartupEvent {
        Load,
        Start,
        Eod,
    }

    #[derive(Debug, Clone, Copy, PartialEq, Eq)]
    enum FakeQuoteTask {
        Started,
    }

    fn record_event(events: &Rc<RefCell<Vec<StartupEvent>>>, event: StartupEvent) {
        events.borrow_mut().push(event);
    }

    #[tokio::test]
    async fn invalid_intraday_windows_continue_to_eod_without_starting_quote() {
        for error in [
            collectors::intraday_quotes::IntradaySessionWindowError::Missing,
            collectors::intraday_quotes::IntradaySessionWindowError::Invalid,
            collectors::intraday_quotes::IntradaySessionWindowError::HashMismatch,
        ] {
            let events = Rc::new(RefCell::new(Vec::new()));
            let load_events = Rc::clone(&events);
            let start_events = Rc::clone(&events);
            let eod_events = Rc::clone(&events);
            let result = run_intraday_quote_startup(
                &Mode::Daemon,
                IntradayQuotesMode::OwnerOnly,
                move || {
                    record_event(&load_events, StartupEvent::Load);
                    Err(error)
                },
                move |_| -> Option<FakeQuoteTask> {
                    record_event(&start_events, StartupEvent::Start);
                    panic!("invalid session windows must not start the quote task");
                },
                move |task| async move {
                    record_event(&eod_events, StartupEvent::Eod);
                    assert_eq!(task, None);
                    0xC3_u16
                },
            )
            .await;

            assert_eq!(result, 0xC3_u16);
            assert_eq!(&*events.borrow(), &[StartupEvent::Load, StartupEvent::Eod]);
        }
    }

    #[tokio::test]
    async fn valid_owner_only_startup_delivers_windows_and_continues_to_eod() {
        let events = Rc::new(RefCell::new(Vec::new()));
        let load_events = Rc::clone(&events);
        let start_events = Rc::clone(&events);
        let eod_events = Rc::clone(&events);
        let expected_windows = Arc::new(valid_window_contract_fixture());
        let delivered_windows = Rc::new(RefCell::new(None));
        let loader_windows = Arc::clone(&expected_windows);
        let delivered_for_factory = Rc::clone(&delivered_windows);

        let result = run_intraday_quote_startup(
            &Mode::Daemon,
            IntradayQuotesMode::OwnerOnly,
            move || {
                record_event(&load_events, StartupEvent::Load);
                Ok(loader_windows.as_ref().clone())
            },
            move |windows| {
                record_event(&start_events, StartupEvent::Start);
                delivered_for_factory
                    .borrow_mut()
                    .replace(Arc::clone(&windows));
                Some(FakeQuoteTask::Started)
            },
            move |task| async move {
                record_event(&eod_events, StartupEvent::Eod);
                assert_eq!(task, Some(FakeQuoteTask::Started));
                0xC3_u16
            },
        )
        .await;

        assert_eq!(result, 0xC3_u16);
        assert_eq!(delivered_windows.borrow().as_ref(), Some(&expected_windows));
        assert_eq!(
            &*events.borrow(),
            &[StartupEvent::Load, StartupEvent::Start, StartupEvent::Eod,]
        );
    }

    #[tokio::test]
    async fn valid_windows_with_no_quote_task_still_continue_to_eod() {
        let events = Rc::new(RefCell::new(Vec::new()));
        let load_events = Rc::clone(&events);
        let start_events = Rc::clone(&events);
        let eod_events = Rc::clone(&events);
        let result = run_intraday_quote_startup(
            &Mode::Daemon,
            IntradayQuotesMode::OwnerOnly,
            move || {
                record_event(&load_events, StartupEvent::Load);
                Ok(valid_window_contract_fixture())
            },
            move |_| {
                record_event(&start_events, StartupEvent::Start);
                None::<FakeQuoteTask>
            },
            move |task| async move {
                record_event(&eod_events, StartupEvent::Eod);
                assert_eq!(task, None);
                0xC4_u16
            },
        )
        .await;

        assert_eq!(result, 0xC4_u16);
        assert_eq!(
            &*events.borrow(),
            &[StartupEvent::Load, StartupEvent::Start, StartupEvent::Eod,]
        );
    }

    #[tokio::test]
    async fn disabled_and_once_skip_loader_and_factory_but_continue_to_eod() {
        for (mode, intraday_mode) in [
            (Mode::Once, IntradayQuotesMode::OwnerOnly),
            (Mode::Daemon, IntradayQuotesMode::Disabled),
        ] {
            let events = Rc::new(RefCell::new(Vec::new()));
            let load_events = Rc::clone(&events);
            let start_events = Rc::clone(&events);
            let eod_events = Rc::clone(&events);
            let result = run_intraday_quote_startup(
                &mode,
                intraday_mode,
                move || -> Result<
                    IntradaySessionWindowContract,
                    collectors::intraday_quotes::IntradaySessionWindowError,
                > {
                    record_event(&load_events, StartupEvent::Load);
                    panic!("disabled quote startup must not load session windows");
                },
                move |_| -> Option<FakeQuoteTask> {
                    record_event(&start_events, StartupEvent::Start);
                    panic!("disabled quote startup must not start the quote task");
                },
                move |task| async move {
                    record_event(&eod_events, StartupEvent::Eod);
                    assert_eq!(task, None);
                    0xC5_u16
                },
            )
            .await;

            assert_eq!(result, 0xC5_u16);
            assert_eq!(&*events.borrow(), &[StartupEvent::Eod]);
        }
    }

    #[test]
    fn schedule_cadence_initial_poll_and_restart_are_immediate() {
        let seoul = FixedOffset::east_opt(9 * 60 * 60).unwrap();
        let at = seoul.with_ymd_and_hms(2026, 8, 31, 16, 30, 0).unwrap();
        let key = NaiveDate::from_ymd_opt(2026, 8, 31).unwrap();
        let monotonic_start = Instant::now();
        let mut cadence = ScheduleCadence::default();
        assert_eq!(cadence.pending_key(at, monotonic_start), Some(key));

        cadence.record_attempt_finished(monotonic_start);
        let restarted = ScheduleCadence::default();
        assert_eq!(restarted.pending_key(at, monotonic_start), Some(key));
    }

    #[test]
    fn schedule_cadence_successful_zero_work_old_close_retries_same_key() {
        let seoul = FixedOffset::east_opt(9 * 60 * 60).unwrap();
        let at = seoul.with_ymd_and_hms(2026, 8, 31, 16, 30, 0).unwrap();
        let key = NaiveDate::from_ymd_opt(2026, 8, 31).unwrap();
        let old_close = NaiveDate::from_ymd_opt(2026, 8, 30).unwrap();
        // A successful zero-work report may still refer to this older close;
        // cadence remembers only when its attempt finished.
        assert!(old_close < key);
        let monotonic_start = Instant::now();
        let mut cadence = ScheduleCadence::default();
        cadence.record_attempt_finished(monotonic_start);

        assert_eq!(
            cadence.pending_key(at, monotonic_start + Duration::from_secs(59)),
            None
        );
        assert_eq!(
            cadence.pending_key(at, monotonic_start + Duration::from_secs(60)),
            Some(key)
        );
    }

    #[test]
    fn schedule_cadence_failed_attempt_uses_the_same_sixty_second_throttle() {
        let seoul = FixedOffset::east_opt(9 * 60 * 60).unwrap();
        let at = seoul.with_ymd_and_hms(2026, 8, 31, 16, 30, 0).unwrap();
        let key = NaiveDate::from_ymd_opt(2026, 8, 31).unwrap();
        let monotonic_start = Instant::now();
        let mut cadence = ScheduleCadence::default();

        // The caller records the completion timestamp for every Result branch.
        cadence.record_attempt_finished(monotonic_start);
        assert_eq!(
            cadence.pending_key(at, monotonic_start + Duration::from_secs(59)),
            None
        );
        assert_eq!(
            cadence.pending_key(at, monotonic_start + Duration::from_secs(60)),
            Some(key)
        );
    }

    #[test]
    fn schedule_cadence_cutoff_change_does_not_bypass_monotonic_throttle() {
        let seoul = FixedOffset::east_opt(9 * 60 * 60).unwrap();
        let before_cutoff = seoul.with_ymd_and_hms(2026, 8, 31, 16, 29, 59).unwrap();
        let after_cutoff = seoul.with_ymd_and_hms(2026, 8, 31, 16, 30, 0).unwrap();
        let previous_key = NaiveDate::from_ymd_opt(2026, 8, 30).unwrap();
        let current_key = NaiveDate::from_ymd_opt(2026, 8, 31).unwrap();
        let monotonic_start = Instant::now();
        let mut cadence = ScheduleCadence::default();

        assert_eq!(
            cadence.pending_key(before_cutoff, monotonic_start),
            Some(previous_key)
        );
        cadence.record_attempt_finished(monotonic_start);
        assert_eq!(
            cadence.pending_key(after_cutoff, monotonic_start + Duration::from_secs(59)),
            None
        );
        assert_eq!(
            cadence.pending_key(after_cutoff, monotonic_start + Duration::from_secs(60)),
            Some(current_key)
        );
    }

    #[test]
    fn schedule_cadence_long_attempt_waits_sixty_seconds_after_completion() {
        let seoul = FixedOffset::east_opt(9 * 60 * 60).unwrap();
        let at = seoul.with_ymd_and_hms(2026, 8, 31, 16, 30, 0).unwrap();
        let key = NaiveDate::from_ymd_opt(2026, 8, 31).unwrap();
        let monotonic_start = Instant::now();
        let monotonic_finished = monotonic_start + Duration::from_secs(5 * 60);
        let mut cadence = ScheduleCadence::default();
        cadence.record_attempt_finished(monotonic_finished);

        assert_eq!(
            cadence.pending_key(at, monotonic_finished + Duration::from_secs(59)),
            None
        );
        assert_eq!(
            cadence.pending_key(at, monotonic_finished + Duration::from_secs(60)),
            Some(key)
        );
    }

    #[test]
    fn worker_id_is_stable_safe_ascii() {
        assert!(valid_worker_id("owner-equity-v2-prod-a"));
        assert!(!valid_worker_id(""));
        assert!(!valid_worker_id("owner/equity"));
        assert!(!valid_worker_id(&"x".repeat(129)));
    }

    #[test]
    fn roots_reject_symlink_parent_segments_and_files() {
        let root = tempfile::tempdir().unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            std::fs::set_permissions(root.path(), std::fs::Permissions::from_mode(0o750)).unwrap();
        }
        assert!(valid_root(root.path(), true));
        assert!(!valid_root(Path::new("/"), true));
        assert!(!valid_root(&root.path().join(".."), true));
        assert!(!valid_root(&root.path().join("missing"), true));
    }

    #[test]
    fn health_round_trip_is_value_free() {
        let root = tempfile::tempdir().unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            std::fs::set_permissions(root.path(), std::fs::Permissions::from_mode(0o750)).unwrap();
        }
        let path = root.path().join("health.json");
        write_health(&path).unwrap();
        healthcheck(Some(&path), Duration::from_secs(10)).unwrap();
        let bytes = std::fs::read(path).unwrap();
        let text = String::from_utf8(bytes).unwrap();
        assert!(!text.contains("secret"));
        assert!(!text.contains("credential"));
    }

    #[test]
    fn outcome_and_error_logs_have_no_values() {
        for outcome in [
            OwnerEquityRunOutcome::Idle,
            OwnerEquityRunOutcome::Published,
            OwnerEquityRunOutcome::InsufficientHistory,
            OwnerEquityRunOutcome::Retrying,
            OwnerEquityRunOutcome::Failed,
            OwnerEquityRunOutcome::Disabled,
            OwnerEquityRunOutcome::Canceled,
        ] {
            assert!(
                outcome_label(outcome)
                    .bytes()
                    .all(|byte| byte.is_ascii_uppercase() || byte == b'_')
            );
        }
    }

    #[test]
    fn daemon_source_keeps_recovery_shutdown_token_and_rate_seams() {
        let source = include_str!("owner-equity-v2-runner.rs");
        let production = source.split("#[cfg(test)]\nmod tests").next().unwrap();
        assert!(production.contains("recover_owner_equity_claims(&queue).await"));
        assert!(production.contains("shutdown_signal().await"));
        assert!(production.contains("work.await"));
        assert_eq!(production.matches("TokenManager::new").count(), 1);
        assert!(production.contains("ProductionReadCoordination::from_env"));
        assert!(production.contains("with_shared_read_coordination"));
        assert!(production.contains("Quota::new(1, 1)"));
        assert!(production.contains("REFERENCE_PATH, REFERENCE_TR_ID"));
        assert!(production.contains("DAILY_BARS_PATH, DAILY_BARS_TR_ID"));
        assert!(!production.contains("response.body"));
    }

    fn valid_correct_generation_flags() -> Vec<&'static str> {
        vec![
            "correct-generation",
            "--owner-user-id",
            "00000000-0000-0000-0000-000000000001",
            "--membership-id",
            "00000000-0000-0000-0000-000000000002",
            "--instrument-id",
            "005930.KRX",
            "--prior-generation",
            "1",
            "--prior-artifact-manifest-sha256",
            "sha256:1111111111111111111111111111111111111111111111111111111111111111",
            "--raw-requested-start",
            "2026-10-06",
            "--raw-requested-end",
            "2026-12-16",
            "--raw-batch-id",
            "00000000-0000-0000-0000-000000000003",
            "--raw-manifest-sha256",
            "sha256:2222222222222222222222222222222222222222222222222222222222222222",
            "--batch-json-sha256",
            "sha256:3333333333333333333333333333333333333333333333333333333333333333",
            "--raw-file-sha256",
            "reference-005930-page-01.json=sha256:4444444444444444444444444444444444444444444444444444444444444444",
            "--raw-file-sha256",
            "daily-bars-window-0001-005930-page-01.json=sha256:5555555555555555555555555555555555555555555555555555555555555555",
            "--capture-code-commit",
            "0123456789abcdef0123456789abcdef01234567",
            "--target-through",
            "2026-12-15",
            "--allow-conflict",
            "2026-10-06:close",
        ]
    }

    #[test]
    fn correct_generation_parses_valid_flags_repeatables_and_defaults() {
        let mut flags = valid_correct_generation_flags();
        flags.extend(["--allow-conflict", "2026-10-05:volume,open"]);
        let Mode::CorrectGeneration(parsed) = parse_args_from(args(&flags)).expect("valid flags")
        else {
            panic!("expected Mode::CorrectGeneration");
        };
        assert_eq!(parsed.owner_user_id, uuid::Uuid::from_u128(1));
        assert_eq!(parsed.membership_id, uuid::Uuid::from_u128(2));
        assert_eq!(parsed.instrument_id.to_string(), "005930.KRX");
        assert_eq!(parsed.prior_generation, 1);
        assert_eq!(parsed.raw_capture_kind, OwnerEquityCaptureKind::Incremental);
        assert_eq!(parsed.raw_file_hashes.len(), 2);
        assert!(parsed.capture_entitlement_reference.is_none());
        assert!(parsed.capture_entitlement_sha256.is_none());
        assert_eq!(
            parsed.authorized_conflicts,
            vec![
                OwnerEquityOverlapConflict {
                    session_date: TradingDate::parse("2026-10-05").unwrap(),
                    changed_fields: vec![OwnerEquityBarField::Open, OwnerEquityBarField::Volume],
                },
                OwnerEquityOverlapConflict {
                    session_date: TradingDate::parse("2026-10-06").unwrap(),
                    changed_fields: vec![OwnerEquityBarField::Close],
                },
            ]
        );

        let mut explicit = valid_correct_generation_flags();
        explicit.truncate(explicit.len() - 2); // zero --allow-conflict flags
        explicit.extend([
            "--raw-capture-kind=initial",
            "--capture-entitlement-reference",
            "vault://entitlements/capture",
            "--capture-entitlement-sha256",
            "sha256:6666666666666666666666666666666666666666666666666666666666666666",
        ]);
        let Mode::CorrectGeneration(parsed_explicit) =
            parse_args_from(args(&explicit)).expect("valid explicit flags")
        else {
            panic!("expected Mode::CorrectGeneration");
        };
        assert_eq!(
            parsed_explicit.raw_capture_kind,
            OwnerEquityCaptureKind::Initial
        );
        assert_eq!(
            parsed_explicit.capture_entitlement_reference.as_deref(),
            Some("vault://entitlements/capture")
        );
        assert_eq!(
            parsed_explicit
                .capture_entitlement_sha256
                .as_ref()
                .map(ContentHash::as_str),
            Some("sha256:6666666666666666666666666666666666666666666666666666666666666666")
        );
        assert!(parsed_explicit.authorized_conflicts.is_empty());
    }

    #[test]
    fn correct_generation_rejects_invalid_flags_fields_dates_and_hashes() {
        assert_eq!(
            parse_args_from(args(&["correct-generation"])),
            Err(ConfigError::Invalid)
        );

        let base = valid_correct_generation_flags();
        for extra in [
            vec!["--unknown-flag", "1"],
            vec!["--allow-conflict", "2026-10-07:adj_close"],
            vec!["--allow-conflict", "2026-10-07:Close"],
            vec!["--allow-conflict", "2026-10-07:"],
            vec!["--allow-conflict", "2026-10-07:close,close"],
            vec!["--allow-conflict", "2026-02-30:close"],
            vec!["--allow-conflict", "2026-10-06:open"],
            vec!["--raw-capture-kind", "pinned_correction"],
            vec!["--raw-capture-kind", "INCREMENTAL"],
            vec![
                "--raw-file-sha256",
                "../evil.json=sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            ],
            vec!["--raw-file-sha256", "missing-equals"],
            vec!["--raw-file-sha256", "file.json=not-a-hash"],
            vec![
                "--raw-file-sha256",
                "reference-005930-page-01.json=sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            ],
            vec!["--prior-generation", "1"],
        ] {
            let mut flags = base.clone();
            flags.extend(extra);
            assert_eq!(parse_args_from(args(&flags)), Err(ConfigError::Invalid));
        }

        // Reject invalid prior-generation = 0, bad hash, bad instrument, or < 2 files.
        for (target, bad_value) in [
            ("--prior-generation", "0"),
            ("--instrument-id", "AAPL.US"),
            ("--raw-manifest-sha256", "sha256:short"),
            ("--target-through", "2026-12-17"),
            ("--raw-requested-end", "2026-10-05"),
            ("--owner-user-id", "00000000-0000-0000-0000-000000000000"),
        ] {
            let mut flags = base.clone();
            let pos = flags.iter().position(|flag| *flag == target).unwrap();
            flags[pos + 1] = bad_value;
            assert_eq!(parse_args_from(args(&flags)), Err(ConfigError::Invalid));
        }

        // Only 1 --raw-file-sha256 entry must fail.
        let mut one_file = base.clone();
        let file_pos = one_file
            .iter()
            .position(|flag| *flag == "--raw-file-sha256")
            .unwrap();
        one_file.drain(file_pos..file_pos + 2);
        assert_eq!(parse_args_from(args(&one_file)), Err(ConfigError::Invalid));
    }

    #[test]
    fn correct_generation_config_loads_without_kis_secrets_and_tolerates_compose_env() {
        let raw_dir = tempfile::tempdir().unwrap();
        let artifact_dir = tempfile::tempdir().unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            std::fs::set_permissions(raw_dir.path(), std::fs::Permissions::from_mode(0o750))
                .unwrap();
            std::fs::set_permissions(artifact_dir.path(), std::fs::Permissions::from_mode(0o750))
                .unwrap();
        }
        let raw_root = raw_dir.path().canonicalize().unwrap();
        let artifact_root = artifact_dir.path().canonicalize().unwrap();

        let Mode::CorrectGeneration(parsed_args) =
            parse_args_from(args(&valid_correct_generation_flags())).unwrap()
        else {
            panic!("expected Mode::CorrectGeneration");
        };
        let parsed_args = *parsed_args;

        let active_commit = "fedcba9876543210fedcba9876543210fedcba98";
        let active_entitlement_ref = "repo://docs/decisions/0005-kis-personal-use-entitlement.md";
        let active_entitlement_hash =
            "sha256:9999999999999999999999999999999999999999999999999999999999999999";

        // Succeeds with ZERO KIS secret files or coordination/WS/health env vars.
        let mut env_map: BTreeMap<&str, OsString> = BTreeMap::from([
            ("APP_ENV", OsString::from("production")),
            ("OWNER_EQUITY_V2_RAW_ROOT", raw_root.as_os_str().to_owned()),
            (
                "OWNER_EQUITY_V2_ARTIFACT_ROOT",
                artifact_root.as_os_str().to_owned(),
            ),
            ("LAGRANGE_CODE_COMMIT", OsString::from(active_commit)),
            (
                "OWNER_EQUITY_V2_ENTITLEMENT_REFERENCE",
                OsString::from(active_entitlement_ref),
            ),
            (
                "OWNER_EQUITY_V2_ENTITLEMENT_SHA256",
                OsString::from(active_entitlement_hash),
            ),
        ]);
        let config = load_correct_generation_config_with(parsed_args.clone(), |key: &str| {
            env_map.get(key).cloned()
        })
        .expect("correct-generation must load without KIS secrets");
        assert!(config.production);
        assert_eq!(config.raw_root, raw_root);
        assert_eq!(config.artifact_root, artifact_root);
        assert_eq!(
            config.request.capture_code_commit.as_str(),
            "0123456789abcdef0123456789abcdef01234567"
        );
        assert_eq!(
            config.request.materializer_code_commit.as_str(),
            active_commit
        );
        assert_eq!(
            config.request.capture_entitlement_reference,
            active_entitlement_ref
        );
        assert_eq!(
            config.request.capture_entitlement_sha256.as_str(),
            active_entitlement_hash
        );
        assert_eq!(
            config.request.active_entitlement_reference,
            active_entitlement_ref
        );
        assert_eq!(
            config.request.active_entitlement_sha256.as_str(),
            active_entitlement_hash
        );

        // Tolerates Compose-inherited KIS/coordination/WS env vars pointing to
        // nonexistent files or arbitrary values (never opens or parses them).
        env_map.insert(
            "KIS_APP_KEY_FILE",
            OsString::from("/nonexistent/kis_app_key"),
        );
        env_map.insert(
            "KIS_APP_SECRET_FILE",
            OsString::from("/nonexistent/kis_app_secret"),
        );
        env_map.insert(
            "KIS_READ_COORDINATION_MODE",
            OsString::from("shared_required"),
        );
        env_map.insert(
            "KIS_MARKET_STREAM_CREDENTIAL_SLOT_ID",
            OsString::from("not-a-uuid"),
        );
        assert!(
            load_correct_generation_config_with(parsed_args.clone(), |key: &str| {
                env_map.get(key).cloned()
            })
            .is_ok()
        );

        // Still rejects forbidden inline secret env vars.
        env_map.insert("KIS_APP_KEY", OsString::from("inline-forbidden"));
        assert!(
            load_correct_generation_config_with(parsed_args, |key: &str| env_map.get(key).cloned())
                .is_err()
        );
    }
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum QuoteBackend {
    Disabled,
    #[cfg_attr(
        not(test),
        expect(
            dead_code,
            reason = "reserved REST branch retained while release selector is WS-only"
        )
    )]
    Rest,
    MarketWs,
}

fn quote_backend(
    mode: &Mode,
    intraday_mode: IntradayQuotesMode,
    transport: IntradayQuoteTransport,
) -> QuoteBackend {
    if !matches!(mode, Mode::Daemon)
        || intraday_mode == IntradayQuotesMode::Disabled
        || transport == IntradayQuoteTransport::Rest
    {
        return QuoteBackend::Disabled;
    }
    QuoteBackend::MarketWs
}

fn intraday_quote_transport_from_env(
    mode: IntradayQuotesMode,
) -> Result<IntradayQuoteTransport, ConfigError> {
    let value = std::env::var_os("OWNER_INTRADAY_QUOTE_TRANSPORT")
        .map(|value| value.into_string().map_err(|_| ConfigError::Invalid))
        .transpose()?;
    IntradayQuoteTransport::for_mode(mode, value.as_deref()).map_err(|_| ConfigError::Invalid)
}

#[derive(Debug, Clone)]
struct MarketWsStartupPins {
    slot: uuid::Uuid,
    credential_generation: u64,
    runtime: OwnerMarketStreamRuntimeConfig,
}

fn market_ws_pins_from_values(
    slot: &str,
    grant: &str,
    contract_sha256: &str,
    credential_generation: Option<u64>,
    holder: uuid::Uuid,
) -> Result<MarketWsStartupPins, ConfigError> {
    let slot = uuid::Uuid::parse_str(slot).map_err(|_| ConfigError::Invalid)?;
    let grant = uuid::Uuid::parse_str(grant).map_err(|_| ConfigError::Invalid)?;
    let credential_generation = credential_generation
        .filter(|generation| *generation > 0)
        .ok_or(ConfigError::Invalid)?;
    let runtime = OwnerMarketStreamRuntimeConfig::from_values(
        slot,
        grant,
        contract_sha256,
        credential_generation,
        holder,
    )
    .map_err(|_| ConfigError::Invalid)?;
    Ok(MarketWsStartupPins {
        slot,
        credential_generation,
        runtime,
    })
}

fn selected_market_ws_config<F>(
    backend: QuoteBackend,
    load: F,
) -> Result<Option<MarketWsStartupPins>, ConfigError>
where
    F: FnOnce() -> Result<MarketWsStartupPins, ConfigError>,
{
    match backend {
        QuoteBackend::MarketWs => load().map(Some),
        QuoteBackend::Disabled | QuoteBackend::Rest => Ok(None),
    }
}

fn live_credential_refs(config: &Config) -> (CredentialRef, CredentialRef) {
    (
        CredentialRef::file(config.app_key_file.to_string_lossy().into_owned()),
        CredentialRef::file(config.app_secret_file.to_string_lossy().into_owned()),
    )
}

fn market_ws_credentials(
    snapshot: &ReadCredentialSnapshot,
    key_ref: &CredentialRef,
    secret_ref: &CredentialRef,
) -> Result<(kis_client::Secret<String>, kis_client::Secret<String>), ConfigError> {
    let key = kis_client::CredentialSource::resolve(snapshot, key_ref)
        .map_err(|_| ConfigError::Invalid)?;
    let secret = kis_client::CredentialSource::resolve(snapshot, secret_ref)
        .map_err(|_| ConfigError::Invalid)?;
    Ok((key, secret))
}

fn build_market_stream_runtime(
    config: &Config,
    pool: &sqlx::PgPool,
    snapshot: Option<&ReadCredentialSnapshot>,
) -> Result<OwnerMarketStreamRuntime, ConfigError> {
    if quote_backend(
        &config.mode,
        config.intraday_mode,
        config.intraday_transport,
    ) != QuoteBackend::MarketWs
    {
        return Err(ConfigError::Invalid);
    }
    let pins = config.market_ws_pins.as_ref().ok_or(ConfigError::Invalid)?;
    let snapshot = snapshot.ok_or(ConfigError::Invalid)?;
    let (key_ref, secret_ref) = live_credential_refs(config);
    let (key, secret) = market_ws_credentials(snapshot, &key_ref, &secret_ref)?;
    let domain = kis_client::market_stream_state::MarketStreamDomain::open_production(pins.slot)
        .map_err(|_| ConfigError::Invalid)?;
    let approval = kis_client::market_stream_approval::ApprovalClient::production(
        key,
        secret,
        domain,
        pins.credential_generation.to_string(),
    )
    .map_err(|_| ConfigError::Invalid)?;
    OwnerMarketStreamRuntime::new(
        job_queue::owner_equity_v2::OwnerMarketStreamRepository::new(pool.clone()),
        OwnerIntradayQuoteRepository::new(pool.clone()),
        config.session_window_source,
        approval,
        pins.runtime.clone(),
    )
    .map_err(|_| ConfigError::Invalid)
}

#[derive(Debug)]
enum QuoteTaskError {
    RestUnavailable,
    MarketWs {
        _error: job_queue::owner_equity_v2::MarketStreamRuntimeError,
    },
}

async fn run_selected_quote_startup<
    LoadRestWindows,
    StartRest,
    StartMarketWs,
    ContinueEod,
    QuoteTask,
    EodFuture,
    EodResult,
>(
    mode: &Mode,
    intraday_mode: IntradayQuotesMode,
    transport: IntradayQuoteTransport,
    load_rest_windows: LoadRestWindows,
    start_rest: StartRest,
    start_market_ws: StartMarketWs,
    continue_eod: ContinueEod,
) -> EodResult
where
    LoadRestWindows: FnOnce() -> Result<
        IntradaySessionWindowContract,
        collectors::intraday_quotes::IntradaySessionWindowError,
    >,
    StartRest: FnOnce(Arc<IntradaySessionWindowContract>) -> Option<QuoteTask>,
    StartMarketWs: FnOnce() -> Option<QuoteTask>,
    ContinueEod: FnOnce(Option<QuoteTask>) -> EodFuture,
    EodFuture: Future<Output = EodResult>,
{
    match quote_backend(mode, intraday_mode, transport) {
        QuoteBackend::Disabled => continue_eod(None).await,
        QuoteBackend::Rest => {
            run_intraday_quote_startup(
                mode,
                intraday_mode,
                load_rest_windows,
                start_rest,
                continue_eod,
            )
            .await
        }
        QuoteBackend::MarketWs => continue_eod(start_market_ws()).await,
    }
}

#[cfg(test)]
mod quote_transport_tests {
    use super::*;
    use std::cell::{Cell, RefCell};
    use std::rc::Rc;

    #[derive(Debug, Clone, Copy, PartialEq, Eq)]
    enum Event {
        StartMarketWs,
        ContinueEod,
    }

    #[derive(Debug, Clone, Copy, PartialEq, Eq)]
    enum FakeTask {
        MarketWs,
    }

    fn valid_market_ws_pins() -> MarketWsStartupPins {
        let slot = uuid::Uuid::from_u128(1);
        let grant = uuid::Uuid::from_u128(2);
        let holder = uuid::Uuid::from_u128(3);
        market_ws_pins_from_values(
            &slot.to_string(),
            &grant.to_string(),
            &"a".repeat(64),
            Some(7),
            holder,
        )
        .expect("valid fixed metadata")
    }

    #[test]
    fn quote_transport_selection_is_exclusive_across_modes() {
        for mode in [Mode::Daemon, Mode::Once, Mode::Healthcheck] {
            for intraday_mode in [IntradayQuotesMode::Disabled, IntradayQuotesMode::OwnerOnly] {
                for transport in [
                    IntradayQuoteTransport::Rest,
                    IntradayQuoteTransport::MarketWs,
                ] {
                    let expected = if !matches!(mode, Mode::Daemon)
                        || intraday_mode == IntradayQuotesMode::Disabled
                        || transport == IntradayQuoteTransport::Rest
                    {
                        QuoteBackend::Disabled
                    } else {
                        QuoteBackend::MarketWs
                    };
                    assert_eq!(quote_backend(&mode, intraday_mode, transport), expected);
                }
            }
        }
    }

    #[test]
    fn only_daemon_uses_configured_intraday_mode() {
        assert_eq!(
            effective_intraday_mode(&Mode::Daemon, IntradayQuotesMode::OwnerOnly),
            IntradayQuotesMode::OwnerOnly
        );
        for mode in [Mode::Once, Mode::Healthcheck] {
            let effective = effective_intraday_mode(&mode, IntradayQuotesMode::OwnerOnly);
            assert_eq!(effective, IntradayQuotesMode::Disabled);
            assert_eq!(
                IntradayQuoteTransport::for_mode(effective, None),
                Ok(IntradayQuoteTransport::Rest)
            );
            assert_eq!(
                quote_backend(&mode, effective, IntradayQuoteTransport::Rest),
                QuoteBackend::Disabled
            );
        }
    }

    #[test]
    fn market_ws_startup_pins_are_required_only_for_selected_daemon() {
        let mut calls = 0;
        for backend in [QuoteBackend::Disabled, QuoteBackend::Rest] {
            let result = selected_market_ws_config(backend, || {
                panic!("non-MarketWs backend must not load WS pins")
            });
            assert!(result.expect("backend does not require pins").is_none());
        }
        let loaded = selected_market_ws_config(QuoteBackend::MarketWs, || {
            calls += 1;
            Ok(valid_market_ws_pins())
        })
        .expect("selected MarketWs pins");
        assert!(loaded.is_some());
        assert_eq!(calls, 1);

        let failed = selected_market_ws_config(QuoteBackend::MarketWs, || {
            calls += 1;
            Err(ConfigError::Invalid)
        });
        assert!(matches!(failed, Err(ConfigError::Invalid)));
        assert_eq!(calls, 2);
    }

    #[test]
    fn market_ws_startup_pins_reject_invalid_metadata() {
        let slot = uuid::Uuid::from_u128(11);
        let grant = uuid::Uuid::from_u128(12);
        let holder = uuid::Uuid::from_u128(13);
        let hash = "b".repeat(64);
        assert!(
            market_ws_pins_from_values(
                &slot.to_string(),
                &grant.to_string(),
                &hash,
                Some(1),
                holder,
            )
            .is_ok()
        );
        let nil = uuid::Uuid::nil().to_string();
        for invalid_slot in ["malformed", nil.as_str()] {
            assert!(
                market_ws_pins_from_values(
                    invalid_slot,
                    &grant.to_string(),
                    &hash,
                    Some(1),
                    holder
                )
                .is_err()
            );
        }
        for invalid_grant in ["malformed", nil.as_str()] {
            assert!(
                market_ws_pins_from_values(
                    &slot.to_string(),
                    invalid_grant,
                    &hash,
                    Some(1),
                    holder
                )
                .is_err()
            );
        }
        assert!(
            market_ws_pins_from_values(
                &slot.to_string(),
                &grant.to_string(),
                &hash,
                Some(1),
                uuid::Uuid::nil(),
            )
            .is_err()
        );
        for invalid_hash in [
            format!("sha256:{hash}"),
            hash.to_ascii_uppercase(),
            "abc".to_owned(),
        ] {
            assert!(
                market_ws_pins_from_values(
                    &slot.to_string(),
                    &grant.to_string(),
                    &invalid_hash,
                    Some(1),
                    holder,
                )
                .is_err()
            );
        }
        assert!(
            market_ws_pins_from_values(&slot.to_string(), &grant.to_string(), &hash, None, holder)
                .is_err()
        );
        assert!(
            market_ws_pins_from_values(
                &slot.to_string(),
                &grant.to_string(),
                &hash,
                Some(0),
                holder
            )
            .is_err()
        );
    }

    #[tokio::test]
    async fn off_once_and_healthcheck_skip_all_quote_factories() {
        let cases = [
            (
                Mode::Once,
                IntradayQuotesMode::OwnerOnly,
                IntradayQuoteTransport::Rest,
            ),
            (
                Mode::Once,
                IntradayQuotesMode::OwnerOnly,
                IntradayQuoteTransport::MarketWs,
            ),
            (
                Mode::Healthcheck,
                IntradayQuotesMode::OwnerOnly,
                IntradayQuoteTransport::Rest,
            ),
            (
                Mode::Healthcheck,
                IntradayQuotesMode::OwnerOnly,
                IntradayQuoteTransport::MarketWs,
            ),
            (
                Mode::Daemon,
                IntradayQuotesMode::Disabled,
                IntradayQuoteTransport::Rest,
            ),
            (
                Mode::Daemon,
                IntradayQuotesMode::Disabled,
                IntradayQuoteTransport::MarketWs,
            ),
        ];
        for (mode, intraday, transport) in cases {
            let events = Rc::new(RefCell::new(Vec::new()));
            let eod_events = Rc::clone(&events);
            let output = run_selected_quote_startup(
                &mode,
                intraday,
                transport,
                || panic!("disabled backend must not load REST windows"),
                |_| -> Option<FakeTask> { panic!("disabled backend must not start REST") },
                || -> Option<FakeTask> { panic!("disabled backend must not start MarketWs") },
                move |task| async move {
                    assert!(task.is_none());
                    eod_events.borrow_mut().push(Event::ContinueEod);
                    17_u8
                },
            )
            .await;
            assert_eq!(output, 17);
            assert_eq!(*events.borrow(), vec![Event::ContinueEod]);
        }
    }

    #[tokio::test]
    async fn rest_transport_is_disabled_and_continues_eod_without_quote_startup() {
        let events = Rc::new(RefCell::new(Vec::new()));
        let eod_events = Rc::clone(&events);
        let result = run_selected_quote_startup(
            &Mode::Daemon,
            IntradayQuotesMode::OwnerOnly,
            IntradayQuoteTransport::Rest,
            || panic!("REST intraday transport must not load windows"),
            |_| -> Option<FakeTask> { panic!("REST intraday transport must not start") },
            || -> Option<FakeTask> { panic!("REST intraday transport must not start MarketWs") },
            move |task| async move {
                eod_events.borrow_mut().push(Event::ContinueEod);
                assert_eq!(task, None);
                task
            },
        )
        .await;
        assert_eq!(result, None);
        assert_eq!(*events.borrow(), vec![Event::ContinueEod]);
    }

    #[tokio::test]
    async fn market_ws_startup_skips_rest_windows_and_factory() {
        let events = Rc::new(RefCell::new(Vec::new()));
        let ws_events = Rc::clone(&events);
        let eod_events = Rc::clone(&events);
        let result = run_selected_quote_startup(
            &Mode::Daemon,
            IntradayQuotesMode::OwnerOnly,
            IntradayQuoteTransport::MarketWs,
            || panic!("MarketWs must not load REST windows"),
            |_| -> Option<FakeTask> { panic!("MarketWs must not start REST") },
            move || {
                ws_events.borrow_mut().push(Event::StartMarketWs);
                Some(FakeTask::MarketWs)
            },
            move |task| async move {
                eod_events.borrow_mut().push(Event::ContinueEod);
                task
            },
        )
        .await;
        assert_eq!(result, Some(FakeTask::MarketWs));
        assert_eq!(
            *events.borrow(),
            vec![Event::StartMarketWs, Event::ContinueEod]
        );
    }

    #[tokio::test]
    async fn market_ws_factory_failure_continues_eod_without_rest_fallback() {
        let events = Rc::new(RefCell::new(Vec::new()));
        let ws_events = Rc::clone(&events);
        let eod_events = Rc::clone(&events);
        let result = run_selected_quote_startup(
            &Mode::Daemon,
            IntradayQuotesMode::OwnerOnly,
            IntradayQuoteTransport::MarketWs,
            || panic!("failed MarketWs factory must not load REST windows"),
            |_| -> Option<FakeTask> { panic!("failed MarketWs factory must not fallback to REST") },
            move || {
                ws_events.borrow_mut().push(Event::StartMarketWs);
                None
            },
            move |task| async move {
                eod_events.borrow_mut().push(Event::ContinueEod);
                task
            },
        )
        .await;
        assert_eq!(result, None);
        assert_eq!(
            *events.borrow(),
            vec![Event::StartMarketWs, Event::ContinueEod]
        );
    }

    struct CountingCredentialSource {
        calls: Cell<usize>,
    }

    impl kis_client::CredentialSource for CountingCredentialSource {
        fn resolve(
            &self,
            reference: &CredentialRef,
        ) -> Result<kis_client::Secret<String>, kis_client::CredentialError> {
            self.calls.set(self.calls.get() + 1);
            let value = match reference {
                CredentialRef::File { path } if path == "synthetic/key" => "synthetic-key-sentinel",
                CredentialRef::File { path } if path == "synthetic/secret" => {
                    "synthetic-secret-sentinel"
                }
                _ => {
                    return Err(kis_client::CredentialError::NotFound {
                        location: "synthetic-test-reference".to_owned(),
                    });
                }
            };
            Ok(kis_client::Secret::new(value.to_owned()))
        }
    }

    #[test]
    fn market_ws_snapshot_reuses_resolved_credentials_without_reread() {
        let source = CountingCredentialSource {
            calls: Cell::new(0),
        };
        let key_ref = CredentialRef::file("synthetic/key");
        let secret_ref = CredentialRef::file("synthetic/secret");
        let snapshot =
            ReadCredentialSnapshot::resolve(&source, key_ref.clone(), secret_ref.clone(), 7)
                .expect("synthetic snapshot resolves");
        assert_eq!(source.calls.get(), 2);

        let (key, secret) = market_ws_credentials(&snapshot, &key_ref, &secret_ref)
            .expect("retained synthetic snapshot resolves");
        let key_matches = key.expose() == "synthetic-key-sentinel";
        let secret_matches = secret.expose() == "synthetic-secret-sentinel";
        drop((key, secret));
        assert!(key_matches && secret_matches, "snapshot binding changed");
        assert_eq!(source.calls.get(), 2);

        let unsupported = CredentialRef::file("synthetic/unrelated");
        assert!(market_ws_credentials(&snapshot, &unsupported, &secret_ref).is_err());
        assert!(market_ws_credentials(&snapshot, &key_ref, &unsupported).is_err());
        assert_eq!(source.calls.get(), 2);
    }
}

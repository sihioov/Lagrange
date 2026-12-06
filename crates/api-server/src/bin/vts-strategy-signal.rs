use std::{
    collections::{BTreeMap, BTreeSet},
    ffi::OsString,
    io::Write,
    path::PathBuf,
};

use auth::entitlement::Actor;
use chrono::{DateTime, FixedOffset, NaiveDate, NaiveTime, SecondsFormat, Utc};
use domain::{ContentHash, TradingDate};
use job_queue::owner_beta::{
    daily_compute::compute_owner_beta_daily_recommendation,
    daily_input::{
        OwnerBetaDailyRecommendationInputV1, OwnerBetaExecutionInput,
        decode_owner_beta_execution_input,
    },
    runner::{
        daily_ingest::{DAILY_ADMITTER_UID, DAILY_READER_GROUP, DailyIngestConfig},
        daily_runtime::DailyProcessMode,
    },
};
use market_data::{
    approve_historical_price_only_artifact,
    daily_price_only::{
        DailyPricePinsV1Wire, artifact::DailyAdmissionRoot, input::AdmittedDailyPriceInputV1,
        replay::read_sealed_daily_chain,
    },
};
use serde::Serialize;
use serde_json::Value;
use sqlx::{PgPool, postgres::PgPoolOptions};
use uuid::Uuid;

use api_server::{
    actor_tx::{require_app_service_role, require_current_owner},
    repos::{
        owner_beta::daily::{DailySignalCalendar, DailyState, DailyStateCode},
        owner_beta::{
            OwnerBetaPriceOnlyReadItemRow, OwnerBetaPriceOnlyReadRunRow,
            OwnerBetaRecommendationRepo,
        },
    },
    runtime::load_owner_beta_process_modes,
};

const SCHEMA: &str = "lagrange-vts-strategy-signal-v1";
const TARGET_INSTRUMENT: &str = "069500.KRX";
const TARGET_SYMBOL: &str = "069500";
const TARGET_WEIGHT: &str = "1.000000";
const ZERO_WEIGHT: &str = "0.000000";
const FULL_CASH: &str = "1.000000";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct SignalUnavailable;

type SignalResult<T> = Result<T, SignalUnavailable>;

#[derive(Debug, Serialize)]
struct Signal {
    schema: &'static str,
    strategy_config_id: Uuid,
    published_run_id: Uuid,
    recommendation_as_of: String,
    execution_date: String,
    observed_at: String,
    targets: [SignalTarget; 1],
}

#[derive(Debug, Serialize)]
struct SignalTarget {
    symbol: &'static str,
    weight: String,
    close_krw: i64,
}

struct Settings {
    database_url: String,
    owner_id: Uuid,
    strategy_config_id: Uuid,
    daily_config_path: PathBuf,
    daily_config_sha256: ContentHash,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct ComputedItem {
    instrument_id: String,
    rank: Option<i32>,
    target_weight: Option<String>,
    reason_codes: Vec<String>,
    factors_json: Value,
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct ComputedProjection {
    strategy_id: String,
    factor_sha256: String,
    target_sha256: String,
    cash_weight: String,
    portfolio_reasons: Vec<String>,
    items: Vec<ComputedItem>,
}

struct CurrentPublication {
    run: OwnerBetaPriceOnlyReadRunRow,
    items: Option<Vec<OwnerBetaPriceOnlyReadItemRow>>,
    execution_date: NaiveDate,
    observed_at: DateTime<Utc>,
}

#[tokio::main]
async fn main() {
    let command = parse_command(std::env::args_os().skip(1));
    let result = match command {
        Ok(Command::Signal) => run().await.map(|signal| Some(signal)),
        Ok(Command::CheckCurrent(run_id)) => check_current(run_id).await.map(|()| None),
        Err(_) => Err(SignalUnavailable),
    };
    match result {
        Ok(Some(signal)) => write_signal(&signal).unwrap_or_else(|_| fail()),
        Ok(None) => {}
        Err(_) => fail(),
    }
}

fn fail() -> ! {
    let _ = writeln!(std::io::stderr().lock(), "VTS_SIGNAL_UNAVAILABLE");
    std::process::exit(1)
}

enum Command {
    Signal,
    CheckCurrent(Uuid),
}

fn parse_command(mut args: impl Iterator<Item = OsString>) -> SignalResult<Command> {
    let Some(first) = args.next() else {
        return Ok(Command::Signal);
    };
    if first != "--check-current" {
        return Err(SignalUnavailable);
    }
    let run_id = args
        .next()
        .and_then(|value| value.into_string().ok())
        .ok_or(SignalUnavailable)
        .and_then(|value| canonical_uuid(&value))?;
    if args.next().is_some() {
        return Err(SignalUnavailable);
    }
    Ok(Command::CheckCurrent(run_id))
}

fn write_signal(signal: &Signal) -> SignalResult<()> {
    let encoded = serde_json::to_vec(signal).map_err(|_| SignalUnavailable)?;
    let mut stdout = std::io::stdout().lock();
    stdout.write_all(&encoded).map_err(|_| SignalUnavailable)?;
    stdout.write_all(b"\n").map_err(|_| SignalUnavailable)?;
    stdout.flush().map_err(|_| SignalUnavailable)
}

async fn run() -> SignalResult<Signal> {
    let settings = load_settings(|key| std::env::var_os(key))?;
    require_enabled_daily_runtime()?;

    let daily_config = DailyIngestConfig::from_pinned_file(
        &settings.daily_config_path,
        &settings.daily_config_sha256,
    )
    .map_err(|_| SignalUnavailable)?;
    if daily_config.owner() != settings.owner_id {
        return Err(SignalUnavailable);
    }
    let policy_sha256 = daily_config.policy().sha256().as_str().to_owned();

    let pool = PgPoolOptions::new()
        .max_connections(3)
        .connect(&settings.database_url)
        .await
        .map_err(|_| SignalUnavailable)?;
    let initial = current_publication(&pool, &settings, &policy_sha256, None, true).await?;
    let initial_run = initial.run;
    let initial_items = initial.items.ok_or(SignalUnavailable)?;
    let run_id = initial_run.id;
    let pins = daily_pins(&initial_run, &policy_sha256)?;
    let daily_input = daily_input(&initial_run, settings.strategy_config_id, &pins)?;
    validate_supported_strategy(&initial_run, &daily_input)?;

    let historical_root = daily_config.historical_path().to_path_buf();
    let admitted_root = daily_config.admission_path().to_path_buf();
    let policy = daily_config.policy();
    let replay_limits = daily_config.replay_limits();
    let (projection, close_krw) = tokio::task::block_in_place(|| {
        recompute_projection(
            &historical_root,
            &admitted_root,
            &pins,
            policy,
            replay_limits,
            &daily_input,
        )
    })?;
    validate_saved_projection(
        run_id,
        initial_run.factor_snapshot_sha256.as_deref(),
        initial_run.target_snapshot_sha256.as_deref(),
        initial_run.cash_weight.as_deref(),
        &initial_items,
        &projection,
    )?;
    let weight = single_symbol_weight(&projection)?;

    // The full filesystem replay can take minutes. Recheck the same scoped
    // database authority and the exact publication after it.
    let current = current_publication(&pool, &settings, &policy_sha256, Some(run_id), true).await?;
    if current.run != initial_run || current.items.as_deref() != Some(initial_items.as_slice()) {
        return Err(SignalUnavailable);
    }

    Ok(Signal {
        schema: SCHEMA,
        strategy_config_id: settings.strategy_config_id,
        published_run_id: current.run.id,
        recommendation_as_of: current.run.as_of.format("%Y-%m-%d").to_string(),
        execution_date: current.execution_date.format("%Y-%m-%d").to_string(),
        observed_at: current
            .observed_at
            .to_rfc3339_opts(SecondsFormat::AutoSi, true),
        targets: [SignalTarget {
            symbol: TARGET_SYMBOL,
            weight,
            close_krw,
        }],
    })
}

async fn check_current(expected_run_id: Uuid) -> SignalResult<()> {
    let settings = load_settings(|key| std::env::var_os(key))?;
    require_enabled_daily_runtime()?;
    let daily_config = DailyIngestConfig::from_pinned_file(
        &settings.daily_config_path,
        &settings.daily_config_sha256,
    )
    .map_err(|_| SignalUnavailable)?;
    if daily_config.owner() != settings.owner_id {
        return Err(SignalUnavailable);
    }
    let policy_sha256 = daily_config.policy().sha256().as_str().to_owned();

    let pool = PgPoolOptions::new()
        .max_connections(3)
        .connect(&settings.database_url)
        .await
        .map_err(|_| SignalUnavailable)?;
    // Two DB-only reads bound publication replacement during preflight. Both
    // share the exact current-owner, rights and calendar gate used for signal.
    let first = current_publication(
        &pool,
        &settings,
        &policy_sha256,
        Some(expected_run_id),
        false,
    )
    .await?;
    let second = current_publication(
        &pool,
        &settings,
        &policy_sha256,
        Some(expected_run_id),
        false,
    )
    .await?;
    if first.run != second.run
        || first.execution_date != second.execution_date
        || second.observed_at < first.observed_at
    {
        return Err(SignalUnavailable);
    }
    Ok(())
}

async fn current_publication(
    pool: &PgPool,
    settings: &Settings,
    policy_sha256: &str,
    expected_run_id: Option<Uuid>,
    include_items: bool,
) -> SignalResult<CurrentPublication> {
    require_app_service_role(pool)
        .await
        .map_err(|_| SignalUnavailable)?;
    let actor = Actor::owner(settings.owner_id.to_string());
    if require_current_owner(pool, &actor)
        .await
        .map_err(|_| SignalUnavailable)?
        != settings.owner_id
    {
        return Err(SignalUnavailable);
    }
    let repository = OwnerBetaRecommendationRepo::new(pool.clone());
    let first_state = read_daily_state(&repository, &actor, settings.strategy_config_id).await?;
    let run_id = first_state.published_run_id.ok_or(SignalUnavailable)?;
    require_expected_run(expected_run_id, run_id)?;
    let (run, items) = if include_items {
        let (run, items) = repository
            .get_price_only_run(&actor, run_id)
            .await
            .map_err(|_| SignalUnavailable)?;
        (run, Some(items))
    } else {
        (
            repository
                .get_price_only_run_header(&actor, run_id)
                .await
                .map_err(|_| SignalUnavailable)?,
            None,
        )
    };
    validate_run_identity(&first_state, &run, settings.strategy_config_id)?;
    let pins = daily_pins(&run, policy_sha256)?;
    let input = daily_input(&run, settings.strategy_config_id, &pins)?;
    validate_supported_strategy(&run, &input)?;

    // Sample CURRENT after loading the immutable run. The direct SQL gate
    // checks exact control-linked rights and the complete approved calendar.
    let state = read_daily_state(&repository, &actor, settings.strategy_config_id).await?;
    validate_run_identity(&state, &run, settings.strategy_config_id)?;
    if state.published_run_id != Some(run_id) || state.observed_at < first_state.observed_at {
        return Err(SignalUnavailable);
    }
    if require_current_owner(pool, &actor)
        .await
        .map_err(|_| SignalUnavailable)?
        != settings.owner_id
    {
        return Err(SignalUnavailable);
    }
    let calendar = repository
        .read_vts_signal_calendar(&actor, policy_sha256, run.as_of)
        .await
        .map_err(|_| SignalUnavailable)?;
    validate_calendar_observation(state.observed_at, calendar)?;
    Ok(CurrentPublication {
        run,
        items,
        execution_date: calendar.execution_date,
        observed_at: calendar.observed_at,
    })
}

fn load_settings(get: impl Fn(&str) -> Option<OsString>) -> SignalResult<Settings> {
    let database_url = required_text(&get, "DATABASE_URL")?;
    let owner_id = canonical_uuid(&required_text(&get, "VTS_STRATEGY_SIGNAL_OWNER_USER_ID")?)?;
    let strategy_config_id = canonical_uuid(&required_text(
        &get,
        "VTS_STRATEGY_SIGNAL_STRATEGY_CONFIG_ID",
    )?)?;
    let daily_config_path = PathBuf::from(required_text(&get, "PRICE_BETA_DAILY_CONFIG_FILE")?);
    if !daily_config_path.is_absolute() || daily_config_path.as_os_str().is_empty() {
        return Err(SignalUnavailable);
    }
    let raw_hash = required_text(&get, "PRICE_BETA_DAILY_CONFIG_SHA256")?;
    let daily_config_sha256 = ContentHash::parse(&raw_hash).map_err(|_| SignalUnavailable)?;
    if daily_config_sha256.as_str() != raw_hash {
        return Err(SignalUnavailable);
    }
    Ok(Settings {
        database_url,
        owner_id,
        strategy_config_id,
        daily_config_path,
        daily_config_sha256,
    })
}

fn required_text(get: &impl Fn(&str) -> Option<OsString>, key: &str) -> SignalResult<String> {
    let value = get(key).ok_or(SignalUnavailable)?;
    let value = value.into_string().map_err(|_| SignalUnavailable)?;
    if value.is_empty() || value.trim() != value {
        return Err(SignalUnavailable);
    }
    Ok(value)
}

fn canonical_uuid(value: &str) -> SignalResult<Uuid> {
    let parsed = Uuid::parse_str(value).map_err(|_| SignalUnavailable)?;
    if parsed.is_nil() || parsed.to_string() != value {
        return Err(SignalUnavailable);
    }
    Ok(parsed)
}

fn require_enabled_daily_runtime() -> SignalResult<()> {
    let (access, _) = load_owner_beta_process_modes().map_err(|_| SignalUnavailable)?;
    if !access.requires_owner()
        || std::env::var_os("OWNER_BETA_PRICE_INPUT_MODE_FILE").is_some()
        || std::env::var("OWNER_BETA_PRICE_INPUT_MODE").ok().as_deref() != Some("sealed_v1")
        || std::env::var_os("OWNER_BETA_DAILY_MODE_FILE").is_some()
        || std::env::var_os("PRICE_BETA_DAILY_MODE_FILE").is_some()
        || DailyProcessMode::parse(std::env::var("OWNER_BETA_DAILY_MODE").ok().as_deref())
            .map_err(|_| SignalUnavailable)?
            != DailyProcessMode::OwnerOnly
        || std::env::var("PRICE_BETA_DAILY_MODE").ok().as_deref() != Some("owner_only")
    {
        return Err(SignalUnavailable);
    }
    Ok(())
}

async fn read_daily_state(
    repository: &OwnerBetaRecommendationRepo,
    actor: &Actor,
    strategy_config_id: Uuid,
) -> SignalResult<DailyState> {
    let state = repository
        .read_daily_state(actor, strategy_config_id, DailyProcessMode::OwnerOnly)
        .await
        .map_err(|error| map_daily_state_error(error))?;
    Ok(state)
}

fn map_daily_state_error(_: api_server::TenancyError) -> SignalUnavailable {
    SignalUnavailable
}

fn require_expected_run(expected: Option<Uuid>, current: Uuid) -> SignalResult<()> {
    if expected.is_some_and(|id| id != current) {
        Err(SignalUnavailable)
    } else {
        Ok(())
    }
}

fn validate_calendar_observation(
    daily_observed_at: DateTime<Utc>,
    calendar: DailySignalCalendar,
) -> SignalResult<()> {
    let seoul = FixedOffset::east_opt(9 * 60 * 60).ok_or(SignalUnavailable)?;
    let sampled_local = calendar.observed_at.with_timezone(&seoul);
    let daily_local = daily_observed_at.with_timezone(&seoul);
    let cutoff = NaiveTime::from_hms_opt(16, 30, 0).ok_or(SignalUnavailable)?;
    if calendar.execution_date != calendar.today
        || calendar.observed_at < daily_observed_at
        || daily_local.date_naive() != calendar.today
        || sampled_local.date_naive() != calendar.today
        || sampled_local.time() >= cutoff
    {
        return Err(SignalUnavailable);
    }
    Ok(())
}

fn validate_run_identity(
    state: &DailyState,
    run: &OwnerBetaPriceOnlyReadRunRow,
    strategy_config_id: Uuid,
) -> SignalResult<()> {
    let as_of = run.as_of;
    let identity_matches = state.enabled
        && state.runtime_enabled
        && state.state == DailyStateCode::Current
        && state.reason_code.is_none()
        && state.expected_session == Some(as_of)
        && state.data_support_end == Some(as_of)
        && state.recommendation_as_of == Some(as_of)
        && state.published_run_id == Some(run.id)
        && state.current_reservation_run_id == Some(run.id)
        && state.published_at == run.finished_at
        && state.input_kind == Some("owner_beta_daily_etf11_price_only_v1")
        && state.trigger_kind == Some("DAILY")
        && run.strategy_config_id == strategy_config_id
        && run.id != Uuid::nil()
        && run.status == "SUCCEEDED"
        && run.input_kind == "owner_beta_daily_etf11_price_only_v1"
        && run.trigger_kind == "DAILY"
        && run.capability == "PRICE_RETURN_ONLY"
        && run.audience == "OWNER_ONLY"
        && run.vendor_snapshot
        && !run.strict_pit
        && run
            .finished_at
            .is_some_and(|finished| finished <= state.observed_at)
        && run.daily_binding
        && run.job_type.as_deref() == Some("owner_beta_price_recommendation")
        && run.job_payload.is_some()
        && run.daily_pins.is_some()
        && run.daily_config_epoch.is_some()
        && run.daily_activation_epoch.is_some()
        && run.daily_trigger_version.as_deref()
            == Some(job_queue::owner_beta::daily_input::OWNER_BETA_DAILY_TRIGGER_VERSION);
    if identity_matches {
        Ok(())
    } else {
        Err(SignalUnavailable)
    }
}

fn daily_pins(
    run: &OwnerBetaPriceOnlyReadRunRow,
    policy_sha256: &str,
) -> SignalResult<DailyPricePinsV1Wire> {
    let pins: DailyPricePinsV1Wire =
        serde_json::from_value(run.daily_pins.clone().ok_or(SignalUnavailable)?)
            .map_err(|_| SignalUnavailable)?;
    if pins.policy_sha256.as_str() != policy_sha256 {
        return Err(SignalUnavailable);
    }
    Ok(pins)
}

fn daily_input(
    run: &OwnerBetaPriceOnlyReadRunRow,
    strategy_config_id: Uuid,
    pins: &DailyPricePinsV1Wire,
) -> SignalResult<OwnerBetaDailyRecommendationInputV1> {
    let payload = serde_json::to_vec(run.job_payload.as_ref().ok_or(SignalUnavailable)?)
        .map_err(|_| SignalUnavailable)?;
    let OwnerBetaExecutionInput::Daily(input) =
        decode_owner_beta_execution_input(&payload).map_err(|_| SignalUnavailable)?
    else {
        return Err(SignalUnavailable);
    };
    if input.run_id() != run.id
        || input.strategy_config_id() != strategy_config_id
        || input.as_of().as_naive_date() != run.as_of
        || input.config_epoch() != run.daily_config_epoch.ok_or(SignalUnavailable)?
        || input.activation_epoch() != run.daily_activation_epoch.ok_or(SignalUnavailable)?
        || input.pins().content_sha256().as_str() != pins.content_sha256.as_str()
        || input.pins().manifest_sha256().as_str() != pins.manifest_sha256.as_str()
        || input.pins().admission_sha256().as_str() != pins.admission_sha256.as_str()
        || input.pins().policy_sha256().as_str() != pins.policy_sha256.as_str()
        || input.strategy_snapshot().strategy_id() != run.strategy_id
        || input.strategy_snapshot().strategy_version() != run.strategy_version
        || input.strategy_snapshot().config_json() != &run.strategy_config_json
        || input.strategy_snapshot().config_sha256().as_str() != run.strategy_config_sha256
    {
        return Err(SignalUnavailable);
    }
    Ok(input)
}

fn validate_supported_strategy(
    run: &OwnerBetaPriceOnlyReadRunRow,
    input: &OwnerBetaDailyRecommendationInputV1,
) -> SignalResult<()> {
    let config = input.strategy_snapshot().config_json();
    if run.strategy_id != input.strategy_snapshot().strategy_id()
        || run.strategy_version != input.strategy_snapshot().strategy_version()
        || !supported_strategy_config(&run.strategy_id, &run.strategy_version, config)
    {
        return Err(SignalUnavailable);
    }
    Ok(())
}

fn supported_strategy_config(strategy_id: &str, strategy_version: &str, config: &Value) -> bool {
    if strategy_version != "1.0.0"
        || config.get("benchmark_instrument").and_then(Value::as_str) != Some(TARGET_INSTRUMENT)
    {
        return false;
    }
    let Some(config_keys) = config
        .as_object()
        .map(|object| object.keys().map(String::as_str).collect::<BTreeSet<_>>())
    else {
        return false;
    };
    match strategy_id {
        "trend_following" => {
            let fast = config
                .get("fast_ma")
                .and_then(Value::as_u64)
                .unwrap_or_default();
            let slow = config
                .get("slow_ma")
                .and_then(Value::as_u64)
                .unwrap_or_default();
            if config_keys != BTreeSet::from(["benchmark_instrument", "fast_ma", "slow_ma"])
                || !(5..=250).contains(&fast)
                || !(10..=500).contains(&slow)
                || fast >= slow
            {
                return false;
            }
            true
        }
        "buy_and_hold" => {
            let target_weight = config
                .get("target_weight")
                .and_then(Value::as_f64)
                .unwrap_or_default();
            let base_keys = BTreeSet::from(["benchmark_instrument", "target_weight"]);
            let cadence_keys =
                BTreeSet::from(["benchmark_instrument", "rebalance_cadence", "target_weight"]);
            let cadence_is_supported = config_keys == base_keys
                || config_keys == cadence_keys
                    && config.get("rebalance_cadence").and_then(Value::as_str) == Some("none");
            if !cadence_is_supported || !(target_weight > 0.0 && target_weight <= 1.0) {
                return false;
            }
            true
        }
        _ => false,
    }
}

fn recompute_projection(
    historical_root: &std::path::Path,
    admitted_root: &std::path::Path,
    pins: &DailyPricePinsV1Wire,
    policy: &market_data::daily_price_only::admission::PinnedDailyPolicy,
    replay_limits: market_data::daily_price_only::replay::DailyReplayLimits,
    input: &OwnerBetaDailyRecommendationInputV1,
) -> SignalResult<(ComputedProjection, i64)> {
    let base =
        approve_historical_price_only_artifact(historical_root).map_err(|_| SignalUnavailable)?;
    let root = DailyAdmissionRoot::open(admitted_root, DAILY_ADMITTER_UID, DAILY_READER_GROUP)
        .map_err(|_| SignalUnavailable)?;
    let chain = read_sealed_daily_chain(&root, pins, &base, policy, replay_limits, || true)
        .map_err(|_| SignalUnavailable)?;
    let admitted = chain.admitted().map_err(|_| SignalUnavailable)?;
    input
        .validate_admitted(&admitted)
        .map_err(|_| SignalUnavailable)?;
    let computation =
        compute_owner_beta_daily_recommendation(&admitted, input).map_err(|_| SignalUnavailable)?;
    input
        .validate_factor_snapshot(computation.factor_snapshot())
        .map_err(|_| SignalUnavailable)?;
    computation
        .target_snapshot()
        .validate_hash()
        .map_err(|_| SignalUnavailable)?;
    let close_krw = exact_unadjusted_close_krw(&admitted, input.as_of())?;
    admitted.revalidate().map_err(|_| SignalUnavailable)?;
    Ok((ComputedProjection::from(&computation), close_krw))
}

impl From<&job_queue::owner_beta::daily_compute::OwnerBetaDailyComputation> for ComputedProjection {
    fn from(computation: &job_queue::owner_beta::daily_compute::OwnerBetaDailyComputation) -> Self {
        let target = computation.target_snapshot();
        Self {
            strategy_id: target.strategy_id().to_owned(),
            factor_sha256: computation.factor_snapshot().hash.as_str().to_owned(),
            target_sha256: target.target_snapshot_sha256().as_str().to_owned(),
            cash_weight: target.cash_weight(),
            portfolio_reasons: target
                .portfolio_reasons()
                .iter()
                .map(|reason| reason.code().to_owned())
                .collect(),
            items: target
                .items()
                .iter()
                .map(|item| ComputedItem {
                    instrument_id: item.instrument_id().to_owned(),
                    rank: item.rank().and_then(|rank| i32::try_from(rank).ok()),
                    target_weight: item.target_weight(),
                    reason_codes: item
                        .reasons()
                        .iter()
                        .map(|reason| reason.code().to_owned())
                        .collect(),
                    factors_json: serde_json::to_value(item.factors()).unwrap_or(Value::Null),
                })
                .collect(),
        }
    }
}

fn exact_unadjusted_close_krw(
    admitted: &AdmittedDailyPriceInputV1<'_, '_>,
    as_of: TradingDate,
) -> SignalResult<i64> {
    let mut matching = admitted
        .bars()
        .iter()
        .filter(|bar| bar.instrument_id.as_str() == TARGET_INSTRUMENT && bar.session_date == as_of);
    let bar = matching.next().ok_or(SignalUnavailable)?;
    if matching.next().is_some() || !bar.raw_close.is_positive() || !bar.raw_close.is_integer() {
        return Err(SignalUnavailable);
    }
    let close = bar
        .raw_close
        .with_scale(0)
        .map_err(|_| SignalUnavailable)?
        .bits();
    i64::try_from(close).map_err(|_| SignalUnavailable)
}

fn validate_saved_projection(
    run_id: Uuid,
    factor_sha256: Option<&str>,
    target_sha256: Option<&str>,
    cash_weight: Option<&str>,
    saved_items: &[OwnerBetaPriceOnlyReadItemRow],
    computed: &ComputedProjection,
) -> SignalResult<()> {
    if factor_sha256 != Some(computed.factor_sha256.as_str())
        || target_sha256 != Some(computed.target_sha256.as_str())
        || cash_weight != Some(computed.cash_weight.as_str())
        || !persisted_items_match(run_id, saved_items, computed)
    {
        return Err(SignalUnavailable);
    }
    Ok(())
}

fn persisted_items_match(
    run_id: Uuid,
    saved_items: &[OwnerBetaPriceOnlyReadItemRow],
    computed: &ComputedProjection,
) -> bool {
    if saved_items.len() != computed.items.len() {
        return false;
    }
    let saved_by_id = saved_items
        .iter()
        .map(|item| (item.instrument_id.as_str(), item))
        .collect::<BTreeMap<_, _>>();
    if saved_by_id.len() != saved_items.len() {
        return false;
    }
    computed.items.iter().all(|item| {
        let Some(saved) = saved_by_id.get(item.instrument_id.as_str()) else {
            return false;
        };
        let excluded = item.target_weight.is_none();
        let expected_weight = item.target_weight.as_deref().unwrap_or(ZERO_WEIGHT);
        let expected_reasons = Value::Array(
            item.reason_codes
                .iter()
                .cloned()
                .map(Value::String)
                .collect(),
        );
        saved.recommendation_run_id == run_id
            && saved.rank == item.rank
            && saved.target_weight.as_deref() == Some(expected_weight)
            && saved.excluded == excluded
            && saved.exclusion_reason.as_deref()
                == if excluded {
                    item.reason_codes.first().map(String::as_str)
                } else {
                    None
                }
            && saved.reason_codes == expected_reasons
            && saved.factors_json == item.factors_json
    })
}

fn single_symbol_weight(computed: &ComputedProjection) -> SignalResult<String> {
    let expected_instruments = market_data::KR_ETF_CORE_SYMBOLS
        .iter()
        .map(|symbol| format!("{symbol}.KRX"))
        .collect::<BTreeSet<_>>();
    let actual_instruments = computed
        .items
        .iter()
        .map(|item| item.instrument_id.clone())
        .collect::<BTreeSet<_>>();
    if computed.items.len() != expected_instruments.len()
        || actual_instruments != expected_instruments
    {
        return Err(SignalUnavailable);
    }
    let invested = computed
        .items
        .iter()
        .filter(|item| item.target_weight.is_some())
        .collect::<Vec<_>>();
    match computed.strategy_id.as_str() {
        "trend_following" => match computed.cash_weight.as_str() {
            "0.000000"
                if computed.portfolio_reasons.is_empty()
                    && invested.len() == 1
                    && invested[0].instrument_id == TARGET_INSTRUMENT
                    && invested[0].target_weight.as_deref() == Some(TARGET_WEIGHT)
                    && invested[0].reason_codes == ["TREND_POSITIVE"] =>
            {
                Ok(TARGET_WEIGHT.to_owned())
            }
            FULL_CASH
                if computed.portfolio_reasons == ["TREND_NEGATIVE_CASH"]
                    && invested.is_empty()
                    && computed
                        .items
                        .iter()
                        .all(|item| item.target_weight.is_none()) =>
            {
                Ok(ZERO_WEIGHT.to_owned())
            }
            _ => Err(SignalUnavailable),
        },
        "buy_and_hold" => {
            let [selected] = invested.as_slice() else {
                return Err(SignalUnavailable);
            };
            if selected.instrument_id != TARGET_INSTRUMENT
                || selected.rank != Some(1)
                || selected.reason_codes != ["BENCHMARK_HELD"]
                || !computed
                    .items
                    .iter()
                    .filter(|item| item.instrument_id != TARGET_INSTRUMENT)
                    .all(|item| item.target_weight.is_none())
            {
                return Err(SignalUnavailable);
            }
            let weight = selected.target_weight.as_deref().ok_or(SignalUnavailable)?;
            let weight_ppm = parse_weight_ppm(weight).ok_or(SignalUnavailable)?;
            let cash_ppm = parse_weight_ppm(&computed.cash_weight).ok_or(SignalUnavailable)?;
            if weight_ppm <= 0 || weight_ppm + cash_ppm != 1_000_000 {
                return Err(SignalUnavailable);
            }
            if weight_ppm == 1_000_000 {
                if cash_ppm != 0 || !computed.portfolio_reasons.is_empty() {
                    return Err(SignalUnavailable);
                }
            } else if computed.portfolio_reasons != ["CASH_FLOOR_APPLIED"] {
                return Err(SignalUnavailable);
            }
            Ok(weight.to_owned())
        }
        _ => Err(SignalUnavailable),
    }
}

fn parse_weight_ppm(value: &str) -> Option<i64> {
    let bytes = value.as_bytes();
    if bytes.len() != 8
        || bytes[1] != b'.'
        || !bytes[0].is_ascii_digit()
        || !bytes[2..].iter().all(u8::is_ascii_digit)
    {
        return None;
    }
    let whole = i64::from(bytes[0] - b'0');
    let fraction = std::str::from_utf8(&bytes[2..]).ok()?.parse::<i64>().ok()?;
    Some(whole * 1_000_000 + fraction)
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::{TimeZone, Utc};
    use serde_json::json;

    fn projection(exit: bool) -> ComputedProjection {
        let mut items = market_data::KR_ETF_CORE_SYMBOLS
            .iter()
            .map(|symbol| ComputedItem {
                instrument_id: format!("{symbol}.KRX"),
                rank: None,
                target_weight: None,
                reason_codes: vec!["NOT_SELECTED_BY_STRATEGY".to_owned()],
                factors_json: json!({}),
            })
            .collect::<Vec<_>>();
        if !exit {
            let benchmark = items
                .iter_mut()
                .find(|item| item.instrument_id == TARGET_INSTRUMENT)
                .expect("benchmark universe item");
            benchmark.rank = Some(1);
            benchmark.target_weight = Some(TARGET_WEIGHT.to_owned());
            benchmark.reason_codes = vec!["TREND_POSITIVE".to_owned()];
        }
        ComputedProjection {
            strategy_id: "trend_following".to_owned(),
            factor_sha256: "sha256:factor".to_owned(),
            target_sha256: "sha256:target".to_owned(),
            cash_weight: if exit { FULL_CASH } else { "0.000000" }.to_owned(),
            portfolio_reasons: if exit {
                vec!["TREND_NEGATIVE_CASH".to_owned()]
            } else {
                Vec::new()
            },
            items,
        }
    }

    fn buy_and_hold_projection(weight: &str) -> ComputedProjection {
        let mut result = projection(false);
        result.strategy_id = "buy_and_hold".to_owned();
        let item = result
            .items
            .iter_mut()
            .find(|item| item.instrument_id == TARGET_INSTRUMENT)
            .expect("benchmark item");
        item.target_weight = Some(weight.to_owned());
        item.reason_codes = vec!["BENCHMARK_HELD".to_owned()];
        result.cash_weight = match weight {
            "0.500000" => "0.500000".to_owned(),
            TARGET_WEIGHT => "0.000000".to_owned(),
            _ => FULL_CASH.to_owned(),
        };
        result.portfolio_reasons = if result.cash_weight == "0.000000" {
            Vec::new()
        } else {
            vec!["CASH_FLOOR_APPLIED".to_owned()]
        };
        result
    }

    fn saved(projection: &ComputedProjection, run_id: Uuid) -> Vec<OwnerBetaPriceOnlyReadItemRow> {
        projection
            .items
            .iter()
            .map(|item| {
                let excluded = item.target_weight.is_none();
                OwnerBetaPriceOnlyReadItemRow {
                    recommendation_run_id: run_id,
                    instrument_id: item.instrument_id.clone(),
                    instrument_name: None,
                    instrument_asset_class: None,
                    rank: item.rank,
                    // The Daily SQL representation is exact zero for excluded
                    // rows; the HTTP response omits the excluded weight.
                    target_weight: Some(
                        item.target_weight
                            .as_deref()
                            .unwrap_or(ZERO_WEIGHT)
                            .to_owned(),
                    ),
                    reason_codes: Value::Array(
                        item.reason_codes
                            .iter()
                            .cloned()
                            .map(Value::String)
                            .collect(),
                    ),
                    factors_json: item.factors_json.clone(),
                    excluded,
                    exclusion_reason: excluded
                        .then(|| item.reason_codes.first().cloned())
                        .flatten(),
                }
            })
            .collect()
    }

    #[test]
    fn rights_revocation_and_stale_daily_state_produce_no_signal() {
        assert!(map_daily_state_error(api_server::TenancyError::Forbidden).eq(&SignalUnavailable));
        let state = state(DailyStateCode::Stale);
        let run = state_run_identity();
        assert!(validate_run_identity(&state, &run, run.strategy_config_id).is_err());
    }

    #[test]
    fn positive_single_symbol_projection_matches_published_rows() {
        let run_id = Uuid::from_u128(1);
        let computed = projection(false);
        let saved = saved(&computed, run_id);
        assert!(persisted_items_match(run_id, &saved, &computed));
        assert_eq!(
            single_symbol_weight(&computed),
            Ok(TARGET_WEIGHT.to_owned())
        );
    }

    #[test]
    fn validated_buy_and_hold_fraction_preserves_exact_weight_and_cash() {
        let computed = buy_and_hold_projection("0.500000");
        assert_eq!(single_symbol_weight(&computed), Ok("0.500000".to_owned()));

        let zero = buy_and_hold_projection(ZERO_WEIGHT);
        assert!(single_symbol_weight(&zero).is_err());
    }

    #[test]
    fn daily_excluded_sql_zero_is_verified_but_never_inferred_as_an_exit() {
        let run_id = Uuid::from_u128(1);
        let computed = projection(true);
        let saved = saved(&computed, run_id);
        assert!(persisted_items_match(run_id, &saved, &computed));
        assert_eq!(single_symbol_weight(&computed), Ok(ZERO_WEIGHT.to_owned()));

        let mut wrong_null = saved.clone();
        wrong_null
            .iter_mut()
            .find(|item| item.excluded)
            .expect("excluded item")
            .target_weight = None;
        assert!(!persisted_items_match(run_id, &wrong_null, &computed));

        let mut missing_reason = computed.clone();
        missing_reason.portfolio_reasons = vec!["ALL_CASH_NO_ELIGIBLE".to_owned()];
        assert!(single_symbol_weight(&missing_reason).is_err());
        let mut invested_other = computed;
        let other = invested_other
            .items
            .iter_mut()
            .find(|item| item.instrument_id != TARGET_INSTRUMENT)
            .expect("other universe item");
        other.target_weight = Some(TARGET_WEIGHT.to_owned());
        assert!(single_symbol_weight(&invested_other).is_err());
    }

    #[test]
    fn canonical_owner_and_config_ids_are_required() {
        assert!(canonical_uuid("00000000-0000-4000-8000-000000000001").is_ok());
        assert!(canonical_uuid("00000000-0000-4000-8000-000000000000").is_err());
        assert!(canonical_uuid("00000000000040008000000000000001").is_err());
    }

    #[test]
    fn malformed_check_current_arguments_are_rejected() {
        assert!(matches!(
            parse_command(std::iter::empty()),
            Ok(Command::Signal)
        ));
        assert!(parse_command([OsString::from("--check-current")].into_iter()).is_err());
        assert!(
            parse_command([OsString::from("--check-current"), OsString::from("bad")].into_iter())
                .is_err()
        );
        assert!(parse_command([OsString::from("--unknown")].into_iter()).is_err());
        assert!(
            parse_command(
                [
                    OsString::from("--check-current"),
                    OsString::from("00000000-0000-4000-8000-000000000001"),
                    OsString::from("extra")
                ]
                .into_iter()
            )
            .is_err()
        );
    }

    #[test]
    fn check_current_rejects_a_replaced_publication_id() {
        let current = Uuid::from_u128(1);
        assert!(require_expected_run(Some(current), current).is_ok());
        assert!(require_expected_run(Some(Uuid::from_u128(2)), current).is_err());
    }

    #[test]
    fn supported_single_symbol_configs_require_exact_069500_strategy_inputs() {
        assert!(supported_strategy_config(
            "trend_following",
            "1.0.0",
            &json!({"benchmark_instrument":"069500.KRX","fast_ma":37,"slow_ma":123})
        ));
        assert!(!supported_strategy_config(
            "trend_following",
            "1.0.0",
            &json!({"benchmark_instrument":"069500.KRX","fast_ma":200,"slow_ma":50})
        ));
        assert!(supported_strategy_config(
            "buy_and_hold",
            "1.0.0",
            &json!({"benchmark_instrument":"069500.KRX","target_weight":0.5,"rebalance_cadence":"none"})
        ));
        assert!(!supported_strategy_config(
            "buy_and_hold",
            "1.0.0",
            &json!({"benchmark_instrument":"069500.KRX","target_weight":0})
        ));
        assert!(!supported_strategy_config(
            "buy_and_hold",
            "1.0.0",
            &json!({"benchmark_instrument":"069500.KRX","target_weight":0.5,"rebalance_cadence":"monthly"})
        ));
        assert!(!supported_strategy_config(
            "relative_momentum",
            "1.0.0",
            &json!({"benchmark_instrument":"069500.KRX","top_n":1})
        ));
    }

    #[test]
    fn final_calendar_observation_cannot_cross_the_seoul_cutoff_or_day() {
        let today = NaiveDate::from_ymd_opt(2026, 12, 5).expect("date");
        let daily = Utc.with_ymd_and_hms(2026, 12, 5, 7, 29, 59).unwrap();
        let before_cutoff = DailySignalCalendar {
            observed_at: daily + chrono::Duration::milliseconds(500),
            today,
            execution_date: today,
        };
        assert!(validate_calendar_observation(daily, before_cutoff).is_ok());

        let at_cutoff = DailySignalCalendar {
            observed_at: Utc.with_ymd_and_hms(2026, 12, 5, 7, 30, 0).unwrap(),
            today,
            execution_date: today,
        };
        assert!(validate_calendar_observation(daily, at_cutoff).is_err());

        let previous_day = Utc.with_ymd_and_hms(2026, 12, 4, 14, 59, 59).unwrap();
        assert!(validate_calendar_observation(previous_day, before_cutoff).is_err());
    }

    fn state(code: DailyStateCode) -> DailyState {
        DailyState {
            enabled: true,
            runtime_enabled: true,
            expected_session: Some(NaiveDate::from_ymd_opt(2026, 12, 4).expect("date")),
            data_support_end: Some(NaiveDate::from_ymd_opt(2026, 12, 4).expect("date")),
            recommendation_as_of: Some(NaiveDate::from_ymd_opt(2026, 12, 4).expect("date")),
            published_run_id: Some(Uuid::from_u128(1)),
            published_at: Some(Utc.with_ymd_and_hms(2026, 12, 4, 9, 0, 0).unwrap()),
            input_kind: Some("owner_beta_daily_etf11_price_only_v1"),
            trigger_kind: Some("DAILY"),
            current_reservation_run_id: Some(Uuid::from_u128(1)),
            state: code,
            reason_code: None,
            data_due_at: None,
            observed_at: Utc.with_ymd_and_hms(2026, 12, 4, 9, 1, 0).unwrap(),
        }
    }

    fn state_run_identity() -> OwnerBetaPriceOnlyReadRunRow {
        OwnerBetaPriceOnlyReadRunRow {
            id: Uuid::from_u128(1),
            job_id: Uuid::from_u128(2),
            strategy_config_id: Uuid::from_u128(4),
            strategy_id: "trend_following".to_owned(),
            strategy_version: "1.0.0".to_owned(),
            as_of: NaiveDate::from_ymd_opt(2026, 12, 4).expect("date"),
            status: "SUCCEEDED".to_owned(),
            input_kind: "owner_beta_daily_etf11_price_only_v1".to_owned(),
            capability: "PRICE_RETURN_ONLY".to_owned(),
            audience: "OWNER_ONLY".to_owned(),
            vendor_snapshot: true,
            strict_pit: false,
            strategy_config_sha256: "sha256:config".to_owned(),
            strategy_config_json: json!({"benchmark_instrument":"069500.KRX","fast_ma":50,"slow_ma":200}),
            trigger_kind: "DAILY".to_owned(),
            input: json!({}),
            daily_pins: Some(json!({})),
            daily_config_epoch: Some(1),
            daily_activation_epoch: Some(1),
            daily_trigger_version: Some("owner-beta-daily-trigger-v1".to_owned()),
            daily_base_pins: None,
            daily_binding: true,
            job_type: Some("owner_beta_price_recommendation".to_owned()),
            job_payload: Some(json!({})),
            candidate_content_sha256: None,
            artifact_manifest_sha256: None,
            stage5_manifest_sha256: None,
            action_manifest_sha256: None,
            approval_registry_sha256: None,
            factor_snapshot_sha256: Some("sha256:factor".to_owned()),
            target_snapshot_sha256: Some("sha256:target".to_owned()),
            cash_weight: Some("0.000000".to_owned()),
            error_code: None,
            created_at: Utc.with_ymd_and_hms(2026, 12, 4, 8, 0, 0).unwrap(),
            started_at: Some(Utc.with_ymd_and_hms(2026, 12, 4, 8, 1, 0).unwrap()),
            finished_at: Some(Utc.with_ymd_and_hms(2026, 12, 4, 9, 0, 0).unwrap()),
            updated_at: Utc.with_ymd_and_hms(2026, 12, 4, 9, 0, 0).unwrap(),
            item_count: 11,
        }
    }
}

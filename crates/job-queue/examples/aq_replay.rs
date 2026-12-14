use std::{
    collections::BTreeMap,
    env, fs,
    io::{self, Read, Write},
    path::Path,
    process,
};

use domain::{ContentHash, TradingDate};
use job_queue::{
    owner_beta::simulation::v2::{
        V2InputIdentity, V2Ledger, V2LedgerRun, V2MarketSession, V2Schedule,
        V2SimulationRunRequest, V2Strategy, V2TargetAllocation, V2UnfilledReason,
        prepare_v2_simulation_input, run_prepared_v2_simulation,
    },
    owner_beta::simulation::{CostProfile, EngineIdentity, Money4},
    resolver::ResolvedConfig,
};
use market_data::KR_ETF_CORE_SYMBOLS;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use uuid::Uuid;

const BUILD_GIT_COMMIT: Option<&str> = option_env!("AQ_REPLAY_GIT_COMMIT");
const BUILD_TOOLCHAIN: Option<&str> = option_env!("AQ_REPLAY_TOOLCHAIN");
const BUILD_TARGET: Option<&str> = option_env!("AQ_REPLAY_TARGET");
const BUILD_PROFILE: Option<&str> = option_env!("AQ_REPLAY_PROFILE");
const REQUEST_SCHEMA: &str = "aq-replay-request-v1";
const RESPONSE_SCHEMA: &str = "aq-replay-result-v1";
const SCALE_PPM: u32 = 1_000_000;
const EQUAL_WEIGHT_PPM: u32 = 90_900;

#[derive(Clone, Copy, Debug, Deserialize, Eq, PartialEq)]
enum Source {
    #[serde(rename = "SYNTHETIC")]
    Synthetic,
    #[serde(rename = "OWNER_ONLY")]
    OwnerOnly,
}

impl Source {
    const fn as_str(self) -> &'static str {
        match self {
            Self::Synthetic => "SYNTHETIC",
            Self::OwnerOnly => "OWNER_ONLY",
        }
    }
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
struct Request {
    schema: String,
    source: Source,
    segment: String,
    artifact_root: Option<String>,
    expected_binary_sha256: String,
    identity: PanelIdentity,
    evaluation_start: String,
    evaluation_end: String,
    preparation_sessions: Vec<String>,
    evaluation_sessions: Vec<String>,
    expected_decisions: Vec<DecisionInput>,
    #[serde(deserialize_with = "unique_map")]
    target_weights: BTreeMap<String, Vec<Vec<u32>>>,
    #[serde(default)]
    markets: Option<Vec<MarketInput>>,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
struct PanelIdentity {
    #[serde(deserialize_with = "unique_map")]
    pins: BTreeMap<String, String>,
    calendar_sha256: String,
}

fn unique_map<'de, D, T>(deserializer: D) -> Result<BTreeMap<String, T>, D::Error>
where
    D: serde::Deserializer<'de>,
    T: Deserialize<'de>,
{
    struct UniqueMapVisitor<T>(std::marker::PhantomData<T>);

    impl<'de, T> serde::de::Visitor<'de> for UniqueMapVisitor<T>
    where
        T: Deserialize<'de>,
    {
        type Value = BTreeMap<String, T>;

        fn expecting(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
            formatter.write_str("an object with unique keys")
        }

        fn visit_map<A>(self, mut access: A) -> Result<Self::Value, A::Error>
        where
            A: serde::de::MapAccess<'de>,
        {
            let mut values = BTreeMap::new();
            while let Some((key, value)) = access.next_entry::<String, T>()? {
                if values.insert(key, value).is_some() {
                    return Err(serde::de::Error::custom("duplicate object key"));
                }
            }
            Ok(values)
        }
    }

    deserializer.deserialize_map(UniqueMapVisitor(std::marker::PhantomData))
}

#[derive(Clone, Debug, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
struct DecisionInput {
    signal_date: String,
    execution_date: String,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
struct MarketInput {
    date: String,
    prices: Vec<PriceInput>,
}

#[derive(Debug, Deserialize)]
#[serde(deny_unknown_fields)]
struct PriceInput {
    instrument_id: String,
    raw_open: String,
    raw_close: String,
    raw_volume: u64,
}

#[derive(Serialize)]
struct Response {
    schema: &'static str,
    source: &'static str,
    segment: String,
    session_count: usize,
    decisions: Vec<DecisionOutput>,
    parity_status: &'static str,
    strategies: BTreeMap<String, BTreeMap<String, Value>>,
}

#[derive(Serialize)]
struct DecisionOutput {
    signal_date: String,
    execution_date: String,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
enum Failure {
    Input,
    Provenance,
    BinaryIdentity,
    Approval,
    Simulation,
    Schedule,
    Ledger,
    Parity,
    Output,
}

impl Failure {
    const fn code(self) -> &'static str {
        match self {
            Self::Input => "INVALID_REQUEST",
            Self::Provenance => "PROVENANCE_UNAVAILABLE",
            Self::BinaryIdentity => "BINARY_IDENTITY_FAILED",
            Self::Approval => "APPROVAL_REJECTED",
            Self::Simulation => "SIMULATION_FAILED",
            Self::Schedule => "SCHEDULE_INVALID",
            Self::Ledger => "LEDGER_INVALID",
            Self::Parity => "OFFICIAL_PARITY_FAILED",
            Self::Output => "OUTPUT_FAILED",
        }
    }
}

struct SegmentSpec {
    start: &'static str,
    end: &'static str,
    sessions: usize,
    decisions: usize,
}

struct BuildProvenance<'a> {
    git_commit: &'a str,
    toolchain: &'a str,
    target: &'a str,
    profile: &'a str,
}

#[derive(Serialize)]
struct TargetHashInput<'a> {
    schema: &'static str,
    source: &'a str,
    pins: &'a BTreeMap<String, String>,
    calendar_sha256: &'a str,
    strategy: &'a str,
    settings_sha256: &'a str,
    signal_date: String,
    execution_date: String,
    weights: Vec<TargetHashWeight>,
    cash_weight_ppm: u32,
}

#[derive(Serialize)]
struct TargetHashWeight {
    instrument_id: String,
    weight_ppm: u32,
}

#[derive(Serialize)]
struct ResearchSettings<'a> {
    schema: &'static str,
    strategy: &'a str,
    objective: &'static str,
    lookback_sessions: Option<u16>,
    annualization_sessions: Option<u16>,
    max_weight_ppm: Option<u32>,
    weight_scale_ppm: u32,
    rounding: &'static str,
    cash_policy: &'static str,
}

fn main() {
    if let Err(failure) = run() {
        eprintln!("AQ_REPLAY_ERROR:{}", failure.code());
        process::exit(1);
    }
}

fn run() -> Result<(), Failure> {
    if !stdout_is_fifo() {
        return Err(Failure::Output);
    }
    let mut input = Vec::new();
    io::stdin()
        .lock()
        .read_to_end(&mut input)
        .map_err(|_| Failure::Input)?;
    let request: Request = serde_json::from_slice(&input).map_err(|_| Failure::Input)?;
    let provenance = BuildProvenance::parse(
        BUILD_GIT_COMMIT,
        BUILD_TOOLCHAIN,
        BUILD_TARGET,
        BUILD_PROFILE,
    )?;
    verify_binary(&request.expected_binary_sha256)?;
    let engine = EngineIdentity::new(
        provenance.git_commit,
        &request.expected_binary_sha256,
        provenance.toolchain,
        provenance.target,
        provenance.profile,
    )
    .map_err(|_| Failure::Provenance)?;

    let response = execute_request(&request, engine)?;
    let mut output = serde_json::to_vec(&response).map_err(|_| Failure::Output)?;
    output.push(b'\n');
    io::stdout()
        .lock()
        .write_all(&output)
        .map_err(|_| Failure::Output)
}

fn execute_request(request: &Request, engine: EngineIdentity) -> Result<Response, Failure> {
    if request.schema != REQUEST_SCHEMA {
        return Err(Failure::Input);
    }
    let segment = segment_spec(&request.segment).ok_or(Failure::Input)?;
    validate_identity(request)?;
    validate_window_request(request, &segment)?;
    validate_target_inputs(request)?;

    match request.source {
        Source::Synthetic => execute_synthetic(request, segment),
        Source::OwnerOnly => execute_real(request, segment, engine),
    }
}

fn execute_synthetic(request: &Request, segment: SegmentSpec) -> Result<Response, Failure> {
    if request.artifact_root.is_some() {
        return Err(Failure::Input);
    }
    let market_input = request.markets.as_ref().ok_or(Failure::Input)?;
    if market_input.len() != request.evaluation_sessions.len() {
        return Err(Failure::Input);
    }
    let schedule = V2Schedule::new(
        V2Strategy::InverseVolatility,
        request.preparation_sessions.clone(),
        request.evaluation_sessions.clone(),
    )
    .map_err(|_| Failure::Schedule)?;
    validate_schedule(request, &schedule, &segment)?;
    let markets = market_input
        .iter()
        .map(|market| {
            V2MarketSession::new(
                &market.date,
                market
                    .prices
                    .iter()
                    .map(|price| {
                        (
                            price.instrument_id.clone(),
                            price.raw_open.clone(),
                            price.raw_close.clone(),
                            price.raw_volume,
                        )
                    })
                    .collect(),
            )
            .map_err(|_| Failure::Input)
        })
        .collect::<Result<Vec<_>, _>>()?;
    run_suite(request, &schedule, &markets, None, None)
}

fn execute_real(
    request: &Request,
    segment: SegmentSpec,
    engine: EngineIdentity,
) -> Result<Response, Failure> {
    if request.markets.is_some() {
        return Err(Failure::Input);
    }
    let artifact_root = request.artifact_root.as_ref().ok_or(Failure::Input)?;
    let root = Path::new(artifact_root);
    if !root.is_absolute() {
        return Err(Failure::Input);
    }
    let prepared = prepare_v2_simulation_input(root).map_err(|_| Failure::Approval)?;
    let strategy = V2Strategy::InverseVolatility;
    let resolved = ResolvedConfig {
        strategy_id: strategy.as_str().to_owned(),
        strategy_version: "1.0.0".to_owned(),
        config: serde_json::from_str(strategy.default_config_json())
            .map_err(|_| Failure::Provenance)?,
    };
    let start = TradingDate::parse(segment.start).map_err(|_| Failure::Schedule)?;
    let end = TradingDate::parse(segment.end).map_err(|_| Failure::Schedule)?;
    let run_request = V2SimulationRunRequest::new(Uuid::nil(), Uuid::nil(), resolved, engine)
        .map_err(|_| Failure::Simulation)?
        .with_evaluation_window(Some(start), Some(end));
    let hashed =
        run_prepared_v2_simulation(&prepared, &run_request).map_err(|_| Failure::Simulation)?;
    let pair = hashed.pair();
    let illustrative = pair.illustrative_10bp_per_side();
    let zero_cost = pair.zero_cost_reference();
    let schedule = zero_cost.schedule();
    validate_schedule(request, schedule, &segment)?;
    let zero_ledger = zero_cost.ledger();
    let official_targets = targets_from_official(schedule, zero_ledger)?;
    let markets = zero_ledger.market_sessions();
    run_suite(
        request,
        schedule,
        markets,
        Some(&official_targets),
        Some((illustrative.ledger(), zero_ledger)),
    )
}

fn run_suite(
    request: &Request,
    schedule: &V2Schedule,
    market_sessions: &[V2MarketSession],
    official_inverse_volatility_targets: Option<&BTreeMap<TradingDate, V2TargetAllocation>>,
    official_inverse_volatility_ledgers: Option<(&V2LedgerRun, &V2LedgerRun)>,
) -> Result<Response, Failure> {
    if market_sessions
        .iter()
        .map(V2MarketSession::date)
        .ne(schedule.evaluation_sessions().iter().copied())
    {
        return Err(Failure::Schedule);
    }
    let instruments = approved_instruments();
    let mut strategy_names = request.target_weights.keys().cloned().collect::<Vec<_>>();
    if official_inverse_volatility_targets.is_some() {
        strategy_names.push("inverse_volatility".to_owned());
    }
    strategy_names.sort();
    strategy_names.dedup();

    let mut strategies = BTreeMap::new();
    for name in strategy_names {
        let targets = if name == "inverse_volatility" {
            if let Some(official) = official_inverse_volatility_targets {
                official.clone()
            } else {
                targets_from_request(request, schedule, &name, &instruments)?
            }
        } else {
            targets_from_request(request, schedule, &name, &instruments)?
        };

        let mut costs = BTreeMap::new();
        for (cost_name, profile) in cost_profiles() {
            let ledger = run_ledger(schedule, profile, &targets, market_sessions)?;
            if name == "inverse_volatility"
                && let Some((illustrative, zero_cost)) = official_inverse_volatility_ledgers
            {
                let reference = match profile {
                    CostProfile::Illustrative10BpPerSideV1 => illustrative,
                    CostProfile::ZeroCostReferenceV1 => zero_cost,
                };
                if !ledger.economically_equal(reference) {
                    return Err(Failure::Parity);
                }
            }
            costs.insert(cost_name.to_owned(), metrics_value(&ledger, &name)?);
        }
        strategies.insert(name, costs);
    }

    let decisions = schedule
        .decisions()
        .iter()
        .map(|decision| DecisionOutput {
            signal_date: decision.signal_date().to_iso(),
            execution_date: decision.execution_date().to_iso(),
        })
        .collect();
    Ok(Response {
        schema: RESPONSE_SCHEMA,
        source: request.source.as_str(),
        segment: request.segment.clone(),
        session_count: schedule.evaluation_sessions().len(),
        decisions,
        parity_status: if official_inverse_volatility_ledgers.is_some() {
            "PASS"
        } else {
            "NOT_APPLICABLE"
        },
        strategies,
    })
}

fn run_ledger(
    schedule: &V2Schedule,
    profile: CostProfile,
    targets: &BTreeMap<TradingDate, V2TargetAllocation>,
    market_sessions: &[V2MarketSession],
) -> Result<V2LedgerRun, Failure> {
    let mut ledger = V2Ledger::new(profile).map_err(|_| Failure::Ledger)?;
    for market in market_sessions {
        let decision = schedule.decision_for_execution(market.date()).copied();
        ledger
            .open_session(market.clone())
            .map_err(|_| Failure::Ledger)?;
        if let Some(decision) = decision {
            let target = targets
                .get(&decision.signal_date())
                .cloned()
                .ok_or(Failure::Ledger)?;
            ledger
                .rebalance(&decision, target)
                .map_err(|_| Failure::Ledger)?;
        }
        ledger.close_session().map_err(|_| Failure::Ledger)?;
    }
    ledger.finish(schedule).map_err(|_| Failure::Ledger)
}

fn targets_from_request(
    request: &Request,
    schedule: &V2Schedule,
    strategy: &str,
    instruments: &[String],
) -> Result<BTreeMap<TradingDate, V2TargetAllocation>, Failure> {
    let weight_rows = request.target_weights.get(strategy).ok_or(Failure::Input)?;
    if weight_rows.len() != schedule.decisions().len() {
        return Err(Failure::Input);
    }
    weight_rows
        .iter()
        .zip(schedule.decisions())
        .map(|(weights, decision)| {
            if weights.len() != instruments.len()
                || weights
                    .iter()
                    .any(|weight| *weight > 300_000 || !weight.is_multiple_of(100))
            {
                return Err(Failure::Input);
            }
            if strategy == "equal_weight"
                && weights.iter().any(|weight| *weight != EQUAL_WEIGHT_PPM)
            {
                return Err(Failure::Input);
            }
            let invested = weights
                .iter()
                .try_fold(0_u32, |sum, weight| sum.checked_add(*weight));
            let invested = invested.ok_or(Failure::Input)?;
            if invested > SCALE_PPM {
                return Err(Failure::Input);
            }
            let cash = SCALE_PPM - invested;
            let hash =
                target_identity_hash(request, strategy, decision, instruments, weights, cash)?;
            let allocation = V2TargetAllocation::new(
                &hash,
                instruments
                    .iter()
                    .cloned()
                    .zip(weights.iter().copied())
                    .collect(),
                cash,
            )
            .map_err(|_| Failure::Input)?;
            Ok((decision.signal_date(), allocation))
        })
        .collect()
}

fn targets_from_official(
    schedule: &V2Schedule,
    ledger: &V2LedgerRun,
) -> Result<BTreeMap<TradingDate, V2TargetAllocation>, Failure> {
    schedule
        .decisions()
        .iter()
        .map(|decision| {
            let target = ledger
                .target_lineage_for_session(decision.execution_date())
                .cloned()
                .ok_or(Failure::Simulation)?;
            Ok((decision.signal_date(), target))
        })
        .collect()
}

fn target_identity_hash(
    request: &Request,
    strategy: &str,
    decision: &job_queue::owner_beta::simulation::v2::V2Decision,
    instruments: &[String],
    weights: &[u32],
    cash_weight_ppm: u32,
) -> Result<String, Failure> {
    let settings_sha256 = strategy_settings_sha256(strategy)?;
    let preimage = TargetHashInput {
        schema: "aq-research-target-identity-v1",
        source: request.source.as_str(),
        pins: &request.identity.pins,
        calendar_sha256: &request.identity.calendar_sha256,
        strategy,
        settings_sha256: &settings_sha256,
        signal_date: decision.signal_date().to_iso(),
        execution_date: decision.execution_date().to_iso(),
        weights: instruments
            .iter()
            .cloned()
            .zip(weights.iter().copied())
            .map(|(instrument_id, weight_ppm)| TargetHashWeight {
                instrument_id,
                weight_ppm,
            })
            .collect(),
        cash_weight_ppm,
    };
    let bytes = serde_json::to_vec(&preimage).map_err(|_| Failure::Input)?;
    Ok(ContentHash::from_bytes(&bytes).as_str().to_owned())
}

fn strategy_settings_sha256(strategy: &str) -> Result<String, Failure> {
    let settings = match strategy {
        "equal_weight" => ResearchSettings {
            schema: "aq-research-settings-v1",
            strategy,
            objective: "equal weight across the fixed ETF11 universe",
            lookback_sessions: None,
            annualization_sessions: None,
            max_weight_ppm: None,
            weight_scale_ppm: SCALE_PPM,
            rounding: "fixed integer ppm",
            cash_policy: "uninvested residual stays in cash",
        },
        "inverse_volatility" => ResearchSettings {
            schema: "aq-research-settings-v1",
            strategy,
            objective: "inverse annualized sample standard deviation",
            lookback_sessions: Some(60),
            annualization_sessions: Some(252),
            max_weight_ppm: Some(300_000),
            weight_scale_ppm: SCALE_PPM,
            rounding: "Decimal(str), half-even to four decimals, reverse 100 ppm correction",
            cash_policy: "uninvested residual stays in cash",
        },
        "min_variance" => optimizer_settings(strategy, "minimum portfolio variance"),
        "max_sharpe" => optimizer_settings(strategy, "maximum research Sharpe"),
        "risk_budget" => optimizer_settings(strategy, "equal risk contribution"),
        _ => return Err(Failure::Input),
    };
    let bytes = serde_json::to_vec(&settings).map_err(|_| Failure::Input)?;
    Ok(ContentHash::from_bytes(&bytes).as_str().to_owned())
}

fn optimizer_settings<'a>(strategy: &'a str, objective: &'static str) -> ResearchSettings<'a> {
    ResearchSettings {
        schema: "aq-research-settings-v1",
        strategy,
        objective,
        lookback_sessions: None,
        annualization_sessions: None,
        max_weight_ppm: Some(300_000),
        weight_scale_ppm: SCALE_PPM,
        rounding: "upstream integer ppm; unchanged by replay",
        cash_policy: "uninvested residual stays in cash",
    }
}

fn metrics_value(run: &V2LedgerRun, strategy: &str) -> Result<Value, Failure> {
    let metrics = run.metrics();
    let settings_sha256 = strategy_settings_sha256(strategy)?;
    let rebalance_trace = run
        .rebalances()
        .iter()
        .map(|rebalance| {
            let session = run
                .market_sessions()
                .iter()
                .find(|session| session.date() == rebalance.execution_date())
                .ok_or(Failure::Ledger)?;
            let nav_units = rebalance
                .pre_trade_nav()
                .units()
                .map_err(|_| Failure::Ledger)?;
            let mut target_fills = Vec::with_capacity(rebalance.target().weights().len());
            for weight in rebalance.target().weights() {
                let price = session
                    .prices()
                    .iter()
                    .find(|price| price.instrument_id() == weight.instrument_id())
                    .ok_or(Failure::Ledger)?
                    .open();
                let price_units = price.units().map_err(|_| Failure::Ledger)?;
                let numerator = nav_units
                    .checked_mul(i128::from(weight.weight_ppm()))
                    .ok_or(Failure::Ledger)?;
                let denominator = i128::from(SCALE_PPM)
                    .checked_mul(price_units)
                    .ok_or(Failure::Ledger)?;
                let target_quantity =
                    u64::try_from(numerator / denominator).map_err(|_| Failure::Ledger)?;
                let filled_quantity = rebalance
                    .positions_after()
                    .iter()
                    .find(|position| position.instrument_id() == weight.instrument_id())
                    .map_or(0, |position| position.quantity());
                let filled_value_units = price_units
                    .checked_mul(i128::from(filled_quantity))
                    .ok_or(Failure::Ledger)?;
                let filled_market_value =
                    Money4::from_units(filled_value_units).map_err(|_| Failure::Ledger)?;
                target_fills.push(json!({
                    "instrument_id": weight.instrument_id(),
                    "target_weight_ppm": weight.weight_ppm(),
                    "target_quantity": target_quantity,
                    "filled_quantity": filled_quantity,
                    "filled_market_value": filled_market_value.as_str(),
                }));
            }
            let orders = rebalance
                .orders()
                .iter()
                .map(|order| {
                    let unfilled_reason = order.unfilled_reason().map(
                        |V2UnfilledReason::InsufficientCostInclusiveBudget| "INSUFFICIENT_COST_INCLUSIVE_BUDGET",
                    );
                    let side = match order.side() {
                        job_queue::owner_beta::simulation::v2::V2OrderSide::Buy => "BUY",
                        job_queue::owner_beta::simulation::v2::V2OrderSide::Sell => "SELL",
                    };
                    json!({
                        "instrument_id": order.instrument_id(),
                        "side": side,
                        "requested_quantity": order.requested_quantity(),
                        "filled_quantity": order.filled_quantity(),
                        "unfilled_reason": unfilled_reason,
                    })
                })
                .collect::<Vec<_>>();
            Ok(json!({
                "signal_date": rebalance.signal_date().to_iso(),
                "execution_date": rebalance.execution_date().to_iso(),
                "target_sha256": rebalance.target().target_sha256().as_str(),
                "settings_sha256": settings_sha256,
                "pre_trade_nav": rebalance.pre_trade_nav().as_str(),
                "target_cash_weight_ppm": rebalance.target().cash_weight_ppm(),
                "target_fills": target_fills,
                "cash_after": rebalance.cash_after().as_str(),
                "orders": orders,
            }))
        })
        .collect::<Result<Vec<_>, Failure>>()?;
    if rebalance_trace.len() != run.rebalances().len() {
        return Err(Failure::Ledger);
    }
    Ok(json!({
        "daily_returns": metrics.daily_returns().into_iter().map(|(date, value)| {
            json!({"session_date": date.to_iso(), "value": value.as_str()})
        }).collect::<Vec<_>>(),
        "period_return": metrics.period_return().as_str(),
        "ending_nav": metrics.ending_nav().as_str(),
        "ending_cash": metrics.ending_cash().as_str(),
        "ending_holdings": metrics.ending_holdings().iter().map(|position| {
            json!({"instrument_id": position.instrument_id(), "quantity": position.quantity()})
        }).collect::<Vec<_>>(),
        "cumulative_costs": metrics.cumulative_costs().as_str(),
        "buy_notional": metrics.buy_notional().as_str(),
        "sell_notional": metrics.sell_notional().as_str(),
        "maximum_drawdown": metrics.maximum_drawdown().as_str(),
        "period_turnover": metrics.period_turnover().as_str(),
        "fill_count": metrics.fill_count(),
        "rebalance_trace": rebalance_trace,
    }))
}

fn validate_identity(request: &Request) -> Result<(), Failure> {
    if request.identity.calendar_sha256
        != "sha256:d50285a87444939033fa2ff5291ce41bfa1b67fbdf6ddace2d959aeedc901ef6"
    {
        return Err(Failure::Input);
    }
    match request.source {
        Source::Synthetic => {
            if request.identity.pins.len() != 1
                || request
                    .identity
                    .pins
                    .get("synthetic_contract")
                    .map(String::as_str)
                    != Some("aq04a-v1")
            {
                return Err(Failure::Input);
            }
        }
        Source::OwnerOnly => {
            let expected = V2InputIdentity::approved_v3_etf11().map_err(|_| Failure::Provenance)?;
            let values = [
                (
                    "candidate_content_sha256",
                    expected.candidate_content_sha256().as_str(),
                ),
                (
                    "artifact_manifest_sha256",
                    expected.artifact_manifest_sha256().as_str(),
                ),
                (
                    "stage5_manifest_sha256",
                    expected.stage5_manifest_sha256().as_str(),
                ),
                (
                    "action_manifest_sha256",
                    expected.action_manifest_sha256().as_str(),
                ),
                (
                    "approval_registry_sha256",
                    expected.approval_registry_sha256().as_str(),
                ),
            ];
            if request.identity.pins.len() != values.len()
                || values.iter().any(|(name, value)| {
                    request.identity.pins.get(*name).map(String::as_str) != Some(*value)
                })
            {
                return Err(Failure::Input);
            }
        }
    }
    Ok(())
}

fn validate_window_request(request: &Request, segment: &SegmentSpec) -> Result<(), Failure> {
    if request.evaluation_start != segment.start
        || request.evaluation_end != segment.end
        || request.preparation_sessions.is_empty()
        || request.evaluation_sessions.len() != segment.sessions
        || request.evaluation_sessions.first().map(String::as_str) != Some(segment.start)
        || request.evaluation_sessions.last().map(String::as_str) != Some(segment.end)
        || request.expected_decisions.len() != segment.decisions
    {
        return Err(Failure::Schedule);
    }
    Ok(())
}

fn validate_target_inputs(request: &Request) -> Result<(), Failure> {
    let allowed = [
        "equal_weight",
        "inverse_volatility",
        "min_variance",
        "max_sharpe",
        "risk_budget",
    ];
    if !request.target_weights.contains_key("equal_weight")
        || request
            .target_weights
            .keys()
            .any(|name| !allowed.contains(&name.as_str()))
    {
        return Err(Failure::Input);
    }
    match request.source {
        Source::Synthetic if !request.target_weights.contains_key("inverse_volatility") => {
            return Err(Failure::Input);
        }
        Source::OwnerOnly if request.target_weights.contains_key("inverse_volatility") => {
            return Err(Failure::Input);
        }
        _ => {}
    }
    for targets in request.target_weights.values() {
        if targets.len() != request.expected_decisions.len()
            || targets.iter().any(|weights| {
                weights.len() != 11
                    || weights
                        .iter()
                        .any(|weight| *weight > 300_000 || !weight.is_multiple_of(100))
                    || weights
                        .iter()
                        .try_fold(0_u32, |sum, weight| sum.checked_add(*weight))
                        .is_none_or(|sum| sum > SCALE_PPM)
            })
        {
            return Err(Failure::Input);
        }
    }
    Ok(())
}

fn validate_schedule(
    request: &Request,
    schedule: &V2Schedule,
    segment: &SegmentSpec,
) -> Result<(), Failure> {
    if schedule.strategy() != V2Strategy::InverseVolatility
        || schedule.preparation_sessions().len() != request.preparation_sessions.len()
        || schedule
            .preparation_sessions()
            .iter()
            .map(TradingDate::to_iso)
            .ne(request.preparation_sessions.iter().cloned())
        || schedule
            .evaluation_sessions()
            .iter()
            .map(TradingDate::to_iso)
            .ne(request.evaluation_sessions.iter().cloned())
        || schedule.decisions().len() != segment.decisions
    {
        return Err(Failure::Schedule);
    }
    let decisions = schedule.decisions().iter().map(|decision| DecisionInput {
        signal_date: decision.signal_date().to_iso(),
        execution_date: decision.execution_date().to_iso(),
    });
    if decisions.ne(request.expected_decisions.iter().cloned()) {
        return Err(Failure::Schedule);
    }
    Ok(())
}

fn segment_spec(segment: &str) -> Option<SegmentSpec> {
    match segment {
        "exploration" => Some(SegmentSpec {
            start: "2018-01-02",
            end: "2021-12-30",
            sessions: 986,
            decisions: 48,
        }),
        "evaluation" => Some(SegmentSpec {
            start: "2022-01-03",
            end: "2026-08-28",
            sessions: 1_138,
            decisions: 56,
        }),
        _ => None,
    }
}

fn approved_instruments() -> Vec<String> {
    let mut instruments = KR_ETF_CORE_SYMBOLS
        .iter()
        .map(|symbol| format!("{symbol}.KRX"))
        .collect::<Vec<_>>();
    instruments.sort_unstable();
    instruments
}

fn cost_profiles() -> [(&'static str, CostProfile); 2] {
    [
        ("zero_cost_reference", CostProfile::ZeroCostReferenceV1),
        (
            "illustrative_10bp_per_side",
            CostProfile::Illustrative10BpPerSideV1,
        ),
    ]
}

impl<'a> BuildProvenance<'a> {
    fn parse(
        git_commit: Option<&'a str>,
        toolchain: Option<&'a str>,
        target: Option<&'a str>,
        profile: Option<&'a str>,
    ) -> Result<Self, Failure> {
        let git_commit = git_commit.ok_or(Failure::Provenance)?;
        let toolchain = toolchain.ok_or(Failure::Provenance)?;
        let target = target.ok_or(Failure::Provenance)?;
        let profile = profile.ok_or(Failure::Provenance)?;
        if !is_lower_hex(git_commit, 40)
            || !is_identity_token(toolchain)
            || !is_identity_token(target)
            || !is_identity_token(profile)
        {
            return Err(Failure::Provenance);
        }
        Ok(Self {
            git_commit,
            toolchain,
            target,
            profile,
        })
    }
}

fn verify_binary(expected: &str) -> Result<(), Failure> {
    if !is_sha256(expected) {
        return Err(Failure::BinaryIdentity);
    }
    let path = env::current_exe().map_err(|_| Failure::BinaryIdentity)?;
    let mut file = fs::File::open(path).map_err(|_| Failure::BinaryIdentity)?;
    let mut hasher = Sha256::new();
    let mut buffer = [0_u8; 64 * 1024];
    loop {
        let count = file
            .read(&mut buffer)
            .map_err(|_| Failure::BinaryIdentity)?;
        if count == 0 {
            break;
        }
        hasher.update(&buffer[..count]);
    }
    let actual = format!("sha256:{:x}", hasher.finalize());
    if actual == expected {
        Ok(())
    } else {
        Err(Failure::BinaryIdentity)
    }
}

fn is_identity_token(value: &str) -> bool {
    !value.is_empty()
        && value
            .bytes()
            .all(|byte| byte.is_ascii_alphanumeric() || b"._+-".contains(&byte))
}

fn is_lower_hex(value: &str, length: usize) -> bool {
    value.len() == length
        && value
            .bytes()
            .all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
}

fn is_sha256(value: &str) -> bool {
    value
        .strip_prefix("sha256:")
        .is_some_and(|digest| is_lower_hex(digest, 64))
}

#[cfg(unix)]
fn stdout_is_fifo() -> bool {
    let mut metadata = std::mem::MaybeUninit::<libc::stat>::uninit();
    if unsafe { libc::fstat(libc::STDOUT_FILENO, metadata.as_mut_ptr()) } != 0 {
        return false;
    }
    let mode = unsafe { metadata.assume_init().st_mode };
    mode & libc::S_IFMT == libc::S_IFIFO
}

#[cfg(not(unix))]
fn stdout_is_fifo() -> bool {
    false
}

#[cfg(test)]
mod tests {
    use super::*;

    fn request_with_maps(pins: &str, target_weights: &str) -> String {
        let hash = "0".repeat(64);
        format!(
            r#"{{
                "schema":"{REQUEST_SCHEMA}", "source":"SYNTHETIC", "segment":"exploration",
                "expected_binary_sha256":"sha256:{hash}",
                "identity":{{"pins":{pins},"calendar_sha256":"sha256:{hash}"}},
                "evaluation_start":"2018-01-02", "evaluation_end":"2021-12-30",
                "preparation_sessions":[], "evaluation_sessions":[], "expected_decisions":[],
                "target_weights":{target_weights}, "markets":[]
            }}"#
        )
    }

    #[test]
    fn request_deserialization_rejects_duplicate_target_and_pin_keys() {
        let valid = request_with_maps(
            r#"{"synthetic_contract":"aq04a-v1"}"#,
            r#"{"equal_weight":[]}"#,
        );
        let _: Request = serde_json::from_str(&valid).expect("minimal valid request");

        for (pins, target_weights, duplicate_key) in [
            (
                r#"{"synthetic_contract":"aq04a-v1"}"#,
                r#"{"equal_weight":[],"equal_weight":[]}"#,
                "equal_weight",
            ),
            (
                r#"{"synthetic_contract":"aq04a-v1","synthetic_contract":"aq04a-v1"}"#,
                r#"{"equal_weight":[]}"#,
                "synthetic_contract",
            ),
            (
                r#"{"synthetic_contract":"aq04a-v1"}"#,
                r#"{"equal_weight":[],"equal\u005fweight":[]}"#,
                "equal_weight",
            ),
            (
                r#"{"synthetic_contract":"aq04a-v1","synthetic\u005fcontract":"aq04a-v1"}"#,
                r#"{"equal_weight":[]}"#,
                "synthetic_contract",
            ),
        ] {
            let input = request_with_maps(pins, target_weights);
            let Err(error) = serde_json::from_str::<Request>(&input) else {
                panic!("duplicate decoded keys must be rejected");
            };
            assert!(
                !error.to_string().contains(duplicate_key),
                "duplicate-key errors must not include key text"
            );
        }
    }

    #[test]
    fn constant_prices_leave_only_execution_costs() {
        let dates = vec!["2022-01-03".to_owned(), "2022-01-04".to_owned()];
        let schedule = V2Schedule::new(
            V2Strategy::InverseVolatility,
            vec!["2021-12-30".to_owned()],
            dates.clone(),
        )
        .unwrap();
        let instruments = approved_instruments();
        let weights = instruments
            .iter()
            .cloned()
            .map(|id| (id, EQUAL_WEIGHT_PPM))
            .collect();
        let target = V2TargetAllocation::new(
            ContentHash::from_bytes(b"fixed-price equal weight").as_str(),
            weights,
            100,
        )
        .unwrap();
        let targets = BTreeMap::from([(schedule.decisions()[0].signal_date(), target)]);
        let markets: Vec<_> = dates
            .iter()
            .map(|date| {
                let prices = instruments
                    .iter()
                    .cloned()
                    .map(|id| {
                        (
                            id,
                            "100000.0000".to_owned(),
                            "100000.0000".to_owned(),
                            1_000,
                        )
                    })
                    .collect();
                V2MarketSession::new(date, prices).unwrap()
            })
            .collect();
        for (profile, nav, cash, cost) in [
            (
                CostProfile::ZeroCostReferenceV1,
                "10000000.0000",
                "100000.0000",
                "0.0000",
            ),
            (
                CostProfile::Illustrative10BpPerSideV1,
                "9990100.0000",
                "90100.0000",
                "9900.0000",
            ),
        ] {
            let ledger = run_ledger(&schedule, profile, &targets, &markets).unwrap();
            let metrics = ledger.metrics();
            assert_eq!(metrics.ending_nav().as_str(), nav);
            assert_eq!(metrics.ending_cash().as_str(), cash);
            assert_eq!(metrics.cumulative_costs().as_str(), cost);
            assert_eq!(metrics.ending_holdings().len(), 11);
            assert!(metrics.ending_holdings().iter().all(|p| p.quantity() == 9));
            if profile == CostProfile::ZeroCostReferenceV1 {
                assert_eq!(metrics.period_return().as_str(), "0.000000000000");
            }
        }
    }
}

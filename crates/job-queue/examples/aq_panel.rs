//! One-shot owner-only ETF11 research panel export.
//!
//! Raw rows are written only to a verified inherited FIFO. Standard output
//! contains a summary, and standard error contains stable error codes only.

use std::{
    collections::{BTreeMap, BTreeSet},
    env,
    fs::{self, File, OpenOptions},
    io::{BufWriter, Read, Write},
    path::PathBuf,
    process,
};

use domain::{FixedPoint, TradingDate};
use factor_engine::factors::{MomentumFactor, RealizedVolFactor, ReturnFactor};
use factor_engine::{Factor, PriceOnlyFactorSnapshot, PriceOnlyFactorSnapshotBuilder};
use market_data::{
    ApprovedHistoricalPriceOnlyArtifact, HISTORICAL_PRICE_ONLY_V3_ARTIFACT_SCHEMA_ID,
    HISTORICAL_PRICE_ONLY_V3_ARTIFACT_SCHEMA_VERSION, HISTORICAL_PRICE_ONLY_V3_CONTRACT,
    HistoricalPriceOnlyBar,
};
use serde::Serialize;
use sha2::{Digest, Sha256};

const START: &str = "2016-08-29";
const END: &str = "2026-08-28";
const SESSION_COUNT: usize = 2452;
const INSTRUMENT_COUNT: usize = 11;
const BAR_COUNT: usize = SESSION_COUNT * INSTRUMENT_COUNT;
const REQUIRED_FACTORS: [&str; 3] = ["momentum_12_1", "return_12m", "vol_60"];

#[derive(Clone, Copy, Debug)]
enum Failure {
    Arguments,
    BinaryIdentity,
    OutputPipe,
    ArtifactApproval,
    V3Contract,
    FactorSnapshot,
    PrefixMismatch,
    Output,
}

impl Failure {
    const fn code(self) -> &'static str {
        match self {
            Self::Arguments => "ARGUMENTS",
            Self::BinaryIdentity => "BINARY_IDENTITY",
            Self::OutputPipe => "OUTPUT_PIPE",
            Self::ArtifactApproval => "ARTIFACT_APPROVAL",
            Self::V3Contract => "V3_CONTRACT",
            Self::FactorSnapshot => "FACTOR_SNAPSHOT",
            Self::PrefixMismatch => "PREFIX_MISMATCH",
            Self::Output => "OUTPUT_FAILURE",
        }
    }
}

struct Arguments {
    artifact_root: PathBuf,
    binary_sha256: String,
    verify_prefix: bool,
}

#[derive(Serialize)]
struct Header {
    record: &'static str,
    source: &'static str,
    pins: BTreeMap<&'static str, String>,
    prefix_verified: bool,
}

#[derive(Serialize)]
struct WireRow {
    session_date: String,
    instrument_id: String,
    raw_open: String,
    raw_high: String,
    raw_low: String,
    raw_close: String,
    raw_volume: u64,
    adjusted_close: String,
    momentum_12_1: Option<f64>,
    return_12m: Option<f64>,
    vol_60: Option<f64>,
}

#[derive(Clone, Copy, Default, PartialEq)]
struct Scores {
    values: [Option<f64>; 3],
    seen: [bool; 3],
}

fn main() {
    if let Err(failure) = run() {
        eprintln!("AQ_PANEL_ERROR={}", failure.code());
        process::exit(1);
    }
}

fn run() -> Result<(), Failure> {
    let arguments = parse_arguments(env::args_os().skip(1))?;
    verify_binary(&arguments.binary_sha256)?;
    let approved = market_data::approve_historical_price_only_artifact(&arguments.artifact_root)
        .map_err(|_| Failure::ArtifactApproval)?;
    validate_approved(&approved)?;
    let summary = approved.v3_approval_summary().ok_or(Failure::V3Contract)?;
    let snapshot = build_snapshot(&approved, summary.range_end())?;
    let full_scores = score_rows(&snapshot)?;
    let prefix_verified = if arguments.verify_prefix {
        verify_prefixes(&approved, &full_scores)?
    } else {
        false
    };

    let rows = wire_rows(approved.bars(), &full_scores)?;
    if rows.len() != BAR_COUNT {
        return Err(Failure::V3Contract);
    }
    let pins = approved.pins();
    let header = Header {
        record: "metadata",
        source: "OWNER_ONLY",
        pins: BTreeMap::from([
            (
                "candidate_content_sha256",
                pins.candidate_content_sha256().as_str().to_owned(),
            ),
            (
                "artifact_manifest_sha256",
                pins.artifact_manifest_sha256().as_str().to_owned(),
            ),
            (
                "stage5_manifest_sha256",
                pins.stage5_manifest_sha256().as_str().to_owned(),
            ),
            (
                "action_manifest_sha256",
                pins.action_manifest_sha256().as_str().to_owned(),
            ),
            (
                "approval_registry_sha256",
                pins.approval_registry_sha256().as_str().to_owned(),
            ),
        ]),
        prefix_verified,
    };
    let mut output = BufWriter::new(private_pipe()?);
    write_json_line(&mut output, &header)?;
    for row in &rows {
        write_json_line(&mut output, row)?;
    }
    output.flush().map_err(|_| Failure::Output)?;
    println!(
        "aq_panel source=OWNER_ONLY sessions={SESSION_COUNT} instruments={INSTRUMENT_COUNT} rows={BAR_COUNT} prefix_verified={prefix_verified}"
    );
    Ok(())
}

fn parse_arguments<I>(arguments: I) -> Result<Arguments, Failure>
where
    I: IntoIterator<Item = std::ffi::OsString>,
{
    let mut arguments = arguments.into_iter();
    let mut artifact_root = None;
    let mut binary_sha256 = None;
    let mut verify_prefix = false;
    while let Some(argument) = arguments.next() {
        match argument.to_str().ok_or(Failure::Arguments)? {
            "--artifact-root" => {
                if artifact_root.is_some() {
                    return Err(Failure::Arguments);
                }
                let path = PathBuf::from(arguments.next().ok_or(Failure::Arguments)?);
                if !path.is_absolute() {
                    return Err(Failure::Arguments);
                }
                artifact_root = Some(path);
            }
            "--binary-sha256" => {
                if binary_sha256.is_some() {
                    return Err(Failure::Arguments);
                }
                let value = arguments
                    .next()
                    .ok_or(Failure::Arguments)?
                    .into_string()
                    .map_err(|_| Failure::Arguments)?;
                if !is_sha256(&value) {
                    return Err(Failure::Arguments);
                }
                binary_sha256 = Some(value);
            }
            "--verify-prefix" => {
                if verify_prefix {
                    return Err(Failure::Arguments);
                }
                verify_prefix = true;
            }
            _ => return Err(Failure::Arguments),
        }
    }
    Ok(Arguments {
        artifact_root: artifact_root.ok_or(Failure::Arguments)?,
        binary_sha256: binary_sha256.ok_or(Failure::Arguments)?,
        verify_prefix,
    })
}

fn is_sha256(value: &str) -> bool {
    value.strip_prefix("sha256:").is_some_and(|hex| {
        hex.len() == 64
            && hex
                .bytes()
                .all(|byte| byte.is_ascii_hexdigit() && !byte.is_ascii_uppercase())
    })
}

fn verify_binary(expected: &str) -> Result<(), Failure> {
    let executable = env::current_exe().map_err(|_| Failure::BinaryIdentity)?;
    let mut file = File::open(executable).map_err(|_| Failure::BinaryIdentity)?;
    let mut digest = Sha256::new();
    let mut buffer = [0; 64 * 1024];
    loop {
        let count = file
            .read(&mut buffer)
            .map_err(|_| Failure::BinaryIdentity)?;
        if count == 0 {
            break;
        }
        digest.update(&buffer[..count]);
    }
    let observed = format!("sha256:{:x}", digest.finalize());
    if observed == expected {
        Ok(())
    } else {
        Err(Failure::BinaryIdentity)
    }
}

fn validate_approved(approved: &ApprovedHistoricalPriceOnlyArtifact) -> Result<(), Failure> {
    let summary = approved.v3_approval_summary().ok_or(Failure::V3Contract)?;
    let mut expected_instruments = market_data::KR_ETF_CORE_SYMBOLS
        .iter()
        .map(|symbol| format!("{symbol}.KRX"))
        .collect::<Vec<_>>();
    expected_instruments.sort();
    let pins = approved.pins();
    let dates = approved
        .bars()
        .iter()
        .map(|bar| bar.session_date)
        .collect::<BTreeSet<_>>();
    if summary.schema_id() != HISTORICAL_PRICE_ONLY_V3_ARTIFACT_SCHEMA_ID
        || summary.schema_version() != HISTORICAL_PRICE_ONLY_V3_ARTIFACT_SCHEMA_VERSION
        || summary.contract() != HISTORICAL_PRICE_ONLY_V3_CONTRACT
        || summary.range_start().to_iso() != START
        || summary.range_end().to_iso() != END
        || summary.instruments() != expected_instruments.as_slice()
        || summary.instrument_count() != INSTRUMENT_COUNT
        || summary.session_count() != SESSION_COUNT
        || summary.row_count() != BAR_COUNT
        || summary.bars_row_count() != BAR_COUNT
        || summary.audience() != "OWNER_ONLY"
        || summary.capability() != "PRICE_RETURN_ONLY"
        || !summary.vendor_snapshot()
        || summary.strict_pit()
        || summary.action_count() != 0
        || summary.materialization_status() != "MATERIALIZED"
        || summary.registration_status() != "UNREGISTERED"
        || summary.publication_status() != "NOT_PUBLISHED"
        || summary.candidate_content_sha256() != pins.candidate_content_sha256()
        || summary.artifact_manifest_sha256() != pins.artifact_manifest_sha256()
        || summary.price_manifest_line_sha256() != pins.stage5_manifest_sha256()
        || summary.action_manifest_line_sha256() != pins.action_manifest_sha256()
        || approved.bars().len() != BAR_COUNT
        || dates.len() != SESSION_COUNT
        || dates.first().map(TradingDate::to_iso).as_deref() != Some(START)
        || dates.last().map(TradingDate::to_iso).as_deref() != Some(END)
    {
        return Err(Failure::V3Contract);
    }
    Ok(())
}

fn build_snapshot(
    approved: &ApprovedHistoricalPriceOnlyArtifact,
    as_of: TradingDate,
) -> Result<PriceOnlyFactorSnapshot, Failure> {
    let factors: Vec<Box<dyn Factor>> = vec![
        Box::new(MomentumFactor),
        Box::new(ReturnFactor::twelve_months()),
        Box::new(RealizedVolFactor::new(60).map_err(|_| Failure::FactorSnapshot)?),
    ];
    PriceOnlyFactorSnapshotBuilder::new(approved, as_of)
        .with_factors(factors)
        .map_err(|_| Failure::FactorSnapshot)?
        .build()
        .map_err(|_| Failure::FactorSnapshot)
}

fn score_rows(
    snapshot: &PriceOnlyFactorSnapshot,
) -> Result<BTreeMap<(String, String), Scores>, Failure> {
    let mut scores = BTreeMap::new();
    for row in &snapshot.rows {
        let Some(index) = REQUIRED_FACTORS
            .iter()
            .position(|factor| *factor == row.factor)
        else {
            continue;
        };
        if row.raw.is_some_and(|value| !value.is_finite()) {
            return Err(Failure::FactorSnapshot);
        }
        let entry = scores
            .entry((row.date.clone(), row.instrument.clone()))
            .or_insert_with(Scores::default);
        if entry.seen[index] {
            return Err(Failure::FactorSnapshot);
        }
        entry.values[index] = row.raw;
        entry.seen[index] = true;
    }
    if scores.is_empty() || scores.values().any(|score| score.seen != [true; 3]) {
        return Err(Failure::FactorSnapshot);
    }
    Ok(scores)
}

fn verify_prefixes(
    approved: &ApprovedHistoricalPriceOnlyArtifact,
    full_scores: &BTreeMap<(String, String), Scores>,
) -> Result<bool, Failure> {
    let sessions = approved
        .bars()
        .iter()
        .map(|bar| bar.session_date)
        .collect::<BTreeSet<_>>()
        .into_iter()
        .collect::<Vec<_>>();
    let first_ready = sessions
        .iter()
        .find(|date| {
            let key_date = date.to_iso();
            let day_scores = full_scores
                .iter()
                .filter(|((session, _), _)| session == &key_date)
                .collect::<Vec<_>>();
            day_scores.len() == INSTRUMENT_COUNT
                && day_scores
                    .iter()
                    .all(|(_, score)| score.values.iter().all(Option::is_some))
        })
        .copied()
        .ok_or(Failure::PrefixMismatch)?;
    let check_dates = BTreeSet::from([
        first_ready,
        sessions[sessions.len() / 2],
        *sessions.last().ok_or(Failure::PrefixMismatch)?,
    ]);
    if check_dates.len() != 3 {
        return Err(Failure::PrefixMismatch);
    }
    for as_of in check_dates.iter() {
        let prefix = build_snapshot(approved, *as_of)?;
        let prefix_scores = score_rows(&prefix)?;
        let date = as_of.to_iso();
        let expected = full_scores
            .iter()
            .filter(|((session, _), _)| session == &date)
            .collect::<BTreeMap<_, _>>();
        let observed = prefix_scores
            .iter()
            .filter(|((session, _), _)| session == &date)
            .collect::<BTreeMap<_, _>>();
        if expected.len() != INSTRUMENT_COUNT || expected != observed {
            return Err(Failure::PrefixMismatch);
        }
    }
    Ok(true)
}

fn wire_rows(
    bars: &[HistoricalPriceOnlyBar],
    scores: &BTreeMap<(String, String), Scores>,
) -> Result<Vec<WireRow>, Failure> {
    let mut ordered = bars.iter().collect::<Vec<_>>();
    ordered.sort_by(|left, right| {
        left.session_date
            .cmp(&right.session_date)
            .then_with(|| left.instrument_id.cmp(&right.instrument_id))
    });
    let mut rows = Vec::with_capacity(ordered.len());
    for bar in ordered {
        let raw_close = format_price(bar.raw_close)?;
        let adjusted_close = format_price(bar.adjusted_close)?;
        if bar.raw_open != bar.adjusted_open
            || bar.raw_high != bar.adjusted_high
            || bar.raw_low != bar.adjusted_low
            || raw_close != adjusted_close
        {
            return Err(Failure::V3Contract);
        }
        let key = (bar.session_date.to_iso(), bar.instrument_id.to_string());
        let factor = scores.get(&key).ok_or(Failure::FactorSnapshot)?;
        rows.push(WireRow {
            session_date: key.0,
            instrument_id: key.1,
            raw_open: format_price(bar.raw_open)?,
            raw_high: format_price(bar.raw_high)?,
            raw_low: format_price(bar.raw_low)?,
            raw_close,
            raw_volume: bar.raw_volume,
            adjusted_close,
            momentum_12_1: factor.values[0],
            return_12m: factor.values[1],
            vol_60: factor.values[2],
        });
    }
    Ok(rows)
}

fn format_price(value: FixedPoint) -> Result<String, Failure> {
    let scaled = value.with_scale(4).map_err(|_| Failure::V3Contract)?;
    if !scaled.is_positive() || scaled != value {
        return Err(Failure::V3Contract);
    }
    Ok(scaled.to_string())
}

#[cfg(target_os = "linux")]
fn private_pipe() -> Result<File, Failure> {
    use std::os::fd::RawFd;
    use std::os::unix::fs::FileTypeExt;

    let descriptor: RawFd = env::var("AQ_PANEL_FD")
        .map_err(|_| Failure::OutputPipe)?
        .parse()
        .map_err(|_| Failure::OutputPipe)?;
    if descriptor <= 2 {
        return Err(Failure::OutputPipe);
    }
    let path = format!("/proc/self/fd/{descriptor}");
    if !fs::metadata(&path)
        .map_err(|_| Failure::OutputPipe)?
        .file_type()
        .is_fifo()
    {
        return Err(Failure::OutputPipe);
    }
    OpenOptions::new()
        .write(true)
        .open(path)
        .map_err(|_| Failure::OutputPipe)
}

#[cfg(not(target_os = "linux"))]
fn private_pipe() -> Result<File, Failure> {
    Err(Failure::OutputPipe)
}

fn write_json_line<T: Serialize>(writer: &mut impl Write, value: &T) -> Result<(), Failure> {
    let mut bytes = serde_json::to_vec(value).map_err(|_| Failure::Output)?;
    bytes.push(b'\n');
    writer.write_all(&bytes).map_err(|_| Failure::Output)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn export_preserves_precise_prices_and_rejects_a_changed_basis() {
        let open = FixedPoint::parse("121.23").unwrap();
        let high = FixedPoint::parse("125.67").unwrap();
        let low = FixedPoint::parse("119.01").unwrap();
        let close = FixedPoint::parse("123.45").unwrap();
        let mut bar = HistoricalPriceOnlyBar {
            instrument_id: domain::InstrumentId::parse("069500.KRX").unwrap(),
            session_date: TradingDate::parse(START).unwrap(),
            raw_open: open,
            raw_high: high,
            raw_low: low,
            raw_close: close,
            raw_volume: 2,
            raw_trading_value: None,
            adjusted_open: open,
            adjusted_high: high,
            adjusted_low: low,
            adjusted_close: close,
        };
        let key = (START.to_owned(), bar.instrument_id.to_string());
        let scores = BTreeMap::from([(key, Scores::default())]);
        let export = |bar| wire_rows(&[bar], &scores);
        let row = export(bar.clone()).unwrap().pop().unwrap();
        assert_eq!(row.raw_open, "121.2300");
        assert_eq!(row.raw_low, "119.0100");
        assert_eq!(row.raw_close, "123.4500");
        assert_eq!(row.raw_high, "125.6700");
        assert!(row.momentum_12_1.is_none());
        bar.adjusted_close = FixedPoint::parse("123.4501").unwrap();
        assert!(matches!(export(bar.clone()), Err(Failure::V3Contract)));
        bar.adjusted_close = close;
        bar.adjusted_high = FixedPoint::parse("125.6701").unwrap();
        assert!(matches!(export(bar.clone()), Err(Failure::V3Contract)));
        bar.adjusted_high = high;
        bar.adjusted_low = FixedPoint::parse("119.0099").unwrap();
        assert!(matches!(export(bar.clone()), Err(Failure::V3Contract)));
        bar.adjusted_low = low;
        bar.adjusted_open = FixedPoint::parse("121.2299").unwrap();
        assert!(matches!(export(bar), Err(Failure::V3Contract)));
    }

    #[test]
    fn export_never_rounds_or_substitutes_a_price() {
        for invalid in ["0", "-1", "0.00001", "100.00009"] {
            assert!(matches!(
                format_price(FixedPoint::parse(invalid).unwrap()),
                Err(Failure::V3Contract)
            ));
        }
    }
}

use domain::{
    BatchId, CodeCommit, ContentHash, InstrumentId, OwnerEquityAdmissionPins,
    OwnerEquityGeneration, TradingDate,
};
use factor_engine::fixed_stock_price_beta::ResearchCondition;
use factor_engine::owner_equity_v2::{
    OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION, OwnerEquityAdmittedCandidate,
    OwnerEquitySignalSnapshotCandidate,
};
use factor_engine::{
    OwnerEquityDailySelectionError, OwnerEquityDailySelectionReason,
    OwnerEquitySignalSnapshotReplay, select_owner_equity_daily,
};
use market_data::owner_equity_v2::OWNER_ONLY_WARNING;
use market_data::owner_equity_v2::{
    OWNER_EQUITY_V2_CANDIDATE_VERSION, OWNER_EQUITY_V2_CONTRACT_VERSION, OwnerEquityBar,
    OwnerEquityCaptureKind, OwnerEquityGenerationCandidate, OwnerEquityRawFilePin,
    OwnerEquitySourcePins, PRICE_SEMANTICS, RESEARCH_ONLY_WARNING, STRICT_PIT_WARNING,
    VENDOR_SNAPSHOT_WARNING,
};

const AS_OF: &str = "2026-08-31";
const COMMIT: &str = "abcdef0123456789abcdef0123456789abcdef01";

#[derive(Clone, Copy)]
enum PricePath {
    Flat,
    Rising,
    BullishBelowTopFive,
    NeutralAboveTopFive,
}

fn as_of() -> TradingDate {
    TradingDate::parse(AS_OF).unwrap()
}

fn hash(label: &str) -> ContentHash {
    ContentHash::from_bytes(label.as_bytes())
}

fn pins(symbol: &str) -> (OwnerEquityAdmissionPins, OwnerEquitySourcePins) {
    let raw = hash(&format!("raw-{symbol}"));
    let entitlement = hash("owner-entitlement");
    let capture = CodeCommit::parse(COMMIT).unwrap();
    let materializer = CodeCommit::parse("fedcba9876543210fedcba9876543210fedcba98").unwrap();
    let admission = OwnerEquityAdmissionPins {
        raw_manifest_sha256: raw.clone(),
        artifact_manifest_sha256: hash(&format!("artifact-{symbol}")),
        entitlement_sha256: entitlement.clone(),
        capture_code_commit: capture.clone(),
        materializer_code_commit: materializer.clone(),
    };
    let source = OwnerEquitySourcePins {
        capture_identity_sha256: hash(&format!("identity-{symbol}")),
        raw_batch_id: "00000000-0000-0000-0000-000000000001"
            .parse::<BatchId>()
            .unwrap(),
        raw_manifest_sha256: raw,
        batch_json_sha256: hash(&format!("batch-{symbol}")),
        entitlement_reference: "owner-approved-fixture".to_owned(),
        entitlement_sha256: entitlement,
        capture_code_commit: capture,
        materializer_code_commit: materializer,
        prior_candidate_sha256: None,
        prior_artifact_manifest_sha256: None,
        correction: None,
        files: vec![OwnerEquityRawFilePin {
            kind: market_data::ResponseKind::Bars,
            window_sequence: Some(1),
            file_name: format!("{symbol}-bars.json"),
            sha256: hash(&format!("file-{symbol}")),
            size_bytes: 1,
        }],
    };
    (admission, source)
}

fn close(path: PricePath, index: usize) -> u64 {
    match path {
        PricePath::Flat => 1_000,
        PricePath::Rising => 1_000 + 10 * index as u64,
        PricePath::BullishBelowTopFive => {
            if index <= 100 {
                1_000
            } else {
                1_000 + 2 * (index - 100) as u64
            }
        }
        PricePath::NeutralAboveTopFive => 1_000 + 20 * index.min(100) as u64,
    }
}

fn admitted(symbol: &str, path: PricePath, count: usize) -> OwnerEquityAdmittedCandidate {
    let end = as_of();
    let start = end.checked_add_days(-((count - 1) as i64)).unwrap();
    let bars = (0..count)
        .map(|index| {
            let session_date = start.checked_add_days(index as i64).unwrap();
            let close = close(path, index);
            OwnerEquityBar {
                session_date,
                open: close,
                high: close,
                low: close,
                close,
                volume: 1_000,
            }
        })
        .collect::<Vec<_>>();
    let (admission_pins, source_pins) = pins(symbol);
    let candidate = OwnerEquityGenerationCandidate {
        candidate_version: OWNER_EQUITY_V2_CANDIDATE_VERSION.to_owned(),
        contract_version: OWNER_EQUITY_V2_CONTRACT_VERSION.to_owned(),
        capture_kind: OwnerEquityCaptureKind::Initial,
        instrument_id: InstrumentId::parse(&format!("{symbol}.KRX")).unwrap(),
        display_name: None,
        requested_start: start,
        requested_end: end,
        target_observed_sessions: 261,
        minimum_observed_sessions: 121,
        observed_sessions: count as u32,
        first_observed_date: start,
        last_observed_date: end,
        bars,
        source_pins,
        price_semantics: PRICE_SEMANTICS.to_owned(),
        owner_only: true,
        vendor_snapshot: true,
        strict_pit: false,
        warnings: [
            OWNER_ONLY_WARNING,
            VENDOR_SNAPSHOT_WARNING,
            STRICT_PIT_WARNING,
            RESEARCH_ONLY_WARNING,
        ]
        .iter()
        .map(|warning| (*warning).to_owned())
        .collect(),
        claims_not_made: vec!["STRICT_POINT_IN_TIME".to_owned()],
    };
    OwnerEquityAdmittedCandidate::active_ready(
        candidate,
        OwnerEquityGeneration::new(1).unwrap(),
        admission_pins,
    )
}

fn snapshot(paths: &[(String, PricePath)]) -> OwnerEquitySignalSnapshotCandidate {
    let inputs = paths
        .iter()
        .map(|(symbol, path)| admitted(symbol, *path, 121))
        .collect::<Vec<_>>();
    OwnerEquitySignalSnapshotCandidate::compute(&inputs, as_of()).unwrap()
}

fn selected(
    snapshot: &OwnerEquitySignalSnapshotCandidate,
) -> factor_engine::OwnerEquityDailySelection {
    let replay = replay(snapshot);
    select_owner_equity_daily(&replay, as_of()).unwrap()
}

fn replay(snapshot: &OwnerEquitySignalSnapshotCandidate) -> OwnerEquitySignalSnapshotReplay {
    OwnerEquitySignalSnapshotReplay {
        factor_version: Some(snapshot.factor_version.clone()),
        as_of: snapshot.as_of,
        universe_sha256: snapshot.universe_sha256.clone(),
        row_count: snapshot.rows.len(),
        rows: snapshot.rows.clone(),
    }
}

#[test]
fn bullish_filter_runs_before_the_five_slot_limit() {
    let input = (1..=5)
        .map(|index| (format!("{index:06}"), PricePath::NeutralAboveTopFive))
        .chain(std::iter::once((
            "000006".to_owned(),
            PricePath::BullishBelowTopFive,
        )))
        .collect::<Vec<_>>();
    let snapshot = snapshot(&input);
    assert_eq!(snapshot.rows.last().unwrap().rank, 6);
    assert_eq!(
        snapshot.rows.last().unwrap().condition,
        ResearchCondition::Bullish
    );

    let result = selected(&snapshot);
    assert_eq!(result.evaluated_count, 6);
    assert_eq!(result.selected_count, 1);
    assert_eq!(result.cash_weight_bps, 8_000);
    assert!(result.rows[..5].iter().all(|row| {
        row.reason == OwnerEquityDailySelectionReason::ConditionNotBullish
            && row.recommendation_order.is_none()
            && row.target_weight_bps == 0
    }));
    assert_eq!(result.rows[5].rank, 6);
    assert_eq!(result.rows[5].recommendation_order, Some(1));
    assert_eq!(result.rows[5].target_weight_bps, 2_000);
}

#[test]
fn equal_scores_use_v2_id_order_across_the_selection_boundary() {
    let input = (1..=6)
        .rev()
        .map(|index| (format!("{index:06}"), PricePath::Rising))
        .collect::<Vec<_>>();
    let snapshot = snapshot(&input);
    let result = selected(&snapshot);

    assert_eq!(
        result
            .rows
            .iter()
            .map(|row| row.instrument_id.to_string())
            .collect::<Vec<_>>(),
        (1..=6)
            .map(|index| format!("{index:06}.KRX"))
            .collect::<Vec<_>>()
    );
    assert!(result.rows[..5].iter().enumerate().all(|(index, row)| {
        row.reason == OwnerEquityDailySelectionReason::Selected
            && row.recommendation_order == Some(index + 1)
            && row.target_weight_bps == 2_000
    }));
    assert_eq!(
        result.rows[5].reason,
        OwnerEquityDailySelectionReason::SelectionLimitReached
    );
    assert_eq!(result.rows[5].recommendation_order, None);
    assert_eq!(result.rows[5].target_weight_bps, 0);
    assert_eq!(result.cash_weight_bps, 0);
}

#[test]
fn persisted_rows_reject_tampering_wrong_day_and_unknown_versions() {
    let produced = snapshot(&[("000001".to_owned(), PricePath::Rising)]);
    let valid = replay(&produced);

    let mut tampered_rank = valid.clone();
    tampered_rank.rows[0].rank = 2;
    assert!(matches!(
        select_owner_equity_daily(&tampered_rank, as_of()),
        Err(OwnerEquityDailySelectionError::InvalidSnapshot(_))
    ));

    let mut tampered_universe = valid.clone();
    tampered_universe.rows[0].instrument_id = InstrumentId::parse("000999.KRX").unwrap();
    assert!(matches!(
        select_owner_equity_daily(&tampered_universe, as_of()),
        Err(OwnerEquityDailySelectionError::InvalidSnapshot(_))
    ));

    assert_eq!(
        select_owner_equity_daily(&valid, as_of().next_day()),
        Err(OwnerEquityDailySelectionError::WrongAsOfDate)
    );

    let mut unsupported = valid;
    unsupported.factor_version = Some("future-factor-version".to_owned());
    assert_eq!(
        select_owner_equity_daily(&unsupported, as_of()),
        Err(OwnerEquityDailySelectionError::UnsupportedFactorVersion)
    );
}

#[test]
fn one_bullish_and_one_neutral_instrument_keep_cash_explicit() {
    let bullish = snapshot(&[("000001".to_owned(), PricePath::Rising)]);
    let bullish_result = selected(&bullish);
    assert_eq!(bullish_result.rows[0].condition, ResearchCondition::Bullish);
    assert_eq!(bullish_result.selected_count, 1);
    assert_eq!(bullish_result.rows[0].target_weight_bps, 2_000);
    assert_eq!(bullish_result.cash_weight_bps, 8_000);

    let neutral = snapshot(&[("000002".to_owned(), PricePath::Flat)]);
    let neutral_result = selected(&neutral);
    assert_eq!(neutral_result.rows[0].condition, ResearchCondition::Neutral);
    assert_eq!(neutral_result.selected_count, 0);
    assert_eq!(neutral_result.rows[0].target_weight_bps, 0);
    assert_eq!(neutral_result.cash_weight_bps, 10_000);
}

#[test]
fn bullish_threshold_equalities_pass_and_adjacent_values_fail() {
    let produced = snapshot(&[("000001".to_owned(), PricePath::Rising)]);
    let mut exact = replay(&produced);
    let row = &mut exact.rows[0];
    row.return_20 = 0.02;
    row.sma_20 = 100.0;
    row.sma_60 = 100.0;
    row.trend_20_60 = 0.0;
    row.volatility_120 = 0.45;
    row.condition = ResearchCondition::Bullish;

    let selected = select_owner_equity_daily(&exact, as_of()).unwrap();
    assert_eq!(selected.rows[0].condition, ResearchCondition::Bullish);
    assert_eq!(selected.rows[0].target_weight_bps, 2_000);

    let mut below_return = exact.clone();
    below_return.rows[0].return_20 = 0.02_f64.next_down();
    below_return.rows[0].condition = ResearchCondition::Neutral;
    let result = select_owner_equity_daily(&below_return, as_of()).unwrap();
    assert_eq!(result.selected_count, 0);
    assert_eq!(result.cash_weight_bps, 10_000);

    let mut below_average = exact.clone();
    below_average.rows[0].sma_20 = 100.0_f64.next_down();
    below_average.rows[0].trend_20_60 = below_average.rows[0].sma_20 / 100.0 - 1.0;
    below_average.rows[0].condition = ResearchCondition::Neutral;
    let result = select_owner_equity_daily(&below_average, as_of()).unwrap();
    assert_eq!(result.selected_count, 0);

    let mut above_volatility = exact;
    above_volatility.rows[0].volatility_120 = 0.45_f64.next_up();
    above_volatility.rows[0].condition = ResearchCondition::Neutral;
    let result = select_owner_equity_daily(&above_volatility, as_of()).unwrap();
    assert_eq!(result.selected_count, 0);
}

#[test]
fn replay_is_deterministic_from_persisted_v2_rows_and_header() {
    let snapshot = snapshot(&[
        ("000001".to_owned(), PricePath::NeutralAboveTopFive),
        ("000002".to_owned(), PricePath::BullishBelowTopFive),
    ]);
    let first = selected(&snapshot);
    let replay = replay(&snapshot);
    let replayed = select_owner_equity_daily(&replay, as_of()).unwrap();
    let replayed_again = select_owner_equity_daily(&replay, as_of()).unwrap();

    assert_eq!(first, replayed);
    assert_eq!(replayed, replayed_again);
    assert_eq!(
        serde_json::to_vec(&replayed).unwrap(),
        serde_json::to_vec(&replayed_again).unwrap()
    );
}

#[test]
fn persisted_replay_rejects_missing_version_and_inconsistent_rows() {
    let snapshot = snapshot(&[("000001".to_owned(), PricePath::Rising)]);
    let mut replay = replay(&snapshot);

    replay.factor_version = None;
    assert_eq!(
        select_owner_equity_daily(&replay, as_of()),
        Err(OwnerEquityDailySelectionError::MissingFactorVersion)
    );

    replay.factor_version = Some(OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION.to_owned());
    replay.row_count += 1;
    assert_eq!(
        select_owner_equity_daily(&replay, as_of()),
        Err(OwnerEquityDailySelectionError::RowCountMismatch)
    );

    replay.row_count -= 1;
    replay.rows[0].volatility_120 = f64::NAN;
    assert!(matches!(
        select_owner_equity_daily(&replay, as_of()),
        Err(OwnerEquityDailySelectionError::InvalidSnapshot(_))
    ));
}

#[test]
fn empty_snapshot_is_not_a_valid_zero_selection() {
    let empty = OwnerEquitySignalSnapshotCandidate::compute(&[], as_of()).unwrap();
    let empty_replay = replay(&empty);
    assert_eq!(
        select_owner_equity_daily(&empty_replay, as_of()),
        Err(OwnerEquityDailySelectionError::EmptySnapshot)
    );

    let neutral = snapshot(&[("000001".to_owned(), PricePath::Flat)]);
    let valid_zero = selected(&neutral);
    assert_eq!(valid_zero.evaluated_count, 1);
    assert_eq!(valid_zero.selected_count, 0);
    assert_eq!(valid_zero.cash_weight_bps, 10_000);
}

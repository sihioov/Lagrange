//! Pure allocation policy for an Owner's verified daily V2 signal snapshot.

use domain::{OwnerEquityUniverseHash, TradingDate};
use serde::{Deserialize, Serialize};
use thiserror::Error;

use crate::fixed_stock_price_beta::ResearchCondition;
use crate::owner_equity_v2::{
    OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1, OwnerEquitySignalRow, OwnerEquitySnapshotError,
    verify_signal_rows,
};

/// Version of the Owner-registered daily selection and fixed-weight policy.
pub const OWNER_EQUITY_DAILY_SELECTION_VERSION: &str = "owner-equity-daily-bullish-top5-20pct-v1";

const SELECTION_LIMIT: usize = 5;
const TARGET_WEIGHT_BPS: u16 = 2_000;
const TOTAL_WEIGHT_BPS: u16 = 10_000;

/// One published V2 snapshot header and its matching rank-ordered rows.
/// `None` preserves an unversioned legacy header, which cannot be allocated.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct OwnerEquitySignalSnapshotReplay {
    pub factor_version: Option<String>,
    pub as_of: TradingDate,
    pub universe_sha256: OwnerEquityUniverseHash,
    pub row_count: usize,
    pub rows: Vec<OwnerEquitySignalRow>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum OwnerEquityDailySelectionReason {
    Selected,
    ConditionNotBullish,
    SelectionLimitReached,
}

/// One original V2-ranked instrument and its allocation outcome.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct OwnerEquityDailySelectionRow {
    pub instrument_id: domain::InstrumentId,
    pub rank: usize,
    pub condition: ResearchCondition,
    pub reason: OwnerEquityDailySelectionReason,
    pub recommendation_order: Option<usize>,
    pub target_weight_bps: u16,
}

/// Deterministic allocation result for one complete evaluated snapshot.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct OwnerEquityDailySelection {
    pub selection_version: String,
    pub as_of: TradingDate,
    pub evaluated_count: usize,
    pub selected_count: usize,
    pub rows: Vec<OwnerEquityDailySelectionRow>,
    pub cash_weight_bps: u16,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Error)]
pub enum OwnerEquityDailySelectionError {
    #[error("owner equity signal factor version is missing")]
    MissingFactorVersion,
    #[error("owner equity signal factor version is unsupported")]
    UnsupportedFactorVersion,
    #[error("owner equity signal snapshot date does not match the expected date")]
    WrongAsOfDate,
    #[error("owner equity signal snapshot has no evaluated rows")]
    EmptySnapshot,
    #[error("persisted owner equity signal row count does not match its header")]
    RowCountMismatch,
    #[error("owner equity signal snapshot failed verification")]
    InvalidSnapshot(OwnerEquitySnapshotError),
}

/// Selects up to five bullish rows in the verified V2 rank order.
pub fn select_owner_equity_daily(
    snapshot: &OwnerEquitySignalSnapshotReplay,
    expected_as_of: TradingDate,
) -> Result<OwnerEquityDailySelection, OwnerEquityDailySelectionError> {
    let factor_version = snapshot
        .factor_version
        .as_deref()
        .ok_or(OwnerEquityDailySelectionError::MissingFactorVersion)?;
    if factor_version != OWNER_EQUITY_V2_SIGNAL_FACTOR_VERSION_V1 {
        return Err(OwnerEquityDailySelectionError::UnsupportedFactorVersion);
    }
    if snapshot.as_of != expected_as_of {
        return Err(OwnerEquityDailySelectionError::WrongAsOfDate);
    }
    if snapshot.row_count != snapshot.rows.len() {
        return Err(OwnerEquityDailySelectionError::RowCountMismatch);
    }
    if snapshot.rows.is_empty() {
        return Err(OwnerEquityDailySelectionError::EmptySnapshot);
    }
    verify_signal_rows(&snapshot.rows, &snapshot.universe_sha256)
        .map_err(OwnerEquityDailySelectionError::InvalidSnapshot)?;
    Ok(build_selection(snapshot.as_of, &snapshot.rows))
}

fn build_selection(as_of: TradingDate, rows: &[OwnerEquitySignalRow]) -> OwnerEquityDailySelection {
    let mut selected_count = 0usize;
    let rows = rows
        .iter()
        .map(|row| {
            let (reason, recommendation_order, target_weight_bps) =
                if row.condition != ResearchCondition::Bullish {
                    (
                        OwnerEquityDailySelectionReason::ConditionNotBullish,
                        None,
                        0,
                    )
                } else if selected_count < SELECTION_LIMIT {
                    selected_count += 1;
                    (
                        OwnerEquityDailySelectionReason::Selected,
                        Some(selected_count),
                        TARGET_WEIGHT_BPS,
                    )
                } else {
                    (
                        OwnerEquityDailySelectionReason::SelectionLimitReached,
                        None,
                        0,
                    )
                };
            OwnerEquityDailySelectionRow {
                instrument_id: row.instrument_id.clone(),
                rank: row.rank,
                condition: row.condition,
                reason,
                recommendation_order,
                target_weight_bps,
            }
        })
        .collect::<Vec<_>>();
    let allocated_weight = TARGET_WEIGHT_BPS * selected_count as u16;

    OwnerEquityDailySelection {
        selection_version: OWNER_EQUITY_DAILY_SELECTION_VERSION.to_owned(),
        as_of,
        evaluated_count: rows.len(),
        selected_count,
        rows,
        cash_weight_bps: TOTAL_WEIGHT_BPS - allocated_weight,
    }
}

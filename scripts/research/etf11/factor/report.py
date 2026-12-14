"""ETF11 factor prediction diagnostics for the frozen AQ-04A panel contract."""

from __future__ import annotations

import hashlib
import io
import json
import math
import re
import sys
import warnings
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Protocol, Sequence

import numpy as np
import pandas as pd
from alphalens import performance as alphalens_performance
from alphalens import utils as alphalens_utils

import panel as panel_input


REPORT_SCHEMA = "etf11-factor-report-v1"
PRICE_PATTERN = re.compile(r"^[0-9]+\.[0-9]{4}$")
INSTRUMENT_PATTERN = re.compile(r"^[0-9]{6}\.KRX$")

EXPLORATION_START = "2017-08-01"
EXPLORATION_END = "2021-12-30"
EVALUATION_START = "2022-01-03"

HYPOTHESIS = (
    "Higher 12-1 month momentum ranks predict higher next-open price-return ranks "
    "over one XKRX trading interval."
)

REPORT_CONFIG: dict[str, Any] = {
    "hypothesis": HYPOTHESIS,
    "signal_factor": "momentum_12_1",
    "forward_return_formula": "open[i+1+h] / open[i+1] - 1",
    "horizons": [1, 5, 20],
    "primary_horizon": 1,
    "quantiles": 3,
    "quantile_ties": "preserve tied factor values; omit dates that cannot form 3 groups",
    "rank_ties": "average ranks",
    "exploration_start": EXPLORATION_START,
    "exploration_last_session": EXPLORATION_END,
    "evaluation_start": EVALUATION_START,
    "bootstrap": {
        "seed": 42,
        "replicates": 2000,
        "calendar_month_block_lengths": [1, 3, 6],
        "interval": "95th percentile interval",
        "weighting": "equal weight per valid daily Rank IC",
    },
    "regime": "069500.KRX adjusted-close return over the prior 60 XKRX sessions",
    "returns": "price return only; cash distributions excluded",
    "owner_boundary": "OWNER_ONLY; vendor_snapshot=true; strict_pit=false",
}


@dataclass(frozen=True)
class Horizon:
    sessions: int
    label: str


HORIZONS = (Horizon(1, "1D"), Horizon(5, "5D"), Horizon(20, "20D"))


@dataclass(frozen=True)
class RowInput(Protocol):
    session_date: str
    instrument_id: str
    raw_open: str | None
    raw_close: str
    raw_volume: int
    adjusted_close: str
    momentum_12_1: float | None
    return_12m: float | None
    vol_60: float | None


class PanelInput(Protocol):
    source: str
    rows: Sequence[RowInput]
    pins: dict[str, str]
    calendar_sha256: str


@dataclass(frozen=True)
class PanelTables:
    dates: pd.DatetimeIndex
    instruments: tuple[str, ...]
    open_price_units: pd.DataFrame
    adjusted_close: pd.DataFrame
    factors: dict[str, pd.DataFrame]
    input_identity_by_segment: dict[str, dict[str, Any]]
    pins_sha256: str
    calendar_sha256: str
    source: str


@dataclass(frozen=True)
class ForwardReturns:
    horizon: Horizon
    returns: pd.DataFrame
    entry_dates: pd.Series
    exit_dates: pd.Series


@dataclass(frozen=True)
class DailyMeasure:
    value: float | None
    reason: str | None


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=True,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_json(value: Any) -> str:
    return _sha256_bytes(_canonical_json(value).encode("utf-8"))


def _date_string(value: Any) -> str:
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError("invalid session date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("invalid session date") from exc
    if parsed.isoformat() != value:
        raise ValueError("invalid session date")
    return value


def _price(value: Any, *, allow_missing: bool) -> float:
    if value is None and allow_missing:
        return math.nan
    if not isinstance(value, str) or not PRICE_PATTERN.fullmatch(value):
        raise ValueError("invalid fixed-point price")
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError("invalid positive price")
    return number


def _optional_factor(value: Any) -> float:
    if value is None:
        return math.nan
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        raise ValueError("invalid factor value")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("invalid factor value")
    return number


def _row_value(row: RowInput, name: str) -> Any:
    try:
        return getattr(row, name)
    except AttributeError as exc:
        raise ValueError("panel row does not match the frozen interface") from exc


def build_panel_tables(panel: PanelInput) -> PanelTables:
    """Parse the frozen row contract into date-by-instrument pivot tables."""
    if panel.source not in {"SYNTHETIC", "OWNER_ONLY"}:
        raise ValueError("unsupported panel source")
    if not isinstance(panel.rows, Sequence) or not panel.rows:
        raise ValueError("panel has no rows")
    if not isinstance(panel.calendar_sha256, str) or not re.fullmatch(
        r"sha256:[0-9a-f]{64}", panel.calendar_sha256
    ):
        raise ValueError("invalid calendar identity")
    if not isinstance(panel.pins, dict) or any(
        not isinstance(key, str) or not isinstance(value, str)
        for key, value in panel.pins.items()
    ):
        raise ValueError("invalid panel pin identity")

    records: list[dict[str, Any]] = []
    keys: set[tuple[str, str]] = set()
    instruments: set[str] = set()
    for row in panel.rows:
        session_date = _date_string(_row_value(row, "session_date"))
        instrument_id = _row_value(row, "instrument_id")
        if not isinstance(instrument_id, str) or not INSTRUMENT_PATTERN.fullmatch(
            instrument_id
        ):
            raise ValueError("invalid instrument identifier")
        key = (session_date, instrument_id)
        if key in keys:
            raise ValueError("duplicate panel key")
        keys.add(key)
        instruments.add(instrument_id)

        raw_open = _row_value(row, "raw_open")
        raw_close = _row_value(row, "raw_close")
        adjusted_close = _row_value(row, "adjusted_close")
        raw_volume = _row_value(row, "raw_volume")
        if not isinstance(raw_close, str):
            raise ValueError("invalid close price")
        if isinstance(raw_volume, bool) or not isinstance(raw_volume, int) or raw_volume < 0:
            raise ValueError("invalid raw volume")
        _price(raw_open, allow_missing=True)
        _price(raw_close, allow_missing=False)
        adjusted_number = _price(adjusted_close, allow_missing=True)
        momentum = _optional_factor(_row_value(row, "momentum_12_1"))
        return_12m = _optional_factor(_row_value(row, "return_12m"))
        vol_60 = _optional_factor(_row_value(row, "vol_60"))

        records.append(
            {
                "session_date": session_date,
                "instrument_id": instrument_id,
                "raw_open": raw_open,
                "raw_close": raw_close,
                "raw_volume": raw_volume,
                "adjusted_close": adjusted_close,
                "momentum_12_1": None if math.isnan(momentum) else momentum,
                "return_12m": None if math.isnan(return_12m) else return_12m,
                "vol_60": None if math.isnan(vol_60) else vol_60,
                "_adjusted_number": adjusted_number,
                "_momentum_number": momentum,
                "_return_12m_number": return_12m,
                "_vol_60_number": vol_60,
            }
        )
    if len(instruments) != 11:
        raise ValueError("panel must contain the fixed ETF11 universe")

    ordered = sorted(records, key=lambda item: (item["session_date"], item["instrument_id"]))
    identity_rows = [
        {
            key: record[key]
            for key in (
                "session_date",
                "instrument_id",
                "raw_open",
                "raw_close",
                "raw_volume",
                "adjusted_close",
                "momentum_12_1",
                "return_12m",
                "vol_60",
            )
        }
        for record in ordered
    ]
    pins_sha256 = _sha256_json(panel.pins)
    dates = pd.DatetimeIndex(
        sorted({pd.Timestamp(record["session_date"]) for record in ordered}), name="date"
    )
    asset_columns = tuple(sorted(instruments))
    panel_end = ordered[-1]["session_date"]
    identity_by_segment: dict[str, dict[str, Any]] = {}
    for name, cutoff in (
        ("exploration", EXPLORATION_END),
        ("evaluation", panel_end),
    ):
        selected = [record for record in identity_rows if record["session_date"] <= cutoff]
        identity_by_segment[name] = {
            "rows_sha256": _sha256_json(selected),
            "session_count": len({record["session_date"] for record in selected}),
            "row_count": len(selected),
        }
    raw_frame = pd.DataFrame.from_records(ordered)
    raw_frame["_open_units"] = pd.Series(
        [
            int(value.replace(".", "")) if pd.notna(value) else None
            for value in raw_frame["raw_open"]
        ],
        dtype=object,
    )
    raw_frame["date"] = pd.to_datetime(raw_frame["session_date"], format="%Y-%m-%d")

    def pivot(value: str, dtype: type = float) -> pd.DataFrame:
        return (
            raw_frame.pivot(index="date", columns="instrument_id", values=value)
            .reindex(index=dates, columns=asset_columns)
            .astype(dtype)
        )

    return PanelTables(
        dates=dates,
        instruments=asset_columns,
        open_price_units=pivot("_open_units", object),
        adjusted_close=pivot("_adjusted_number"),
        factors={
            "momentum_12_1": pivot("_momentum_number"),
            "return_12m": pivot("_return_12m_number"),
            "vol_60": pivot("_vol_60_number"),
        },
        input_identity_by_segment=identity_by_segment,
        pins_sha256=pins_sha256,
        calendar_sha256=panel.calendar_sha256,
        source=panel.source,
    )


def forward_returns(open_price_units: pd.DataFrame, horizon: Horizon) -> ForwardReturns:
    """Build each horizon from the next session's open, without filling gaps."""
    dates = pd.DatetimeIndex(open_price_units.index)
    if horizon.sessions < 1 or not dates.is_monotonic_increasing or dates.has_duplicates:
        raise ValueError("invalid forward-return horizon or session index")
    entry_dates = pd.Series(dates, index=dates, name="entry_date").shift(-1)
    exit_dates = pd.Series(dates, index=dates, name="exit_date").shift(-(horizon.sessions + 1))
    entry = open_price_units.shift(-1)
    exit_prices = open_price_units.shift(-(horizon.sessions + 1))
    returns = exit_prices.sub(entry).div(entry).astype(float)
    return ForwardReturns(horizon, returns, entry_dates, exit_dates)


def _segment_for(value: pd.Timestamp, evaluation_end: pd.Timestamp) -> str | None:
    day = value.date().isoformat()
    if EXPLORATION_START <= day <= EXPLORATION_END:
        return "exploration"
    if EVALUATION_START <= day <= evaluation_end.date().isoformat():
        return "evaluation"
    return None


def _rank_correlation(x: Sequence[float], y: Sequence[float]) -> DailyMeasure:
    left = np.asarray(x, dtype=float)
    right = np.asarray(y, dtype=float)
    if left.size < 2:
        return DailyMeasure(None, "fewer_than_two_pairs")
    if np.ptp(left) == 0:
        return DailyMeasure(None, "factor_constant")
    if np.ptp(right) == 0:
        return DailyMeasure(None, "forward_return_constant")
    left_rank = pd.Series(left).rank(method="average").to_numpy(dtype=float)
    right_rank = pd.Series(right).rank(method="average").to_numpy(dtype=float)
    value = float(np.corrcoef(left_rank, right_rank)[0, 1])
    if not math.isfinite(value):
        return DailyMeasure(None, "rank_correlation_undefined")
    return DailyMeasure(value, None)


def _pearson_correlation(x: Sequence[float], y: Sequence[float]) -> DailyMeasure:
    left = np.asarray(x, dtype=float)
    right = np.asarray(y, dtype=float)
    if left.size < 2:
        return DailyMeasure(None, "fewer_than_two_pairs")
    if np.ptp(left) == 0:
        return DailyMeasure(None, "factor_constant")
    if np.ptp(right) == 0:
        return DailyMeasure(None, "forward_return_constant")
    value = float(np.corrcoef(left, right)[0, 1])
    if not math.isfinite(value):
        return DailyMeasure(None, "pearson_correlation_undefined")
    return DailyMeasure(value, None)


def _quantile_possible(factor_values: Sequence[float]) -> bool:
    values = pd.Series(np.asarray(factor_values, dtype=float))
    try:
        groups = pd.qcut(values, q=3, labels=[1, 2, 3], duplicates="raise")
    except ValueError:
        return False
    return bool(groups.notna().all() and groups.nunique() == 3)


def _summarize_measure(
    records: Sequence[dict[str, Any]],
    key: str,
    observation_count_key: str = "factor_return_observations",
) -> dict[str, Any]:
    usable = [record for record in records if record.get(key) is not None]
    values = np.asarray([record[key] for record in usable], dtype=float)
    if values.size == 0:
        return {
            "valid_days": 0,
            "valid_observations": 0,
            "mean": None,
            "median": None,
            "positive_fraction": None,
        }
    return {
        "valid_days": int(values.size),
        "valid_observations": int(
            sum(record.get(observation_count_key, 0) for record in usable)
        ),
        "mean": float(values.mean()),
        "median": float(np.median(values)),
        "positive_fraction": float(np.mean(values > 0)),
    }


def _summary_of_values(values: Sequence[float], *, observation_count: int | None = None) -> dict[str, Any]:
    array = np.asarray(list(values), dtype=float)
    if array.size == 0:
        return {
            "valid_days": 0,
            "valid_observations": 0 if observation_count is None else observation_count,
            "mean": None,
            "median": None,
            "positive_fraction": None,
        }
    return {
        "valid_days": int(array.size),
        "valid_observations": int(array.size if observation_count is None else observation_count),
        "mean": float(array.mean()),
        "median": float(np.median(array)),
        "positive_fraction": float(np.mean(array > 0)),
    }


def _reason_counts(daily: Sequence[dict[str, Any]], metric: str) -> dict[str, int]:
    reasons = Counter(
        record[f"{metric}_reason"]
        for record in daily
        if record.get(f"{metric}_reason") is not None
    )
    return dict(sorted(reasons.items()))


def _safe_alphalens_ic(rows: list[dict[str, Any]], label: str) -> dict[str, float]:
    if not rows:
        return {}
    index = pd.MultiIndex.from_tuples(
        [(row["date"], row["asset"]) for row in rows], names=["date", "asset"]
    )
    factor_data = pd.DataFrame(
        {
            "factor": [row["factor"] for row in rows],
            label: [row["forward_return"] for row in rows],
        },
        index=index,
    ).sort_index()
    try:
        with warnings.catch_warnings(record=True) as caught, redirect_stdout(
            io.StringIO()
        ), redirect_stderr(io.StringIO()):
            warnings.simplefilter("always")
            result = alphalens_performance.factor_information_coefficient(factor_data)
    except Exception as exc:
        raise ValueError("Alphalens Rank IC calculation failed") from exc
    if any(warning.category.__name__ != "ConstantInputWarning" for warning in caught):
        raise ValueError("Alphalens Rank IC emitted an unexpected warning")
    if label not in result.columns:
        raise ValueError("Alphalens Rank IC returned an undocumented shape")
    values: dict[str, float] = {}
    for timestamp, value in result[label].items():
        date_key = pd.Timestamp(timestamp).date().isoformat()
        if pd.notna(value):
            number = float(value)
            if not math.isfinite(number):
                raise ValueError("Alphalens Rank IC returned a non-finite value")
            values[date_key] = number
        else:
            values[date_key] = math.nan
    return values


def _alphalens_quantiles(
    rows: list[dict[str, Any]], label: str
) -> dict[str, dict[str, dict[str, Any]]]:
    if not rows:
        return {}
    index = pd.MultiIndex.from_tuples(
        [(row["date"], row["asset"]) for row in rows], names=["date", "asset"]
    )
    factor = pd.Series([row["factor"] for row in rows], index=index, name="factor")
    returns = pd.DataFrame({label: [row["forward_return"] for row in rows]}, index=index)
    try:
        with warnings.catch_warnings(record=True) as caught, redirect_stdout(
            io.StringIO()
        ), redirect_stderr(io.StringIO()):
            warnings.simplefilter("always")
            clean = alphalens_utils.get_clean_factor(
                factor, returns, quantiles=3, max_loss=0
            )
    except Exception as exc:
        raise ValueError("Alphalens quantile calculation failed") from exc
    if caught:
        raise ValueError("Alphalens quantile calculation emitted an unexpected warning")
    if "factor_quantile" not in clean.columns or label not in clean.columns:
        raise ValueError("Alphalens quantile calculation returned an undocumented shape")
    grouped = clean.groupby(["date", "factor_quantile"], sort=True)[label].agg(
        ["mean", "count"]
    )
    output: dict[str, dict[str, dict[str, Any]]] = {}
    for (timestamp, quantile), values in grouped.iterrows():
        date_key = pd.Timestamp(timestamp).date().isoformat()
        output.setdefault(date_key, {})[str(int(quantile))] = {
            "mean_return": float(values["mean"]),
            "count": int(values["count"]),
        }
    for date_key, groups in output.items():
        if set(groups) != {"1", "2", "3"}:
            raise ValueError("Alphalens quantiles did not preserve all three groups")
    return output


def _benchmark_regime(tables: PanelTables) -> pd.Series:
    benchmark = "069500.KRX"
    if benchmark not in tables.adjusted_close.columns:
        return pd.Series(np.nan, index=tables.dates, name="benchmark_60d_return")
    prices = tables.adjusted_close[benchmark]
    return prices.divide(prices.shift(60)) - 1.0


def _monthly_bootstrap(
    daily: Sequence[dict[str, Any]],
    *,
    replicates: int = 2000,
    seed: int = 42,
) -> dict[str, Any]:
    segment_days = list(daily)
    if not segment_days:
        return {"reason": "no_signal_months", "calendar_months": 0, "block_lengths": {}}
    first_month = pd.Period(min(record["signal_date"] for record in segment_days), freq="M")
    last_month = pd.Period(max(record["signal_date"] for record in segment_days), freq="M")
    months = list(pd.period_range(first_month, last_month, freq="M"))
    values_by_month: dict[str, list[float]] = {str(month): [] for month in months}
    for record in segment_days:
        value = record.get("rank_ic")
        if value is not None:
            values_by_month[str(pd.Period(record["signal_date"], freq="M"))].append(float(value))
    month_sums = np.asarray(
        [sum(values_by_month[str(month)]) for month in months], dtype=float
    )
    month_counts = np.asarray(
        [len(values_by_month[str(month)]) for month in months], dtype=np.int64
    )
    valid_days = int(month_counts.sum())
    block_lengths: dict[str, Any] = {}
    rng = np.random.default_rng(seed)
    for requested_length in (1, 3, 6):
        length = min(requested_length, len(months))
        if valid_days == 0 or length == 0:
            block_lengths[str(requested_length)] = {
                "status": "unavailable",
                "reason": "no_valid_rank_ic_days" if valid_days == 0 else "no_signal_months",
                "valid_replicates": 0,
                "lower_95": None,
                "upper_95": None,
            }
            continue
        blocks_per_replicate = math.ceil(len(months) / length)
        starts = rng.integers(
            0,
            len(months) - length + 1,
            size=(replicates, blocks_per_replicate),
        )
        offsets = np.arange(length, dtype=np.int64)
        selected = (starts[:, :, None] + offsets[None, None, :]).reshape(
            replicates, -1
        )[:, : len(months)]
        sums = month_sums[selected].sum(axis=1)
        counts = month_counts[selected].sum(axis=1)
        means = np.divide(
            sums,
            counts,
            out=np.full(replicates, np.nan, dtype=float),
            where=counts > 0,
        )
        usable = means[np.isfinite(means)]
        if usable.size == 0:
            lower = upper = None
        else:
            lower, upper = np.percentile(usable, [2.5, 97.5]).tolist()
        block_lengths[str(requested_length)] = {
            "status": "available" if usable.size else "unavailable",
            "reason": None if usable.size else "no_valid_bootstrap_samples",
            "calendar_block_months": length,
            "valid_days": valid_days,
            "valid_replicates": int(usable.size),
            "lower_95": None if lower is None else float(lower),
            "upper_95": None if upper is None else float(upper),
        }
    return {
        "calendar_months": len(months),
        "valid_days": valid_days,
        "weighting": "equal weight per valid daily Rank IC",
        "seed": seed,
        "replicates": replicates,
        "block_lengths": block_lengths,
    }


def _conclusion(interval: dict[str, Any] | None) -> str:
    if interval is None or interval.get("lower_95") is None or interval.get("upper_95") is None:
        return "insufficient_sample"
    if interval["lower_95"] > 0:
        return "positive_relation_supported"
    if interval["upper_95"] < 0:
        return "negative_relation_supported"
    return "uncertain_zero_in_interval"


def _daily_summary(
    segment: str,
    horizon: Horizon,
    tables: PanelTables,
    forward: ForwardReturns,
    benchmark_returns: pd.Series,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    end = tables.dates[-1]
    factor_panel = tables.factors["momentum_12_1"]
    return_12m_panel = tables.factors["return_12m"]
    vol_60_panel = tables.factors["vol_60"]
    daily: list[dict[str, Any]] = []
    counters: Counter[str] = Counter()
    corr_rows: list[dict[str, Any]] = []
    quantile_rows: list[dict[str, Any]] = []
    manual_by_date: dict[str, DailyMeasure] = {}
    pearson_by_date: dict[str, DailyMeasure] = {}
    auxiliary_by_date: dict[str, dict[str, DailyMeasure]] = {}
    quantile_expected_sizes: dict[str, dict[str, int]] = {}
    forward_date_values = forward.returns

    for position, signal_timestamp in enumerate(tables.dates):
        if _segment_for(signal_timestamp, end) != segment:
            continue
        signal_date = signal_timestamp.date().isoformat()
        entry_timestamp = (
            tables.dates[position + 1]
            if position + 1 < len(tables.dates)
            else None
        )
        exit_position = position + 1 + horizon.sessions
        exit_timestamp = tables.dates[exit_position] if exit_position < len(tables.dates) else None
        calendar_available = entry_timestamp is not None and exit_timestamp is not None
        exit_segment = (
            _segment_for(exit_timestamp, end) if exit_timestamp is not None else None
        )
        crosses_segment = calendar_available and exit_segment != segment
        per_day: list[dict[str, Any]] = []
        for instrument in tables.instruments:
            counters["signal_pairs"] += 1
            if not calendar_available:
                counters["insufficient_future_pairs"] += 1
                continue
            counters["calendar_eligible_pairs"] += 1
            if crosses_segment:
                counters["boundary_excluded_pairs"] += 1
                continue
            entry_open = tables.open_price_units.at[entry_timestamp, instrument]
            exit_open = tables.open_price_units.at[exit_timestamp, instrument]
            entry_valid = pd.notna(entry_open) and entry_open > 0
            exit_valid = pd.notna(exit_open) and exit_open > 0
            if not entry_valid:
                counters["missing_entry_open_pairs"] += 1
            if not exit_valid:
                counters["missing_exit_open_pairs"] += 1
            if not entry_valid or not exit_valid:
                counters["missing_open_pairs"] += 1
                continue
            counters["valid_forward_pairs"] += 1
            future_return = float(forward_date_values.at[signal_timestamp, instrument])
            factor_value = factor_panel.at[signal_timestamp, instrument]
            return_12m = return_12m_panel.at[signal_timestamp, instrument]
            vol_60 = vol_60_panel.at[signal_timestamp, instrument]
            if pd.isna(factor_value):
                counters["missing_momentum_pairs"] += 1
            else:
                counters["momentum_return_pairs"] += 1
            observation = {
                "asset": instrument,
                "factor": None if pd.isna(factor_value) else float(factor_value),
                "forward_return": future_return,
                "return_12m": None if pd.isna(return_12m) else float(return_12m),
                "vol_60": None if pd.isna(vol_60) else float(vol_60),
            }
            per_day.append(observation)

        usable = [row for row in per_day if row["factor"] is not None]
        for row in usable:
            corr_rows.append(
                {
                    "date": signal_timestamp,
                    "asset": row["asset"],
                    "factor": row["factor"],
                    "forward_return": row["forward_return"],
                }
            )
        factor_values = [row["factor"] for row in usable]
        forward_values = [row["forward_return"] for row in usable]
        rank_measure = _rank_correlation(factor_values, forward_values)
        pearson_measure = _pearson_correlation(factor_values, forward_values)
        manual_by_date[signal_date] = rank_measure
        pearson_by_date[signal_date] = pearson_measure
        auxiliary_by_date[signal_date] = {
            "return_12m_rank_ic": _rank_correlation(
                [row["return_12m"] for row in per_day if row["return_12m"] is not None],
                [row["forward_return"] for row in per_day if row["return_12m"] is not None],
            ),
            "vol_60_rank_ic": _rank_correlation(
                [row["vol_60"] for row in per_day if row["vol_60"] is not None],
                [row["forward_return"] for row in per_day if row["vol_60"] is not None],
            ),
        }
        can_quantile = len(usable) >= 3 and _quantile_possible(factor_values)
        if can_quantile:
            expected = pd.qcut(
                pd.Series(factor_values), q=3, labels=[1, 2, 3], duplicates="raise"
            )
            expected_counts = expected.value_counts().sort_index()
            quantile_expected_sizes[signal_date] = {
                str(int(group)): int(count) for group, count in expected_counts.items()
            }
            for row in usable:
                quantile_rows.append(
                    {
                        "date": signal_timestamp,
                        "asset": row["asset"],
                        "factor": row["factor"],
                        "forward_return": row["forward_return"],
                    }
                )

        regime_return = benchmark_returns.at[signal_timestamp]
        if pd.isna(regime_return):
            regime = "unavailable"
        elif float(regime_return) > 0:
            regime = "benchmark_60d_positive"
        else:
            regime = "benchmark_60d_nonpositive"

        day_status = "analysed" if per_day else "unavailable"
        if not calendar_available:
            day_status = "insufficient_future_sessions"
        elif crosses_segment:
            day_status = "cross_segment_boundary"
        elif not per_day:
            day_status = "missing_open"
        elif len(usable) != len(per_day):
            day_status = "partial_factor_coverage"

        daily.append(
            {
                "signal_date": signal_date,
                "entry_date": None if entry_timestamp is None else entry_timestamp.date().isoformat(),
                "exit_date": None if exit_timestamp is None else exit_timestamp.date().isoformat(),
                "status": day_status,
                "regime": regime,
                "signal_pairs": len(tables.instruments),
                "calendar_eligible_pairs": len(tables.instruments) if calendar_available else 0,
                "boundary_excluded_pairs": len(tables.instruments) if crosses_segment else 0,
                "valid_forward_pairs": len(per_day),
                "factor_return_observations": len(usable),
                "return_12m_rank_ic_observations": sum(
                    row["return_12m"] is not None for row in per_day
                ),
                "vol_60_rank_ic_observations": sum(
                    row["vol_60"] is not None for row in per_day
                ),
                "rank_ic": None,
                "rank_ic_reason": rank_measure.reason,
                "ic": None,
                "ic_reason": pearson_measure.reason,
                "return_12m_rank_ic": auxiliary_by_date[signal_date]["return_12m_rank_ic"].value,
                "return_12m_rank_ic_reason": auxiliary_by_date[signal_date]["return_12m_rank_ic"].reason,
                "vol_60_rank_ic": auxiliary_by_date[signal_date]["vol_60_rank_ic"].value,
                "vol_60_rank_ic_reason": auxiliary_by_date[signal_date]["vol_60_rank_ic"].reason,
                "quantile_groups": None,
                "quantile_reason": (
                    None if can_quantile else "three_tie_preserving_groups_not_defined"
                ),
            }
        )

    alphalens_values = _safe_alphalens_ic(corr_rows, horizon.label)
    quantile_values = _alphalens_quantiles(quantile_rows, horizon.label)
    for record in daily:
        signal_date = record["signal_date"]
        manual = manual_by_date[signal_date]
        library_value = alphalens_values.get(signal_date, math.nan)
        if manual.value is None:
            if not math.isnan(library_value):
                raise ValueError("Alphalens returned Rank IC for an undefined correlation")
            record["rank_ic_reason"] = manual.reason
        else:
            if math.isnan(library_value) or abs(library_value - manual.value) > 1e-12:
                raise ValueError("Alphalens Rank IC disagrees with independent average ranks")
            record["rank_ic"] = float(library_value)
            record["rank_ic_reason"] = None
        pearson = pearson_by_date[signal_date]
        record["ic"] = pearson.value
        record["ic_reason"] = pearson.reason
        groups = quantile_values.get(signal_date)
        if groups is not None:
            expected_sizes = quantile_expected_sizes[signal_date]
            actual_sizes = {group: values["count"] for group, values in groups.items()}
            if actual_sizes != expected_sizes:
                raise ValueError("Alphalens changed tie-preserving quantile membership")
            record["quantile_groups"] = groups
            record["quantile_reason"] = None
            record["quantile_high_minus_low"] = (
                groups["3"]["mean_return"] - groups["1"]["mean_return"]
            )
        else:
            record["quantile_high_minus_low"] = None

    for record in daily:
        counters[f"daily_status:{record['status']}"] += 1
        if record["rank_ic"] is None:
            counters[f"rank_ic_reason:{record['rank_ic_reason']}"] += 1
        if record["ic"] is None:
            counters[f"ic_reason:{record['ic_reason']}"] += 1
        if record["quantile_groups"] is None:
            counters[f"quantile_reason:{record['quantile_reason']}"] += 1

    valid_groups = [record for record in daily if record["quantile_groups"] is not None]
    quantile_summary: dict[str, Any] = {}
    for quantile in ("1", "2", "3"):
        daily_values = [
            record["quantile_groups"][quantile]["mean_return"] for record in valid_groups
        ]
        observation_values = [
            record["quantile_groups"][quantile]["mean_return"]
            * record["quantile_groups"][quantile]["count"]
            for record in valid_groups
        ]
        count = sum(
            record["quantile_groups"][quantile]["count"] for record in valid_groups
        )
        quantile_summary[quantile] = {
            "valid_days": len(valid_groups),
            "observation_count": count,
            "mean_daily_return": (
                None if not daily_values else float(np.mean(daily_values))
            ),
            "mean_observation_return": (
                None if count == 0 else float(sum(observation_values) / count)
            ),
            "mean_group_count": (
                None if not valid_groups else float(count / len(valid_groups))
            ),
        }
    spreads = [record["quantile_high_minus_low"] for record in valid_groups]

    month_count = len(
        {record["signal_date"][:7] for record in daily if record["calendar_eligible_pairs"]}
    )
    if counters["signal_pairs"] != (
        counters["calendar_eligible_pairs"] + counters["insufficient_future_pairs"]
    ):
        raise ValueError("forward-pair input counts do not reconcile")
    if counters["calendar_eligible_pairs"] != (
        counters["boundary_excluded_pairs"]
        + counters["missing_open_pairs"]
        + counters["valid_forward_pairs"]
    ):
        raise ValueError("forward-pair eligibility counts do not reconcile")
    if counters["valid_forward_pairs"] != (
        counters["missing_momentum_pairs"] + counters["momentum_return_pairs"]
    ):
        raise ValueError("factor coverage counts do not reconcile")
    counters_as_dict = dict(sorted(counters.items()))
    result = {
        "segment": segment,
        "phase": "exploration" if segment == "exploration" else "holdout_evaluation",
        "horizon_sessions": horizon.sessions,
        "horizon_label": horizon.label,
        "monthly_reference_pairs": month_count,
        "counts": {
            "signal_days": len(daily),
            "calendar_eligible_days": sum(
                record["calendar_eligible_pairs"] > 0 for record in daily
            ),
            "valid_rank_ic_days": sum(record["rank_ic"] is not None for record in daily),
            "valid_ic_days": sum(record["ic"] is not None for record in daily),
            "valid_quantile_days": len(valid_groups),
            "rank_ic_undefined_reasons": _reason_counts(daily, "rank_ic"),
            "ic_undefined_reasons": _reason_counts(daily, "ic"),
            "return_12m_rank_ic_undefined_reasons": _reason_counts(
                daily, "return_12m_rank_ic"
            ),
            "vol_60_rank_ic_undefined_reasons": _reason_counts(daily, "vol_60_rank_ic"),
            "quantile_undefined_reasons": _reason_counts(daily, "quantile"),
            "pair_status": counters_as_dict,
        },
        "rank_ic": _summarize_measure(daily, "rank_ic"),
        "ic": _summarize_measure(daily, "ic"),
        "diagnostics": {
            "return_12m_rank_ic": _summarize_measure(
                daily, "return_12m_rank_ic", "return_12m_rank_ic_observations"
            ),
            "vol_60_rank_ic": _summarize_measure(
                daily, "vol_60_rank_ic", "vol_60_rank_ic_observations"
            ),
        },
        "quantiles": {
            "groups": quantile_summary,
            "high_minus_low": _summary_of_values(
                spreads,
                observation_count=sum(
                    record["factor_return_observations"] for record in valid_groups
                ),
            ),
        },
        "daily": daily,
    }
    return result, daily


def _paired_shared_days(horizon_results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    daily_by_horizon = {
        label: {record["signal_date"]: record for record in result["daily"]}
        for label, result in horizon_results.items()
    }
    common_dates = sorted(
        set.intersection(
            *[
                {
                    day
                    for day, record in records.items()
                    if record.get("rank_ic") is not None
                }
                for records in daily_by_horizon.values()
            ]
        )
    )
    common_dates_by_metric = {
        "rank_ic": common_dates,
        "ic": sorted(
            set.intersection(
                *[
                    {
                        day
                        for day, record in records.items()
                        if record.get("ic") is not None
                    }
                    for records in daily_by_horizon.values()
                ]
            )
        ),
        "quantile_high_minus_low": sorted(
            set.intersection(
                *[
                    {
                        day
                        for day, record in records.items()
                        if record.get("quantile_high_minus_low") is not None
                    }
                    for records in daily_by_horizon.values()
                ]
            )
        ),
    }
    paired: dict[str, Any] = {"shared_days_all_horizons": len(common_dates), "metrics": {}}
    for metric, dates in common_dates_by_metric.items():
        summaries: dict[str, Any] = {}
        per_day_values: dict[str, dict[str, float]] = {}
        for label, records in daily_by_horizon.items():
            values = [float(records[day][metric]) for day in dates]
            summaries[label] = _summary_of_values(values)
            per_day_values[label] = dict(zip(dates, values, strict=True))
        differences: dict[str, Any] = {}
        base = per_day_values["1D"]
        for label in ("5D", "20D"):
            diff = [per_day_values[label][day] - base[day] for day in dates]
            differences[f"{label}_minus_1D"] = _summary_of_values(diff)
        paired["metrics"][metric] = {
            "shared_days": len(dates),
            "by_horizon": summaries,
            "paired_differences": differences,
        }
    return paired


def _regime_summary(horizon_results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for label, result in horizon_results.items():
        buckets: dict[str, list[dict[str, Any]]] = {
            "benchmark_60d_positive": [],
            "benchmark_60d_nonpositive": [],
            "unavailable": [],
        }
        for record in result["daily"]:
            buckets[record["regime"]].append(record)
        output[label] = {}
        for regime, records in buckets.items():
            output[label][regime] = {
                "signal_days": len(records),
                "rank_ic": _summarize_measure(records, "rank_ic"),
                "ic": _summarize_measure(records, "ic"),
                "diagnostics": {
                    "return_12m_rank_ic": _summarize_measure(
                        records,
                        "return_12m_rank_ic",
                        "return_12m_rank_ic_observations",
                    ),
                    "vol_60_rank_ic": _summarize_measure(
                        records, "vol_60_rank_ic", "vol_60_rank_ic_observations"
                    ),
                },
                "quantile_high_minus_low": _summary_of_values(
                    [
                        record["quantile_high_minus_low"]
                        for record in records
                        if record.get("quantile_high_minus_low") is not None
                    ]
                ),
            }
    return output


def build_report(panel: PanelInput, segments: Sequence[str]) -> dict[str, Any]:
    """Measure only the requested segments using independently built horizons."""
    if not segments or any(name not in {"exploration", "evaluation"} for name in segments):
        raise ValueError("invalid report segments")
    if panel.source == "OWNER_ONLY" and len(segments) != 1:
        raise ValueError("owner reports require a single segment")
    if len(set(segments)) != len(segments):
        raise ValueError("duplicate report segment")
    tables = build_panel_tables(panel)
    if len(tables.dates) < 2:
        raise ValueError("panel has too few sessions")
    benchmark = _benchmark_regime(tables)
    panel_end = tables.dates[-1]
    report_segments: dict[str, Any] = {}
    for segment in segments:
        horizon_results: dict[str, dict[str, Any]] = {}
        for horizon in HORIZONS:
            forward = forward_returns(tables.open_price_units, horizon)
            result, daily = _daily_summary(
                segment, horizon, tables, forward, benchmark
            )
            result["uncertainty"] = _monthly_bootstrap(daily)
            block_intervals = result["uncertainty"].get("block_lengths", {})
            primary_interval = block_intervals.get("3")
            if segment == "evaluation" and horizon.sessions == 1:
                result["interpretation"] = _conclusion(primary_interval)
                result["sensitivity_to_block_length"] = any(
                    _conclusion(block_intervals.get(block))
                    != result["interpretation"]
                    for block in ("1", "6")
                    if block_intervals.get(block, {}).get("status") == "available"
                )
            elif segment == "exploration":
                result["interpretation"] = "exploratory_only"
            else:
                result["interpretation"] = "secondary_horizon"
            horizon_results[horizon.label] = result
        report_segments[segment] = {
            "window": {
                "first_signal_date": EXPLORATION_START if segment == "exploration" else EVALUATION_START,
                "last_input_session": EXPLORATION_END if segment == "exploration" else panel_end.date().isoformat(),
            },
            "horizons": horizon_results,
            "paired_shared_days": _paired_shared_days(horizon_results),
            "regimes": _regime_summary(horizon_results),
        }
        for horizon_result in horizon_results.values():
            horizon_result.pop("daily")

    config_payload = REPORT_CONFIG
    implementation_hash = _sha256_bytes(Path(__file__).read_bytes())
    return {
        "schema": REPORT_SCHEMA,
        "metadata": {
            "source": tables.source,
            "scope": "OWNER_ONLY" if tables.source == "OWNER_ONLY" else "SYNTHETIC",
            "return_type": "PRICE_RETURN_ONLY",
            "vendor_snapshot": tables.source == "OWNER_ONLY",
            "strict_pit": False,
            "cash_distributions_included": False,
            "historical_selection_bias": (
                "The current ETF11 universe is applied retrospectively; this is survivorship/selection bias."
            ),
            "point_in_time_limit": (
                "A snapshot does not prove that each value was known at the historical signal time."
            ),
            "interpretation_limit": (
                "Rank association is not a profitability result or a product adoption decision."
            ),
            "hypothesis": HYPOTHESIS,
            "config_sha256": _sha256_json(config_payload),
            "hypothesis_sha256": _sha256_bytes(HYPOTHESIS.encode("utf-8")),
            "implementation_sha256": implementation_hash,
            "environment_sha256": _sha256_bytes(Path(__file__).with_name("uv.lock").read_bytes()),
            "input_identity": {
                "calendar_sha256": tables.calendar_sha256,
                "pins_sha256": tables.pins_sha256,
                "instrument_count": len(tables.instruments),
                "segments": {
                    segment: tables.input_identity_by_segment[segment]
                    for segment in segments
                },
            },
            "config": config_payload,
        },
        "segments": report_segments,
    }


def render_summary(result: dict[str, Any]) -> str:
    metadata = result["metadata"]
    segments = result["segments"]
    bootstrap = metadata["config"]["bootstrap"]
    primary = metadata["config"]["primary_horizon"]
    lines = [f"ETF11 팩터 요약 · {metadata['source']}"]
    if metadata["source"] == "SYNTHETIC":
        lines.append("합성 가격으로 계산한 예시입니다. 실제 ETF의 예측력을 판단할 수 없습니다.")
    else:
        lines.extend([
            "PRICE_RETURN_ONLY · vendor_snapshot=true · strict_pit=false",
            "현금배당 제외 · 현재 종목을 과거에 적용한 선택 편향 · 당시 정보의 가용성 미확인",
        ])
    lines.extend([
        "최근 1개월을 뺀 12개월 모멘텀과 다음 거래일 시가부터의 수익률 순위를 비교합니다.",
        f"ETF {metadata['input_identity']['instrument_count']}개 · 일별 Rank IC 평균 · 3개월 블록 재표집 {bootstrap['replicates']:,}회",
    ])
    names = {"exploration": "탐색", "evaluation": "평가"}
    for key, segment in segments.items():
        window = segment["window"]
        lines.append(f"{names[key]} {window['first_signal_date']} ~ {window['last_input_session']}")
    lines.extend([
        "",
        "구간 | 보유기간 | 유효일 | 평균 Rank IC |     95% 신뢰구간    | 상위−하위 | 경계 제외 | 후속일 부족",
    ])
    reasons = {
        "factor_constant": "모멘텀 동일", "forward_return_constant": "수익률 동일",
        "fewer_than_two_pairs": "유효쌍 부족", "rank_correlation_undefined": "상관 미정의",
    }
    notes = []
    for key, segment in segments.items():
        for horizon in segment["horizons"].values():
            days = horizon["horizon_sessions"]
            role = "주" if days == primary else "보조"
            rank = horizon["rank_ic"]
            interval = horizon["uncertainty"]["block_lengths"]["3"]
            spread = horizon["quantiles"]["high_minus_low"]["mean"]
            mean_text = "산출 불가" if rank["mean"] is None else f"{rank['mean']:+.4f}"
            spread_text = "산출 불가" if spread is None else f"{spread:+.4%}"
            ci = "산출 불가"
            if interval["status"] == "available":
                ci = f"[{interval['lower_95']:+.4f}, {interval['upper_95']:+.4f}]"
            counts = horizon["counts"]
            status = counts["pair_status"]
            boundary = status.get("daily_status:cross_segment_boundary", 0)
            tail = status.get("daily_status:insufficient_future_sessions", 0)
            label = f"{days:>2}일 {role}" + ("  " if role == "주" else "")
            lines.append(
                f"{names[key]} | {label} | {rank['valid_days']:>6,} | {mean_text:>12} | {ci} | "
                f"{spread_text:>9} | {boundary:>7}일 | {tail:>9}일"
            )
            for reason, n in counts.get("rank_ic_undefined_reasons", {}).items():
                if reason == "fewer_than_two_pairs":
                    n -= boundary + tail
                if n > 0:
                    notes.append(f"{names[key]} {days}일 · {reasons.get(reason, reason)} {n}일")
            if counts.get("valid_quantile_days", rank["valid_days"]) != rank["valid_days"]:
                notes.append(f"{names[key]} {days}일 · 3분위 유효일 {counts['valid_quantile_days']:,}일")

    lines.extend(["", "상위−하위는 모멘텀으로 나눈 세 그룹 중 상위와 하위의 평균 수익률 차이입니다.", *notes])
    if "evaluation" in segments:
        main = segments["evaluation"]["horizons"][f"{primary}D"]
        result_text = {
            "positive_relation_supported": "신뢰구간이 0보다 높아 양의 관계를 지지합니다.",
            "negative_relation_supported": "신뢰구간이 0보다 낮아 반대 방향을 지지합니다.",
            "uncertain_zero_in_interval": "신뢰구간에 0이 포함돼 관계의 방향이 불확실합니다.",
            "insufficient_sample": "유효 표본이 없어 산출 불가",
        }[_conclusion(main["uncertainty"]["block_lengths"]["3"])]
        lines.append(f"주평가 {primary}일 · {result_text}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = panel_input.report_args(None if argv is None else list(argv))
        panel_data = panel_input.load_panel(None if args.synthetic else args.artifact_root)
        segments = ("exploration", "evaluation") if args.synthetic else (args.segment,)
        result = build_report(panel_data, segments)
        panel_input.write_report(args, result, render_summary=render_summary)
    except panel_input.PanelError as error:
        print(panel_input.report_error(error), file=sys.stderr)
        return 2
    except Exception:
        print("factor report failed", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

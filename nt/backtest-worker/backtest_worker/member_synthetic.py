"""Deterministic, provider-free inputs for the invited member preview.

The data version is a synthetic contract, not a claim about exchange prices.
The existing InverseVolatility target generator remains the strategy source
for both the published target and the NautilusTrader adapter used in runs.
"""
from __future__ import annotations

import hashlib
import math
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import Mapping
from zoneinfo import ZoneInfo

_NT_ROOT = Path(__file__).resolve().parents[2]
if str(_NT_ROOT) not in sys.path:
    sys.path.insert(0, str(_NT_ROOT))

from strategies.inverse_volatility.package import (  # noqa: E402
    DEFAULT_PARAMETERS,
    MINIMUM_LOOKBACK_SESSIONS,
    STRATEGY_ID,
    VERSION as STRATEGY_PACKAGE_VERSION,
)

DATASET_VERSION = "invited-synthetic-etf-v1"
STRATEGY_VERSION = f"{STRATEGY_ID}@{STRATEGY_PACKAGE_VERSION}"
BENCHMARK = "equal_weight_buy_and_hold_synthetic_universe_v1"
ENGINE_VERSION = "1.231.0"
CURATED_VERSION = 1
SYNTHETIC_SEED = 42
PRICE_SCALE = 10_000
TRADING_DAYS_PER_YEAR = 252
DEFAULT_PERIOD_SESSIONS = 252
MAX_PERIOD_SESSIONS = 756
WARMUP_SESSIONS = MINIMUM_LOOKBACK_SESSIONS
MAX_SYNTHETIC_SESSIONS = WARMUP_SESSIONS + MAX_PERIOD_SESSIONS
SYMBOLS = tuple(f"SIM{index:03}.KRX" for index in range(1, 12))
MISSING_SYMBOL = SYMBOLS[-1]
MISSING_BAR_DATE = date(2025, 8, 15)
SYNTHETIC_CLOSED_MONTH_DAYS = frozenset({(1, 1), (5, 1), (12, 25)})
SYNTHETIC_TIMEZONE = ZoneInfo("Asia/Seoul")
STRATEGY_PARAMETERS = MappingProxyType(dict(DEFAULT_PARAMETERS))
COST_ASSUMPTION = MappingProxyType(
    {
        "profile_id": "KRX_ETF_DEFAULT",
        "version": "1",
        "commission_rate": 0.00015,
        "min_commission_krw": 1000,
        "sell_tax_rate": 0.0,
        "slippage_bps": 10,
    }
)
COST_PROFILE = MappingProxyType(
    {
        "commission_rate": "0.00015",
        "min_commission": "1000.0000",
        "sell_tax_rate": "0",
    }
)


class SyntheticInputError(ValueError):
    """The requested synthetic point-in-time window is outside its contract."""

    code = "INPUT_INVALID"


@dataclass(frozen=True)
class SyntheticBar:
    instrument_id: str
    trading_date: date
    open_raw: int
    high_raw: int
    low_raw: int
    close_raw: int
    volume: int


@dataclass(frozen=True)
class SyntheticDataset:
    reference_date: date
    as_of: date
    sessions: tuple[date, ...]
    symbols: tuple[str, ...]
    bars_by_symbol: Mapping[str, tuple[SyntheticBar, ...]]

    @property
    def earliest_start(self) -> date:
        return self.sessions[WARMUP_SESSIONS]

    @property
    def default_start(self) -> date:
        return self.sessions[-DEFAULT_PERIOD_SESSIONS]

    def bars(self) -> tuple[SyntheticBar, ...]:
        return tuple(
            bar
            for symbol in self.symbols
            for bar in self.bars_by_symbol[symbol]
        )

    def factors_at(self, as_of: date) -> dict[str, dict[str, float]]:
        """Return trailing vol_60 values only for symbols observed on `as_of`."""
        if as_of not in self.sessions or as_of > self.as_of:
            raise SyntheticInputError("factor date is outside the pinned dataset")
        factors: dict[str, dict[str, float]] = {}
        window = int(STRATEGY_PARAMETERS["vol_window"])
        for symbol in self.symbols:
            bars = self.bars_by_symbol[symbol]
            if not bars or bars[-1].trading_date < as_of:
                # A missing current observation is missing evidence; do not
                # carry a stale factor forward into a new recommendation.
                continue
            prior = [bar for bar in bars if bar.trading_date <= as_of]
            if prior[-1].trading_date != as_of or len(prior) < window + 1:
                continue
            closes = [bar.close_raw / PRICE_SCALE for bar in prior[-(window + 1) :]]
            log_returns = [math.log(right / left) for left, right in zip(closes, closes[1:])]
            mean = sum(log_returns) / len(log_returns)
            sample_variance = sum((value - mean) ** 2 for value in log_returns) / (
                len(log_returns) - 1
            )
            volatility = math.sqrt(sample_variance * TRADING_DAYS_PER_YEAR)
            if volatility > 0.0 and math.isfinite(volatility):
                factors[symbol] = {f"vol_{window}": volatility}
        return factors

    def target_portfolio(self) -> dict:
        """Call the shipped pure strategy target generator for the EOD snapshot."""
        from strategies.inverse_volatility.target import generate_target

        portfolio = generate_target(
            dict(STRATEGY_PARAMETERS),
            factors=self.factors_at(self.as_of),
            as_of=self.as_of.isoformat(),
            universe=list(self.symbols),
        )
        if not portfolio["targets"]:
            raise SyntheticInputError("the strategy produced no eligible targets")
        return portfolio

    def member_targets(self) -> list[dict[str, str | float]]:
        portfolio = self.target_portfolio()
        vol_window = int(STRATEGY_PARAMETERS["vol_window"])
        max_weight_pct = float(STRATEGY_PARAMETERS["max_weight"]) * 100.0
        return [
            {
                "symbol": target["instrument_id"].split(".", 1)[0],
                "reason": _member_reason(target["reasons"], vol_window, max_weight_pct),
                "weight_pct": round(float(target["target_weight"]) * 100.0, 4),
            }
            for target in portfolio["targets"]
        ]

    def validate_window(self, start_date: date, end_date: date) -> tuple[date, date]:
        if start_date > end_date or start_date < self.earliest_start or end_date > self.as_of:
            raise SyntheticInputError("requested period is outside the publication history")
        window = tuple(day for day in self.sessions if start_date <= day <= end_date)
        if len(window) < 2:
            raise SyntheticInputError("requested period contains fewer than two synthetic sessions")
        if len(window) > MAX_PERIOD_SESSIONS:
            raise SyntheticInputError("requested period exceeds the bounded history")
        return window[0], window[-1]

    def factor_series_for_window(
        self, start_date: date, end_date: date
    ) -> dict[str, dict[str, dict[str, float]]]:
        """Build trailing inputs for a fresh run plus existing month-end rebalances."""
        effective_start, effective_end = self.validate_window(start_date, end_date)
        schedule = {effective_start}
        for index in range(WARMUP_SESSIONS, len(self.sessions) - 1):
            current = self.sessions[index]
            following = self.sessions[index + 1]
            if (current.year, current.month) != (following.year, following.month):
                if effective_start < current < effective_end:
                    schedule.add(current)
        return {
            day.isoformat(): self.factors_at(day)
            for day in sorted(schedule)
        }


def is_synthetic_session(day: date) -> bool:
    """A deliberately small invented calendar, independent of exchange data."""
    return day.weekday() < 5 and (day.month, day.day) not in SYNTHETIC_CLOSED_MONTH_DAYS


def synthetic_sessions(reference_date: date, count: int = MAX_SYNTHETIC_SESSIONS) -> tuple[date, ...]:
    if count <= WARMUP_SESSIONS or count > MAX_SYNTHETIC_SESSIONS:
        raise SyntheticInputError("synthetic history request exceeds its bound")
    descending: list[date] = []
    cursor = reference_date
    earliest = date(2010, 1, 1)
    while len(descending) < count and cursor >= earliest:
        if is_synthetic_session(cursor):
            descending.append(cursor)
        cursor -= timedelta(days=1)
    if len(descending) != count:
        raise SyntheticInputError("reference date has insufficient bounded synthetic history")
    return tuple(reversed(descending))


def latest_synthetic_session(reference_date: date) -> date:
    return synthetic_sessions(reference_date, 1 + WARMUP_SESSIONS)[-1]


def next_synthetic_session_after(day: date) -> date:
    """Return the next invented session without consulting any provider calendar."""
    cursor = day + timedelta(days=1)
    latest = date.max - timedelta(days=1)
    while cursor <= latest:
        if is_synthetic_session(cursor):
            return cursor
        cursor += timedelta(days=1)
    raise SyntheticInputError("synthetic calendar has no bounded successor")


def session_open_at(day: date) -> datetime:
    if not is_synthetic_session(day):
        raise SyntheticInputError("schedule date is not a synthetic session")
    return datetime.combine(day, time(9, 0), tzinfo=SYNTHETIC_TIMEZONE)


def publication_due_at(day: date) -> datetime:
    if not is_synthetic_session(day):
        raise SyntheticInputError("schedule date is not a synthetic session")
    return datetime.combine(day, time(15, 30), tzinfo=SYNTHETIC_TIMEZONE)


def latest_due_synthetic_session(now: datetime) -> date | None:
    """Latest session whose synthetic EOD close is due at `now` in KST."""
    local_now = now.astimezone(SYNTHETIC_TIMEZONE)
    if is_synthetic_session(local_now.date()) and local_now < publication_due_at(local_now.date()):
        reference = local_now.date() - timedelta(days=1)
    else:
        reference = local_now.date()
    try:
        return latest_synthetic_session(reference)
    except SyntheticInputError:
        return None


def _close_raw(symbol_index: int, day: date) -> int:
    base = 50_000_000 + symbol_index * 5_000_000
    annual_drift_bps = 120 + symbol_index * 37
    years = day.year - 2020
    period = 19 + symbol_index * 4
    phase = (day.toordinal() * (2 * symbol_index + 1) + symbol_index * 17) % period
    amplitude_bps = 45 + symbol_index * 4
    wave_bps = ((2 * phase - period) * amplitude_bps) // period
    growth_bps = 10_000 + annual_drift_bps * years + wave_bps
    return max(1, base * growth_bps // 10_000)


def _is_missing(symbol_index: int, day: date) -> bool:
    return symbol_index == len(SYMBOLS) - 1 and day == MISSING_BAR_DATE


def _previous_symbol_close_day(symbol_index: int, day: date) -> date:
    cursor = day - timedelta(days=1)
    while cursor >= date(2010, 1, 1):
        if is_synthetic_session(cursor) and not _is_missing(symbol_index, cursor):
            return cursor
        cursor -= timedelta(days=1)
    raise SyntheticInputError("no prior synthetic close exists")


def _make_bar(symbol_index: int, day: date) -> SyntheticBar:
    previous_day = _previous_symbol_close_day(symbol_index, day)
    previous_close = _close_raw(symbol_index, previous_day)
    overnight_bps = ((day.toordinal() * 7 + symbol_index * 13) % 7) - 3
    open_raw = previous_close * (10_000 + overnight_bps) // 10_000
    close_raw = _close_raw(symbol_index, day)
    spread_bps = 4 + symbol_index % 5
    high_raw = max(open_raw, close_raw) * (10_000 + spread_bps) // 10_000
    low_raw = min(open_raw, close_raw) * (10_000 - spread_bps) // 10_000
    volume = 10_000 + (day.toordinal() * 37 + symbol_index * 997) % 50_000
    symbol = SYMBOLS[symbol_index]
    return SyntheticBar(
        instrument_id=symbol,
        trading_date=day,
        open_raw=open_raw,
        high_raw=high_raw,
        low_raw=low_raw,
        close_raw=close_raw,
        volume=volume,
    )


def build_dataset(reference_date: date) -> SyntheticDataset:
    sessions = synthetic_sessions(reference_date)
    as_of = sessions[-1]
    grouped: dict[str, tuple[SyntheticBar, ...]] = {}
    for symbol_index, symbol in enumerate(SYMBOLS):
        grouped[symbol] = tuple(
            _make_bar(symbol_index, day)
            for day in sessions
            if not _is_missing(symbol_index, day)
        )
    return SyntheticDataset(
        reference_date=reference_date,
        as_of=as_of,
        sessions=sessions,
        symbols=SYMBOLS,
        bars_by_symbol=MappingProxyType(grouped),
    )


def recommendation_targets(dataset: SyntheticDataset) -> list[dict[str, str | float]]:
    return dataset.member_targets()


def _member_reason(reasons: list[dict], vol_window: int, max_weight_pct: float) -> str:
    weighted = next(
        (reason for reason in reasons if reason.get("code") == "INVERSE_VOL_WEIGHTED"),
        None,
    )
    if weighted is None:
        raise SyntheticInputError("strategy target is missing its inverse-volatility evidence")
    try:
        volatility_pct = float(weighted["params"]["vol"]) * 100.0
    except (KeyError, TypeError, ValueError) as exc:
        raise SyntheticInputError("strategy target has invalid volatility evidence") from exc
    capped = any(reason.get("code") == "WEIGHT_CAPPED_AT_MAX" for reason in reasons)
    reason = (
        f"최근 {vol_window}거래일의 연환산 변동성은 {volatility_pct:.2f}%입니다. "
        "변동성이 낮을수록 목표 비중이 높습니다."
    )
    if capped:
        reason += f" 최대 비중 {max_weight_pct:.2f}%를 적용했습니다."
    return reason


def dataset_fingerprint(dataset: SyntheticDataset) -> str:
    digest = hashlib.sha256()
    for bar in dataset.bars():
        digest.update(
            (
                f"{bar.instrument_id}|{bar.trading_date}|{bar.open_raw}|{bar.high_raw}|"
                f"{bar.low_raw}|{bar.close_raw}|{bar.volume}\n"
            ).encode("ascii")
        )
    return digest.hexdigest()


def _decimal4(value: int) -> Decimal:
    return Decimal(value).scaleb(-4)


def _session_timestamp(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=timezone.utc).replace(tzinfo=None)


def materialize_curated_dataset(dataset: SyntheticDataset, data_root: Path) -> Path:
    """Write the existing curated parquet layout consumed by the NT worker."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    bars_schema = pa.schema(
        [
            pa.field("instrument_id", pa.string(), nullable=False),
            pa.field("trading_date", pa.date32(), nullable=False),
            pa.field("market_open_ts", pa.timestamp("us"), nullable=False),
            pa.field("market_close_ts", pa.timestamp("us"), nullable=False),
            pa.field("open", pa.decimal128(18, 4), nullable=False),
            pa.field("high", pa.decimal128(18, 4), nullable=False),
            pa.field("low", pa.decimal128(18, 4), nullable=False),
            pa.field("close", pa.decimal128(18, 4), nullable=False),
            pa.field("volume", pa.int64(), nullable=False),
            pa.field("trading_value", pa.int64(), nullable=True),
            pa.field("currency", pa.string(), nullable=False),
            pa.field("source", pa.string(), nullable=False),
            pa.field("ingested_at", pa.timestamp("us"), nullable=False),
            pa.field("batch_id", pa.string(), nullable=False),
            pa.field("raw_hash", pa.string(), nullable=False),
        ]
    )
    adjusted_schema = pa.schema(
        [pa.field("adjustment_factor", pa.decimal128(18, 8), nullable=False)]
    )
    for symbol in dataset.symbols:
        by_year: dict[int, list[SyntheticBar]] = {}
        for bar in dataset.bars_by_symbol[symbol]:
            by_year.setdefault(bar.trading_date.year, []).append(bar)
        for year, bars in by_year.items():
            rows = []
            for bar in bars:
                opened = _session_timestamp(bar.trading_date, 0)
                closed = _session_timestamp(bar.trading_date, 6, 30)
                raw_identity = (
                    f"{DATASET_VERSION}|{symbol}|{bar.trading_date}|{bar.open_raw}|"
                    f"{bar.high_raw}|{bar.low_raw}|{bar.close_raw}|{bar.volume}"
                )
                rows.append(
                    {
                        "instrument_id": symbol,
                        "trading_date": bar.trading_date,
                        "market_open_ts": opened,
                        "market_close_ts": closed,
                        "open": _decimal4(bar.open_raw),
                        "high": _decimal4(bar.high_raw),
                        "low": _decimal4(bar.low_raw),
                        "close": _decimal4(bar.close_raw),
                        "volume": bar.volume,
                        "trading_value": bar.close_raw * bar.volume // PRICE_SCALE,
                        "currency": "KRW",
                        "source": "synthetic",
                        "ingested_at": closed,
                        "batch_id": f"{DATASET_VERSION}:{symbol}:{bar.trading_date.isoformat()}",
                        "raw_hash": hashlib.sha256(raw_identity.encode("ascii")).hexdigest(),
                    }
                )
            partition = (
                Path(data_root)
                / "curated"
                / "bars"
                / "market=kr"
                / f"symbol={symbol}"
                / f"year={year}"
                / f"version={CURATED_VERSION}"
            )
            partition.mkdir(parents=True, exist_ok=True)
            pq.write_table(pa.Table.from_pylist(rows, schema=bars_schema), partition / "bars.parquet")
            pq.write_table(
                pa.Table.from_pylist(
                    [{"adjustment_factor": Decimal("1.00000000")} for _ in bars],
                    schema=adjusted_schema,
                ),
                partition / "adjusted_bars.parquet",
            )
    return Path(data_root)

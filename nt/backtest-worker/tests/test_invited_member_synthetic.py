from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

WORKER_ROOT = Path(__file__).resolve().parent.parent
NT_ROOT = WORKER_ROOT.parent
for path in (NT_ROOT, WORKER_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from backtest_worker.member_synthetic import (
    DATASET_VERSION,
    MAX_PERIOD_SESSIONS,
    MAX_SYNTHETIC_SESSIONS,
    MISSING_BAR_DATE,
    MISSING_SYMBOL,
    STRATEGY_VERSION,
    SYMBOLS,
    WARMUP_SESSIONS,
    build_dataset,
    dataset_fingerprint,
    is_synthetic_session,
    latest_synthetic_session,
    latest_due_synthetic_session,
    next_synthetic_session_after,
    publication_due_at,
    session_open_at,
)


def test_versions_universe_and_prices_are_fixed_synthetic_inputs():
    dataset = build_dataset(date(2026, 12, 2))
    repeated = build_dataset(date(2026, 12, 2))

    assert DATASET_VERSION == "invited-synthetic-etf-v1"
    assert STRATEGY_VERSION == "inverse_volatility@1.0.0"
    assert len(SYMBOLS) == 11
    assert all(symbol.startswith("SIM") and symbol.endswith(".KRX") for symbol in SYMBOLS)
    assert dataset_fingerprint(dataset) == dataset_fingerprint(repeated)
    assert len({dataset.bars_by_symbol[symbol][-1].close_raw for symbol in SYMBOLS}) == 11
    assert dataset.as_of == date(2026, 12, 2)


def test_synthetic_calendar_skips_weekends_and_its_fixed_closures():
    assert not is_synthetic_session(date(2026, 12, 6))
    assert not is_synthetic_session(date(2026, 12, 25))
    assert latest_synthetic_session(date(2026, 12, 6)) == date(2026, 12, 4)
    assert latest_synthetic_session(date(2026, 12, 25)) == date(2026, 12, 24)
    assert next_synthetic_session_after(date(2026, 12, 4)) == date(2026, 12, 7)
    assert next_synthetic_session_after(date(2026, 12, 24)) == date(2026, 12, 28)


def test_eod_schedule_does_not_publish_before_close_and_uses_kst_bounds():
    tz = ZoneInfo("Asia/Seoul")
    before_close = datetime(2026, 12, 2, 15, 29, tzinfo=tz)
    after_close = datetime(2026, 12, 2, 15, 30, tzinfo=tz)

    assert latest_due_synthetic_session(before_close) == date(2026, 12, 1)
    assert latest_due_synthetic_session(after_close) == date(2026, 12, 2)
    assert session_open_at(date(2026, 12, 7)) == datetime(2026, 12, 7, 9, 0, tzinfo=tz)
    assert publication_due_at(date(2026, 12, 7)) == datetime(2026, 12, 7, 15, 30, tzinfo=tz)


def test_warmup_default_period_and_maximum_history_are_bounded():
    dataset = build_dataset(date(2026, 12, 2))

    assert len(dataset.sessions) == MAX_SYNTHETIC_SESSIONS
    assert MAX_SYNTHETIC_SESSIONS == WARMUP_SESSIONS + MAX_PERIOD_SESSIONS
    assert dataset.earliest_start == dataset.sessions[WARMUP_SESSIONS]
    assert dataset.default_start == dataset.sessions[-252]
    first_valid = dataset.factors_at(dataset.sessions[WARMUP_SESSIONS])
    assert set(first_valid) == set(SYMBOLS)
    assert dataset.factors_at(dataset.sessions[WARMUP_SESSIONS - 1]) == {}

    actual_start, actual_end = dataset.validate_window(dataset.earliest_start, dataset.as_of)
    assert (actual_start, actual_end) == (dataset.earliest_start, dataset.as_of)


def test_missing_bar_is_excluded_by_the_existing_target_generator():
    dataset = build_dataset(MISSING_BAR_DATE)
    missing_rows = [
        bar for bar in dataset.bars_by_symbol[MISSING_SYMBOL]
        if bar.trading_date == MISSING_BAR_DATE
    ]

    assert missing_rows == []
    assert MISSING_SYMBOL not in dataset.factors_at(MISSING_BAR_DATE)
    portfolio = dataset.target_portfolio()
    assert len(portfolio["targets"]) == len(SYMBOLS) - 1
    excluded = next(item for item in portfolio["exclusions"] if item["instrument_id"] == MISSING_SYMBOL)
    assert excluded["reasons"][0]["code"] == "EXCLUDED_MANDATORY_FACTOR_NULL"
    assert all(target["target_weight"] > 0 for target in portfolio["targets"])


def test_trailing_factors_for_a_date_do_not_change_when_future_bars_are_added():
    point_in_time = date(2025, 8, 18)
    earlier = build_dataset(point_in_time)
    later = build_dataset(date(2026, 12, 2))

    assert later.factors_at(point_in_time) == earlier.factors_at(point_in_time)
    for bar in earlier.bars():
        assert bar.trading_date <= point_in_time
    for bar in later.bars():
        if bar.trading_date == point_in_time:
            assert bar in earlier.bars_by_symbol[bar.instrument_id]


def test_existing_inverse_volatility_target_matches_hand_calculated_weights():
    from strategies.inverse_volatility.target import generate_target

    factors = {
        "SIM001.KRX": {"vol_60": 0.1},
        "SIM002.KRX": {"vol_60": 0.2},
        "SIM003.KRX": {"vol_60": 0.4},
    }
    portfolio = generate_target(
        {"vol_window": 60, "max_weight": 0.3},
        factors=factors,
        as_of="2026-12-02",
        universe=list(factors),
    )
    weights = {row["instrument_id"]: row["target_weight"] for row in portfolio["targets"]}

    # Inverse scores are 10, 5 and 2.5 (sum 17.5). The first raw weight is
    # capped at 0.3; the other two round to four decimal places.
    assert weights == {
        "SIM001.KRX": 0.3,
        "SIM002.KRX": 0.2857,
        "SIM003.KRX": 0.1429,
    }
    assert portfolio["cash_weight"] == 0.2714
    assert sum(weights.values()) + portfolio["cash_weight"] == 1.0


def test_member_target_projection_uses_percentage_points_and_plain_korean_reason():
    targets = build_dataset(date(2026, 12, 2)).member_targets()

    assert len(targets) == len(SYMBOLS)
    assert all(0.0 < row["weight_pct"] <= 30.0 for row in targets)
    assert all("연환산 변동성은 " in row["reason"] for row in targets)
    assert all("변동성이 낮을수록" in row["reason"] for row in targets)
    assert all("0.0" not in row["reason"] for row in targets)

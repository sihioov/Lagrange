"""End-to-end synthetic proof of monthly positive-weight target rebalances."""
from __future__ import annotations

import sys
import threading
from datetime import date
from pathlib import Path

WORKER_ROOT = Path(__file__).resolve().parent.parent
NT_ROOT = WORKER_ROOT.parent
for path in (NT_ROOT, WORKER_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from backtest_worker.invited_member import InvitedMemberWorker  # noqa: E402
from backtest_worker.member_synthetic import (  # noqa: E402
    BENCHMARK,
    STRATEGY_PARAMETERS,
    SYMBOLS,
    build_dataset,
)
from strategies.inverse_volatility.target import generate_target  # noqa: E402


def test_native_engine_fills_follow_positive_to_positive_inverse_volatility_changes():
    dataset = build_dataset(date(2026, 12, 2))
    worker = object.__new__(InvitedMemberWorker)
    worker.code_commit = "1" * 40

    result = worker._evaluate(
        dataset,
        dataset.default_start,
        dataset.as_of,
        "invited-member-engine-golden",
        threading.Event(),
    )

    factor_series = dataset.factor_series_for_window(dataset.default_start, dataset.as_of)
    prior_weights = None
    expected_changes: set[tuple[str, str, str]] = set()
    for rebalance_date, factors in factor_series.items():
        portfolio = generate_target(
            dict(STRATEGY_PARAMETERS), factors, rebalance_date, list(SYMBOLS)
        )
        weights = {
            row["instrument_id"]: row["target_weight"]
            for row in portfolio["targets"]
        }
        if prior_weights is not None:
            for symbol in set(prior_weights) & set(weights):
                previous = prior_weights[symbol]
                current = weights[symbol]
                if previous > 0 and current > 0 and current != previous:
                    side = "BUY" if current > previous else "SELL"
                    expected_changes.add((rebalance_date, symbol, side))
        prior_weights = weights

    orders_by_id = {order["order_id"]: order for order in result.orders}
    realized_changes = set()
    for fill in result.fills:
        order = orders_by_id.get(fill["order_id"])
        if order is not None:
            realized_changes.add((order["signal_date"], fill["instrument"], fill["side"]))

    assert result.start_date == dataset.default_start.isoformat()
    assert result.end_date == dataset.as_of.isoformat()
    assert result.max_drawdown_pct <= 0.0
    assert BENCHMARK == "equal_weight_buy_and_hold_synthetic_universe_v1"
    assert any(side == "BUY" for _day, _symbol, side in expected_changes)
    assert any(side == "SELL" for _day, _symbol, side in expected_changes)
    assert expected_changes & realized_changes
    assert any(
        change in realized_changes
        for change in expected_changes
        if change[2] == "BUY"
    )
    assert any(
        change in realized_changes
        for change in expected_changes
        if change[2] == "SELL"
    )

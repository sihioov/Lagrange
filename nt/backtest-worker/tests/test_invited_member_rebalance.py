"""Golden target-delta checks for the invited inverse-volatility execution mode."""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

WORKER_ROOT = Path(__file__).resolve().parent.parent
NT_ROOT = WORKER_ROOT.parent
for path in (NT_ROOT, WORKER_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from nautilus_trader.model.enums import OrderSide  # noqa: E402
from strategies.inverse_volatility.adapter import (  # noqa: E402
    InverseVolatilityAdapter,
    InverseVolatilityConfig,
)
from strategies.inverse_volatility.target import generate_target  # noqa: E402

SYMBOLS = ["SIM001.KRX", "SIM002.KRX", "SIM003.KRX"]
OPEN_RAW = 1_000_000  # KRW 100.0000 at the adapter's scale of 10,000.


def _strategy(positions: list[int], cash: str):
    config = InverseVolatilityConfig(
        instrument_ids=SYMBOLS,
        initial_cash="100000",
        cost_profile={
            "commission_rate": "0.00015",
            "min_commission": "1000.0000",
            "sell_tax_rate": "0",
        },
        rebalance_to_target=True,
    )
    strategy = InverseVolatilityAdapter(config)
    strategy.cash = float(cash)
    strategy.positions.update(dict(zip(SYMBOLS, positions)))
    strategy.closes.update({symbol: [OPEN_RAW] for symbol in SYMBOLS})
    target = generate_target(
        {"vol_window": 60, "max_weight": 0.3},
        {
            SYMBOLS[0]: {"vol_60": 0.1},
            SYMBOLS[1]: {"vol_60": 0.2},
            SYMBOLS[2]: {"vol_60": 0.4},
        },
        "2026-12-01",
        SYMBOLS,
    )
    strategy.set_target_portfolio(target)
    return strategy, target


def _open_event():
    return SimpleNamespace(
        instrument_id=SYMBOLS[0],
        trading_date="2026-12-02",
        open_price=OPEN_RAW,
    )


def _fill(strategy, side: OrderSide, quantity: int, price: float):
    now_ns = int(datetime(2026, 12, 2, tzinfo=timezone.utc).timestamp() * 1_000_000_000)
    event = SimpleNamespace(
        instrument_id=SYMBOLS[0],
        last_qty=SimpleNamespace(as_double=lambda: float(quantity)),
        last_px=SimpleNamespace(as_double=lambda: price),
        ts_event=now_ns,
        order_side=side,
        position_id="SIM-POSITION",
        client_order_id=SimpleNamespace(value="SIM-ORDER"),
    )
    strategy.on_order_filled(event)


def test_positive_target_weight_increase_buys_only_the_target_delta_and_applies_costs():
    strategy, target = _strategy([200, 100, 100], "60000")
    assert target["targets"][0]["target_weight"] == 0.3

    strategy._on_session_open(_open_event())

    assert strategy.order_intents == [
        {
            "instrument": SYMBOLS[0],
            "side": "BUY",
            "quantity": 100,
            "reduce_only": False,
            "source": "NEXT_SESSION_OPEN_REBALANCE",
        }
    ]
    _fill(strategy, OrderSide.BUY, 100, 100.1)
    assert strategy.fills[-1]["side"] == "BUY"
    assert strategy.fills[-1]["quantity"] == 100
    assert strategy.positions[SYMBOLS[0]] == 300
    assert strategy.fills[-1]["commission_raw"] == 10_000_000
    assert strategy.cash == 48_990.0


def test_positive_target_weight_decrease_sells_the_excess_and_realizes_fill():
    strategy, target = _strategy([400, 100, 100], "40000")
    assert target["targets"][0]["target_weight"] == 0.3

    strategy._on_session_open(_open_event())

    assert strategy.order_intents == [
        {
            "instrument": SYMBOLS[0],
            "side": "SELL",
            "quantity": 100,
            "reduce_only": True,
            "source": "NEXT_SESSION_OPEN_REBALANCE",
        }
    ]
    _fill(strategy, OrderSide.SELL, 100, 99.9)
    assert strategy.fills[-1]["side"] == "SELL"
    assert strategy.fills[-1]["quantity"] == 100
    assert strategy.positions[SYMBOLS[0]] == 300
    assert strategy.fills[-1]["commission_raw"] == 10_000_000
    assert strategy.cash == 48_990.0

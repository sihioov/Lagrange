from dataclasses import replace
from datetime import date, timedelta

import pytest

from strategies.ma200_trend import MA200Trend, MA200TrendConfig
from strategy_helpers import make_close


def _send_closes(strategy, events, prices):
    for offset, price in enumerate(prices):
        day = date(2020, 1, 1) + timedelta(days=offset)
        bar = make_close(events, date=day.isoformat(), close_raw=price)
        strategy.on_data(replace(bar, open=price, high=price, low=price))


@pytest.mark.parametrize("period", [1, 3, 200])
def test_equal_close_never_generates_a_signal(events, period):
    strategy = MA200Trend(MA200TrendConfig(ma_period=period))
    _send_closes(strategy, events, [100_000_000_000_001] * (period + 1))
    assert strategy.recommendations == []


@pytest.mark.parametrize("period", [3, 200])
@pytest.mark.parametrize("step, action", [(1, "BUY"), (-1, "SELL")])
def test_first_signal_uses_only_the_latest_period(events, period, step, action):
    strategy = MA200Trend(MA200TrendConfig(ma_period=period))
    if action == "SELL":
        strategy.positions["069500.KRX"] = 100
    price = 93_500_000
    prices = [price + step * 3 * period] + [price] * (period - 1) + [price + step]
    _send_closes(strategy, events, prices)
    (signal,) = strategy.recommendations
    assert signal["signal_date"] == (date(2020, 1, 1) + timedelta(days=period)).isoformat()
    assert signal["action"] == action
    assert signal["ma200_raw"] == round(sum(prices[-period:]) / period)
    assert len(strategy.closes["069500.KRX"]) == period


def test_interleaved_instruments_warm_up_and_mark_positions_independently(events):
    a, b = "069500.KRX", "229200.KRX"
    strategy = MA200Trend(MA200TrendConfig(instrument_ids=[a, b], ma_period=3))
    strategy.positions[b] = 100
    strategy.on_data(make_close(events, iid=a, date="2020-01-29", close_raw=93_500_000))
    strategy.on_data(make_close(events, iid=b, date="2020-01-29", close_raw=93_600_000))
    strategy.on_data(make_close(events, iid=a, date="2020-01-30", close_raw=93_500_001))
    assert not strategy.recommendations
    strategy.on_data(make_close(events, iid=a, close_raw=93_500_002))
    (signal,) = strategy.recommendations
    assert (signal["instrument"], signal["action"], signal["ma200_raw"]) == (a, "BUY", 93_500_001)
    assert strategy.equity_points[-1]["positions_value_raw"] == 100 * 93_600_000

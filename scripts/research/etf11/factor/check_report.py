"""Offline behavioral checks for the AQ-04B report functions."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import date
from types import SimpleNamespace

import numpy as np
import pandas as pd

from factor import report


ASSETS = ("069500.KRX",) + tuple(f"{index:06}.KRX" for index in range(1, 11))


@dataclass(frozen=True)
class Row:
    session_date: str
    instrument_id: str
    raw_open: str | None
    raw_close: str
    raw_volume: int
    adjusted_close: str
    momentum_12_1: float | None
    return_12m: float | None
    vol_60: float | None


def _panel_rows(dates: list[pd.Timestamp]) -> tuple[Row, ...]:
    rows: list[Row] = []
    for day_index, timestamp in enumerate(dates):
        session_date = timestamp.date().isoformat()
        for asset_index, instrument in enumerate(ASSETS):
            base = 100.0 + asset_index * 10.0
            price = base * (1.0 + 0.0003 * day_index * (asset_index + 1))
            rows.append(
                Row(
                    session_date=session_date,
                    instrument_id=instrument,
                    raw_open=f"{price:.4f}",
                    raw_close=f"{price + 0.1:.4f}",
                    raw_volume=1000 + asset_index,
                    adjusted_close=f"{price:.4f}",
                    momentum_12_1=float(asset_index + 1),
                    return_12m=float(asset_index) / 100.0,
                    vol_60=float(asset_index + 1) / 1000.0,
                )
            )
    return tuple(rows)


def _synthetic_panel(rows: tuple[Row, ...]) -> SimpleNamespace:
    return SimpleNamespace(
        source="SYNTHETIC",
        rows=rows,
        pins={"synthetic_contract": "aq04a-v1"},
        calendar_sha256="sha256:" + "0" * 64,
    )


def _fixed_price_summary(
    entry_opens: tuple[str | None, ...], exit_opens: tuple[str, ...]
) -> tuple[
    report.PanelTables,
    report.ForwardReturns,
    dict[str, object],
    list[dict[str, object]],
]:
    dates = list(pd.to_datetime(["2024-02-08", "2024-02-13", "2024-02-14"]))
    prices = ("99000.0000",) * 11 + entry_opens + exit_opens
    rows = tuple(
        replace(row, raw_open=price)
        for row, price in zip(_panel_rows(dates), prices, strict=True)
    )
    tables = report.build_panel_tables(_synthetic_panel(rows))
    horizon = report.Horizon(1, "1D")
    forward = report.forward_returns(tables.open_price_units, horizon)
    summary, daily = report._daily_summary(
        "evaluation", horizon, tables, forward, report._benchmark_regime(tables)
    )
    return tables, forward, summary, daily


def _monotonic_rows(direction: float) -> list[dict[str, object]]:
    dates = pd.to_datetime(["2024-02-08", "2024-02-13", "2024-02-14"])
    monotonic = np.arange(1, 12, dtype=float)
    rank_rows: list[dict[str, object]] = []
    for timestamp in dates:
        for instrument, factor_value in zip(ASSETS, monotonic, strict=True):
            rank_rows.append(
                {
                    "date": timestamp,
                    "asset": instrument,
                    "factor": float(factor_value),
                    "forward_return": float(direction * factor_value / 100.0),
                }
            )
    return rank_rows


def _tie_rows(factors: np.ndarray) -> list[dict[str, object]]:
    timestamp = pd.Timestamp("2024-02-13")
    return [
        {
            "date": timestamp,
            "asset": instrument,
            "factor": float(factor_value),
            "forward_return": float(index / 100.0),
        }
        for index, (instrument, factor_value) in enumerate(
            zip(ASSETS, factors, strict=True), start=1
        )
    ]


def check_forward_returns() -> None:
    dates = pd.DatetimeIndex(
        pd.to_datetime(["2024-02-07", "2024-02-08", "2024-02-13", "2024-02-14"]),
        name="date",
    )
    values = np.empty((4, 11), dtype=float)
    values[0, :] = 900.0
    values[1, :] = 100.0
    values[2, :] = 110.0
    values[3, :] = 121.0
    prices = pd.DataFrame(values, index=dates, columns=ASSETS)
    one_day = report.forward_returns(prices, report.Horizon(1, "1D"))
    five_day = report.forward_returns(prices, report.Horizon(5, "5D"))
    assert one_day.entry_dates.loc[dates[0]] == dates[1]
    assert one_day.exit_dates.loc[dates[0]] == dates[2]
    assert abs(one_day.returns.loc[dates[0], ASSETS[0]] - 0.1) <= 1e-12
    assert pd.isna(one_day.returns.loc[dates[-2], ASSETS[0]])
    assert pd.isna(five_day.returns.loc[dates[0], ASSETS[0]])

    missing = prices.copy()
    missing.loc[dates[1], ASSETS[0]] = np.nan
    missing_return = report.forward_returns(missing, report.Horizon(1, "1D"))
    assert pd.isna(missing_return.returns.loc[dates[0], ASSETS[0]])
    assert abs(missing_return.returns.loc[dates[0], ASSETS[1]] - 0.1) <= 1e-12


def check_fixed_point_returns_are_constant() -> None:
    entry_opens = ("100000.0000",) * 5 + ("100000.0700",) * 6
    exit_opens = ("101000.0000",) * 5 + ("101000.0707",) * 6
    tables, forward, _, daily = _fixed_price_summary(entry_opens, exit_opens)
    assert (
        tables.open_price_units.loc[pd.Timestamp("2024-02-13"), ASSETS[0]]
        == 1_000_000_000
    )
    assert (
        tables.open_price_units.loc[pd.Timestamp("2024-02-13"), ASSETS[5]]
        == 1_000_000_700
    )
    first_signal = next(
        record for record in daily if record["signal_date"] == "2024-02-08"
    )
    observed = (
        first_signal["rank_ic"],
        first_signal["rank_ic_reason"],
        first_signal["ic"],
        first_signal["ic_reason"],
    )
    assert observed == (
        None,
        "forward_return_constant",
        None,
        "forward_return_constant",
    ), observed
    assert forward.returns.loc[pd.Timestamp("2024-02-08")].nunique() == 1


def check_partial_and_nearby_fixed_point_returns() -> None:
    entry_opens = (None,) + ("100000.0000",) * 10
    exit_opens = ("101000.0000",) * 10 + ("101000.0001",)
    tables, forward, summary, _ = _fixed_price_summary(entry_opens, exit_opens)
    assert pd.isna(
        tables.open_price_units.loc[pd.Timestamp("2024-02-13"), ASSETS[0]]
    )
    returns = forward.returns.loc[pd.Timestamp("2024-02-08")]
    assert pd.isna(returns[ASSETS[0]])
    assert returns[ASSETS[1]] == returns[ASSETS[9]]
    assert returns[ASSETS[1]] != returns[ASSETS[10]]
    assert returns.nunique() == 2
    assert summary["counts"]["pair_status"]["missing_entry_open_pairs"] == 1


def check_ties_and_alphalens() -> None:
    positive_rows = _monotonic_rows(1.0)
    negative_rows = _monotonic_rows(-1.0)
    assert len(positive_rows) == len(negative_rows) == 33
    assert report._quantile_possible(np.arange(1, 12, dtype=float))
    assert not report._quantile_possible([1] * 8 + [9, 10, 11])
    assert not report._quantile_possible([1] * 11)

    keys = [timestamp.date().isoformat() for timestamp in pd.to_datetime(
        ["2024-02-08", "2024-02-13", "2024-02-14"]
    )]
    positive = report._safe_alphalens_ic(positive_rows, "1D")
    negative = report._safe_alphalens_ic(negative_rows, "1D")
    assert all(abs(positive[day] - 1.0) <= 1e-12 for day in keys)
    assert all(abs(negative[day] + 1.0) <= 1e-12 for day in keys)

    for rows in (positive_rows, negative_rows):
        grouped = report._alphalens_quantiles(rows, "1D")
        for day in keys:
            counts = {key: value["count"] for key, value in grouped[day].items()}
            assert counts == {"1": 4, "2": 3, "3": 4}

    tied_low = np.asarray([1] * 8 + [9, 10, 11], dtype=float)
    all_tied = np.ones(11, dtype=float)
    tied_value = report._safe_alphalens_ic(_tie_rows(tied_low), "1D")[keys[1]]
    assert tied_value > 0.0
    assert np.isnan(report._safe_alphalens_ic(_tie_rows(all_tied), "1D")[keys[1]])
    tied = report._rank_correlation([1.0] * 11, list(np.arange(1, 12)))
    assert tied.reason == "factor_constant" and tied.value is None
    print(f"SYNTHETIC 33 rows per direction, daily Rank IC {positive[keys[0]]:+.0f}/{negative[keys[0]]:+.0f}, tertiles 4/3/4")
    print(f"All tied: unavailable ({tied.reason})")
    assert report._rank_correlation(np.arange(1, 12), [0.1] * 11).reason == "forward_return_constant"


def check_boundary_and_bootstrap() -> None:
    with np.testing.assert_raises_regex(ValueError, "single segment"):
        report.build_report(SimpleNamespace(source="OWNER_ONLY"), ("exploration", "evaluation"))
    evaluation_end = pd.Timestamp("2026-08-28")
    assert report._segment_for(pd.Timestamp("2021-12-30"), evaluation_end) == "exploration"
    assert report._segment_for(pd.Timestamp("2022-01-03"), evaluation_end) == "evaluation"
    assert report._segment_for(pd.Timestamp("2021-12-31"), evaluation_end) is None

    split_dates = list(
        pd.to_datetime(
            [
                "2021-12-28",
                "2021-12-29",
                "2021-12-30",
                "2022-01-03",
                "2022-01-04",
                "2022-01-05",
                "2022-01-06",
            ]
        )
    )
    tables = report.build_panel_tables(_synthetic_panel(_panel_rows(split_dates)))
    one_day = report.forward_returns(tables.open_price_units, report.Horizon(1, "1D"))
    benchmark = report._benchmark_regime(tables)
    exploration, _ = report._daily_summary(
        "exploration", report.Horizon(1, "1D"), tables, one_day, benchmark
    )
    evaluation, _ = report._daily_summary(
        "evaluation", report.Horizon(1, "1D"), tables, one_day, benchmark
    )
    assert exploration["counts"]["pair_status"]["boundary_excluded_pairs"] == 22
    assert exploration["counts"]["pair_status"]["valid_forward_pairs"] == 11
    assert evaluation["counts"]["pair_status"]["insufficient_future_pairs"] == 22
    assert evaluation["counts"]["pair_status"]["valid_forward_pairs"] == 22

    daily = [
        {
            "signal_date": f"2024-{month:02d}-15",
            "rank_ic": float(month) / 10.0,
        }
        for month in range(1, 7)
    ]
    first = report._monthly_bootstrap(daily, replicates=100, seed=42)
    second = report._monthly_bootstrap(daily, replicates=100, seed=42)
    assert first == second
    assert set(first["block_lengths"]) == {"1", "3", "6"}
    assert all(
        values["status"] == "available"
        for values in first["block_lengths"].values()
    )


def check_full_synthetic_report() -> None:
    dates = list(pd.bdate_range("2017-05-01", periods=180))
    panel = _synthetic_panel(_panel_rows(dates))
    result = report.build_report(panel, ("exploration",))
    assert result["metadata"]["source"] == "SYNTHETIC"
    assert result["metadata"]["return_type"] == "PRICE_RETURN_ONLY"
    assert set(result["segments"]) == {"exploration"}
    segment = result["segments"]["exploration"]
    assert segment["horizons"]["1D"]["rank_ic"]["mean"] == 1.0
    assert segment["horizons"]["1D"]["quantiles"]["groups"]["1"]["mean_group_count"] == 4.0
    assert segment["paired_shared_days"]["shared_days_all_horizons"] > 0
    assert segment["regimes"]["1D"]["benchmark_60d_positive"]["signal_days"] > 0
    assert all("daily" not in value for value in segment["horizons"].values())
    serialized = json.dumps(result, allow_nan=False)
    assert "raw_open" not in serialized
    assert "adjusted_close" not in serialized
    assert "raw_volume" not in serialized
    assert len(serialized.encode("utf-8")) < 100_000


def check_future_change_does_not_rewrite_signal() -> None:
    dates = list(pd.bdate_range("2017-05-01", periods=100))
    original_rows = list(_panel_rows(dates))
    cutoff = date(2017, 8, 1)
    target = next(row for row in original_rows if row.session_date == cutoff.isoformat())
    exit_date = dates[dates.index(pd.Timestamp(cutoff)) + 2].date().isoformat()
    changed_rows = [
        Row(
            session_date=row.session_date,
            instrument_id=row.instrument_id,
            raw_open=(
                f"{float(row.raw_open) * 2.0:.4f}"
                if row.session_date == exit_date and row.instrument_id == target.instrument_id
                else row.raw_open
            ),
            raw_close=row.raw_close,
            raw_volume=row.raw_volume,
            adjusted_close=(
                f"{float(row.adjusted_close) * 2.0:.4f}"
                if row.session_date == exit_date and row.instrument_id == target.instrument_id
                else row.adjusted_close
            ),
            momentum_12_1=row.momentum_12_1,
            return_12m=row.return_12m,
            vol_60=row.vol_60,
        )
        for row in original_rows
    ]
    original = report.build_panel_tables(_synthetic_panel(tuple(original_rows)))
    changed = report.build_panel_tables(_synthetic_panel(tuple(changed_rows)))
    timestamp = pd.Timestamp(cutoff)
    assert original.factors["momentum_12_1"].loc[timestamp].equals(
        changed.factors["momentum_12_1"].loc[timestamp]
    )
    assert (
        report._benchmark_regime(original).loc[timestamp]
        == report._benchmark_regime(changed).loc[timestamp]
    )
    original_return = report.forward_returns(original.open_price_units, report.Horizon(1, "1D"))
    changed_return = report.forward_returns(changed.open_price_units, report.Horizon(1, "1D"))
    assert original_return.returns.loc[timestamp, target.instrument_id] != changed_return.returns.loc[
        timestamp, target.instrument_id
    ]


def check_actual_synthetic_calendar_counts() -> None:
    import panel

    panel_data = panel.load_panel(None)
    result = report.build_report(panel_data, ("exploration", "evaluation"))
    calendar = sorted({row.session_date for row in panel_data.rows})
    instruments = {row.instrument_id for row in panel_data.rows}
    assert len(panel_data.rows) == len(calendar) * len(instruments)

    def segment_for(day: str) -> str | None:
        if report.EXPLORATION_START <= day <= report.EXPLORATION_END:
            return "exploration"
        if report.EVALUATION_START <= day <= calendar[-1]:
            return "evaluation"
        return None

    for horizon in report.HORIZONS:
        for segment in ("exploration", "evaluation"):
            expected = {
                "signal_pairs": 0,
                "calendar_eligible_pairs": 0,
                "boundary_excluded_pairs": 0,
                "insufficient_future_pairs": 0,
                "valid_forward_pairs": 0,
            }
            for position, signal_date in enumerate(calendar):
                if segment_for(signal_date) != segment:
                    continue
                expected["signal_pairs"] += len(instruments)
                exit_position = position + 1 + horizon.sessions
                if exit_position >= len(calendar):
                    expected["insufficient_future_pairs"] += len(instruments)
                    continue
                expected["calendar_eligible_pairs"] += len(instruments)
                if segment_for(calendar[exit_position]) != segment:
                    expected["boundary_excluded_pairs"] += len(instruments)
                else:
                    expected["valid_forward_pairs"] += len(instruments)

            counts = result["segments"][segment]["horizons"][horizon.label]["counts"]["pair_status"]
            for name, value in expected.items():
                assert counts.get(name, 0) == value, (
                    segment,
                    horizon.label,
                    name,
                    counts.get(name, 0),
                    value,
                )
            assert counts.get("missing_open_pairs", 0) == 0
            assert counts.get("momentum_return_pairs", 0) + counts.get(
                "missing_momentum_pairs", 0
            ) == expected["valid_forward_pairs"]


def check_render_summary() -> None:
    horizons = {}
    for sessions in (1, 5, 20):
        horizons[f"{sessions}D"] = {
            "horizon_sessions": sessions,
            "counts": {
                "rank_ic_undefined_reasons": {
                    "factor_constant": 1,
                    "fewer_than_two_pairs": 5,
                },
                "quantile_undefined_reasons": {
                    "three_tie_preserving_groups_not_defined": 1,
                },
                "pair_status": {
                    "daily_status:cross_segment_boundary": 3,
                    "daily_status:insufficient_future_sessions": 2,
                },
            },
            "rank_ic": {"mean": 0.125, "valid_days": 10},
            "quantiles": {"high_minus_low": {"mean": 0.0123}},
            "uncertainty": {
                "block_lengths": {
                    "3": {
                        "status": "available",
                        "lower_95": -0.02,
                        "upper_95": 0.03,
                    }
                }
            },
        }

    result = {
        "metadata": {
            "source": "SYNTHETIC",
            "input_identity": {"instrument_count": 11},
            "config": {"primary_horizon": 1, "bootstrap": {"replicates": 2000}},
        },
        "segments": {
            "evaluation": {
                "window": {
                    "first_signal_date": "2022-01-03",
                    "last_input_session": "2026-08-28",
                },
                "horizons": horizons,
            }
        },
    }
    summary = report.render_summary(result)
    assert "합성 가격" in summary and "SYNTHETIC" in summary
    assert "일별 Rank IC 평균" in summary
    assert "평가 2022-01-03 ~ 2026-08-28" in summary
    assert "1일 주" in summary and "5일 보조" in summary and "20일 보조" in summary
    assert "신뢰구간에 0이 포함" in summary
    assert "+0.1250" in summary and "+1.2300%" in summary
    assert "모멘텀 동일 1일" in summary
    assert "유효쌍 부족" not in summary
    assert "경계 제외" in summary and "후속일 부족" in summary

    owner_only = {
        "metadata": {
            "source": "OWNER_ONLY",
            "vendor_snapshot": True,
            "strict_pit": False,
            "cash_distributions_included": False,
            "input_identity": {"instrument_count": 11},
            "config": {"primary_horizon": 1, "bootstrap": {"replicates": 2000}},
        },
        "segments": {"exploration": result["segments"]["evaluation"]},
    }
    owner_summary = report.render_summary(owner_only)
    assert owner_summary.startswith("ETF11 팩터 요약 · OWNER_ONLY")
    assert "PRICE_RETURN_ONLY · vendor_snapshot=true · strict_pit=false" in owner_summary
    assert "선택 편향" in owner_summary and "배당 제외" in owner_summary
    assert "주평가" not in owner_summary

    unavailable = {
        "metadata": result["metadata"],
        "segments": {
            "evaluation": {
                "window": result["segments"]["evaluation"]["window"],
                "horizons": {
                    "1D": {
                        "horizon_sessions": 1,
                        "counts": {"pair_status": {}},
                        "rank_ic": {"mean": None, "valid_days": 0},
                        "quantiles": {"high_minus_low": {"mean": None}},
                        "uncertainty": {
                            "block_lengths": {
                                "3": {
                                    "status": "unavailable",
                                    "lower_95": None,
                                    "upper_95": None,
                                }
                            }
                        },
                    }
                }
            }
        },
    }
    unavailable_summary = report.render_summary(unavailable)
    unavailable_row = next(
        line for line in unavailable_summary.splitlines() if line.startswith("평가 |")
    )
    assert unavailable_row.count("산출 불가") == 3
    assert "유효 표본이 없어 산출 불가" in unavailable_summary


def main() -> None:
    check_forward_returns()
    check_fixed_point_returns_are_constant()
    check_partial_and_nearby_fixed_point_returns()
    check_ties_and_alphalens()
    check_boundary_and_bootstrap()
    check_full_synthetic_report()
    check_future_change_does_not_rewrite_signal()
    check_actual_synthetic_calendar_counts()
    check_render_summary()
    print("factor report checks passed")


if __name__ == "__main__":
    main()

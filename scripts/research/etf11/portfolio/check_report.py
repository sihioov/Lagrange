"""Focused synthetic behavior checks for AQ-05B optimization."""

from __future__ import annotations

import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, timedelta
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

import panel
from portfolio import optimize
from portfolio import report


SYMBOLS = tuple(sorted(panel.INSTRUMENTS))


def _returns(amplitudes: np.ndarray | None = None, means: np.ndarray | None = None) -> np.ndarray:
    count = optimize.OBSERVATION_COUNT
    if amplitudes is None:
        amplitudes = np.full(11, 0.02, dtype=np.float64)
    if means is None:
        means = np.full(11, 0.0005, dtype=np.float64)
    time = np.arange(count, dtype=np.float64)[:, None]
    frequency = np.arange(1, 12, dtype=np.float64)[None, :]
    return np.cos(np.pi * (time + 0.5) * frequency / count) * amplitudes + means


def _diagonal_returns(amplitudes: np.ndarray, means: np.ndarray | None = None) -> np.ndarray:
    count = optimize.OBSERVATION_COUNT
    if means is None:
        means = np.full(11, 0.0005, dtype=np.float64)
    rng = np.random.default_rng(42)
    raw = np.column_stack((np.ones(count), rng.standard_normal((count, 11))))
    orthogonal, _ = np.linalg.qr(raw)
    centered = orthogonal[:, 1:] * np.sqrt(count - 1) * amplitudes
    return centered + means


def _estimate(values: np.ndarray, columns: tuple[str, ...] = SYMBOLS) -> optimize.WindowEstimate:
    dates = tuple(
        (date(2010, 1, 1) + timedelta(days=index + 1)).isoformat()
        for index in range(optimize.OBSERVATION_COUNT)
    )
    frame = pd.DataFrame(values, index=dates, columns=columns)
    covariance = np.cov(values, rowvar=False, ddof=1)
    rank = int(np.linalg.matrix_rank(covariance))
    min_eigenvalue = float(np.linalg.eigvalsh(covariance)[0])
    covariance_error = "COVARIANCE_RANK_DEFICIENT" if rank != len(SYMBOLS) else None
    return optimize.WindowEstimate(
        signal_date=dates[-1],
        price_start_date=(date(2009, 12, 31)).isoformat(),
        return_start_date=dates[0],
        end_date=dates[-1],
        return_dates=dates,
        symbols=SYMBOLS,
        returns=frame,
        mean=np.mean(values, axis=0),
        covariance=covariance,
        rank=rank,
        min_eigenvalue=min_eigenvalue,
        covariance_error=covariance_error,
    )


def _small_panel(future_close: float) -> tuple[SimpleNamespace, str]:
    dates = tuple(
        (date(2020, 1, 1) + timedelta(days=index)).isoformat()
        for index in range(optimize.PRICE_COUNT + 1)
    )
    rows = []
    for day_index, session in enumerate(dates):
        for symbol_index, instrument in enumerate(SYMBOLS):
            close = 100.0 * (1.0 + 0.0001 * (symbol_index + 1)) ** day_index
            if day_index == len(dates) - 1:
                close = future_close
            rows.append(
                SimpleNamespace(
                    session_date=session,
                    instrument_id=instrument,
                    adjusted_close=f"{close:.4f}",
                )
            )
    return SimpleNamespace(rows=tuple(rows)), dates[optimize.OBSERVATION_COUNT]


def _ledger_metrics() -> dict[str, object]:
    fills = []
    orders = []
    for index, instrument in enumerate(SYMBOLS):
        weight = 300_000 if index == 0 else 70_000
        quantity = 3 if index == 0 else 7
        filled = 2 if index == 0 else 7
        value = "2900000.0000" if index == 0 else "700000.0000"
        fills.append(
            {
                "instrument_id": instrument,
                "target_weight_ppm": weight,
                "target_quantity": quantity,
                "filled_quantity": filled,
                "filled_market_value": value,
            }
        )
    orders.append(
        {
            "instrument_id": SYMBOLS[0],
            "side": "BUY",
            "requested_quantity": 3,
            "filled_quantity": 2,
            "unfilled_reason": "INSUFFICIENT_COST_INCLUSIVE_BUDGET",
        }
    )
    return {
        "daily_returns": [
            {"session_date": "2022-01-03", "value": "0.010000000000"},
            {"session_date": "2022-01-04", "value": "0.000000000000"},
            {"session_date": "2022-01-05", "value": "-0.010000000000"},
        ],
        "period_return": "-0.000100000000",
        "ending_nav": "9999000.0000",
        "ending_cash": "3000000.0000",
        "ending_holdings": [],
        "cumulative_costs": "1000.0000",
        "buy_notional": "100000.0000",
        "sell_notional": "50000.0000",
        "maximum_drawdown": "-0.010000000000",
        "period_turnover": "0.015000000000",
        "fill_count": 1,
        "rebalance_trace": [
            {
                "signal_date": "2022-01-02",
                "execution_date": "2022-01-03",
                "target_sha256": "sha256:" + "a" * 64,
                "settings_sha256": "sha256:" + "b" * 64,
                "pre_trade_nav": "10000000.0000",
                "target_cash_weight_ppm": 0,
                "target_fills": fills,
                "cash_after": "3000000.0000",
                "orders": orders,
            }
        ],
    }


def _ledger_metrics_with_returns(values: list[str]) -> dict[str, object]:
    metrics = _ledger_metrics()
    start = date(2022, 1, 3)
    metrics["daily_returns"] = [
        {
            "session_date": (start + timedelta(days=index)).isoformat(),
            "value": value,
        }
        for index, value in enumerate(values)
    ]
    return metrics


def _summary_result() -> dict[str, object]:
    strategies = {}
    for strategy in ("equal_weight", "inverse_volatility", *optimize.STRATEGIES):
        net = {
            "annualized_volatility": "0.123456789123",
            "period_return": "0.045678901234",
            "maximum_drawdown_positive": "0.123456789123",
            "cumulative_costs": "100000.5000",
            "period_turnover": "0.456789012345",
            "ending_cash": "123456.5000",
        }
        strategies[strategy] = {
            "cost_profiles": {
                "illustrative_10bp_per_side": net,
                "zero_cost_reference": {"annualized_volatility": "0.111111111111"},
            }
        }
    diagnostics = {
        strategy: {"fit_calls": 48, "failure_count": 0}
        for strategy in optimize.STRATEGIES
    }
    segment = {
        "start": "2018-01-02",
        "end": "2021-12-30",
        "session_count": 986,
        "decision_count": 48,
        "optimizer_diagnostics": diagnostics,
        "strategies": strategies,
        "primary_hypothesis_result": "NOT_SUPPORTED_FOR_PERIOD",
    }
    return {
        "source": "SYNTHETIC",
        "segments": {"exploration": segment, "evaluation": segment},
    }


class OptimizerChecks(unittest.TestCase):
    def test_symmetric_panel_rounds_to_equal_targets(self) -> None:
        fitted, calls = optimize.fit_window(_estimate(_returns()))
        self.assertEqual(calls, {name: 1 for name in optimize.STRATEGIES})
        for name in optimize.STRATEGIES:
            outcome = fitted[name]
            self.assertEqual(outcome.status, "OPTIMAL")
            self.assertEqual(outcome.weights_ppm, (90_900,) * 11)
            self.assertAlmostEqual(sum(outcome.variance_contributions or ()), 1.0, places=10)

    def test_low_variance_concentration_respects_cap(self) -> None:
        amplitudes = np.full(11, 0.02, dtype=np.float64)
        amplitudes[0] = 0.002
        fitted, _calls = optimize.fit_window(_estimate(_returns(amplitudes=amplitudes)))
        for outcome in fitted.values():
            self.assertEqual(outcome.status, "OPTIMAL")
            self.assertLessEqual(max(outcome.weights_ppm or ()), optimize.CAP_PPM)
        self.assertEqual(fitted["min_variance"].weights_ppm[0], optimize.CAP_PPM)
        self.assertGreater(fitted["min_variance"].cap_hit_count, 0)

    def test_raw_optimizer_weights_near_cap_are_counted_before_rounding(self) -> None:
        amplitudes = np.r_[
            0.02 * np.sqrt(0.07 / np.array([0.07007] * 9 + [0.06937])),
            0.002,
        ]
        fitted, _calls = optimize.fit_window(_estimate(_returns(amplitudes=amplitudes)))
        for strategy in ("min_variance", "max_sharpe"):
            outcome = fitted[strategy]
            self.assertEqual(outcome.status, "OPTIMAL")
            self.assertEqual(outcome.weights_ppm[-1], 299_900)
            self.assertLess(outcome.weights_ppm[-1], optimize.CAP_PPM)
            self.assertEqual(outcome.cap_hit_count, 1)

    def test_diagonal_covariance_matches_analytic_allocations(self) -> None:
        amplitudes = np.linspace(0.015, 0.03, 11, dtype=np.float64)
        fitted, _calls = optimize.fit_window(_estimate(_diagonal_returns(amplitudes)))
        minimum = np.asarray(fitted["min_variance"].weights_ppm) / optimize.SCALE_PPM
        risk_budget = np.asarray(fitted["risk_budget"].weights_ppm) / optimize.SCALE_PPM
        expected_minimum = (1.0 / amplitudes**2) / np.sum(1.0 / amplitudes**2)
        expected_budget = (1.0 / amplitudes) / np.sum(1.0 / amplitudes)
        np.testing.assert_allclose(minimum, expected_minimum, rtol=0.0, atol=1.5e-4)
        np.testing.assert_allclose(risk_budget, expected_budget, rtol=0.0, atol=1.5e-4)

    def test_means_change_sharpe_target_and_nonpositive_means_fail_closed(self) -> None:
        means = np.arange(1, 12, dtype=np.float64) * 0.0001
        different, _ = optimize.fit_window(_estimate(_returns(means=means)))
        min_weights = np.asarray(different["min_variance"].weights_ppm)
        sharpe_weights = np.asarray(different["max_sharpe"].weights_ppm)
        self.assertGreater(float(np.max(np.abs(min_weights - sharpe_weights))), 1_000.0)

        negative = np.full(11, -0.0005, dtype=np.float64)
        failed, calls = optimize.fit_window(_estimate(_returns(means=negative)))
        self.assertEqual(failed["max_sharpe"].status, "UNAVAILABLE")
        self.assertEqual(failed["max_sharpe"].error_code, "NO_POSITIVE_EXCESS_RETURN")
        self.assertEqual(calls["max_sharpe"], 0)
        self.assertEqual(failed["min_variance"].status, "OPTIMAL")
        self.assertEqual(failed["risk_budget"].status, "OPTIMAL")

    def test_singular_covariance_blocks_all_methods_without_solver_fallback(self) -> None:
        values = _returns()
        values[:, 0] = values[:, 1]
        estimate = _estimate(values)
        outcomes, calls = optimize.fit_window(estimate)
        self.assertEqual(calls, {name: 0 for name in optimize.STRATEGIES})
        self.assertTrue(
            all(outcome.error_code == "COVARIANCE_RANK_DEFICIENT" for outcome in outcomes.values())
        )

    def test_symbol_order_does_not_change_targets(self) -> None:
        values = _returns(means=np.arange(1, 12, dtype=np.float64) * 0.0001)
        original, _ = optimize.fit_window(_estimate(values))
        reversed_symbols = tuple(reversed(SYMBOLS))
        reversed_values = values[:, ::-1]
        reversed_frame = pd.DataFrame(
            reversed_values,
            index=_estimate(values).return_dates,
            columns=reversed_symbols,
        )
        estimate = _estimate(values)
        permuted = optimize.WindowEstimate(
            signal_date=estimate.signal_date,
            price_start_date=estimate.price_start_date,
            return_start_date=estimate.return_start_date,
            end_date=estimate.end_date,
            return_dates=estimate.return_dates,
            symbols=reversed_symbols,
            returns=reversed_frame,
            mean=estimate.mean[::-1],
            covariance=estimate.covariance[::-1, ::-1],
            rank=estimate.rank,
            min_eigenvalue=estimate.min_eigenvalue,
            covariance_error=None,
        )
        reordered, _ = optimize.fit_window(permuted)
        for name in optimize.STRATEGIES:
            self.assertEqual(original[name].weights_ppm, reordered[name].weights_ppm)

    def test_future_close_does_not_change_signal_window(self) -> None:
        before, signal = _small_panel(150.0)
        after, _ = _small_panel(50_000.0)
        first = optimize.estimate_window(optimize.price_history(before), signal)
        second = optimize.estimate_window(optimize.price_history(after), signal)
        np.testing.assert_array_equal(first.returns.to_numpy(), second.returns.to_numpy())
        self.assertEqual(first.end_date, signal)
        first_targets, _ = optimize.fit_window(first)
        second_targets, _ = optimize.fit_window(second)
        for strategy in optimize.STRATEGIES:
            self.assertEqual(first_targets[strategy].weights_ppm, second_targets[strategy].weights_ppm)

    def test_infeasible_cap_and_solver_weight_violation_are_rejected(self) -> None:
        with self.assertRaises(optimize.OptimizationError) as cap_error:
            optimize._maximum_expected_return(np.full(11, 0.001), cap=0.08)
        self.assertEqual(cap_error.exception.code, "INFEASIBLE_CAP")
        invalid = np.array([0.31] + [0.069] * 10, dtype=np.float64)
        with self.assertRaises(optimize.OptimizationError) as weight_error:
            optimize.weights_to_ppm(invalid, SYMBOLS)
        self.assertEqual(weight_error.exception.code, "WEIGHT_CONSTRAINT_VIOLATION")

    def test_ledger_summary_uses_trace_identity_and_compact_derived_metrics(self) -> None:
        summary = report.summarize_metrics(_ledger_metrics())
        self.assertEqual(summary["yearly_period_returns"], {"2022": "-0.000100000000"})
        self.assertEqual(summary["gross_quantity_gap_shares"], 1)
        self.assertEqual(summary["gross_target_market_value_deviation"], "100000.0000")
        self.assertEqual(summary["unfilled_decision_count"], 1)
        self.assertEqual(
            summary["ledger_target_identity_by_decision"][0]["target_sha256"],
            "sha256:" + "a" * 64,
        )
        self.assertIsNone(summary.get("daily_returns"))

    def test_constant_ledger_returns_have_exact_zero_sample_volatility(self) -> None:
        summary = report.summarize_metrics(
            _ledger_metrics_with_returns(["0.010000000000"] * 1138)
        )
        self.assertEqual(summary["annualized_volatility"], "0.000000000000")
        self.assertIsNone(summary["annualized_sharpe"])
        self.assertEqual(summary["sharpe_status"], "UNAVAILABLE_ZERO_SAMPLE_STD")

    def test_ledger_return_change_at_decimal_resolution_remains_available(self) -> None:
        values = ["0.010000000000"] * 1138
        values[0] = "0.010000000001"
        summary = report.summarize_metrics(_ledger_metrics_with_returns(values))
        self.assertEqual(summary["sharpe_status"], "AVAILABLE")
        self.assertIsInstance(summary["annualized_volatility"], str)
        self.assertIsInstance(summary["annualized_sharpe"], str)

    def test_ledger_sharpe_is_unavailable_with_one_observation(self) -> None:
        metrics = _ledger_metrics_with_returns(["0.010000000000"])
        summary = report.summarize_metrics(metrics)
        _row, sample_std = report._summarize_metrics(metrics)
        self.assertIsNone(summary["annualized_volatility"])
        self.assertIsNone(summary["annualized_sharpe"])
        self.assertEqual(summary["sharpe_status"], "UNAVAILABLE_TOO_FEW_OBSERVATIONS")
        self.assertIsNone(sample_std)

    def test_primary_hypothesis_uses_unrounded_net_sample_standard_deviation(self) -> None:
        baseline_values = ["0.010000000000", "-0.010000000000"] * 569
        changed_values = list(baseline_values)
        changed_values[0] = "0.009999999999"
        baseline_summary, baseline_std = report._summarize_metrics(
            _ledger_metrics_with_returns(baseline_values)
        )
        changed_summary, changed_std = report._summarize_metrics(
            _ledger_metrics_with_returns(changed_values)
        )
        self.assertEqual(baseline_summary["annualized_volatility"], "0.158814872063")
        self.assertEqual(changed_summary["annualized_volatility"], "0.158814872063")
        self.assertLess(changed_std, baseline_std)
        self.assertEqual(
            report._primary_hypothesis_result(changed_std, [baseline_std, baseline_std]),
            "SUPPORTED_FOR_PERIOD",
        )
        self.assertEqual(
            report._primary_hypothesis_result(baseline_std, [baseline_std, baseline_std]),
            "NOT_SUPPORTED_FOR_PERIOD",
        )
        self.assertEqual(
            report._primary_hypothesis_result(changed_std, [baseline_std, None]),
            "NOT_ASSESSABLE",
        )

    def test_korean_summary_is_bounded_and_formats_units(self) -> None:
        rendered = report.render_summary(_summary_result())
        self.assertLessEqual(len(rendered.splitlines()), 25)
        self.assertIn("합성 검증은 실제 ETF 성과를 입증하지 않음", rendered)
        self.assertIn("리밸런싱 48회", rendered)
        self.assertIn("편도 10bp(0.10%)", rendered)
        self.assertIn("12.346%", rendered)
        self.assertIn("4.57%", rendered)
        self.assertIn("123,457원", rendered)
        self.assertIn("최소분산의 연율 변동성이 두 기준보다 모두 낮지는 않았습니다.", rendered)
        self.assertNotIn("0.123456789123", rendered)
        self.assertNotIn(":", rendered)
        self.assertNotIn(";", rendered)

    def test_owner_summary_states_point_in_time_and_selection_limits(self) -> None:
        value = _summary_result()
        value["source"] = "OWNER_ONLY"
        rendered = report.render_summary(value)
        self.assertLessEqual(len(rendered.splitlines()), 25)
        self.assertIn("vendor_snapshot=true", rendered)
        self.assertIn("strict_pit=false", rendered)
        self.assertIn("과거 소급 선택 편향", rendered)
        self.assertIn("현금 배당 제외", rendered)

    def test_report_locks_code_project_environment_and_hypothesis(self) -> None:
        hashes = report._experiment_hashes()
        self.assertEqual(
            set(hashes),
            {
                "implementation_sha256",
                "project_sha256",
                "uv_lock_sha256",
                "configuration_sha256",
                "hypothesis_sha256",
            },
        )
        self.assertTrue(all(value.startswith("sha256:") and len(value) == 71 for value in hashes.values()))

    def test_owner_input_requires_a_single_segment_before_loading_prices(self) -> None:
        with self.assertRaisesRegex(report.ReportError, "REPORT_SOURCE_MISMATCH"):
            report.build_report(
                SimpleNamespace(source="OWNER_ONLY"),
                ("exploration", "evaluation"),
                Path("/unused"),
            )

    def test_panel_errors_are_bounded_stderr_only_exit_two(self) -> None:
        for code, expected in (("PANEL_INVALID", "panel error: PANEL_INVALID"), ("bad\nvalue", "panel error: PANEL_FAILURE")):
            stdout = StringIO()
            stderr = StringIO()
            args = SimpleNamespace(synthetic=True, artifact_root=None, segment=None, output=None)
            with (
                patch.object(report.panel, "report_args", return_value=args),
                patch.object(report.panel, "load_panel", side_effect=report.panel.PanelError(code)),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                exit_code = report.main([])
            self.assertEqual(exit_code, 2)
            self.assertEqual(stdout.getvalue(), "")
            self.assertEqual(stderr.getvalue(), expected + " — 입력과 출력 설정을 확인하세요.\n")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(OptimizerChecks)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)

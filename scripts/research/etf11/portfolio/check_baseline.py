"""Focused stdlib controls for AQ-05A target construction."""

from __future__ import annotations

import io
import sys
import unicodedata
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

from . import baseline


class TargetConstructionTests(unittest.TestCase):
    def test_equal_weight_leaves_the_documented_cash_residue(self) -> None:
        weights = [90_900] * 11
        self.assertEqual(sum(weights), 999_900)
        self.assertEqual(1_000_000 - sum(weights), 100)

    def test_decimal_rounding_uses_half_even_at_four_places(self) -> None:
        self.assertEqual(baseline._round_fraction_to_ppm("0.00005"), 0)
        self.assertEqual(baseline._round_fraction_to_ppm("0.00015"), 200)
        self.assertEqual(baseline._round_fraction_to_ppm("0.00025"), 200)

    def test_excess_is_removed_in_reverse_order_and_100_ppm_steps(self) -> None:
        weights = [0] * 8 + [500_000, 500_000, 200]
        self.assertEqual(
            baseline._reverse_excess_correction(weights),
            [0] * 8 + [500_000, 499_900, 100],
        )

    def test_inverse_volatility_caps_concentrated_inputs(self) -> None:
        rows = {
            f"{index:06d}.KRX": SimpleNamespace(vol_60=1 if index == 1 else 100)
            for index in range(1, 12)
        }
        weights = baseline._inverse_volatility_weights(rows)
        self.assertEqual(weights, [300_000] + [9_100] * 10)
        self.assertEqual(1_000_000 - sum(weights), 609_000)

    def test_month_transition_decisions_use_prior_session_and_next_session(self) -> None:
        self.assertEqual(
            baseline._decision_pairs(
                ["2021-12-30"],
                ["2022-01-03", "2022-01-31", "2022-02-01", "2022-02-02"],
            ),
            [
                ("2021-12-30", "2022-01-03"),
                ("2022-01-31", "2022-02-01"),
            ],
        )

    def test_extra_targets_reject_bool_and_overallocation(self) -> None:
        with self.assertRaises(baseline.BaselineError):
            baseline._validate_extra_targets(
                {"risk_budget": [[True] + [0] * 10]}, 1
            )
        with self.assertRaises(baseline.BaselineError):
            baseline._validate_extra_targets(
                {"min_variance": [[100_000] * 11]}, 1
            )

    def test_zero_volatility_is_rejected(self) -> None:
        rows = {
            f"{index:06d}.KRX": SimpleNamespace(vol_60=0 if index == 1 else 0.1)
            for index in range(1, 12)
        }
        with self.assertRaises(baseline.BaselineError):
            baseline._inverse_volatility_weights(rows)

    def test_panel_errors_are_sanitized_without_stdout(self) -> None:
        class PanelError(Exception):
            pass

        module = SimpleNamespace(
            report_args=lambda: SimpleNamespace(
                synthetic=True,
                artifact_root=None,
                segment=None,
                output=None,
            ),
            load_panel=lambda _root: (_ for _ in ()).throw(
                PanelError("private path /owner/input")
            ),
        )
        output = io.StringIO()
        with patch.dict(sys.modules, {"panel": module}):
            with redirect_stdout(output):
                with self.assertRaises(baseline.BaselineError) as error:
                    baseline.main()
        self.assertEqual(str(error.exception), "AQ-05A report failed safely")
        self.assertEqual(output.getvalue(), "")

    def test_missing_binary_error_is_sanitized(self) -> None:
        class PanelError(Exception):
            pass

        module = SimpleNamespace(
            verified_binary=lambda _name: (_ for _ in ()).throw(
                PanelError("missing binary /private/aq_replay")
            )
        )
        with patch.dict(sys.modules, {"panel": module}):
            with self.assertRaises(baseline.BaselineError) as error:
                baseline._verified_binary()
        self.assertEqual(
            str(error.exception), "verified aq_replay binary is unavailable"
        )

    def test_real_panel_pins_match_loaded_approved_identity(self) -> None:
        pins = {
            name: f"sha256:{index:064x}"
            for index, name in enumerate(
                (
                    "candidate_content_sha256",
                    "artifact_manifest_sha256",
                    "stage5_manifest_sha256",
                    "action_manifest_sha256",
                    "approval_registry_sha256",
                ),
                start=1,
            )
        }
        module = SimpleNamespace(
            CALENDAR_SHA256="sha256:" + "a" * 64,
            _expected_pins=lambda: pins,
        )
        panel = SimpleNamespace(
            source="OWNER_ONLY",
            pins=dict(pins),
            calendar_sha256=module.CALENDAR_SHA256,
        )
        with patch.dict(sys.modules, {"panel": module}):
            identity = baseline._panel_identity(panel, "OWNER_ONLY")
            panel.pins["action_manifest_sha256"] = "sha256:" + "b" * 64
            with self.assertRaises(baseline.BaselineError):
                baseline._panel_identity(panel, "OWNER_ONLY")
        self.assertEqual(identity["pins"], pins)

    def test_real_response_includes_official_inverse_volatility_strategy(self) -> None:
        evaluation = ["2022-01-03"]
        decision_pairs = [("2021-12-30", "2022-01-03")]
        target_fills = [
            {
                "instrument_id": instrument,
                "target_weight_ppm": 0,
                "target_quantity": 0,
                "filled_quantity": 0,
                "filled_market_value": "0.0000",
            }
            for instrument in baseline.ETF11_INSTRUMENTS
        ]
        metrics = {
            "daily_returns": [{"session_date": evaluation[0], "value": "0.000000000000"}],
            "period_return": "0.000000000000",
            "ending_nav": "10000000.0000",
            "ending_cash": "10000000.0000",
            "ending_holdings": [],
            "cumulative_costs": "0.0000",
            "buy_notional": "0.0000",
            "sell_notional": "0.0000",
            "maximum_drawdown": "0.000000000000",
            "period_turnover": "0.000000000000",
            "fill_count": 0,
            "rebalance_trace": [
                {
                    "signal_date": decision_pairs[0][0],
                    "execution_date": decision_pairs[0][1],
                    "target_sha256": "sha256:" + "a" * 64,
                    "settings_sha256": "sha256:" + "b" * 64,
                    "pre_trade_nav": "10000000.0000",
                    "target_cash_weight_ppm": 1_000_000,
                    "target_fills": target_fills,
                    "cash_after": "10000000.0000",
                    "orders": [],
                }
            ],
        }
        costs = {
            cost: metrics
            for cost in baseline.COST_LABELS
        }
        response = {
            "schema": baseline.REPLAY_SCHEMA,
            "source": "OWNER_ONLY",
            "segment": "evaluation",
            "session_count": 1,
            "decisions": [
                {"signal_date": decision_pairs[0][0], "execution_date": decision_pairs[0][1]}
            ],
            "parity_status": "PASS",
            "strategies": {
                "equal_weight": costs,
                "inverse_volatility": costs,
            },
        }
        result = baseline._validated_results(
            response,
            "OWNER_ONLY",
            "evaluation",
            evaluation,
            decision_pairs,
            {"equal_weight"},
        )
        self.assertEqual(set(result), {"equal_weight", "inverse_volatility"})


class SummaryRenderingTests(unittest.TestCase):
    @staticmethod
    def _result() -> dict[str, object]:
        def metrics(
            period_return: str,
            ending_nav: str,
            ending_cash: str,
            cumulative_costs: str,
            maximum_drawdown: str,
            period_turnover: str,
        ) -> dict[str, object]:
            return {
                "period_return": period_return,
                "ending_nav": ending_nav,
                "ending_cash": ending_cash,
                "cumulative_costs": cumulative_costs,
                "maximum_drawdown": maximum_drawdown,
                "period_turnover": period_turnover,
                "fill_count": 10,
            }

        return {
            "schema": baseline.SCHEMA,
            "source": "SYNTHETIC",
            "ownership_scope": "SYNTHETIC",
            "return_method": "PRICE_RETURN_ONLY",
            "vendor_snapshot": False,
            "strict_pit": False,
            "parity_status": "NOT_APPLICABLE",
            "segments": {
                "exploration": {
                    "start": "2018-01-02",
                    "end": "2021-12-30",
                    "session_count": 986,
                    "decision_count": 48,
                    "parity_status": "NOT_APPLICABLE",
                    "results": {
                        "equal_weight": {
                            "zero_cost_reference": metrics(
                                "0.100000000000",
                                "11000000.0000",
                                "5000.0000",
                                "0.0000",
                                "0.012345000000",
                                "0.500000000000",
                            ),
                            "illustrative_10bp_per_side": metrics(
                                "0.095000000000",
                                "10950000.0000",
                                "4500.0000",
                                "12345.0000",
                                "0.020000000000",
                                "0.550000000000",
                            ),
                        },
                        "inverse_volatility": {
                            "zero_cost_reference": metrics(
                                "0.200000000000",
                                "12000000.0000",
                                "6000.0000",
                                "0.0000",
                                "0.030000000000",
                                "0.700000000000",
                            ),
                            "illustrative_10bp_per_side": metrics(
                                "0.180000000000",
                                "11800000.0000",
                                "5000.0000",
                                "25000.0000",
                                "0.040000000000",
                                "0.750000000000",
                            ),
                        },
                    },
                }
            },
        }

    def test_synthetic_one_segment_summary_has_four_aligned_rows(self) -> None:
        summary = baseline.render_summary(self._result())
        lines = summary.splitlines()
        rows = [line for line in lines if line.startswith(("동일가중", "역변동성"))]

        self.assertLessEqual(len(lines), 13)
        self.assertEqual(len(rows), 4)
        self.assertIn("합성 가격 예시", summary)
        self.assertIn("실자료 대조 해당 없음 (NOT_APPLICABLE)", summary)
        self.assertIn("986거래일 · 리밸런싱 48회", summary)
        self.assertIn("전략별 초기 자금 10,000,000원", summary)
        self.assertIn("10,950,000", summary)
        self.assertIn("12,345", summary)
        self.assertIn("현금(원)", summary)
        self.assertIn("최대낙폭", summary)
        self.assertIn("1.23%", summary)
        self.assertIn("회전율", summary)
        self.assertIn("동일가중 -0.50%p · 역변동성 -2.00%p", summary)
        self.assertNotIn("공식", summary)

        def display_width(value: str) -> int:
            return sum(
                2 if unicodedata.east_asian_width(char) in {"F", "W"} else 1
                for char in value
            )

        self.assertLessEqual(max(map(display_width, lines)), 104)

    def test_owner_only_summary_explains_snapshot_and_scope(self) -> None:
        result = self._result()
        result.update(
            {
                "source": "OWNER_ONLY",
                "ownership_scope": "OWNER_ONLY",
                "vendor_snapshot": True,
                "parity_status": "PASS",
                "limitations": {
                    "selection_bias": "fixed ETF11; historical membership is not reconstructed",
                    "dividends_excluded": True,
                },
            }
        )
        result["segments"]["exploration"]["parity_status"] = "PASS"

        summary = baseline.render_summary(result)

        self.assertIn("OWNER_ONLY", summary)
        self.assertIn("PRICE_RETURN_ONLY", summary)
        self.assertIn("vendor_snapshot=true", summary)
        self.assertIn("실자료 기준 원장 대조 통과", summary)
        self.assertIn("현금배당 제외", summary)
        self.assertIn("선택 편향", summary)
        self.assertIn("strict_pit=false", summary)


if __name__ == "__main__":
    unittest.main()

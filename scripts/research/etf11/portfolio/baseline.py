"""AQ-05A ETF11 baselines, driven by the checked Rust v2 ledger."""

from __future__ import annotations

import importlib
import json
import math
import os
import re
import subprocess
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path
from typing import Any

from panel import INSTRUMENTS as ETF11_INSTRUMENTS, PanelError, report_error


SCHEMA = "aq-05a-baseline-v1"
REPLAY_SCHEMA = "aq-replay-result-v1"
SCALE_PPM = 1_000_000
WEIGHT_STEP_PPM = 100
CAP = 0.30
WINDOWS = {
    "exploration": ("2018-01-02", "2021-12-30", 986, 48),
    "evaluation": ("2022-01-03", "2026-08-28", 1138, 56),
}
EXTRA_STRATEGIES = frozenset({"min_variance", "max_sharpe", "risk_budget"})
COST_LABELS = {
    "zero_cost_reference": "0 bp per side",
    "illustrative_10bp_per_side": "10 bp per side",
}
STRATEGY_LABELS = {
    "equal_weight": "ETF11 equal weight",
    "inverse_volatility": "ETF11 60-session inverse volatility, 30% cap",
    "min_variance": "Research target: minimum variance",
    "max_sharpe": "Research target: maximum Sharpe",
    "risk_budget": "Research target: equal risk budget",
}
METRIC_FIELDS = frozenset(
    {
        "daily_returns",
        "period_return",
        "ending_nav",
        "ending_cash",
        "ending_holdings",
        "cumulative_costs",
        "buy_notional",
        "sell_notional",
        "maximum_drawdown",
        "period_turnover",
        "fill_count",
        "rebalance_trace",
    }
)
_SHA256_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_INSTRUMENT_RE = re.compile(r"^[0-9]{6}\.KRX$")
_PRICE_RE = re.compile(r"^[0-9]+\.[0-9]{4}$")


class BaselineError(ValueError):
    """A safe, input-free failure at the research boundary."""


def decisions(panel: Any, segment: str) -> list[tuple[str, str]]:
    """Return the v2 initial and month-transition signal/execution dates."""
    preparation, evaluation, _rows = _panel_window(panel, segment)
    pairs = _decision_pairs(preparation, evaluation)
    expected_count = WINDOWS[segment][3]
    if len(pairs) != expected_count:
        raise BaselineError("panel schedule does not match the approved segment")
    return pairs


def _decision_pairs(preparation: list[str], evaluation: list[str]) -> list[tuple[str, str]]:
    if not preparation or not evaluation:
        raise BaselineError("panel schedule is empty")
    return [(preparation[-1], evaluation[0])] + [
        (signal, execution)
        for signal, execution in zip(evaluation, evaluation[1:])
        if signal[:7] != execution[:7]
    ]


def replay(
    panel: Any,
    segment: str,
    artifact_root: Path | None,
    extra_targets: dict[str, list[list[int]]] | None = None,
) -> dict[str, dict[str, dict[str, Any]]]:
    """Run every requested target through one checked Rust process."""
    preparation, evaluation, rows_by_date = _panel_window(panel, segment)
    decision_pairs = decisions(panel, segment)
    source = _source(panel)
    identity = _panel_identity(panel, source)
    if source == "SYNTHETIC":
        if artifact_root is not None:
            raise BaselineError("synthetic replay cannot receive an artifact root")
    elif artifact_root is None or not Path(artifact_root).is_absolute():
        raise BaselineError("real replay requires an absolute approved artifact root")

    extras = _validate_extra_targets(extra_targets, len(decision_pairs))
    target_weights: dict[str, list[list[int]]] = {
        "equal_weight": [[90_900] * 11 for _ in decision_pairs],
        **extras,
    }
    if source == "SYNTHETIC":
        target_weights["inverse_volatility"] = [
            _inverse_volatility_weights(rows_by_date[signal])
            for signal, _execution in decision_pairs
        ]

    binary, expected_binary_sha256 = _verified_binary()
    request: dict[str, Any] = {
        "schema": "aq-replay-request-v1",
        "source": source,
        "segment": segment,
        "artifact_root": str(Path(artifact_root).resolve()) if artifact_root else None,
        "expected_binary_sha256": expected_binary_sha256,
        "identity": identity,
        "evaluation_start": WINDOWS[segment][0],
        "evaluation_end": WINDOWS[segment][1],
        "preparation_sessions": preparation,
        "evaluation_sessions": evaluation,
        "expected_decisions": [
            {"signal_date": signal, "execution_date": execution}
            for signal, execution in decision_pairs
        ],
        "target_weights": target_weights,
    }
    if source == "SYNTHETIC":
        request["markets"] = _synthetic_markets(evaluation, rows_by_date)

    try:
        completed = subprocess.run(
            [str(binary)],
            input=json.dumps(request, sort_keys=True, separators=(",", ":"), allow_nan=False),
            text=True,
            capture_output=True,
            check=False,
            timeout=300,
        )
    except (OSError, subprocess.SubprocessError, TypeError, ValueError):
        raise BaselineError("Rust replay could not be started") from None
    if completed.returncode != 0:
        raise BaselineError("Rust replay rejected the request")
    try:
        response = json.loads(completed.stdout)
    except (json.JSONDecodeError, TypeError):
        raise BaselineError("Rust replay returned an invalid result") from None
    return _validated_results(
        response,
        source,
        segment,
        evaluation,
        decision_pairs,
        set(target_weights),
    )


def _panel_module() -> Any:
    try:
        return importlib.import_module("panel")
    except ImportError:
        raise BaselineError("AQ-04A panel module is unavailable") from None


def _verified_binary() -> tuple[Path, str]:
    try:
        binary = _panel_module().verified_binary("aq_replay")
    except Exception:
        raise BaselineError("verified aq_replay binary is unavailable") from None
    expected_binary_sha256 = os.environ.get("AQ_REPLAY_SHA256", "")
    if re.fullmatch(r"[0-9a-f]{64}", expected_binary_sha256):
        expected_binary_sha256 = f"sha256:{expected_binary_sha256}"
    if not _SHA256_RE.fullmatch(expected_binary_sha256):
        raise BaselineError("verified aq_replay identity is unavailable")
    return Path(binary), expected_binary_sha256


def _source(panel: Any) -> str:
    source = getattr(panel, "source", None)
    if source not in {"SYNTHETIC", "OWNER_ONLY"}:
        raise BaselineError("panel source is invalid")
    return source


def _panel_identity(panel: Any, source: str) -> dict[str, Any]:
    pins = getattr(panel, "pins", None)
    calendar_sha256 = getattr(panel, "calendar_sha256", None)
    if not isinstance(pins, dict) or not _SHA256_RE.fullmatch(str(calendar_sha256)):
        raise BaselineError("panel input identity is invalid")
    try:
        panel_module = _panel_module()
        expected_calendar_sha256 = panel_module.CALENDAR_SHA256
    except Exception:
        raise BaselineError("panel input identity is unavailable") from None
    if calendar_sha256 != expected_calendar_sha256:
        raise BaselineError("panel calendar identity is invalid")
    if source == "SYNTHETIC":
        if pins != {"synthetic_contract": "aq04a-v1"}:
            raise BaselineError("synthetic panel identity is invalid")
    else:
        required = {
            "candidate_content_sha256",
            "artifact_manifest_sha256",
            "stage5_manifest_sha256",
            "action_manifest_sha256",
            "approval_registry_sha256",
        }
        if set(pins) != required or any(
            not isinstance(value, str) or not _SHA256_RE.fullmatch(value)
            for value in pins.values()
        ):
            raise BaselineError("real panel identity is invalid")
        try:
            expected_pins = panel_module._expected_pins()
        except Exception:
            raise BaselineError("approved panel pins are unavailable") from None
        if pins != expected_pins:
            raise BaselineError("real panel pins do not match approved input")
    return {"pins": dict(sorted(pins.items())), "calendar_sha256": calendar_sha256}


def _panel_window(
    panel: Any, segment: str
) -> tuple[list[str], list[str], dict[str, dict[str, Any]]]:
    if segment not in WINDOWS:
        raise BaselineError("unknown research segment")
    source = _source(panel)
    rows = getattr(panel, "rows", None)
    if not isinstance(rows, tuple) or not rows:
        raise BaselineError("panel rows are invalid")
    grouped: dict[str, dict[str, Any]] = defaultdict(dict)
    prior_key: tuple[str, str] | None = None
    for row in rows:
        session = getattr(row, "session_date", None)
        instrument = getattr(row, "instrument_id", None)
        key = (session, instrument)
        if not _valid_date(session) or not isinstance(instrument, str) or not _INSTRUMENT_RE.fullmatch(instrument):
            raise BaselineError("panel row identity is invalid")
        if prior_key is not None and key <= prior_key:
            raise BaselineError("panel rows are not strictly sorted")
        prior_key = key
        if instrument in grouped[session]:
            raise BaselineError("panel contains a duplicate instrument")
        _validate_row(row, source)
        grouped[session][instrument] = row

    sessions = list(grouped)
    if any(
        sorted(instruments) != list(ETF11_INSTRUMENTS) for instruments in grouped.values()
    ):
        raise BaselineError("panel does not contain the complete ETF11 inventory")
    start, end, expected_count, _decision_count = WINDOWS[segment]
    preparation = [date for date in sessions if date < start]
    evaluation = [date for date in sessions if start <= date <= end]
    if (
        not preparation
        or len(evaluation) != expected_count
        or evaluation[0] != start
        or evaluation[-1] != end
    ):
        raise BaselineError("panel segment is incomplete")
    return preparation, evaluation, dict(grouped)


def _validate_row(row: Any, source: str) -> None:
    for field in ("raw_open", "raw_close"):
        value = getattr(row, field, None)
        if not isinstance(value, str) or not _PRICE_RE.fullmatch(value) or Decimal(value) <= 0:
            raise BaselineError("panel price is invalid")
    volume = getattr(row, "raw_volume", None)
    if isinstance(volume, bool) or not isinstance(volume, int) or volume < 0:
        raise BaselineError("panel volume is invalid")
    if source == "SYNTHETIC":
        adjusted_close = getattr(row, "adjusted_close", None)
        if (
            not isinstance(adjusted_close, str)
            or not _PRICE_RE.fullmatch(adjusted_close)
            or Decimal(adjusted_close) <= 0
        ):
            raise BaselineError("synthetic adjusted close is invalid")


def _valid_date(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _validate_extra_targets(
    extra_targets: dict[str, list[list[int]]] | None, decision_count: int
) -> dict[str, list[list[int]]]:
    if extra_targets is None:
        return {}
    if not isinstance(extra_targets, dict) or set(extra_targets) - EXTRA_STRATEGIES:
        raise BaselineError("additional research target names are invalid")
    validated: dict[str, list[list[int]]] = {}
    for strategy in sorted(extra_targets):
        targets = extra_targets[strategy]
        if not isinstance(targets, list) or len(targets) != decision_count:
            raise BaselineError("additional target count does not match decisions")
        validated[strategy] = []
        for weights in targets:
            if (
                not isinstance(weights, list)
                or len(weights) != 11
                or any(isinstance(weight, bool) or not isinstance(weight, int) for weight in weights)
                or any(not 0 <= weight <= 300_000 or weight % WEIGHT_STEP_PPM for weight in weights)
                or sum(weights) > SCALE_PPM
            ):
                raise BaselineError("additional target weights are invalid")
            validated[strategy].append(list(weights))
    return validated


def _synthetic_markets(
    evaluation: list[str], rows_by_date: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    markets = []
    for session in evaluation:
        prices = rows_by_date[session]
        markets.append(
            {
                "date": session,
                "prices": [
                    {
                        "instrument_id": instrument,
                        "raw_open": prices[instrument].raw_open,
                        "raw_close": prices[instrument].raw_close,
                        "raw_volume": prices[instrument].raw_volume,
                    }
                    for instrument in sorted(prices)
                ],
            }
        )
    return markets


def _inverse_volatility_weights(rows: dict[str, Any]) -> list[int]:
    inverse = []
    total = 0.0
    for instrument in sorted(rows):
        volatility = getattr(rows[instrument], "vol_60", None)
        if type(volatility) not in (int, float) or not math.isfinite(volatility) or volatility <= 0:
            raise BaselineError("inverse-volatility input is invalid")
        weight = 1.0 / volatility
        inverse.append(weight)
        total += weight
    if not math.isfinite(total) or total <= 0:
        raise BaselineError("inverse-volatility sum is invalid")
    rounded = [_round_fraction_to_ppm(min(value / total, CAP)) for value in inverse]
    return _reverse_excess_correction(rounded)


def _round_fraction_to_ppm(value: Decimal | float | int | str) -> int:
    try:
        rounded = Decimal(str(value)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN)
    except Exception:
        raise BaselineError("target weight cannot be rounded") from None
    if not rounded.is_finite() or rounded < 0 or rounded > 1:
        raise BaselineError("target weight is outside the portfolio range")
    return int(rounded * SCALE_PPM)


def _reverse_excess_correction(weights: list[int]) -> list[int]:
    if (
        len(weights) != 11
        or any(isinstance(weight, bool) or not isinstance(weight, int) or weight < 0 for weight in weights)
        or any(weight % WEIGHT_STEP_PPM for weight in weights)
    ):
        raise BaselineError("target weights are invalid")
    corrected = list(weights)
    excess = sum(corrected) - SCALE_PPM
    if excess <= 0:
        return corrected
    if excess % WEIGHT_STEP_PPM:
        raise BaselineError("target excess is not a 100 ppm multiple")
    while excess > 0:
        changed = False
        for index in range(len(corrected) - 1, -1, -1):
            if corrected[index] >= WEIGHT_STEP_PPM:
                corrected[index] -= WEIGHT_STEP_PPM
                excess -= WEIGHT_STEP_PPM
                changed = True
                if excess == 0:
                    break
        if not changed:
            raise BaselineError("target excess cannot be corrected")
    return corrected


def _validated_results(
    response: Any,
    source: str,
    segment: str,
    evaluation: list[str],
    expected_decisions: list[tuple[str, str]],
    strategies: set[str],
) -> dict[str, dict[str, dict[str, Any]]]:
    if (
        not isinstance(response, dict)
        or response.get("schema") != REPLAY_SCHEMA
        or response.get("source") != source
        or response.get("segment") != segment
        or response.get("session_count") != len(evaluation)
        or response.get("parity_status") != ("PASS" if source == "OWNER_ONLY" else "NOT_APPLICABLE")
    ):
        raise BaselineError("Rust replay result does not match the request")
    actual_decisions = response.get("decisions")
    wanted_decisions = [
        {"signal_date": signal, "execution_date": execution}
        for signal, execution in expected_decisions
    ]
    if actual_decisions != wanted_decisions:
        raise BaselineError("Rust schedule differs from the panel schedule")
    expected_strategies = set(strategies)
    if source == "OWNER_ONLY":
        expected_strategies.add("inverse_volatility")
    raw_strategies = response.get("strategies")
    if not isinstance(raw_strategies, dict) or set(raw_strategies) != expected_strategies:
        raise BaselineError("Rust replay strategy set is invalid")
    expected_costs = set(COST_LABELS)
    results: dict[str, dict[str, dict[str, Any]]] = {}
    for strategy, raw_costs in raw_strategies.items():
        if not isinstance(raw_costs, dict) or set(raw_costs) != expected_costs:
            raise BaselineError("Rust replay cost profile set is invalid")
        results[strategy] = {}
        for cost, metrics in raw_costs.items():
            results[strategy][cost] = _validate_metrics(
                metrics,
                evaluation,
                expected_decisions,
            )
    return results


def _validate_metrics(
    metrics: Any,
    evaluation: list[str],
    expected_decisions: list[tuple[str, str]],
) -> dict[str, Any]:
    if not isinstance(metrics, dict) or set(metrics) != METRIC_FIELDS:
        raise BaselineError("Rust replay metrics are invalid")
    daily = metrics.get("daily_returns")
    if not isinstance(daily, list) or len(daily) != len(evaluation):
        raise BaselineError("Rust daily return count is invalid")
    for row, expected_date in zip(daily, evaluation):
        if (
            not isinstance(row, dict)
            or set(row) != {"session_date", "value"}
            or row["session_date"] != expected_date
            or not isinstance(row["value"], str)
            or not _decimal_string(row["value"], 12)
        ):
            raise BaselineError("Rust daily return series is invalid")
    for name in (
        "period_return",
        "maximum_drawdown",
        "period_turnover",
    ):
        if not _decimal_string(metrics.get(name), 12):
            raise BaselineError("Rust ratio metric is invalid")
    for name in ("ending_nav", "ending_cash", "cumulative_costs", "buy_notional", "sell_notional"):
        if not _decimal_string(metrics.get(name), 4):
            raise BaselineError("Rust money metric is invalid")
    holdings = metrics.get("ending_holdings")
    if not isinstance(holdings, list):
        raise BaselineError("Rust ending holdings are invalid")
    prior = ""
    for item in holdings:
        if (
            not isinstance(item, dict)
            or set(item) != {"instrument_id", "quantity"}
            or not isinstance(item["instrument_id"], str)
            or not _INSTRUMENT_RE.fullmatch(item["instrument_id"])
            or item["instrument_id"] <= prior
            or isinstance(item["quantity"], bool)
            or not isinstance(item["quantity"], int)
            or item["quantity"] <= 0
        ):
            raise BaselineError("Rust ending holdings are invalid")
        prior = item["instrument_id"]
    fills = metrics.get("fill_count")
    if isinstance(fills, bool) or not isinstance(fills, int) or fills < 0:
        raise BaselineError("Rust fill count is invalid")
    _validate_rebalance_trace(metrics.get("rebalance_trace"), expected_decisions)
    return metrics


def _validate_rebalance_trace(
    trace: Any,
    expected_decisions: list[tuple[str, str]],
) -> None:
    if not isinstance(trace, list) or len(trace) != len(expected_decisions):
        raise BaselineError("Rust rebalance trace is invalid")
    prior_execution = ""
    for rebalance, (expected_signal, expected_execution) in zip(trace, expected_decisions):
        fields = {
            "signal_date",
            "execution_date",
            "target_sha256",
            "settings_sha256",
            "pre_trade_nav",
            "target_cash_weight_ppm",
            "target_fills",
            "cash_after",
            "orders",
        }
        if not isinstance(rebalance, dict) or set(rebalance) != fields:
            raise BaselineError("Rust rebalance trace is invalid")
        if (
            not _valid_date(rebalance["signal_date"])
            or not _valid_date(rebalance["execution_date"])
            or rebalance["signal_date"] != expected_signal
            or rebalance["execution_date"] != expected_execution
            or not _SHA256_RE.fullmatch(str(rebalance["target_sha256"]))
            or not _SHA256_RE.fullmatch(str(rebalance["settings_sha256"]))
            or rebalance["execution_date"] <= prior_execution
            or not _decimal_string(rebalance["pre_trade_nav"], 4)
            or not _decimal_string(rebalance["cash_after"], 4)
        ):
            raise BaselineError("Rust rebalance trace is invalid")
        prior_execution = rebalance["execution_date"]
        cash_weight = rebalance["target_cash_weight_ppm"]
        target_fills = rebalance["target_fills"]
        if (
            isinstance(cash_weight, bool)
            or not isinstance(cash_weight, int)
            or not 0 <= cash_weight <= SCALE_PPM
            or not isinstance(target_fills, list)
            or len(target_fills) != 11
        ):
            raise BaselineError("Rust target fill trace is invalid")
        prior_instrument = ""
        target_sum = cash_weight
        for fill in target_fills:
            if not isinstance(fill, dict) or set(fill) != {
                "instrument_id",
                "target_weight_ppm",
                "target_quantity",
                "filled_quantity",
                "filled_market_value",
            }:
                raise BaselineError("Rust target fill trace is invalid")
            instrument = fill["instrument_id"]
            integers = (
                fill["target_weight_ppm"],
                fill["target_quantity"],
                fill["filled_quantity"],
            )
            if (
                not isinstance(instrument, str)
                or not _INSTRUMENT_RE.fullmatch(instrument)
                or instrument <= prior_instrument
                or any(isinstance(value, bool) or not isinstance(value, int) or value < 0 for value in integers)
                or fill["target_weight_ppm"] > SCALE_PPM
                or not _decimal_string(fill["filled_market_value"], 4)
            ):
                raise BaselineError("Rust target fill trace is invalid")
            prior_instrument = instrument
            target_sum += fill["target_weight_ppm"]
        if target_sum != SCALE_PPM:
            raise BaselineError("Rust target fill weights do not sum to one million")

        orders = rebalance["orders"]
        if not isinstance(orders, list):
            raise BaselineError("Rust order trace is invalid")
        for order in orders:
            if (
                not isinstance(order, dict)
                or set(order)
                != {
                    "instrument_id",
                    "side",
                    "requested_quantity",
                    "filled_quantity",
                    "unfilled_reason",
                }
                or not isinstance(order["instrument_id"], str)
                or not _INSTRUMENT_RE.fullmatch(order["instrument_id"])
                or order["side"] not in {"BUY", "SELL"}
                or any(
                    isinstance(order[name], bool)
                    or not isinstance(order[name], int)
                    or order[name] < 0
                    for name in ("requested_quantity", "filled_quantity")
                )
                or order["filled_quantity"] > order["requested_quantity"]
                or order["unfilled_reason"]
                not in {None, "INSUFFICIENT_COST_INCLUSIVE_BUDGET"}
            ):
                raise BaselineError("Rust order trace is invalid")


def _decimal_string(value: Any, places: int) -> bool:
    if not isinstance(value, str):
        return False
    try:
        number = Decimal(value)
    except Exception:
        return False
    return (
        number.is_finite()
        and "." in value
        and len(value.rsplit(".", 1)[1]) == places
        and value.lstrip("-").replace(".", "", 1).isdigit()
    )


def _report_summary(metrics: dict[str, Any]) -> dict[str, Any]:
    visible = {
        "period_return",
        "ending_nav",
        "ending_cash",
        "cumulative_costs",
        "maximum_drawdown",
        "period_turnover",
        "fill_count",
    }
    return {
        name: value
        for name, value in metrics.items()
        if name in visible
    }


def render_summary(result: dict[str, Any]) -> str:
    lines = [f"ETF11 기준 배분 · {result['source']}"]
    if result["source"] == "SYNTHETIC":
        lines.extend([
            "합성 가격 예시입니다. 실제 ETF 성과를 나타내지 않습니다.",
            "실자료 대조 해당 없음 (NOT_APPLICABLE)",
        ])
    else:
        lines.extend([
            "PRICE_RETURN_ONLY · vendor_snapshot=true · strict_pit=false",
            "실자료 기준 원장 대조 통과 · 현금배당 제외",
            "현재 종목을 과거에 적용한 선택 편향 · 당시 정보의 가용성 미확인",
        ])
    lines.append("편도 10bp는 매수·매도 각각 0.10%입니다. 비용에 따라 보유 수량도 달라집니다.")
    labels = {"exploration": "탐색", "evaluation": "평가"}
    strategies = {"equal_weight": "동일가중", "inverse_volatility": "역변동성"}
    for name, segment in result["segments"].items():
        lines.extend([
            "",
            f"{labels[name]} {segment['start']} ~ {segment['end']} · {segment['session_count']:,}거래일 · "
            f"리밸런싱 {segment['decision_count']}회 · 전략별 초기 자금 10,000,000원",
            "전략     | 편도 | 기간수익률 | 기말 순자산(원) | 누적비용(원) | 현금(원) | 최대낙폭 |   회전율",
        ])
        changes = []
        for strategy, label in strategies.items():
            profiles = segment["results"][strategy]
            gross = profiles["zero_cost_reference"]
            net = profiles["illustrative_10bp_per_side"]
            for cost, row in (("0bp", gross), ("10bp", net)):
                lines.append(
                    f"{label} | {cost:>4} | {Decimal(row['period_return']):>10.2%} | "
                    f"{Decimal(row['ending_nav']):>15,.0f} | {Decimal(row['cumulative_costs']):>12,.0f} | "
                    f"{Decimal(row['ending_cash']):>8,.0f} | {abs(Decimal(row['maximum_drawdown'])):>8.2%} | "
                    f"{Decimal(row['period_turnover']):>8.2%}"
                )
            delta = Decimal(net["period_return"]) - Decimal(gross["period_return"])
            changes.append(f"{label} {delta * 100:+.2f}%p")
        lines.append("수익률 차이(10bp−0bp) " + " · ".join(changes))
    return "\n".join(lines)


def main() -> None:
    try:
        _main()
    except (BaselineError, PanelError):
        raise
    except Exception:
        raise BaselineError("AQ-05A report failed safely") from None


def _main() -> None:
    panel_module = _panel_module()
    args = panel_module.report_args()
    if args.synthetic:
        if args.artifact_root is not None or args.segment is not None or args.output is not None:
            raise BaselineError("synthetic report arguments conflict")
        panel_data = panel_module.load_panel(None)
        segments = ("exploration", "evaluation")
        artifact_root = None
    else:
        if args.artifact_root is None or args.segment not in WINDOWS or args.output is None:
            raise BaselineError("real report arguments are incomplete")
        panel_data = panel_module.load_panel(args.artifact_root)
        segments = (args.segment,)
        artifact_root = args.artifact_root

    source = _source(panel_data)
    identity = _panel_identity(panel_data, source)
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "source": source,
        "pins": identity["pins"],
        "calendar_sha256": identity["calendar_sha256"],
        "ownership_scope": "OWNER_ONLY" if source == "OWNER_ONLY" else "SYNTHETIC",
        "return_method": "PRICE_RETURN_ONLY",
        "vendor_snapshot": source == "OWNER_ONLY",
        "strict_pit": False,
        "limitations": {
            "selection_bias": "fixed ETF11 universe; historical membership is not reconstructed",
            "dividends_excluded": True,
            "price_basis": "price-only; corporate cash distributions are not included",
        },
        "strategy_settings": {
            "official_inverse_volatility_version": "1.0.0",
            "research_target_version": "aq-research-target-identity-v1",
            "capital": "10000000.0000 KRW per segment",
            "signal_and_execution": "prior close signal, next approved session raw open",
            "equal_weight": "90900 ppm per ETF; cash is the 100 ppm residue",
            "inverse_volatility": "60-session annualized standard deviation; 300000 ppm cap; residual cash",
            "ledger": "v2 integer-share ledger with sell-before-buy, volume and fee checks",
        },
        "labels": {
            "strategies": STRATEGY_LABELS,
            "cost_profiles": COST_LABELS,
        },
        "segments": {},
        "parity_status": "NOT_APPLICABLE" if source == "SYNTHETIC" else "PASS",
    }
    for segment in segments:
        decision_pairs = decisions(panel_data, segment)
        results = replay(panel_data, segment, artifact_root)
        start, end, session_count, decision_count = WINDOWS[segment]
        report["segments"][segment] = {
            "start": start,
            "end": end,
            "session_count": session_count,
            "decision_count": decision_count,
            "parity_status": "NOT_APPLICABLE" if source == "SYNTHETIC" else "PASS",
            "results": {
                strategy: {
                    cost: _report_summary(metrics)
                    for cost, metrics in cost_results.items()
                }
                for strategy, cost_results in results.items()
            },
        }
    panel_module.write_report(args, report, render_summary=render_summary)


if __name__ == "__main__":
    try:
        main()
    except PanelError as error:
        print(report_error(error), file=sys.stderr)
        raise SystemExit(2) from None
    except BaselineError as error:
        print(f"baseline error: {error}", file=sys.stderr)
        raise SystemExit(2) from None

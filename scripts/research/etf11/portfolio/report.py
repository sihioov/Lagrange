"""AQ-05B optimizer and cost-aware replay report."""

from __future__ import annotations

import hashlib
import importlib
import json
import math
import statistics
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, ROUND_HALF_UP, localcontext
from pathlib import Path
from typing import Any

import clarabel
import numpy as np
import pandas as pd
import skfolio

import panel
from portfolio import baseline, optimize


SCHEMA = "aq-05b-optimizer-v1"
PRIMARY_HYPOTHESIS = (
    "After illustrative 10 bp per-side costs, minimum variance has lower annualized "
    "daily-return volatility than both fixed ETF11 equal weight and the existing "
    "60-session inverse-volatility baseline."
)
_PANEL_ERROR_CODES = frozenset(
    {
        "APPROVAL_REGISTRY_REJECTED",
        "ARTIFACT_APPROVAL",
        "ARTIFACT_REJECTED",
        "BINARY_NOT_VERIFIED",
        "CALENDAR_REJECTED",
        "CHILD_FAILED",
        "CHILD_OUTPUT_INVALID",
        "OUTPUT_PIPE_REJECTED",
        "PANEL_INVALID",
        "PREFIX_MISMATCH",
        "REPORT_ARGUMENTS",
        "REPORT_DIRECTORY_REJECTED",
        "REPORT_FILE_REJECTED",
        "REPORT_INVALID",
        "REPORT_PATH_REJECTED",
        "REPORT_WRITE_FAILED",
    }
)
_DECIMAL_ZERO = Decimal("0")


class ReportError(ValueError):
    """A bounded report consistency failure."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def build_report(
    panel_data: Any,
    segments: tuple[str, ...],
    artifact_root: Path | None,
) -> dict[str, Any]:
    """Build requested segment reports from one validated shared panel."""
    source = getattr(panel_data, "source", None)
    if (
        source not in {"SYNTHETIC", "OWNER_ONLY"}
        or len(segments) not in {1, 2}
        or len(set(segments)) != len(segments)
    ):
        raise ReportError("REPORT_INPUT_INVALID")
    if source == "SYNTHETIC" and artifact_root is not None:
        raise ReportError("REPORT_SOURCE_MISMATCH")
    if source == "OWNER_ONLY" and (artifact_root is None or len(segments) != 1):
        raise ReportError("REPORT_SOURCE_MISMATCH")

    pins = getattr(panel_data, "pins", None)
    calendar_sha256 = getattr(panel_data, "calendar_sha256", None)
    if not isinstance(pins, dict) or not isinstance(calendar_sha256, str):
        raise ReportError("REPORT_IDENTITY_INVALID")
    hashes = _experiment_hashes()
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "source": source,
        "ownership_scope": "OWNER_ONLY" if source == "OWNER_ONLY" else "SYNTHETIC",
        "return_method": "PRICE_RETURN_ONLY",
        "vendor_snapshot": source == "OWNER_ONLY",
        "strict_pit": False,
        "pins": dict(sorted(pins.items())),
        "calendar_sha256": calendar_sha256,
        "hypothesis": PRIMARY_HYPOTHESIS,
        "primary_strategy": "min_variance",
        "benchmarks": ["equal_weight", "inverse_volatility"],
        "annualization_sessions": 252,
        "strategy_labels": dict(baseline.STRATEGY_LABELS),
        "cost_labels": dict(baseline.COST_LABELS),
        "settings": optimize.settings(),
        "hashes": hashes,
        "environment": {
            "python": ".".join(map(str, sys.version_info[:3])),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "skfolio": skfolio.__version__,
            "clarabel": clarabel.__version__,
        },
        "limitations": {
            "historical_membership": "fixed ETF11 universe; historical membership is not reconstructed",
            "dividends": "excluded; price-only returns",
            "point_in_time": "strict point-in-time availability is not established",
            "vendor_snapshot": source == "OWNER_ONLY",
            "interpretation": "lower volatility is not highest return or product adoption",
        },
        "segments": {},
    }
    for segment in segments:
        if segment not in baseline.WINDOWS:
            raise ReportError("SEGMENT_INVALID")
        pairs = baseline.decisions(panel_data, segment)
        fitted = optimize.optimize_segment(panel_data, pairs)
        targets: dict[str, list[list[int]]] = {}
        for strategy in optimize.STRATEGIES:
            path = optimize.targets_for_strategy(fitted, strategy)
            if path is not None:
                targets[strategy] = path
        results = baseline.replay(
            panel_data,
            segment,
            artifact_root,
            extra_targets=targets or None,
        )
        report["segments"][segment] = _segment_report(segment, pairs, fitted, targets, results)
    return report


def summarize_metrics(metrics: dict[str, Any]) -> dict[str, Any]:
    """Reduce exact ledger metrics and trace to a compact report row."""
    return _summarize_metrics(metrics)[0]


def _summarize_metrics(metrics: dict[str, Any]) -> tuple[dict[str, Any], Decimal | None]:
    daily = metrics.get("daily_returns")
    if not isinstance(daily, list) or not daily:
        raise ReportError("LEDGER_RETURNS_INVALID")
    decimal_values: list[Decimal] = []
    year_values: dict[str, list[Decimal]] = defaultdict(list)
    for row in daily:
        if (
            not isinstance(row, dict)
            or set(row) != {"session_date", "value"}
            or not isinstance(row.get("session_date"), str)
            or len(row["session_date"]) != 10
            or not isinstance(row.get("value"), str)
        ):
            raise ReportError("LEDGER_RETURNS_INVALID")
        try:
            decimal_value = Decimal(row["value"])
            float_value = float(decimal_value)
        except (InvalidOperation, ValueError, OverflowError):
            raise ReportError("LEDGER_RETURNS_INVALID") from None
        if not decimal_value.is_finite() or decimal_value < -1 or not math.isfinite(float_value):
            raise ReportError("LEDGER_RETURNS_INVALID")
        decimal_values.append(decimal_value)
        year_values[row["session_date"][:4]].append(decimal_value)

    volatility: str | None = None
    sharpe: str | None = None
    sharpe_status = "AVAILABLE"
    sample_std: Decimal | None = None
    if len(decimal_values) < 2:
        sharpe_status = "UNAVAILABLE_TOO_FEW_OBSERVATIONS"
    else:
        sample_std = statistics.stdev(decimal_values)
        sample_std_float = float(sample_std)
        if not sample_std.is_finite() or not math.isfinite(sample_std_float):
            raise ReportError("LEDGER_RETURNS_INVALID")
        volatility = _float_string(sample_std_float * math.sqrt(252.0))
        if sample_std == _DECIMAL_ZERO:
            sharpe_status = "UNAVAILABLE_ZERO_SAMPLE_STD"
        else:
            mean_return = statistics.mean(decimal_values)
            sharpe = _float_string(float(mean_return / sample_std) * math.sqrt(252.0))

    trace = metrics.get("rebalance_trace")
    trace_summary, identities = _trace_summary(trace)
    result: dict[str, Any] = {
        "period_return": metrics["period_return"],
        "annualized_volatility": volatility,
        "annualized_sharpe": sharpe,
        "sharpe_status": sharpe_status,
        "maximum_drawdown_positive": _decimal_abs_string(metrics["maximum_drawdown"], 12),
        "period_turnover": metrics["period_turnover"],
        "ending_nav": metrics["ending_nav"],
        "ending_cash": metrics["ending_cash"],
        "cumulative_costs": metrics["cumulative_costs"],
        "buy_notional": metrics["buy_notional"],
        "sell_notional": metrics["sell_notional"],
        "fill_count": metrics["fill_count"],
        "yearly_period_returns": _yearly_returns(year_values),
        **trace_summary,
        "ledger_target_identity_by_decision": identities,
    }
    return result, sample_std


def render_summary(result: dict[str, Any]) -> str:
    """Render a compact Korean summary, separate from the machine JSON writer."""
    segments = result.get("segments")
    if (
        not isinstance(segments, dict)
        or len(segments) not in {1, 2}
        or result.get("source") not in {"SYNTHETIC", "OWNER_ONLY"}
        or any(not isinstance(segment, dict) for segment in segments.values())
    ):
        return "ETF11 최적화 연구 요약\n보고서 산출 불가"
    lines = ["## ETF11 최적화 연구 요약"]
    if result.get("source") == "SYNTHETIC":
        lines.append("자료 유형 SYNTHETIC, 합성 검증은 실제 ETF 성과를 입증하지 않음")
    else:
        lines.append("자료 유형 OWNER_ONLY, PRICE_RETURN_ONLY, vendor_snapshot=true, strict_pit=false")
        lines.append("한계 현재 ETF11의 과거 소급 선택 편향과 현금 배당 제외")
    for name, segment in segments.items():
        lines.append(
            f"{_segment_label(name)} {segment.get('start', '산출 불가')}~{segment.get('end', '산출 불가')}, "
            f"{segment.get('session_count', '산출 불가')}거래일, 리밸런싱 {segment.get('decision_count', '산출 불가')}회"
        )
        diagnostics = segment.get("optimizer_diagnostics", {})
        fit_text = []
        for strategy in optimize.STRATEGIES:
            value = diagnostics.get(strategy, {})
            fit_text.append(
                f"{_strategy_label(strategy)} {value.get('fit_calls', 0)}/{value.get('failure_count', 0)}"
            )
        lines.append("최적화 호출/실패 " + ", ".join(fit_text))
        lines.append("| 배분 | 연율 변동성 편도 10bp(0.10%) | 기간 수익률 | 최대낙폭 | 비용 | 회전율 | 종료 현금 | 무비용 연율 변동성 |")
        lines.append("|---|---|---|---|---|---|---|---|")
        strategies = segment.get("strategies", {})
        for strategy in ("equal_weight", "inverse_volatility", *optimize.STRATEGIES):
            value = strategies.get(strategy, {})
            costs = value.get("cost_profiles", {})
            net = costs.get("illustrative_10bp_per_side")
            zero = costs.get("zero_cost_reference")
            values = (
                _percent(net.get("annualized_volatility"), 3) if isinstance(net, dict) else None,
                _percent(net.get("period_return"), 2) if isinstance(net, dict) else None,
                _percent(net.get("maximum_drawdown_positive"), 3) if isinstance(net, dict) else None,
                _krw(net.get("cumulative_costs")) if isinstance(net, dict) else None,
                _percent(net.get("period_turnover"), 2) if isinstance(net, dict) else None,
                _krw(net.get("ending_cash")) if isinstance(net, dict) else None,
                _percent(zero.get("annualized_volatility"), 3) if isinstance(zero, dict) else None,
            )
            cells = [str(value) if value is not None else "산출 불가" for value in values]
            lines.append("| " + _strategy_label(strategy) + " | " + " | ".join(cells) + " |")
        primary_text = {
            "SUPPORTED_FOR_PERIOD": "최소분산의 연율 변동성이 두 기준보다 모두 낮았습니다.",
            "NOT_SUPPORTED_FOR_PERIOD": "최소분산의 연율 변동성이 두 기준보다 모두 낮지는 않았습니다.",
            "NOT_ASSESSABLE": "주가설은 산출 불가입니다.",
        }.get(segment.get("primary_hypothesis_result"), "주가설은 산출 불가입니다.")
        lines.append(primary_text)
    return "\n".join(lines)


def _segment_report(
    segment: str,
    pairs: list[tuple[str, str]],
    fitted: optimize.SegmentFits,
    targets: dict[str, list[list[int]]],
    results: dict[str, dict[str, dict[str, Any]]],
) -> dict[str, Any]:
    start, end, session_count, decision_count = baseline.WINDOWS[segment]
    expected_results = {"equal_weight", "inverse_volatility", *targets}
    if set(results) != expected_results or len(pairs) != decision_count:
        raise ReportError("LEDGER_STRATEGY_SET_INVALID")

    strategies: dict[str, Any] = {}
    net_sample_stds: dict[str, Decimal | None] = {}
    for strategy in ("equal_weight", "inverse_volatility", *optimize.STRATEGIES):
        method_results = results.get(strategy)
        outcomes = [decision.outcomes[strategy] for decision in fitted.decisions] if strategy in optimize.STRATEGIES else []
        available = strategy not in optimize.STRATEGIES or len(outcomes) == len(pairs) and all(
            outcome.status == "OPTIMAL" for outcome in outcomes
        )
        if strategy in optimize.STRATEGIES and available != (strategy in results):
            raise ReportError("OPTIMIZER_REPLAY_AVAILABILITY_MISMATCH")

        cost_summaries: dict[str, Any] = {}
        identity_by_cost: dict[str, list[dict[str, str]]] = {}
        if method_results is not None:
            if set(method_results) != set(baseline.COST_LABELS):
                raise ReportError("LEDGER_COST_SET_INVALID")
            for cost in sorted(method_results):
                summary, sample_std = _summarize_metrics(method_results[cost])
                if cost == "illustrative_10bp_per_side":
                    net_sample_stds[strategy] = sample_std
                identity_by_cost[cost] = summary.pop("ledger_target_identity_by_decision")
                cost_summaries[cost] = summary
            identity_values = list(identity_by_cost.values())
            if not identity_values or any(value != identity_values[0] for value in identity_values[1:]):
                raise ReportError("COST_TARGET_REUSE_MISMATCH")
            if len(identity_values[0]) != decision_count:
                raise ReportError("LEDGER_TARGET_IDENTITY_COUNT_INVALID")
            if strategy in optimize.STRATEGIES:
                expected = targets[strategy]
                for cost in method_results:
                    _check_optimizer_trace(method_results[cost]["rebalance_trace"], pairs, expected)

        strategies[strategy] = {
            "status": "BASELINE" if strategy not in optimize.STRATEGIES else "AVAILABLE" if available else "UNAVAILABLE",
            "cost_profiles": cost_summaries,
            "ledger_target_identity_by_decision": next(iter(identity_by_cost.values()), []),
            "cost_target_reuse_verified": bool(identity_by_cost),
        }

    for strategy in optimize.STRATEGIES:
        strategies[strategy]["optimizer_diagnostics"] = _method_diagnostics(fitted, strategy)

    primary_result = _primary_hypothesis_result(
        net_sample_stds.get("min_variance"),
        [net_sample_stds.get(name) for name in ("equal_weight", "inverse_volatility")],
    )
    decisions = []
    for fitted_decision, (signal, execution) in zip(fitted.decisions, pairs, strict=True):
        if fitted_decision.signal_date != signal or fitted_decision.execution_date != execution:
            raise ReportError("DECISION_SCHEDULE_MISMATCH")
        if fitted_decision.window_end != signal:
            raise ReportError("WINDOW_END_MISMATCH")
        decisions.append(
            {
                "signal_date": signal,
                "execution_date": execution,
                "price_window_start_date": fitted_decision.window_start,
                "return_window_start_date": fitted_decision.return_start,
                "fit_last_row_date": fitted_decision.window_end,
                "fit_last_row_matches_signal": True,
                "covariance_rank": fitted_decision.covariance_rank,
                "covariance_min_eigenvalue": _optional_float_string(
                    fitted_decision.covariance_min_eigenvalue
                ),
                "covariance_error": fitted_decision.covariance_error,
                "method_status": {
                    name: {
                        "status": fitted_decision.outcomes[name].status,
                        "solver_status": fitted_decision.outcomes[name].solver_status,
                        "error_code": fitted_decision.outcomes[name].error_code,
                        "cap_hit_count": fitted_decision.outcomes[name].cap_hit_count,
                    }
                    for name in optimize.STRATEGIES
                },
            }
        )
    covariance_ranks = [decision.covariance_rank for decision in fitted.decisions]
    positive_definite = sum(decision.covariance_error is None for decision in fitted.decisions)
    return {
        "start": start,
        "end": end,
        "session_count": session_count,
        "decision_count": decision_count,
        "fit_calls": sum(fitted.fit_calls.values()),
        "fit_calls_by_strategy": dict(fitted.fit_calls),
        "covariance_diagnostics": {
            "estimator": "sample covariance, ddof=1, nearest=False",
            "positive_definite_decision_count": positive_definite,
            "rank_min": min(covariance_ranks),
            "rank_max": max(covariance_ranks),
        },
        "decisions": decisions,
        "optimizer_diagnostics": {
            name: strategies[name]["optimizer_diagnostics"] for name in optimize.STRATEGIES
        },
        "strategies": strategies,
        "primary_hypothesis_result": primary_result,
    }


def _primary_hypothesis_result(
    min_variance_std: Decimal | None,
    benchmark_stds: list[Decimal | None],
) -> str:
    if min_variance_std is None or len(benchmark_stds) != 2 or any(value is None for value in benchmark_stds):
        return "NOT_ASSESSABLE"
    return (
        "SUPPORTED_FOR_PERIOD"
        if all(min_variance_std < value for value in benchmark_stds if value is not None)
        else "NOT_SUPPORTED_FOR_PERIOD"
    )


def _method_diagnostics(fitted: optimize.SegmentFits, strategy: str) -> dict[str, Any]:
    outcomes = [decision.outcomes[strategy] for decision in fitted.decisions]
    failures = [
        {"signal_date": decision.signal_date, "error_code": decision.outcomes[strategy].error_code}
        for decision in fitted.decisions
        if decision.outcomes[strategy].status != "OPTIMAL"
    ]
    optimal = [outcome for outcome in outcomes if outcome.status == "OPTIMAL"]
    status_counts: dict[str, int] = defaultdict(int)
    for outcome in outcomes:
        if outcome.solver_status is not None:
            status_counts[outcome.solver_status] += 1
    diagnostic: dict[str, Any] = {
        "fit_calls": fitted.fit_calls[strategy],
        "optimal_decision_count": len(optimal),
        "failure_count": len(failures),
        "failure_decisions": failures,
        "solver_status_counts": dict(sorted(status_counts.items())),
        "cap_hit_asset_count": sum(outcome.cap_hit_count for outcome in optimal),
        "cap_hit_decision_count": sum(outcome.cap_hit_count > 0 for outcome in optimal),
    }
    if not failures and optimal:
        target_means = [
            sum(outcome.weights_ppm[index] for outcome in optimal if outcome.weights_ppm is not None)
            / len(optimal)
            for index in range(len(fitted.symbols))
        ]
        contribution_means = [
            sum(
                outcome.variance_contributions[index]
                for outcome in optimal
                if outcome.variance_contributions is not None
            )
            / len(optimal)
            for index in range(len(fitted.symbols))
        ]
        diagnostic["mean_target_weight_ppm_by_symbol"] = {
            symbol: f"{target_means[index]:.3f}" for index, symbol in enumerate(fitted.symbols)
        }
        diagnostic["mean_variance_contribution_by_symbol"] = {
            symbol: _float_string(contribution_means[index])
            for index, symbol in enumerate(fitted.symbols)
        }
    return diagnostic


def _check_optimizer_trace(
    trace: Any,
    pairs: list[tuple[str, str]],
    targets: list[list[int]],
) -> None:
    if not isinstance(trace, list) or len(trace) != len(pairs) or len(targets) != len(pairs):
        raise ReportError("LEDGER_TRACE_INVALID")
    for rebalance, (signal, execution), expected_weights in zip(trace, pairs, targets, strict=True):
        fills = rebalance.get("target_fills") if isinstance(rebalance, dict) else None
        if not isinstance(fills, list) or len(fills) != len(expected_weights):
            raise ReportError("LEDGER_TRACE_INVALID")
        observed = [fill.get("target_weight_ppm") for fill in fills if isinstance(fill, dict)]
        expected_cash = optimize.SCALE_PPM - sum(expected_weights)
        if (
            rebalance.get("signal_date") != signal
            or rebalance.get("execution_date") != execution
            or len(observed) != len(expected_weights)
            or observed != expected_weights
            or rebalance.get("target_cash_weight_ppm") != expected_cash
        ):
            raise ReportError("LEDGER_TARGET_MISMATCH")


def _trace_summary(trace: Any) -> tuple[dict[str, Any], list[dict[str, str]]]:
    if not isinstance(trace, list) or not trace:
        raise ReportError("LEDGER_TRACE_INVALID")
    quantity_gap_total = 0
    quantity_gap_max = 0
    value_gap_total = _DECIMAL_ZERO
    value_gap_max = _DECIMAL_ZERO
    unfilled_orders = 0
    unfilled_decisions = 0
    identities: list[dict[str, str]] = []
    prior_execution = ""
    settings_values: set[str] = set()
    with localcontext() as context:
        context.prec = 50
        for rebalance in trace:
            if not isinstance(rebalance, dict):
                raise ReportError("LEDGER_TRACE_INVALID")
            signal = rebalance.get("signal_date")
            execution = rebalance.get("execution_date")
            target_hash = rebalance.get("target_sha256")
            settings_hash = rebalance.get("settings_sha256")
            if (
                not isinstance(signal, str)
                or not isinstance(execution, str)
                or not _valid_date(signal)
                or not _valid_date(execution)
                or execution <= prior_execution
                or not _valid_hash(target_hash)
                or not _valid_hash(settings_hash)
            ):
                raise ReportError("LEDGER_TRACE_INVALID")
            prior_execution = execution
            settings_values.add(settings_hash)
            identities.append(
                {
                    "signal_date": signal,
                    "execution_date": execution,
                    "target_sha256": target_hash,
                    "settings_sha256": settings_hash,
                }
            )
            try:
                pre_trade_nav = Decimal(rebalance["pre_trade_nav"])
                fills = rebalance["target_fills"]
                orders = rebalance["orders"]
                if not isinstance(fills, list) or not isinstance(orders, list):
                    raise InvalidOperation
                for fill in fills:
                    target_quantity = fill["target_quantity"]
                    filled_quantity = fill["filled_quantity"]
                    if (
                        isinstance(target_quantity, bool)
                        or not isinstance(target_quantity, int)
                        or isinstance(filled_quantity, bool)
                        or not isinstance(filled_quantity, int)
                    ):
                        raise InvalidOperation
                    quantity_gap = abs(target_quantity - filled_quantity)
                    quantity_gap_total += quantity_gap
                    quantity_gap_max = max(quantity_gap_max, quantity_gap)
                    target_value = pre_trade_nav * Decimal(fill["target_weight_ppm"]) / Decimal(
                        optimize.SCALE_PPM
                    )
                    filled_value = Decimal(fill["filled_market_value"])
                    value_gap = abs(target_value - filled_value)
                    value_gap_total += value_gap
                    value_gap_max = max(value_gap_max, value_gap)
                decision_has_unfilled = False
                for order in orders:
                    if order.get("unfilled_reason") is not None:
                        unfilled_orders += 1
                        decision_has_unfilled = True
                unfilled_decisions += decision_has_unfilled
            except (KeyError, InvalidOperation, TypeError, ValueError):
                raise ReportError("LEDGER_TRACE_INVALID") from None
    if len(settings_values) != 1:
        raise ReportError("LEDGER_SETTINGS_IDENTITY_MISMATCH")
    return (
        {
            "rebalance_count": len(trace),
            "gross_quantity_gap_shares": quantity_gap_total,
            "max_single_position_quantity_gap_shares": quantity_gap_max,
            "gross_target_market_value_deviation": _money_string(value_gap_total),
            "max_target_market_value_deviation": _money_string(value_gap_max),
            "unfilled_order_count": unfilled_orders,
            "unfilled_decision_count": unfilled_decisions,
            "final_rebalance_cash_after": trace[-1]["cash_after"],
        },
        identities,
    )


def _yearly_returns(values: dict[str, list[Decimal]]) -> dict[str, str]:
    result: dict[str, str] = {}
    with localcontext() as context:
        context.prec = 50
        for year in sorted(values):
            nav = Decimal(1)
            for daily_return in values[year]:
                nav *= Decimal(1) + daily_return
            result[year] = _decimal_string(nav - Decimal(1), 12)
    return result


def _experiment_hashes() -> dict[str, str]:
    package = Path(__file__).resolve().parent
    try:
        pyproject = (package / "pyproject.toml").read_bytes()
        lock = (package / "uv.lock").read_bytes()
        modules = [
            importlib.import_module("panel"),
            importlib.import_module("portfolio.baseline"),
            optimize,
        ]
        code_hash = hashlib.sha256()
        code_paths = [
            (module.__name__, Path(module.__file__))
            for module in modules
        ]
        code_paths.append(("portfolio.report", Path(__file__).resolve()))
        code_paths.append(("portfolio.check_report", package / "check_report.py"))
        for module_name, module_path in sorted(code_paths, key=lambda value: value[0]):
            code_hash.update(module_name.encode("utf-8") + b"\0")
            code_hash.update(module_path.name.encode("utf-8") + b"\0")
            code_hash.update(module_path.read_bytes())
    except (AttributeError, OSError, TypeError):
        raise ReportError("EXPERIMENT_HASH_UNAVAILABLE") from None
    config_payload = _canonical_json(optimize.settings()).encode("utf-8")
    hypothesis_payload = PRIMARY_HYPOTHESIS.encode("utf-8")
    return {
        "implementation_sha256": "sha256:" + code_hash.hexdigest(),
        "project_sha256": "sha256:" + hashlib.sha256(pyproject).hexdigest(),
        "uv_lock_sha256": "sha256:" + hashlib.sha256(lock).hexdigest(),
        "configuration_sha256": "sha256:" + hashlib.sha256(config_payload).hexdigest(),
        "hypothesis_sha256": "sha256:" + hashlib.sha256(hypothesis_payload).hexdigest(),
    }


def _float_string(value: float) -> str:
    if not math.isfinite(value):
        raise ReportError("REPORT_NUMBER_INVALID")
    return f"{value:.12f}"


def _percent(value: Any, places: int) -> str | None:
    if value is None:
        return None
    try:
        number = Decimal(value) * Decimal(100)
    except (InvalidOperation, TypeError, ValueError):
        raise ReportError("REPORT_NUMBER_INVALID") from None
    if not number.is_finite():
        raise ReportError("REPORT_NUMBER_INVALID")
    return f"{number:.{places}f}%"


def _krw(value: Any) -> str | None:
    if value is None:
        return None
    try:
        number = Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        raise ReportError("REPORT_NUMBER_INVALID") from None
    if not number.is_finite():
        raise ReportError("REPORT_NUMBER_INVALID")
    return f"{int(number):,}원"


def _optional_float_string(value: float | None) -> str | None:
    return _float_string(value) if value is not None else None


def _decimal_string(value: Decimal, places: int) -> str:
    quantum = Decimal(1).scaleb(-places)
    try:
        return format(value.quantize(quantum, rounding=ROUND_HALF_EVEN), f".{places}f")
    except InvalidOperation:
        raise ReportError("REPORT_NUMBER_INVALID") from None


def _decimal_abs_string(value: Any, places: int) -> str:
    try:
        number = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise ReportError("LEDGER_METRIC_INVALID") from None
    if not number.is_finite():
        raise ReportError("LEDGER_METRIC_INVALID")
    return _decimal_string(abs(number), places)


def _money_string(value: Decimal) -> str:
    return _decimal_string(value, 4)


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _valid_hash(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 71 and value.startswith("sha256:") and all(
        char in "0123456789abcdef" for char in value[7:]
    )


def _valid_date(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _segment_label(segment: str) -> str:
    return {"exploration": "탐색", "evaluation": "평가"}.get(segment, "구간")


def _strategy_label(strategy: str) -> str:
    return {
        "equal_weight": "동일가중",
        "inverse_volatility": "역변동성",
        "min_variance": "최소분산",
        "max_sharpe": "최대 샤프",
        "risk_budget": "동일 위험예산",
    }.get(strategy, "산출 불가")


def _safe_error_code(error: Any) -> str:
    code = getattr(error, "code", None)
    return code if isinstance(code, str) and code in _PANEL_ERROR_CODES else "PANEL_FAILURE"


def main(argv: list[str] | None = None) -> int:
    try:
        args = panel.report_args(argv)
        if args.synthetic:
            panel_data = panel.load_panel(None)
            segments = ("exploration", "evaluation")
            artifact_root = None
        else:
            if args.artifact_root is None or args.segment not in baseline.WINDOWS or args.output is None:
                raise ReportError("REPORT_ARGUMENTS_INVALID")
            panel_data = panel.load_panel(args.artifact_root)
            segments = (args.segment,)
            artifact_root = args.artifact_root
        result = build_report(panel_data, segments, artifact_root)
        panel.write_report(args, result, render_summary=render_summary)
        return 0
    except panel.PanelError as error:
        print(panel.report_error(panel.PanelError(_safe_error_code(error))), file=sys.stderr)
    except Exception:
        print("AQ-05B report failed safely", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

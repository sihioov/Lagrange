"""Leakage-safe, capped ETF11 optimizations for the AQ-05B study."""

from __future__ import annotations

import importlib
import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Callable

import numpy as np
import pandas as pd
from skfolio import RiskMeasure
from skfolio.moments import EmpiricalCovariance
from skfolio.optimization import MeanRisk, ObjectiveFunction, RiskBudgeting
from skfolio.prior import EmpiricalPrior


CAP = 0.30
CAP_PPM = 300_000
SCALE_PPM = 1_000_000
WEIGHT_TOLERANCE = 1e-6
OBSERVATION_COUNT = 252
PRICE_COUNT = OBSERVATION_COUNT + 1
STRATEGIES = ("min_variance", "max_sharpe", "risk_budget")
SOLVER = "CLARABEL"
SOLVER_TOLERANCE = 1e-6
_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_SOLVER_STATUSES = frozenset(
    {"optimal", "optimal_inaccurate", "infeasible", "infeasible_inaccurate", "unbounded", "unbounded_inaccurate"}
)


class OptimizationError(ValueError):
    """A stable, input-free optimizer failure code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class PriceHistory:
    dates: tuple[str, ...]
    symbols: tuple[str, ...]
    adjusted_closes: np.ndarray


@dataclass(frozen=True)
class WindowEstimate:
    signal_date: str
    price_start_date: str
    return_start_date: str
    end_date: str
    return_dates: tuple[str, ...]
    symbols: tuple[str, ...]
    returns: pd.DataFrame
    mean: np.ndarray
    covariance: np.ndarray
    rank: int
    min_eigenvalue: float | None
    covariance_error: str | None


@dataclass(frozen=True)
class FitOutcome:
    status: str
    error_code: str | None
    solver_status: str | None
    weights_ppm: tuple[int, ...] | None
    variance_contributions: tuple[float, ...] | None
    cap_hit_count: int


@dataclass(frozen=True)
class DecisionFit:
    signal_date: str
    execution_date: str
    window_start: str
    return_start: str
    window_end: str
    covariance_rank: int
    covariance_min_eigenvalue: float | None
    covariance_error: str | None
    outcomes: dict[str, FitOutcome]


@dataclass(frozen=True)
class SegmentFits:
    symbols: tuple[str, ...]
    decisions: tuple[DecisionFit, ...]
    fit_calls: dict[str, int]


@dataclass(frozen=True)
class MethodSpec:
    factory: Callable[..., Any]
    options: dict[str, Any]
    requires_positive_expected_return: bool = False


METHODS = {
    "min_variance": MethodSpec(
        MeanRisk,
        {"objective_function": ObjectiveFunction.MINIMIZE_RISK, "risk_measure": RiskMeasure.VARIANCE},
    ),
    "max_sharpe": MethodSpec(
        MeanRisk,
        {
            "objective_function": ObjectiveFunction.MAXIMIZE_RATIO,
            "risk_measure": RiskMeasure.STANDARD_DEVIATION,
            "risk_free_rate": 0.0,
        },
        requires_positive_expected_return=True,
    ),
    "risk_budget": MethodSpec(
        RiskBudgeting,
        {"risk_measure": RiskMeasure.VARIANCE},
    ),
}


def settings() -> dict[str, Any]:
    """Return the fixed AQ-05B configuration used for hashing and reporting."""
    return {
        "price_observations": PRICE_COUNT,
        "simple_return_observations": OBSERVATION_COUNT,
        "window_end": "signal_date_inclusive",
        "mean": "daily_arithmetic",
        "covariance": {"estimator": "EmpiricalCovariance", "ddof": 1, "nearest": False},
        "objective": {
            "min_variance": "minimum_sample_variance",
            "max_sharpe": "maximum_daily_mean_over_sample_standard_deviation",
            "risk_budget": "equal_1_over_11_variance_budget",
            "risk_free_rate": 0.0,
        },
        "max_sharpe_gate": "maximum feasible sample daily return under the cap must be positive",
        "constraints": {"minimum_weight": 0.0, "maximum_weight": CAP, "budget": 1.0},
        "pre_fit_covariance_checks": ["finite", "symmetric", "full_rank", "positive_definite"],
        "fitted_moment_tolerance": {"relative": 1e-10, "absolute": 1e-14},
        "risk_contribution": "relative variance contribution from quantized target weights",
        "solver": SOLVER,
        "solver_parameters": "pinned skfolio and CLARABEL defaults",
        "solver_status_required": "optimal",
        "weight_tolerance": SOLVER_TOLERANCE,
        "target_quantization": "100 ppm, decimal half-even",
        "excess_correction": "reverse ascending instrument_id, repeated 100 ppm passes",
        "post_quantization_cap_ppm": CAP_PPM,
    }


def price_history(panel: Any) -> PriceHistory:
    """Narrow a validated shared panel to ordered prices without future fields."""
    rows = getattr(panel, "rows", None)
    if not isinstance(rows, tuple) or not rows:
        raise OptimizationError("PANEL_INVALID")
    symbols = _expected_symbols()

    dates: list[str] = []
    closes: list[list[float]] = []
    prior_key: tuple[str, str] | None = None
    for row in rows:
        session = getattr(row, "session_date", None)
        symbol = getattr(row, "instrument_id", None)
        key = (session, symbol)
        if (
            not isinstance(session, str)
            or not _valid_date(session)
            or not isinstance(symbol, str)
            or prior_key is not None and key <= prior_key
        ):
            raise OptimizationError("PANEL_INVALID")
        prior_key = key
        if symbol not in symbols:
            raise OptimizationError("PANEL_INVALID")
        try:
            price = float(getattr(row, "adjusted_close"))
        except (TypeError, ValueError, OverflowError):
            raise OptimizationError("PANEL_INVALID") from None
        if not math.isfinite(price) or price <= 0.0:
            raise OptimizationError("PANEL_INVALID")

        if not dates or dates[-1] != session:
            dates.append(session)
            closes.append([])
            price_by_symbol = {}
        if symbol in price_by_symbol:
            raise OptimizationError("PANEL_INVALID")
        price_by_symbol[symbol] = price
        closes[-1].append(price)
        if len(price_by_symbol) == len(symbols):
            closes[-1] = [price_by_symbol[s] for s in symbols]
            price_by_symbol = {}
    if not dates or len(closes) != len(dates) or any(len(day) != len(symbols) for day in closes):
        raise OptimizationError("PANEL_INVALID")
    return PriceHistory(tuple(dates), symbols, np.asarray(closes, dtype=np.float64))


def estimate_window(history: PriceHistory, signal_date: str) -> WindowEstimate:
    """Build the 252 simple returns ending at the decision's close."""
    if not _valid_date(signal_date):
        raise OptimizationError("SIGNAL_DATE_INVALID")
    try:
        end = history.dates.index(signal_date)
    except ValueError:
        raise OptimizationError("SIGNAL_DATE_NOT_IN_PANEL") from None
    start = end - OBSERVATION_COUNT
    if start < 0:
        raise OptimizationError("INSUFFICIENT_HISTORY")
    prices = history.adjusted_closes[start : end + 1]
    dates = history.dates[start : end + 1]
    if prices.shape != (PRICE_COUNT, len(history.symbols)) or dates[-1] != signal_date:
        raise OptimizationError("WINDOW_INVALID")

    values = prices[1:] / prices[:-1] - 1.0
    if values.shape != (OBSERVATION_COUNT, len(history.symbols)) or not np.isfinite(values).all():
        raise OptimizationError("RETURNS_INVALID")
    mean = np.mean(values, axis=0)
    covariance = np.cov(values, rowvar=False, ddof=1)
    rank = int(np.linalg.matrix_rank(covariance)) if np.isfinite(covariance).all() else 0
    covariance_error: str | None = None
    min_eigenvalue: float | None = None
    if not np.isfinite(mean).all() or not np.isfinite(covariance).all():
        covariance_error = "COVARIANCE_NONFINITE"
    elif not np.allclose(covariance, covariance.T, rtol=0.0, atol=1e-12):
        covariance_error = "COVARIANCE_NOT_SYMMETRIC"
    elif rank != len(history.symbols):
        covariance_error = "COVARIANCE_RANK_DEFICIENT"
    else:
        try:
            min_eigenvalue = float(np.linalg.eigvalsh(covariance)[0])
            np.linalg.cholesky(covariance)
        except np.linalg.LinAlgError:
            covariance_error = "COVARIANCE_NOT_POSITIVE_DEFINITE"
        if covariance_error is None and (not math.isfinite(min_eigenvalue) or min_eigenvalue <= 0.0):
            covariance_error = "COVARIANCE_NOT_POSITIVE_DEFINITE"

    frame = pd.DataFrame(values, index=dates[1:], columns=history.symbols)
    return WindowEstimate(
        signal_date=signal_date,
        price_start_date=dates[0],
        return_start_date=dates[1],
        end_date=dates[-1],
        return_dates=tuple(dates[1:]),
        symbols=history.symbols,
        returns=frame,
        mean=mean,
        covariance=covariance,
        rank=rank,
        min_eigenvalue=min_eigenvalue,
        covariance_error=covariance_error,
    )


def fit_window(estimate: WindowEstimate) -> tuple[dict[str, FitOutcome], dict[str, int]]:
    """Fit each fixed strategy once, or return a classified failure per method."""
    if estimate.end_date != estimate.signal_date or len(estimate.return_dates) != OBSERVATION_COUNT:
        raise OptimizationError("WINDOW_END_MISMATCH")
    symbols = tuple(sorted(estimate.symbols))
    if symbols != _expected_symbols():
        raise OptimizationError("RETURNS_INVALID")
    order = [estimate.symbols.index(symbol) for symbol in symbols]
    mean = np.asarray(estimate.mean, dtype=np.float64).reshape(-1)[order]
    covariance = np.asarray(estimate.covariance, dtype=np.float64)[np.ix_(order, order)]
    returns = _canonical_returns(estimate.returns, estimate.signal_date, symbols)
    outcomes: dict[str, FitOutcome] = {}
    calls = {name: 0 for name in STRATEGIES}
    for name in STRATEGIES:
        if estimate.covariance_error is not None:
            outcomes[name] = _failed(estimate.covariance_error)
            continue
        spec = METHODS[name]
        if spec.requires_positive_expected_return and _maximum_expected_return(mean) <= 0.0:
            outcomes[name] = _failed("NO_POSITIVE_EXCESS_RETURN")
            continue
        calls[name] += 1
        try:
            estimator = _estimator(spec)
            estimator.fit(returns)
            raw_status = str(estimator.problem_.status).lower()
        except Exception:
            outcomes[name] = _failed("SOLVER_FAILED")
            continue
        solver_status = raw_status if raw_status in _SOLVER_STATUSES else "unknown"
        if solver_status != "optimal":
            outcomes[name] = _failed("SOLVER_NOT_OPTIMAL", solver_status)
            continue
        try:
            distribution = estimator.prior_estimator_.return_distribution_
            fitted_mean = np.asarray(distribution.mu, dtype=np.float64).reshape(-1)
            fitted_covariance = np.asarray(distribution.covariance, dtype=np.float64)
        except Exception:
            outcomes[name] = _failed("MOMENTS_UNAVAILABLE", solver_status)
            continue
        if fitted_mean.shape != mean.shape or not np.allclose(
            fitted_mean, mean, rtol=1e-10, atol=1e-14
        ):
            outcomes[name] = _failed("MEAN_MISMATCH", solver_status)
            continue
        if fitted_covariance.shape != covariance.shape or not np.allclose(
            fitted_covariance, covariance, rtol=1e-10, atol=1e-14
        ):
            outcomes[name] = _failed("COVARIANCE_MISMATCH", solver_status)
            continue
        try:
            raw_weights = np.asarray(estimator.weights_, dtype=np.float64).reshape(-1)
        except Exception:
            outcomes[name] = _failed("WEIGHTS_UNAVAILABLE", solver_status)
            continue
        try:
            weights_ppm = weights_to_ppm(raw_weights, symbols)
        except OptimizationError as error:
            outcomes[name] = _failed(error.code, solver_status)
            continue
        target_weights = np.asarray(weights_ppm, dtype=np.float64) / SCALE_PPM
        portfolio_variance = float(target_weights @ covariance @ target_weights)
        if not math.isfinite(portfolio_variance) or portfolio_variance <= 0.0:
            outcomes[name] = _failed("PORTFOLIO_VARIANCE_INVALID", solver_status)
            continue
        contributions = target_weights * (covariance @ target_weights) / portfolio_variance
        if not np.isfinite(contributions).all():
            outcomes[name] = _failed("RISK_CONTRIBUTION_INVALID", solver_status)
            continue
        outcomes[name] = FitOutcome(
            status="OPTIMAL",
            error_code=None,
            solver_status=solver_status,
            weights_ppm=tuple(weights_ppm),
            variance_contributions=tuple(float(value) for value in contributions),
            cap_hit_count=int(
                np.count_nonzero(np.isclose(raw_weights, CAP, rtol=0.0, atol=WEIGHT_TOLERANCE))
            ),
        )
    return outcomes, calls


def optimize_segment(panel: Any, decision_pairs: list[tuple[str, str]]) -> SegmentFits:
    """Optimize every baseline decision using only its signal-date history."""
    if not isinstance(decision_pairs, list) or not decision_pairs:
        raise OptimizationError("DECISIONS_INVALID")
    history = price_history(panel)
    decision_results: list[DecisionFit] = []
    total_calls = {name: 0 for name in STRATEGIES}
    prior_signal = ""
    prior_execution = ""
    for signal_date, execution_date in decision_pairs:
        if (
            not _valid_date(signal_date)
            or not _valid_date(execution_date)
            or execution_date <= signal_date
            or signal_date <= prior_signal
            or execution_date <= prior_execution
        ):
            raise OptimizationError("DECISIONS_INVALID")
        estimate = estimate_window(history, signal_date)
        outcomes, calls = fit_window(estimate)
        for name in STRATEGIES:
            total_calls[name] += calls[name]
        decision_results.append(
            DecisionFit(
                signal_date=signal_date,
                execution_date=execution_date,
                window_start=estimate.price_start_date,
                return_start=estimate.return_start_date,
                window_end=estimate.end_date,
                covariance_rank=estimate.rank,
                covariance_min_eigenvalue=estimate.min_eigenvalue,
                covariance_error=estimate.covariance_error,
                outcomes=outcomes,
            )
        )
        prior_signal = signal_date
        prior_execution = execution_date
    return SegmentFits(history.symbols, tuple(decision_results), total_calls)


def targets_for_strategy(segment: SegmentFits, strategy: str) -> list[list[int]] | None:
    """Return the complete strategy path, never a partial fallback path."""
    if strategy not in STRATEGIES:
        raise OptimizationError("STRATEGY_INVALID")
    outcomes = [decision.outcomes[strategy] for decision in segment.decisions]
    if not outcomes or any(outcome.status != "OPTIMAL" or outcome.weights_ppm is None for outcome in outcomes):
        return None
    return [list(outcome.weights_ppm) for outcome in outcomes if outcome.weights_ppm is not None]


def weights_to_ppm(
    raw_weights: np.ndarray | list[float],
    symbols: tuple[str, ...],
    cap: float = CAP,
) -> list[int]:
    """Validate, quantize, and R4-correct solver weights without mutating input."""
    try:
        values = np.asarray(raw_weights, dtype=np.float64).reshape(-1)
    except (TypeError, ValueError, OverflowError):
        raise OptimizationError("WEIGHT_CONSTRAINT_VIOLATION") from None
    if (
        len(values) != len(symbols)
        or len(symbols) != 11
        or tuple(symbols) != _expected_symbols()
        or not np.isfinite(values).all()
        or not math.isfinite(cap)
        or cap <= 0.0
        or cap > 1.0
        or cap * len(symbols) < 1.0 - WEIGHT_TOLERANCE
        or float(np.sum(values)) < 1.0 - WEIGHT_TOLERANCE
        or float(np.sum(values)) > 1.0 + WEIGHT_TOLERANCE
        or np.any(values < -WEIGHT_TOLERANCE)
        or np.any(values > cap + WEIGHT_TOLERANCE)
    ):
        if math.isfinite(cap) and cap > 0.0 and len(symbols) == 11 and cap * len(symbols) < 1.0 - WEIGHT_TOLERANCE:
            raise OptimizationError("INFEASIBLE_CAP")
        raise OptimizationError("WEIGHT_CONSTRAINT_VIOLATION")
    clamped = np.clip(values, 0.0, cap)
    try:
        baseline = importlib.import_module("portfolio.baseline")
        rounded = [baseline._round_fraction_to_ppm(float(value)) for value in clamped]
        corrected = baseline._reverse_excess_correction(rounded)
    except Exception:
        raise OptimizationError("WEIGHT_ROUNDING_FAILED") from None
    cap_ppm = int(round(cap * SCALE_PPM))
    if (
        len(corrected) != len(symbols)
        or any(not isinstance(value, int) or value < 0 or value > cap_ppm for value in corrected)
        or sum(corrected) > SCALE_PPM
    ):
        raise OptimizationError("WEIGHT_ROUNDING_FAILED")
    return list(corrected)


def _canonical_returns(frame: pd.DataFrame, signal_date: str, symbols: tuple[str, ...]) -> pd.DataFrame:
    if not isinstance(frame, pd.DataFrame) or tuple(sorted(frame.columns)) != tuple(sorted(symbols)):
        raise OptimizationError("RETURNS_INVALID")
    if len(frame) != OBSERVATION_COUNT or not frame.index.is_unique:
        raise OptimizationError("RETURNS_INVALID")
    dates = list(frame.index)
    if (
        any(not isinstance(value, str) or not _valid_date(value) for value in dates)
        or dates != sorted(dates)
        or dates[-1] != signal_date
    ):
        raise OptimizationError("WINDOW_END_MISMATCH")
    values = frame.loc[:, sorted(symbols)].to_numpy(dtype=np.float64)
    if values.shape != (OBSERVATION_COUNT, len(symbols)) or not np.isfinite(values).all():
        raise OptimizationError("RETURNS_INVALID")
    return pd.DataFrame(values, index=dates, columns=sorted(symbols))


def _maximum_expected_return(mean: np.ndarray, cap: float = CAP) -> float:
    """Maximize the sample mean under the fixed long-only, fully invested cap."""
    values = np.asarray(mean, dtype=np.float64).reshape(-1)
    if len(values) != 11 or not np.isfinite(values).all() or cap * len(values) < 1.0 - WEIGHT_TOLERANCE:
        raise OptimizationError("INFEASIBLE_CAP")
    remaining = 1.0
    expected = 0.0
    for value in sorted(values, reverse=True):
        allocation = min(cap, remaining)
        expected += allocation * float(value)
        remaining -= allocation
        if remaining <= 1e-15:
            break
    if remaining > WEIGHT_TOLERANCE or not math.isfinite(expected):
        raise OptimizationError("INFEASIBLE_CAP")
    return expected


def _estimator(spec: MethodSpec) -> Any:
    common: dict[str, Any] = {
        "min_weights": 0.0,
        "max_weights": CAP,
        "solver": SOLVER,
        "save_problem": True,
        "raise_on_failure": True,
        "prior_estimator": EmpiricalPrior(
            covariance_estimator=EmpiricalCovariance(ddof=1, nearest=False)
        ),
    }
    options = dict(spec.options)
    if spec.factory is MeanRisk:
        common["budget"] = 1.0
    else:
        options["risk_budget"] = np.full(11, 1.0 / 11.0, dtype=np.float64)
    return spec.factory(**common, **options)


def _failed(error_code: str, solver_status: str | None = None) -> FitOutcome:
    return FitOutcome(
        status="UNAVAILABLE",
        error_code=error_code,
        solver_status=solver_status,
        weights_ppm=None,
        variance_contributions=None,
        cap_hit_count=0,
    )


def _valid_date(value: str) -> bool:
    if not isinstance(value, str) or not _DATE_RE.fullmatch(value):
        return False
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _expected_symbols() -> tuple[str, ...]:
    try:
        panel_module = importlib.import_module("panel")
        symbols = tuple(sorted(panel_module.INSTRUMENTS))
    except Exception:
        raise OptimizationError("PANEL_CONTRACT_UNAVAILABLE") from None
    if len(symbols) != 11 or len(set(symbols)) != 11:
        raise OptimizationError("PANEL_CONTRACT_UNAVAILABLE")
    return symbols

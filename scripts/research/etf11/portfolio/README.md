# ETF11 portfolio baselines

AQ-05A replays equal weight and the existing 60-session inverse-volatility
default on the same v2 schedule and integer-share ledger. Each segment starts
with 10,000,000 KRW in cash. The ledger runs zero cost and illustrative 10 bp
per side as separate passes over the same market sessions and target path.

## Run

Use a clean checkout for a recorded build. From the repository root run the
following commands in the existing shared Cargo slot on Linux. For approved
data, also complete the [panel setup](../README.md).

```sh
export CARGO_BUILD_JOBS=2
export AQ_REPLAY_GIT_COMMIT="$(git rev-parse HEAD)"
export AQ_REPLAY_TOOLCHAIN="rustc-$(rustc --version | cut -d' ' -f2)"
export AQ_REPLAY_TARGET="$(rustc -vV | sed -n 's/^host: //p')"
export AQ_REPLAY_PROFILE=dev
cargo build --locked --package job-queue --example aq_replay
export AQ_REPLAY_BIN="$(realpath "${CARGO_TARGET_DIR:-target}/debug/examples/aq_replay")"
export AQ_REPLAY_SHA256="sha256:$(sha256sum "$AQ_REPLAY_BIN" | cut -d' ' -f1)"
```

The binary checks its own digest. It reads one JSON request from stdin and
writes metrics only to a FIFO. It refuses terminal or regular-file output. Errors contain static codes,
never input values or filesystem paths.

Run the checks and synthetic command from `scripts/research/etf11`.

```sh
python3 -m portfolio.check_baseline
python3 -m portfolio.baseline --synthetic
python3 -m portfolio.baseline --synthetic --summary
```

JSON is the default. Use `--summary` for a Korean table. A private report
always goes to the requested new file, in either format.

With an approved artifact and a private destination, run exploration separately.

```sh
python3 -m portfolio.baseline --artifact-root "$APPROVED_ROOT" --segment exploration --output "$OWNER_PRIVATE_DIR/aq05a-exploration.json"
```

Synthetic mode writes a deterministic summary for both segments. Real mode
requires the approved artifact root, one segment, and a new output path in the
owner-private directory. The report writer keeps real metrics out of the
console. No provider, service, or product strategy path is added.

The periods are 2018-01-02 through 2021-12-30 (986 sessions and 48 decisions)
and 2022-01-03 through 2026-08-28 (1,138 sessions and 56 decisions). A decision
uses the prior approved close and executes on the next approved session's raw
open. Real replay reopens the input only through `prepare_v2_simulation_input`,
uses the official inverse-volatility schedule, markets, and target allocations,
then requires `V2LedgerRun::economically_equal` for both costs.

## Python interface

`portfolio.baseline.decisions(panel, segment)` returns ordered
`(signal_iso, execution_iso)` pairs. `portfolio.baseline.replay(panel, segment,
artifact_root, extra_targets=None)` returns a nested mapping:

```text
strategy -> cost_profile -> metrics
```

The two base strategies are `equal_weight` and `inverse_volatility`. Optional
`extra_targets` accepts `min_variance`, `max_sharpe`, or `risk_budget`, each as
one list of 11 integer ppm weights per decision in sorted instrument order.
Weights must be multiples of 100 ppm between 0 and 300,000 ppm.
Cash is the exact residue to 1,000,000 ppm. The baseline function does not
accept optimizer input for either base strategy.

Each metrics value contains the exact daily-return pairs (`session_date` and
12-place `value`), period return, ending NAV and cash, ending holdings,
cumulative cost, buy and sell notional, maximum drawdown, turnover, fill count,
and `rebalance_trace`. Money values are fixed 4-place strings and ratios are
fixed 12-place strings. The CLI summary omits daily returns and the trace.

`rebalance_trace` is the AQ-05B bridge, per strategy and cost profile. Each
decision records:

- `signal_date` and `execution_date` as ISO dates.
- `target_sha256` and `settings_sha256`, both prefixed SHA-256 identities.
- `pre_trade_nav` and `cash_after` as KRW strings with four decimal places.
- `target_cash_weight_ppm` and each `target_weight_ppm`, summing to 1,000,000.
- For every sorted ETF, `target_quantity` and `filled_quantity` in whole shares,
  and `filled_market_value` as the execution raw-open mark in KRW to four places.
- Each order's instrument, `BUY`/`SELL` side, requested and filled whole shares,
  and the typed unfilled reason, if any.

The trace contains no raw prices. AQ-05B can compare each filled market value
with `pre_trade_nav × target_weight_ppm / 1,000,000` using `Decimal`, measure
whole-share quantity differences, count 300,000 ppm cap hits, and count
decisions with an unfilled order. These values come from the same checked
ledger run that produced its metrics. For research-generated allocations,
`target_sha256` hashes the `aq-research-target-identity-v1` record. It includes
the source, input pins, calendar hash, strategy, settings hash, decision dates, sorted
weights, and cash. The settings digest covers each fixed objective, available
lookback, cap, ppm scale, rounding, and cash policy. The official real
inverse-volatility target keeps its existing V2 target snapshot digest, so its
parity trace and economics remain unchanged. An inverse-volatility parity
failure rejects the complete real replay.

## Target construction and limits

Equal weight is 90,900 ppm per ETF and 100 ppm cash. Synthetic inverse
volatility uses the panel's 60-session annualized standard deviation, caps
each ETF at 300,000 ppm, and leaves the residual in cash. Target weights are
quantized to four decimal places with `Decimal(str(value))` and half-even
rounding. Any total above one million is corrected in repeated reverse-order
passes of 100 ppm per positive ETF. Nonpositive or missing volatility fails
closed.

The Rust bridge checks all five input pins against the approved v3 contract.
Requests with duplicate strategy names or duplicate pin keys are rejected.
Real mode never accepts synthetic markets. Synthetic mode never accepts an
artifact root. The report records `OWNER_ONLY`, `PRICE_RETURN_ONLY`,
`vendor_snapshot=true`, and `strict_pit=false` for real input. Results use the
fixed ETF11 universe, so historical membership is not reconstructed. The
price-only ledger excludes dividends and other cash distributions.

The stdlib checks cover equal-weight cash residue, half-even rounding, reverse
excess correction, capped inverse volatility, month transitions, extra-target
validation, and zero-volatility rejection. The existing v2 Rust ledger tests
cover volume, budget, fees, same-target rebalancing, and end-of-day valuation.

## Capped optimizer comparison

Run these commands from `scripts/research/etf11` with the same verified
`aq_replay` binary. The isolated Python 3.12 environment pins skfolio and
CLARABEL. It is separate from the production and NT environments.

```sh
uv sync --project portfolio --locked
uv run --project portfolio --locked --offline python -m portfolio.check_report
uv run --project portfolio --locked --offline python -m portfolio.report --synthetic
uv run --project portfolio --locked --offline python -m portfolio.report --synthetic --summary
```

The default output is JSON. Add `--summary` for the Korean table. The synthetic
command covers both segments and demonstrates the calculation with generated
prices. It cannot establish performance on real ETF prices.

Each monthly signal uses 253 adjusted closes ending on the signal date.
The optimizer estimates the arithmetic mean and sample covariance of the
252 daily simple returns. It checks the covariance for finite values,
symmetry, full rank and positive definiteness. The fitted moments from
`EmpiricalCovariance(ddof=1, nearest=False)` and the empirical prior must
agree with independent estimates. Each solver must return `optimal`.

The primary comparison uses minimum variance. Maximum Sharpe assumes a
zero risk-free rate and requires a positive achievable mean under the cap.
Equal risk budgets can lead to unequal risk contributions at a binding cap.
All three methods require full investment with each weight between 0 and
30%, within 1e-6 before rounding. The cap count includes solver weights within
1e-6 of 30% before rounding. A 100 ppm excess adjustment can reduce the final
target below that cap. The baseline rounding rules leave residual cash.
The target cap applies at the signal date. The ledger reuses a single
set of targets across costs. One failed decision makes its method unavailable
for that segment. Other methods and both controls still run.

Compare annualized daily net volatility after 10 bp per side against both
controls. Compare unrounded sample deviations before displaying the annualized
values. The primary condition requires a lower value than both. Volatility
is the daily sample standard deviation times the square root of 252. Sharpe
is the daily mean divided by that standard deviation, annualized by the same
factor. A zero denominator makes Sharpe unavailable. The report also includes
yearly returns, drawdown, turnover, costs, cash, risk contributions, target
and fill differences, and solver diagnostics.

For authorized data, select a single segment and a new private report file.
Record the code, lock, configuration and hypothesis hashes before the single
evaluation run. The same price-only and retrospective selection limits apply.

```sh
uv run --project portfolio --locked --offline python -m portfolio.report \
  --artifact-root "$APPROVED_ROOT" --segment exploration \
  --output "$OWNER_PRIVATE_DIR/aq05b-exploration.json"
```

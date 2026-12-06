# Backtests

A member queues a backtest, requests cancellation and compares two completed runs.

## Sub-features

Creation, progress, cancellation, comparison, report and robustness results.

## How to get to it (user POV)

Choose **Backtests** in navigation or open `/backtests`. The hosted case opens the route directly.

## Driving it with Playwright

Use the [mapped case](README.md#hosted-browser-cases) with the running backtest and active entitlement. In **Create backtest**, enter `2020-01-02`, `2025-12-31` and initial cash of `100000000`. Submit and require **Backtest queued** and **65% complete**. Click **Cancel backtest** and check **Cancellation requested**. Compare the baseline and higher-costs runs. Require the `−3.21%` return delta and the trades and costs report. Click **Run robustness evidence** and require the cost stress result.

## Gotchas

The history and cancellation state are fixed fixture data. Record the queued and cancellation acknowledgements as UI outcomes. The [backtest recipe](../../../../../../.claude/skills/verify-lagrange-web/features/backtests.md) lists the blocked entitlement, failed-run and pagination checks.

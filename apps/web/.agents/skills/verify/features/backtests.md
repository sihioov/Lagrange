# Backtests

A member queues a backtest, requests cancellation and compares two completed runs.

## Sub-features

Creation, progress, cancellation, comparison, report and robustness results.

## How to get to it (user POV)

Choose **Backtests** in navigation or open `/backtests`. The hosted case opens the route directly.

## Driving it with Playwright

Use the [mapped case](README.md#hosted-browser-cases) with the running backtest and active entitlement. In **Create backtest**, enter `2020-01-02`, `2025-12-31` and initial cash of `100000000`. Submit and require **Backtest queued**. In **Backtest progress**, find the separately seeded running job at **65% complete**. Click its **Cancel backtest** button and check **Cancellation requested**. Compare the baseline and higher-costs runs. Require the `−3.21%` return delta and the trades and costs report. Click **Run robustness evidence** and require **Robustness queued**. In the existing report, check **Cost stress** and **Concentrated in three trades**.

## Gotchas

Creation and robustness submission return queue acknowledgements. The fixture supplies the running job and completed report independently. The [backtest recipe](../../../../../../.claude/skills/verify-lagrange-web/features/backtests.md) also covers blocked access, failed runs and a large report that shows **Trade 1,200** on one page.

# Backtests

The Backtests page lets a member create a backtest run for a date range and starting cash, watch a running job, cancel it, compare completed runs, read the server-produced result report (equity, drawdown, monthly returns, trades and costs, version provenance), and queue robustness evidence. A blocked entitlement hides creation and all result payloads; failed and canceled runs stay explicit.

## Sub-features

- `backtests-create` submit the Create backtest form and see the queued status.
- `backtests-progress-cancel` read the running job and request cancellation.
- `backtests-compare` compare two completed runs.
- `backtests-report` read the result report for a completed run.
- `backtests-robustness` queue robustness evidence and read its sections.
- `backtests-blocked` blocked entitlement hides the form and payloads.
- `backtests-failed-canceled` failed and canceled runs plus a 1,200-trade page.

## How to get to it (user POV)

- Primary navigation link `Backtests` (route `/backtests`).
- Direct URL `/backtests`.

## Driving it with verify-web

Preconditions:

- Instance is healthy: `verify-web doctor`.
- Post the scenario: `verify-web scenario '{"backtest":"running","entitlement":"active","tradePagination":"normal"}'`.

- **Open the page.** Run `await page.goto("/backtests")`. `page.getByRole("heading", { level: 1, name: "Backtests" })` is visible.
- **Create a run.** Run `const createForm = page.getByRole("form", { name: "Create backtest" })`, then `await createForm.getByLabel("Start date").fill("2020-01-02")`, `await createForm.getByLabel("End date").fill("2025-12-31")`, `await createForm.getByLabel("Initial cash (KRW)").fill("100000000")`, `await createForm.getByRole("button", { name: "Create backtest" }).click()`. `page.getByRole("status")` contains `Backtest queued`.
- **Read progress.** Run `const progress = page.getByRole("region", { name: "Backtest progress" })`. It contains `RUNNING` and `65% complete`.
- **Cancel.** Run `await progress.getByRole("button", { name: "Cancel backtest" }).click()`. `progress.getByRole("status")` contains `Cancellation requested`.
- **Compare.** Run `const cmp = page.getByRole("form", { name: "Compare backtest runs" })`, `await cmp.getByLabel("Dual momentum baseline · You", { exact: true }).check()`, `await cmp.getByLabel("Dual momentum higher costs · You", { exact: true }).check()`, `await cmp.getByRole("button", { name: "Compare selected runs" }).click()`. Region `page.getByRole("region", { name: "Run comparison" })` contains `Total return delta` and `−3.21%` (Unicode minus).
- **Read the report.** Scope to `const report = page.getByRole("region", { name: "Backtest result" })`. Headings `Equity and drawdown`, `Monthly returns`, `Trades and costs` are visible. It contains `₩128,450,000.00`, `−18.42%`, `₩128,450.00`, `dual_momentum@2.3.1`, `krx-eod@2025-12-31`, `nautilus@1.231.0`, and `Next-open execution can differ from close-to-close benchmarks.`.
- **Robustness.** Run `await report.getByRole("button", { name: "Run robustness evidence" }).click()`. `report.getByRole("status")` contains `Robustness queued`; region `Robustness evidence` contains `Parameter sensitivity`, `Cost stress`, `Validation periods`, `Concentrated in three trades`.
- **Blocked entitlement.** Run `await scenario({ entitlement: "blocked" })`, `await page.goto("/backtests")`. `const appAlert = page.getByRole("alert").and(page.locator(":not(#__next-route-announcer__)"))` contains `Backtest data is blocked`; form `Create backtest` has count 0; text `₩128,450,000.00` and `069500.KRX` have count 0.
- **Failed and canceled.** Run `await scenario({ backtest: "failed-canceled", tradePagination: "huge" })`, `await page.goto("/backtests")`. `appAlert` (same locator) contains `Backtest failed`; a row matching `/Canceled member run.*CANCELED/` is visible; text `Canceled and failed runs do not expose result payloads.` is visible; `page.getByRole("region", { name: "Trades and costs" })` contains `1,200 trades` and `Trade 1,200` is visible.
- **Proof.** Call `capture("backtests-created")` after the queued status, `capture("backtests-compare-report", report)` after comparison and report assertions, `capture("backtests-robustness")` after robustness, and `capture("backtests-blocked")` / `capture("backtests-failed-canceled")` in their scenarios. Artifacts must show the strings asserted above.
- **Side effect.** network.jsonl must contain `POST /api/v1/backtests`, `POST /api/v1/backtests/<running-run-id>/cancel`, `POST /api/v1/backtests/compare`, and `POST /api/v1/backtests/<baseline-run-id>/robustness`, each with a 2xx status.

## Gotchas

- `page.getByRole("status")` is only unique right after creation; later use the scoped `progress.getByRole("status")` and `report.getByRole("status")` to avoid strict-mode duplicates.
- Compare checkbox labels carry a ` · You` suffix and must be matched with `exact: true`.
- A bare `page.getByRole("alert")` can match Next's empty route announcer and fail strict mode intermittently; exclude `#__next-route-announcer__` as shown (spec helper `appAlert`).
- Mutations need the CSRF and idempotency headers the app sends; the fixture answers 403 `CSRF_DENIED` without them.
- Fixture limits: create returns a `PENDING` run but the history list is a static scenario, so the new run does not appear; cancel does not change the running run; compare always returns the baseline and higher-costs pair; robustness always returns a fixed queued suite. Do not claim persistence from these.
- Scenario resets to defaults on each post, so re-send `backtest` and `tradePagination` when switching scenarios. Scenario `user` (`u1` to `u5`) changes run ids and which runs are manageable.
- Proof here is UI behaviour against the synthetic API contract. It does not prove Rust API or database behaviour.

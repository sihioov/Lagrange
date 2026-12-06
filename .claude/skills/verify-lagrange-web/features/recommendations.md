# Recommendations

A member saves a Relative momentum strategy configuration, opens Recommendations, generates a strategy proposal for an as-of date, watches the submitted run move from in-progress to a completed target-weight table, and reopens earlier runs from the history table. A blocked entitlement hides the proposal and the generate button; stale results and an empty exclusion set stay explicit.

## Sub-features

- `recommendations-configure` saves Relative momentum parameters from `/strategies`.
- `recommendations-generate` submits a run and polls only that run until it succeeds.
- `recommendations-history` lists the submitted run and opens an earlier run by `run_id`.
- `recommendations-invalid` rejects out-of-range parameters with a form alert.
- `recommendations-blocked` hides proposal data when the entitlement is blocked.
- `recommendations-stale` shows the stale warning and an explicit empty exclusion list.

## How to get to it (user POV)

- Primary navigation link `Strategies` (route `/strategies`), form `Configure Relative momentum`.
- Primary navigation link `Recommendations` (route `/recommendations`).
- A history row link (the run ID) opens `/recommendations?run_id=<id>`.

## Driving it with verify-web

Runnable journey: `journeys/recommendations.mjs` (proven 2026-12-01, see SKILL.md). It covers `recommendations-configure`, `-generate` and `-history`.

Preconditions:

- `verify-web doctor` passes.
- `verify-web scenario '{"entitlement":"active","exclusions":"present","recommendation":"fresh"}'` (the journey posts this itself).

- **Configure.** On `/strategies`, fill the form. Run `const configuration = page.getByRole("form", { name: "Configure Relative momentum" })`, `await configuration.getByLabel("Lookback months").fill("12")`, `await configuration.getByLabel("Top holdings").fill("3")`, `await configuration.getByRole("button", { name: "Save strategy configuration" }).click()`. `page.getByRole("status")` contains `Configuration saved`.
- **Open Recommendations.** Run `await page.getByRole("link", { name: "Recommendations" }).click()`. Region `Strategy-based proposal` shows `069500.KRX`, `Cash allocation: 20.00%` and `Synthetic QA data`.
- **Generate.** Run `const runForm = page.getByRole("form", { name: "Generate recommendation" })`; `runForm.getByLabel("Strategy configuration")` has value `00000000-0000-4000-8000-000000000101`. Run `await runForm.getByLabel("As-of date").fill("2026-01-31")` and click `Generate strategy proposal`. `page.getByRole("region", { name: "Generate recommendation" }).getByRole("status", { name: "Recommendation is in progress" })` appears.
- **Completion.** The proposal's table `Selected instruments and target weights` shows `132030.KRX`, and `page.getByRole("status", { name: "Recommendation is in progress" })` has count 0.
- **History after reload.** Run `await page.goto("/recommendations")`. Region `Recommendation history` has links `00000000-0000-4000-8000-000000000202` (the submitted run, listed first) and `00000000-0000-4000-8000-000000000201`.
- **Open an earlier run.** Click link `00000000-0000-4000-8000-000000000201`. The URL contains `run_id=00000000-0000-4000-8000-000000000201` and the proposal shows `069500.KRX`.
- **Invalid parameters.** On `/strategies`, fill `Top holdings` with `0` and save. `configuration.getByRole("alert")` contains `Top holdings must be between 1 and 10`.
- **Blocked.** Run `await scenario({ entitlement: "blocked" })` and `await page.goto("/recommendations")`. The page alert (`page.getByRole("alert").and(page.locator(":not(#__next-route-announcer__)"))`) contains `Recommendation data is blocked`; `069500.KRX`, `Synthetic QA data` and the `Generate strategy proposal` button have count 0.
- **Stale.** Run `await scenario({ exclusions: "empty", recommendation: "stale" })` and open `/recommendations`. Status `Recommendation warnings` contains `Stale result`; `No instruments were excluded.` and `As of Jan 31, 2026` are visible.
- **Proof.** The journey captures `configuration-saved`, `recommendations-before-run`, `run-in-progress`, `run-completed`, `history-after-reload` (scoped to the history region) and `earlier-run-opened`. The history ARIA snapshot must list both run IDs with status `SUCCEEDED`.
- **Side effect.** network.jsonl contains `POST /api/v1/strategies/relative_momentum/configs` (201, body `{"config":{"lookback_months":12,"top_n":3},...}`), `POST /api/v1/recommendations/runs` (201, body `{"as_of":"2026-01-31","strategy_config_id":"00000000-0000-4000-8000-000000000101"}`), and exactly two `GET /api/v1/recommendations/runs/00000000-0000-4000-8000-000000000202` polls.

## Gotchas

- The standard member journey uses the synthetic member session. The Owner-only view at the same URL has a separate browser spec in `apps/web/tests/e2e/owner-beta-recommendations.spec.ts`.
- The page renders a second in-progress status for the active run outside the run section. Scope the in-progress assertion to region `Generate recommendation`, or strict mode fails on two matches.
- The synthetic API echoes a saved configuration without storing it, so reloading `/strategies` does not show the saved values. Persistence proof for this feature is the submitted run reappearing in history after a reload, not the form.
- The submitted run's state lives in synthetic API memory. Any scenario post resets it, so do not post a scenario between generating and the history check.
- The fixture answers mutations with 403 `CSRF_DENIED` when the CSRF or idempotency header is missing. A 403 in network.jsonl points at the app's mutation client, not the fixture.
- Proof here is UI behaviour against the synthetic API contract. It does not prove Rust API or database behaviour.

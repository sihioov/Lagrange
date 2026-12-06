# Lagrange web verification map

This directory is the maintained source for verifying user-facing behaviour of the Lagrange Station web UI (`apps/web`). Read this index before driving the app, then use the matching feature file as the recipe.

For the corresponding hosted Chromium cases, use the [web package feature map](../../../../apps/web/.agents/skills/verify/features/README.md).

## Baseline preconditions

- Start an instance with `verify-web up` and require `verify-web doctor` to print no `FAIL` line.
- The instance is the real Next.js app (`next dev`, 127.0.0.1, a free port in 33070–33099) in front of the repo's synthetic API (`apps/web/tests/e2e/support/synthetic-api.mjs`, a free port in 38250–38279). It is not the production stack and not the Rust API.
- The scenario defaults are a valid session for member `u1`. `verify-web scenario '<json>'` (or `scenario({...})` inside a journey) resets every key to its default first, then applies the JSON.
- The UI locale is English. The `locale` cookie set by the journey runtime pins it.
- Never drive an instance that `verify-web up` did not start in this checkout. Never drive `lagrange-station-*` containers or `https://…:443`.

## Driving conventions

- Write a journey module under `journeys/<feature>.mjs` that calls `runJourney` from `../scripts/lib.mjs`, then run it with `verify-web drive <feature>.mjs`. `journeys/recommendations.mjs` is the model.
- Wrap each user action and its assertion in `step(label, fn)`. Call `capture(label)` after each state worth proving.
- Prefer ARIA roles and accessible names, then `data-testid`. Copy names exactly from the feature file; they come from the Playwright specs in `apps/web/tests/e2e/`.
- For page-scoped alerts use `page.getByRole("alert").and(page.locator(":not(#__next-route-announcer__)"))`. A bare `getByRole("alert")` also matches Next's route announcer.
- Start every recipe from its own scenario post. Do not rely on state a previous journey left.

## Proof and skip reporting

- Capture the user action and the resulting state, not only the final screen. Each `capture` writes a PNG and an ARIA snapshot.
- A mutation is proven by its request in `network.jsonl` (method, path, status, JSON body) and by a second, read-only view of the result, such as a reload, a history row or a detail page.
- `network.jsonl` holds only requests the browser made to `/api/v1/*` and `/auth/*`. Server-rendered data that Next fetched on the server does not appear there.
- Report every result as "web UI against the synthetic API contract". It does not prove Rust API, database, Auth0 or production behaviour. Those belong to the hosted CI jobs (`workspace-tests`, `postgres-integration-validation`, `paper-image-integration`).
- Report an unreachable path with the attempted step and the unmet precondition. Do not report a skipped entry point as verified through a different path.

## Feature entry contract

Each feature file starts with an H1 title and one paragraph describing the user-visible behaviour. It then uses exactly four H2 sections in this order.

1. `Sub-features` lists short IDs with one line for each behaviour.
2. `How to get to it (user POV)` lists every user entry point.
3. `Driving it with verify-web` starts with `Preconditions:` and uses labelled bullets that pair each user action with exact Playwright code and the observable result.
4. `Gotchas` lists traps that can waste or invalidate a verification run.

## Features

| Feature | Covers | Runnable journey |
| --- | --- | --- |
| [Recommendations](./recommendations.md) | configure strategy, generate run, polling, history, blocked and stale states | `journeys/recommendations.mjs`, proven 2026-12-01 |
| [Session recovery](./session-recovery.md) | expired, unknown and internal session reloads, `/login` and `/callback` handoffs | recipe only, not yet run |
| [Backtests](./backtests.md) | create, cancel, compare, report, robustness, blocked and failed runs | recipe only, not yet run |
| [Stock signal beta](./stock-beta.md) | Owner dashboard, empty states, membership add/retry/disable, EOD chart, detail, owner gate | recipe only, not yet run |
| [Paper account](./paper.md) | account view, parity, notifications, bind strategy, shared accounts, Owner-beta consent/preview/apply | recipe only, not yet run |

A recipe marked "not yet run" was written from its Playwright spec and has never been driven through this harness. The first agent to run it turns it into a journey module, fixes any step that fails, and updates this table.

Not mapped yet: Dashboard service-status panel (`/`, Owner), Daily candidates (`/candidates`), Stock screener (`/screener`), Stock analysis (`/stocks/<instrument>`), Live controls (`/live`, Owner), Owner-beta price-only simulation (`/backtests/owner-beta/price-only`), and the intraday quote stream (`/stock-beta` with the market-stream lane).

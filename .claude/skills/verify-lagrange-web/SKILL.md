---
name: verify-lagrange-web
description: Drive the Lagrange Station web UI (apps/web, Next.js) in headless Chromium against the repo's synthetic API, and capture screenshots, ARIA snapshots and request logs as proof. Use it to show that a web change works the way a user sees it (strategies, recommendations, backtests, stock signal beta, paper account, session handling). It does not cover Rust API, database or production behaviour.
---

# Verify the Lagrange web UI

This skill starts a private copy of the web app, drives it in a browser the way a user would, and keeps the evidence. The helper is `.claude/skills/verify-lagrange-web/scripts/verify-web`. Run every command from the repository root. Below, `verify-web` is short for that path.

## What it proves, and what it does not

- **The app it drives.** It drives the real Next.js app from this checkout, running `next dev` on 127.0.0.1. Behind it is the synthetic API that the hosted `web` CI job uses (`apps/web/tests/e2e/support/synthetic-api.mjs`).
- **What a pass proves.** A pass proves the UI against the synthetic API contract: the pages, forms, navigation, client requests, polling, and error and empty states.
- **What it does not prove.** It does not prove the Rust `api-server`, PostgreSQL, Auth0 login, runners or the production stack. That path needs Auth0, three DB roles, migrations and a fresh `api-server` build, so it runs only in the hosted CI jobs: `workspace-tests`, `postgres-integration-validation` and `paper-image-integration`. Say this in every report.
- **Why no local real-backend stack.** This repository's development host is also the production host (`lagrange-station-*` containers, 14 GiB RAM, swap usually full). `docs/runbooks/development-verification.md` says not to run full Rust, database, browser or smoke integration there by default.
- **Running it on this host.** The harness is two Node processes and one headless Chromium, guarded as described under Launch. The Owner approved one guarded proof run on 2026-12-01 (see Proof record). That approval is not a standing exception: unless `docs/ROADMAP.md` or `AGENTS.md` records one, ask the Owner before running this skill on the production host.

## Launch

```bash
.claude/skills/verify-lagrange-web/scripts/verify-web up
```

**Preconditions.** `up` refuses to start, and changes nothing, unless all of these hold:

- Node 24, `curl`, `jq`, `ss` and `setsid` are available.
- `npm ci` has been run at the repo root.
- Playwright Chromium is installed (`npx playwright install chromium`).
- `apps/web` has no `.env*` file.
- No other `next dev` owns `apps/web/.next/dev`.
- `MemAvailable` is at least 1500 MiB.

**What it does:**

1. Picks free ports: API in 38250–38279 and web in 33070–33099. Those ranges avoid the E2E runner's defaults, and a stale `next start` has been seen holding `*:33001`.
2. Starts the synthetic API with a random 32-hex run ID as its readiness token.
3. Starts `next dev --hostname 127.0.0.1` with `API_INTERNAL_URL` pointing at that API. Both processes run in their own process groups with a minimal environment (`env -i`, mirroring `scripts/qa/candidate-web-e2e-runner.py`).
4. Sets `oom_score_adj=1000` on everything it starts, so the kernel kills verification processes before any production container.
5. Starts a watchdog that stops the instance, and any running drive, if `MemAvailable` falls below 600 MiB. The watchdog logs `MEMORY_FLOOR_ABORT` to `logs/watchdog.log`.

**Ready means usable.** The `/api/v1/__test/candidate-e2e-ready` response, fetched through the web port, must carry this run's ID and the API's PID, which proves the web relays to this instance's API. `/healthz` must answer `ok`. `GET /` must render the authenticated dashboard with status 200.

**Output.** On success it prints `RUN_ID`, `WEB_URL`, `API_URL` and `EVIDENCE_DIR`. On any failure it tears down what it started and exits non-zero.

**Timing.** A warm start took about 3 s. Turbopack caches under `apps/web/.next`. A fresh worktree without `.next` has not been measured for time or memory. `VERIFY_WEB_READY_TIMEOUT` defaults to 240 s.

**One instance per checkout.** All instances share `apps/web/.next`. For a second concurrent instance, use another worktree.

**Tunables:**

- `VERIFY_WEB_MIN_START_MIB` (default 1500)
- `VERIFY_WEB_FLOOR_MIB` (default 600)
- `VERIFY_WEB_NEXT_HEAP_MIB` (default 1536)
- `VERIFY_WEB_READY_TIMEOUT` (default 240)
- `VERIFY_WEB_EVIDENCE_ROOT` (default `target/verify-web`)

## Doctor

```bash
.claude/skills/verify-lagrange-web/scripts/verify-web doctor
```

It is read-only. Run it first whenever anything looks off. It prints one `OK`, `FAIL` or `INFO` line per check and exits 1 if any check fails. It checks that:

- both process groups are alive;
- the web port is owned by this instance's `next dev` group and bound to 127.0.0.1 only;
- both ports return this run's readiness identity;
- `/healthz` answers;
- the session the web reports (role and user ID) is readable;
- the watchdog is alive and memory is above the floor;
- HEAD is unchanged since `up`. `next dev` hot-reloads source edits, but a `next.config.ts` or dependency change needs `down` and then `up`.

Do not drive an instance whose doctor shows `FAIL`. Run `down`, then `up`.

## Drive

1. **Set the scenario.** `verify-web scenario '{"role":"owner"}'` resets every scenario key to its default and then applies the JSON. The default is a valid session for member `u1`. The keys and values for each feature are in `features/*.md`.
2. **Write a journey module** in `journeys/<feature>.mjs`:

   ```js
   import { expect, runJourney } from "../scripts/lib.mjs";

   await runJourney("<feature-id>", { locale: "en" }, async ({ page, step, capture, scenario }) => {
     await scenario({ entitlement: "active" });   // reset, then apply
     await step("open backtests", async () => {
       await page.goto("/backtests");          // baseURL is the instance
       await expect(page.getByRole("heading", { level: 1, name: "Backtests" })).toBeVisible();
     });
     await capture("backtests-open");          // PNG + ARIA snapshot
   });
   ```

   - `page` is a Playwright page whose `baseURL` is the instance, in English (`locale` cookie). Pass `{ locale: "ko" }` for Korean labels.
   - `step` records each action and, on failure, captures a `FAIL-<label>` screenshot before rethrowing.
   - `capture(label, locator?)` writes `NN-<label>.png` and `NN-<label>.aria.yml`. Pass a locator to scope the ARIA snapshot to one region.
   - `expect` is Playwright's.
3. **Run it:** `verify-web drive <feature>.mjs`, or pass a path. It prints `PASSED` or `FAILED` with the evidence folder and exits 0 or 1.

`features/README.md` is the map of user-facing features. Each feature file gives entry points, exact selectors from the Playwright specs, scenario JSON, observable results, side effects and gotchas. Only `journeys/recommendations.mjs` has been run so far. Turning another recipe into a journey is part of the first run that needs it.

**Stable handles.** Use ARIA roles and accessible names first (`getByRole("form", { name: "Generate recommendation" })`), then `data-testid` (`stock-beta-price-chart`). For a page-scoped alert, use `page.getByRole("alert").and(page.locator(":not(#__next-route-announcer__)"))`: a bare `getByRole("alert")` also matches Next's route announcer after the first client-side navigation.

## Evidence

Everything goes under `EVIDENCE_DIR`, which is `target/verify-web/<UTC time>-<run id prefix>/`. It is gitignored and survives `down`. Note that `cargo clean` deletes it.

- `logs/api.log`, `logs/next.log`, `logs/watchdog.log`: instance logs.
- `journeys/<time>-<feature>/summary.json`: result, steps with timings, HEAD, run ID, base URL, locale, and the proof scope.
- `journeys/<time>-<feature>/journal.jsonl`: step start/ok/fail, scenario posts, captures and page errors.
- `journeys/<time>-<feature>/network.jsonl`: every browser request to `/api/v1/*` and `/auth/*`, with method, path, status and JSON body.
- `journeys/<time>-<feature>/NN-<label>.png` and `.aria.yml`: the captured states.

Proof standards:

- **Drive the user path.** Use navigation links, forms and buttons. Do not call fixture endpoints in place of UI actions; `scenario` only sets preconditions.
- **Capture before and after.** Capture the state before the action and the state after it, not only the final screen.
- **Prove side effects.** A mutation needs its request in `network.jsonl` with a 2xx status and the expected body. It also needs a second, read-only view of the result, such as a reload, a history row or a detail page.
- **Label the scope.** Report the proof as "web UI against the synthetic API contract". Never present it as API, database or production evidence.
- **Screenshots stop at the viewport.** The app shell scrolls inside its own panel, so `fullPage` screenshots cover the viewport only. Use scoped ARIA snapshots, or scroll the region into view before `capture`, for content below the fold.

## Cleanup

```bash
.claude/skills/verify-lagrange-web/scripts/verify-web down
```

`down` stops only the process groups recorded at `up`: the drive, `next dev`, the synthetic API and the watchdog. It signals a group only while one of its members still carries `VERIFY_WEB_INSTANCE=<run id>` in its environment, so a reused PGID is never signalled. It sends SIGTERM, then SIGKILL after 10 s. It checks that both ports are free, deletes the instance file (under `$XDG_RUNTIME_DIR/lagrange-verify-web/`) and `EVIDENCE_DIR/tmp`, and keeps all other evidence.

- Run `down` after every session, including failed ones.
- It is safe to run twice.
- Never kill processes by name. Other worktrees and the production stack run the same binaries.
- After `down`, run `git status` once. `next dev` can rewrite `apps/web/AGENTS.md` or `apps/web/next-env.d.ts`. Restore such a change unless it belongs to your work.

## Helpers

| File | Invocation | Purpose |
| --- | --- | --- |
| `scripts/verify-web` | `verify-web up\|doctor\|scenario '<json>'\|drive <journey.mjs>\|down\|status` | Instance lifecycle, health, scenario and drive |
| `scripts/lib.mjs` | `import { runJourney, expect } from "../scripts/lib.mjs"` | Journey runtime: browser, locale, step, capture, scenario, network log, summary |
| `journeys/recommendations.mjs` | `verify-web drive recommendations.mjs` | Proven journey for the recommendations feature |

Running `verify-web` with no arguments prints its usage.

## Proof record

Runs on 2026-12-01 at HEAD `260a713`, on the production host, with the Owner's one-time approval. There were four instance starts and three journey drives in total.

**Happy path.** `up` was ready in 2.8 s, with a warm `apps/web/.next` cache, and `doctor` was all OK. `drive recommendations.mjs` passed all 7 steps in 3.7 s, and did so again on a second start. `MemAvailable` was sampled at 2.5 GiB before `up` and 1.6–1.75 GiB after the drives. These are spot samples, not a measured floor.

`network.jsonl` showed:

- `POST /api/v1/strategies/relative_momentum/configs` (201)
- `POST /api/v1/recommendations/runs` (201)
- two polls of the submitted run

The history ARIA snapshot listed both run IDs as `SUCCEEDED`.

**Negative control.** A journey with a false assertion exited 1. Its `summary.json` read `failed`, a `FAIL-*.png` and ARIA snapshot were written, and no Chromium process remained.

**Guards:**

- `oom_score_adj` was 1000 on every process in the API, `next dev` and watchdog groups.
- A forced watchdog trip (`VERIFY_WEB_FLOOR_MIB=100000 verify-web up`) logged `MEMORY_FLOOR_ABORT`, failed startup cleanly and left no processes.
- A state file pointing at an unrelated process group made `down` refuse to signal it.
- `verify-web scenario` switched the session to owner `u2` and back, and rejected non-JSON input.

**Cleanup.** Every `down` freed both ports, kept the evidence and left `git status` unchanged.

**Not verified:**

- a cold start in a fresh worktree without `apps/web/.next`, for both time and memory;
- the watchdog stopping a drive that is already running;
- the four recipe-only feature files.

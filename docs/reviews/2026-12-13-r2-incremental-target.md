# R2-05A incremental target validation

Owner V2 now rejects an incremental capture when the requested trading date is absent. The shared validator returns `EVIDENCE_MISSING` before Raw commit and when retained evidence is reused. Initial capture range semantics remain unchanged. Issue [#155](https://github.com/sihioov/Lagrange/issues/155) targets `develop`.

## Source and focused verification

Verified on 2026-12-13 at `e676e9ed034a9417d17fcb11e9610a775a10556f`, based on `98986b4be0c1f24e97dbd51acfef7f6c29c63854`. The independent review accepted source patch SHA-256 `b31f8e8e4b4dc7dda830b53c18226c4ee2d91ecc9d301b54212cf5ee819042c3`.

The red regression supplied only the 2025-10-28 boundary bar for a 2025-10-29 target. The original validator returned `Ok` instead of `Err(EvidenceMissing)`. Cargo exited 101 with one failed test. The regression commit precedes the correction.

| Check | Result |
| --- | --- |
| `cargo test --locked --offline --package market-data --lib owner_equity_v2::tests::` | 13 passed |
| `cargo test --locked --offline --package collectors --lib owner_equity_v2::tests::` | 6 passed |
| `cargo clippy --locked --offline --package market-data --all-targets -- -D warnings` | Passed |
| `cargo clippy --locked --offline --package collectors --all-targets -- -D warnings` | Passed |
| `cargo +1.97.1 fmt --all -- --check` and `git diff --check` | Passed |

The collector cases verify prior-only and empty responses produce no Raw batch or manifest. Each attempt makes one synthetic reference request and one synthetic daily-bars request. Replaying retained incomplete evidence fails without further requests. The valid target advances the candidate. Changed overlap retains its existing conflict error.

A fresh-build baseline probe used the same prior-only collector input against `98986b4`, with only test fixture helpers added. The unchanged baseline validator accepted the capture after one reference GET and one daily-bars GET. The candidate rejects it after the same two GETs. An earlier shared-target run failed its acceptance assertion and was excluded. Cargo had not rebuilt market-data in that run. Stale build reuse is suspected, but the failed run did not record its typed error, so its exact cause is unconfirmed. The accepted baseline log records compilation from the archived baseline into a new target directory and `BASELINE_INCREMENTAL_REQUEST_BUDGET reference=1 daily=1 total=2 missing_target_accepted=true`. The baseline probe passed once. A cache-clean refusal and a lock-path startup failure executed no baseline test and are not counted.

The added PostgreSQL case injects the same typed failure at backfill. It checks worker settlement, the existing READY generation, snapshot identity and full signal content, then removes its fixture database. Actual collector validation and DB settlement are separate tests. On 2026-12-13, the [hosted workspace job](https://github.com/sihioov/Lagrange/actions/runs/49069810052/job/150940561387) passed at the exact candidate. The isolated PostgreSQL fixture was healthy and configured. `missing_incremental_target_preserves_admitted_generation_and_signal` passed within the five-test Owner V2 DB suite: five passed, zero failed or ignored. The workspace job and branch CI aggregation succeeded.

Local checks used Rust 1.97.1, `CARGO_BUILD_JOBS=2`, `CARGO_INCREMENTAL=0` and the existing shared HeavySlot. The general package preflight could not find Phase0 data, so the listed focused tests ran directly under that slot. An initial run lost its output to a temporary-filesystem quota error and was not counted. The build output was moved to the workspace disk before the recorded red and green runs.

## Review and remaining acceptance

An independent `gpt-6.2-sol` correctness review passed after fixture cleanup and failure-stage corrections. Its comment review found no added comments or suppressions. The coordinator reviewed the diff. No public API, schema, dependency or deployment structure changed, so architecture diagrams are unchanged.

- [x] Exact candidate branch CI and the PostgreSQL preservation case. Completed 2026-12-13 at `e676e9ed034a9417d17fcb11e9610a775a10556f`; [branch CI](https://github.com/sihioov/Lagrange/actions/runs/49069810052).
- [x] The [PR checks](https://github.com/sihioov/Lagrange/actions/runs/49069843625), including Paper image integration, passed on 2026-12-13. [PR #157](https://github.com/sihioov/Lagrange/pull/157) merged into develop at `c29c879`.
- [ ] Owner-selected release and production verification.
- [ ] R2's real trading-day observation and existing 005930 conflict decision.

No provider calls, historical price replacement or production deployment were performed. [Adopted plan](../superpowers/plans/2026-12-13-r2-release-functional-gaps.md) · [Roadmap](../ROADMAP.md#6-r2--일일-연구-베타-완성)

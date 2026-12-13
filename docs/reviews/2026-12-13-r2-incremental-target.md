# R2-05A incremental target validation

Owner V2 now rejects an incremental capture when the requested trading date is absent. The shared validator returns `EVIDENCE_MISSING` before Raw commit and when retained evidence is reused. Initial capture range semantics remain unchanged. Issue [#155](https://github.com/sihioov/Lagrange/issues/155) targets `develop`.

## Source and focused verification

Verified on 2026-12-13 against base `98986b4be0c1f24e97dbd51acfef7f6c29c63854` plus the source changes in this record's commit. The independent review accepted source patch SHA-256 `b31f8e8e4b4dc7dda830b53c18226c4ee2d91ecc9d301b54212cf5ee819042c3`.

The red regression supplied only the 2025-10-28 boundary bar for a 2025-10-29 target. The original validator returned `Ok` instead of `Err(EvidenceMissing)`. Cargo exited 101 with one failed test. The regression commit precedes the correction.

| Check | Result |
| --- | --- |
| `cargo test --locked --offline --package market-data --lib owner_equity_v2::tests::` | 13 passed |
| `cargo test --locked --offline --package collectors --lib owner_equity_v2::tests::` | 6 passed |
| `cargo clippy --locked --offline --package market-data --all-targets -- -D warnings` | Passed |
| `cargo clippy --locked --offline --package collectors --all-targets -- -D warnings` | Passed |
| `cargo +1.97.1 fmt --all -- --check` and `git diff --check` | Passed |

The collector cases verify prior-only and empty responses produce no Raw batch or manifest. Each attempt makes one synthetic reference request and one synthetic daily-bars request. Replaying retained incomplete evidence fails without further requests. The valid target advances the candidate. Changed overlap retains its existing conflict error.

The added PostgreSQL case injects the same typed failure at backfill. It checks worker settlement, the existing READY generation, snapshot identity and full signal content, then removes its fixture database. Actual collector validation and DB settlement are separate tests. Hosted execution of that DB case is pending.

Local checks used Rust 1.97.1, `CARGO_BUILD_JOBS=2`, `CARGO_INCREMENTAL=0` and the existing shared HeavySlot. The general package preflight could not find Phase0 data, so the listed focused tests ran directly under that slot. An initial run lost its output to a temporary-filesystem quota error and was not counted. The build output was moved to the workspace disk before the recorded red and green runs.

## Review and remaining acceptance

An independent `gpt-6.2-sol` correctness review passed after fixture cleanup and failure-stage corrections. Its comment review found no added comments or suppressions. The coordinator reviewed the diff. No public API, schema, dependency or deployment structure changed, so architecture diagrams are unchanged.

- [ ] Exact candidate hosted CI and the PostgreSQL preservation case.
- [ ] Owner-selected release and production verification.
- [ ] R2's real trading-day observation and existing 005930 conflict decision.

No provider calls, historical price replacement or production deployment were performed. [Adopted plan](../superpowers/plans/2026-12-13-r2-release-functional-gaps.md) · [Roadmap](../ROADMAP.md#6-r2--일일-연구-베타-완성)

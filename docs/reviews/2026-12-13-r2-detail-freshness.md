# R2-07A stock detail freshness

The stock detail page displays the admitted data date, the latest confirmed trading date, update failures and a manual refresh. Issue [#156](https://github.com/sihioov/Lagrange/issues/156) targets `develop`.

## Behavior and source verification

The server route reads the detail and memberships once. A matching READY instrument and generation permits one snapshot-pinned `1m` chart read. Missing or mismatched membership and unavailable chart metadata preserve the signal and show unverifiable freshness. The failed request target remains separate from the confirmed trading date. Intraday mode reuses the same membership response.

The refresh button starts one router transition and remains disabled while pending. The current report stays visible until the response arrives. Existing login recovery handles expired sessions. The change adds no timer, provider request, API endpoint or subscription in OFF mode.

Verified on 2026-12-13 at `0c1ec8687e7a75cea7bcd07b515283ca9e406622`, based on `98986b4be0c1f24e97dbd51acfef7f6c29c63854`. Independent review accepted patch SHA-256 `e8a78c83e7539dc54bf5e9e3d3776df37733c111c90a7c786cb0d3d0f294410c`.

| Check | Result |
| --- | --- |
| Web workspace lint and typecheck | Passed |
| API-server workspace `openapi:check` | Passed |
| `npm test --workspace @lagrange/web -- tests/stock-beta-intraday-page-seam.test.tsx tests/owner-beta-equity-signals-surface.test.tsx` | 44 passed across 2 files |
| Independent correctness and comment review | Passed |
| `git diff --check` | Passed |

The first executable route test run had three fixture expectation failures. Matching OFF membership and request-range-correct chart fixtures resolved them. Earlier Vitest starts were blocked by read-only runtime and temporary paths before any tests ran. The recorded focused run used `TMPDIR=/tmp` and the existing shared heavy-check lock. A separate recorded rerun at `0c1ec8687e7a75cea7bcd07b515283ca9e406622` confirmed the same 44 tests passed. No local browser or Web build was run.

A synthetic direct-detail probe on archived `98986b4` passed with intraday OFF. It asserted one detail read, zero membership reads, zero chart reads and a disabled stream provider. The candidate route tests assert one detail, one membership and one pinned chart read for a matching READY row. A missing or mismatched membership skips the chart. These are per-render request counts, not a latency benchmark.

The existing hosted browser case is now named `renders chart and detail freshness and refreshes latest data on demand`. It checks the 2026-08-28 actual date, 2026-08-30 failed target and 2026-08-31 confirmed date. It checks pending retention, a new date and signal, removal of the failure, one RSC refresh, no idle metadata reads or OFF intraday activity, and expired-session recovery. The synthetic update receives a new snapshot identity. Existing case counts are unchanged.

## Remaining acceptance

- [x] Candidate hosted Web tests, build and the extended Chromium case. Completed 2026-12-13 at `0c1ec8687e7a75cea7bcd07b515283ca9e406622`. [Web job](https://github.com/sihioov/Lagrange/actions/runs/49070736017/job/150943490373). The named OFF-lane case passed once without retry. Cleanup and port reservation both passed.
- [ ] PR required CI, including Paper image integration. Updating the PR description triggered the workflow's `edited` event. It canceled [the original PR run](https://github.com/sihioov/Lagrange/actions/runs/49070759613) and started [its replacement](https://github.com/sihioov/Lagrange/actions/runs/49072904154) on the same head. The original branch push run and its passed Web proof remain valid. The canceled run is not a product-test failure.
- [ ] Owner screen acceptance before merge.
- [ ] Owner-selected production release and real-data readback.

The committed receipt helper accepts only the direct job name `web`. The reused job is named `full-ci / web`, so a local copy accepted those two exact names and retained every revision, case, attempt and cleanup check. The existing helper defect is [#159](https://github.com/sihioov/Lagrange/issues/159).

The API contract and deployment structure are unchanged. Architecture diagrams are unchanged. The separate R2-05A correction is [PR #157](https://github.com/sihioov/Lagrange/pull/157). [Adopted plan](../superpowers/plans/2026-12-13-r2-release-functional-gaps.md) · [Roadmap](../ROADMAP.md#6-r2--일일-연구-베타-완성)

# ETF11 daily research path

Owner adopted ETF11 research acceptance before Paper-specific preparation on 2026-12-01.
The target is the commit adding this record, based on PR #92 at `9ea1c466`.
These repairs add no service, table, provider, or endpoint. Existing stocks, R4, backups,
data rights, and required release gates remain intact.

## Publication and overview

The Daily snapshot selects the automatic publication, but the overview could show an older manual
result and overlook the only active opted-in configuration. The existing response now owns
`published_run_id` beside its date and time. The overview reads that exact authorized detail.
It retains the current reservation independently, so a failed or pending run cannot hide the last
successful publication. Explicit configuration and history selection remain available.

Polling cannot promote a new publication until the server installs its matching report.
A failed refresh can retry. A changed publication or overview/history mode resets the panel before
its first render. A published report also suppresses the empty-history warning.
Strict API and Web schemas require a matched release.

## Wholeflow verification

The existing verifier rejected V3 and required 62 migrations. It now uses the canonical V2/V3
inventory and a nonempty exact source-derived version, success, and SHA-384 ledger, including after
restore. The helper is source-pinned. HTTP readback must identify the exact successful publication.

## Executed checks and remaining gates

- Focused Web Vitest passed all 35 tests across the recommendation page, Daily contract, display,
  and transport files. Selection and empty-history regressions failed before their repairs.
- OpenAPI route/spec synchronization, 105-operation lint, generated TypeScript checks, Rust
  formatting, changed Web Biome checks, fixture syntax, and whitespace checks passed.
- Wholeflow fixture and migration checks passed all 37 tests, with independent source review.
- Both architecture PNGs were rendered locally using the pinned image, with no network and a
  768 MiB container limit. PNG structure, CRC, dimensions, and absence of source metadata passed.
- Local `cargo check --package api-server --lib --locked --offline` stopped when a dependency
  exceeded its 768 MiB process address-space limit. Web `tsc --noEmit` stopped at its 384 MiB heap
  limit. Neither check passed. Root-only source ownership tests could not run without local sudo.
- Final independent API/Web review passed after the polling and render-transition repairs.
  An in-memory probe of the actual page and panel passed eight scenarios. This is not browser proof.
  New Playwright cases cover unacknowledged refresh and reload of blocked/stale states, but have not
  run in a browser yet.

Existing hosted CI must compile and type-check this revision, run browser and database checks,
and pass `required` including `paper-image-integration`. Prior PR #92 CI is not this revision's proof.
Actual candidate publication and restore, Owner deployment, three consecutive unattended trading
days, and normal Owner screen acceptance remain open. No deployment or product completion is claimed.

## First hosted check and fixture repair

[CI 46661050856](https://github.com/sihioov/Lagrange/actions/runs/46661050856) tested `911b4aba`.
Its Web typecheck found eight errors in the new test fixtures. The detail maps inferred the manual
run shape, and the list helper accepted only that shape. Daily fixtures use their separate nested
input contract. `FixtureRun` now names both fixture shapes and the detail maps select that union.
No production type or payload changed. Ten extracted fixture scenarios reproduced the eight errors
before the repair and compiled without errors afterward. The 22 page tests and focused Biome passed.
The complete hosted retry remains required. Other first-run jobs were still running at this record.

## Browser inventory repair

[CI 46663905368](https://github.com/sihioov/Lagrange/actions/runs/46663905368) tested `474466d0`.
Web typechecking, the production build, and the four isolated Chromium checks passed. The full
browser harness stopped before its lanes ran because the new regression case was absent from its
expected counts. Actual Playwright discovery listed 173 cases, including 12 recommendation cases.
The production comparator reproduced only the file-count and off-lane-count mismatches, with no
missing or extra cases. The count declarations and aggregate test expectations now include that
case. Existing identity, skip, overlap, and actual-case exclusions remain enforced.
Independent review passed. The existing harness collected all five real Playwright lists and
accepted 173 full cases, 159 off-lane cases, and 14 stream-lane cases, with the single approved
overlap and actual case excluded. All 38 runner tests passed with local loopback access.
The failed run was cancelled so its image build would not delay the corrected candidate.
Discovery is not browser execution; the corrected candidate still requires the full hosted gate.

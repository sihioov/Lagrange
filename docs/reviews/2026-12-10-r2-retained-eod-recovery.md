# R2-08/09 retained ETF11 EOD and Owner V2 recovery

Read-only production observation on 2026-12-10 KST, before the 16:30 capture.
The installed revision was `6ecd3ff619e7432a3d6c429845ea1e910c94745c`.
The fixes in this PR start from develop `384b5389`. [Issue #103](https://github.com/sihioov/Lagrange/issues/103)

## Legacy KRX/KR publication

The active timer uses `kis-daily-production.sh --raw-source --action-supply --execute`.
There were 80 price-bearing KIS Raw dates through December 9 and 69 independent
Owner Beta Daily admissions through December 9. The legacy store had 22
normalized bundles through September 14. Its latest credentialed KRX/KR EOD
DB row was also September 14, beyond the four-day health limit.
[Timer wrapper](../../scripts/ops/kis-daily-production.sh)
[Freshness query](../../data-pipelines/collectors/src/worker.rs)

The legacy recovery prepass normalizes the entire committed KIS EOD scope
before trying the requested date. The September 15 bundle contains a target
cash dividend for ETF `153130`. The legacy action contract requires fields
this response does not provide, and the normalizer refuses the event.
An earlier production run reproduced the refusal. Calling the existing
`--once` or `--backfill-session-dates` reaches the same prepass.
[Recovery prepass](../../data-pipelines/collectors/src/pipeline.rs)
[Action rule](../../crates/market-data/src/normalize.rs)
[Wave133 record](../ROADMAP.md)

The December 7, 8, and 9 wire bundles each have 11 bars, 11 references, one
calendar file, and 77 KSD files. Each KSD response has marker `E` and zero
rows. The manifest and batch metadata matched and the checked file hashes
matched. There are six KSD paths and seven request classes. Paid-in capital
has two classes distinguished by `GB1`. The evidence covers the fixed 11
symbols and exact requested date. The September 15 actions use the older
whole-market scope, and its positive cash dividend remains evidence.

A later coordinator query used an explicit read-only transaction against the
admitted `daily_sources[-1].calendar` entry where `civil_date = range_end`.
For December 8 and 9, the selected calendar copy shared the day's first-bar
`batch_id`, had copy depth 1, and resolved to an original whose batch date was
the target date. For December 7, the selected calendar record was a separate
same-day original with a different `batch_id` and copy depth 0; the December 7
EOD calendar-copy lineage remains unverified. These lineage results establish
neither action agreement, request validity, nor replay success.

The database sink commits a single validated bundle in one transaction.
It has no previous-date prerequisite. `research-worker --publish-retained-eod
--date YYYY-MM-DD` selects a single committed trading day under the active
entitlement, verifies the 11 bars and references, and checks all seven KSD
classes for each symbol. It reuses the existing normalizer and transaction.
The command constructs no KIS client. The September gap remains open, as does
repair of the cumulative Curated dataset. This command can refresh the
existing legacy EOD health gate for a fresh eligible date. A one-shot
publication is not an unattended market-session pass.
[Single-day publication](../../data-pipelines/collectors/src/pipeline.rs)
[Transaction](../../data-pipelines/collectors/src/sink.rs)

### PR #143 retained-publication eligibility

The retained CLI compares the selected EOD with all overlapping complete
per-symbol and whole-market chains under the configured entitlement. It
compares all seven action classes for the eleven ETFs on the target civil date.
Truncated chains contribute neither rows nor absence. The existing canonical
normalizer publishes a documented, agreed bonus issue as a split. It still
refuses unsupported events. The price-only Daily path retains its cash-only
rule and coverage requirements.

For retained inline calendars, the recorded request must match
`chk-holiday` with TR ID `CTCA0903R` and the target date as `BASS_DT`. The
`CTX_AREA_FK`, `CTX_AREA_NK`, and request `tr_cont` values must be blank.
The collector uses GET. Raw request metadata records the endpoint, query, and
headers. Historical range normalization still accepts a shared calendar
request across covered sessions. A retained copy must match its committed,
same-day dedicated original, including the request, content hash, entitlement,
and retrieval time. The CLI rejects an earlier original before writing.

The CLI selects and compares from one bounded `kis/kr` snapshot. A copied
calendar uses a bounded `kis-calendar/kr` snapshot as well. Each scope uses
the existing action supplier limits of 8 MiB per manifest, 128 records,
8,192 files, 128 KiB per payload, and 64 MiB of retained bytes. The reader
checks the entire committed scope, including records outside the requested
date or entitlement. Snapshot capture and its rechecks can read those bytes
three times. The shared locks stay held through publication. The installed
`research-worker` image runs as UID 10001, the documented Raw owner. The
publication bundle uses the captured wire bytes and the canonical writer's
verified readback. Existing normalized-store recovery and write rules apply.
[Scan limits and capacity checks](../runbooks/kis-action-range-raw.md#raw-누적량-점검).

The earlier fixture set covered empty EOD versus a complete range reporting
a dividend, invalid inline calendar metadata, and an earlier calendar original.
The 2026-12-10 follow-up tests in `29191e4` cover an agreed and a conflicting
bonus issue across range scopes, reuse of the first historical calendar
request, and oversized manifests and payloads for both wire scopes. The
oversize fixtures leave committed size metadata small to check the actual
file bound. The rejection tests check both normalized scopes and use the
disposable database fixture when `DATABASE_URL` is set. Hosted execution and
independent review of the revised candidate are tracked in PR #143.

Production capacity at this revision, replay of December 7 through 9, current
health, and Owner acceptance remain open. The selected dates' individual
file counts do not establish that both full scopes fit the scan limits.

### Operator acceptance after release approval

1. Verify the installed immutable release and image ID by the existing
   release procedure. Select a recent confirmed session with retained Raw.
   December 9 is the concrete inspected example. Observe it as a diagnostic
   if it has aged out of the health window.
2. Coordinate the calendar side effect before running the command. The
   publication advances the shared legacy KRX calendar for an eligible
   session. A running Owner V2 scheduler can then enqueue a provider-backed
   incremental job. Use the Owner-approved maintenance window and coordinate
   this worker before writing either the EOD bundle or a standalone calendar.
3. Use the installed release dotenv, the installed release SHA, and the
   existing `lagrange-station` project. Run the secure release preflight,
   then the one-shot. Substitute the session if a newer session has been
   checked and approved. Repeat with the same date to check idempotence.

   ```bash
   set -e
   cd /opt/lagrange/current
   export LAGRANGE_CODE_COMMIT="$(basename "$(readlink -f /opt/lagrange/current)")"
   export LAGRANGE_ENV_FILE="$PWD/deploy/compose/.env"
   export RANGE_RAW_BATCH_ID=compose-config-disabled
   scripts/ops/validate-production-config.sh --scope release --env-file "$LAGRANGE_ENV_FILE"
   docker compose --project-name lagrange-station --env-file "$LAGRANGE_ENV_FILE" \
     -f deploy/compose/compose.yml run --rm --no-deps --pull never research-worker \
     --publish-retained-eod --date 2026-12-09
   scripts/ops/post-backfill-health.sh --scope release --check
   ```

4. Require the first one-shot to report `published` and the repetition to
   report `already_published` for the same canonical batch.
   In a read-only transaction, compare the four credentialed KRX/KR rows for
   that batch, the unchanged September 15 EOD gap, and the matching target
   session in `trading_calendars`. Check that the health gate exits zero if the
   session is still fresh. Keep the Curated generation and full historical
   replay as separate checks.

## Registered equity

`005930.KRX` was the sole READY membership. Its admitted generation 1 had
261 observations ending October 6. Its published signal also ended October 6.
The DB admission pins matched the artifact manifest, candidate bytes, and
exact Raw manifest line. The admitted candidate's October 6 close matched the
original unadjusted KIS data. That original six-window capture requested May 3,
2025 through October 6, 2026. Its retrieval was October 7 at 02:12:15 KST.

The 27 subsequent incremental jobs ended in `INCREMENTAL_OVERLAP_CHANGED`.
Their target dates were October 7, 21, and 22. All 27 retained incremental
bundles have an October 6 close different from generation 1. Open, high, low,
and volume match generation 1 for that date. The first changed observation
was retrieved October 7 at 16:30:01 KST. The newest retained observation is
October 22. The hash-checked unadjusted responses also show a close and volume
disagreement on October 7 and a volume disagreement on October 22.
The first observations on those dates arrived just after 16:30 KST.
Later captures differ. The 16:30 gate determines which session can be
requested. It supplies no revision or finality authority for these conflicts.
All affected requests used `FID_ORG_ADJ_PRC=1`.
[Overlap rule](../../crates/market-data/src/owner_equity_v2.rs)
[Ownership and request limits](../runbooks/owner-managed-equity-universe-v2.md)

The scheduler reads provenance-bound `trading_calendars`, whose latest
confirmed session was October 22. The independent Daily admission calendar is
a different projection. A verified dedicated calendar Raw source exists for
December 9. The standalone calendar bootstrap's reuse mode is current-day only.
After coordination, it can reuse the next confirmed day's existing source
with zero GETs. The single-day legacy publication can project the chosen
eligible historical session with its existing lineage.
[Scheduler](../../crates/job-queue/src/owner_equity_v2/schedule.rs)
[Calendar reuse procedure](../runbooks/stock-beta-intraday-quotes.md)

### Owner decision and next verifiable check

An exact replay verifies the conflict and consumes zero GETs. The existing
V2 merge refuses a differing overlap, and the retained V2 scope ends on
October 22. Before asking for data, resolve the authority for the unadjusted
October 6 close. Any stitched recovery must also resolve the October 7 and
October 22 disagreements. A correction needs an explicit, auditable
generation transition that preserves the prior admitted artifact and Raw.
The newer retrieval time alone supplies no precedence. The ordinary READY
retry endpoint cannot settle this conflict.

After an approved correction contract is selected, one narrow same-provider
option is the existing original-price daily chart for `005930`, October 6
through a verified post-close session, and the reference quote for identity.
For December 9 or 10 the inclusive interval fits the single 100-calendar-day
window. The existing per-job limit is one bars GET and one reference GET.
Coordinate the provider operation centrally under the existing private,
Owner-only KIS entitlement and shared rate limits. Approve any authoritative
replacement snapshot and its scope before collecting or publishing it.
The two-GET limit covers the normal incremental request, not a separate full
replacement history or an investigation with repeated requests.

After recovery, compare the admitted generation's last session in the
membership GET with `snapshot.as_of` in the Owner V2 latest-signals GET.
Use that snapshot in the `005930.KRX` chart GET and compare its `as_of` and
last bar. Verify the same date on `/stock-beta` and the stock chart after a
normal Owner login. For ETF11, compare the separate Daily state and
recommendation-detail GET with the publication ID and input date displayed on
`/recommendations`. An operator replay does not count as a new unattended
session. Record the timer, admission, publication, API, and screen on each
subsequent qualifying session. [API routes](../../crates/api-server/src/http/mod.rs)

## Verification status

Production evidence came from read-only SQL, installed unit and container
identity, and hash checks of the mounted Raw and candidate files. There were
zero provider calls, production database writes, or settings changes.
The fixtures check all 77 action cells, invalid scope, incomplete pagination,
and publication and replay with the earlier dividend gap preserved. The
date-scoped PostgreSQL check uses the existing disposable DB fixture.
The local scoped Cargo run was killed during Polars compilation before tests
ran. All 13 production containers remained healthy. Hosted test, release,
production publication, and Owner screen evidence are pending.

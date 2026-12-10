# R2-08/09 retained ETF11 EOD and Owner V2 recovery

Read-only production observations on 2026-12-10 KST, before and after the 16:30 capture.
The installed revision was `6ecd3ff619e7432a3d6c429845ea1e910c94745c`.
The fixes in PR #143 started from develop `384b5389`. [Issue #103](https://github.com/sihioov/Lagrange/issues/103)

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
disposable database fixture when `DATABASE_URL` is set. The revised candidate
`e87c541d` passed [required CI](https://github.com/sihioov/Lagrange/actions/runs/48491358773/job/149021163116),
including Paper image integration. PR #143 merged into `develop` as
`485b7a6236612226c739994331374a27ad8547e5` on December 10 at 17:53:48 KST.

On December 10 after the close, a read-only check found one same-entitlement
KIS EOD bundle for the date. Its calendar copy matched the same-day dedicated
original's bytes, pins, and exact ordered request. The copy resolved to the
original in one hop. The retained Raw and the independent Daily admission both
confirmed the official KRX session as `TRADING`. The latest confirmed session
in the shared calendar used by the V2 scheduler was still October 22.

All 77 exact-day, per-symbol KSD pages had marker `E` and zero rows. The
87-entry KIS EOD manifest contained no other same-entitlement action query
covering December 10. The independent Daily admission covered 77 cells
across 11 symbols and seven action classes, with 77 pages and zero
cash-dividend entries.

The 16:33 KST read-only scope count fit the candidate's limits. The KIS EOD
scope had 87 batches and 5,272 files. Its manifest occupied 2,920,645 bytes.
The largest recorded file size was 32,769 bytes. The manifest, batch metadata,
and declared payload sizes totaled 12,460,022 bytes. The calendar scope had
18 batches and 18 files totaling 86,310 bytes on the same basis. These are
Raw scan counts. [PR #145](https://github.com/sihioov/Lagrange/pull/145)
tracks a separate Paper file-descriptor ceiling.

December 10 has post-close retained evidence for the operator check. Native
canonical replay, the actual scan and limits at execution, SQL publication,
the legacy freshness health check, and isolated restore remain unverified.
Replay of December 7 through 9 and Owner acceptance remain open.

### Operator acceptance after release approval

1. Verify the installed immutable release and image ID by the existing
   release procedure. Select a recent confirmed session with retained Raw.
   December 10 is the post-close inspected example. Use the session the
   Owner approves. Treat an older session outside the health window as a
   diagnostic.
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
     --publish-retained-eod --date 2026-12-10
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
They requested sessions through October 7, 21, or 22. The retained-only
replay matched each incremental batch to its job and verified its
entitlement, original-price request, instrument identity, and Raw hashes.
Across six verified KIS calendar originals, it found all 221 requested
open-session observations. All 28 batches used `FID_ORG_ADJ_PRC=1`.

The full comparison found four differing date and field pairs.

| Session | Field | Counts by distinct value |
| --- | --- | --- |
| October 6 | Close | 27 increments and 1 admitted observation |
| October 7 | Close | 26 and 1 |
| October 7 | Volume | 26 and 1 |
| October 22 | Volume | 13 and 1 |

The newest increment was retrieved on December 7 KST and contained bars
through October 22. Comparing only gen1 and that increment finds the
October 6 close. That comparison misses both October 7 fields and the
October 22 volume. An independent rerun reproduced the report byte for byte
and confirmed that the comparison detects an added differing date and field.

The first differing October 6 close and the first disputed October 7
observation were retrieved October 7 at 16:30:01 KST. The two October 22
volume samples were retrieved October 22 at 16:30:39 and October 23 at
02:35:18 KST.
[Overlap rule](../../crates/market-data/src/owner_equity_v2.rs)
[Ownership and request limits](../runbooks/owner-managed-equity-universe-v2.md)

The scheduler reads provenance-bound `trading_calendars`, whose latest
confirmed session was October 22. The independent Daily admission calendar is
a different projection. Verified dedicated calendar Raw sources exist for
December 9 and 10. The standalone calendar bootstrap's reuse mode is
current-day only.
After coordination, it can reuse the next confirmed day's existing source
with zero GETs. The single-day legacy publication can project the chosen
eligible historical session with its existing lineage.
[Scheduler](../../crates/job-queue/src/owner_equity_v2/schedule.rs)
[Calendar reuse procedure](../runbooks/stock-beta-intraday-quotes.md)

### Owner decision and next verifiable check

The retained replay used zero GETs. The existing V2 merge refuses a
differing overlap. Authority for the four disputed fields remains unresolved.
The 16:30 gate establishes session eligibility, and retrieval time records
when the response arrived. Neither establishes which values should be
admitted. A correction needs an explicit generation transition that preserves
the prior admitted artifact and Raw. The approval must bind the prior
admission, the selected Raw batch and file hashes, the entitlement, and
the exact fields authorized for replacement. The ordinary READY retry
endpoint cannot settle this conflict.

If an Owner-approved release and calendar publication make a new session
eligible for the ordinary V2 scheduler, inspect the resulting job's committed
Raw first. If the overlap guard refuses the job, the same batch can support
offline comparison with zero additional GETs. If the overlap agrees, the
ordinary path can admit a generation and publish a signal.
`owner-equity-v2-runner --once` processes the ordinary queue and offers no
compare-only guarantee. A fresh compare-only request needs a separately
gated preview when no matching fresh retained pair exists.

If the Owner approves a new capture, one narrow same-provider option is
the existing original-price daily chart for `005930`, October 6
through a verified post-close session, and the reference quote for identity.
For December 9 or 10 the inclusive interval fits the single 100-calendar-day
window. The existing per-job limit is one bars GET and one reference GET.
Coordinate the provider operation centrally under the existing private,
Owner-only KIS entitlement and shared rate limits. An approved compare-only
capture can be reused if the Owner later approves the pinned correction.
The two-GET scope covers one chart and one reference.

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
ran. All 13 production containers remained healthy. The PR's required hosted
checks passed. Release, isolated restore, production publication, freshness
health, and Owner screen evidence are pending.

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
same-day original with a different `batch_id` and copy depth 0. That
admission-only query did not verify the December 7 EOD calendar copy, action
agreement, request validity, or replay.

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

### December 7–9 retained EOD readback

On December 10 at 22:25–22:32 KST, readback found one actual EOD bundle and
one same-day calendar copy on each of December 7, 8, and 9. Each copy matched
the stored exact request, original link, sizes, hashes, and single open
target row. Each date had zero normalized EOD batches, normalized calendar
batches, credentialed DB data rows, calendar history rows, and shared
calendar projections. The earlier December 7 Daily admission had selected a
separate same-day original.

The KIS snapshot held 87 entries and 5,272 file records. Each EOD bundle
contained its own 77 exact-day KSD files. No other same-entitlement action
request covered December 8 or 9. One per-symbol capture covered December
5–7 and had a recorded capture time 111 seconds after the December 7 EOD
batch. A separate bounded comparison of the manifest and source files
checked both `GB1` classes and all 77 logical cells in that overlap. Each cell
had one terminal `E` page and zero rows. Each page's size and hash matched its
manifest. All 77 cells agreed, with zero conflicts and zero incomplete cells.

The calendar and SQL readback helper SHA-256 is
`aa042eb6dec0c8163b4531f0e26a06a5a50eca242c464f15dc9a4b67de49edad`.
The native publisher, actual SQL publication and freshness check, September
15 gap, and unattended acceptance remain open.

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

### PR #149 source and hosted verification

[PR #149](https://github.com/sihioov/Lagrange/pull/149) merged into `develop`
on December 10 at 23:42:28 KST as `22f26d45e5cf2da62fc1239d162eb194a35e60c2`.
The merge tree matches reviewed head `c7c26340f66d89be464f75b92a6df3bbc3e39681`.
PR required CI, `develop-required`, and Paper image integration passed.
The Web retry passed 170/170 and 14/14 checks.
[PR required](https://github.com/sihioov/Lagrange/actions/runs/48540883343/job/149236260766) ·
[Develop required](https://github.com/sihioov/Lagrange/actions/runs/48540883343/job/149236377223) ·
[Paper image integration](https://github.com/sihioov/Lagrange/actions/runs/48540883343/job/149132892764) ·
[Web retry](https://github.com/sihioov/Lagrange/actions/runs/48540883343/job/149226408483).

The real research-worker image passed the cold and repeat copied-calendar
fixture through the release overlay. The cold run wrote four credentialed
rows for the fixture date with the expected calendar lineage and preserved
the earlier gap. The publisher's provider-wire inputs were read-only. The
wire files matched before and after the cold run. The repeat returned
`already_published` and preserved the committed Raw and DB state.
[Research worker smoke](https://github.com/sihioov/Lagrange/actions/runs/48540885461/job/149132425672).

### December 10 live readback

The late-evening read-only check found one retained wire EOD batch for
December 10 and zero normalized EOD or calendar batches, credentialed DB
data rows, calendar history rows, or shared calendar projections for that
date. The Owner V2 check found no matching job or capture. The legacy
publication remained absent even though the independent ETF11 Daily path
was at one verified unattended session out of three. The Owner had
confirmed the December 9 screen and later confirmed the December 10
recommendation date and masked run ID.
[Timer and Owner confirmations](2026-12-10-r2-08-timer.md#1210-장-마감-후속-관찰).

### December 11 live readback

The exact-day readback found one same-day wire EOD batch for December 11.
It found zero normalized EOD or calendar batches, credentialed DB data rows,
calendar history rows, or shared calendar projections for that date. The
latest eligible date in the shared V2 calendar was still October 22. The
Owner V2 readback found zero matching December 11 jobs or committed
`005930` chart/reference pairs. The independent ETF11 Daily path reached
two of three unattended sessions.
[December 11 ETF11 operating receipt](2026-12-10-r2-08-timer.md#1211-etf11-두-번째-무인-발행).

At 03:06:47 KST on December 12, the Raw check covered the 100-file wire
batch from the December 11 session. It verified 11 exact-day bars, 11 matching reference quotes, and
77 of 77 complete KSD cells with zero rows. No other retained
same-entitlement action request covered December 11. The measured KIS
scope of 88 batches and 5,372 files fit the native input caps. Those
counts describe the readback sample. Native selection, normalization,
and publication remain unverified.

The `release/0.1.0` branch is pinned to
`22f26d45e5cf2da62fc1239d162eb194a35e60c2`, and its release-cut provenance
check passed. On December 12 the Owner approved deploying this revision and
enabling recurring publication after verification, including the PostgreSQL
network transition and ordinary stock lookups. The four disputed historical
stock fields remain unresolved. The operating readbacks are from the existing release.
[Release cut verification](https://github.com/sihioov/Lagrange/actions/runs/48843673992/job/150190125723).

At the time of the December 11 readback, deployment, native whole-flow
execution, protected V2/V3 manifest readback and the whole-flow isolated
restore were still open for this publication path. The
December 12 backup and its isolated restores were a separate operating
receipt. The full unattended trading-date and Owner stock correction
criteria also remain open.
[December 12 backup and restores](2026-12-10-r2-nightly-backup-recovery.md#december-12-attended-backup-and-recovery).

### December 12 production cutover

At 16:46 KST the production intake verified the signed images for
`v0.1.0` at `22f26d45e5cf2da62fc1239d162eb194a35e60c2`.
The image import and Compose preflight passed with the first Daily session
still set to November 26. The tag, required CI and Paper image integration
passed on this revision. [Tag checks](https://github.com/sihioov/Lagrange/actions/runs/48929848357) · [Signed image delivery](https://github.com/sihioov/Lagrange/actions/runs/48902792764).

The attended release switch completed. PostgreSQL retained its existing data
volume and joined the internal publication network. At 16:53 KST all 13 serving
containers matched their signed image IDs, were healthy and had zero restarts
since creation. The HTTPS health endpoint returned 200. The simulation start,
Daily enable and final release check all passed. The Daily control row showed
epoch 8, enabled, with the original first session.

The old collection timer was disabled. The new unit was installed with Raw
collection, action supply and retained EOD publication selected. The installer
requires activation before 16:30 KST. Its preflight passed and the host scheduled
one activation for December 13 at 00:05 KST. At the time of this check the
production collection timer was still disabled. Both backup timers were
disabled and inactive.

After the switch the read-only database check found one READY registered
equity and zero active incremental jobs. The latest credentialed KRX/KR
session was September 14, the eligible shared calendar ended October 22, and
the registered equity admission ended October 6. The next scheduled trading
session is December 14. Its automatic publication, exact-date database rows
and freshness check remain to be observed. ETF11 unattended acceptance
stands at two sessions.

### December 13 publication timer activation

At 00:05:01 KST on December 13 the activation service reported
`ENABLED_ACTIVE` for production `22f26d45`. The systemd manager recorded
a clean exit and `JOB_RESULT=done`. The production timer was enabled and
waiting. Its next trigger was Sunday, December 13 at 16:30 KST. The release
calendar selects Monday, December 14 as the next trading session.

At 00:08 KST all 13 serving containers were healthy on their signed image
IDs with zero restarts. The HTTPS health endpoint returned 200. The old
collection timer and both backup timers were disabled and inactive.

At 16:50 KST on December 14, the scheduled readback will check the outcome
of the regular 16:30 publication, the four credentialed KRX/KR rows for that
date, the corresponding calendar history and projection, and EOD freshness.

### December 14 regular publication readback

On December 15 at 15:48 KST, an unprivileged read-only check inspected
installed release `22f26d45e5cf2da62fc1239d162eb194a35e60c2` (`v0.1.0`). All
13 serving containers were healthy with zero restarts and `OOMKilled=false`.
`lagrange-kis-daily-22f26d4.timer` was the only enabled KIS daily timer. The
legacy `6ecd3ff` timer and both backup timers remained disabled and inactive.
On Sunday, December 13, the timer fired at 16:30:09 KST and exited cleanly
with `NO_SESSION date=2026-12-13` without invoking a worker or KIS.

On Monday, December 14, `lagrange-kis-daily-22f26d4.timer` triggered
`lagrange-kis-daily-22f26d4.service` (`InvocationID`
`4c2546ed93ec475b92bee510b6e6d703`) at 16:30:08.452451 KST and completed at
16:34:39.365196 KST with `ExecMainStatus=0` and `Result=success`. The systemd
Timer D-Bus properties (`LastTriggerUSec=1797233408452451`,
`LastTriggerUSecMonotonic=9607395375447`) matched `KIS_DAILY_TIMER_TRIGGER`
and `KIS_DAILY_RETAINED_PUBLICATION_COMPLETED` to the microsecond, confirming
the PR #144 timer-binding fix on the first `v0.1.0` scheduled session. All
six ordered same-day proof markers were present: fresh wire EOD batch
`d20f1292-950b-45d0-ba71-2aa3ef611f96` and wire calendar batch
`3dcd1a6a-c6d4-4bd1-b89b-35f20c68938c` (`16:32:41` KST), action supply
`5daf3ff8-99ca-4a43-b302-afee21368cc6` (`RAW_CAPTURE_INDEPENDENTLY_VERIFIED`,
`16:34:29` KST), capture completion (`16:34:35` KST), retained publication
`abbfdaa3-becf-5fd4-8828-2d20ecda02f4` (`outcome=published`, `publication=true`,
`curated=false`, `db=true`, `16:34:36` KST), and publication completion
(`16:34:39` KST).

An explicit `REPEATABLE READ READ ONLY` transaction against production
PostgreSQL verified the December 14 rows committed at `16:34:36.099798` KST
with `retrieved_at = 2026-12-14 07:30:18+00` (`16:30:18` KST) and
`source_batch_id = abbfdaa3-becf-5fd4-8828-2d20ecda02f4`:

| `kind` | `source_file_name` | `bytes_size` | `content_sha256` | `fetch_mode` |
| --- | --- | ---: | --- | --- |
| `CALENDAR` | `calendar.json` | 635 | `ba5f91e9106f6e621410b3a7196ec6155d5bc40f94367dd2b506905c43920d23` | `credentialed` |
| `CORPORATE_ACTIONS` | `corporate-actions.json` | 17873 | `40c1e39be68977f19280216c5bd93b92d347e77d8fc45ca14baeefa8cf15868a` | `credentialed` |
| `EOD` | `bars.json` | 19996 | `74542affcb6248093dcc51822788c1d565fc9dcd15dd116d5ae2327cb8f07ec7` | `credentialed` |
| `REFERENCE` | `reference.json` | 19009 | `15a7cffed2a233fbced09de11c9631c28774facd26350657f7f6e9d20ed130b5` | `credentialed` |

The shared `trading_calendars` and `trading_calendar_versions` tables both
advanced from `2026-10-22` to `2026-12-14` (`session_type=TRADING`,
`source_batch_id=5f80eeb1-7108-52b0-8403-3718a51bf80d`, same `content_sha256`
`ba5f91e9...`). The historical `2026-09-15` EOD gap remained intact, with
credentialed `KRX/KR` `EOD` dates jumping from `2026-09-14` to `2026-12-14`.
Reproducing the `research-worker` freshness SQL at `2026-12-15 15:50:35` KST
gave `age_seconds = 84017.666` (about 23.3 hours), within the default
`345,600`-second (4-day) ceiling. In parallel, the independent ETF11 Owner
Beta Daily path admitted `2026-12-14` (`2,524` sessions, `27,764` bars at
`16:38:02` KST) and published 11 recommendation items (`SUCCEEDED`, epoch 8,
`16:41:34` KST).

Unprivileged access limits kept four root-only checks unverified in this
pass: executing `scripts/ops/post-backfill-health.sh --scope release --check`
and checking `.env` overrides (`/opt/lagrange/current/deploy/compose/.env` is
`root:root 0600`), verifying running image IDs against
`/opt/lagrange/current/.lagrange-release-manifest` (`root:root 0600`),
cross-checking normalized Raw manifest files under `/var/lib/lagrange/data`
(`root:lagrange 0750`), and reading host `service-status` snapshots under
`/var/lib/lagrange/service-status` (`root:root 0700`).

Two downstream defects surfaced during the same read-only DB check and are
tracked separately from `#103`:

- `service_status.rs` `CALENDAR_SQL` inner-joins `trading_calendars` to
  `data_batches` on `source_batch_id`. Because copied-calendar publication
  writes `5f80eeb1...` to `trading_calendars` and `abbfdaa3...` to
  `data_batches` with identical `content_sha256`, `CALENDAR_SQL` drops
  `2026-12-14` and still reports `2026-10-22` ([Issue #188](https://github.com/sihioov/Lagrange/issues/188)).
- Advancing `trading_calendars` to `2026-12-14` triggered `owner-equity-v2-runner`
  at `16:35:03` KST to run `INCREMENTAL` jobs (`requested_through=2026-12-14`,
  `expected_generation=2`) for both `005380.KRX` and `005930.KRX`. Both jobs
  failed with `INCREMENTAL_OVERLAP_CHANGED` within 1.2 seconds, leaving both
  memberships at generation 1 and `owner_equity_signal_snapshots` pinned at
  `2026-10-06` ([Issue #189](https://github.com/sihioov/Lagrange/issues/189)).

### Operator acceptance after release approval

1. Before full release startup targets a changed `owner_only` V2 worker,
   review the existing V2 work, approved project, and KIS read authority.
   Then follow the existing release procedure and verify the installed
   immutable release and image ID. Select a recent confirmed session with
   retained Raw. December 10 is the post-close inspected example. Use the session the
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
2025 through October 6, 2026. Its recorded capture start was October 7 at
02:12:15 KST.

The 27 subsequent incremental jobs ended in `INCREMENTAL_OVERLAP_CHANGED`.
They requested sessions through October 7, 21, or 22. The retained-only
replay matched each incremental batch to its job and verified its
entitlement, original-price request, instrument identity, and Raw hashes.
Across six verified KIS calendar originals, it found all 221 requested
open-session observations. All 28 chart captures used `J` for KRX, `D` for
daily bars, and `1` for original prices.

The full comparison found four differing date and field pairs.

| Session | Field | Counts by distinct value |
| --- | --- | --- |
| October 6 | Close | 27 increments and 1 admitted observation |
| October 7 | Close | 26 and 1 |
| October 7 | Volume | 26 and 1 |
| October 22 | Volume | 13 and 1 |

The newest increment's capture started on December 7 KST. It contained bars
through October 22. Comparing only gen1 and that increment finds the
October 6 close. That comparison misses both October 7 fields and the
October 22 volume. An independent rerun reproduced the report byte for byte
and confirmed that the comparison detects an added differing date and field.

The December 11 whole-sequence replay found two distinct complete OHLCV
sequences across the 12 open sessions from October 6 through October 22.
One capture started October 22 at 16:30:39 KST. The other sequence appeared
in 13 captures with starts from October 23 at 02:35:18 through December 7
at 10:26:40 KST. Both groups requested October 22 and differ only on that
session's volume. Nine captures through October 7 and three through
October 21 match both complete sequences on their shared sessions. The one
early October 7 capture differs from both on that day's close and volume
together. Gen1 differs from both on the October 6 close, its sole session
in the shared window. The 13-capture sequence contains every field value
observed at least twice. It agrees with 25 of the 28 captures on their
shared sessions. Frequency confers no authority.

The first differing October 6 close and the first disputed October 7
observation came from a capture that started October 7 at 16:30:01 KST.
The two October 22 volume samples came from captures that started October 22
at 16:30:39 KST and October 23 at 02:35:18 KST. The installed runner supplies
`UtcTimestamp::now()` before the reference and chart requests. Raw
`retrieved_at` records that capture start. The response arrival time and
the provider's data revision time are unknown.
[Installed runner](https://github.com/sihioov/Lagrange/blob/6ecd3ff619e7432a3d6c429845ea1e910c94745c/crates/job-queue/src/owner_equity_v2/runtime.rs#L292-L305) ·
[Capture timestamp propagation](https://github.com/sihioov/Lagrange/blob/6ecd3ff619e7432a3d6c429845ea1e910c94745c/data-pipelines/collectors/src/owner_equity_v2.rs#L68-L91).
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
[Installed scheduler and 16:30 KST gate](https://github.com/sihioov/Lagrange/blob/6ecd3ff619e7432a3d6c429845ea1e910c94745c/crates/job-queue/src/owner_equity_v2/schedule.rs#L8-L18)
[Calendar reuse procedure](../runbooks/stock-beta-intraday-quotes.md)

### December 11 Owner V2 release startup

The full release apply in `22f26d45` starts `owner-equity-v2-runner` if the
existing `owner_only` rollout gate passes. The API-only nightly resume exits
before that step. The retained EOD timer is independent of worker startup.
[Rollout gate](https://github.com/sihioov/Lagrange/blob/22f26d45e5cf2da62fc1239d162eb194a35e60c2/scripts/ops/compose-release.sh#L642-L649) ·
[Full release and API-only startup](https://github.com/sihioov/Lagrange/blob/22f26d45e5cf2da62fc1239d162eb194a35e60c2/scripts/ops/compose-release.sh#L1188-L1232).

Compose supplies `LAGRANGE_CODE_COMMIT` to the runner. The runner passes that
commit to the scheduler, which selects the latest confirmed eligible session.
Migration 0053 derives the job key from the Owner, membership, session, prior
generation, worker commit, and entitlement reference and hash. The migration
is identical in the installed release and the reviewed source. A terminal job
with the same key and payload deduplicates. An active increment for that
membership blocks insertion regardless of its target date. A changed commit
can therefore enqueue work for October 22 again while gen1 ends October 6 and
October 22 remains eligible, even with the timer off and the calendar unchanged.
[Compose commit pin](https://github.com/sihioov/Lagrange/blob/22f26d45e5cf2da62fc1239d162eb194a35e60c2/deploy/compose/compose.yml#L1194-L1197) ·
[Runner pins](https://github.com/sihioov/Lagrange/blob/22f26d45e5cf2da62fc1239d162eb194a35e60c2/crates/job-queue/src/bin/owner-equity-v2-runner.rs#L410-L415) ·
[Daemon schedule call](https://github.com/sihioov/Lagrange/blob/22f26d45e5cf2da62fc1239d162eb194a35e60c2/crates/job-queue/src/bin/owner-equity-v2-runner.rs#L920-L935) ·
[Candidate selection and SQL call](https://github.com/sihioov/Lagrange/blob/22f26d45e5cf2da62fc1239d162eb194a35e60c2/crates/job-queue/src/owner_equity_v2/schedule.rs#L78-L145) ·
[Active-job check and idempotency](https://github.com/sihioov/Lagrange/blob/22f26d45e5cf2da62fc1239d162eb194a35e60c2/migrations/0053_owner_managed_equity_universe_v2.up.sql#L1168-L1234).

On December 11 at 00:16 KST, the coordinator confirmed that the running V2
container's commit matched the installed `6ecd3ff6`. At 00:16:54 KST a single
repeatable-read, read-only snapshot found one READY `005930` membership, zero
queued or running increments for it across all dates, and one failed October
22 increment under that commit targeting generation 2. Row security was
inactive for the jobs, memberships, and reservations tables in the snapshot.
The coordinator reproduced the persisted key (1 of 1). Substituting only
`22f26d45` gave zero matches for the hypothetical key. This was a key lookup only. A future startup's scheduling, GETs, and
admission remain unverified. The release choice remains with the Owner.

### Owner decision and next verifiable check

The retained replay used zero GETs. The existing V2 merge refuses a
differing overlap. The 16:30 KST gate determines session eligibility.
Calendar provenance still governs the scheduler's as-of selection.
[Installed as-of selection](https://github.com/sihioov/Lagrange/blob/6ecd3ff619e7432a3d6c429845ea1e910c94745c/crates/job-queue/src/owner_equity_v2/schedule.rs#L77-L94).

For `FHKST03010100`, the official workbook
`kis_openapi_entiredocs_20260818_030007.xlsx` has SHA-256
`993672501204722da88ebc30753d73406b33b23b83db8ac6670e4d83903fbac3`.
The `국내주식기간별시세(일_주_월_년)` sheet identifies the TR and path
in rows 6 and 12. Rows 30, 34, and 35 define `J`, `D/W/M/Y`, and `1`.
The date range and 100-record limit appear in rows 14 and 32–33. Rows
23 and 38 rule out continuation through `tr_cont`.

In `output2`, rows 74–80 define `stck_bsop_date` as the business date,
`stck_clpr` as the close, and `acml_vol` as accumulated volume. The sheet
uses the same field names across daily, weekly, monthly, and yearly bars.
It leaves the broader-period close selection, volume aggregation window,
and treatment of after-hours volume unspecified. Row 84 defines `mod_yn`
for a current business day with no execution and no open price. Row 87
lists revaluation reasons. The reviewed sheet and official example supply
no bar as-of timestamp, finality cutoff, revision ID or sequence, or
precedence rule for differing close or volume observations.
[Official KIS request example](https://github.com/koreainvestment/open-trading-api/blob/d8c7f7936793f85dc1e9c364ba5dc66832353f8c/examples_llm/domestic_stock/inquire_daily_itemchartprice/inquire_daily_itemchartprice.py#L35-L49) ·
[Official KIS field example](https://github.com/koreainvestment/open-trading-api/blob/d8c7f7936793f85dc1e9c364ba5dc66832353f8c/examples_llm/domestic_stock/inquire_daily_itemchartprice/chk_inquire_daily_itemchartprice.py#L51-L65).

On December 11 the Owner reported having no independent official reference
for the October 6 close, the October 7 close and volume, or the October 22
volume. Gen1 remains admitted. Owner evidence is still needed for all four
date and field pairs. A correction needs an
explicit generation transition that preserves
the prior admitted artifact and Raw. The approval must bind the prior
admission, the selected Raw batch and file hashes, the entitlement, and
the exact fields authorized for replacement. The ordinary READY retry
endpoint cannot settle this conflict.

If an approved full release starts a changed V2 worker or an approved
calendar publication makes a newer session eligible, check for an ordinary
job and inspect its committed Raw first. If the overlap guard refuses the
job, use that batch for offline comparison with zero additional GETs. If the
overlap agrees, the ordinary path can admit a generation and publish a
signal.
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

### Pre-restore migration ledger

On December 10 at 20:26 KST, a read-only check matched the names and SHA-384
digests of all 72 installed `*.up.sql` files against both Git trees.
Installed release `6ecd3ff619e7432a3d6c429845ea1e910c94745c` and
PR #149 candidate `39cd1455fabdae45c6d8add6de4ead93f15c69b8` share the
`migrations` subtree `967f3fe8cf2c2d60d83a1b56e245d8d34fc29bab`.
The production `current` symlink resolved to the same release before and
after the check.

One `REPEATABLE READ READ ONLY` snapshot of `public._sqlx_migrations` had
`row_security_active=false`. It contained exactly versions 1 through 72 in
order, each with `success=true` and the matching SHA-384 digest. This records
the source and pre-restore ledger comparison. Native whole-flow verification,
protected V2/V3 image manifest readback, actual replay, isolated restore,
post-restore ledger verification, and deployment remain open.
[Whole-flow schema audit](../../scripts/ops/verify-owner-beta-daily-wholeflow.py#L532-L538).

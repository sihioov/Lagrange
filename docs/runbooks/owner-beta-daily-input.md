# Owner daily ETF11 input — controlled installation

Roadmap: R2-04, R2-09. This runbook tracks the I6 installation contract.
Source implementation and hosted fixtures do not establish operational readiness.
Production activation remains the reviewed G4 operation with exact release,
inputs, impact, resource observations, backup and rollback evidence.

## R2 source collection and legacy publication

R2 reads verified Raw evidence independently of the legacy EOD normalizer.
A valid cash-dividend source can therefore be useful to R2 while the legacy
`--backfill-session-dates` pipeline correctly stops with an unsupported-action
error. Do not relax that normalizer, reset its failed state, or label Raw
collection as canonical DB publication.

The explicit `research-worker --eod-raw-session-dates CSV` command verifies and
reuses a unique compatible complete Raw source before considering capture. A
conflicting, corrupt or incomplete source fails closed. Executing acquisition
reconciles durable Raw crash residue; the separate
`--eod-raw-check-session-dates CSV` command reads committed bytes only, requires
an existing manifest/lock, and never constructs a provider or DB connection.
Neither command makes the source an admitted daily input.

Use the immutable release's `backfill-production.sh --raw-source` for an explicit
historical session list derived from actual missing evidence. It keeps the
existing protected state/lock, sequential shared token/rate coordination and
calendar snapshot limits. Its distinct `LAGRANGE_EOD_RAW_STATE_V1` state records
`RAW_COMMITTED`, never `PUBLISHED`; V4 state is rejected in either direction.
Current-day capture must be a separate invocation after16:30KST, using the durable
calendar claim. Combining it with historical dates is rejected before dispatch.
Historical Raw captures keep one committed dedicated calendar original and
attach exact `copied_from` references for later covered dates. Both the original
target and each requested target must appear in the verified response before
non-calendar requests; a missing target does not authorize another calendar
request. Legacy same-date canonical ingestion retains its stricter contract.

### Historical EOD recovery with existing calendar originals

For an explicitly approved historical session list, add `--existing-calendar-only`
to `backfill-production.sh --raw-source --session-dates ...`. Select the exact
installed operational calendar using `LAGRANGE_XKRX_CALENDAR_DIR` when the
checked-in artifact does not cover the requested dates. The wrapper rejects the
current KST date, automatic resume, and use without an explicit session list.
`--plan` validates date selection and prints the operation. During `--execute`,
the native worker checks every pending date before constructing a KIS client.

The worker reads only committed dedicated `kis-calendar/kr` originals with the
configured entitlement. It preserves the original request, acquisition time,
bytes, and `copied_from` reference while switching to a newer eligible original
when needed. A claimed date requires that exact claimed original. Missing or
closed targets, conflicting calendar evidence, indeterminate claims, and
mismatched existing EOD lineage stop the run. There is no calendar GET or new
calendar claim in this mode. Missing EOD targets still use the existing native
bars, reference and KSD requests. `inquire-price` has no historical date query,
so a reference acquired in this run records the actual retrieval time.
Capture and replay require a bar for the target date and matching reference
identity for every ETF. Legacy canonical catch-up requires the calendar
original to have the same partition date as the EOD batch. A historical copy
from an earlier date is eligible for Raw recovery and will stop legacy
canonical catch-up.

Progress is stored by default at
`/var/lib/lagrange/state/backfill/eod-raw-existing-calendar-state.tsv` with schema
`LAGRANGE_EOD_RAW_EXISTING_CALENDAR_STATE_V1`. Resume with the same commit,
entitlement, calendar artifact, civil range and exact session list. Use the
same progress path for that run. A committed pending EOD batch is reused after
checking its linked original, including when a newer agreeing calendar has
since been committed. A legacy EOD batch without a dedicated original link
requires separate review. The default Raw and legacy publication modes
keep separate progress identities. Follow with independent Raw verification.
The Owner approved the 23 missing XKRX sessions from 2026-10-22 through
2026-11-23 on 2026-11-24. Start with 2026-10-22 in a separate invocation and
run the independent, provider-free Raw check before collecting the remaining
22 sessions. Use a distinct progress path for each invocation. The approved
baseline is 99 requests per date (11 bars, 11 reference quotes, and 77 fixed
ETF11 KSD queries), or 2,277 for all 23 dates. Record any continuation and
retry attempts separately. Daily and Paper remain off. Input admission,
scheduling, and any strict historical point-in-time claim are outside this
operation.

#### One-shot worker for the remaining November sessions

Use the reviewed commit with successful `required` and
`paper-image-integration` checks. In a separate clean checkout, set `SRC` to
its absolute path and `C` to its exact 40-character commit. Compare it with
`git -C "$SRC" rev-parse HEAD` and require empty
`git -C "$SRC" status --porcelain --untracked-files=all`. Resolve `R_OLD`
to the real installed release directory behind `/opt/lagrange/current`. Set
`EOD_ENV` to a new filename in an existing root-owned, mode-0700 directory,
outside both trees. Rebind the protected Compose inputs with the candidate's
checked-in tool.

```bash
sudo /usr/bin/python3 -I -S -B "$SRC/scripts/ops/release-env-rebind.py" \
  --preflight --previous-env "$R_OLD/deploy/compose/.env" --commit "$C" --output "$EOD_ENV"
sudo /usr/bin/python3 -I -S -B "$SRC/scripts/ops/release-env-rebind.py" \
  --apply --previous-env "$R_OLD/deploy/compose/.env" --commit "$C" --output "$EOD_ENV"
sudo stat -c '%u:%g:%a' "$EOD_ENV"
sudo sha256sum "$EOD_ENV"
```

Require `changed_keys=2` and `0:0:600`. Record the hash and recheck it at
execution. The rebind keeps the installed runtime values and changes only the
commit and the supplier config's commit binding. Keep the recorded env file
private. All wrapper calls use it through `LAGRANGE_ENV_FILE`.

The image for this operator-only run is
`lagrange-station-research-worker:$C`. Use a locally verified image at that
reference or, with build authorization, build just `research-worker` from
the clean checkout. If a tag already exists, compare it with the recorded
verified image ID and stop on any discrepancy. Use a fresh approved unit
name for `BUILD_UNIT`. Run the one-service Compose build in the background
on the production host and check memory, swap, OOM, process exit and serving
health before and after.

```bash
sudo systemd-run --unit="$BUILD_UNIT" --working-directory="$SRC" \
  --property=Nice=10 --property=IOSchedulingClass=idle \
  --property=CPUWeight=20 --property=IOWeight=20 \
  /usr/bin/env COMPOSE_PARALLEL_LIMIT=1 CARGO_BUILD_JOBS=2 \
  RANGE_RAW_BATCH_ID=compose-config-disabled \
  /usr/bin/docker compose --env-file "$EOD_ENV" -f "$SRC/deploy/compose/compose.yml" \
  build --pull=false research-worker
sudo docker image inspect --format \
  '{{.Id}} {{index .Config.Labels "org.opencontainers.image.revision"}}' \
  "lagrange-station-research-worker:$C"
```

Wait for the unit to finish successfully and for its compiler processes to
exit before inspecting the image. Record its exact `sha256:` ID and the
matching OCI revision. This is a one-service source build for Raw recovery.
The official release builder and its full image manifest remain the installation
path. Keep the serving release, its env, and its image references in place.

Before execution, run `validate-production-config.sh --scope backfill --env-file
"$EOD_ENV"`. Inspect the resolved `research-worker` Compose service using the
same fixed overlay selection as the wrapper in
`scripts/ops/lib/kis-read-compose.sh`. Verify only the relevant fields and avoid
printing the full Compose config. Require the exact candidate image, production
credentialed mode, the installed data directory bound to `/data/raw` and
`/data/curated`, and the installed shared KIS coordination bind and credential
generation when configured. Check the candidate image ID and label again,
confirm Daily and Paper are off, and keep the daemon and other one-shot work
from overlapping this capture. Coordinate with the scheduled backup.

Set `XKRX` to the real installed operational calendar directory used for the
approved census. Use a new root-protected progress path `EOD_STATE` for these
six dates. Check that the independent Raw census still selects these as the
remaining approved dates. The plan must select six sessions and print zero
calendar GETs. Use the same settings for execution and for a bounded resume.

```bash
DAYS=2026-11-16,2026-11-17,2026-11-18,2026-11-19,2026-11-20,2026-11-23
sudo env LAGRANGE_ENV_FILE="$EOD_ENV" LAGRANGE_XKRX_CALENDAR_DIR="$XKRX" \
  LAGRANGE_BACKFILL_STATE="$EOD_STATE" \
  bash "$SRC/scripts/ops/backfill-production.sh" --raw-source --existing-calendar-only \
  --start 2026-11-16 --end 2026-11-23 --session-dates "$DAYS" --plan
sudo env LAGRANGE_ENV_FILE="$EOD_ENV" LAGRANGE_XKRX_CALENDAR_DIR="$XKRX" \
  LAGRANGE_BACKFILL_STATE="$EOD_STATE" \
  BACKFILL_CONFIRM_EXTERNAL=I_UNDERSTAND_READ_ONLY_KIS_CALLS \
  bash "$SRC/scripts/ops/backfill-production.sh" --raw-source --existing-calendar-only \
  --start 2026-11-16 --end 2026-11-23 --session-dates "$DAYS" --execute
```

The wrapper starts only the local worker image with `run --rm --no-deps
--pull never`. For operational acceptance, independently verify the six Raw
batches, calendar links, price rows, KSD chains, and actual capacity. Record
results separately from candidate CI.

Discovery retains all physical Raw integrity/budget checks while selecting the
configured entitlement. Existing unlinked cached calendars are never witnesses:
only a byte-identical, valid earlier original under that same entitlement can
make a redundant delivery ignorable. No Raw edits, synthesized lineage, alternate
entitlement fallback or weakened explicit-file validation is permitted.

`kis-daily-production.sh --raw-source` is the current-session source mode. It
checks today's validated XKRX session and cutoff, verifies existing Raw in a
provider-free worker, and captures only an absent source. It does not query the
legacy publication frontier or infer historical catchup. Closed days and
pre-cutoff activations make no worker/provider call. `--check` performs the
provider-free source observation without capture or progress writes; it does
start a one-shot Docker worker after the cutoff.

Pin this choice with `install-kis-daily.sh --raw-source` in the new immutable
release's unit. Existing default legacy units remain distinguishable. All normal
before16:30KST apply and later install-disabled rules still apply. A source
collection receipt is not calendar proof, civil-day action coverage, a readiness
gate or permission for recommendation catchup. Historical recovery, recurring
complete action-range supply, producer/admitter verification and controlled
daily activation remain separately required.

The2026-10-20 `stock_kind` wire correction also requires the matched newly
verified producer/admitter/runtime release. Do not modify an installed release
or mix its older ASCII-only readers with newly admitted Hangul labels.

### Bounded recurring civil-day action acquisition

The explicit `install-kis-daily.sh --raw-source --action-supply` choice pins both
modes in the immutable unit. After the current session's EOD Raw check/capture,
the wrapper invokes `research-worker --r2-action-supply`; an already present EOD
source does not skip this separate coverage check. Closed days and before16:30
remain no-ops. `--check` propagates a provider-free, reservation-free check.

The root-owned literal dotenv supplies `RESEARCH_R2_ACTION_SUPPLY_CONFIG_HEX`:
lowercase hex of at most4096bytes of nonsecret JSON. This encoding preserves the
existing dotenv ban on quotes/interpolation; it is not secret encryption. The
schema is `r2-action-supply-v1`, with explicit `enabled`, `release_commit`,
`owner`, `policy_sha256`, `activation_date`, `base_candidate_sha256`,
`initial_civil_frontier`, `entitlement_reference_sha256`, `raw_owner_uid` and
`timeout_seconds`. The base hash/frontier must match the compiled sole approved
V3 registry, and timeout is positive and at most300seconds. Missing/disabled
configuration constructs no provider and reads no Raw. Never use fixture values
as an operational configuration or treat hex as a place for credentials.

Each run independently verifies committed calendar/action evidence under the
configured entitlement. Source scans retain the measured128batch/8192file/64MiB
ceilings. The contiguous civil frontier is reconstructed from the approved base;
gaps over14days fail without automatic chunking. Only the per-symbol FixedEtf11
scope is supplied: each fixed ETF11 symbol is sent in `SHT_CD` on the unchanged six KSD
paths and seven classes (77 chains), so no response approaches the 100-row KSD limit.
The scope is compiled in; the `r2-action-supply-v1` configuration wire is unchanged.
Before provider construction, the worker exclusively creates and fsyncs one
0600 claim per KST date below `<RESEARCH_RAW_ROOT>/raw/.r2-action-supply` (0700).
The held namespace/lock and claim reject links, replacement and malformed state.
The complete conservative3080wire-GET allowance (77chains×10pages×4attempts) is
reserved, not reported as actual request consumption. A failed/uncertain
same-day attempt cannot be replayed. Independent revalidation must recover all
77 exact reserved `etf11_symbol` batch/range chains (at least 77 files); another
successful batch, or a whole-market batch under the claimed identity, cannot
satisfy that claim. No receipt alone advances coverage.

Existing EOD (11 bars, 11 references, one calendar snapshot call and 77 per-symbol
KSD chains of at most ten pages, four attempts each) adds at most3172wire GETs,
giving a combined6252 upper bound, still subject to existing shared token reuse and
one-request/second channel limits. A typical one-page day is 100 EOD GETs and 77
supplier GETs. In production mode the read coordinator also enforces a one-second
global spacing between any two reads, so the 77 supplier GETs take at least about
77 seconds before latency; the 300-second supplier cap must also cover its two
source scans, so check the observed duration before relying on the margin.
The supplier subtracts planning/provider-construction time from its request
deadline, retains the reservation on timeout and never shortens broker backoff.
Synchronous source checks are bounded by scan limits and elapsed-time admission
checks; they are not claimed to be preempted at an exact wall-clock instant.
Source verification releases its snapshot locks before Raw commit. Raw capture
is not DB publication, input admission, daily activation or proof of three
actual trading days.

## Immutable input installation

The production release installer accepts one optional
`--daily-config-source ABSOLUTE_PATH` only with `--apply`.
`OWNER_BETA_DAILY_MODE` is `disabled` when absent; valid explicit values are
`disabled` and `owner_only`. ON also requires Owner access, sealed price input
and disabled Paper. The same closed grammar is used by the release installer
and production configuration validator.

ON apply requires the separate root:root 0600 config. Explicit OFF preparation
may supply it too. The JSON must bind the exact release commit, existing
canonical policy hash, nonzero Owner UUID, entitlement reference/hash, explicit
first automatic session and positive bounded scan/artifact/replay/cycle budgets.
The checked-in fixture values are synthetic and must never become operational
defaults. The first automatic session is not inferred from the current date.
DB capacity, lease and backoff remain separate explicit control inputs.

The immutable release contains `.owner-beta-daily/config.json` and
`policy.json`: root:10001 0440 below a root:10001 0750 directory. The canonical
policy pins the existing approved historical v3 base and ETF11 price-only
contract. All ancestors are root-owned without writable group/other bits or
extended ACLs. Files must be regular, single-link and non-symlinked. Inputs are
bounded, identity checked and copied once after archive ownership normalization.
The original external JSON is never rewritten.

Installed config, when present even in OFF mode, is revalidated against the
requested release commit before publication, after publication and on
`--check` or `--rollback`. A failed staging operation never changes current.
Apply and rollback use the same nonblocking root-owned release lock; a busy
lock aborts instead of overlapping installations. Check remains read-only.

## State preparation and identities

Filesystem preparation is a separate reviewed step using the helper in the
exact installed release and its verified config. It does not start a process,
call a provider, open a DB, create a control row or enable daily scheduling.

The data root is the existing protected root-owned directory
(`provision-linux.sh` already requires root ownership). Daily state is a sibling
of Raw and artifact storage at `<LAGRANGE_DATA_DIR>/owner-beta-daily`; it must
not be placed below a service-writable artifact directory.

| Path | Owner/group | Mode | Purpose |
| --- | --- | --- | --- |
| daily root | 0:10001 | 0750 | protected namespace |
| candidates | 10002:10001 | 0750 | producer publication |
| admitted, frontiers | 10003:10001 | 0750 | independent admission publication |
| producer-state | 10002:10002 | 0700 | producer checkpoint and lock |
| admitter-state | 10003:10003 | 0700 | admitter checkpoint and lock |
| checkpoint.json, poll.lock | stage UID:GID | 0600 | private stage state |

UID10001 receives no daily write root. The daily Compose bindings preserve
read-only access for worker inputs, network-free/no-secret producer isolation
and only the dedicated restricted DB credential for the admitter.

New state is prepared behind a root-only staging ancestor, fsynced and published
with no-replace rename. Existing valid advanced checkpoints are reused unchanged.
A foreign Owner/policy, partial layout, active lock, unexpected leaf or crash
residue fails closed. Do not reset or delete state to make a preflight pass;
runtime recovery owns the exact existing state. An uncertain publication retains
its protected staging tree for reconciliation.

## Compatible rollback

Before the first ON link selection, the installer reserves a durable
`.owner-beta-daily-reader-floor` under the install root. It is root:root 0600.
Once present, both ON and OFF target releases must contain the exact committed
reader declaration covering schema 60/61/62 and historical plus daily input.
A missing declaration, invalid floor, or old reader is rejected before current
changes. A later failure keeps the conservative floor. Never erase the floor
or delete daily history to permit rollback.

`reader-check` verifies compatibility without writing a floor.
`reader-guard` reserves it before an actual link transition.
The floor is conservative installation history, not a DB-history query.
Use the compatible installer to select a rollback target; executing an older
installer is not a supported downgrade route.

An OFF link selection preserves history and changes which release is selected.
Operational OFF also requires the shared DB control change and verified graceful
drain of producer, admitter and daily worker processes. Those controlled runtime
steps use the controlled Compose release operation below, separately from this
installer. Existing processes are never silently counted as stopped.

## Image aliases

The manifest retains exactly twelve canonical image records. Optional daily
Compose override generation maps the two fixed daily aliases to the
`owner-beta-runner` image ID and revision. It adds no build target or image
record. Default OFF override remains twelve entries; the optional ON override
has fourteen runtime service entries. Actual container identity, command,
mount, UID and network checks remain required with runtime integration.

## Verification and remaining release work

The source package adds twelve actual root filesystem/install tests using
temporary `/var/lib/lagrange-daily-integration-*` repositories and release roots.
They exercise OFF/ON input requirements, exact protected bytes, wrong commit/
unsafe config, old-reader rejection, compatible OFF rollback, read-only checks,
busy installation locks, mode input boundaries and canonical image aliases.
The existing sixteen filesystem/principal cases and three Rust parity tests
remain required. The legacy production-ops fixture uses fake Docker/system
commands; its success is not actual runtime or network evidence.

Before G4, complete controlled Compose selection and old-process drain, DB
control synchronization, daily-file/policy/DB backup and restore reconciliation,
actual three-UID approved-base-to-continuation flow, independent integrated
review, architecture source/PNG updates and exact-candidate verification.
The connected daily backup and restored-state path is described in
[Daily backup and restored-state reconciliation](#daily-backup-and-restored-state-reconciliation).
Its first whole candidate failed hosted verification; the effective identity
visibility and fixture corrections are documented in the
[I6B3-C01 report](../reviews/2026-10-16-r2-daily-backup-correction.md).
The corrected candidate has no executable or operational acceptance yet. Its
archive/reference checks prove byte consistency, while only the existing native
admitter may independently reverify extra leaves. Resume permits only the
original healthy three-container cohort after complete drain, with DB enable last.

G4 must enumerate exact immutable revision/manifest, policy and approved-base
pins, verified available evidence/catch-up scope, Owner/entitlement/first-session
and resource budgets, role/grant checks, resource/OOM observations, backup and
the tested disable/recovery procedure. Existing KIS approvals remain bounded to
the adopted read-only surfaces; no new account, order, KIND automation or
provider permission follows from this installation work.

### Rehearse a recommendation during input revalidation

The December 1 run reserved a recommendation for a verified input. A second admission scan started during calculation. The worker reached publication 45 seconds before the scan verified the same input again. The installed startup preflight had passed earlier that day.

Before the next release, inspect the `jobqueue-owner-beta-daily-runner` results under the candidate's hosted `postgres-integration-validation` job. The disposable database uses the worker and admitter roles. Look for all three results:

| Test | Expected evidence |
| --- | --- |
| `daily_worker_keeps_its_claim_during_admission_revalidation` | One live attempt renews its lease while a scan is open and passes the authority check after verification. The synthetic fixture stops at filesystem approval. |
| `daily_publication_gate_requires_same_admission_revalidation` | The open scan prevents writes. After the same input verifies, the database records one publication and settles the original job. |
| `daily_admission_overlap_never_reuses_invalid_evidence` | Negative verification, revocation, changed evidence and expired evidence keep the gate closed. |

For trading-day acceptance, check the original reservation, attempt, publication and recommendation items on the installed revision. Keep the results of the rehearsal and the observed session separately.

### Before the first joint observation

Check the R2 publication path and the R5 pre-activation requirements on the installed release before the intended session. The original Daily recommendation, KIS export and pre-activation Paper evidence have separate receipts.

- Verify the Owner's active Daily selection. R5 requires the configured `trend_following@1.0.0` strategy with benchmark `069500.KRX` and moving averages 50/200. An existing `buy_and_hold` selection can continue to serve R2. [Database configuration and eligibility](../../migrations/0068_owner_beta_paper_operations_v1.up.sql)
- Verify the original CONFIGURED/OFF account, current authenticated Owner consent, the installed release's process and witness bindings, the protected scheduler, and its same-boot RESET evidence. Use the official OFF preparation and witness checks. An unconfigured account or missing witness blocks the joint session. [OFF preparation](owner-beta-paper.md#bootstrap-and-immutable-preparation) · [RESET evidence contract](../contracts/owner-beta-paper-operations-v1.md)
- By 16:29 KST the witness must have durably armed that day's 16:30 slot. At the deadline verify the same process dispatched the slot, then trace the original collection, admission, recommendation attempt and publication. Before the deadline report readiness and the actual ARM state. Credit the session only after both R2 and R5 pass. [Scheduled origin contract](../contracts/owner-beta-paper-v1.md) · [Roadmap acceptance](../ROADMAP.md#41-r2r3r5-공동-실행-순서-owner-결정-2026-11-20)

The ETF11 four-session verifier binds every capture to one installed collector revision. A release switch during that window requires a new four-session cohort. [ETF11 observation procedure](kis-daily-vm-observation.md)

## Release database control boundary

The fixed `deploy/db/owner-beta-daily-control.sql` template is rendered only
after verifying the installed root-owned config, exact commit and canonical
policy. `render-control` emits SQL; it opens no connection and starts no service.
It is an internal building block for the official immutable release wrapper,
not a separate operational activation path. Runtime wiring and G4 remain open.

The transaction accepts only a direct `migration_owner` session. `prepare`
creates a disabled epoch-zero row only when absent. Existing Owner, policy,
entitlement, first session, trigger and declared capacity/lease/backoff must
match exactly. Preparation never repairs or replaces an existing binding.
The future runtime caller must derive capacity from the same protected
`MAX_JOBS_PER_OWNER` value used by the actual API process.

`enable` rechecks current Owner role and exact entitlement. `disable` keeps
the stored capacity/lease/backoff and works after Owner-role or entitlement
revocation. It still verifies the installed identity/policy binding. Both
transitions use the existing epoch trigger; an identical repeat changes no
epoch or timestamp. No admission, reservation, job or historical row is deleted.
`check` and `check-disabled` neither insert nor update a control row.

The renderer encodes config/policy as hex data, rejects open-ended actions and
numeric text, and accepts no capacity arguments for disable. The fixed SQL
has bounded lock/statement timeouts and one atomic transaction. A downstream
caller must require successful final process exit as well as the exact fixed
result; seeing a result line alone cannot prove commit.

Wave74 adds six isolated root renderer tests and eleven real PostgreSQL role,
atomicity, concurrency, revocation, literal-data and lock-timeout cases to the
existing 32 schedule definitions. These are hosted-only checks. No operational
control change, process drain or backup consistency is claimed by this source.

Final R2 still requires actual Owner use and three observed trading days.

### Expired first session before activation (Wave143)

The installed current release supports `--daily-rebind-first-session` with an
explicit `--daily-from-commit <previous installed commit>` and the usual
`--plan|--preflight|--apply` modes. This is a separate operation; `prepare`
continues to reject mismatched existing bindings. Do not edit an installed
configuration or issue an ad-hoc control-table update.

After actual deployment validation, select the first future actual trading
session from independently verified calendar evidence. Install a new immutable
configuration whose only differences are `code_commit` and `first_auto_session`.
The tool validates date ordering; it does not select a trading date or prove
calendar coverage. Keep that evidence with the execution record. An expired
candidate date cannot be counted retroactively as an observed session.

Use an installed source whose verified config matches the expired database
binding for the first session. The installed current release and its authenticated
Compose project identify the runtime cohort. Daily writers must be stopped. The
current manual Beta may keep running when its exact generation is healthy,
has Daily explicitly disabled, uses the expected unprivileged runtime policy,
and has only the read-only sealed artifact and worker secret mounts from that
release's protected context. An unknown, foreign or changed cohort stops the
rebind.

The control must be disabled with unchanged Owner, policy, entitlement,
capacity, lease and backoff, empty Daily DB history, and pristine
producer/admitter checkpoints and shared queues. The operation holds both poll
locks through the database transaction and checks actor-scoped run history.
Initial apply permits only epoch zero and advances it to one through the existing
trigger. An identical repeat is idempotent; enabled, previously enabled, used or
subsequently modified controls fail closed. This is not a general date-reset or
history-repair facility. No rows, files or epochs are reset.

Preflight checks the same prerequisites without persisting a control change.
Apply changes only the first session plus the existing trigger-managed fields;
it leaves daily OFF and starts no workers. Subsequent immutable cohort preparation,
actual input admission and official enable remain separate requirements. Require
the original command's successful terminal result, not only its output marker.

## Container observation and graceful drain primitives

The inactive `compose.owner-beta-daily.yml` describes the three separate runtime
identities. Producer UID10002 has no network or credential; admitter UID10003 has
only its restricted DB secret/internal DB network; worker UID10001 has read-only
admitted inputs. All retain read-only root filesystems, dropped capabilities,
no-new-privileges, bounded CPU/memory/logs and exact immutable config mounts.
The aliases continue sharing the one canonical owner-beta-runner image.

`owner-beta-daily-runtime.py` is an internal primitive, not an activation CLI.
Its caller must supply a verified installed manifest/config/project binding and
hold the release operation lock. It inspects the explicit local Docker socket;
ambient Docker host/context variables cannot redirect its observations.

Ownership and runtime policy are separate checks. A wrong image/project/revision
or ambiguous container set fails before mutation. A container demonstrably owned
by that release may still be drained when its UID/mount/network policy is wrong.
Capture binds each ID, creation/start time and restart count. Drain rechecks the
whole cohort, disables every restart policy, sends SIGTERM to all running members
and waits once under a 3670-second ceiling. It never sends SIGKILL or silently
restores restart policies. Replacement, restart, pause, OOM, failed exit or timeout
is not a successful stop. Already absent or cleanly stopped cohorts are checked
without inventing a running-process observation.

The I6B2c wrapper connects this overlay through the controlled operations below.
Its new executable verification is pending in Wave76; no production activation
is accepted from source review alone.
DB disabled alone does not stop admission polling. The caller must attempt DB
disable and drain the already verified owned cohort even if the DB is unavailable,
then report failure rather than claim a disabled/backup-safe state. Preparation
checks that take private poll locks belong after actual drain and before startup.

Hosted tests use both injected failure cases and an actual disposable Docker
fixture. The fixture selects the checked-in overlay and actual worker stanza,
uses a trapped shell process under the pinned Alpine base and verifies UID,
capabilities, mount write denial, internal/no-network routing and real SIGTERM
exit/restart behavior. It does not run the Rust producer/admitter computation or
prove the approved historical-base whole flow, production isolation or G4.


## Controlled prepare, enable and disable (Wave76 verification pending)

Only the installed current release's `compose-release.sh` is the supported operator
entrypoint. New operations are `--daily-prepare`, `--daily-enable` and
`--daily-disable`, with the existing `--plan|--preflight|--apply` modes.
They cannot be combined with infrastructure, backfill, calendar or quote refresh.
`--daily-from-commit <exact installed old commit>` explicitly identifies an
old cohort; no old manifest or project is inferred from a mutable tag. The
protected service-status policy supplies the project, or the original literal
`lagrange-station` when no policy exists. Cross-project daily services fail closed.

Prepare/enable require the installed ON config and explicit protected
`MAX_JOBS_PER_OWNER`, `PRICE_BETA_LEASE_SECS` and `PRICE_BETA_BACKOFF_SECS`.
Data, artifact and secret roots must also be explicit absolute protected values.
Prepare provisions/reuses state without resetting checkpoints and creates only
a disabled control row. It refuses an enabled control. Missing control is a
fresh bootstrap only if the fixed DB history observation and filesystem
checkpoints/publication directories are pristine; missing rows are not repaired
by deleting history. Actor-scoped existing recommendation history is observed
under its existing migration-owner RLS for bounded existing identities.

Enable first validates the protected configuration and approved historical base.
An exact healthy API/cohort may recheck authority idempotently. Otherwise it
disables DB scheduling, drains the verified old three-process cohort, validates
private state and removes only the exact stopped old containers without force
or volume deletion. It starts pinned target API/producer/admitter/worker images
with no build and the existing fixed KIS/service-status overlay selections.
Actual API mode/capacity and strict process/image/UID/mount/network policies must
pass before DB enable. Final generation checks follow enable. Any partial start
or changed generation attempts DB disable and owned target drain. No history,
reservation, artifact or checkpoint reset is a recovery action.

Disable verifies ownership before depending on runtime config. It attempts DB
disable first and still attempts actual owned drain if config rendering or DB
connection fails. An error in either part means failure, even if some processes
stopped. It does not depend on unrelated Auth0 or revoked activation rights.
A successful disabled receipt requires both actual DB result and complete
graceful exit; it is not yet a consistent-backup receipt.

The DB transport uses the pinned current migration image, UID999, one read-only
migration credential, bounded CPU/memory, read-only root, dropped capabilities
and only the verified internal project DB network. PostgreSQL identity/alias and
the local Docker socket are checked. Only fixed rendered transactions and a
fixed read-only status statement are sent over stdin. Password bytes, raw
inspection and diagnostics are never printed/persisted. A one-shot needs a clean
exit and one exact closed result; timeout/error cannot become OFF. Cleanup
re-inspects its unique ownership and removes only a stopped one-shot.

All runtime operations share the installer's nonblocking release lock. Full
release apply retains that lock across process guard, PostgreSQL startup, DB
guard, migrations and serving startup. A fresh legacy OFF installation can
bootstrap; existing daily processes must already be stopped and scheduling
disabled. Normal release Compose has literal daily-OFF API/worker defaults;
it never activates daily work from an ambient mode. Existing refresh paths
also require quiescence before replacing the API.

Hosted tests distinguish injected ordering failures and real root file/lock
checks from a disposable actual Docker/psql transport fixture. The latter uses
the real entrypoint and fixed status SQL against synthetic tables, credentials
and actor RLS. Full migrated authority tests remain a separate existing PG lane.
Neither fixture proves the Rust approved-base whole flow or operational G4.
Consistent backup/restore reconciliation, diagrams, full-flow verification and
independent integrated review remain mandatory before operational acceptance.

## Daily backup and restored-state reconciliation

Source is written; hosted and operational acceptance are still pending. Use only
the installed current release's `compose-release.sh --scope release` entrypoint.
`--daily-backup --plan`, `--daily-backup-verify --plan`, and
`--daily-reconcile --plan` describe the operation without reading protected inputs.
`--preflight` checks protected local inputs, with no Docker/DB execution.
`--apply` is an operational action requiring the applicable approved maintenance
scope. `--backup-config` selects the root:root0600 configuration, defaulting to
`/etc/lagrange/production-backup.conf`; its exact release and image pins must match.
No `--daily-from-commit`, other scope, or refresh operation can be combined.

Backup disables/drains daily, captures PostgreSQL plus all six file classes,
encrypts them and actually restores both into disposable isolated resources.
The historical base's service-owned parent is retained unchanged. Only a verified
previous healthy ON cohort may resume by the same container IDs, with DB enable
last. Any unresolved orphan, failure, originally OFF or incomplete cohort remains
OFF. The API and market-stream are not restarted. A `VERIFIED_DISABLED` result
proves backup verification only, not that daily scheduling resumed.

Restored files must first be restored under a separately reviewed concrete
maintenance plan; these commands never extract over live paths. Afterwards
`--daily-reconcile --apply` checks exact DB-referenced artifacts and repairs only
the original surviving run/job reservation. One native admitter cycle may recover
captured orphan admissions without changing identity. Remaining orphans, Busy,
NotDue or a frontier-only residue remains pending/OFF; do not reset clocks,
delete evidence or substitute a new job. The next ordinary `--daily-enable`
independently checks reconciliation again. Reconciliation itself never enables.

V1 sets remain historical PostgreSQL/Raw/Curated evidence. V2 COMPLETE sets add
daily evidence and are restored using their matching installed source/config.
The existing timer helper routes daily/floor-present installations to the current
controller and refuses legacy fallback. Validate installed helper/unit/config
versions before activation; the installer does not overwrite existing targets.
The service sandbox retains read-only release/data trees and exposes only the
existing `.lagrange-release.lock` file as writable in addition to backup storage.

[Source scope and validation limits](../reviews/2026-10-16-r2-daily-backup-source.md)
are part of the eventual exact-candidate acceptance, not operational evidence.


### Wave134 query-date clarification — 2026-10-21 KST

For PaidinSubscription only, the query/cell date is the strictly parsed
`sub_term_ft` (eight ASCII digits, valid date). GB1=1 is subscription-date
selection; the independent GB1=2 PaidinRecord chain remains mandatory and uses
record_date. Other classes keep record_date. Every original row still passes
record/right/rate/symbol validation before the universe filter. A target ETF
subscription in the extension is NonCashAction even when its record date is
older. No date is rewritten, no source is dropped to hide a conflict, and no
subscription date becomes an availability timestamp. This corrects the blanket
record_date statement above; complete seven-class coverage remains mandatory.

Primary source: [official KIS paid-in query contract](https://github.com/koreainvestment/open-trading-api/blob/2077773a69a428daf63e148182511f068cc45de3/examples_llm/domestic_stock/ksdinfo_paidin_capin/ksdinfo_paidin_capin.py)
and [response field mapping](https://github.com/koreainvestment/open-trading-api/blob/2077773a69a428daf63e148182511f068cc45de3/examples_llm/domestic_stock/ksdinfo_paidin_capin/chk_ksdinfo_paidin_capin.py).
The official sources were read only, never executed. Eight actual non-ETF rows
across Sep3/7/9/10/11 match this distinction. A changed read-only reconstruction
at15:40:01UTC verifies all five dates; the unchanged Raw manifest hashes remain
2009b5ea…/d85be240…. The Aug29..Oct20 inventory now has13verified civil days and
40missing. Calendar coverage Sep24..Oct6 remains absent; no eligibility or
admission is asserted. Four new regression functions plus33existing cases and
market-data all-target Clippy pass. The two diagnostic copy include-path build
failures and corrected build are retained; production sources were not involved.

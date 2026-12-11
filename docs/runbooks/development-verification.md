# Development verification

This procedure supports the development-efficiency plan tracked in
[`../superpowers/plans/2026-10-13-development-efficiency.md`](../superpowers/plans/2026-10-13-development-efficiency.md).
That plan's WP checkboxes and history track tooling work separately from the product roadmap.
It does not advance or revise product roadmap stages.

## Current availability

The original WP-1 through WP-3 are implemented and accepted. Focused checks cover the CLI, cache contracts, fake child
lifecycle, and export promotion. Cold and warm CI and smoke passed on code commit
`0ffcdaa86db8dad518733b9a5eabf8a3ca20f642` on 2026-10-13, with actual cache uploads and matched
restores verified. The measurements below belong to that code commit; the subsequent documentation
commit records those results and does not represent another CI execution. Existing hosted jobs remain
the final acceptance gates.

WP-4 adds the bounded-work procedure and static file evidence command (2026-11-10).
Its 47 stdlib QA tests passed locally on the isolated main-based branch; long-task token/time
savings have not been measured. The original R5 checkout included two additional QA tests.

## Branches and pull requests

| Change | Start from | Open the PR against |
| --- | --- | --- |
| Feature | `develop` | `develop` |
| Bug fix | `develop` or its affected `release/X.Y.Z` | The branch named in the issue as the original target |
| Release | The tested commit selected from `develop` | `main` after QA, then `develop` to carry back stabilization fixes |
| Production hotfix | `main` | `main`, then `develop` and each affected release |

Name a work branch with its issue and a short description, such as `feature/123-report-filter`,
`fix/124-report-timeout` or `hotfix/125-startup-error`. Use the release version alone after
`release/`, for example `release/1.2.0`. Record the original target in a fix PR.
If only part of a hotfix applies to another release, create a fix branch from that release,
cherry-pick the merged fix with `-x`, and link its original PR.

Before a production hotfix, compare the tag and SHA in the last successful installation record
with current `main`. A `main` push runs integration checks. The Owner selects the production
commit with an immutable `vX.Y.Z` tag and verifies the signed images and QA record before installation.

The [rollout plan](../superpowers/plans/2026-12-08-branch-strategy-and-ci.md) tracks which
GitHub checks and protections are active. For the transition, keep the current release freeze
until a reviewed QA fix can merge under the replacement rule. Development and QA deployment
require their own designated targets.

When enabling protection, select the GitHub Actions checks for the destination:

| Destination | Required PR checks |
| --- | --- |
| `develop` | `develop-required` and `pr-route-develop` |
| `release/*` | `required` and `pr-route-release` |
| `main` | `required` and `pr-route-main` |

On the PR that installs the workflow, GitHub reports `pr-route-installation`. Wait for a
subsequent PR to show the destination-specific name before selecting it in a ruleset.
Export the existing ruleset with `gh api repos/sihioov/Lagrange/rulesets/28994615` before
changing the release freeze. Verify that the replacement requires a PR, one independent
approval and both expected checks, blocks force pushes, and allows release creation.
Include `.github/workflows/pr-route.yml` and `scripts/ci/pr_route.py` in the independent
review of policy changes. GitHub runs the proposed workflow on the PR merge commit,
even when that workflow loads its Python policy from the target branch.

### Paper checks on work branches

A push to `feature/**` or `fix/**` runs the selected build and test jobs and skips
`paper-image-integration`, `paper-lifecycle-fast` and `paper-root-preflight`. To run the
full suite on demand, use `gh workflow run ci.yml --ref <branch>`.

Opening a PR into `develop` or pushing another commit to that PR checks the proposed
merge. The PR runs Paper when its changes select full CI.
Release and `main` candidates still require a successful Paper image integration check.

### CI for documentation changes

On a work branch push, a PR into `develop`, or a `develop` push, changes confined to
recognized narrative Markdown run the docs check for whitespace and new local links.
These changes skip Rust and Paper builds. Examples include review notes under
`docs/reviews/` and `docs/ROADMAP.md`. Some Markdown files are inputs to the application
or its tests, including the R4 contract drafts. A `.md` extension alone does not select
the shortcut. On `develop`, code changes, mixed changes, and uncertain comparisons use full CI.

A docs-only green push has no Paper build record. When cutting a release, select a
`develop` SHA with a successful full push as described below.

### Read a build version

Set the target `X.Y.Z` in the repository root `package.json`. CI reads that version and the
full checked-out SHA. In an Actions build on `develop`, run

```sh
python3 scripts/ci/build_version.py --stage dev --source-ref "$GITHUB_REF" \
  --github-run-id "$GITHUB_RUN_ID" --github-run-attempt "$GITHUB_RUN_ATTEMPT"
```

For a `release/X.Y.Z` candidate use `--stage qa` and `--rc-ledger <absolute-file>` with a
durable SQLite file under a private directory outside the checkout. All publishers of that
version must use the same ledger. A retry of the same SHA keeps its candidate number.
For a formal `vX.Y.Z` tag use `--stage production` with fetched `origin/main` history.
The JSON records the full source SHA and the GitHub run and attempt. For example, the first
QA candidate from commit `2c093af3…` for version `1.2.0` is `1.2.0-rc.1+g2c093af3`.

### Cut a release from a tested develop commit

Choose the full SHA from a successful `Develop CI` push whose `full-ci / required` job passed.
Set `cut` to that SHA. The create-ref endpoint rejects an existing release branch.

```sh
git fetch origin develop
git merge-base --is-ancestor "$cut" origin/develop &&
  version=$(git show "$cut:package.json" | jq -er '.version') &&
  gh api --method POST repos/sihioov/Lagrange/git/refs \
    -f "ref=refs/heads/release/$version" -f "sha=$cut"
```

Before QA, check both `CI / required` and `Release cut verification` on that SHA.
The latter links the release to the earlier develop push. Use the same SHA if develop
advances while Actions is running.

## Bounded work and recovery

Use the smallest package that can prove usable behavior. Before delegating a cross-file interface,
write its caller/callee command or API, input/output and ownership, success/failure behavior, and
one executable acceptance check in the brief. Both sides must use the same contract. Keep a
dependent caller and consumer with one owner where practical; split only at an agreed interface.
This is part of the existing brief, not a separate specification or approval phase.

The worker implements, verifies and repairs its package. A helper or source-only checkpoint may
be useful, but it remains incomplete until the declared consumer and acceptance check work.
Count completed behavior and closed causes, not files, tests written or reports produced.

| Situation | Action |
| --- | --- |
| Small import, argument, cwd or test-harness error | Same owner fixes it and reruns the affected check. |
| Same cause fails twice, contradictory contract or required scope expansion | Re-plan that branch; keep independent work moving. Retain one cause ID across retries. |
| Waiting for an owned worker or hosted job | Use completion/error/permission notifications. Check status at startup, completion, a missed notification or the existing deadline; do not wake a model on a short polling timer. |
| Missing notifications | Use one bounded fallback with the original expiry; stop it when responsibility completes or is explicitly handed off. Never reset its budget to continue waiting. |
| User pauses work | Stop dispatching dependent work and preserve a concise checkpoint. Resume requires the user's instruction. |

Keep one current work record: owner, next acceptance check, unresolved cause/dependency, original
deadline if any, and links to existing evidence. Update it in place; append historical results only
when a decision or verified outcome changes. Recover only the missing result after interruption.
One worker implementation includes focused checks; a separate validation worker is not the default.

For ordinary tooling and reversible changes, Git diff, check output/receipts and a short report are
sufficient. Report: **changed paths/ranges; behavior delivered; checks/results; deviations;
unresolved and unverified items** (explicitly none when applicable). Link existing artifacts instead
of embedding source, recursive ASTs, base64, full diffs or repeated preservation arrays. Add special
custody evidence only when the task's actual contract requires it; retain existing required proof.
Keep large logs and scans in the assigned worker's context; the coordinator reads bounded findings
and the decisive evidence needed for integration. Do not re-ingest the full transcript on each resume.

For static preservation, create one explicit file index and compare it with the common `evidence`
command below. Deduplicate within a comparison. Recompare after relevant writes and at the required
final handoff; avoid whole-inventory comparisons at every read/report step. Each final comparison
reads current bytes again. A file index proves only the listed static files at observation time;
it does not establish behavioral completeness, source selection completeness or runtime ownership.
Dynamic permission/process/DB checks and final CI retain their existing fresh-execution rules.

Progress updates state verified behavior, the largest remaining gap and the next resolving check.
Distinguish source implementation, isolated verification, hosted/runtime verification and Owner
acceptance. When cost is requested, combine coordinator and worker usage; separate uncached
input/output from cached input and distinguish measured elapsed time from estimates. Do not claim
a speed or token improvement from source changes alone.

### Close a temporary Paseo worker

Use this procedure for a worker with no linked child agents. The supervisor creates each worker
directly and tells it to return its own results without delegating or linking agents. Archiving a
parent can also close its linked agents. If a worker has a linked agent, or its relationship to
another agent is uncertain, keep it open and reconcile ownership before any archive request.

1. The supervisor records the task and the exact `agentId` returned by `create_agent`. Set
   `notifyOnFinish=true`. For development-host OOM work, run one Codex worker at a time and put
   `$pstack:poteto-mode` alone on the first line of its `initialPrompt`.
2. The worker finishes its checks and returns the report, artifact locations, commands, results
   and unresolved dependencies. The supervisor matches the finish notification to the recorded
   ID and reads the report and evidence. A finish notification can arrive while the worker's
   Codex process and tool processes are still resident.
3. After recovering the evidence, call `archive_agent` with that ID. Record the request, response
   and final status with the task. On a duplicate notification, use the existing record. If the
   archive response was lost, check that exact ID with `get_agent_status`. A `closed` worker
   needs no second archive. Leave IDs absent from the supervisor's creation record alone,
   including existing user sessions. Session age, title and worktree do not establish ownership.
4. Use the notification and wait rules above for a delayed report, error or permission request.
   Keep the work record open while evidence or the archive result is missing.

For an exit-verification sample, identify the owned worker tree during execution and track each
PID with its kernel start ticks and boot ID. Record the live identities and memory around report
recovery and archive. Process PSS and private memory describe the worker. Record host
`MemAvailable` separately. Timestamp both the archive request and its response.

Confirm zero tracked identities within 10 seconds of the **request** and again 30 seconds after the
**response**. If either sample is missing or any tracked identity survives, record the owned ID,
the surviving PID/start ticks or the missing sample, and hold the next worker. Keep existing user
sessions running. For routine work, the recovered report and confirmed archive are sufficient.

## Staged workflow

Proceed in this order, widening only as needed:

1. **Plan** the changed paths and proposed profiles. The `plan` command is read-only: it
   prints its selection and does not install tools, run checks, or start services.
2. **Preflight** the selected profile and stage. It checks the required tools, versions, declared
   environment, paths/permissions, Docker access, and only the ports that the selected harness will
   use. It must not install software, alter permissions, stop listeners, or claim that a successful
   port probe reserves a port. A preflight pass is not a test pass.
3. **Fast** checks catch inexpensive formatting, syntax, policy, and static-contract failures before
   focused or integration work. They do not start application servers or substitute for tests.
4. **Focused** checks run the bounded tests/lints mapped to changed paths. Local Rust requires an
   explicit real workspace package. Web focused runs OpenAPI and Vitest after lint/typecheck. If
   Rust impact is unclear, use the hosted workspace integration plan.
5. **Integration** uses existing harnesses and CI job commands with their documented prerequisites.
   Do not run full Rust, database, browser, or smoke integration on the production host by default.
   A hosted job performs its own preflight and runs its existing command once; do not duplicate that
   same check through the dispatcher.
6. **Final CI** runs on the confirmed commit and retains every existing required job and the
   `required` aggregate. Neither path filtering, a reused result, nor `verify-all` alone proves that
   final CI passed.

Stop before an expensive stage when its prerequisite fails. Exit status is 0 for success, 1 for a
check failure, and 2 for invalid input or an unmet precondition. Preserve the underlying command's
exit code in its receipt.

## CLI usage

The examples below run from the repository root. From a subdirectory, invoke the script by its
absolute path; the dispatcher resolves the same repository root, argv, and cwd in either case.
It does not fetch a missing Git ref.

```bash
# Print changed paths and proposed checks without running them.
python3 scripts/qa/dev-check.py plan --base origin/main --format json

# Check prerequisites only; no installation or test execution.
python3 scripts/qa/dev-check.py preflight --profile web --stage focused --environment local

# Run promised fast checks and allow eligible deterministic receipt reuse.
python3 scripts/qa/dev-check.py run --profile web --stage fast --reuse

# Run focused QA checks selected by the profile.
python3 scripts/qa/dev-check.py run --profile qa --stage focused
```

Profiles are `docs`, `rust`, `web`, `python`, `qa`, `db`, and `all`; stages are `fast`, `focused`,
and `integration`. `plan` can return multiple profiles. An unknown or shared configuration path
widens the plan rather than passing without checks. Rust focused execution requires
`--package <workspace-package>`. `all/focused` refuses execution and prints the complete hosted
plan. `run ... --stage integration` prints a plan without running a child.

The QA quick profile runs only its listed quick/static checks. Integration plans point to existing
hosted jobs or harnesses; they do not claim `verify-all` is all of CI. Web lint/typecheck commands
must run through `npm run ... --workspace @lagrange/web`, which gives Biome its package cwd at
`apps/web`.

## Changed paths to checks

| Changed paths | Fast | Focused / integration | Final CI |
|---|---|---|---|
| Markdown, docs, repository instructions | Diff whitespace, references, and scope checks | Add the affected code profile if the change also alters product structure | Existing required aggregation |
| `crates/**`, `data-pipelines/collectors/**`, `apps/api-server/auth/**` | `cargo +1.97.1 fmt --all -- --check` | Explicit package: Clippy and bounded tests; the full `api-server` test bundle and library tests are hosted-only; full workspace is hosted integration | Workspace Clippy, chart acceptance, and workspace tests |
| `apps/web/**` and Web npm configuration | `npm run lint --workspace @lagrange/web`; `npm run typecheck --workspace @lagrange/web` | Focused: OpenAPI and Vitest. Hosted integration: production build and `bash scripts/qa/candidate-web-e2e.sh` | Existing Web job |
| `nt/**`, Python checks, or fixtures | AST syntax check for changed Python files | Confirm locked environment and Phase0 prerequisites; `uv run --project nt pytest -q`, with focused selection recorded in argv where appropriate | Existing Python and mixed-workspace jobs |
| `scripts/qa/**`, `scripts/ci/**`, workflows | `bash -n` for changed shell, Python AST, workflow YAML/contract checks | Relevant unittest/self-test and impacted existing harness | Policy and impacted jobs, then all required jobs |
| `deploy/db/**` or migration contracts | `bash deploy/db/integration-validation/static-check.sh`; `bash deploy/db/integration-validation/validate.sh --self-test` | `bash deploy/db/integration-validation/validate.sh --evidence-dir <new-private-path>` | Existing PostgreSQL job; do not skip runtime validation |
| `Cargo.lock`, workspace manifests, `.cargo/**`, toolchain, shared config, or unclassified paths | Applicable fast checks across the repository | Every affected area; use full integration when impact is uncertain | Every required job |

Keep the legacy `scripts/verify-all.sh` and `scripts/verify-all.ps1` checks intact when aligning their
Rust arguments with CI. They are useful local entry points, not a replacement for hosted CI. The
required Rust CI commands include:

```bash
cargo clippy --workspace --all-targets --all-features --locked -- -D warnings
cargo test -p api-server --test http_owner_equity_v2_chart --locked
cargo test --workspace --locked --no-fail-fast --features kis-client/test-support
```

## Preflight and receipts

Preflight checks only prerequisites needed by the selected profile: pinned tools, declared
non-secret environment-variable presence, accessible input/output paths, Docker availability when
needed, and harness-specific ports. It reports missing npm/uv/Chromium preparation commands without
installing them. Existing harnesses remain responsible for runtime port reservation, process
identity, and cleanup. A probe is not a reservation. Report port and observed errno for bind/access
failures, not credentials or secret values.

Receipts are written to ignored `target/dev-check/<run-id>/` private directories. JSON records
include schema version, check ID, target HEAD, input fingerprint, argv, cwd, start/end and duration,
original exit code, verdict, and evidence path. Fingerprints cover relevant source (including new and
deleted paths), lock/manifests/configuration, dispatcher/profile version, tool versions, OS/architecture,
and permitted non-secret environment conditions. Local Rust commands select `+1.97.1` explicitly and disable
rustup auto-install; formatting also removes `RUSTFMT` overrides so the checked formatter executes.
Receipts record these effective environment overrides. Compare inputs before and after a check; a changed
input, timeout, partial run, parse failure, or unknown external condition makes it ineligible for
reuse. Symlinks (including ancestors), nonregular files, and unreadable inputs block execution
instead of following unknown data. Failed commands retain bounded, redacted diagnostics in the
private receipt directory; the CLI prints the path and the receipt records its hash.

Automatic reuse is initially limited to deterministic checks whose complete inputs can be bound,
such as formatting, shell/Python syntax, and manifest-only pin checks. Other checks may be recorded
but are not automatically reused. DB, browser, service-health, network, clock, permission, process,
and final required CI checks run every time. A reused result is labeled `REUSED` with its source
receipt and original target commit, never as a new `PASS` for the current commit. Package/build
caches and receipt reuse are separate; a cache hit does not satisfy a check.

## Static file evidence

Use one baseline for explicit non-secret repository files, including private evidence when required:

```bash
python3 scripts/qa/dev-check.py evidence --path AGENTS.md --path scripts/qa/dev-check.py
# Use the index path printed by capture. This placeholder is not a literal run ID.
python3 scripts/qa/dev-check.py evidence --index target/dev-check/CAPTURE_RUN_ID/index.json
```

Capture writes a private `index.json`; verification writes a fresh private `result.json`.
`--format json` returns the same concise summary as machine-readable JSON, not file bodies or
full inventories. The index contains only schema version and file rows: normalized relative path,
SHA256, size, LF count, octal mode string and decimal `mtime_ns` string. The command streams each
unique file once per invocation; repeated identical references share that observation. Conflicting
duplicate rows and invalid indexes fail before indexed sources are opened. A new invocation reads
the files again. `total_bytes_read` counts indexed file bytes, excluding the index JSON itself.
Do not reuse an old comparison as the final observation after intervening writes.

Indexes are bounded to 4 MiB and 10,000 rows. Symlinks, nonregular files, secret-looking paths and
unsafe paths are refused. A mutation detected during reading is refused; this does not establish
custody beyond that observation. Capture is `STATIC_FILES_CAPTURED`, a match is
`STATIC_FILES_MATCH`, and a mismatch exits 1; invalid input exits 2. These results do not authorize
runtime receipt reuse or replace tests, required preservation fields, hosted CI or Owner acceptance.
If a task requires additional custody fields, retain that specific proof alongside this index.

## R5 Paper SQL integration fixture

The required `postgres-integration-validation` job runs on `ubuntu-24.04` and keeps the existing
migration/role validation before the R5 fixture. The fixture builds the locked
`migration-contract` integration target with Rust `1.97.1`, then reads the actual ELF's test list.
It requires the original nine ignored `paper_0067` SQL cases and the ordinary source-contract case;
any additional test in that module is also recorded and run once by its full name with
`--exact --include-ignored --test-threads=1`. A passing job requires each named `ok` line and its
individual one-pass, zero-fail, zero-ignored summary. `--show-output` keeps libtest result lines separate
from captured diagnostic markers.

The test binary, guest runner, and `libfaketime.so.1` run in one disposable no-network container
from PostgreSQL image
`postgres@sha256:3a82e1f56c8f0f5616a11103ac3d47e632c3938698946a7ad26da0df1334744a`.
The runner installs only Ubuntu 24.04 package `libfaketime=0.9.10-2.1` inside GitHub Actions and
discovers its library path from `dpkg-query`. PostgreSQL and the test process share the isolated
UID-999 realtime offset file required by `paper_0067.rs`; this configures process realtime for this
test authority only. It does not establish host-clock, monotonic-clock, or Root Origin evidence.
The controller compiles the checked-in `r5-paper-clock-wait.c` into the owned input stage and
records source and ELF hashes. Only PostgreSQL preloads this Linux epoll passthrough before
libfaketime, so its SIGALRM handler sees the same shifted wall clock as its query. The test
process keeps libfaketime alone; SQL timeout settings and assertions are unchanged.

The fixture has a 900-second execution deadline and a separate 120-second cleanup reserve. Its
private `RUNNER_TEMP` result records named outcomes, image/package hashes, process reaping, container
removal, and stage disposition. CI prints sanitized named outcomes to the step summary, preserving
the existing artifact upload restrictions. The result and bounded container/test logs remain in a
mode-0700 private directory. Runtime acceptance comes only from the
hosted job: local Python mocks and shell syntax checks do not verify Docker, PostgreSQL, native
linking, or the Rust tests.
The required policy job separately runs the controller's pure failure/cleanup regressions.

The hosted `paper-image-integration` job builds all 13 images and then runs the lifecycle fixture.
It is part of the `required` aggregation; its first six passing runs took 88 to 129 minutes.
The separate `paper-lifecycle-fast` job is an iteration aid. It is outside `required` and is not a
release gate. It passes `--lifecycle-subset` to `scripts/ops/build-paper-fixture-images.sh`, builds
only `api-server` (D1) and `paper-scheduler` (D7), and runs the same lifecycle fixture. Hosted runs
have taken about 31 to 55 minutes.
Its manifest gives the other 11 services the syntactic placeholder ID `sha256:` followed by 64
`a` characters, and its `checks.json` records `"mode": "lifecycle-subset"`. A pass does not show that those 11 images build, that the D8
producer receipts verify, or that the 13-image manifest holds real IDs. It also does not pass the
full job's evidence step, which refuses a subset `checks.json`. Only the full job's pass counts
for a release.

The dispatch-only workflow `.github/workflows/paper-lifecycle-dev.yml` is a dev loop for
lifecycle defects that are fixed in Python. `gh workflow run paper-lifecycle-dev.yml --ref <branch>`
runs its `build-images` job. That job performs the same two-image subset build and evidence check as
`paper-lifecycle-fast`, then stores the two images, the manifest and `checks.json` as the artifact
`paper-lifecycle-dev-images-<full sha>` for three days, then runs the genuine fixture. A later
`gh workflow run paper-lifecycle-dev.yml --ref <branch> -f image_commit=<sha>` runs `run-fixture`.
That job runs the fixture code of the dispatched commit against the stored images and the release
source of `<sha>`. It loads the images and checks their revision label and their ids against the
stored manifest, then calls the fixture with `--dev-code-overlay`. It needs no Rust build. The path
guard refuses the run unless `<sha>` is an ancestor of the dispatched commit and every path changed
since then (renames count as both paths) is under `scripts/ops/`, `scripts/ci/`, `scripts/qa/`,
`docs/` or `.github/`, or is a top-level `*.md` file. Even under those prefixes, it refuses the
image inputs `docs/contracts/owner-beta-paper-audit-projection-v1.json` and
`scripts/ops/lib/release-build-layout.sh` and the image build scripts. In that case, build new
images first. With the flag, the fixture prints `PAPER_GENUINE_FIXTURE_MODE=DEV_CODE_OVERLAY`
first, and a success reports `"status": "DEV_PASS"` and `"runtime": "DEV_CODE_OVERLAY"`. That is
never a genuine pass. It proves nothing for a release and does not replace `paper-lifecycle-fast`
or `paper-image-integration`. Scripts that the installed release tree runs come from `<sha>`, not
from the dispatched commit. The workflow file must be on `main` before it can be dispatched.

## Explicit local heavy execution

Use the same private runtime directory across worktrees. The CLI verifies Linux, directory owner,
mode 0700, symlink-free ancestry, and a regular owner-held mode-0600 lock file. It uses a fixed
`lagrange-dev-check-heavy.lock` name. If `XDG_RUNTIME_DIR` is unavailable, supply one shared private
location outside worktrees; the CLI does not create or repair that directory.

```bash
# Requires the pinned toolchain, package prerequisites, and an existing private runtime directory.
python3 scripts/qa/dev-check.py preflight --profile rust --stage focused --package domain
python3 scripts/qa/dev-check.py run --profile rust --stage focused --package domain
# Alternative: append --heavy-lock-dir /absolute/shared/private/runtime

# Print every hosted job and command when impact needs full integration.
python3 scripts/qa/dev-check.py run --profile all --stage integration
```

The slot is acquired before a heavy child starts. A competing invocation exits before spawning;
Rust children receive `CARGO_BUILD_JOBS=2`. The lock remains through communicate/reap, without a
parent-only timeout kill. Ctrl-C waits for the owned child to exit before releasing the slot. The
child inherits the lock descriptor so an abrupt CLI termination does not release the direct
child's slot prematurely. Detached descendants and existing harness cleanup remain outside this
small lock's supervision. The `ci` label only bypasses the local slot on an actual GitHub Actions
runner; it is not a local bypass flag.

The shared runtime directory also holds `lagrange-dev-check-heavy-state.json`. The CLI writes this
mode-0600 file atomically while it holds the shared slot. It records the boot ID, a hashed Git
common-directory identity, Cargo package and target scope, build class, run interval, observed
process IDs and start ticks, and the retry reason. It does not record command arguments, environment
values, child output, or raw journal messages. A stale-boot record does not block a new boot.

The retry scope ignores the worktree path, candidate SHA, target directory, helper process, and test
filters. Cargo package versions and equivalent target-option spellings normalize to the same scope.
The build class is the Cargo subcommand and profile.
A blocked `--lib` build also blocks a retry that adds another target or selects the default target
set. After a broad failure, a named integration target can still run. A failure of that named target
blocks its own retry and a broader run that includes it. A full pytest failure leaves individual
Python test files and the Web checks available.

After a failed child exits, the CLI caps kernel journal output at 1 MiB and stops the read after four
seconds. Its search window includes reports delivered up to 30 seconds later. It matches the event's
boot ID, source monotonic time, victim PID, and observed process start ticks. The state records both
the event source time and the journal receipt time. This catches a compiler killed below a
still-running Cargo process and keeps delayed delivery distinct from event occurrence. A global OOM
count, an unrelated victim, or exit status 137 alone never confirms an OOM. The CLI queries the
journal for every failed child, including Cargo or harness failures that return 101 without signal
text. A matching victim blocks the retry even when the parent returns an ordinary-looking code.

If Cargo exits 101 after spawning a child, without a recognized compiler or test failure
diagnostic, and the initial journal lookup finds no cause, the helper
retains the observed processes. An equivalent request checks again for delayed reports. During the
30-second delivery window it reports `awaiting_descendant_oom_report`. After the window, a
successful lookup with no matching event allows the retry. Missing evidence keeps the hold in place.

A plain compile or test failure keeps its exit code and stays retryable when no victim is correlated
and there are no abnormal termination signs. A signal or status 137 without a matching victim leaves
an uncertain block. An unavailable journal or incomplete process observation also blocks an
abnormal termination. An interrupted helper that reaps a failed child also leaves a block. A matching
victim PID without source event time blocks even when Cargo returns 101. The blocked command prints
its reason and scope ID. A later equivalent invocation checks again for a delayed kernel report
before it refuses to start another child. The helper only searches the
30-second delivery window. A confirmed OOM or an unexplained signal remains blocked until the
host operator clears it. The temporary `awaiting_descendant_oom_report` hold follows the expiry rule above.

### Clear one retry block on the current boot

Review the printed reason and selected entry in `lagrange-dev-check-heavy-state.json`. For a confirmed
OOM, compare the stored PID, start ticks, event time, and receipt time with the kernel journal. For an
uncertain block, inspect the journal around the recorded run interval. Use
`journalctl -k --boot="$(cat /proc/sys/kernel/random/boot_id)" --no-pager`. Only the host operator
may authorize a same-boot retry after that review. Use the same private runtime directory as the
blocked command. Copy its scope ID from the blocked message and read the current boot ID from
`/proc/sys/kernel/random/boot_id`.

```bash
python3 scripts/qa/dev-check.py heavy-clear \
  --scope-id <scope-id> \
  --boot-id "$(cat /proc/sys/kernel/random/boot_id)" \
  --heavy-lock-dir /absolute/shared/private/runtime
```

The command acquires the shared slot and removes only the named blocked record. It preserves every
other block. If a heavy child holds the slot, the command exits without changing state. Wait for the
child to exit, review the incident, and run the clear command again. Never kill a lock owner, unlink
the lock file, or edit the state file to bypass a block. The current boot ID must match; after a
reboot, the CLI ignores records from the prior boot. If the state file is corrupt or incomplete, the
CLI refuses every local heavy start. Preserve that file and use the hosted integration path until an
operator can resolve the state safely.

The default local focused check for `api-server` is hosted-only. `run` refuses it before the fast
stage or preflight starts Cargo. `preflight` reports the same blocker before tool-version probes.
Use hosted job `workspace-tests` for the full package test bundle.

The shared-slot helper also rejects API-server test commands that select the library by default,
`--lib`, `--tests`, `--benches`, `--all-targets`, or a workspace selection that includes `api-server`. A
test-name filter after `--` does not narrow Cargo's target. An explicit target such as
`--test http_owner_equity_v2_chart` remains eligible. Combining `--lib` with `--test` remains
blocked. Preflighting `--check-id cargo-clippy-workspace` remains available.

Package test prerequisites are a small explicit map backed by the source files listed in
`check-profiles.json`. Clippy alone needs no DB or Phase0. All 16 actual workspace names are accepted.

| Package test scope | Prerequisites beyond the Rust toolchain |
| --- | --- |
| `domain` and the other unlisted pure packages | No DB, Python environment, or Phase0 requirement |
| `market-data` | Prepared Phase0 curated bars tree |
| `job-queue` | Prepared Phase0, locked NT environment/uv, Python 3.12 with pyarrow selected by `PYTHON` (default `python`), fixed intraday disposable QA URL |
| `api-server` | Locked NT environment/uv and the same Phase0 generator interpreter; fixed intraday disposable QA URL |
| `collectors`, `result-model`, `migration-contract` | Configured, reachable disposable loopback DB |

A package DB preflight checks URL routing/contract and TCP reachability, without authenticating or
claiming schema readiness. It does not bind the occupied DB port to test whether it is free. The
hosted workspace and PostgreSQL jobs probe free startup ports before their harness starts the DB.
Their preflights follow pinned toolchain/dependency preparation. Hosted Clippy narrows preflight
with `--check-id cargo-clippy-workspace`; the smoke host Cargo call uses
`--check-id cargo-test-workspace`. Preflight runs no compile, install, or test.

Local independent workers default to two, at most three plus a coordinator, with separate write
scopes. Light checks may run two at a time with distinct output paths. Existing hosted job VM
parallelism remains; heavy commands within each VM run sequentially. Production retains its
one-service, Cargo-2, Compose-1 policy and existing batch health gates.

## Hosted cache policy and evidence

Separate `actions/cache/restore` and `actions/cache/save` use verified v5.0.5 commit
`27d5ce7f107fe9357f9df03efb73ab90386fccae` (Node 24 runtime). Cache errors allow the real command
path to proceed. Installs/tests/builds always run, including `npm ci` and locked uv sync. The pinned
setup-node action has `package-manager-cache: false`, preventing a second implicit npm cache.

| Cache | Allowed path set |
| --- | --- |
| Cargo downloads | Only registry index/cache/src and git db/checkouts under the public Cargo home |
| Cargo output | Stable job-specific `RUNNER_TEMP/lagrange-cargo-target-*` for Clippy, workspace, PostgreSQL, and smoke host Cargo |
| npm downloads | Web job's `RUNNER_TEMP/lagrange-npm-cache-web/_cacache` |
| uv downloads | Workspace/Python job-specific `RUNNER_TEMP/lagrange-uv-cache-*` |
| Docker layers | Stable per-service `RUNNER_TEMP/lagrange-smoke-build-cache/import/<service>` |
| Paper D1 experiment | One bundle containing only the compiled public `polars-core` library, Rust metadata and the integrity and compatibility fields needed to reuse them for `api-server` |

To measure the D1 cache, dispatch `ci.yml` twice on the same candidate branch with
`paper_d1_cache=true`, `paper_build_timings=false` and a new ASCII `cache_epoch` shared by both
runs. Wait for the first run's post-CI save and confirm the key in the GitHub cache inventory
before the second dispatch. Only full Paper on a same-repository manual branch run opts in.
The first D1 build compiles the locked crates.io `polars-core` normally. On a compatible hit,
the wrapper uses the saved library and Rust metadata, regenerates dependency information and
checks it against the cold build. The rest of the build and all official verification still run.
The cold run transfers one bounded file to the post-CI save job in a one-day same-run artifact.
A hit emits only its result. Omit the input to run the original path.

Record the `PAPER_D1_CACHE_RESULT` from each full Paper job, the exact key and upload/restore
evidence, four ELF hashes, 13 image revisions and 13 lifecycle results. Compare D1 Cargo time
and creation-to-`required` time. Include the cold post-CI save when reporting total elapsed
time and aggregate runner use. Cargo invokes rustc for the dependency on a hit and can still
count the unit as `Compiling`.

Keys bind the validated ASCII namespace, OS/image/architecture, actual tool versions, locks,
manifests/configuration and relevant flags/feature lane. Source revision suffixes permit compatible
prefix restoration while Cargo/installs still validate current inputs. Docker identity includes
BuildKit/Buildx, Compose/Engine and build inputs including base digests. Cold/warm paths are stable
because GitHub's cache version also incorporates the path set. Credentials/config, installed
`node_modules`/`.venv`/`.next`, repository target/evidence, provider data, DBs, receipts and logs are
excluded. The temporary Compose override only adds two service build-cache fields.

PRs restore only. Saves require a successful trusted same-repository push/dispatch, a successful
restore miss or prefix match, and successful job checks. Exact hits skip saves of immutable keys.
The smoke also requires a validated new export before saving each Docker store. Its private
`docker-container` builder is passed explicitly; the default builder and shared caches are untouched.
Research-worker builds to completion before candidate-runner starts. Export goes to separate `new`
paths with `mode=max,ignore-error=true`; missing/failed exports do not invalidate a completed real
build and are never promoted/saved as an export success. Layer caching does not export Cargo cache
mounts. A validated new export replaces only that job's restored service directory, avoiding stale
local blobs without deleting remote cache entries or pruning shared builders. The no-cache context
audit and six fresh Raw probe volumes, locked downloads, and offline
compile run on every smoke.

For hosted layer caching, each service's Compose `build --print` output is reduced to one validated
Bake target before execution with the private builder and `--load`. Compose also prints unselected
`db-migrate` and `db-role-bootstrap` definitions; only these known auxiliary definitions may be
present, and they are removed from the executed graph. The default group must select only the
requested service and its values are preserved. Both Compose 2.38 local-load output
(`type=docker,load=true,push=false`) and newer `type=docker` output are accepted exactly; registry
push, destination paths, and additional outputs remain rejected. Compatibility checks exercise the
actual runner-image Compose version as well as the local version before a new hosted proof.
Bake receives only the exact
service export `fs.write` grant, plus the import `fs.read` grant when that store is configured.
Unknown targets, selected target references, outputs, privileges or cache paths stop before the
build with a fixed rejection code. Local
and unavailable-cache paths retain the original single-service Compose command. This uses Bake's
[explicit filesystem grants](https://docs.docker.com/reference/cli/docker/buildx/bake/#allow)
without changing production builds or disabling filesystem admission.

`cache-evidence.py record` writes private JSON and bounded step summaries with workflow/job/SHA,
namespace, keys, exact/prefix/miss/unknown restore state, save outcome, bytes or unavailable, and
actual command durations. A successful save action outcome is `attempted_unverified`: this action
has no outputs and can return success after a warning. Persistence requires the upload log,
cache inventory and warm matched key. Cache transfer durations and resource metrics not available
from the commands remain unavailable; a zero command stage means no separate command of that type.
Smoke separates Docker image command time from the host Cargo command time (compile plus synthetic
ingest); remaining probe/functional work is test time. This is not isolated compiler performance.

```bash
# Compare recovered records in an owner-private directory; no token/environment dump is an input.
python3 scripts/ci/cache-evidence.py compare --cold /private/cold.json --warm /private/warm.json \
  --output /private/comparison.json --summary /private/comparison.md
```

Comparison rejects malformed/missing fields, mismatched workflow/job/SHA/namespace/compatibility
key and inconsistent duration totals. Unknown durations prevent a fabricated total. Peak RSS/cgroup
and OOM observations are unavailable until measured. The preparation snapshot on 2026-10-13 showed
zero active cache entries/bytes; the configured storage-limit endpoint returned 402, so the configured
limit remains unknown. This response does not establish that restore/save is blocked. Observe real
cache usage, sizes and evictions during proof without changing billing, limits or permissions.

After the coordinator freezes the candidate, recover/deduplicate any qualifying runs, then perform
one cold and one warm run per workflow on the same SHA and cache namespace. The initial bound is
two CI plus two smoke runs; do not delete caches or blindly retry. Preserve private logs and compare
restore/save transfers with install/build/test durations. All eight CI jobs and seven required needs
remain mandatory. Hosted policy parses `verify-all.ps1` with pwsh's Parser without executing it;
local parser verification is pending where pwsh is unavailable.

## Accepted cold/warm measurements

The coordinator accepted this proof on 2026-10-13. All four runs use code SHA
`0ffcdaa86db8dad518733b9a5eabf8a3ca20f642`, ref `orange-dugong`, and cache namespace
`dev-eff-0ffcdaa-20261013t0905`. The namespace was empty before cold; warm began only after cold
checks, exports and actual uploads passed. Each phase ran once, consuming two CI and two smoke runs.

| Workflow | Cold run | Warm run | Workflow wall, cold → warm | Observed reduction |
| --- | --- | --- | --- | --- |
| CI | [38374111152](https://github.com/sihioov/Lagrange/actions/runs/38374111152) | [38379831598](https://github.com/sihioov/Lagrange/actions/runs/38379831598) | 1,236 → 1,193 s (20:36 → 19:53) | 43 s, 3.5% |
| Research smoke | [38374200057](https://github.com/sihioov/Lagrange/actions/runs/38374200057) | [38379903633](https://github.com/sihioov/Lagrange/actions/runs/38379903633) | 2,709 → 212 s (45:09 → 3:32) | 2,497 s, 92.2% |

Workflow wall is `run_started_at` through terminal `updated_at`, including orchestration overhead.
It is distinct from summed job durations: CI jobs run on separate VMs. The smoke job itself measured
2,703 → 206 seconds. These are one matched cold/warm pair, not a repeatability guarantee or a claim
about application runtime performance.

All 13 cold restore records were misses; all 13 warm records were exact hits. Saved-key logs, REST
inventory and warm matched-key logs prove ten distinct persisted cache entries totaling
7,532,199,703 archive bytes, with the same IDs and versions retained through warm. Shared Cargo
download reservation losers resolve to Clippy's successful upload; they are not additional uploads.
All six `cache-evidence.py compare` commands passed. A save action's generic success was not used
as proof of upload.

The following values are seconds; each cell is cold / warm. Command totals sum the recorded install,
build and test stages. Cache-step totals are recovered separately from hosted step timestamps.
Cargo test commands can include compilation, so the test column is not pure test-body execution.

| Job | Install | Build | Test | Command total | Cache steps | Whole job |
| --- | --- | --- | --- | --- | --- | --- |
| Clippy | 7 / 7 | 127 / 53 | 0 / 0 | 134 / 60 | 7 / 7 | 150 / 73 |
| Python | 6 / 5 | 0 / 0 | 78 / 75 | 84 / 80 | 5 / 7 | 96 / 95 |
| Web | 64 / 40 | 19 / 20 | 477 / 518 | 560 / 578 | 5 / 2 | 576 / 588 |
| Workspace | 16 / 11 | 0 / 0 | 1,042 / 1,063 | 1,058 / 1,074 | 129 / 82 | 1,225 / 1,181 |
| PostgreSQL | 8 / 8 | 0 / 0 | 681 / 431 | 689 / 439 | 17 / 22 | 712 / 470 |
| Research smoke | 17 / 15 | 2,567 / 73 | 85 / 91 | 2,669 / 179 | 15 / 19 | 2,703 / 206 |

The slower Web and workspace command totals prompted a cache-scope review. Web installation fell
24 seconds and cache-step time fell 3 seconds, while its tests increased 41 seconds; the whole Web
job increased 12 seconds. Workspace test time increased 21 seconds, but cache-step time fell
47 seconds and the whole job fell 44 seconds. The cause of test-time variation is unverified.
Keep the bounded download/build caches: the measured restore/install cost does not explain these
regressions, and both overall workflows improved. Do not promise that every job or test becomes
faster, or shrink caches based on an unproven attribution.

Both CI runs passed all eight jobs, including `required`. Each policy job passed 30 CI/cache
contracts, 38 QA tests and the hosted PowerShell Parser check. The corrected `service_status`
target passed all four tests in each run, including the commit/rollback lock regression. Both Web
jobs passed 61 Vitest files / 487 tests, 32 wrapper regressions, and the wrapper's complete-coverage
gate. PostgreSQL passed its explicit runtime no-SKIP gate. Both smoke runs emitted functional PASS.
Installs, checks and fresh Raw probes continued on warm hits; only immutable-key save steps and
failure-only diagnostics were skipped. Sequential service builds and production build limits remain
unchanged.

Private evidence is retained under
`target/dev-efficiency-20261013-xxewtlef/wp3/hosted-0ffcdaa/`. The coordinator verified all 102 files
in `evidence-manifest.json` (SHA-256
`7fa1c8fb83cf02ce8837dc1ff34d1640b5211c91c733744a939d4221631aed8f`) and all eleven before/after
source pins. The separate `target/dev-efficiency-20261013-xxewtlef/coordinator-hosted-acceptance.json`
records acceptance and the skipped-step audit. Private logs and receipts are not committed.

## Final-check and scope limits

Earlier failed candidates, including the `44077a4` fixture failure, remain in the
[plan history](../superpowers/plans/2026-10-13-development-efficiency.md). The original bootstrap
SQLSTATE was not emitted; passing the corrected fixture does not prove the earlier failure's cause.

Hosted output did not expose individual browser counters/cleanup receipts, peak RSS/cgroup/OOM
measurements, or successful removal of every smoke resource. The mandatory six fresh Raw volumes,
locked download/offline compile and no-cache audit are evidenced by pinned successful control flow,
not six individual receipts. Cleanup traps suppress errors; a successful cleanup step alone does not
prove every removal. Seven older cache entries disappeared while all ten current entries remained;
their disappearance cause and the configured quota are unknown. None of these missing measurements
is inferred from successful runs.

The hosted workflow remains the final gate and keeps its required jobs and aggregation. This work
establishes the documented tooling and this bounded cache comparison. It does not authorize a main
merge, provider access, trading, deployment, extra machines, or changed production build limits.

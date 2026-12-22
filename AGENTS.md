# Repository Agent Instructions

## Agent skills

### Issue tracker

Use GitHub Issues for engineering tickets. See `docs/agents/issue-tracker.md`.
Use the issue number in new `feature/`, `fix/` and `hotfix/` branches. Default branch is `develop`: daily work (`feature/{issue}-slug`, `fix/{issue}-slug`) targets `develop`; release promotion is a direct `develop` → `main` PR (merge commit) followed by tag `vX.Y.Z` and `release-delivery.yml`; hotfix targets `main` and is back-synced to `develop` (`main` → `develop` or `hotfix/*` → `develop`, merge commit). `release/X.Y.Z` is an optional backward-compatible path only. Follow the
[branch and review procedure](docs/runbooks/development-verification.md#branches-and-pull-requests)
when choosing a base, opening a PR, or propagating a release fix. Delete temporary CI branches (`verify/*`, `benchmark/*`, `diag/*`) from the remote immediately after verification.

### Triage labels

When triaging issues, use the five labels in `docs/agents/triage-labels.md`.

### Domain docs

Use the shared root glossary and the ADRs in `docs/decisions/`.
See `docs/agents/domain.md`.

## Development roadmap maintenance (mandatory)

- Read [docs/ROADMAP.md](docs/ROADMAP.md) before substantial project work. It is the
  Owner-adopted source for current priorities, task IDs, completion criteria, and progress.
  `docs/STATUS.md` preserves dated historical evidence; its older "current" claims are not
  the current execution plan.
- For product roadmap work, identify the relevant roadmap task ID before implementation. Update its checkbox/status,
  blockers, top-level next action, and change history in the same change when work advances,
  completes, changes scope, or reopens. Record post-commit deployment/observation evidence in
  a follow-up documentation commit without modifying an installed immutable release.
- Mark completion only with a date, target revision, and appropriate verification evidence.
  Distinguish source implementation, isolated checks, deployment, real data receipt, and
  Owner acceptance. Preserve earlier evidence when reopening an item; do not silently delete
  unfinished tasks or weaken their acceptance criteria.
- Roadmap adoption does not fill unresolved simulation-contract values or expand provider,
  data-rights, or trading permissions. Preserve existing explicit approvals; do not request
  them again merely because a task moves to a new roadmap stage.

## Production build resource policy (mandatory)

- On the 14 GiB production host, divide a release image set into logical batches of two or three
  services. Finish and verify one batch before advancing to the next batch.
- A batch is a planning and progress-reporting unit, not permission for parallel Rust builds.
  Within every batch, invoke Compose for exactly one service at a time. Never submit the full
  release set, or two Rust-producing services, to one concurrent Compose/Buildx graph.
- Keep `COMPOSE_PARALLEL_LIMIT=1` and `CARGO_BUILD_JOBS=2` for production release builds. Run long
  builds in a background systemd service with lowered CPU/I/O priority so a Paseo disconnect does
  not terminate the build and the running application remains responsive.
- Between batches, check available memory and swap, the kernel journal for OOM events, the build
  exit status, and production service health. Do not begin the next batch while any prior build or
  compiler process remains active.
- If an OOM event or control-plane/service termination occurs, stop the build, restore affected
  services, and resume only with the one-service-at-a-time policy. Never retry the all-images
  parallel command. After all services are cached, use the official image builder to validate
  every image and write the immutable release manifest.

## Production release gate (mandatory)

- **Owner decision (2026-12-16, [ADR-0012](docs/decisions/0012-track-consolidation-and-operational-policies.md)):**
  external KIS VTS (`VTS-01D`) is the primary mock execution path, and internal Paper (`R5`) is
  formally frozen (`CLOSED`, `ENABLE=false`; `R5-04`/`R5-05` `PAUSED`). `paper-image-integration`
  is removed from `ci.yml`'s `required` aggregation and from `scripts/ci/release_delivery.py`'s
  release check. `paper-image-integration`, `paper-lifecycle-fast`, `paper-root-preflight` (gated
  behind `workflow_dispatch` with `inputs.paper_image_integration=true`), and
  `paper-lifecycle-dev.yml` are opt-in manual jobs outside `required`.
- Do not cut or deploy a production release from `main` unless `required` passed on the release
  candidate and `release-delivery.yml` builds and signs all 13 production images. Migrations
  0001 through 0076 (including 0068 and 0069, which are not behind the `ENABLE` gate) remain
  validated by `postgres-integration-validation` inside `required`. Release, deploy, and any
  future Paper activation remain Owner actions.
- Re-enabling internal Paper (`R5`) or setting `ENABLE=true` requires a new explicit Owner
  decision recorded in `docs/ROADMAP.md` and restoring `paper-image-integration` as a release
  gate. Historical context: `paper-image-integration` was outside `required` on 2026-11-13
  (PR #12), restored on 2026-11-14 until `R5` was frozen on 2026-12-16 (ADR-0012).

## KIS Open API safety boundary (mandatory)

This release uses KIS only to collect read-only Korean market and corporate-action data.  A live
market-data host or a production App Key does not authorize trading.  Account access and every
order-capable path remain out of scope until the user explicitly starts a separate live-trading
project.

### Allowed network surface

- `POST /oauth2/tokenP` is allowed only to obtain or reuse the REST access token.  Cache and reuse
  the token according to its expiry; never issue a token for every request.
- Market-data requests must be `GET` calls and must match one of these exact path/TR-ID pairs:
  - `/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice` — `FHKST03010100`
  - `/uapi/domestic-stock/v1/quotations/inquire-price` — `FHKST01010100`
  - `/uapi/domestic-stock/v1/quotations/chk-holiday` — `CTCA0903R`
  - `/uapi/domestic-stock/v1/ksdinfo/paidin-capin` — `HHKDB669100C0`
  - `/uapi/domestic-stock/v1/ksdinfo/bonus-issue` — `HHKDB669101C0`
  - `/uapi/domestic-stock/v1/ksdinfo/dividend` — `HHKDB669102C0`
  - `/uapi/domestic-stock/v1/ksdinfo/merger-split` — `HHKDB669104C0`
  - `/uapi/domestic-stock/v1/ksdinfo/rev-split` — `HHKDB669105C0`
  - `/uapi/domestic-stock/v1/ksdinfo/cap-dcrs` — `HHKDB669106C0`
- Treat this as a deny-by-default allowlist.  Changing a method, path, TR ID, host, or response
  contract requires explicit user approval, current official KIS documentation, and focused tests.
- The complete EOD bundle is production-market-data only: KIS marks `chk-holiday` and the KSD
  schedule endpoints as unsupported in the mock environment.  This does not permit any production
  trading API; only the read allowlist above may use the live REST host.

### Forbidden surface

- Never call an order, correction, cancellation, reservation, account, balance, buying-power,
  sellable-quantity, execution-history, order-notification, or account WebSocket API.
- Never add or consume account identifiers such as `CANO`, `ACNT_PRDT_CD`, or `KIS_ACCOUNT_REF`
  in the read-only collector.  Do not enable the Compose `live` profile or any live order node.
- Do not copy or run an official KIS sample wholesale.  The official repository and the full XLSX
  specification intentionally contain both read APIs and real trading examples.
- Never print, log, persist in Git, or place in diagnostics an App Key, App Secret, access token,
  account identifier, request/response body, or free-form broker message.

### Rate, pagination, and validation rules

- KIS documents a 24-hour access-token lifetime, a one-issuance-per-day principle, a six-hour
  renewal interval, and a one-token-request-per-minute safeguard.  Use the existing token manager;
  do not add an eager token-refresh loop.
- KIS currently documents at most 20 live REST requests per second per App Key (2 in mock), while
  the project ceiling is the stricter one request per second per endpoint/TR channel and sequential
  execution by default.  Honor broker throttling and `Retry-After`; retries must be bounded and
  classified.
- `chk-holiday` is single-page for this project.  Send blank continuation fields, consume only the
  first response, require the exact target date, and do not call it more than once per daily run.
  Do not follow contradictory continuation tokens returned by that endpoint.
- Daily bars, reference quotes, and `chk-holiday` remain single-page.  Those requests keep their
  continuation fields blank and never follow a broker marker.  For the six KSD action endpoint
  paths, the user-approved current official GitHub sample takes precedence over the contradictory
  XLSX pagination note: initial `CTS` and `tr_cont` are blank; only an exact response header
  `tr_cont=M` permits one or more next GETs with the unchanged query (including blank `CTS`) and
  request header `tr_cont=N`.  `F` is never followed.  KSD pagination is bounded at ten pages and
  repeated response bytes fail closed before any Raw batch is visible.
- A KSD response returns at most 100 `output1` rows.  Production Raw (read-only diagnostics,
  2026-11-16) shows every full 100-row page carrying `tr_cont=F` and every shorter page carrying
  `E`, so whole-market queries were silently truncated.  Owner-approved rule (2026-11-17): a KSD
  chain whose final page has response marker `F`, or has 100 or more `output1` rows (including
  legacy pages without a recorded marker), is truncated.  New collection fails closed on it before
  any Raw batch is visible.  An already-recorded chain of that shape is incomplete evidence: it is
  never absence evidence and never enters cell comparison or action coverage.  Any other non-`M`
  final marker on a page with fewer than 100 rows remains terminal.  The discrepancy and the
  exact sample behavior are recorded in the KIS backfill runbook; no other endpoint may inherit
  this continuation policy.
- ETF11 KSD evidence is collected per symbol (Owner approval 2026-11-17): the Daily EOD bundle and
  the recurring action supplier send each fixed ETF11 symbol in `SHT_CD` on the same six paths and
  TR IDs, so one response stays far below 100 rows.  A whole-market query (blank `SHT_CD`) remains
  only as the operator range CLI's explicit opt-in scope and is subject to the truncation rule.
- Malformed JSON, nonzero `rt_cd`, an undocumented response shape, or a missing target observation
  also fails closed.
- Raw data becomes visible only after HTTP success, JSON/schema validation, and immutable hash
  commit.  Only the documented bonus-issue event is automatically normalized today; unsupported
  nonempty corporate-action types stop the pipeline instead of inventing dates or factors.

### Rights and source of truth

- KIS states that personal market data is for the customer's own-asset investment use and cannot
  be redistributed; corporate and partner use can require separate market-data agreements.  Keep
  the configured entitlement reference/hash and do not expose Raw or Curated data beyond the
  user's confirmed rights.
- Primary references are the current KIS API portal, the official
  `koreainvestment/open-trading-api` repository, and
  `docs/kis_openapi_entiredocs_20260818_030007.xlsx`.  When they conflict, choose the narrowest
  fail-closed behavior and record the exact discrepancy in tests or a runbook.

### Cross-cutting ETF source and runtime boundary

- KIS read-only daily bars and reference quotes are the primary ETF11 price/volume source.  A
  second price API is added only after explicit owner approval of its independent cross-check or
  fallback purpose, priority, and failure behavior, with current documentation and focused tests.
- Once-daily incremental KIS EOD collection is owner-approved.  Its runtime activation is created
  only by the commit-pinned immutable-release installer; legacy static KIS unit/env artifacts are
  not an alternate activation path.  This approval remains read-only and does not authorize any
  account or order API.
- KIND D11 remains a low-volume, manual, operator-confirmed one-calendar-day browser capture.
  Scheduled or timer activation, bulk capture, and full-history backfill remain forbidden.

## OpenDART safety boundary (mandatory)

Stage6 adds OpenDART (`opendart.fss.or.kr`) as a read-only disclosure-evidence source for the
fixed 11 ETF universe.  The owner approved only the core surface below, on 2026-08-19, and only
for fixture-backed Raw adapter work.  Approval covers the request shape, the fixture contract,
and an operator-gated live path.  The owner supplied a key on 2026-08-20 and authorized the live
path; exactly one live request has been made since, a single `GET /api/corpCode.xml`.  Its result
settled the ETF coverage question below: **OpenDART does not model the fixed 11 ETF issues as
disclosure entities**, so `list.json` and `company.json`, both keyed by `corp_code`, have no ETF11
use.  Note also that the live host negotiates TLS 1.2 with a static-RSA suite only, which rustls
does not implement, so the in-process transport cannot currently reach it (see ADR-0004 D10).  Decisions and evidence live in
`docs/decisions/0004-stage6-official-source-contracts.md` and
`docs/runbooks/stage6-source-contracts.md`.

### Allowed network surface

Requests must be `GET` and must match one of these exact host/path pairs:

- `opendart.fss.or.kr` — `/api/list.json` and `/api/list.xml` (disclosure search list)
- `opendart.fss.or.kr` — `/api/corpCode.xml` (corp-code reference archive, a ZIP)
- `opendart.fss.or.kr` — `/api/company.json` and `/api/company.xml` (company overview)

Treat this as a deny-by-default allowlist, exactly as for KIS.  Changing a method, path, host, or
response contract requires explicit user approval, current official OpenDART documentation, and
focused tests.

### Forbidden surface

- Never call any other OpenDART endpoint.  `crDecsn`, `piicDecsn`, `cmpMgDecsn`, `alotMatter`, and
  the original-document file API are explicitly DEFERRED, not allowed.
- Never call `data.go.kr`, `openapi.krx.co.kr`, `data.krx.co.kr`, `kind.krx.co.kr`,
  `seibro.or.kr`, or `api.seibro.or.kr` from code.  Those surfaces remain deferred; the KIND and
  Data Marketplace exports are operator-driven downloads, not automated collection.
- **FSC KRX-listed diagnostic consumed (historical, 2026-08-21):** the exact
  `GetKrxListedInfoService/getItemInfo` coverage probes for ETF `069500` /
  `KR7069500007` and the one owner-approved, non-persisting stock control `000020` /
  `KR7000020008` at `basDt=20260819` are fully consumed.  The source is rejected for ETF11
  identity; no further live FSC query or FSC Raw collection is allowed without a new explicit
  owner approval.  Offline fixture and contract code may remain, but it is not a live allowance.
- **Sole KIND exception (owner-approved ADR-0004 D11, 2026-08-20):** the existing
  `data-pipelines/kind-capture` path may drive KIND's own browser controls for low-volume,
  operator-gated ETF disclosure and correction-evidence capture.  It must not reconstruct or send
  direct HTTP requests, and it grants no permission to another KIND page or endpoint.  Bulk,
  scheduled, or full-history KIND capture remains forbidden until the owner explicitly approves a
  request budget and retention scope.
- Never register an account, request an API key, submit a form, or complete an identity check from
  an agent session.  Those are owner actions.
- The disclosure response kinds (`DisclosureIndex`, `DisclosureEntityMaster`,
  `DisclosureEntityProfile`) are disclosure-source evidence.  They must never be admitted into the
  EOD reference normalizer, the candidate path, or any publication kind set.

### The API key is a query parameter — redact before persisting

OpenDART authenticates with a `crtfc_key` **query parameter**, not a header.  Recorded request
metadata is persisted into `batch.json` and the append-only manifest, so a naive adapter writes the
key to disk permanently inside an immutable store.

- The recorded query must never contain the `crtfc_key` value.  Redact or omit it where the request
  metadata is constructed, not afterwards and not optionally.
- Construct request metadata only through the redacting constructor; never let a caller assemble
  metadata carrying a live key.
- A test must assert that a sentinel key value appears in neither the stored bytes, nor
  `batch.json`, nor the manifest JSONL.
- As with KIS: never print, log, persist in Git, or place in diagnostics a key, token, response
  body, or free-form provider message.  Errors are typed, never string-dumped provider output.

### Rate, pagination, and validation rules

- `list.json` / `list.xml` pagination is `page_no`-driven from 1, with `page_count` documented as
  1–100 (default 10).  It is terminal when `page_no >= total_page`, or immediately when
  `total_page` is 0.
- The walk is bounded at ten pages, matching the KSD bound above.  Exceeding it fails closed.
- `total_count` and `total_page` must be identical on every page of one query.  A mid-walk change
  means the result set shifted and completeness cannot be proven: fail closed.
- Identical response bytes for two different requested pages fails closed.
- `corpCode.xml` and `company.json` are single-page.  Send no continuation field and reject any
  pagination-like marker.  `corpCode.xml` must begin with the ZIP magic `PK\x03\x04`; an error body
  in its place fails closed instead of being stored as an archive.  Observed 2026-08-20: the `.xml`
  surface returns its error envelope as **XML with HTTP 200**
  (`<result><status>010</status>...`), so validation cannot rely on the status line, and `010`
  means an unregistered key.  Only the status code may cross into an error; the `<message>` prose
  never does.  The archive is stored
  byte-for-byte and is not unzipped or parsed in the Raw stage.
- Status `000` is success.  `013` is documented no-data and must be a typed empty outcome, distinct
  from an error.  Any other status, a missing `status`, malformed JSON, or an undocumented shape
  fails closed.
- Without `corp_code`, the documented list search window is limited to three months.
- `rcept_no` is opaque.  Validate it only as exactly 14 ASCII digits.  Never parse, slice, or infer
  a date from it: the official documentation gives only a viewer-link example and never states that
  its leading digits encode the receipt date, so deriving a date would fabricate point-in-time
  evidence.
- OpenDART terms art. 10(4) state that usage-count limits exist and are posted on the homepage.  The
  actual number is not confirmed on any official page, and the widely cited 20,000-per-day figure
  appears only in third-party material.  Do not encode an assumed quota; honor returned throttling
  and keep retries bounded and classified.

### Point-in-time limits — do not overclaim

- `rcept_dt` is documented as `공시 접수일자(YYYYMMDD)`.  There is no time-bearing field anywhere in
  the documented response schema, so OpenDART supports day granularity only.
- No field links a correction filing to the original filing's `rcept_no`.  The `rm` field carries
  advisory codes only — `정` means a later correction exists, `철` means the report is deemed
  withdrawn.  Never present these as a structured lineage join.
- A record date, payment date, listing date, or ex-rights date is never written to `available_at`.
- **Resolved 2026-08-20: OpenDART does not cover the 11 ETFs.**  One live `corpCode.xml` request
  returned 118,714 entities, 3,984 with a non-empty `stock_code`, and none of the eleven ETF short
  codes among them; controls in the same file resolve, and the 458 `자산운용` entities all lack a
  `stock_code` because the asset manager is the filer rather than the ETF.  Do not build an ETF11
  identity or disclosure-date path on OpenDART.  `corpCode.xml` remains the identity join for any
  future individual-stock scope, where issuers are disclosure entities.

### Rights and source of truth

- The FSS states the service is free in principle.  Terms art. 16(1) place copyright in the API
  service and related programs with the FSS, and art. 23(1) disclaim accuracy and completeness of
  disclosure content, which is the filer's responsibility.
- No clause permitting or restricting indefinite retention or redistribution of API responses was
  located.  That is a gap, not permission.  Keep the configured entitlement reference and hash, and
  do not expose Raw or Curated data beyond the owner's confirmed rights.
- Primary references are the current OpenDART developer guide pages under
  `opendart.fss.or.kr/guide/`, plus `docs/runbooks/stage6-source-contracts.md` for the recorded
  quotes and gaps.  When sources conflict, choose the narrowest fail-closed behavior and record the
  exact discrepancy in tests or the runbook.

## Architecture diagrams must track structural changes (mandatory)

`docs/diagrams/component_architecture.puml` (static code dependencies) and
`docs/diagrams/runtime_deployment.puml` (compose runtime/deployment) are the
top-level overviews, complemented by three focused domain diagrams indexed in
`docs/diagrams/README.md`: `r2_daily_and_backup.puml` (R2 Daily, rollout prep,
nightly backup, service status, WS prep), `r4_simulation.puml` (R4-05/R4-06
simulation), and `r5_paper_frozen.puml` (frozen R5 Paper per ADR-0012). All
five `.puml` sources are evidence-bound: every drawn edge carries a
`' evidence: <file:line>` comment pointing at the concrete code that makes the
edge exist, and deliberately folded edges are listed with evidence in the
component file's header.

- Whenever a change merged to `main` alters the structure, update both the
  affected `.puml` (overview and/or domain diagram) and its evidence comments in
  the same change, before or with the merge.  Structural changes include:
  workspace members or Cargo path dependencies; `nt/` package boundaries or the
  Rust-to-Python spawn contract; compose services, profiles, networks, or
  volume mounts; nginx routing; DB roles or table groups; the web-to-API
  contract surface.
- An edge without a real, current `file:line` evidence citation must not be
  drawn.  Do not leave stale citations behind after moving code; fixing the
  citation is part of the structural change.
- Re-render the affected PNGs locally and commit them together with the `.puml`
  sources (no network rendering service; diagram content stays local; see
  `docs/diagrams/README.md` for the full pinned-image command):
  `docker run --rm -e PLANTUML_LIMIT_SIZE=16384 -v "$PWD/docs/diagrams:/data" plantuml/plantuml@sha256:9b5071ab56a4192aac458ab4b0d42261c22c8109695894ae5be6013c3be6cac1 -charset UTF-8 -tpng -nometadata -failfast2 /data/component_architecture.puml /data/runtime_deployment.puml /data/r2_daily_and_backup.puml /data/r4_simulation.puml /data/r5_paper_frozen.puml`
- If a change does not alter the structure, leave the diagrams untouched.

## Development procedure

- For this repository's development-efficiency tooling plan, track WP-1 through WP-4 in
  [`docs/superpowers/plans/2026-10-13-development-efficiency.md`](docs/superpowers/plans/2026-10-13-development-efficiency.md).
  This plan tracks development tooling separately from the product roadmap; it does not change
  product priorities or acceptance criteria.
- Use the [bounded-work procedure](docs/runbooks/development-verification.md#bounded-work-and-recovery)
  for briefs, callbacks, evidence and reports. A package should deliver usable connected behavior;
  agree caller/callee inputs and the acceptance check before splitting an interface across workers.
  A partial source checkpoint must retain its unresolved integration dependency.
- The assigned worker owns implementation, focused verification and small in-scope repairs.
  The coordinator handles genuinely small one- or two-file integration fixes. Do not create a
  separate specification, validation worker or approval stage for a small repair. Delegate bounded
  independent work with disjoint write scopes; follow global model selection by reference.
- Re-plan only the affected branch after the same cause fails twice, the contract is contradictory,
  or the work needs scope expansion. Continue independent work while that branch is reconsidered.
- Stop on a repeating gate, not only on a repeating cause. When the same check or gate fails three
  times in a row, stop repairing it even if each failure has a different cause. Report the failures
  to the Owner, and first shorten the loop with a preflight or reduced path that reproduces the
  failure in minutes.
- **Local Rust builds are disabled by default on the 14 GiB shared host (Owner decision 2026-12-16, #194).**
  Before pushing Rust changes, run `cargo fmt --all -- --check` locally and let GitHub Actions CI run
  Rust compilation, Clippy, workspace tests, Docker, and DB integration. Do not invoke local
  `cargo build`, `cargo check`, `cargo test`, or `cargo clippy` by default. When an explicit
  single-target local build is required (such as `aq_panel`/`aq_replay` or an Owner-authorized check),
  set `ALLOW_LOCAL_CARGO=1` with a single target (`--test <name>`, `--bin <name>`, or `--example <name>`),
  `CARGO_BUILD_JOBS=2`, and `CARGO_TARGET_DIR=/data/.cargo-target` (never under `/` or `/tmp`), and
  never pass `--tests`, `--all-targets`, or `--workspace`. Both `.agents/hooks.json` and the host
  `cargo` guard enforce this boundary.
- Give agents goals they can finish, such as a merged PR or a named check turning green.
  Acceptance that depends on the calendar or on the Owner (trading-day observation, Owner screen
  acceptance, sudo or private-material steps) is tracked as Owner checklist items in the roadmap,
  not as an agent stop condition.
- Use the staged workflow and path-to-check mapping in
  [`docs/runbooks/development-verification.md`](docs/runbooks/development-verification.md). The
  `scripts/qa/dev-check.py` CLI provides plan, preflight, staged checks and static file evidence.
  Reuse common tools before writing a task-specific validator. Fast checks do only promised checks.
- Integration runs use the existing hosted jobs and their established harnesses. Neither the QA
  quick CLI nor `scripts/verify-all.{sh,ps1}` is the complete CI contract. Preserve every required
  hosted check and the `required` aggregation. Run Biome through the Web package workspace so its
  cwd is `apps/web` (for example, `npm run lint --workspace @lagrange/web` from repository root).
- Receipt reuse is limited to eligible deterministic checks with complete matching inputs. Dynamic
  environment/runtime checks and final CI always run; cache hits never replace validation.

### Development resources and hosted caches

| Work | Default location | Concurrency |
| --- | --- | --- |
| Independent implementation/analysis | Local workspace | Two workers by default, at most three plus coordinator; separate write scopes |
| Syntax, small stdlib checks, reads | Local workspace | At most two; separate output/receipt paths |
| Rust compile/clippy/test, Web build/browser, Docker/DB integration | Existing hosted jobs | Existing VM parallelism; sequential heavy commands within each job |
| Owner-authorized single-target local Rust (`ALLOW_LOCAL_CARGO=1`) | Development host (`/data/.cargo-target`) | One shared Linux user/worktree advisory slot; `CARGO_BUILD_JOBS=2`; never `--tests`/`--all-targets`/`--workspace` |
| Production images | Existing production procedure | One service per Compose graph; Cargo 2, Compose 1 and existing batch health gates |

- All Rust compile/test/clippy, Web build/browser, and smoke runs default to the hosted integration
  plan. Explicit local Rust execution requires `ALLOW_LOCAL_CARGO=1`, a real `--package` plus a single
  target (`--test`/`--bin`/`--example`), `CARGO_TARGET_DIR` under `/data/`, `CARGO_BUILD_JOBS=2`,
  and host disk/RAM headroom (`/` >= 20 GiB free and < 85% used, `/tmp` < 50% used, `MemAvailable`
  >= 3 GiB); Web focused runs OpenAPI and Vitest after fast.
- The local slot uses an owner-private mode-0700 `XDG_RUNTIME_DIR`, or one explicit shared private
  directory outside worktrees. Acquire before spawning; hold through owned child exit/reap. Do not
  unlink another lock or kill its owner. Interrupts wait for the owned child; existing harnesses own
  descendants and cleanup. This slot coordinates dispatcher commands, not all host processes.
- Hosted caches are limited to named public Cargo download directories, per-job `RUNNER_TEMP`
  Cargo output, npm `_cacache`, uv downloads, and two per-service Docker layer stores. Keep credentials,
  repository `target`, installed environments, provider data, DBs, receipts, and logs out of caches.
- Use separate SHA-pinned restore/save actions. Pull requests restore only. Save only after success
  on trusted same-repository push/dispatch and a successful miss/prefix restore; an exact hit needs
  no save. Every install/check still runs. A successful save action outcome means attempted/unverified
  until upload logs, inventory, and a warm matched key prove persistence.
- Smoke uses an explicit private docker-container builder, separate import/new export directories,
  `mode=max`, and successful export promotion. Keep research-worker then candidate-runner serial;
  retain the no-cache context audit and six fresh Raw probe volumes with offline compilation every run.
- Evidence comparisons require the same candidate SHA, validated ASCII `cache_epoch`, compatible key
  and stable path set. Bound initial hosted proof to two CI and two smoke runs, reuse qualifying exact
  runs, and report unknown limits/resource metrics as unavailable. No performance acceptance follows
  from source checks alone. See [the runbook](docs/runbooks/development-verification.md).

# R2 retained EOD publication

This is the source procedure for the optional exact-day SQL publication added
to the R2 daily source path. It remains default-off. Source code and isolated
checks do not approve a production release, timer activation, stock recollection,
or a claim of repaired history.

## Runtime boundary

The installed timer option is
`--raw-source --action-supply --publish-retained-eod`. One invocation keeps the
existing daily lock for this full sequence:

1. Select only today's date from the protected XKRX calendar. A closed date or
   any activation before 16:30 KST exits before a worker or provider call.
2. Verify today's committed Raw EOD source. If it is absent, run the existing
   exact-today capture path and verify the committed source again.
3. Emit `KIS_DAILY_RAW_RECEIPT` with that verified source batch ID, then run the
   existing action supplier. Any Raw or action failure stops before SQL.
4. Run the immutable research-worker image with
   `--publish-retained-eod --date <today>` on the explicit
   `retained-eod-publisher` profile. The worker command reads retained Raw and
   sends only the exact requested date to PostgreSQL. It has no provider client,
   KIS credential, Curated mount, or external egress.

The wrapper passes the publisher's exit status through. Its JSON publication
record stays visible after the Raw receipt. The timer completion marker is
written only after that command succeeds and the existing systemd timer
identity is present. A manual replay can print the SQL result, but cannot create
an unattended-success marker. Plan and check do not run the publisher. The
retained worker validates the exact date, current close boundary, release
configuration, source identity, and full action set; unsupported action
evidence fails closed.

The worker normalizes one source batch before sending one publication bundle to
the sink. An original calendar writes to `kis-normalized/kr`. A copied calendar
writes to `kis-calendar-normalized/kr`. Each scope has a separate manifest tree.
The worker can append a verified historical normalized orphan in the selected
scope. That Raw reconciliation can inspect an earlier retained batch, but the
sink receives only the normalized manifest for the requested date. The worker
does not run global KIS normalization recovery or publish an earlier date.

The base Raw bind is read-only. Four nested binds grant write access only to the
two normalized provider roots and their manifest roots. `research-raw-init`
creates these exact directories during normal release startup before the timer
can use them. The binds use `create_host_path: false`, so a missing directory
fails closed instead of creating an unowned path. The publisher cannot modify
provider-wire Raw through these mounts. Curated data is not mounted.

## Owner V2 review before worker startup

Review the effective Owner V2 mode, current and target worker commits,
policy-selected Compose project, pending work, and existing KIS read authority
before a full release starts a changed `owner_only` worker. Full release
startup targets `owner-equity-v2-runner` when its existing rollout gate
passes, even with the retained EOD timer disabled. An API-only nightly resume
exits before worker startup.

A different worker commit can let the ordinary scheduler enqueue a new
increment for the same eligible session. An active increment for that
membership blocks a second job. An identical key and payload deduplicate a
terminal job. Repeat the review before a later publication advances the
shared calendar, including a standalone calendar write. If an ordinary job runs, inspect
its committed Raw before considering more reads. Confirm any GET or
admission from that job's evidence. An agreeing overlap can admit normally. Superseding admitted OHLCV still requires
separate Owner correction approval.
[Source and December 11 readback](../reviews/2026-12-10-r2-retained-eod-recovery.md#december-11-owner-v2-release-startup).

## Compose and PostgreSQL transition

`research-retained-eod-publisher` is a one-shot service on the new
`research-publication-db` internal network. It uses only the existing
`research_db_research_password` Docker secret and the `research_writer` role.
The publisher profile is absent from the default Compose service set and from
the standard release-start target list. The timer opts into it with an explicit
Compose `--profile` and `run --no-deps`.

The release apply and timer use the shared service-status policy resolver to
select the same Compose project. If the policy is absent, the resolver accepts
only a base Compose file named `lagrange-station`. It rejects a conflicting
`COMPOSE_PROJECT_NAME` before Compose runs.

The other existing internal PostgreSQL networks also contain unrelated worker
services. `backend` has egress, and the existing internal networks do not provide
the dedicated publisher-to-PostgreSQL boundary. The separate internal network
keeps the publisher's only network peer in its Compose network as PostgreSQL.
The base Compose file does not define this network, so PostgreSQL keeps its
existing service specification while the publisher is off. The explicit
release flag adds the overlay and attaches PostgreSQL to the internal network.
The first opted-in release apply can recreate the PostgreSQL container and
change its service identity. Expect a brief database interruption; the existing
`pgdata` volume remains the data store. The timer's `run --no-deps` cannot attach
an already running PostgreSQL container. Apply the overlay through the normal
release path before enabling the timer.

Keep the same overlay and policy-selected project on every later full release
apply while the retained publisher timer is enabled. To remove the overlay,
disable the timer first and coordinate PostgreSQL's network transition through
the normal backup-gated release path. Do not apply the base Compose file while
the enabled timer still expects the publisher network.

For an ordinary full same-release simulation resume, the release wrapper checks
the selected project's publisher network under the existing release lock. It
preserves the overlay only when the current immutable KIS unit has the exact
retained-publisher argv and the running PostgreSQL container is attached to that
project's verified internal network. A staged disabled unit without that
endpoint does not attach the network. An existing endpoint without the exact
unit pin fails before Compose reconciliation; resolve that state explicitly
before retrying. API-only nightly resume does not reconcile PostgreSQL and keeps
its existing path. An intentional removal is the documented rollback: disable
the timer, verify it is inactive, then use the normal backup-gated release
transition to remove the network.

A cross-release full simulation handoff is the supported OFF transition. The
release wrapper uses the protected handoff's source and target commits. If the
publisher endpoint is attached, the old source unit must have the exact retained
argv and its timer must be verified inactive and disabled before base Compose can
detach PostgreSQL. An enabled retained timer, or an attached endpoint with no
matching source unit, stops before reconciliation. To opt the new target in,
pass `--retained-eod-publication` on that full release apply.

Do not attach a network to the installed database manually or run the publisher
against an older installed Compose file. Owner approval of the exact release
SHA and this PostgreSQL transition is required. Use the normal release lock,
pre-upgrade backup and isolated verification, service-status receipt, and
release gates. Add `--retained-eod-publication` to the normal locked release
apply command in [production release and backup](production-release-and-backup.md).
That path starts PostgreSQL with the overlay before migrations, checks health, then
continues through the existing release services. Its expected service
allowlists remain unchanged:
the new profile service is not a persistent service, local release image, or
standard startup target. The pre-upgrade recovery record binds the exact
PostgreSQL container and full network set and fails if either changes during a
backup. Its writer inventory fences same-project containers, PostgreSQL-network
peers, shared-mount writers, and host-network containers. The ordinary Owner
Beta daily backup still selects the explicitly named `owner-beta-db` network,
which PostgreSQL remains attached to; the new network does not change that
selection. Owner Beta runtime checks continue to resolve the existing network.

## Release and activation gates

The retained publisher uses the exact-date CLI from PR #143, merged to develop
at `485b7a6236612226c739994331374a27ad8547e5`. The integrated branch contains
only the caller and Compose wiring for that CLI. Run the final hosted required
CI, including `paper-image-integration`, on the resulting release candidate.
This work does not change the regular timer proof from PR #144.

After those gates, the Owner may install a disabled unit for the exact release:

```bash
sudo bash "$R_NEW/scripts/ops/install-kis-daily.sh" --install-disabled \
  --release-root "$R_NEW" --code-commit "$C" \
  --production-env-file "$R_NEW/deploy/compose/.env" \
  --raw-source --action-supply --publish-retained-eod

sudo bash "$R_NEW/scripts/ops/install-kis-daily.sh" --check \
  --release-root "$R_NEW" --code-commit "$C" \
  --production-env-file "$R_NEW/deploy/compose/.env" \
  --raw-source --action-supply --publish-retained-eod
```

This only writes and verifies inactive, disabled units. Timer activation is a
separate Owner action using the existing Daily installation procedure and its
16:30 KST cutoff. Before activation, verify that the opted-in release apply
completed with the same approved Compose project, that only the selected
immutable timer can run, and that the service-status policy names the same
release and exact runner flags. Do not change the delayed Owner stock-correction
approval.

Check the service-status research mode before activation. In `daily` mode the
legacy `research-worker` stays stopped under the normal release target. In
`daemon` mode, or when the policy is absent, a full release starts that worker;
verify it is stopped before enabling this timer. Keep the existing cold overlap
guard in place.

Before activating a timer that can advance the shared calendar, repeat the
[Owner V2 review](#owner-v2-review-before-worker-startup).

## First same-day proof

The cold and repeat copied-calendar integration runs in job id `research-smoke`
from `.github/workflows/research-smoke.yml`. The workflow triggers on `main`
pushes and manual `workflow_dispatch`; it is not part of develop PR checks. The
job runs `scripts/qa/research-worker-smoke.sh`, which invokes
`scripts/qa/retained-eod-publication-smoke.py` after the candidate-runner image
build and before manual Raw ingestion. Run this workflow once on the final
integration SHA and confirm that `github.sha` matches that SHA. Do not count
the static Compose validator or normal PR CI as this runtime proof.


Follow the release, V2 queue review, and timer activation order above. After
the separately approved activation, use the first eligible trading date after
16:30 KST.
Preserve the unchanged PR #144 timer proof. For that same systemd invocation,
confirm in the protected service journal, in order:

1. `KIS_DAILY_TIMER_TRIGGER` names the approved full release revision and the
   same start-job clock pair validated for the current systemd invocation.
2. `KIS_DAILY_RAW_RECEIPT` names today's date and the verified provider-wire
   EOD source batch.
3. `KIS_DAILY_ACTION_SUPPLY_COMPLETED` names today's successful action phase.
4. `KIS_DAILY_CAPTURE_COMPLETED` follows the Raw and action phases. It uses the
   same current-start proof as `KIS_DAILY_TIMER_TRIGGER`.
5. `research-worker` returns a publication JSON record with today's date, the
   normalized Raw batch ID, `publication=true`, `db=true`, and
   `outcome=published` or `already_published`.
6. `KIS_DAILY_RETAINED_PUBLICATION_COMPLETED` appears only after that worker
   returns success. It carries the same invocation ID and clock pair.

Independently verify the normalized Raw manifest links that publication batch
to the Raw receipt's source batch. Then use the Owner's existing read-only DB
observation route in a read-only transaction to query the exact target date and
normalized batch lineage:

```sql
SELECT kind, source_batch_id, source_file_name, content_sha256, fetch_mode
FROM public.data_batches
WHERE provider = 'KRX'
  AND market = 'KR'
  AND batch_date = DATE '<YYYY-MM-DD>'
  AND source_batch_id = '<normalized-batch-uuid>'::uuid
ORDER BY kind, source_file_name;
```

Require only the canonical file set for that one normalized batch, with
`fetch_mode='credentialed'`; compare names and hashes to the immutable
normalized Raw manifest. Preserve the upstream Raw receipt, normalized batch
identity, worker result, independent DB readback, timer identity, and release
SHA together. A successful source check, a manual replay, a single SQL row, or
an earlier-session Raw record is not a repeated unattended daily success.

If the SQL phase fails, the Raw receipt and completed Raw/action phase remain
visible, but the SQL completion marker is absent and the service exits with the
publisher's failure status. Leave the immutable Raw source intact, keep the
timer disabled or follow the existing disable/rollback procedure, and record
the failure. A manual retry remains manual evidence. Do not infer a missing
date, catch up an earlier session, or mark continuity from retained Raw alone.

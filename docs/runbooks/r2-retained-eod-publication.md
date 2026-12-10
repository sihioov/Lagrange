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
the sink. Normalization calls `read_reconciled_manifest` for the
`kis-normalized/kr` store. It can append any already verified historical
normalized orphan it finds there. That Raw bookkeeping is not SQL publication:
the sink receives only the normalized manifest for the requested date, and the
worker does not run global KIS normalization recovery. The immutable provider-
wire tree is mounted read-only. The only writable Raw mounts are
`provider=kis-normalized` and its manifest tree; Compose refuses to create these
host paths automatically. They must already be real, correctly owned Raw
directories. This mount boundary prevents the publisher from changing provider
wire batches while still allowing deterministic normalization and orphan
reconciliation. Curated data is not mounted.

## Compose and PostgreSQL transition

`research-retained-eod-publisher` is a one-shot service on the new
`research-publication-db` internal network. It uses only the existing
`research_db_research_password` Docker secret and the `research_writer` role.
The publisher profile is absent from the default Compose service set and from
the standard release-start target list. The timer opts into it with an explicit
Compose `--profile` and `run --no-deps`.

The other existing internal PostgreSQL networks also contain unrelated worker
services. `backend` has egress, and the existing internal networks do not provide
the dedicated publisher-to-PostgreSQL boundary. The separate internal network
keeps the publisher's only network peer in its Compose network as PostgreSQL.
PostgreSQL joins this network unconditionally in the Compose file. Therefore
the default PostgreSQL service specification changes while the publisher
profile remains off. On the first normal immutable release apply containing
this change, Compose can recreate the PostgreSQL container to attach the new
network. Expect a PostgreSQL service/container identity change and a brief
database interruption; the existing `pgdata` volume remains the data store.

Do not attach a network to the installed database manually or run the publisher
against an older installed Compose file. Owner approval of the exact release
SHA and this PostgreSQL transition is required. Use the normal release lock,
pre-upgrade backup and isolated verification, service-status receipt, release
gates, and `compose-release.sh --scope release --apply` sequence in
[production release and backup](production-release-and-backup.md). That path
starts PostgreSQL before migrations, checks health, then continues through the
existing release services. Its expected service allowlists remain unchanged:
the new profile service is not a persistent service, local release image, or
standard startup target. The pre-upgrade recovery record binds the exact
PostgreSQL container and full network set and fails if either changes during a
backup. Its writer inventory fences same-project containers, PostgreSQL-network
peers, shared-mount writers, and host-network containers. The ordinary Owner
Beta daily backup still selects the explicitly named `owner-beta-db` network,
which PostgreSQL remains attached to; the new network does not change that
selection. Owner Beta runtime checks continue to resolve the existing network.

## Release and activation gates

The retained publisher depends on PR #143's exact-date CLI. Its independent
review repairs for calendar metadata, overlapping complete action disagreements,
and older copied-calendar handling must land first. This branch must then be
stacked on that repaired dependency without copying its Rust diff. Run the final
hosted required CI, including `paper-image-integration`, on the resulting
release candidate. This work does not change the regular timer proof from PR
#144.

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

This only writes/verifies inactive, disabled units. Timer activation is a
separate Owner action using the existing Daily installation procedure and its
16:30 KST cutoff. Before activation, verify that only the selected immutable
timer can run and that the service-status policy names the same release and
exact runner flags. Do not change the delayed Owner stock-correction approval.

Before that activation, inspect the effective production V2 scheduler config
and its pending queue. A calendar advance can cause the existing V2 scheduler
to enqueue previously approved stock GETs. This publication change does not
alter that scheduler or grant a new stock-source approval. Gate the production
opt-in on confirming that any resulting GETs remain inside the already approved
stock correction scope; otherwise leave the new timer disabled. The feature is
source integration only until this Owner gate is complete.

## First same-day proof

After CI, release approval, installation, the V2 queue review, and a separately
approved timer activation, use the first eligible trading date after 16:30 KST.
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
SELECT kind, source_batch_id, source_file_name, fetch_mode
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

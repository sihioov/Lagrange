# Production release installation and encrypted backups

These workflows remain repository artifacts until an operator explicitly
applies them as root. Do not apply them until the repository is committed and
clean, `/opt/lagrange` capacity is confirmed, and backup sizing is approved.

The separate [KIS market-stream procedure](kis-market-stream-operations.md) covers the
opt-in initializer artifact, persistent domain, reviewed grant and WS/off refresh. Installing
a release does not authorize or perform those operations.

## Install an exact release

`build-production-images.sh` and `deploy-production-release.sh` refuse every
tracked change and every untracked path except the exact operator-supplied
`docs/kis_openapi_entiredocs_20260818_030007.xlsx`. `--commit` must equal
`git rev-parse HEAD`. Deployment uses `git archive`, so it never copies the
mutable worktree, `.git`, host Raw/Curated, caches, secrets, or the untracked
KIS XLSX.

This is a single-host, single-platform owner-beta release. Its V2 manifest
records Docker's exact local immutable `.Id` as `image_id` (`sha256:` plus 64
lowercase hex), not a `RepoDigest`, registry digest, or multi-architecture
claim. The manifest scope is exactly these twelve locally built serving services:

- `db-role-bootstrap`, `db-migrate`, `api-server`, `web`, `research-worker`
- `recommendation-runner`, `candidate-runner`, `owner-beta-runner`,
  `owner-equity-v2-runner`, `nt-backtest-worker-1`,
  `nt-backtest-worker-2`, `paper-scheduler`

Postgres and reverse-proxy are independently content-pinned upstream images and
are outside this local-image manifest. `research-range-raw` is an
operator-confirmed historical-capture profile, not an owner-beta serving
release service; use its dedicated Stage5 runbook. `live-node-owner` and the
`live` profile remain forbidden and excluded.

The protected Compose `.env` and the V2 manifest are separate root-owned
mode-0600 regular files. The manifest must also live below a root-owned,
non-group/other-writable, non-symlink path. The deployer validates that external
file, copies it once into release staging, and validates the installed copy
again before atomically changing `current`.

The protected env also carries the temporary beta policy. The safe/default
values are `OWNER_BETA_ACCESS_MODE=disabled` and
`OWNER_BETA_PAPER_MODE=disabled`. An owner-only release derives its artifact
identity exclusively from the canonical registry embedded in the verified image;
the host env supplies no candidate hash. Do not set Paper to `enabled`: no
trusted three-unattended-session evidence checker exists,
so production validation rejects it with `owner_beta_paper_evidence_unavailable`.

The image builder invokes Compose once per service in the canonical order; it
never submits the twelve services as one parallel Bake graph. Every production
Rust builder also fixes `CARGO_BUILD_JOBS=2`. These limits are required on the
14 GiB production host so concurrent release compilation cannot starve the
running control plane or serving containers.

### G2 common-artifact preparation, checkpoints, and resume

The selected C layout is `common`: it prepares one verified Rust artifact
bundle per D7 recipe and gives the relevant final-image build that immutable
bundle as a named context. It is not a parallel Rust-build authorization. The
checked-in `build-production-images.sh` sources
`scripts/ops/lib/release-build-layout.sh`; its run state is bound to the exact
clean source commit, helper, layout recipe/schema, validated cache namespace,
and gate inputs before the first producer action. The common compile-cache
key excludes the source commit so compatible outputs can survive source
changes; the run state and final images still require their exact commit.

The official root-only entrypoint owns root state. A separately authorized
user-level prebuild or benchmark may use the same narrow helper API with its
own `0700` state root and current effective UID, but that never bypasses the
official root check, does not publish an official release manifest, and is not
release acceptance. Do not hand-write a Compose override or invoke an arbitrary
Docker build to substitute for the helper transport.

For the checked-in helper API, the fixed setup is:

```bash
export LAGRANGE_CODE_COMMIT="$(git rev-parse HEAD)"
export RELEASE_BUILD_SYSTEMD_UNIT='<approved-background-build.service>'
export RELEASE_BUILD_SYSTEMD_MANAGER=system
export RELEASE_BUILD_HEALTH_UNITS='<approved-unit-1.service>,<approved-unit-2.service>'
export RELEASE_BUILD_HEALTH_CONTAINERS='lagrange-station-postgres-1,lagrange-station-reverse-proxy-1,lagrange-station-api-server-1,lagrange-station-web-1,lagrange-station-research-worker-1,lagrange-station-recommendation-runner-1,lagrange-station-candidate-runner-1,lagrange-station-owner-beta-runner-1,lagrange-station-owner-equity-v2-runner-1,lagrange-station-nt-backtest-worker-1-1,lagrange-station-nt-backtest-worker-2-1'
# Set RELEASE_BUILD_RESEARCH_EXCEPTION only to the exact separately approved,
# currently valid exception file owned by the build's effective UID.
# Set RELEASE_BUILD_DRAINED_READERS_ATTESTATION only when the exact,
# separately authorized image-build-only record below exists at this path.
# This task did not create or authorize such a production record.
# export RELEASE_BUILD_DRAINED_READERS_ATTESTATION='/absolute/canonical/path/record.json'
```

The health list is the complete monitored project inventory, not only the
currently serving set. It must contain exactly these eleven names, including
the mandatory research-worker membership: `postgres-1`, `reverse-proxy-1`,
`api-server-1`, `web-1`, `research-worker-1`, `recommendation-runner-1`,
`candidate-runner-1`, `owner-beta-runner-1`, `owner-equity-v2-runner-1`,
`nt-backtest-worker-1-1`, and `nt-backtest-worker-2-1`, each with the
`lagrange-station-` prefix shown in the export above. In the drained route,
the nine containers other than research-worker and owner-equity-v2-runner must
still satisfy the ordinary running, nonrestarting, non-OOM, healthy, exit-zero
predicate. The two named readers are intentionally stopped and are not
classified as healthy; they require the exact attestation contract below.
Without that contract, stopped readers fail the ordinary predicate. On the
current host the control units are `docker.service` and `containerd.service`;
the Paseo process is monitored separately, without inventing a system unit.

The optional `RELEASE_BUILD_DRAINED_READERS_ATTESTATION` is a short-lived,
operator-approved observation for one image-build attempt. The canonical
absolute path is a nonsymlink regular file owned by the build's effective UID
(root for the official route), mode `0600`, and is read with the same bounded
race checks as other private gate files. Its canonical compact JSON has exactly
these top-level keys and values: `format`
`lagrange-build-drained-readers-attestation-v1`, `scope` `image-build-only`,
`project` `lagrange-station`, the exact target `target_commit`,
`observed_at_utc`, `expires_at_utc`, and `containers`. Observation must be no
later than the read, expiry must still be future, and the lifetime from
observation to expiry is at most twelve hours; expiry is never implicitly
renewed. `containers` contains exactly two records in canonical order:
`lagrange-station-owner-equity-v2-runner-1` followed by
`lagrange-station-research-worker-1`. Each record has only the pinned
`container_id`, `container_name`, `image_id`, `health_status`, `exit_code`,
`restart_count`, `status`, `running`, `restarting`, `paused`, `dead`,
`oom_killed`, `started_at_utc`, and `finished_at_utc` fields. The inspected
Compose project and every pinned identity, image, health value, exit code,
restart count, status, and lifecycle timestamp must match exactly. Both
readers must be `status=exited`, all five boolean state fields false, with
research exit `2` and Owner V2 exit `0`; lifecycle timestamps must be ordered
and finish no later than the observation. No credential, entitlement, provider,
or log content belongs in the record.

The path, SHA-256, and complete content binding are recorded in `run.json`
before the first producer action and in persistent gate state. Adding,
removing, replacing, renewing, expiring, or changing the record after
initialization fails the gate. The drained record and the legacy running
research exception are mutually exclusive; the legacy exception remains a
running `PRICE_CURATION_FAILED` contract and must never be reused for a
planned stopped-reader drain. A drained pass is recorded as
`image-build-only-drained-readers`, never `healthy` or
`image-build-only-known-incident`. This observation does not authorize
starting, stopping, recreating, removing, or changing either reader, and it
does not authorize deployment or rollout.

The helper obtains the whole-run lock before preparation. It records the first
gate time and reuses that immutable origin on resume.
`release_build_layout_init <source-root> <commit> <state-root> <cache-namespace>`
is called once in its own shell before any `release_build_layout_prepare`;
reinitializing that shell is an error. `prepare` prints only a verified bundle
path for a Rust service or the literal `NONE` for the explicit DB/Web records.
It is the checked-in build helper and benchmark, rather than an operator's
hand-built context, that call `verify_bundle`, write the one-service override,
and bind final image bytes.

Run every long action in the approved background systemd service with
`Nice=10` and `IOSchedulingClass=idle`; `CPUWeight=20` and `IOWeight=20`
also lower the unit's scheduling weights. The service continues after a
terminal or Paseo disconnect. Keep `CARGO_BUILD_JOBS=2` and
`COMPOSE_PARALLEL_LIMIT=1`; never begin a service while an earlier build or
compiler is alive.

The producer checks are separate from consumer progress. The native identity
gate runs first; Rust producers run one requested bin at a time, with the
collector producer checkpoints fixed as `3 + 3 + 2 + 2`. A pending or malformed
guard/receipt recreates only that compatibility target; no successful reuse
may run `cargo clean` for every artifact call, edit a fingerprint, or prune a
global cache. A producer failure leaves no usable success receipt or bundle;
resume revalidates the current source/receipt/bundle before reusing it.

Use these four progress batches, issuing exactly one Compose build call for
each service in the listed order:

1. `db-role-bootstrap`, `db-migrate`, `api-server`
2. `web`, `research-worker`, `recommendation-runner`
3. `candidate-runner`, `owner-beta-runner`, `owner-equity-v2-runner`
4. `nt-backtest-worker-1`, `nt-backtest-worker-2`, `paper-scheduler`

The consumer checkpoints are likewise `3 + 3 + 3 + 3`. Between every producer
or consumer checkpoint, require the preceding one-service build to have
returned successfully, then verify available memory, swap state, the complete
bounded kernel-journal capture for OOM/killed-compiler events, no live
compiler, the approved production health inputs, and that the already-running
background build unit still has its required service/cgroup/priority state. A
failed build, OOM event, compiler/control-plane termination, invalid
receipt/bundle, or unhealthy production service stops progression. Do not
submit the next batch or retry an all-image parallel command; after correction,
resume only the same one-service route so the helper can revalidate and reuse
safe cache/bundle state.

When the already deployed R2 daily service is OFF, its `owner-beta-runner` may
have completed normally with exit0 and `restart=no`. It must remain in the
eleven-container health inventory. The original two-reader attestation v1
continues to require a running, healthy beta container. The explicit
`lagrange-build-drained-readers-attestation-v2` adds only the exact stopped
`lagrange-station-owner-beta-runner-1` to the original two drained readers.
Both Owner runners require exit0; the historical research worker remains exit2.

Before publishing this root-owned mode0600 v2 attestation, observe the installed
source release's daily control OFF and zero running daily jobs, retain that
nonsecret observation in a protected receipt, and bind its SHA256. Its
`disabled_daily` object contains `enabled:false`, `running_jobs:0`,
`activation_epoch`, `owner_user_id`, `policy_sha256`, `source_release`, and
`control_observation_sha256` (hashes have no prefix). This is the operator's
bounded observation, not a DB query performed by the build helper. Preserve
the original maximum twelve-hour expiry and freeze the attestation before
initializing the build. Every checkpoint still inspects all eleven containers
and requires the exact stopped IDs, images, exit codes, health statuses,
restart counts and start/finish timestamps. Any changed generation, unhealthy
ordinary service, missing reader or changed observation binding fails.
Do not start a disabled beta service merely to satisfy a build check. This
image-only allowance neither enables daily recommendations nor accepts runtime
deployment; the running Owner V2 reader still needs the original normal drain
and independently owed restoration.

The seven Dockerfile source fallbacks remain for existing callers that build
without a named context. They retain B's source-compilation, OCI-revision, and
compile-ENV provenance contracts. The stronger content-addressed transport and
old-mtime guarantees are specific to the official/helper/benchmark route; do
not infer them from a legacy source-fallback build. Do not treat a
source-fallback test as C artifact-route or performance acceptance.

Historical A/B/C measurement used a retired one-off V2 benchmark script
(historical results preserved in `docs/verification/production-build-cache.md`)
that recorded actual product kind independently of baseline/candidate position.
Every canonical twelve-service release included preparation or producers, all
consumers, image-save and strict byte checks, and final private V2
publication/revalidation in `release-totals.tsv`; `release-comparison.tsv`
compared only complete warm releases. Source A/B retained actual Cargo/native
evidence without invented producer receipts, while C additionally bound its
producer receipts. Those benchmark manifests under `source-manifests/` and
`common-manifests/` are private evidence, never official release manifests.

The official root-only `build-production-images.sh --apply` invocation itself
performs preparation, the producer checkpoints, and the four consumer batches
before it may finish the release. Run it with the exact commit and a new V2
manifest output path. It holds its lock through preparation, all twelve
sequential builds, strict saved-image byte/OCI checks, exact image-ID/revision
checks, and V2 serialization plus revalidation before an atomic no-clobber
publish. This final validation is not a production rollout; later installation
and Compose activation remain separately authorized actions. The command below
starts the approved unit and runs the builder inside its required cgroup.
`--wait` returns the build's exit status; the service runs independently of
that waiting terminal. `--collect` releases the transient unit after exit, so
a failed attempt can reuse the same unit name and unchanged gate inputs.
Retain its journal and helper attempt logs before retrying, and require a
successful build exit and completed V2 verification before installation.
Prepare the credential-free file below outside the clean source checkout. It
contains only the approved inactive interpolation sentinel and must never be
copied from, or replaced by, the operational `deploy/compose/.env`.

```bash
export LAGRANGE_CODE_COMMIT="$(git rev-parse HEAD)"
release_source_root=$(git rev-parse --show-toplevel)
# Output must be empty or exactly the one allowlisted workbook above.
git status --porcelain=v1 --untracked-files=all

image_build_env_dir=$(mktemp -d "${TMPDIR:-/tmp}/lagrange-image-only-env.XXXXXXXXXX")
chmod 0700 "$image_build_env_dir"
image_build_env=$image_build_env_dir/compose.env
(umask 077; printf '%s\n' 'RESEARCH_ENTITLEMENT_SHA256=0000000000000000000000000000000000000000000000000000000000000000' >"$image_build_env")
chmod 0600 "$image_build_env"
image_build_env_sha256=$(sha256sum "$image_build_env" | awk '{print $1}')
[ "$image_build_env_sha256" = df9d4d1ceb45d0ddb79b98b1fc12c5a2925424c46b79b5d9959f0a1640b27bf6 ]
printf 'image_build_env=%s sha256=%s\n' "$image_build_env" "$image_build_env_sha256"

sudo install -d -o root -g root -m 0755 /etc/lagrange/release-manifests

sudo systemd-run --unit="$RELEASE_BUILD_SYSTEMD_UNIT" \
  --service-type=exec --wait --collect \
  --working-directory="$release_source_root" \
  --property=Nice=10 --property=IOSchedulingClass=idle \
  --property=CPUWeight=20 --property=IOWeight=20 \
  /usr/bin/env CARGO_BUILD_JOBS=2 COMPOSE_PARALLEL_LIMIT=1 \
  LAGRANGE_CODE_COMMIT="$LAGRANGE_CODE_COMMIT" \
  RELEASE_BUILD_SYSTEMD_UNIT="$RELEASE_BUILD_SYSTEMD_UNIT" \
  RELEASE_BUILD_SYSTEMD_MANAGER="$RELEASE_BUILD_SYSTEMD_MANAGER" \
  RELEASE_BUILD_HEALTH_UNITS="$RELEASE_BUILD_HEALTH_UNITS" \
  RELEASE_BUILD_HEALTH_CONTAINERS="$RELEASE_BUILD_HEALTH_CONTAINERS" \
  RELEASE_BUILD_RESEARCH_EXCEPTION="${RELEASE_BUILD_RESEARCH_EXCEPTION:-}" \
  RELEASE_BUILD_DRAINED_READERS_ATTESTATION="${RELEASE_BUILD_DRAINED_READERS_ATTESTATION:-}" \
  /bin/bash "$release_source_root/scripts/ops/build-production-images.sh" --apply \
  --env-file "$image_build_env" \
  --manifest-file "/etc/lagrange/release-manifests/$LAGRANGE_CODE_COMMIT.manifest"
```

The printed path/hash is part of the build attempt evidence. Keep that exact
mode-0600 input at the recorded external path for same-unit retries; it is not
the protected operational Compose environment and contains no credential or
active provider value. The gate samples the two readers' lifecycle state at
each checkpoint, but sampled checks cannot prove that an unrelated one-off
container or external timer did not run between samples. Keep the existing
operator prelaunch and postcheck requirement for zero KIS timers/one-offs and
make no concurrent Docker or runtime mutation during an authorized build.

Using the drained route requires a new source commit after the failed `c8a32ee`
attempt, a fresh commit-specific state root and manifest, and a separately
approved transient unit with the exact environment above. Do not resume the
failed state under changed helper bytes, create an attestation, or retry a
build from this runbook entry; source implementation, attestation creation,
build authorization, installation, and activation remain separate decisions.

After that build succeeds, the separately authorized installation is below.
If the operational `deploy/compose/.env` carries
`RESEARCH_R2_ACTION_SUPPLY_CONFIG_HEX`, its `release_commit` must equal the new
`LAGRANGE_CODE_COMMIT`; create the pending env from the installed release env with
`scripts/ops/release-env-rebind.py`, as described in
[kis-action-range-raw.md](kis-action-range-raw.md#post-release-etf11-per-symbol-recollection-owner-approval-2026-11-17)
and in "First Paper-capable release on a pre-Paper root" below.

```bash
sudo install -o root -g root -m 0600 deploy/compose/.env \
  /etc/lagrange/compose.env.pending
scripts/ops/deploy-production-release.sh --dry-run \
  --commit "$LAGRANGE_CODE_COMMIT" \
  --env-source /etc/lagrange/compose.env.pending
sudo scripts/ops/deploy-production-release.sh --apply \
  --commit "$LAGRANGE_CODE_COMMIT" \
  --env-source /etc/lagrange/compose.env.pending \
  --release-manifest "/etc/lagrange/release-manifests/$LAGRANGE_CODE_COMMIT.manifest"
sudo scripts/ops/deploy-production-release.sh --check \
  --commit "$LAGRANGE_CODE_COMMIT"
```

Do not call this a product-performance result. Actual twelve-image correctness,
OCI/byte verification under production resources, and whole-release timing are
reserved for WP6.

Each immutable directory is `/opt/lagrange/releases/<commit>`. `current` is an
atomically replaced relative symlink. Compatibility links such as
`/opt/lagrange/deploy -> current/deploy` provide an operator convenience view.
Protected TLS and backup configs keep their no-symlink fence and must pin
`/opt/lagrange/releases/<commit>/deploy/...`; after switching a release,
customize/check the TLS config for that exact release before renewal activation.
`/opt/lagrange/bin` stays installer-owned for stable helpers.
Applying a second commit never overwrites or deletes the first. `--check` and
`--rollback` use only the installed trusted manifest; they reject an optional
external manifest and explicitly block a legacy manifest-less release. Roll
back with:

```bash
sudo scripts/ops/deploy-production-release.sh --rollback \
  --commit <previous-exact-40-hex>
```

The installer binds the release to the protected Compose env as well. On
`--apply`, it parses the root-owned mode-0600 env with the non-evaluating dotenv
parser and requires its `LAGRANGE_CODE_COMMIT` to be one exact nonzero lowercase
40-hex value equal to `--commit`; the shell variable cannot override the file.
Missing, empty, duplicate, malformed, or mismatched input fails before staging,
and the copied staged and installed env are revalidated before publication or a
current-link switch. `--check` and `--rollback` apply the same installed-env
check before switching. Prepare the correct protected input; the installer does
not rewrite or repair it.

The release installer never runs Compose, rebuilds/restarts services, migrates
a DB, or contacts a provider. When no `.owner-beta-paper` journal or Paper reader
floor exists, `--apply`, `--rollback` and `--check` do run one fixed, read-only
Paper history inventory: a single `REPEATABLE READ READ ONLY` SQL statement
(`deploy/db/owner-beta-paper-history-inventory.sql`) executed as
`migration_owner` through the existing one-shot container of the current
release's `db-migrate` image, and, once migrations 0066-0069 are applied, the
installed native INSPECT probe of the current Paper-capable release. Neither
writes to the database, starts a Compose service, or contacts a provider. Rollout
is a separate installed-release action:

```bash
sudo /opt/lagrange/current/scripts/ops/compose-release.sh --scope release --apply
```

That command requires the installed V2 manifest, rechecks every local image ID
and OCI revision immediately before startup, creates a mode-0600 temporary
Compose override mapping the twelve services to `image: sha256:<image_id>` with
build reset, passes `--no-build` to every `up`, and omits the opt-in `--build`
from every one-shot `run` (Compose v5 has no `run --no-build`). It checks the
actual `.Image` and OCI revision of each persistent local service after startup. The
one-shot services consume the same override but are intentionally not claimed as
post-start inspected after `--rm`. A mismatch returns failure without printing
container/environment configuration and without automatically stopping or
rolling back services.

### Pre-amendment Docker image and daemon gate

The entitlement amendment guard proves the physically resolved installed files,
protected env, strict manifest, Compose project, and commit tag. It deliberately
does not call Docker and therefore does not, by itself, prove which image a later
`db-migrate` `run` will execute. Before either amendment `--check` or `--apply`, run
the following read-only gate in the same shell that will invoke the amendment.
`--check` itself invokes `db-migrate`, so the full gate must precede `--check` and
be rerun immediately before `--apply`. The gate uses bare `docker` exactly as
`db.sh` does; it must not select a separate daemon with a context-qualified Docker
invocation.

If both `DOCKER_HOST` and `DOCKER_CONTEXT` are set, stop as ambiguous. If only
`DOCKER_CONTEXT` is set, preserve and export that exact context. If neither is
set, resolve `docker context show` once and export the result so later bare
`docker` calls inherit it. If only `DOCKER_HOST` is set, preserve it unchanged.
Do not print either endpoint variable or any endpoint credentials. The same-shell
revalidation below checks the physical current release, selected endpoint,
daemon, local tag/image ID/revision, and both `db-migrate` Compose resolutions.
Do not retag, pull, or mutate images, and do not allow concurrent Docker
operations between a successful revalidation and either action.

```bash
set -euo pipefail

# `LAGRANGE_RELEASE_ROOT` is a synthetic-fixture seam for the checked-in
# self-test. Production operators leave it unset; it is not an activation path.
release_root=${LAGRANGE_RELEASE_ROOT:-/opt/lagrange}
current_link=$release_root/current
[ -L "$current_link" ]
release_dir=$(readlink -f -- "$current_link")
case "$release_dir" in
  "$release_root"/releases/*) ;;
  *) echo 'pre-amendment image gate: current link is outside releases' >&2; exit 1 ;;
esac
release_commit=${release_dir##*/}
compose_file=$release_dir/deploy/compose/compose.yml
env_file=$release_dir/deploy/compose/.env
manifest=$release_dir/.lagrange-release-manifest

source "$release_dir/scripts/ops/lib/entitlement-amend-installed-release.sh"

pre_amendment_gate_fail() {
  printf '%s\n' "pre-amendment image gate: $1" >&2
  return 1
}

# This repeats the installed-release guard at each action boundary. The guard
# rereads the protected env and strict manifest, checks the physical current
# link and entrypoint, and binds db.sh to that same release's Compose inputs.
pre_amendment_release_revalidate() {
  local current_release_dir
  [ -L "$current_link" ] || {
    pre_amendment_gate_fail 'current link is absent'
    return 1
  }
  current_release_dir=$(readlink -f -- "$current_link") || {
    pre_amendment_gate_fail 'current link cannot be resolved'
    return 1
  }
  case "$current_release_dir" in
    "$release_root"/releases/*) ;;
    *)
      pre_amendment_gate_fail 'current link is outside releases'
      return 1
      ;;
  esac
  [ "$current_release_dir" = "$release_dir" ] || {
    pre_amendment_gate_fail 'current release changed'
    return 1
  }
  entitlement_amend_verify_installed_release \
    "$release_commit" "$current_link/scripts/ops/provision-entitlement.sh" || {
    pre_amendment_gate_fail 'installed release identity changed'
    return 1
  }
  [ "${ENTITLEMENT_AMEND_VERIFIED_RELEASE_REVISION:-}" = "$release_commit" ] || {
    pre_amendment_gate_fail 'installed release revision changed'
    return 1
  }
}

pre_amendment_release_revalidate || exit 1

if [ -n "${DOCKER_HOST:-}" ] && [ -n "${DOCKER_CONTEXT:-}" ]; then
  echo 'pre-amendment image gate: DOCKER_HOST and DOCKER_CONTEXT are both set' >&2
  exit 1
fi
if [ -n "${DOCKER_HOST:-}" ]; then
  docker_selection=host
  docker_host=$DOCKER_HOST
  export DOCKER_HOST="$docker_host"
else
  docker_selection=context
  docker_context=${DOCKER_CONTEXT:-}
  if [ -z "$docker_context" ]; then
    docker_context=$(docker context show) || {
      echo 'pre-amendment image gate: Docker context cannot be resolved' >&2
      exit 1
    }
  fi
  [ -n "$docker_context" ] || {
    echo 'pre-amendment image gate: Docker context is empty' >&2
    exit 1
  }
  export DOCKER_CONTEXT="$docker_context"
fi

daemon_before=$(docker info --format '{{.ID}}') || {
  echo 'pre-amendment image gate: Docker daemon cannot be resolved' >&2
  exit 1
}
[ -n "$daemon_before" ] || {
  echo 'pre-amendment image gate: Docker daemon ID is empty' >&2
  exit 1
}

pre_amendment_docker_revalidate() {
  if [ -n "${DOCKER_HOST:-}" ] && [ -n "${DOCKER_CONTEXT:-}" ]; then
    echo 'pre-amendment image gate: Docker endpoint overrides became ambiguous' >&2
    return 1
  fi
  if [ "$docker_selection" = host ]; then
    [ "${DOCKER_HOST:-}" = "$docker_host" ] || {
      echo 'pre-amendment image gate: Docker host changed' >&2
      return 1
    }
    [ -z "${DOCKER_CONTEXT:-}" ] || {
      echo 'pre-amendment image gate: Docker context changed' >&2
      return 1
    }
  else
    [ -z "${DOCKER_HOST:-}" ] || {
      echo 'pre-amendment image gate: Docker host changed' >&2
      return 1
    }
    [ "${DOCKER_CONTEXT:-}" = "$docker_context" ] || {
      echo 'pre-amendment image gate: Docker context changed' >&2
      return 1
    }
    current_context=$(docker context show) || {
      echo 'pre-amendment image gate: Docker context cannot be resolved' >&2
      return 1
    }
    [ "$current_context" = "$docker_context" ] || {
      echo 'pre-amendment image gate: Docker context changed' >&2
      return 1
    }
  fi
  daemon_now=$(docker info --format '{{.ID}}') || {
    echo 'pre-amendment image gate: Docker daemon cannot be resolved' >&2
    return 1
  }
  [ "$daemon_now" = "$daemon_before" ] || {
    echo 'pre-amendment image gate: Docker daemon changed' >&2
    return 1
  }
}

image_override=$(mktemp /tmp/lagrange-entitlement-image-override.XXXXXX)
chmod 0600 "$image_override"
trap 'rm -f -- "$image_override"' EXIT

pre_amendment_image_daemon_gate_revalidate() {
  local base_db_ref expected_id expected_revision inspected override_db_id ref service
  pre_amendment_release_revalidate || return 1
  release_image_manifest_write_compose_override "$image_override" || return 1

  for service in "${RELEASE_IMAGE_SERVICES[@]}"; do
    ref=${RELEASE_IMAGE_MANIFEST_REFS[$service]}
    expected_id=${RELEASE_IMAGE_MANIFEST_IDS[$service]}
    expected_revision=${RELEASE_IMAGE_MANIFEST_REVISIONS[$service]}
    pre_amendment_docker_revalidate || return 1
    inspected=$(docker image inspect \
      --format '{{.Id}}|{{index .Config.Labels "org.opencontainers.image.revision"}}' \
      "$ref") || return 1
    pre_amendment_docker_revalidate || return 1
    [ "${inspected%%|*}" = "$expected_id" ] || {
      pre_amendment_gate_fail 'local image ID changed'
      return 1
    }
    [ "${inspected#*|}" = "$expected_revision" ] || {
      pre_amendment_gate_fail 'local image revision changed'
      return 1
    }
  done

  # This uses the same bare docker-compose selection and guard-exported project
  # as db.sh. The base configuration must retain the mutable manifest tag.
  pre_amendment_docker_revalidate || return 1
  base_db_ref=$(COMPOSE_PROFILES= docker compose \
    --env-file "$env_file" -f "$compose_file" config --format json |
    jq -r '.services["db-migrate"].image // empty') || return 1
  pre_amendment_docker_revalidate || return 1
  [ "$base_db_ref" = "${RELEASE_IMAGE_MANIFEST_REFS[db-migrate]}" ] || {
    pre_amendment_gate_fail 'db-migrate base tag changed'
    return 1
  }

  # The official override is a separate exact-ID assertion. It does not turn
  # the mutable-tag check above into immutable image-pin enforcement.
  pre_amendment_docker_revalidate || return 1
  override_db_id=$(COMPOSE_PROFILES= docker compose \
    --env-file "$env_file" -f "$compose_file" -f "$image_override" \
    config --format json | jq -r '.services["db-migrate"].image // empty') || return 1
  pre_amendment_docker_revalidate || return 1
  [ "$override_db_id" = "${RELEASE_IMAGE_MANIFEST_IDS[db-migrate]}" ] || {
    pre_amendment_gate_fail 'db-migrate exact-ID override changed'
    return 1
  }
}

pre_amendment_image_daemon_gate_revalidate || exit 1
printf '%s\n' 'PRE_AMENDMENT_IMAGE_DAEMON_GATE: PASS (release identity, db-migrate tag/ID/revision, release override, and daemon unchanged)'
```

This gate performs no Compose `run`, `up`, migration, amendment, or provider
call. If the daemon/context, base tag, exact local image ID/revision, or override
resolution changes, stop and re-run the installed-release preflight. A verified
mutable tag immediately before an action is not an immutable image pin, and these
checks cannot make a Docker/image change atomic. The official immutable-release
workflow and the operational no-mutation boundary remain required.

Keep the same shell and Docker-selection variables alive for the actions. The
following is a runnable wrapper only after its named shell variables have been
populated from the approved protected inputs; it deliberately hardcodes no owner
ID, target ID, document path, or approval revision. The amendment command itself
validates the exact pins and input-file modes.

```bash
: "${AMEND_CURRENT_METADATA_FILE:?set the approved current metadata path}"
: "${AMEND_CURRENT_DOCUMENT_FILE:?set the approved current document path}"
: "${AMEND_ORIGINAL_METADATA_FILE:?set the approved original metadata path}"
: "${AMEND_ORIGINAL_DOCUMENT_FILE:?set the approved original document path}"
: "${AMEND_TARGET_ID:?set the approved entitlement UUID}"
: "${AMEND_EXPECTED_OLD_MANAGER:?set the approved previous manager UUID}"
: "${AMEND_CURRENT_OWNER:?set the approved current owner UUID}"
: "${AMENDMENT_APPROVED_REVISION:?set the approved amendment revision}"

amend_args=(
  --current-metadata-file "$AMEND_CURRENT_METADATA_FILE"
  --current-document-file "$AMEND_CURRENT_DOCUMENT_FILE"
  --original-metadata-file "$AMEND_ORIGINAL_METADATA_FILE"
  --original-document-file "$AMEND_ORIGINAL_DOCUMENT_FILE"
  --target-id "$AMEND_TARGET_ID"
  --expected-old-manager "$AMEND_EXPECTED_OLD_MANAGER"
  --current-owner "$AMEND_CURRENT_OWNER"
  --amendment-revision "$AMENDMENT_APPROVED_REVISION"
  --executing-release-revision "$release_commit"
  --env-file "$env_file"
)

pre_amendment_image_daemon_gate_revalidate || exit 1
"$current_link/scripts/ops/provision-entitlement.sh" amend --check "${amend_args[@]}"
pre_amendment_image_daemon_gate_revalidate || exit 1
"$current_link/scripts/ops/provision-entitlement.sh" amend --apply "${amend_args[@]}" \
  --confirm I_UNDERSTAND_AMEND_ACTIVE_ENTITLEMENT
```

The checked-in `scripts/qa/pre-amendment-image-gate-self-test.sh` exercises the
exact fenced gate above against controlled synthetic release inputs and a fake
bare-Docker command. It covers default/explicit context and lone-host positives;
ambiguous overrides; host/context/daemon drift; mutable tag ID/revision drift;
base-tag and exact-override mismatch; and retagging between check and apply
revalidation. It does not prove a deployed candidate. Real installed-release/
image-ID/daemon verification remains a coordinator/WP6 prerequisite because this
candidate is not installed and production access is outside QA scope.

When `OWNER_BETA_ACCESS_MODE=owner_only`, the command runs the installed
networkless artifact `--approval-check` after validating all twelve manifest image
IDs and before the first Compose `up`. It accepts only the fixed sanitized
success contract, including the compile-time embedded approval-registry hash;
failure starts no Compose service and prints no candidate, path, or internal
error. The installed immutable `research-worker` embeds the reviewed v2 and v3
approval records. The default v3 approval-check passed on 2026-08-29 with
ETF11/2,452 sessions/26,972 bars; persisted five-pin v2 work remains replayable.
Owner-only startup also omits `paper-scheduler`; the twelve-image manifest is
unchanged so a future reviewed
Paper gate can activate that exact image without changing release provenance.

Because installation switches `current` without starting services, an approval
failure is recovered by leaving the old containers untouched and switching the
link back to the previously installed V2 release with the rollback command
above. Re-run that previous release's `--check` before any later Compose action.
This sequence is preflight hardening, not evidence that the beta has launched.

No real registry, multi-architecture, or remote-Docker verification is claimed
or required for this host-local beta. A future registry promotion needs separate
owner approval and a new provenance contract.

### First Paper-capable release on a pre-Paper root

Applies when `current` is a release from before migration 0066 (database at
migration 0065 or lower, no Paper journal, no Paper reader floor) and the target
release is the first Paper-capable one, installed as an OFF reader. Contract:
`docs/contracts/owner-beta-paper-operations-v1.md` section 6.1. The Paper gate
stays closed and no Paper account is configured. A read-only observation on
2026-11-17 found production in this case.

The 2026-11-17 procedure below describes the first installation. The
[November 19 installation record](#install-notes-from-the-2026-11-19-release-677b0f3)
documents the subsequent production run. The following list records the coverage
of each step.

- the Owner V2 reader drain and restore (`build-reader-drain.py`) and the v1
  drained-readers attestation (`build-drained-readers-attestation.py`) against a
  real Docker daemon;
- the pre-upgrade backup sequencer (`preupgrade-simulation-backup.py`) end to end;
  only its pinned backup/verify entrypoint has run on production, by hand;
- the successful simulation handoff and startup sequence in hosted CI.
  The `PRE_PAPER_INSTALL` fixture now invokes `deploy-production-release.sh --apply`
  with the built D8 simulation inputs and an isolated PostgreSQL database at 0065.
  With the source API absent, the fixture checks publication, the Paper
  history receipt and refusal to switch `current` (`apply=PUBLISHED_TRANSITION_REFUSED`).
  A second installation uses the same inputs and a source API created from
  the fixture's manifest-selected image. The API serves its own readiness
  check on a private PostgreSQL network. The installer must stop that process
  with exit code 0 and switch `current` to the candidate while Paper is OFF.
  The [full-image result at `f6676db`](https://github.com/sihioov/Lagrange/actions/runs/44882586899/job/136780905170)
  recorded `apply_with_source_api=SWITCHED_OFF`, then passed the 0065 and
  0069 checks against the installed target. `simulation_start=NOT_RUN`
  identifies the remaining private-input check.
  [PR #61's first full-image run](https://github.com/sihioov/Lagrange/actions/runs/44863814558/job/136723007698)
  exercised that refusal and the 0065/0069 inventory checks. It subsequently
  failed in a separate backup case. At `f4b78ec`, [all 12 cases and the required CI gate](https://github.com/sihioov/Lagrange/actions/runs/44871716953) passed. That run covered the missing-API branch. The [PostgreSQL job at `f4b78ec`](https://github.com/sihioov/Lagrange/actions/runs/44871716953/job/136747485279)
  separately verified the runner's 69 migration checksums through its real
  worker login. End-to-end runner readiness still requires the approved V3
  files. Their existing host location and digests are in the
  [R4 artifact record](../reviews/2026-10-24-r4-approved-artifact-location.md).
  On the next approved release, use the existing read-only bind, record the
  actual release-start result and `STARTED`, and verify the target generation's
  health and restart count. The November 19–20 installations provide the prior
  [production evidence](#install-notes-from-the-2026-11-19-release-677b0f3).
  The hosted PR job has no approved access to those two files.
- the failed-simulation-start disposition,
  `deploy-production-release.sh --dispose-failed-simulation-start` (transition
  action `dispose-failed-start`), against a real Docker daemon and database. Only
  its fake-transport unit tests and the stub-controller gate-order check have run.
  **UNEXERCISED** on production.

Run the phases in the order below:

- The pending simulation inputs bind the new build's manifest and D8 receipt
  (`simulation-release-inputs.py`), so they follow the build.
- The reader drain and the backup must never overlap. The drained build route
  requires `owner-beta-runner` to stay running and healthy at every build gate (it
  is one of the nine ordinary containers), and the attestation pins the exact
  stopped V2 generation. The backup sequencer stops the Beta and then resumes the
  old release through `compose-release.sh --scope release --apply
  --simulation-release-start`, which runs `compose up` on the worker services,
  including `owner-equity-v2-runner` when its runtime mode is `owner_only`
  (`scripts/ops/compose-release.sh:1032-1062`). That would void a live
  attestation, and the reader restore accepts only the exact recorded V2
  generation, so restore the reader before the backup starts.
- Nothing after the build re-checks the attestation or the V2 reader generation:
  only the build gate in `scripts/ops/lib/release-build-layout.sh` reads the
  attestation, and neither `deploy-production-release.sh` nor `compose-release.sh`
  refers to it. The backup can therefore come after the build. It is taken last
  before the switch so that the database changes as little as possible between
  the backup and the migration of 0066-0069.

Run the commands from the clean checkout of the new commit, as the operator with
`sudo`, unless a step names an installed release. Set these values first. Every
placeholder is an Owner-supplied value; do not reuse paths from an earlier attempt.
Create each state and input directory as a new, empty directory with
`sudo install -d -m 0700 -o root -g root <DIR>`.

```bash
C=<NEW_COMMIT>                       # exact HEAD of the clean checkout
P=<CURRENT_COMMIT>                   # the release `current` points to
TOOL=<PINNED_MAINTENANCE_COMMIT>     # maintenance package bound to $P
SRC=<clean checkout of $C>
R_OLD=/opt/lagrange/releases/$P
R_NEW=/opt/lagrange/releases/$C
MANIFEST=<new manifest path in a root-owned directory>   # build --manifest-file
STATE=$(dirname "$MANIFEST")/.lagrange-build-state/$C   # set by the builder
DRAIN_STATE=<READER_STATE_DIR>
ATTESTATION=<new file path in a root-owned directory without group/other write>
PENDING_ENV=<new file path in a root-owned protected directory>
IN=<new input directory under a root-owned chain>
BACKUP_STATE=<BACKUP_STATE_DIR>
BACKUP_CONFIG=<BACKUP_CONFIG>        # protected config of the maintenance package
DB_DATE=<DB_DATE>                    # preserved Daily DB first session
CONFIG_DATE=<CONFIG_DATE>            # preserved Daily config first session
cd "$SRC"
```

`$STATE` is the builder's own state root (`scripts/ops/build-production-images.sh:310-311`).
The two dates are the independently preserved dates described in "Preactivation
checkpoint with independently preserved dates" below.

#### Phase 1: candidate checks (read only)

1. The hosted CI `required` aggregate passed for `$C`, including
   `paper-image-integration`. Otherwise stop.
2. The checkout is exact and clean, and the installer plan names `$C`:

   ```bash
   test "$(git rev-parse HEAD)" = "$C" && echo HEAD_OK
   git status --porcelain=v1 --untracked-files=all   # must print nothing
   scripts/ops/deploy-production-release.sh --dry-run --commit "$C"
   ```

   The dry run prints `PRODUCTION_RELEASE_PLAN commit=<C>` and ends with
   `DRY_RUN: no Git archive, ...`. Keep the KIS workbook out of this checkout: the
   post-release recollection wrapper refuses any untracked file
   ([kis-action-range-raw.md](kis-action-range-raw.md#post-release-etf11-per-symbol-recollection-owner-approval-2026-11-17)).
3. The install root and containers are in the expected state:

   ```bash
   readlink /opt/lagrange/current                 # releases/<CURRENT_COMMIT>
   test ! -e "$R_NEW" && echo TARGET_ABSENT
   ls -a /opt/lagrange | grep -E '^\.owner-beta-(paper|simulation-start-pending|simulation-release-handoff)'
   sudo docker inspect --format '{{.Name}} {{.State.Status}} exit={{.State.ExitCode}} restart={{.HostConfig.RestartPolicy.Name}} rev={{index .Config.Labels "org.opencontainers.image.revision"}}' \
     lagrange-station-research-worker-1 lagrange-station-owner-equity-v2-runner-1 \
     lagrange-station-owner-beta-runner-1
   systemctl show lagrange-service-status.timer lagrange-service-status.service -p ActiveState -p Result
   systemctl is-enabled "lagrange-kis-daily-${P:0:7}.timer"
   systemctl cat "lagrange-kis-daily-${P:0:7}.service" | grep '^ExecStart='
   ```

   Expected: `current` is `releases/<CURRENT_COMMIT>`, `TARGET_ABSENT`, no line from
   the `grep`, research-worker `exited exit=2`, both runners `running` and healthy
   with revision `$P`, the observer timer active and its service not failed, the
   old KIS timer disabled. Record whether the old KIS `ExecStart=` carries
   `--raw-source` and `--action-supply`; phase 5 repeats the same flags. Record the
   Compose project and research mode from the observer policy
   (`policy.compose_project`, `policy.research_mode`; see
   [service-status.md](service-status.md)). Stop on any other result. Both tools
   below bind the runners to `$P`: the reader drain takes `$P` as the reader's
   release, and the backup sequencer's preflight fails with
   `PREUPGRADE_WORKER_SOURCE` unless `--stopped-worker-from-commit` equals
   `--application-commit`, because its resume step runs the old release without
   `--daily-from-commit` and the Daily guard then binds the installed release as
   the Beta's source (`scripts/ops/compose-release.sh:493-499`,
   `scripts/ops/lib/owner-beta-daily-operations.py:801-807`).

#### Phase 2: build with the reader drained

The drained v1 route requires research-worker exited with code 2 and
`owner-equity-v2-runner` exited with code 0, and every other monitored container
running and healthy (see the attestation contract above). The V2 reader drain and
the attestation are separate, explicit steps. **UNEXERCISED** on a real Docker
daemon.

1. Drain the exact V2 generation:

   ```bash
   R="sudo /usr/bin/python3 -I -S -B $SRC/scripts/ops/build-reader-drain.py"
   R_ARGS="--install-root /opt/lagrange --application-commit $P --reader-from-commit $P --state-dir $DRAIN_STATE"
   $R --plan $R_ARGS
   $R --preflight $R_ARGS       # READER_DRAIN: PREFLIGHT
   $R --apply $R_ARGS           # READER_DRAIN: DRAINED
   ```

   The drain journals the generation and restart policy in `$DRAIN_STATE`, sets
   `restart=no`, sends TERM once, waits up to 17 minutes and requires exit 0. It
   never sends KILL and never retries a failed drain. Failures print
   `READER_DRAIN: FAILED <code>`.
2. Create the attestation, immediately before starting the build:

   ```bash
   A="sudo /usr/bin/python3 -I -S -B $SRC/scripts/ops/build-drained-readers-attestation.py"
   A_ARGS="--commit $C --output $ATTESTATION --lifetime-seconds <SECONDS, at most 43200>"
   $A --preflight $A_ARGS
   $A --apply $A_ARGS           # DRAINED_READERS_ATTESTATION: APPLIED format=v1 readers=2
   ```

   The tool only runs `docker inspect`, reads the inspect template from the
   checked-out build gate, and links the file into place only after the real
   validator `rbl_drained_readers_attestation_binding` accepts it. The lifetime
   must cover the whole build: the gate refuses an expired, renewed or replaced
   record, and a new record needs a new build state root. `--format v2` is refused
   (`ATTESTATION_V2_UNSPECIFIED`).
3. Build with the existing command in "G2 common-artifact preparation" above, with
   `RELEASE_BUILD_DRAINED_READERS_ATTESTATION="$ATTESTATION"`,
   `RELEASE_BUILD_RESEARCH_EXCEPTION` empty, and `--manifest-file "$MANIFEST"`. All
   the build resource rules there apply unchanged: the approved background unit,
   `CARGO_BUILD_JOBS=2`, `COMPOSE_PARALLEL_LIMIT=1`, one service per Compose call,
   and the checks between batches. Success ends with
   `PRODUCTION_IMAGE_BUILD: PASS (thirteen images built and V3 manifest written: ...)`.
4. Wait until the build unit has ended and no compiler process is left, then
   restore the reader, whether the build passed or failed:

   ```bash
   $R --restore $R_ARGS         # READER_DRAIN: RESTORED
   ```

   The restore sets the recorded restart policy on the same container, starts it
   and requires it healthy within five minutes. Whether a manual `docker start`
   resets the restart count is unverified; the tool accepts either the recorded
   count or 0.

#### Phase 3: pending inputs

1. Pending Compose env. Only `LAGRANGE_CODE_COMMIT` and the supplier config's
   `release_commit` change; every other byte is copied from the installed env:

   ```bash
   E="sudo /usr/bin/python3 -I -S -B $SRC/scripts/ops/release-env-rebind.py"
   E_ARGS="--previous-env $R_OLD/deploy/compose/.env --commit $C --output $PENDING_ENV"
   $E --preflight $E_ARGS
   $E --apply $E_ARGS           # RELEASE_ENV_REBIND: PASS commit=<NEW_COMMIT> changed_keys=2
   ```

   It writes a new root mode-0600 file and never replaces an existing one. Failures
   print one `RELEASE_ENV_REBIND: FAIL code=<code>` line.
   `ENV_REBIND_PREVIOUS_NOT_CURRENT` means `--previous-env` is not in the installed
   `current` release. `ENV_REBIND_SUPPLY_ABSENT` means the old env has no supplier
   line: stop and report, because a new supplier config is a separate Owner
   decision. Stop on any other code.
2. Simulation inputs and the Daily config. The new simulation config keeps every
   free value of the old one and rebinds only the commit, manifest, image and
   receipt fields. The Daily config changes only `code_commit` and keeps the old
   `first_auto_session`. Including the Daily config is the Owner's choice; without
   it, leave out `--daily` here and `--daily-config-source` in phase 5, and Daily
   cannot be enabled on this release.

   ```bash
   sudo install -d -m 0700 -o root -g root "$IN"
   S="sudo /usr/bin/python3 -I -S -B $SRC/scripts/ops/simulation-release-inputs.py"
   D8=$STATE/producers/D8/owner-beta-simulation-runner
   S_ARGS="--commit $C --manifest $MANIFEST --receipt $D8/artifact.json --complete $D8/COMPLETE --previous-release $R_OLD --output-dir $IN --daily"
   $S --preflight $S_ARGS
   $S --apply $S_ARGS
   ```

   `--apply` prints
   `SIMULATION_RELEASE_INPUTS: PASS commit=<NEW_COMMIT> files=simulation-config.json,simulation-artifact.json,simulation-COMPLETE,daily-config.json`.
   The receipt is the build's D8 producer output; the builder places the same bytes
   in the image at `/usr/share/lagrange/owner-beta-simulation/`
   (`scripts/ops/lib/release-build-layout.sh:5165-5175`). Validation is the
   installer's own. `SIMULATION_INPUTS_PREVIOUS_NOT_CURRENT` means
   `--previous-release` is not the installed `current` release. Stop on any
   `SIMULATION_RELEASE_INPUTS: FAIL` line. The `PRE_PAPER_INSTALL` fixture
   runs the tool as root on the built D8 receipt, with and without `--daily`.
   It passes the simulation-only output to the actual installer, checks the
   publication against the original input bytes, and uses that published tree
   for the separate 0065 and 0069 checks. See the
   [hosted installation evidence](#first-paper-capable-release-on-a-pre-paper-root).
3. Read-only check of the pending env with the new release's wrapper:

   ```bash
   sudo env LAGRANGE_ENV_FILE="$PENDING_ENV" bash scripts/ops/compose-release.sh --scope release --preflight
   ```

   It prints `PREFLIGHT: PASS (scope=release)` and starts no service. Stop on a
   `BLOCKED_EXTERNAL:` line or any error.

#### Phase 4: pre-upgrade backup

Take the backup with the old `current` still in place: the old backup tool has no
Paper branch and works only until the switch. Do not start phase 5 without a
backup that ended with `PREUPGRADE_BACKUP: PASS`. On this root the only fitting
backup is the pinned maintenance package bound to the current release. The
supported same-release capture uses combined `--nightly
--backup-profile daily-simulation` mode because the installed database and
config both pin first session `2026-11-26`. The older general nonnightly Phase 4
command refuses these equal pins. Combined nightly/recover is API-only and does
not reconcile PostgreSQL. A separately requested nonnightly full same-release
resume can reconcile PostgreSQL; when the retained publisher is installed, its
release wrapper preserves the overlay only after verifying the current unit
pin and matching PostgreSQL endpoint.
`preupgrade-simulation-backup.py` runs it in a fixed, journaled order: pause the
observer timer, stop the exact Beta generation with the installed release's own
drain, back up, verify, restore the Beta's recorded restart policy, resume the old
release with `--simulation-release-start` and then (only when the backup capture
recorded a simulation worker) `--simulation-start`, and restore the observer timer.
**UNEXERCISED** end to end.

The resume step needs the same process-local rollout confirmations as phase 5,
step 6. The sequencer passes them through and never sets them. `sudo` drops
environment variables, so pass them with `sudo env`:

```bash
B="sudo env OWNER_EQUITY_V2_ROLLOUT_CONFIRM=<owner types the exact text> OWNER_MARKET_STREAM_ROLLOUT_CONFIRM=<owner types the exact text, only if required> /usr/bin/python3 -I -S -B $SRC/scripts/ops/preupgrade-simulation-backup.py"
B_ARGS="--install-root /opt/lagrange --application-commit $P --tool-commit $TOOL --config-file $BACKUP_CONFIG --expected-db-first-session 2026-11-26 --expected-config-first-session 2026-11-26 --stopped-worker-from-commit $P --state-dir $BACKUP_STATE --backup-profile daily-simulation --nightly"
$B --preflight $B_ARGS
$B --apply $B_ARGS               # PREUPGRADE_BACKUP: PASS
```

- `--preflight` prints `PREUPGRADE_BACKUP: OBSERVER timer=<active|inactive>`, then
  `PREUPGRADE_BACKUP: CONFIRMATIONS owner_equity_v2=<required|not_required> owner_market_stream=<required|not_required>`,
  then `PREUPGRADE_BACKUP: PREFLIGHT`. Leave out a confirmation the preflight
  reports as `not_required`. It fails with `PREUPGRADE_CONFIRMATION` when a
  required confirmation is missing, and with `PREUPGRADE_WORKER_SOURCE` unless
  `--stopped-worker-from-commit` equals `--application-commit`.
- The sequencer resumes only what was running. Before `--simulation-release-start`
  deletes the capture's handoff record, it journals in its own state directory
  whether that record named a simulation worker (`worker_generation`). When none was
  captured, `--simulation-start` is not called, because it would create a runner
  that was not running before the backup. Instead the step checks read-only that no
  simulation runner container exists in any state and that neither pending record
  exists, then prints `PREUPGRADE_BACKUP: resume-simulation: SKIPPED_NO_CAPTURED_WORKER`.
  The final line then reads
  `PREUPGRADE_BACKUP: PASS simulation_worker=not_running_before_not_started`; a run
  that captured a worker is unchanged and still ends with the bare `PASS`. An
  ambiguous or missing decision record fails with `PREUPGRADE_WORKER_DECISION`; a
  runner container that exists fails with `PREUPGRADE_SIMULATION_RUNNER`, and a
  pending record that exists fails with `PREUPGRADE_PENDING`. Those checks run
  before the step is journaled, so remove the cause and rerun. A progress file from
  an older sequencer has no decision record: use a fresh `--state-dir`.
- Failures print `PREUPGRADE_BACKUP: FAILED <code>`. On any `FAILED`, return to
  normal with:

  ```bash
  $B --apply --step recover $B_ARGS   # PREUPGRADE_BACKUP: RECOVERED
  ```

  It prints `PREUPGRADE_BACKUP: RECOVERED`, never `PASS`, and can be re-run. It
  refuses with `PREUPGRADE_PENDING` when the simulation handoff is in a phase that
  the wrapper's own reconcile owns: then stop and report. **A `RECOVERED` run is
  not a pre-upgrade backup.** Do not start phase 5 without a `PASS`.

Completion: `PREUPGRADE_BACKUP: PASS` (optionally followed by the
`simulation_worker=not_running_before_not_started` field), neither
`.owner-beta-simulation-start-pending` nor `.owner-beta-simulation-release-handoff`
exists under `/opt/lagrange`, the Beta is running healthy, and the observer timer
is active. Repeat the phase 1 host
checks; both runners must still carry revision `$P`.

#### Phase 5: switch

1. Pause the observer timer. After the switch the old observer fails every run,
   because the collector requires `current` to resolve to its policy commit
   (`scripts/ops/collect-service-status.py:1182-1184`), and the observer installer
   refuses a unit in any state other than active or inactive
   (`scripts/ops/install-service-status.py:439`):

   ```bash
   sudo systemctl stop lagrange-service-status.timer
   systemctl show lagrange-service-status.timer lagrange-service-status.service -p ActiveState
   ```

   Continue when both are `inactive`. Do not schedule or run a backup from here
   until step 6 has applied 0066-0069: in that window backups fail closed because
   the installed backup tool cannot inspect Paper history on a schema without the
   INSPECT function. Do not leave the window open.
2. Prove Paper history absence on the old release, read only:

   ```bash
   sudo scripts/ops/deploy-production-release.sh --check --commit "$P"
   ```

   It prints `PRODUCTION_RELEASE_CHECK: PASS commit=<CURRENT_COMMIT> manifest=installed-v2`.
   It takes the release lock and fails with "another release installation is
   active" while an install holds it. **UNEXERCISED**: the new installer's `--check`
   of an older installed release has not run in hosted CI.
3. Install. **This is the point of no return** (see "Failure handling"):

   ```bash
   sudo scripts/ops/deploy-production-release.sh --apply --commit "$C" \
     --env-source "$PENDING_ENV" --release-manifest "$MANIFEST" \
     --simulation-config-source "$IN/simulation-config.json" \
     --simulation-receipt-source "$IN/simulation-artifact.json" \
     --simulation-complete-source "$IN/simulation-COMPLETE" \
     --daily-config-source "$IN/daily-config.json"
   ```

   Never pass `--paper-process-binding-source`. After staging and before
   publishing the release directory (`mv -T`), `--apply` runs the history
   preflight under the release lock and requires `PAPER_HISTORY_PREFLIGHT: ABSENT`
   or `PRESENT`. Any other result, including a partial or failed migration row, an
   unexpected local Paper-shaped name, a database newer than the code, or a
   database container restart during the check, stops the install before
   publication: the release directory is not published and `current` does not
   change, although the `.staging.<commit>.*` directory and the empty lifecycle
   skeleton created at staging may remain. Then the reader guard repeats the proof
   inside the activation step, before `current` switches; ABSENT yields
   `PAPER_READER_GUARD: LEGACY_OFF` and reserves no Paper floor (the Daily and
   simulation floors are unchanged). PRESENT reserves the Paper floor as before.
   The simulation transition then fences the old API, drains the exact simulation
   worker, switches `current` and leaves a simulation release handoff naming `$C`.
   Success prints `PRODUCTION_RELEASE_APPLY: PASS commit=<NEW_COMMIT> release=/opt/lagrange/releases/<NEW_COMMIT> manifest=installed-v2`.
   **UNEXERCISED** with simulation inputs.
4. Install the new release's KIS units, disabled. The observer checks the unit of
   the release it binds, so it must exist first. Repeat exactly the flags recorded
   in phase 1:

   ```bash
   sudo bash "$R_NEW/scripts/ops/install-kis-daily.sh" --install-disabled \
     --release-root "$R_NEW" --code-commit "$C" \
     --production-env-file "$R_NEW/deploy/compose/.env" \
     <none | --raw-source | --raw-source --action-supply |
      --raw-source --action-supply --publish-retained-eod>
   ```

   `--publish-retained-eod` is the default-off source option described in the
   [R2 retained EOD publication runbook](r2-retained-eod-publication.md). The
   base Compose file keeps PostgreSQL's existing service specification. Only
   `compose-release.sh --scope release --apply --retained-eod-publication`
   selects the isolated network overlay. That first opted-in apply can recreate
   PostgreSQL and change its service identity. Use the pre-upgrade backup and
   isolated verification gate in phase 4, then the normal locked release apply.
   Do not attach a network to the installed database manually. Leave the timer
   disabled until the separate V2 scheduler and activation gates in the linked
   runbook pass.

   It prints `KIS_DAILY_INSTALL_DISABLED: PASS service=lagrange-kis-daily-<C7>.service timer=lagrange-kis-daily-<C7>.timer loaded-inactive-disabled release=...`.
   It writes new units only and never enables or starts them. Never use `--apply`,
   `--replace-existing` or `--witness-binding` here.
5. Re-bind the observer to the new release, using the project and mode recorded in
   phase 1:

   ```bash
   O="sudo /usr/bin/python3 $R_NEW/scripts/ops/install-service-status.py"
   O_ARGS="--install-root /opt/lagrange --release-root $R_NEW --compose-project <PROJECT> --research-mode <daily|daemon>"
   $O --preflight $O_ARGS       # SERVICE_STATUS_PREFLIGHT: PASS (read-only)
   $O --apply $O_ARGS           # SERVICE_STATUS_APPLY: PASS
   ```

   `--apply` writes the new policy receipt and starts the status timer again
   (`scripts/ops/install-service-status.py:407`). Until this step,
   `compose-release.sh --scope release --apply` refuses with "service-status policy
   receipt does not match the installed release" (`scripts/ops/compose-release.sh:436-442`),
   and `--check` fails because the inventory requires the observer policy to name
   the source or target commit.
6. Start the new release. With the handoff pending, plain `--apply` is refused;
   only `--simulation-release-start` is accepted (`scripts/ops/compose-release.sh:860-880`).
   `--daily-from-commit` names the release that owns the running Beta, which after
   phase 4 is `$P`:

   ```bash
   sudo env OWNER_EQUITY_V2_ROLLOUT_CONFIRM=<owner types the exact text> \
     OWNER_MARKET_STREAM_ROLLOUT_CONFIRM=<owner types the exact text, only if required> \
     /opt/lagrange/current/scripts/ops/compose-release.sh --scope release --apply \
     --simulation-release-start --daily-from-commit "$P" --retained-eod-publication
   ```

   Pass each confirmation only when its mode is enabled in the env
   (`scripts/ops/compose-release.sh:571-590`); a missing one stops with
   `BLOCKED_EXTERNAL:` before any service starts. This step applies 0066-0069
   through `db-migrate`. Success ends with
   `COMPOSE_RELEASE: PASS (immutable manifest image IDs bound; ...)`.
   Include `--retained-eod-publication` for the explicit initial publisher
   transition or when intentionally reasserting the same approved overlay and
   project. An ordinary full same-release resume preserves an already applied
   endpoint after the unit pin and project checks.
   **UNEXERCISED** on this root.
7. Start the simulation worker. Only this clears the `api-started` handoff
   (`scripts/ops/lib/owner-beta-simulation-operations.py:1730-1740`):

   ```bash
   sudo /opt/lagrange/current/scripts/ops/compose-release.sh --scope release --apply --simulation-start
   ```

   It prints `SIMULATION_OPERATION: STARTED`. **UNEXERCISED** on this root.
8. Confirm with the installer:

   ```bash
   sudo scripts/ops/deploy-production-release.sh --check --commit "$C"
   ```

   It prints `PRODUCTION_RELEASE_CHECK: PASS commit=<NEW_COMMIT> manifest=installed-v2`.
   With 0066-0069 applied, the inventory runs the native INSPECT of the installed
   release, which must report no history.

#### Phase 6: post checks (read only)

```bash
readlink /opt/lagrange/current                      # releases/<NEW_COMMIT>
ls -a /opt/lagrange | grep -E '^\.owner-beta-(paper|simulation-start-pending|simulation-release-handoff)'
sudo ls -l /opt/lagrange/.lagrange-paper-history-receipts/
systemctl show lagrange-service-status.timer lagrange-service-status.service -p ActiveState -p Result
systemctl is-enabled "lagrange-kis-daily-${C:0:7}.timer" "lagrange-kis-daily-${P:0:7}.timer"
```

Expected: `current` is `releases/<NEW_COMMIT>`; the `grep` prints only
`.owner-beta-paper-lifecycle` (the empty skeleton); one new history receipt names
the new commit; the observer timer is active and its service not failed; both KIS
timers are disabled. Paper stays OFF: the release has no Paper process binding and
the env keeps Paper disabled. Then follow the post-release recollection in
[kis-action-range-raw.md](kis-action-range-raw.md#post-release-etf11-per-symbol-recollection-owner-approval-2026-11-17).
The periodic backup and TLS configs pin `/opt/lagrange/releases/<commit>`; moving
them to the new release is separate work, and the maintenance package used in
phase 4 is bound to the old application release only.

Each successful `LEGACY_OFF` guard that reserves also writes one write-only
`root:root` mode-0400 receipt under `<install_root>/.lagrange-paper-history-receipts/`
(`<UTC %Y%m%dT%H%M%S.%fZ>-<target commit>-<8 lowercase hex>.json`, counts, booleans,
hashes and identifiers only; created exclusively, never replaced). It is written after
the guard's final revalidation, only for a `LEGACY_OFF` about to be returned, so a
failed guard leaves none. It records the guard verdict at that moment, not that
`current` switched;
the switch is evidenced by `current` and the `PRODUCTION_RELEASE_APPLY: PASS` line.
The receipt is evidence only. Never feed it, or any file, boolean or argument,
back as inventory; the guard accepts only its own in-process proof.

The lifecycle skeleton `.owner-beta-paper-lifecycle` (four empty root-only
directories) created at staging is not Paper history. Anything else under that
directory, or any other `.owner-beta-paper*` name at the install root, makes the
inventory UNKNOWN and the install fails.

#### Failure handling

Stop and report the printed status line and code at every failure not listed here.
Never delete a pending, handoff, progress, receipt or staging file to get past a
refusal, and never use `down`, KILL, forced recreation or container removal. The
single permitted removal is the exact failed simulation runner container removed
by the installer's failed-start disposition (see "Failed simulation start
(runner exit status other than 0)" below); it is never done by hand.

- Phases 1 to 4 change neither `current` nor the database schema.
  - Reader drain: after `READER_DRAIN: FAILED READER_DRAIN_EXIT`, or any build
    failure, run `$R --restore $R_ARGS` first. A failed drain is never retried in
    place. The restore refuses to restart a container that received TERM and has
    not exited (`READER_RESTORE_STATE`): stop. After `READER_DRAIN: RESTORED`, a
    new `$R --apply $R_ARGS` in the same state directory may start a second cycle,
    because the restored record is moved aside. A new attestation needs a new
    build state root; keep the earlier build journal and state under the existing
    build rules.
  - Pending inputs: the tools write nothing on failure and never replace an
    existing output. Fix the cause and rerun into a new output path.
  - Backup: on any `FAILED`, run `--step recover` as shown in phase 4 and do not
    start phase 5. Taking a new backup after a `RECOVERED` run is an Owner
    decision.
- Phase 5, before `PRODUCTION_RELEASE_APPLY: PASS`:
  - A failure before publication (input, staging, history preflight) leaves
    `current` and the services unchanged. Start the observer timer again
    (`sudo systemctl start lagrange-service-status.timer`), resolve the cause, and
    rerun.
  - A release directory that was published by an earlier attempt but never switched
    is refused by `--apply` (existing directory). It can be activated with
    `--rollback --commit <that commit>` only if that release already contains this
    inventory; otherwise install a new commit instead.
  - A failure inside the simulation transition may leave the API fenced and a
    handoff in an intermediate phase. Stop; the Owner decides.
- Treat a successful `--apply` on this root as the point of no return. Before
  `compose-release` has applied 0066-0069, the Paper inventory itself does not
  refuse `--rollback --commit <pre-Paper commit>` (state A has no capability
  requirement). On a root with simulation operations, however, a successful
  `--apply` leaves a simulation release handoff that names the new commit, and the
  simulation transition refuses activation of any other commit while it is
  pending. Recovery is the pre-upgrade backup from phase 4, an Owner decision.
- Phase 5, steps 4 and 5: they are re-runnable after fixing the cause. An existing
  unit of the same name makes `--install-disabled` fail with
  `KIS_DAILY_INSTALL_DISABLED_TARGET_COLLISION`; check that unit with `--check`
  instead.
- Phase 5, step 6: a `BLOCKED_EXTERNAL:` stop or a failure before the API start
  leaves the handoff `switched`; fix the cause and rerun the same command. If the
  API start was interrupted, run the same wrapper with `--scope release --apply
  --simulation-reconcile-release`; `RELEASE_START_OBSERVED` means continue with
  step 7 and `RELEASE_RETRY_READY` means rerun step 6. It never starts a service.
  A failure after `db-migrate` ran may leave 0066-0069 applied: stop.
- Phase 5, step 7: run the same wrapper with `--scope release --apply
  --simulation-reconcile-start` and report its result. If the runner container
  instead exited with a non-zero status (record `phase=failed`, matching start
  attempt), reconcile rejects it and must not be repeated: follow "Failed
  simulation start (runner exit status other than 0)" below. Do not rerun this
  release's `--simulation-start`; it is refused while the failed start-pending
  record and the handoff phase exist, so it cannot help.
- Rolling back to the pre-Paper release after migrations 0066-0069 are applied is
  UNSUPPORTED, and the guard now refuses it: with the database at 0066-0069 (state
  B) the inventory requires the target release to be Paper-capable
  (`deploy/owner-beta-paper/capability.json`), so `--rollback --commit <pre-Paper
  commit>` fails `PAPER_RELEASE_HISTORY_UNKNOWN` before `current` switches. Those
  migrations alter pre-existing tables and functions, and the old `db-migrate` is
  expected to refuse the applied-but-unknown versions. The recovery is to restore
  the pre-upgrade backup from phase 4, which is an Owner decision, not an operator
  choice. No checked-in command restores a backup into the production database:
  the backup tools only verify a restore into an isolated, disposable PostgreSQL
  instance. A pre-Paper release that is nevertheless left as `current` over a
  0066-0069 database makes the next inventory UNKNOWN, which is the intended
  fail-closed result.
- The Daily backup `check` preflight on a root with no Paper markers and no
  simulation floor or configuration still fails closed. Production has a
  simulation floor, so that path is not reached there.
- An UNKNOWN inventory is never overridden by flags. Resolve the stated cause (for
  example a stopped database container) and rerun, or stop and ask the Owner.

#### Failed simulation start (runner exit status other than 0)

**UNEXERCISED** on production. Applies only when the current release's
`--simulation-start` created and started the runner and the runner then exited with
a non-zero status (for example a defect fixed in a later release). The protected
`.owner-beta-simulation-start-pending` record stays at `phase=failed`, and every
supported command, including the next release's `--apply`, refuses to proceed while
it exists. The API of the current release is still running and must stay untouched.
Fix the defect in a new release N+1 first; N+1 is installed only after the
disposition below. Do not rerun N's `--simulation-start`: it is refused while the
failed start-pending record and the handoff phase exist, so it cannot help. Do not
delete either record by hand.

1. Read-only checks. All of these must hold, otherwise stop and report:

   ```bash
   readlink /opt/lagrange/current                 # releases/<CURRENT_COMMIT>
   ls -a /opt/lagrange | grep -E '^\.owner-beta-simulation-(start-pending|release-handoff)'
   sudo python3 -I -c 'import json;d=json.load(open("/opt/lagrange/.owner-beta-simulation-start-pending"));print(*(d[k] for k in ("phase","primary_failure","interrupted","start_uncertain","cleanup_uncertain","attempt")))'
   sudo docker ps --all --no-trunc --filter label=com.docker.compose.service=owner-beta-simulation-runner --format '{{.ID}}'
   sudo docker ps --all --no-trunc --filter label=com.docker.compose.service=api-server --format '{{.ID}} {{.Status}}'
   ```

   Exactly one runner container ID, and the pending record reads
   `failed True False False <cleanup flag> <attempt>` (`cleanup_uncertain` is
   normally `True` after an exit-status failure). Inspect the runner with
   `sudo docker inspect --format '{{.State.Status}} exit={{.State.ExitCode}} oom={{.State.OOMKilled}} err={{.State.Error}} restart={{.HostConfig.RestartPolicy.Name}} {{index .Config.Labels "org.lagrange.simulation-start-attempt"}}' <ID>`:
   it must read `exited`, a non-zero exit code, `oom=false`, an empty error,
   `restart=no`, and the attempt must equal the record's. The API must be the one
   running container; confirm yourself that it reports healthy. The installer checks
   the API's exact recorded generation and running state (not its health status),
   and rechecks the runner conditions above, the recorded runner generation, the
   release pins, the optional `worker-replacing` handoff and the independent
   database settlement before it removes anything.
2. Save the evidence first, to new root-only (mode 0600) files in an existing
   root-owned mode 0700 directory outside the repository, which you choose and pass
   explicitly (`sudo` resets the environment). Never print or paste the files; they
   can carry provider or application text:

   ```bash
   EVIDENCE_DIR=<existing root-owned 0700 directory>
   sudo sh -c 'umask 077; set -e; [ -d "$1" ]; id=$2
     docker inspect "$id" >"$1/runner-$id.inspect.json"
     docker logs "$id" >"$1/runner-$id.logs" 2>&1' sh "$EVIDENCE_DIR" <RUNNER_ID>
   ```
3. Run this from the checkout of the NEXT release (N+1), before its `--apply`. Set
   `--commit` to `<current-commit>`, the release whose start failed (N, the one
   `current` points at), not N+1:

   ```bash
   sudo scripts/ops/deploy-production-release.sh --dispose-failed-simulation-start \
     --commit <current-commit> --install-root /opt/lagrange
   ```

   It takes the release lock, requires `current` to equal `<current-commit>` and its installed
   manifest to validate, accepts no external input, and publishes and switches
   nothing. On success it prints
   `PRODUCTION_FAILED_SIMULATION_START_DISPOSED: PASS commit=<CURRENT_COMMIT>`.
   Before touching anything it writes the root-only disposition record
   `/opt/lagrange/.owner-beta-simulation-start-disposed-<attempt>` (the pending
   record, the handoff and the container evidence, with no clock time), then runs
   `docker rm <full id>` without `-f` or `-v`, confirms the runner is gone and the
   settlement and API unchanged, removes the handoff if present, and removes the
   start-pending record last. The API is never stopped, updated or signalled.
4. A failure or interruption at any point is re-entrant: rerun the same command.
   An exited runner with an existing disposition record must reproduce the same
   record bytes. An absent runner is accepted only with a matching disposition
   record, the same API container (same ID and creation time, still running, and the
   handoff's API attempt label if a handoff exists; a restart of that API, for
   example after a host reboot, is tolerated only here) and settled database state;
   it then removes whatever handoff and start-pending record remain. Any other state
   is a refusal; stop and report the code. The disposition record is evidence, not a
   fence: keep it, do not delete it.

   A disposition that already finished is not a failure. A rerun then ends in a
   generic refusal because no start-pending record is left. Recognise it with
   read-only checks: neither `.owner-beta-simulation-start-pending` nor
   `.owner-beta-simulation-release-handoff` exists, the runner `docker ps` command
   from step 1 prints nothing, and
   `.owner-beta-simulation-start-disposed-<attempt>` exists. Treat that as done and
   continue with step 5; do not report it as a failure.
5. Then install N+1 normally (`--apply`, then the release-start and start steps of
   the procedure above). With neither record present the activation proceeds from
   the running API of N exactly as for a root that never had a worker.

### Install notes from the 2026-11-19 release (677b0f3)

Three operator lessons from that install.

1. **Choose the maintenance backup-tool commit against the application.**
   `inactive_simulation_tool` compares ten `scripts/ops/lib/*.py` controllers byte for
   byte with the installed application at apply time, after Beta is stopped. The tool
   commit must therefore leave those ten files identical to the application's:
   `git diff --quiet <application> <tool> -- <files>`. `DAILY_BACKUP_TOOL_MANIFEST` is
   the `sha256:` of the published manifest, printed as `BACKUP_TOOL: INSTALLED
   sha256:...`. Derive a new protected config for each tool/application pair; five keys
   change: `LAGRANGE_CODE_COMMIT`, `COMPOSE_FILE`, `COMPOSE_ENV_FILE`,
   `DAILY_BACKUP_TOOL_COMMIT` and `DAILY_BACKUP_TOOL_MANIFEST`.
2. **Group conflict on the config root, until a release containing PR #57 is
   installed.** The Paper migration-secret check needs group 0 on `LAGRANGE_CONFIG_ROOT`
   (default `/etc/lagrange`) and its `secrets` directory. `compose-release.sh`
   release and simulation runs (`provision-linux.sh --preflight`) need the service group
   (`0:<service gid>:750`). The 2026-11-19 install set the group per command with Owner
   approval: 0 for `deploy-production-release.sh --check` and `--apply` and for the
   backup steps `pause-observer` through `restore-beta-policy`; the service group for
   the pending check, the backup `resume` and `restore-observer` steps,
   `--simulation-release-start` and `--simulation-start`. The resting state is the
   service group. Run the pre-upgrade backup step by step (`--apply --step <name>`) so
   the group can change between steps.
3. **Run the supplier check before spending the recollection approval.** Run the
   read-only check `kis-daily-production.sh --raw-source --action-supply --check`, after
   16:30 KST, before using the one-shot post-release recollection approval. On
   2026-11-19 it returned `ACTION_SUPPLY_SOURCE:IO` because the container's open-file
   soft limit (1024) was below the descriptors needed; PR #58 fixes this.

## Size and configure backups

Backups contain exactly three encrypted classes: a consistent PostgreSQL
custom-format dump, Raw, and Curated. They exclude `/etc/lagrange`, Compose
`.env`, TLS/Auth0/KIS credentials, the encryption key, checkout, and untracked
files.

Choose a dedicated filesystem and size `MAX_TOTAL_BYTES`, `MIN_FREE_BYTES`,
`RETENTION_DAYS`, and `MIN_KEEP` from current DB + Raw + Curated size and growth.
`MIN_KEEP` is a hard floor. If the byte cap cannot be met without crossing it,
the run fails visibly instead of deleting additional sets.

```bash
sudo install -o root -g root -m 0600 \
  deploy/systemd/production-backup.conf.example \
  /etc/lagrange/production-backup.conf.pending
sudoedit /etc/lagrange/production-backup.conf.pending
```

Replace the commit placeholder and verify every path. `KEY_FILE` points to the
existing exact 64-lowercase-hex, no-newline
`/etc/lagrange/secrets/backup_encryption_key`; its value never enters argv,
environment, logs, manifests, or metrics.
Pin `COMPOSE_FILE` and `COMPOSE_ENV_FILE` to the same immutable
`/opt/lagrange/releases/<commit>` directory rather than the mutable `current`
link; `LAGRANGE_CODE_COMMIT` must be that identical commit.

```bash
sudo scripts/ops/run-production-backup.sh --check \
  --config-file /etc/lagrange/production-backup.conf.pending
scripts/ops/install-production-backup.sh --dry-run \
  --config-source /etc/lagrange/production-backup.conf.pending
sudo scripts/ops/install-production-backup.sh --apply \
  --config-source /etc/lagrange/production-backup.conf.pending
sudo scripts/ops/install-production-backup.sh --check \
  --config-source /etc/lagrange/production-backup.conf.pending
```

Apply enables both timers but deliberately does not start either and never
calls Docker. After the configured immutable release paths pass check, the
PostgreSQL image is present, and disk headroom is confirmed,
activate scheduling separately:

```bash
sudo systemctl start lagrange-production-backup.timer
sudo systemctl start lagrange-production-backup-verify.timer
```

The daily timer runs at 02:15 KST with a randomized 30-minute delay. Each set is
staged on the backup filesystem, encrypted with AES-256-CBC/PBKDF2, hashed,
decrypted into a private temporary directory, and restored into a networkless
disposable PostgreSQL instance. Raw and Curated member paths are validated and
extracted. Only then are `VERIFIED` and `COMPLETE` written and the set atomically
published. The weekly timer repeats the isolated restore of `latest`.

Retention runs only after a new verified set exists. It deletes only strictly
named, complete, verified directories under configured `BACKUP_ROOT`, oldest
first, and reports each deletion as unrecoverable. Releases are never pruned.

## R4-06 simulation release and recovery — validated candidate, not activated

The official simulation path is authored and source-reviewed. Candidate
`a006e5ee683b4e36bdb7f89924a01def50e240d5` passed the same-SHA hosted
[CI run](https://github.com/sihioov/Lagrange/actions/runs/40639806731) and
[Research smoke](https://github.com/sihioov/Lagrange/actions/runs/40639817540).
CI includes Rust compilation, the 289 Linux private process regressions,
simulation DB tests, six real PostgreSQL observer SQLx regressions, and
repository-only operations and backup fixtures. The exact evidence and limits
are in the [G2 review](../reviews/2026-10-28-r4-g2-validation.md).
Actual installation, Compose transition,
approved-input observation, backup/restore and Owner acceptance remain **NOT RUN**.
The operations below require the separately scoped candidate and execution plan in the
[integration verification sheet](../superpowers/plans/2026-10-27-r4-integration-interface.md#wp-6b-early-verification-sheet--commands-prepared-not-executed).
This section does not authorize activation or replace the established build
resource limits. The V2 twelve-service manifest described above remains the
legacy contract; use the simulation-aware installer and manifest checks for a
candidate containing the optional simulation image.

Installation accepts `--simulation-config-source`, `--simulation-receipt-source`
and `--simulation-complete-source` together. The protected configuration and
receipt bind the exact release/image, approved input and limits. The launcher
passes independent commit, prefixed config SHA-256 and bare receipt SHA-256 pins
to `--official-daemon`; `--health` uses the same three pins. Do not manufacture
these values from placeholders or treat a configured entitlement as a legal
grant. The base declaration stays OFF. The optional
`compose.owner-beta-simulation.yml` uses the internal `owner-beta-db` network,
a dedicated worker secret, read-only input/config mounts and a separate health
records tmpfs. Its resource values come from validated protected config.

Before first official startup, verify that `worker` is `NOINHERIT` and has no
role memberships. The trigger observer rejects `INHERIT` even when membership
is empty. The normal bootstrap currently preserves this existing worker flag;
its explicit `NOINHERIT` branch covers only `daily_input_admitter`. On the
2026-10-29 installation, the coordinator used a finite guarded reduction to
`worker NOINHERIT` under a membership lock and verified an unchanged digest of
all table, routine, schema and database ACLs and role memberships. This is no
new grant. Do not weaken the observer, alter a role with memberships without
disposition, or relabel the original failed process as a clean drain. The
[G3 record](../reviews/2026-10-28-r4-g3-readonly-preflight.md) preserves the actual
rejection and recovery evidence.

The release lock covers inspection, API fencing, worker drain, DB settlement
and the atomic `current` switch. The API must carry the image-bound
`org.lagrange.api.http-drain-contract=v1` capability and the expected executable
identity. The controller retains the exact process generation, disables restart,
sends TERM and confirms successful exit of that same generation. Health, absence,
a previously stopped container or a saved handoff record alone cannot prove
handler completion. DB settlement is a separate check.

| Explicit installed-wrapper operation | Behavior |
| --- | --- |
| `--simulation-drain` | Fence the source API, drain the exact worker, check settlement, retain a protected handoff and leave services stopped. |
| Installer activation / compatible rollback | Validate source and target identities and reader floor before switching `current`; retain the source generations across the switch. No automatic resume. |
| `--simulation-release-start` | Recheck the stopped source and target under lock, then use ordinary Compose replacement/start for the target API and release. Simulation worker start remains separate. |
| `--simulation-start` | Record ownership before creation/start, check exact target policy, then start only the captured worker ID and verify health. |
| `--simulation-reconcile-start` | Reobserve a recorded attempt. Preserve an unchanged stopped source or fence and settle the proven target worker; never start a service. |
| `--simulation-reconcile-release` | Observe an interrupted API handoff; accept the exact target or make retry available only when the original stopped source is still proven. Never starts services. |
| Installer `--dispose-failed-simulation-start --commit <current>` (run from the next checkout, before its `--apply`) | Under the release lock, with the API only observed, write a root-only disposition record, `docker rm` (no `-f`/`-v`) the one exited non-zero-exit runner that matches the failed start-pending record, recheck settlement, then remove the handoff and the start-pending record. Publishes and switches nothing. **UNEXERCISED.** |

Use these flags with the existing installed wrapper's release/apply arguments.
Do not delete `.owner-beta-simulation-start-pending` or
`.owner-beta-simulation-release-handoff` to bypass a rejection. An unknown or
foreign generation, unconfirmed API completion, partial journal write, or missing
target simulation config remains pending. Reconciliation preserves primary,
start-response, interruption and cleanup uncertainty independently. Forced
recreation, `down`, KILL and automatic resume are not recovery steps, and removal is
not a recovery step either, with the single exception of the exact failed runner
removed by `--dispose-failed-simulation-start` as described under "Failed
simulation start (runner exit status other than 0)".

Simulation-aware backup uses the existing protected backup controller and
encrypted dump/archive/verifier pipeline, with a distinct simulation format.
It captures simulation-only or combined Daily/simulation evidence, the input
and release/receipt bindings, reader floor and history, and checks an isolated
restore before publication. It leaves services OFF. Legacy backup is available
only when simulation is positively inapplicable; unknown history is not empty.
The current fixed approval registry describes one candidate. Additional input
history is rejected rather than silently omitted and needs an explicit retention
contract. Neither a source review nor a `CONFIG_ONLY` check proves backup safety.

### Nightly backup on a simulation-enabled release (2026-11-20)

The 02:32 KST scheduled backup exited with status 1. Its journal recorded the
stale release binding; this was before the 08:04 application switch. The
successful pre-upgrade backup used the attended procedure and a separate
protected configuration.

Do not repoint the nightly configuration to the current release as a standalone
fix. The simulation backup can fence the API and drain the worker before later
checks fail. The normal backup leaves services off, and this path does not write
the release handoff that the explicit restart command needs. The scheduled
unit also mounts the release root read-only except for its lock. See the
[backup controller](../../scripts/ops/lib/owner-beta-daily-backup.py) and the
[systemd unit](../../deploy/systemd/lagrange-production-backup.service).

For an attended checkpoint, use the existing pre-upgrade procedure within its
approved scope and record the verified restore and service recovery. On 2026-11-21 the Owner approved downtime for nightly backup. After the
isolated restore succeeds, the job may restart only services that were running
immediately before the backup. A failed or interrupted run requires manual
recovery. Later timer firings must preserve that run for the operator.
Track the backup service's last completed result separately from the observer's
ability to publish a status snapshot.

#### Install the nightly simulation backup for an inactive Daily installation

Use a current immutable application release containing the nightly entrypoint
and same-release API resume command. Publish a compatible pinned maintenance
tool for that application. Its inactive-simulation preflight must positively
identify an empty Paper history. The installed `87ebf8b` release predates this
procedure. Before the first service change, the maintenance tool reads the
Daily database to confirm it is inactive and checks its first-session date
and the installed configuration's first-session date against their pins.
The nightly backup uses a separate encrypted set and a separate
metrics file from the legacy weekly restore check.

1. Prepare the verified inactive-simulation maintenance configuration under
   `/etc/lagrange/release-manifests/`. Use its protected backup root below
   `/srv/backups`, separate from the legacy root. Keep both first-session dates
   exactly as observed in the database and installed configuration.
2. Install a root-owned mode-0600 `/etc/lagrange/nightly-simulation-backup.json`
   using the [example](../../deploy/systemd/nightly-simulation-backup.json.example).
   Set the full application and tool revisions, maintenance file path, SHA-256
   of its exact bytes, and the two dates. If the installed rollout gates require
   acknowledgements, provide the previously authorized values in the separate
   root-owned mode-0400 file
   `/etc/lagrange/release-manifests/nightly-simulation/<application-commit>/nightly-simulation-rollout.json`.
   Its fields are `schema` (`lagrange-nightly-simulation-rollout-v1`),
   `application_commit`, `operation` (`nightly-simulation-backup`), and
   `confirmations` (the mapping of existing required acknowledgement names to
   their operator-supplied values). Systemd passes these to this service through
   its credential directory. The original process-local rollout checks still apply.
3. In the maintenance window, stop and disable the daily backup timer and
   confirm that its service has finished. From the pinned application release,
   run the installer and verify the loaded override. The installer first checks
   readiness, then reloads systemd. The Owner controls when scheduling starts.

   ```bash
   release="/opt/lagrange/releases/${APPLICATION_COMMIT:?set the full installed commit first}"
   sudo /usr/bin/python3 -I -S -B "$release/scripts/ops/install-nightly-simulation-backup.py" --apply
   sudo /usr/bin/python3 -I -S -B "$release/scripts/ops/install-nightly-simulation-backup.py" --check
   ```

For a release change, stop and disable the daily timer and wait for the
backup service to finish. Check for unresolved nightly attempts while the old
release is still current. Complete any required manual recovery and acknowledge
the outcome using the original pins. Then run the installed installer's
`--retire` mode with the old nightly and maintenance configurations. It checks
the retained history under the scheduler lock, compares the override with the exact old release's
template and retains its bytes in a file that systemd ignores. If the systemd
reload fails, keep the old pins and repeat `--retire`. After retirement,
stage the new release's config, run `--apply` and `--check`, then activate the
timer in the chosen maintenance window. The run history survives this change.

The daily timer is scheduled for 02:15 KST with up to 30 minutes of jitter.
The scheduler admits a nightly start through 02:46:00 KST, including one minute
of timer accuracy. A late systemd catch-up reports a missed window before
claiming the date or touching a service. Read-only preflight and manual
acknowledgement are available throughout the day.

Each admitted firing uses one permanent KST date directory under
`/var/lib/lagrange/backup-state/nightly-simulation/`. The scheduler records
the attempt before the first service change. It accepts success only after the
isolated restore, the same-release API and exact Beta recovery, any previously
running simulation worker's return, and the status timer's return to its
original state. An absent simulation worker stays absent. A retained, stopped
simulation worker requires attended handling before the nightly job can start.

Preflight checks the retained sets, `latest`, and free space in the protected
backup root without deleting any files. For `inactive-simulation-backup` and
`preactivation-backup`, retention remains strictly non-pruning: the operator
manages capacity in those separate roots, and at the capacity limit the previous
`latest` stays available for verification. For `nightly-combined-backup`
(`LAGRANGE_NIGHTLY_DAILY_SIMULATION_BACKUP_V1`), rolling auto-prune is driven by
the validated maintenance `.conf` keys (`MAX_TOTAL_BYTES`, `MIN_FREE_BYTES`,
`RETENTION_DAYS`, `MIN_KEEP`; ADR-0012 §4.1 targets: `MAX_TOTAL_BYTES=85899345920`
(80 GiB), `MIN_FREE_BYTES=32212254720` (30 GiB), `RETENTION_DAYS=14`,
`MIN_KEEP=7`):

- Read-only preflight validates the backup root (no pending verifier, no foreign
  or unrecognized `backup-*` entries, valid root-owned `latest`), confirms that
  current free space plus oldest sets beyond `MIN_KEEP` satisfies
  `MIN_FREE_BYTES` plus the completion marker, and confirms that the newest
  `MIN_KEEP - 1` retained sets plus the completion marker stay below
  `MAX_TOTAL_BYTES`.
- Under the release and backup locks before fencing services, if free space is
  below `MIN_FREE_BYTES` plus the completion marker, the job proves enough
  oldest sets beyond `MIN_KEEP` exist before deleting anything, then flat-unlinks
  only the minimum oldest complete sets needed while preserving `MIN_KEEP` and
  `latest`.
- Before publishing, the job checks the exact staged encrypted set size plus the
  newest `MIN_KEEP - 1` retained sets against `MAX_TOTAL_BYTES`; if unsatisfiable,
  it fails closed with zero deletions and leaves the previous `latest` intact.
- Immediately after publication and staging cleanup, rolling prune evicts oldest
  complete sets older than `RETENTION_DAYS` or over `MAX_TOTAL_BYTES` while
  preserving at least `MIN_KEEP` sets and `latest`, then writes post-prune
  metrics.

A failed or interrupted date blocks the next firing. Inspect its protected
result and sequencer progress. If service changes began, use the attended
sequencer's `--apply --step recover` with that date's state directory and
the original application, tool, dates and maintenance configuration. A failure
in preflight can be inspected and corrected before any service recovery is
needed. During attended recovery the sequencer can finish a same-release
handoff marked `prepared`, or retry `fencing` while the original API and
worker still match their captured running state and restart policies. If a
fence only partly took effect, `PREUPGRADE_NIGHTLY_FENCING_UNCERTAIN` leaves
the attempt open. Preserve the date's claim, result, progress, release handoff
and observed container identities for the operator. After the recovery checks
pass, acknowledge the outcome explicitly:

```bash
sudo /usr/bin/python3 -I -S -B "$release/scripts/ops/nightly-simulation-backup.py" \
  --config-file /etc/lagrange/nightly-simulation-backup.json --acknowledge YYYY-MM-DD
```

When the rollout gates apply, pass the approved credential directory to the
manual scheduler invocation. The acknowledgement preserves the day's result
and prevents a repeat on that date. Per ADR-0012 §4.2, the legacy weekly
verification timer (`lagrange-production-backup-verify.timer`) is officially
disabled and deprecated because it does not verify combined nightly sets and
each nightly combined run already performs two isolated restores. Legacy
pre-consolidation backups in `/srv/backups/lagrange` remain separate operator-managed
archives.

## Repository-only verification

These use namespace root and fake Docker; they do not touch host `/opt`,
systemd, PostgreSQL, production data, or credentials.

The hosted CI policy job ran the repository-only operations self-test on
`a006e5e` successfully, including 23 simulation operations and 10 simulation
backup Python tests. These fixtures do not prove real container transition,
backup safety or restoration. The prior SOURCE-stage two full fake-Docker
runs remain consumed; this documentation grants no additional production run.

```bash
bash scripts/ops/production-ops-static-check.sh
bash scripts/ops/production-ops-self-test.sh
git diff --check
```

### Nightly backup after Daily first-session rebind

Use the installed application and a byte-compatible, hash-pinned maintenance
package. In the protected nightly config, select schema
`lagrange-nightly-simulation-backup-v2` and `backup_profile: daily-simulation`.
Set both date pins to the same first session verified in the installed config
and the Daily DB. The combined preflight requires a completed rebind, so its
activation epoch is at least one. Keep a separate protected backup root for the
`LAGRANGE_NIGHTLY_DAILY_SIMULATION_BACKUP_V1` sets with rolling retention tuned
per ADR-0012 §4.1 (`MAX_TOTAL_BYTES=85899345920`, `MIN_FREE_BYTES=32212254720`,
`RETENTION_DAYS=14`, `MIN_KEEP=7`); rolling auto-prune applies only to
`nightly-combined-backup` and never touches `inactive-simulation-backup`,
`preactivation-backup`, foreign `backup-*` sets, active staging directories, or
roots with a pending verifier. The installer still requires
the old nightly timer to be stopped and retired before binding the new config.

The preflight requires current application/tool compatibility, the
same-release API resume plan, and the exact Daily cohort. It selects the
legacy backup route only after native verification reports `LEGACY_EMPTY`.
With DB OFF after rebind, the sealed manual Beta is the
only Daily-related process resumed. With Daily ON, all three stages and the
API must be healthy at the recorded revisions. The scheduled attempt drains
those writers and confirms their original stopped generations and restart
policies. It preserves the original live Daily control mode and activation
epoch. The API-only restart uses the installed Daily overlay if the original
API was in Daily mode.

Capture verifies both complete database audits and archived file identity. The
distinct set retains the exact approved V2 sibling and V3 input in both file
aliases. The encrypted dump contains the original Daily mode and epoch. In a
networkless PostgreSQL restore the verifier first reproduces both original
audits and then confirms the isolated Daily control is safely OFF. The
follow-up verify repeats that proof against the retained stopped handoff. Use
the isolated verifier for these sets. An archive may contain an enabled
control row, so applying its dump directly to a serving database is outside
this procedure.

After both verifications succeed, the scheduler restores the API, any
captured simulation worker and the observer. The original healthy Daily
writers are resumed last, after a readback of the original live mode and
epoch. A second readback follows their health checks. Unknown history,
orphaned admissions or a changed source fail the attempt. For a verified
configured OFF Paper account, the same scheduler instead selects the
[configured OFF archive and recovery procedure](owner-beta-paper.md#daily-backup-before-paper-activation).

A failed attempt retains the original claim and progress for attended recovery.
Failure after active drain begins attempts to turn Daily OFF and stop only
the original Daily cohort. A failed or interrupted cleanup leaves the state
unresolved. The next timer firing cannot start another attempt while the
record remains unresolved. For this profile,
`preupgrade-simulation-backup.py --apply --step recover --backup-profile
daily-simulation` with the original pins only verifies the operator-recovered
cohort. It starts no process and never enables Daily. A manually recovered
epoch that has advanced remains a new epoch and cannot count as continuity
evidence for the original one. Configured OFF recovery additionally requires
fresh proof of the original consent and source reservation before acknowledgment.

## Preactivation checkpoint with independently preserved dates

The Owner adopted this separate pre-upgrade route on 2026-10-29 for the existing
Daily DB first session2026-10-21 and installed configuration2026-10-22. Neither
date is repaired. Normal Daily backup still requires exact date equality.

The immutable maintenance package exposes `--operation preactivation-backup`
and `--operation preactivation-verify` directly through
`scripts/ops/lib/owner-beta-daily-backup.py`. Both require `--mode apply`,
`--install-root`, exact `--application-release` and `--config-file` bindings,
`--expected-db-first-session`, `--expected-config-first-session`, and
`--stopped-worker-from-commit`. The latter selects an independently trusted
installed manifest for an already stopped legacy worker; mutable container
labels alone cannot supply its identity. Plan and preflight remain non-mutating.

Execution requires schema62 with no R4 tables/history/config/floor/worker, Daily
OFF and activation_epoch0, no Daily runs/admissions/verified frontiers or other
committed Daily history, matching Owner/policy/trigger, and the exact two date
pins. All relevant workers must already be stopped with successful exits and
restart=no, and their generations are rechecked through publication. The
controller never calls disable, repair, enable or resume. Any changed source
or unconfirmed verifier cleanup rejects success. This is not a route for an
activated Daily cohort or a later simulation backup.

Use a separate private backup root and metrics path within it, the existing
shared backup/release locks, and the existing minimum free-space and ancestry
checks. Existing checkpoints are never automatically pruned. A checkpoint uses
`backup-preactivation-<timestamp>-<application-commit>`,
`LAGRANGE_PREACTIVATION_BACKUP_V1`, and encrypted state
`lagrange-preactivation-backup-state-v1`. Its `date_binding` records the DB and
configuration dates independently. Normal Daily verification rejects this
format. Full PostgreSQL dump equality, exact archived file bytes/metadata and
the restored config's hash/date are verified in the existing disposable,
networkless PostgreSQL restore path before publication. A later explicit
preactivation-verify repeats the isolated restore while the original source
bindings still hold; it never restores over the live database.

This capture preserves the existing discrepancy as recovery evidence. It does
not authorize Daily activation, choose a new first session, or establish
post-upgrade simulation backup/rollback or Owner acceptance.


### R4 capture while Daily remains unactivated with preserved dates

When R4 is configured but the separately adopted inactive Daily contract still
has two preserved dates, use `inactive-simulation-backup` and
`inactive-simulation-verify` on the exact pinned maintenance entrypoint. Supply
both `--expected-db-first-session` and `--expected-config-first-session` and the
exact `--stopped-worker-from-commit`; never change DB/config dates to pass the
normal Daily guard. These explicit operations require the normal release and
backup locks, fully bound simulation config/receipt/manifest, a separate backup
root and metrics path, Daily OFF/epoch0/no history, and an already stopped,
owned Daily cohort. Every Python controller dependency except the distinct
backup entrypoint must match the immutable application. The maintenance package
itself remains fully hash-verified against its exact source commit.

The capture fences the actual v1 API and drains the exact simulation worker,
checks settlement, and keeps source Daily untouched. It archives the full
Daily/simulation profile, full PG dump, reader floor/history and actual approved
input. The distinct `LAGRANGE_INACTIVE_DAILY_SIMULATION_BACKUP_V1` format binds
both dates and original config hash and checks both Daily and simulation audits
on a networkless restored DB before publication. Explicit verify repeats that
restore while services remain stopped. Normal Daily/simulation verifiers reject
this state/format; it cannot enable or reconcile Daily. Failure never resumes
services, repairs source control, prunes old checkpoints or publishes an
unverified set. Source and isolated tests do not constitute an actual completed
production backup; recover its real operation and cleanup evidence separately.


### Initial OFF bridge observer receipt

A first OFF bridge can be current before its configured successor exists. Use
the hash-pinned maintenance installer's explicit `install-service-status.py
--maintenance-off` only with the actual installed bridge env: quotes OFF and
Owner-beta access, price input, Daily and equity signals all `disabled`. The
existing owner-only observer visibility, transport, project, exact current
manifest, lease, unit integrity and Paper guards remain. Default installation
still rejects disabled Owner-beta access. This flag changes observer binding,
not application admission; it never edits env, enables the KIS timer or starts
Research/Daily. Prepare the bridge's exact KIS units through
`install-kis-daily.sh --install-disabled`, preserving reviewed runner flags.
Only the status observation timer may be enabled by the observer installer.
After configured activation use the normal installer without this flag.


For the separately bound inactive-Daily maintenance verifier, the complete
historical input tree may contain both the fixed approved V3 candidate and the
already approved V2 subtree under `kis-historical-price-only-beta/v2/`.
Retain both in the `base` and `simulation_input` aliases and require identical
metadata and bytes in those aliases. The finite extension accepts only the
existing embedded V2 registry hash, its exact candidate and canonical manifest,
and every bars byte/hash/size and protected mode. Unknown siblings still fail
closed; never delete or omit historical input to satisfy the V3-only verifier.
Normal simulation verification and the normal Daily date guard are unchanged.
A maintenance source check does not prove an actual capture or isolated restore.


### R4 inactive Daily snapshot: retained stopped handoff (2026-10-29)

현행 application `312f4c8401e7922063561381045f2568641008bf`용 별도 maintenance `43958cd94487f1ed3bc0665c0ade6c316e5af744`는 전체 CI40781769180·설치·preflight를 통과했다. 도구 manifest는 `sha256:c28a7c97913661f80228c75c8fcdafc6c9da53b8e66b3f95261cfd5f03a8b624`, 보호된 config는 `/etc/lagrange/release-manifests/r4-312f4c8/inactive-simulation-backup-43958cd.conf`다. DB2026-10-21/config2026-10-22를 독립 보존하며 정상 Daily guard를 대체하지 않는다. 기존 승인 V2 sibling과 V3 전체 입력·같은 두 alias를 누락 없이 검증한다. 미승인 sibling은 계속 거절한다.

`inactive-simulation-verify`는 같은 current commit의 protected `switched` handoff를 읽어 기존 C4의 전체 source/target manifest·config·receipt·API image pin과 START_PENDING 부재를 검증한다. 실제 API/worker stopped generation과 DB settlement를 검증 전후 다시 확인하며 journal은 변경하거나 소비하지 않는다. 일반 no-pending guard를 끄거나 record를 지워 진입하지 않는다. 정상 release/simulation 시작만 명시적 복귀를 담당한다.

2026-10-29 실제 encrypted post-R4 capture와 첫 isolated PG restore는 PASS다. 보정 전 독립 verify는 pending 충돌로 거절됐고, 보정 후 독립 verify는 Owner 야간 시한 때문에 NOT RUN이다. 기존 완료 집합과 두 실패 기록을 보존한다. 다음 Owner 실행 지시에서 새 시간 한도·private 출력·fresh 세대 증거로 기존 집합의 독립 복원을 실제 검증한 뒤 정상 복귀한다. 과거03/04 감독 스크립트의 만료 시각을 수정해 재사용하지 않는다. 이 별도 snapshot은 자동 Daily 백업 활성화나 fstab 영속 storage 설정을 뜻하지 않는다.


2026-10-29 후속 실제 검증: Owner의 재개 지시로 새05 control/새 generation에서439의 정상 `inactive-simulation-verify`를 실행해 PASS했다. actual network-none PG verifier의 읽기 전용 root·UID999:999·권한 제거·자원 제한을 직접 관측했고, 기존 capture의 첫 restore와 합쳐 실제 복원2회다. 이후 별도 정상 release/simulation 시작·원래 manual reader 정책·fresh observer·healthy/API200·7개 이력/두 날짜 동일·pending/verifier 부재를 확인했다. 원03/04 helper는 미실행 상태로 보존하며, 이전 NOT RUN은 야간 cutoff 시점의 역사다. 실제05 근거는 G3 검토 기록과 root `owner-resume-20261029-01` 출력이다. human Owner 사용 확인은 여전히 별도다.


2026-10-29 최종 인수: 실제05 독립 복원·정상 복귀 뒤 Owner가 안내된 두 비용 프로필 표의 정상 표시를 보고해 R4/R4-06을 DONE으로 닫았다. 운영 대상 application312/maintenance439와 실제 CI·복원·복귀·Owner receipt는 G3 검토 기록에 연결돼 있다. 이전의 Owner OPEN/NOT RUN 표시는 해당 시점의 역사로 보존한다. R5 Paper나 기존 비활성 수집/운영 경로의 자동 활성화는 수행하지 않았다.

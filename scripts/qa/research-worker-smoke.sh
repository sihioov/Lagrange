#!/usr/bin/env bash
# Static and functional smoke test for the research-worker Compose service.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
compose_file="$root/deploy/compose/compose.yml"
dockerfile="$root/data-pipelines/collectors/Dockerfile"
candidate_dockerfile="$root/crates/job-queue/Dockerfile"
dockerignore="$root/.dockerignore"
gitattributes="$root/.gitattributes"
schema_sql="$root/deploy/compose/research-schema-check.sql"
retained_overlay="$root/deploy/compose/compose.retained-eod-publication.yml"
secret_example="$root/deploy/secrets/db_research_password.example"
read_only_fsync_probe="$root/scripts/qa/read-only-fsync.rs"
static_only="${LAGRANGE_RESEARCH_SMOKE_STATIC_ONLY:-0}"
raw_init_only=0
self_test=0
# Compose production requires this immutable build input. Static/self-test
# fixtures use a deterministic placeholder only when the caller did not
# provide one; this does not relax the production Compose contract.
static_commit="${LAGRANGE_CODE_COMMIT:-0123456789abcdef0123456789abcdef01234567}"
export LAGRANGE_CODE_COMMIT="$static_commit"
# Keep disposable smoke builds within the host's one-service-at-a-time budget.
export COMPOSE_PARALLEL_LIMIT=1
export CARGO_BUILD_JOBS=2
export RESEARCH_APP_ENV=qa
export CANDIDATE_APP_ENV=qa
export RESEARCH_FETCH_MODE=synthetic
export RESEARCH_CANDIDATE_ENABLED=true
export RESEARCH_ENTITLEMENT_REFERENCE="${RESEARCH_ENTITLEMENT_REFERENCE:-REPLACE_WITH_EXACT_CONTRACT_REFERENCE}"
# Compose also resolves the fixed-equity Raw profile during semantic static
# validation. Supply a deterministic non-secret fixture hash only for QA when
# the caller has not provided an active contract hash.
export RESEARCH_ENTITLEMENT_SHA256="${RESEARCH_ENTITLEMENT_SHA256:-0000000000000000000000000000000000000000000000000000000000000000}"
# The functional smoke resolves the complete Compose model before it starts a
# service subset. Keep the profile-gated Stage5 range input required in
# Compose, while supplying a deterministic non-secret UUID for this QA run.
export RANGE_RAW_BATCH_ID="${RANGE_RAW_BATCH_ID:-00000000-0000-0000-0000-000000000001}"
# The research smoke resolves the complete production Compose model even
# though it starts only research services. Supply deterministic QA values for
# the independent backtest capacity/reconciler contract so interpolation
# remains fail-closed in production and reproducible here.
export BACKTEST_MIN_FREE_BYTES="${BACKTEST_MIN_FREE_BYTES:-1073741824}"
export BACKTEST_MAX_QUEUED_BACKTESTS="${BACKTEST_MAX_QUEUED_BACKTESTS:-1000}"
export BACKTEST_RECONCILE_GRACE_SECS="${BACKTEST_RECONCILE_GRACE_SECS:-900}"
export BACKTEST_RECONCILE_INTERVAL_SECS="${BACKTEST_RECONCILE_INTERVAL_SECS:-60}"

while [ "$#" -gt 0 ]; do
  case "$1" in
    --static-only) static_only=1; shift ;;
    --raw-init-ownership-only) raw_init_only=1; shift ;;
    --self-test) self_test=1; shift ;;
    *) echo "USAGE: $0 [--static-only] [--raw-init-ownership-only] [--self-test]" >&2; exit 2 ;;
  esac
done

fail() { echo "RESEARCH_WORKER_SMOKE: $*" >&2; exit 1; }
contains() { grep -Fq -- "$2" <<<"$1" || fail "$3 missing required value: $2"; }
retained_eod_publication_smoke="$(printenv LAGRANGE_RETAINED_EOD_PUBLICATION_SMOKE || true)"
[ -n "$retained_eod_publication_smoke" ] || retained_eod_publication_smoke=0
case "$retained_eod_publication_smoke" in
  0|1) ;;
  *) fail 'LAGRANGE_RETAINED_EOD_PUBLICATION_SMOKE must be 0 or 1' ;;
esac

validator_self_tests() (
  test_root="$(mktemp -d "$root/.research-validator.XXXXXX")"
  trap 'rm -rf -- "$test_root"' EXIT
  mkdir -p "$test_root/scripts/qa" "$test_root/deploy/compose" "$test_root/deploy/secrets" \
    "$test_root/data-pipelines/collectors" "$test_root/crates/job-queue"
  cp "$BASH_SOURCE" "$test_root/scripts/qa/research-worker-smoke.sh"
  cp "$read_only_fsync_probe" "$test_root/scripts/qa/read-only-fsync.rs"
  cp "$compose_file" "$test_root/deploy/compose/compose.yml"
  cp "$retained_overlay" "$test_root/deploy/compose/compose.retained-eod-publication.yml"
  cp "$dockerfile" "$test_root/data-pipelines/collectors/Dockerfile"
  cp "$candidate_dockerfile" "$test_root/crates/job-queue/Dockerfile"
  cp "$schema_sql" "$test_root/deploy/compose/research-schema-check.sql"
  if [ -f "$dockerignore" ]; then cp "$dockerignore" "$test_root/.dockerignore"; fi
  if [ -f "$gitattributes" ]; then cp "$gitattributes" "$test_root/.gitattributes"; fi
  cp "$root/deploy/secrets/.gitignore" "$root/deploy/secrets/README.md" "$secret_example" "$test_root/deploy/secrets/"
  git -C "$test_root" init -q
  git -C "$test_root" add -f -- deploy/secrets
  git -C "$test_root" config core.autocrlf true
  sed 's/\r$//; s/$/\r/' "$test_root/scripts/qa/research-worker-smoke.sh" >"$test_root/scripts/qa/research-worker-smoke.sh.crlf"
  mv "$test_root/scripts/qa/research-worker-smoke.sh.crlf" "$test_root/scripts/qa/research-worker-smoke.sh"
  git -C "$test_root" add -- .gitattributes scripts/qa/research-worker-smoke.sh
  git -C "$test_root" -c user.name=validator -c user.email=validator@example.invalid commit -q -m 'checkout fixture'
  rm "$test_root/scripts/qa/research-worker-smoke.sh"
  git -C "$test_root" checkout -q -- scripts/qa/research-worker-smoke.sh
  if grep -q $'\r' "$test_root/scripts/qa/research-worker-smoke.sh"; then fail '.gitattributes did not preserve LF under a simulated autocrlf checkout'; fi

  test_script="$test_root/scripts/qa/research-worker-smoke.sh"
  test_compose="$test_root/deploy/compose/compose.yml"
  test_dockerfile="$test_root/data-pipelines/collectors/Dockerfile"
  local baseline_output
  if ! baseline_output="$(bash "$test_script" --static-only 2>&1)"; then
    printf '%s\n' "$baseline_output" >&2
    fail 'self-test baseline fixture must pass'
  fi

  cp "$test_compose" "$test_compose.baseline"
  sed 's#${LAGRANGE_DATA_DIR:-../data}/raw:/data/raw#${LAGRANGE_DATA_DIR:-../data}/raw:/data/raw:ro#' "$test_compose.baseline" >"$test_compose"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted a read-only Raw mount'; fi
  cp "$test_compose.baseline" "$test_compose"

  sed 's/File::open(&path)/OpenOptions::new().write(true).open(&path)/' "$read_only_fsync_probe" >"$test_root/scripts/qa/read-only-fsync.rs"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted a write-opening Raw fsync probe'; fi
  cp "$read_only_fsync_probe" "$test_root/scripts/qa/read-only-fsync.rs"

  sed 's# -path "\$\$calendar_bootstrap" -prune -o##g' "$test_compose.baseline" >"$test_compose"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted an unpruned Raw init'; fi
  cp "$test_compose.baseline" "$test_compose"

  printf '%s\n' '!scripts/**' >>"$test_root/.dockerignore"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted the QA fsync probe in the worker build context'; fi
  cp "$dockerignore" "$test_root/.dockerignore"

  cp "$test_dockerfile" "$test_dockerfile.baseline"
  sed '/^COPY docs\/contracts\/owner-beta-paper-audit-projection-v1[.]json [.]\/docs\/contracts\/owner-beta-paper-audit-projection-v1[.]json$/d' \
    "$test_dockerfile.baseline" >"$test_dockerfile"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted a collector builder without the compile-time projection'; fi
  cp "$test_dockerfile.baseline" "$test_dockerfile"
  cp "$test_root/crates/job-queue/Dockerfile" "$test_root/crates/job-queue/Dockerfile.baseline"
  sed '/^COPY docs\/contracts\/owner-beta-paper-audit-projection-v1[.]json [.]\/docs\/contracts\/owner-beta-paper-audit-projection-v1[.]json$/d' \
    "$test_root/crates/job-queue/Dockerfile.baseline" >"$test_root/crates/job-queue/Dockerfile"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted a candidate builder without the compile-time projection'; fi
  cp "$test_root/crates/job-queue/Dockerfile.baseline" "$test_root/crates/job-queue/Dockerfile"

  sed '/^!docs\/contracts\/owner-beta-paper-audit-projection-v1[.]json$/d' "$dockerignore" >"$test_root/.dockerignore"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted a missing projection context exception'; fi
  for missing_docs_reexclude in 'docs/*' 'docs/contracts/*'; do
    awk -v missing="$missing_docs_reexclude" '$0 != missing { print }' \
      "$dockerignore" >"$test_root/.dockerignore"
    if bash "$test_script" --static-only >/dev/null 2>&1; then fail "validator accepted a missing parent re-exclusion: $missing_docs_reexclude"; fi
  done
  for broad_docs_pattern in '!docs/**' '!docs/contracts/**'; do
    sed "s#^!docs/contracts/owner-beta-paper-audit-projection-v1[.]json\$#$broad_docs_pattern#" \
      "$dockerignore" >"$test_root/.dockerignore"
    if bash "$test_script" --static-only >/dev/null 2>&1; then fail "validator accepted broad docs context admission: $broad_docs_pattern"; fi
  done
  cp "$dockerignore" "$test_root/.dockerignore"

  sed 's#find /data/raw -xdev -path "\$\$calendar_bootstrap" -prune -o -path "\$\$action_supply" -prune -o -type d#find -L /data/raw -type l#g' "$test_compose.baseline" >"$test_compose"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted a symlink-following Raw init'; fi
  cp "$test_compose.baseline" "$test_compose"

  cp "$test_root/deploy/compose/research-schema-check.sql" "$test_root/deploy/compose/research-schema-check.sql.baseline"
  sed 's/has_sequence_privilege/has_sequence_permission/' "$test_root/deploy/compose/research-schema-check.sql.baseline" >"$test_root/deploy/compose/research-schema-check.sql"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted a weakened schema gate'; fi
  cp "$test_root/deploy/compose/research-schema-check.sql.baseline" "$test_root/deploy/compose/research-schema-check.sql"

  printf '%s\n' 'scripts/qa/*.sh text eol=crlf' >"$test_root/.gitattributes"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted CRLF shell checkout semantics'; fi
  cp "$gitattributes" "$test_root/.gitattributes"

  for mutation in DB_USER entrypoint healthcheck raw-init-caps schema-user schema-caps; do
    case "$mutation" in
      DB_USER) sed 's/^      DB_USER: research_writer$/      # DB_USER: research_writer/' "$test_compose.baseline" >"$test_compose" ;;
      entrypoint) sed 's|^    entrypoint: \["/usr/local/bin/research-worker"\]$|    # entrypoint: ["/usr/local/bin/research-worker"]|' "$test_compose.baseline" >"$test_compose" ;;
      healthcheck) sed 's|^      test: \["CMD", "/usr/local/bin/research-worker", "healthcheck"\]$|      # test: ["CMD", "/usr/local/bin/research-worker", "healthcheck"]|' "$test_compose.baseline" >"$test_compose" ;;
      raw-init-caps) sed '0,/^      - DAC_OVERRIDE$/s//      - SETUID/' "$test_compose.baseline" >"$test_compose" ;;
      schema-user) sed 's/^    user: "999:999"$/    user: "0:0"/' "$test_compose.baseline" >"$test_compose" ;;
      schema-caps) awk '/^      - ALL$/ { count++; if (count == 2) sub(/ALL/, "CHOWN") } { print }' "$test_compose.baseline" >"$test_compose" ;;
    esac
    if bash "$test_script" --static-only >/dev/null 2>&1; then fail "validator accepted commented-out $mutation"; fi
  done
  cp "$test_compose.baseline" "$test_compose"
  cp "$test_dockerfile" "$test_dockerfile.baseline"
  sed 's/^ARG RUST_ARTIFACT_SOURCE=source-builder$/ARG RUST_ARTIFACT_SOURCE=unapproved:latest/' "$test_dockerfile.baseline" >"$test_dockerfile"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted an external default artifact source'; fi
  sed 's/^FROM ${RUST_ARTIFACT_SOURCE} AS builder$/FROM alpine:latest AS builder/' "$test_dockerfile.baseline" >"$test_dockerfile"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted an external builder selector'; fi
  sed 's/^FROM alpine:3\.21@sha256:[0-9a-f]* AS verified-artifacts$/FROM alpine:latest AS verified-artifacts/' "$test_dockerfile.baseline" >"$test_dockerfile"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted an unpinned artifact verification stage'; fi
  { cat "$test_dockerfile.baseline"; printf '\nFROM alpine:latest AS unexpected\n'; } >"$test_dockerfile"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted an additional external stage'; fi
  awk '!changed && /^FROM / { sub(/^FROM /, "from "); changed=1 } { print }' "$test_dockerfile.baseline" >"$test_dockerfile"
  bash "$test_script" --static-only >/dev/null 2>&1 || fail 'validator rejected a lowercase digest-pinned FROM'
  awk '!changed && /^from[[:space:]]+rust:1\.97\.1-alpine@sha256:[0-9a-f]{64}/ { sub(/@sha256:[0-9a-f]{64}/, ""); changed=1 } { print }' "$test_dockerfile" >"$test_dockerfile.unpinned"
  mv "$test_dockerfile.unpinned" "$test_dockerfile"
  if bash "$test_script" --static-only >/dev/null 2>&1; then fail 'validator accepted a lowercase unpinned FROM'; fi
  echo 'RESEARCH_WORKER_SMOKE: validator self-test PASS'
)

if [ "$self_test" -eq 1 ]; then
  validator_self_tests
  exit 0
fi

[ -f "$compose_file" ] || fail "missing Compose file: $compose_file"
command -v python3 >/dev/null 2>&1 || fail 'python3 is required for semantic Compose validation'

compose_config_json() {
  local active_profile=${1:-}
  local compose_arg
  local -a compose_files=(-f "$compose_file")
  local -a compose_windows_args=()
  export COMPOSE_PROFILES="$active_profile"
  if [ "$active_profile" = retained-eod-publisher ]; then
    compose_files+=(-f "$root/deploy/compose/compose.retained-eod-publication.yml")
  fi
  if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    # Static and functional smoke coverage is an explicit QA fixture run;
    # production Compose itself requires RESEARCH_APP_ENV from the operator.
    LAGRANGE_CODE_COMMIT="$static_commit" \
    RANGE_RAW_BATCH_ID="$RANGE_RAW_BATCH_ID" \
    RESEARCH_APP_ENV=qa \
    RESEARCH_FETCH_MODE=synthetic \
      docker compose "${compose_files[@]}" config --format json
  elif command -v powershell.exe >/dev/null 2>&1 && command -v wslpath >/dev/null 2>&1; then
    for compose_arg in "${compose_files[@]}"; do
      if [ "$compose_arg" = -f ]; then
        compose_windows_args+=(-f)
      else
        compose_windows_args+=("'$(wslpath -w "$compose_arg")'")
      fi
    done
    LAGRANGE_CODE_COMMIT="$static_commit" RANGE_RAW_BATCH_ID="$RANGE_RAW_BATCH_ID" RESEARCH_APP_ENV=qa RESEARCH_FETCH_MODE=synthetic \
      powershell.exe -NoProfile -NonInteractive -Command "& docker compose ${compose_windows_args[*]} config --format json"
  else
    fail 'Docker Compose CLI is required for semantic static validation'
  fi
}

validate_compose() (
  compose_json="$(mktemp "${TMPDIR:-/tmp}/lagrange-compose.XXXXXX.json")"
  publisher_json="$(mktemp "${TMPDIR:-/tmp}/lagrange-compose-publisher.XXXXXX.json")"
  trap 'rm -f -- "$compose_json" "$publisher_json"' EXIT
  compose_config_json >"$compose_json" || fail 'docker compose config failed during static validation'
  compose_config_json retained-eod-publisher >"$publisher_json" || \
    fail 'docker compose config failed with the retained publisher profile'
  python3 - "$compose_json" "$publisher_json" "$root" <<'PY'
import json
import os
import pathlib
import re
import sys

def require(condition, message):
    if not condition:
        raise SystemExit(f"RESEARCH_WORKER_SMOKE: {message}")

with open(sys.argv[1], encoding="utf-8") as stream:
    model = json.load(stream)
with open(sys.argv[2], encoding="utf-8") as stream:
    publisher_model = json.load(stream)
def normalized_path(value):
    text = str(value).replace("\\", "/")
    if re.match(r"^[A-Za-z]:/", text):
        text = f"/mnt/{text[0].lower()}/{text[3:]}"
    return pathlib.Path(text).resolve()

root = normalized_path(sys.argv[3])
services = model.get("services", {})
publisher_services = publisher_model.get("services", {})
for name in ("research-worker", "research-raw-init", "research-schema-check"):
    require(name in services, f"Compose service is missing: {name}")
require("research-retained-eod-publisher" not in services,
        "retained EOD publisher must be absent from the default service set")
require("research-publication-db" not in services["postgres"].get("networks", {}),
        "default PostgreSQL service must not join the retained EOD network")
require("research-retained-eod-publisher" in publisher_services,
        "retained EOD publisher profile did not include its one-shot service")

worker = services["research-worker"]
build = worker.get("build") or {}
require(normalized_path(build.get("context", "")) == root, "research-worker build context does not resolve to the repository root")
require(build.get("dockerfile") == "data-pipelines/collectors/Dockerfile", "research-worker Dockerfile is incorrect")
require(worker.get("entrypoint") == ["/usr/local/bin/research-worker"], "research-worker entrypoint is incorrect")
expected_env = {
    "APP_ENV": "qa", "RESEARCH_FETCH_MODE": "synthetic",
    "RESEARCH_RUN_AT_KST": "16:30", "RESEARCH_MAX_PUBLICATION_AGE_SECS": "345600",
    "RESEARCH_ATTEMPT_TIMEOUT_SECS": "900",
    "RESEARCH_CANDIDATE_ENABLED": "true",
    "RESEARCH_RAW_ROOT": "/data", "RESEARCH_CURATED_ROOT": "/data",
    "RESEARCH_ENTITLEMENT_REFERENCE": "REPLACE_WITH_EXACT_CONTRACT_REFERENCE",
    "DB_HOST": "postgres", "DB_PORT": "5432",
    "DB_NAME": "lagrange", "DB_USER": "research_writer",
    "DB_PASSWORD_FILE": "/run/secrets/db_research_password",
    "KIS_APP_KEY_FILE": "/run/secrets/kis_app_key",
    "KIS_APP_SECRET_FILE": "/run/secrets/kis_app_secret",
}
environment = worker.get("environment") or {}
for key, value in expected_env.items():
    require(environment.get(key) == value, f"research-worker environment is incorrect: {key}")
worker_secrets = {item.get("source") for item in worker.get("secrets", [])}
require({"research_db_research_password", "research_kis_app_key", "research_kis_app_secret"}.issubset(worker_secrets), "research-worker secrets are incomplete")
require((worker.get("healthcheck") or {}).get("test") == ["CMD", "/usr/local/bin/research-worker", "healthcheck"], "research-worker healthcheck is incorrect")
require(worker.get("stop_grace_period") in ("16m0s", "16m"), "research-worker stop grace must exceed its 15 minute attempt bound")
for dependency, condition in {
    "postgres": "service_healthy",
    "research-raw-init": "service_completed_successfully",
    "research-schema-check": "service_completed_successfully",
}.items():
    require((worker.get("depends_on", {}).get(dependency) or {}).get("condition") == condition, f"research-worker dependency is incorrect: {dependency}")

volumes = worker.get("volumes", [])
raw = [volume for volume in volumes if volume.get("target") == "/data/raw"]
curated = [volume for volume in volumes if volume.get("target") == "/data/curated"]
require(len(raw) == 1 and raw[0].get("type") == "bind" and not raw[0].get("read_only", False), "research-worker must have exactly one read/write bind targeting /data/raw")
require(len(curated) == 1 and curated[0].get("type") == "bind" and not curated[0].get("read_only", False), "research-worker must have exactly one read/write bind targeting /data/curated")
for volume in volumes:
    target = volume.get("target", "")
    require(not (target.startswith("/data/") and target not in ("/data/raw", "/data/curated") and not volume.get("read_only", False)), f"research-worker has an unexpected nested writable data mount: {target}")

raw_init = services["research-raw-init"]
alpine = "alpine@sha256:48b0309ca019d89d40f670aa1bc06e426dc0931948452e8491e3d65087abc07d"
init_raw = [volume for volume in raw_init.get("volumes", []) if volume.get("target") == "/data/raw"]
init_curated = [volume for volume in raw_init.get("volumes", []) if volume.get("target") == "/data/curated"]
require(raw_init.get("image") == alpine and raw_init.get("user") == "0:0" and raw_init.get("read_only") is True, "research-raw-init identity/root filesystem is incorrect")
require(raw_init.get("network_mode") == "none" and raw_init.get("restart") == "no" and "secrets" not in raw_init and "networks" not in raw_init, "research-raw-init isolation is incorrect")
require(raw_init.get("cap_drop") == ["ALL"] and sorted(raw_init.get("cap_add", [])) == ["CHOWN", "DAC_OVERRIDE", "FOWNER"], "research-raw-init capability contract is incorrect")
require("no-new-privileges:true" in raw_init.get("security_opt", []), "research-raw-init no-new-privileges contract is missing")
require(len(init_raw) == 1 and not init_raw[0].get("read_only", False) and init_raw[0].get("source") == raw[0].get("source"), "research-raw-init Raw mount is incorrect")
require(len(init_curated) == 1 and not init_curated[0].get("read_only", False) and init_curated[0].get("source") == curated[0].get("source"), "research-raw-init Curated mount is incorrect")
init_command = " ".join(raw_init.get("command", [])).replace("$$", "$")
require('find /data/raw -xdev -path "$calendar_bootstrap" -prune -o -path "$action_supply" -prune -o -type d' in init_command and 'find /data/raw -xdev -path "$calendar_bootstrap" -prune -o -path "$action_supply" -prune -o -type f' in init_command, "research-raw-init must recurse without crossing filesystems and prune both private claim stores")
require("find /data/curated -xdev -type d" in init_command and "find /data/curated -xdev -type f" in init_command, "research-raw-init must prepare Curated without crossing filesystems")
require("manifest.jsonl" in init_command and "commit.lock" in init_command, "research-raw-init mutable-file contract is missing")
for child in (
    "provider=kis-normalized", "provider=kis-calendar-normalized",
):
    require(f"ensure_raw_child /data/raw '{child}'" in init_command,
            f"research-raw-init does not provision normalized Raw scope: {child}")
    require(f"ensure_raw_child /data/raw/manifests '{child}'" in init_command,
            f"research-raw-init does not provision normalized manifest scope: {child}")
require("calendar_bootstrap=/data/raw/.calendar-bootstrap" in init_command and "action_supply=/data/raw/.r2-action-supply" in init_command and init_command.count("validate_claims") >= 3, "research-raw-init claim preservation fence is missing")
require("10001:10001:700" in init_command and "10001:10001:600:1" in init_command, "research-raw-init calendar ownership/mode contract is missing")
require("chown 10001:10001" in init_command and all(mode in init_command for mode in ("chmod 0750", "chmod 0640", "chmod 0440")), "research-raw-init ownership/mode contract is missing")
require(not re.search(r"(^|\s)find\s+-L(\s|$)", init_command) and "-type l" not in init_command, "research-raw-init must never follow or mutate symlinks")

schema = services["research-schema-check"]
postgres = "postgres@sha256:3a82e1f56c8f0f5616a11103ac3d47e632c3938698946a7ad26da0df1334744a"
schema_secrets = {item.get("source") for item in schema.get("secrets", [])}
schema_volumes = [volume for volume in schema.get("volumes", []) if volume.get("target") == "/opt/lagrange/research-schema-check.sql"]
require(schema.get("image") == postgres and schema.get("read_only") is True and schema.get("restart") == "no", "research-schema-check runtime contract is incorrect")
require(schema.get("user") == "999:999" and "ALL" in schema.get("cap_drop", []) and "no-new-privileges:true" in schema.get("security_opt", []), "research-schema-check user/capability contract is incorrect")
require((schema.get("depends_on", {}).get("postgres") or {}).get("condition") == "service_healthy" and schema_secrets == {"schema_check_postgres_password"}, "research-schema-check dependency/secret is incorrect")
require(len(schema_volumes) == 1 and schema_volumes[0].get("read_only") is True, "research-schema-check SQL mount is incorrect")
schema_command = "\n".join(schema.get("command", []))
require("/opt/lagrange/research-schema-check.sql" in schema_command, "research-schema-check command does not execute tracked SQL")

publisher = publisher_services["research-retained-eod-publisher"]
publisher_image = f"lagrange-station-research-worker:{os.environ.get('LAGRANGE_CODE_COMMIT', '')}"
require(publisher.get("profiles") == ["retained-eod-publisher"],
        "retained EOD publisher profile is incorrect")
require(publisher.get("image") == publisher_image and
        publisher.get("entrypoint") == ["/usr/local/bin/research-worker"],
        "retained EOD publisher image/entrypoint is not pinned to research-worker")
require(publisher.get("user") == "10001:10001" and publisher.get("read_only") is True and
        publisher.get("restart") == "no" and "ALL" in publisher.get("cap_drop", []) and
        "no-new-privileges:true" in publisher.get("security_opt", []),
        "retained EOD publisher runtime isolation is incorrect")
publisher_env = publisher.get("environment") or {}
forbidden_env = {key for key in publisher_env if key.startswith("KIS_") or "ACCOUNT" in key}
require(not forbidden_env and publisher_env.get("DB_USER") == "research_writer" and
        publisher_env.get("DB_PASSWORD_FILE") == "/run/secrets/db_research_password" and
        publisher_env.get("DB_HOST") == "postgres" and
        publisher_env.get("RESEARCH_CANDIDATE_ENABLED") in (False, "false"),
        "retained EOD publisher credential/environment scope is incorrect")
publisher_secrets = {item.get("source") for item in publisher.get("secrets", [])}
require(publisher_secrets == {"research_db_research_password"},
        "retained EOD publisher must receive only the research DB credential")
publisher_networks = publisher.get("networks", [])
require(set(publisher_networks) == {"research-publication-db"},
        "retained EOD publisher must use only the dedicated publication network")
network = publisher_model.get("networks", {}).get("research-publication-db", {})
require(network.get("internal") is True, "retained EOD publication network must be internal")
require("research-publication-db" not in services["postgres"].get("networks", {}) and
        "research-publication-db" in publisher_services["postgres"].get("networks", {}),
        "PostgreSQL must join the isolated publisher network only in the opt-in Compose model")
require((publisher.get("depends_on") or {}) == {},
        "retained EOD publisher must not auto-start dependencies")
publisher_volumes = publisher.get("volumes", [])
volume_by_target = {volume.get("target"): volume for volume in publisher_volumes}
require(set(volume_by_target) == {
    "/data/raw", "/data/raw/provider=kis-normalized",
    "/data/raw/manifests/provider=kis-normalized",
    "/data/raw/provider=kis-calendar-normalized",
    "/data/raw/manifests/provider=kis-calendar-normalized",
}, "retained EOD publisher Raw mount set is broader than required")
raw_root = volume_by_target["/data/raw"]
require(raw_root.get("read_only") is True and
        volume_by_target["/data/raw/provider=kis-normalized"].get("read_only") is not True and
        volume_by_target["/data/raw/manifests/provider=kis-normalized"].get("read_only") is not True,
        "provider-wire Raw must be read-only and only normalized Raw trees writable")
expected_sources = {
    "/data/raw/provider=kis-normalized": pathlib.Path(raw_root["source"]) / "provider=kis-normalized",
    "/data/raw/manifests/provider=kis-normalized": pathlib.Path(raw_root["source"]) / "manifests/provider=kis-normalized",
    "/data/raw/provider=kis-calendar-normalized": pathlib.Path(raw_root["source"]) / "provider=kis-calendar-normalized",
    "/data/raw/manifests/provider=kis-calendar-normalized": pathlib.Path(raw_root["source"]) / "manifests/provider=kis-calendar-normalized",
}
for target, expected_source in expected_sources.items():
    mount = volume_by_target[target]
    require(normalized_path(mount["source"]) == normalized_path(expected_source),
            f"retained EOD writable mount does not match its normalized subtree: {target}")
require("/data/curated" not in volume_by_target and
        all((volume.get("bind") or {}).get("create_host_path") is False for volume in publisher_volumes),
        "retained EOD publisher must not mount Curated or create bind sources")
require("research-publication-db" in publisher_model["services"]["postgres"].get("networks", {}),
        "opt-in PostgreSQL service must join the publisher network")
for identity in ("api_db_app_password", "recommendation_db_worker_password", "api_db_audit_password", "research_db_research_password"):
    require(identity in model.get("secrets", {}), f"Compose secret identity is missing: {identity}")
resolved = json.dumps(model)
require(not re.search(r"\blagrange_(app|worker)\b", resolved), "legacy Compose DB role spelling remains")
PY
)
validate_compose

[ -f "$dockerfile" ] || fail "missing worker Dockerfile: $dockerfile"
[ -f "$candidate_dockerfile" ] || fail "missing candidate Dockerfile: $candidate_dockerfile"
[ -f "$dockerignore" ] || fail "missing Docker build-context policy: $dockerignore"
[ -f "$schema_sql" ] || fail "missing tracked schema gate: $schema_sql"
[ -f "$gitattributes" ] || fail "missing .gitattributes"
[ -f "$read_only_fsync_probe" ] || fail "missing read-only fsync probe: $read_only_fsync_probe"
[ -f "$secret_example" ] || fail "missing research DB secret example: $secret_example"
probe_text="$(<"$read_only_fsync_probe")"
contains "$probe_text" 'File::open(&path)' 'read-only fsync probe'
contains "$probe_text" 'file.sync_all()' 'read-only fsync probe'
if printf '%s\n' "$probe_text" | grep -Eq 'OpenOptions|\.write[[:space:]]*\('; then fail 'read-only fsync probe must not request write access'; fi
docker_text="$(<"$dockerfile")"
# The selector references the two declared build stages. Every external base
# still has its exact approved digest, including artifact verification.
python3 - "$dockerfile" <<'PY' || fail 'Dockerfile has an unapproved base image or artifact-stage binding'
import pathlib, re, sys

text = pathlib.Path(sys.argv[1]).read_text()
rust = "rust:1.97.1-alpine@sha256:3c38f3f82c2f3d73da3b38e18d279393a04cb43ddded0e35088a8c3324d40900"
alpine = "alpine:3.21@sha256:48b0309ca019d89d40f670aa1bc06e426dc0931948452e8491e3d65087abc07d"
stages = []
for line in text.splitlines():
    if re.match(r"^FROM\s", line, re.I):
        parts = line.split()
        parts[0] = parts[0].upper()
        if len(parts) == 4:
            parts[2] = parts[2].upper()
        stages.append(parts)
expected = [
    ["FROM", rust, "AS", "source-builder"],
    ["FROM", alpine, "AS", "verified-artifacts"],
    ["FROM", "${RUST_ARTIFACT_SOURCE}", "AS", "builder"],
    ["FROM", alpine],
]
if stages != expected:
    raise SystemExit("collector-stage-binding-invalid")
defaults = re.findall(r"^ARG\s+RUST_ARTIFACT_SOURCE(?:=(\S+))?\s*$", text, re.M | re.I)
if defaults != ["source-builder", ""]:
    raise SystemExit("collector-source-default-invalid")
PY
contains "$docker_text" 'cargo build --locked --release --package collectors --bin research-worker' 'Dockerfile'
contains "$docker_text" 'cargo build --locked --release --package collectors --bin kis-historical-price-beta-approval-check' 'Dockerfile'
contains "$docker_text" 'cargo build --locked --release --package collectors --bin kis-historical-price-v3-artifact' 'Dockerfile'
contains "$docker_text" 'COPY --from=builder /build/target/release/kis-historical-price-beta-approval-check /usr/local/bin/kis-historical-price-beta-approval-check' 'Dockerfile'
contains "$docker_text" 'COPY --from=builder /build/target/release/kis-historical-price-v3-artifact /usr/local/bin/kis-historical-price-v3-artifact' 'Dockerfile'
contains "$docker_text" 'ENTRYPOINT ["/usr/local/bin/research-worker"]' 'Dockerfile'
contains "$docker_text" 'COPY configs/evidence/kis-historical-price-only-beta-approved-artifacts.json ./configs/evidence/kis-historical-price-only-beta-approved-artifacts.json' 'Dockerfile'
contains "$docker_text" 'COPY configs/evidence/kis-historical-price-only-v3-approved-artifacts.json ./configs/evidence/kis-historical-price-only-v3-approved-artifacts.json' 'Dockerfile'
for build_dockerfile in "$dockerfile" "$candidate_dockerfile"; do
  build_text="$(<"$build_dockerfile")"
  for embedded_copy in \
    'COPY configs/evidence/kis-range-canonical-approved-manifests.json ./configs/evidence/kis-range-canonical-approved-manifests.json' \
    'COPY docs/contracts/owner-beta-paper-audit-projection-v1.json ./docs/contracts/owner-beta-paper-audit-projection-v1.json' \
    'COPY data/calendars/xkrx/calendar.json ./data/calendars/xkrx/calendar.json' \
    'COPY data/calendars/xkrx/manifest.json ./data/calendars/xkrx/manifest.json' \
    'COPY data/calendars/xkrx/overrides.json ./data/calendars/xkrx/overrides.json'; do
    contains "$build_text" "$embedded_copy" "${build_dockerfile#$root/}"
  done
done

for pattern in '**' '!docs/' '!docs/contracts/' '!docs/contracts/owner-beta-paper-audit-projection-v1.json' '!Cargo.toml' '!Cargo.lock' '!rust-toolchain.toml' '!crates/**' '!data-pipelines/collectors/**' '!apps/api-server/auth/**' '!configs/evidence/kis-historical-price-only-beta-approved-artifacts.json' '!configs/evidence/kis-historical-price-only-v3-approved-artifacts.json' '!tests/integration/migration-contract/**' '!tests/fixtures/kr-etf/contract/**' '**/target/**' '**/.git/**' '**/.worktrees/**' '**/.env.*' '**/credentials/**' '**/secrets/**' '**/raw/**' '**/*.pem' '**/*.key' '**/*.p12' '**/*.pfx'; do
  grep -Fxq -- "$pattern" "$dockerignore" || fail "Docker build-context policy is missing: $pattern"
done
expected_docs_policy="$(printf '%s\n' '!docs/' 'docs/*' '!docs/contracts/' 'docs/contracts/*' '!docs/contracts/owner-beta-paper-audit-projection-v1.json')"
actual_docs_policy="$(grep -E '^(docs/|!docs(/|$))' "$dockerignore" || true)"
[ "$actual_docs_policy" = "$expected_docs_policy" ] \
  || fail 'Docker build-context policy must re-exclude docs descendants before admitting only the projection'
if grep -Eq '^!scripts(/|$)' "$dockerignore"; then fail 'QA fsync probe must remain outside the worker build context'; fi
grep -Eq '^scripts/qa/\*\.sh[[:space:]]+text[[:space:]]+eol=lf[[:space:]]*$' "$gitattributes" || fail 'scripts/qa shell scripts must be forced to LF by .gitattributes'
schema_text="$(<"$schema_sql")"
for token in _sqlx_migrations 'version IN (22, 23, 24, 25, 33, 34, 35, 42, 45, 46, 47)' convalidated \
  pg_get_constraintdef format_type attnotnull attidentity pg_get_expr storage_path EXCEPT \
  data_batches_source_file_uq trading_calendar_versions_source_lookup_idx \
  indisunique indisvalid indisready indislive relrowsecurity research_writer candidate_universe_registry \
  rolcanlogin rolsuper rolbypassrls rolcreatedb rolcreaterole pg_auth_members \
  pg_policy polcmd polpermissive trading_calendar_versions_append_only \
  tgenabled tgtype prosecdef pg_get_functiondef regexp_replace actual_function expected_function \
  role_table_grants has_schema_privilege \
  has_table_privilege has_sequence_privilege lock_recommendation_source_pins \
  resolve_candidate_contract_entitlement register_candidate_source_dataset \
  register_candidate_instrument publish_candidate_price_publication \
  price_dataset_entitlement_is_valid resolve_price_dataset_entitlement \
  revalidate_candidate_price_raw_batch candidate_price_revalidation_events \
  rights_first_date rights_last_date candidate_raw_rights_window_default \
  candidate_dataset_versions_select_research_writer MAINTAIN; do
  contains "$schema_text" "$token" 'research-schema-check SQL'
done

git_ls_files() {
  if git -C "$root" rev-parse --git-dir >/dev/null 2>&1; then
    git -C "$root" ls-files -- deploy/secrets
    return
  fi
  [ -f "$root/.git" ] || return 1
  local git_dir
  git_dir="$(sed -n 's/^gitdir: //p' "$root/.git")"
  if command -v wslpath >/dev/null 2>&1; then
    git_dir="$(wslpath -u "$git_dir")"
  elif command -v cygpath >/dev/null 2>&1; then
    git_dir="$(cygpath -u "$git_dir")"
  fi
  git --git-dir="$git_dir" --work-tree="$root" ls-files -- deploy/secrets
}
tracked_secrets="$(git_ls_files)" || fail 'git ls-files failed while checking secrets'
while IFS= read -r path; do
  [ -n "$path" ] || continue
  name="${path##*/}"
  case "$name" in
    README.md|.gitignore|*.example|provision-runtime-secrets.sh|runtime-static-check.sh) ;;
    *) fail "real secret-like file is tracked: $path" ;;
  esac
done <<<"$tracked_secrets"
echo 'RESEARCH_WORKER_SMOKE: static PASS'

if [ "$static_only" = 1 ]; then
  echo 'RESEARCH_WORKER_SMOKE: functional SKIPPED (explicit static-only request)'
  exit 0
fi

command -v docker >/dev/null 2>&1 || fail 'Docker is required for the functional phase; use --static-only only for an explicit static check'
docker info >/dev/null 2>&1 || fail 'Docker daemon is unavailable; use --static-only only for an explicit static check'
docker compose version >/dev/null 2>&1 || fail 'Docker Compose is unavailable'

hostpath() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }
dkr() { MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' docker "$@"; }
project="lagrange-research-smoke-$$-$(date +%s)"
temp_root="$(mktemp -d "${TMPDIR:-/tmp}/${project}.XXXXXX")"
smoke_started=$SECONDS
raw_root="$temp_root/data"
candidate_smoke_bundle="$temp_root/candidate-contract"
eod_smoke_bundle="$temp_root/eod-contract"
runtime_secret_root="$temp_root/runtime-secrets"
postgres_secret="$runtime_secret_root/postgres/postgres_password"
schema_postgres_secret="$runtime_secret_root/research-schema-check/postgres_password"
research_secret="$runtime_secret_root/research-worker/db_research_password"
candidate_secret="$runtime_secret_root/candidate-runner/db_worker_password"
kis_app_key="$runtime_secret_root/research-worker/kis_app_key"
kis_app_secret="$runtime_secret_root/research-worker/kis_app_secret"
created=0
research_worker_cache_promoted=false
candidate_runner_cache_promoted=false
research_worker_cache_bytes=unavailable
candidate_runner_cache_bytes=unavailable
build_seconds=0
host_cargo_seconds=0
buildx_builder="${RESEARCH_SMOKE_BUILDER:-}"
hosted_build_cache=0
build_options=()
compose_override="$temp_root/build-cache.compose.json"
if [ "${GITHUB_ACTIONS:-}" = true ]; then
  [[ "$buildx_builder" =~ ^[A-Za-z0-9_.-]+$ ]] || fail 'hosted Buildx builder name is malformed'
  cache_root="${RUNNER_TEMP:?RUNNER_TEMP is required in hosted smoke}"
  cache_root="$cache_root/lagrange-smoke-build-cache"
  import_root="$cache_root/import"
  new_root="$cache_root/new"
  build_options=(--builder "$buildx_builder")
  if mkdir -p "$import_root/research-worker" "$import_root/candidate-runner" \
      "$new_root/research-worker" "$new_root/candidate-runner" \
      && chmod 700 "$cache_root" "$import_root" "$new_root"; then
    hosted_build_cache=1
  else
    echo 'RESEARCH_WORKER_SMOKE: local layer cache unavailable; real builds will run with the private builder' >&2
  fi
fi
rc() {
  if [ -f "$compose_override" ]; then
    dkr compose -p "$project" -f "$(hostpath "$compose_file")" -f "$(hostpath "$compose_override")" "$@"
  else
    dkr compose -p "$project" -f "$(hostpath "$compose_file")" "$@"
  fi
}
configure_service_build_cache() {
  [ "$hosted_build_cache" -eq 1 ] || return 0
  local service="$1" import_path="$import_root/$1" export_path="$new_root/$1"
  python3 - "$compose_override" "$service" "$import_path" "$export_path" <<'PY' || return 1
import json
import pathlib
import sys

override, service, imported, exported = sys.argv[1:]
import_path = pathlib.Path(imported)
valid_import = False
index = import_path / "index.json"
blobs = import_path / "blobs"
try:
    value = json.loads(index.read_text(encoding="utf-8"))
    valid_import = (
        index.is_file() and not index.is_symlink()
        and blobs.is_dir() and not blobs.is_symlink()
        and isinstance(value.get("manifests"), list) and bool(value["manifests"])
    )
except (OSError, UnicodeDecodeError, json.JSONDecodeError, AttributeError):
    valid_import = False
build = {"cache_to": [f"type=local,dest={exported},mode=max,ignore-error=true"]}
if valid_import:
    build["cache_from"] = [f"type=local,src={imported}"]
pathlib.Path(override).write_text(
    json.dumps({"services": {service: {"build": build}}}, sort_keys=True) + "\n",
    encoding="utf-8",
)
PY
  mkdir -p "$export_path"
}
promote_service_build_cache() {
  [ "$hosted_build_cache" -eq 1 ] || return 0
  local service="$1" export_path="$new_root/$1" import_path="$import_root/$1"
  if python3 - "$export_path" <<'PY'
import json
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
index = root / "index.json"
blobs = root / "blobs"
try:
    value = json.loads(index.read_text(encoding="utf-8"))
    okay = (
        index.is_file() and not index.is_symlink()
        and blobs.is_dir() and not blobs.is_symlink()
        and isinstance(value.get("manifests"), list) and bool(value["manifests"])
        and any(path.is_file() and not path.is_symlink() for path in blobs.rglob("*"))
    )
except (OSError, UnicodeDecodeError, json.JSONDecodeError, AttributeError):
    okay = False
raise SystemExit(0 if okay else 1)
PY
  then
    # Only this job's restored service directory is replaced, after the real
    # build and new export succeed. Merging stores would retain stale blobs
    # across source revisions; remote immutable caches and builders are untouched.
    if ! rm -rf -- "$import_path" || ! mv -- "$export_path" "$import_path"; then
      echo "RESEARCH_WORKER_SMOKE: $service cache promotion failed; completed real build remains valid" >&2
      return 0
    fi
    local size
    if ! size="$(python3 - "$import_path" <<'PY'
import pathlib
import sys
root = pathlib.Path(sys.argv[1])
print(sum(path.stat().st_size for path in root.rglob("*") if path.is_file() and not path.is_symlink()))
PY
)"; then size=unavailable; fi
    case "$service" in
      research-worker) research_worker_cache_promoted=true; research_worker_cache_bytes="$size" ;;
      candidate-runner) candidate_runner_cache_promoted=true; candidate_runner_cache_bytes="$size" ;;
    esac
  else
    echo "RESEARCH_WORKER_SMOKE: $service cache export unavailable; continuing with the completed real build" >&2
  fi
}
build_service_image() {
  [ "$#" -eq 1 ] || return 2
  local service="$1"
  case "$service" in research-worker|candidate-runner) ;; *) return 2 ;; esac
  if [ "$hosted_build_cache" -ne 1 ] || [ ! -f "$compose_override" ]; then
    rc build "${build_options[@]}" "$service"
    return $?
  fi
  local bake_file="$temp_root/build-$service.bake.json"
  local import_path="$import_root/$service" export_path="$new_root/$service" read_import
  (umask 077; rc build --print "$service" >"$bake_file") || return $?
  read_import="$(python3 - "$bake_file" "$compose_override" "$service" "$import_path" "$export_path" <<'PY'
import json
import pathlib
import sys

printed, override, service, imported, exported = sys.argv[1:]
class Rejected(Exception):
    pass

def require(condition, code):
    if not condition:
        raise Rejected(code)
def unique(pairs):
    value = {}
    for key, item in pairs:
        require(key not in value, "duplicate-key")
        value[key] = item
    return value
def read(path):
    path = pathlib.Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 262144, "definition-file")
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
def cache(value):
    if isinstance(value, dict):
        return {key: str(item).lower() if type(item) is bool else item for key, item in value.items()}
    require(isinstance(value, str), "cache-entry")
    pairs = [item.split("=", 1) for item in value.split(",")]
    require(all(len(pair) == 2 for pair in pairs), "cache-attributes")
    return unique(pairs)
try:
    for path in (imported, exported):
        require(pathlib.Path(path).is_absolute() and not any(c in path for c in "*?[],\n\r"), "cache-path")
    definition = read(printed)
    require(set(definition) == {"group", "target"}, "definition-fields")
    require(definition["group"] == {"default": {"targets": [service]}}, "default-group")
    # Compose may print these unselected database dependencies even without
    # --with-dependencies. They must never enter the executed Bake graph.
    targets = definition["target"]
    require(isinstance(targets, dict) and service in targets and
            set(targets) <= {service, "db-migrate", "db-role-bootstrap"}, "target-set")
    target = definition["target"][service]
    allowed = {"context", "dockerfile", "target", "args", "tags", "labels", "platforms", "pull", "no-cache", "cache-from", "cache-to", "output"}
    require(isinstance(target, dict) and set(target) <= allowed, "target-fields")
    require(isinstance(target.get("context"), str) and pathlib.Path(target["context"]).is_absolute(), "target-context")
    require(isinstance(target.get("dockerfile"), str) and bool(target["dockerfile"]), "target-dockerfile")
    require(isinstance(target.get("tags"), list) and bool(target["tags"]) and all(isinstance(tag, str) and tag for tag in target["tags"]), "target-tags")
    for field in ("args", "labels"):
        values = target.get(field, {})
        require(isinstance(values, dict) and all(isinstance(key, str) and isinstance(value, (str, type(None))) for key, value in values.items()), "target-mapping")
    for field in ("pull", "no-cache"):
        require(field not in target or type(target[field]) is bool, "target-flag")
    require("target" not in target or isinstance(target["target"], str) and not target["target"].startswith("target:"), "target-stage")
    require("platforms" not in target or isinstance(target["platforms"], list) and all(isinstance(value, str) for value in target["platforms"]), "target-platforms")
    # Compose 2.38 emits explicit load/push flags; newer Compose omits them.
    # Admit only these exact local-engine forms, never arbitrary attributes.
    require(target.get("output", []) in (
        [], ["type=docker"], [{"type": "docker"}],
        ["type=docker,load=true,push=false"],
    ), "target-output")
    generated = read(override)
    require(set(generated) == {"services"} and set(generated["services"]) == {service}, "override-service")
    build = generated["services"][service]["build"]
    require(set(build) in ({"cache_to"}, {"cache_to", "cache_from"}), "override-fields")
    expected_to = {"type": "local", "dest": exported, "mode": "max", "ignore-error": "true"}
    require([cache(item) for item in build["cache_to"]] == [expected_to], "override-export")
    require([cache(item) for item in target.get("cache-to", [])] == [expected_to], "target-export")
    expected_from = [{"type": "local", "src": imported}] if "cache_from" in build else []
    require([cache(item) for item in build.get("cache_from", [])] == expected_from, "override-import")
    require([cache(item) for item in target.get("cache-from", [])] == expected_from, "target-import")
    definition["target"] = {service: target}
    pathlib.Path(printed).write_text(json.dumps(definition) + "\n", encoding="utf-8")
    print("1" if expected_from else "0")
except Rejected as error:
    # Only fixed codes supplied above can reach this branch; never echo input.
    print(f"RESEARCH_WORKER_SMOKE: printed Bake definition rejected [{error}]", file=sys.stderr)
    raise SystemExit(2)
except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
    print("RESEARCH_WORKER_SMOKE: printed Bake definition rejected [parse-or-type]", file=sys.stderr)
    raise SystemExit(2)
PY
)" || return $?
  local grants=(--allow "fs.write=$export_path")
  if [ "$read_import" = 1 ]; then grants+=(--allow "fs.read=$import_path"); fi
  dkr buildx bake --builder "$buildx_builder" --file "$bake_file" --load "${grants[@]}" "$service"
}
context_audit_tag="${project}-context-audit"
context_audit_created=0
cleanup_command() {
  local step="$1" command_exit=0
  shift
  "$@" >/dev/null 2>&1 || command_exit=$?
  printf 'RESEARCH_WORKER_SMOKE: cleanup step=%s exit=%s\n' "$step" "$command_exit"
  return "$command_exit"
}
cleanup_absent() {
  local step="$1" remaining command_exit=0
  shift
  remaining="$("$@" 2>/dev/null)" || command_exit=$?
  if [ "$command_exit" -ne 0 ]; then
    printf 'RESEARCH_WORKER_SMOKE: cleanup step=%s exit=%s remaining=UNKNOWN\n' "$step" "$command_exit"
    return 1
  fi
  if [ -n "$remaining" ]; then
    printf 'RESEARCH_WORKER_SMOKE: cleanup step=%s exit=0 remaining=PRESENT\n' "$step"
    return 1
  fi
  printf 'RESEARCH_WORKER_SMOKE: cleanup step=%s exit=0 remaining=NONE\n' "$step"
}
cleanup() {
  local original_exit=$? cleanup_exit=0
  trap - EXIT
  local total_seconds test_seconds
  total_seconds=$((SECONDS - smoke_started))
  test_seconds=$((total_seconds - build_seconds - host_cargo_seconds))
  if [ "$test_seconds" -lt 0 ]; then test_seconds=0; fi
  if [ -n "${GITHUB_OUTPUT:-}" ]; then
    {
      printf 'research_worker_cache_promoted=%s\n' "$research_worker_cache_promoted"
      printf 'candidate_runner_cache_promoted=%s\n' "$candidate_runner_cache_promoted"
      printf 'research_worker_cache_bytes=%s\n' "$research_worker_cache_bytes"
      printf 'candidate_runner_cache_bytes=%s\n' "$candidate_runner_cache_bytes"
      printf 'build_seconds=%s\nhost_cargo_seconds=%s\ntest_seconds=%s\n' "$build_seconds" "$host_cargo_seconds" "$test_seconds"
    } >>"$GITHUB_OUTPUT" || echo 'RESEARCH_WORKER_SMOKE: timing outputs unavailable' >&2
  fi
  if [ "$created" -eq 1 ]; then
    cleanup_command stop-research rc stop research-worker || cleanup_exit=1
    cleanup_command empty-fixture-data rc run --rm --no-deps --entrypoint /bin/sh --user 0:0 research-raw-init \
      -ec 'for path in /data/raw /data/curated; do find "$path" -mindepth 1 -delete; done' || cleanup_exit=1
    cleanup_command compose-down rc down -v --remove-orphans --rmi local || cleanup_exit=1
    cleanup_absent project-containers dkr ps -aq --filter "label=com.docker.compose.project=$project" || cleanup_exit=1
    cleanup_absent project-volumes dkr volume ls -q --filter "label=com.docker.compose.project=$project" || cleanup_exit=1
    cleanup_absent project-networks dkr network ls -q --filter "label=com.docker.compose.project=$project" || cleanup_exit=1
  fi
  if [ "$context_audit_created" -eq 1 ]; then
    cleanup_command context-image dkr image rm -f "$context_audit_tag" || cleanup_exit=1
    cleanup_absent context-image-absence dkr image ls -q --filter "reference=$context_audit_tag" || cleanup_exit=1
  fi
  cleanup_command temporary-directory rm -rf -- "$temp_root" || cleanup_exit=1
  printf 'RESEARCH_WORKER_SMOKE: cleanup original_exit=%s cleanup_exit=%s\n' "$original_exit" "$cleanup_exit"
  if [ "$original_exit" -eq 0 ]; then exit "$cleanup_exit"; fi
  exit "$original_exit"
}
trap cleanup EXIT
if [ "${GITHUB_ACTIONS:-}" = true ]; then
  dkr buildx inspect "$buildx_builder" --bootstrap >/dev/null \
    || fail 'private hosted Buildx builder is unavailable'
fi

raw_init_ownership_probe() (
  alpine='alpine@sha256:48b0309ca019d89d40f670aa1bc06e426dc0931948452e8491e3d65087abc07d'
  rust_image='rust:1.97.1-alpine@sha256:3c38f3f82c2f3d73da3b38e18d279393a04cb43ddded0e35088a8c3324d40900'
  probe_id="${project}-raw-init"
  raw_volume="${probe_id}-raw"
  curated_volume="${probe_id}-curated"
  outside_volume="${probe_id}-outside"
  binary_volume="${probe_id}-binary"
  cargo_home_volume="${probe_id}-cargo-home"
  cargo_target_volume="${probe_id}-cargo-target"
  probe_cleanup() {
    local original_exit=$? cleanup_exit=0
    trap - EXIT
    cleanup_command raw-probe-volumes dkr volume rm -f "$raw_volume" "$curated_volume" "$outside_volume" \
      "$binary_volume" "$cargo_home_volume" "$cargo_target_volume" || cleanup_exit=1
    printf 'RESEARCH_WORKER_SMOKE: raw-probe cleanup original_exit=%s cleanup_exit=%s\n' "$original_exit" "$cleanup_exit"
    if [ "$original_exit" -eq 0 ]; then exit "$cleanup_exit"; fi
    exit "$original_exit"
  }
  trap probe_cleanup EXIT
  dkr volume create "$raw_volume" >/dev/null || fail 'Raw init probe volume creation failed'
  dkr volume create "$curated_volume" >/dev/null || fail 'Raw init Curated volume creation failed'
  dkr volume create "$outside_volume" >/dev/null || fail 'Raw init outside volume creation failed'
  dkr volume create "$binary_volume" >/dev/null || fail 'Raw init fsync-probe volume creation failed'
  dkr volume create "$cargo_home_volume" >/dev/null || fail 'Raw init Cargo cache volume creation failed'
  dkr volume create "$cargo_target_volume" >/dev/null || fail 'Raw init Cargo target volume creation failed'
  dkr run --rm --network none --user 0:0 -v "${raw_volume}:/data/raw" -v "${outside_volume}:/outside" "$alpine" /bin/sh -ec '
    mkdir -p /data/raw/manifests/provider=krx/market=kr /data/raw/provider=krx/market=kr/date=2020-01-31/batch=fixture
    printf "{}\n" > /data/raw/manifests/provider=krx/market=kr/manifest.jsonl
    : > /data/raw/manifests/provider=krx/market=kr/commit.lock
    printf evidence > /data/raw/provider=krx/market=kr/date=2020-01-31/batch=fixture/eod.json
    chown -R 12345:12345 /data/raw
    find /data/raw -type d -exec chmod 0700 {} +
    chmod 0600 /data/raw/manifests/provider=krx/market=kr/manifest.jsonl /data/raw/manifests/provider=krx/market=kr/commit.lock /data/raw/provider=krx/market=kr/date=2020-01-31/batch=fixture/eod.json
    printf outside > /outside/sentinel
    chown 12345:12345 /outside/sentinel
    chmod 0600 /outside/sentinel
    ln -s /outside /data/raw/outside-link
  ' >/dev/null || fail 'Raw init ownership fixture setup failed'
  init_command="$(rc config --format json | python3 -c 'import json,sys; value=json.load(sys.stdin)["services"]["research-raw-init"]["command"]; print("\n".join(value) if isinstance(value,list) else value)')" || fail 'Raw init command extraction failed'
  # `docker compose config` keeps Compose's $$ escape in its JSON. The direct
  # disposable invocation below must execute the resulting container shell
  # command, so remove only that interpolation escape before passing it to sh.
  init_command="${init_command//\$\$/\$}"
  # This preparation container may reach the Rust registry. It receives only
  # the read-only checkout and its private cache volume: no credentials, Raw,
  # or Curated mounts. The later compiler runs without network access.
  dkr run --rm --network bridge --user 0:0 --cap-drop ALL --security-opt no-new-privileges:true \
    -v "$(hostpath "$root"):/source:ro" -v "${cargo_home_volume}:/usr/local/cargo" \
    "$rust_image" /bin/sh -ec '
      cd /source/scripts/qa/calendar-lock-probe
      CARGO_BUILD_JOBS=2 cargo fetch --locked --manifest-path Cargo.toml
    ' >/dev/null || fail 'calendar probe locked dependency preparation failed'
  (
    flock -x 9
    dkr run --rm --network none --user 0:0 --cap-drop ALL --security-opt no-new-privileges:true \
      -v "$(hostpath "$root"):/source:ro" -v "${cargo_home_volume}:/usr/local/cargo" \
      -v "${cargo_target_volume}:/target" -v "${binary_volume}:/probe" \
      -e CARGO_TARGET_DIR=/target "$rust_image" /bin/sh -ec '
        CARGO_BUILD_JOBS=2 cargo build --locked --offline \
          --manifest-path /source/scripts/qa/calendar-lock-probe/Cargo.toml
        cp /target/debug/calendar-lock-probe /probe/calendar-lock
      ' \
  ) 9>/tmp/lagrange-kis-live-cargo.lock || fail 'actual CalendarDayLock harness build failed'
  dkr run --rm --network none --user 0:0 --cap-drop ALL --cap-add DAC_OVERRIDE --cap-add FOWNER --security-opt no-new-privileges:true -v "${raw_volume}:/data/raw" -v "${binary_volume}:/probe:ro" "$alpine" /probe/calendar-lock create /data/raw 2026-09-19 \
    >/dev/null || fail 'actual CalendarDayLock fixture creation failed'
  dkr run --rm --network none --user 0:0 --cap-drop ALL --cap-add CHOWN --cap-add FOWNER --cap-add DAC_OVERRIDE --security-opt no-new-privileges:true -v "${raw_volume}:/data/raw" -v "${outside_volume}:/outside" "$alpine" /bin/sh -ec '
    chown 10001:10001 /data/raw/.calendar-bootstrap /data/raw/.calendar-bootstrap/calendar.lock /data/raw/.calendar-bootstrap/2026-09-19.json
    cp /data/raw/.calendar-bootstrap/2026-09-19.json /outside/calendar-claim.json
    mkdir -m 0700 /data/raw/.r2-action-supply
    touch /data/raw/.r2-action-supply/supply.lock
    printf fixture > /data/raw/.r2-action-supply/2026-09-19.json
    chmod 0600 /data/raw/.r2-action-supply/*
    chown 10001:10001 /data/raw/.r2-action-supply /data/raw/.r2-action-supply/*
  ' >/dev/null || fail 'calendar fixture ownership setup failed'
  calendar_snapshot() {
    dkr run --rm --network none --user 0:0 --cap-drop ALL --cap-add DAC_OVERRIDE --security-opt no-new-privileges:true -v "${raw_volume}:/data/raw:ro" -v "${outside_volume}:/outside:ro" "$alpine" /bin/sh -ec '
      directory=/data/raw/.calendar-bootstrap
      lock=$directory/calendar.lock
      claim=$directory/2026-09-19.json
      stat -c "%n|%u:%g:%a:%h:%i:%s" "$directory" "$lock" "$claim"
      sha256sum "$lock" "$claim"
      stat -c "%n|%u:%g:%a:%h:%i:%s" /data/raw/.r2-action-supply /data/raw/.r2-action-supply/*
      sha256sum /data/raw/.r2-action-supply/*
    '
  }
  run_calendar_init() {
    dkr run --rm --network none --user 0:0 --read-only --tmpfs /tmp --cap-drop ALL --cap-add CHOWN --cap-add FOWNER --cap-add DAC_OVERRIDE --security-opt no-new-privileges:true \
      -v "${raw_volume}:/data/raw" -v "${curated_volume}:/data/curated" "$alpine" /bin/sh -ec "$init_command"
  }
  acquire_calendar() {
    dkr run --rm --network none --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges:true \
      -v "${raw_volume}:/data/raw" -v "${binary_volume}:/probe:ro" "$alpine" /probe/calendar-lock acquire /data/raw 2026-09-19
  }
  calendar_before="$temp_root/raw-init-calendar-before"
  calendar_after="$temp_root/raw-init-calendar-after"
  calendar_snapshot >"$calendar_before" || fail 'calendar fixture baseline snapshot failed'
  run_calendar_init >/dev/null || fail 'recursive Raw init probe failed'
  calendar_snapshot >"$calendar_after" || fail 'calendar fixture post-init snapshot failed'
  cmp -- "$calendar_before" "$calendar_after" || fail 'Raw init changed valid calendar metadata or bytes'
  [ "$(acquire_calendar)" = 'ACQUIRE_OK' ] || fail 'actual CalendarDayLock did not acquire after Raw init'
  run_calendar_init >/dev/null || fail 'idempotent Raw init probe failed'
  calendar_snapshot >"$calendar_after" || fail 'calendar fixture idempotent snapshot failed'
  cmp -- "$calendar_before" "$calendar_after" || fail 'idempotent Raw init changed valid calendar metadata or bytes'
  [ "$(acquire_calendar)" = 'ACQUIRE_OK' ] || fail 'actual CalendarDayLock did not acquire after idempotent Raw init'

  expect_calendar_rejection() {
    reason="$1"
    if run_calendar_init >/dev/null 2>&1; then
      fail "Raw init accepted unsafe calendar fixture: $reason"
    fi
  }
  assert_calendar_rejection_preserved() {
    reason="$1"
    before="$temp_root/raw-init-calendar-negative-before"
    after="$temp_root/raw-init-calendar-negative-after"
    calendar_snapshot >"$before" || fail "calendar negative snapshot failed before $reason"
    expect_calendar_rejection "$reason"
    calendar_snapshot >"$after" || fail "calendar negative snapshot failed after $reason"
    cmp -- "$before" "$after" || fail "Raw init normalized unsafe calendar fixture: $reason"
  }
  mutate_calendar() {
    dkr run --rm --network none --user 0:0 --cap-drop ALL --cap-add CHOWN --cap-add FOWNER --cap-add DAC_OVERRIDE --security-opt no-new-privileges:true -v "${raw_volume}:/data/raw" -v "${outside_volume}:/outside" "$alpine" /bin/sh -ec "$1"
  }
  mutate_calendar 'chmod 0440 /data/raw/.r2-action-supply/2026-09-19.json'
  assert_calendar_rejection_preserved 'wrong action supplier claim mode'
  mutate_calendar 'chmod 0600 /data/raw/.r2-action-supply/2026-09-19.json'
  mutate_calendar 'chmod 0750 /data/raw/.calendar-bootstrap'
  assert_calendar_rejection_preserved 'wrong directory mode'
  mutate_calendar 'chmod 0700 /data/raw/.calendar-bootstrap'
  mutate_calendar 'chmod 0440 /data/raw/.calendar-bootstrap/2026-09-19.json'
  assert_calendar_rejection_preserved 'wrong claim mode'
  mutate_calendar 'chmod 0600 /data/raw/.calendar-bootstrap/2026-09-19.json'
  mutate_calendar 'chown 12345:12345 /data/raw/.calendar-bootstrap'
  assert_calendar_rejection_preserved 'wrong directory owner'
  mutate_calendar 'chown 10001:10001 /data/raw/.calendar-bootstrap'
  mutate_calendar 'chown 12345:12345 /data/raw/.calendar-bootstrap/2026-09-19.json'
  assert_calendar_rejection_preserved 'wrong claim owner'
  mutate_calendar 'chown 10001:10001 /data/raw/.calendar-bootstrap/2026-09-19.json'
  mutate_calendar 'rm /data/raw/.calendar-bootstrap/2026-09-19.json && ln -s /outside/sentinel /data/raw/.calendar-bootstrap/2026-09-19.json'
  assert_calendar_rejection_preserved 'claim symlink'
  mutate_calendar 'test -L /data/raw/.calendar-bootstrap/2026-09-19.json'
  mutate_calendar 'rm /data/raw/.calendar-bootstrap/2026-09-19.json && cp /outside/calendar-claim.json /data/raw/.calendar-bootstrap/2026-09-19.json && chown 10001:10001 /data/raw/.calendar-bootstrap/2026-09-19.json && chmod 0600 /data/raw/.calendar-bootstrap/2026-09-19.json'
  mutate_calendar 'ln /data/raw/.calendar-bootstrap/2026-09-19.json /data/raw/.calendar-bootstrap/2026-09-20.json'
  assert_calendar_rejection_preserved 'claim hardlink'
  mutate_calendar 'test "$(stat -c "%h" /data/raw/.calendar-bootstrap/2026-09-19.json)" = 2 && test "$(stat -c "%h" /data/raw/.calendar-bootstrap/2026-09-20.json)" = 2'
  mutate_calendar 'rm /data/raw/.calendar-bootstrap/2026-09-20.json'
  mutate_calendar 'printf unknown > /data/raw/.calendar-bootstrap/unexpected'
  assert_calendar_rejection_preserved 'unknown direct entry'
  mutate_calendar 'test -f /data/raw/.calendar-bootstrap/unexpected'
  mutate_calendar 'rm /data/raw/.calendar-bootstrap/unexpected && mkdir /data/raw/.calendar-bootstrap/nested'
  assert_calendar_rejection_preserved 'nested direct entry'
  mutate_calendar 'test -d /data/raw/.calendar-bootstrap/nested'
  mutate_calendar 'rmdir /data/raw/.calendar-bootstrap/nested'
  run_calendar_init >/dev/null || fail 'final valid Raw init probe failed'
  [ "$(acquire_calendar)" = 'ACQUIRE_OK' ] || fail 'actual CalendarDayLock did not reacquire after negative fixtures'
  mutate_calendar 'rm -rf /data/raw/.calendar-bootstrap'
  run_calendar_init >/dev/null || fail 'missing calendar subtree Raw init probe failed'
  mutate_calendar 'test ! -e /data/raw/.calendar-bootstrap && test ! -L /data/raw/.calendar-bootstrap'
  (
    flock -x 9
    dkr run --rm --network none --user 0:0 --cap-drop ALL --security-opt no-new-privileges:true -v "$(hostpath "$root"):/source:ro" -v "${binary_volume}:/probe" "$rust_image" rustc -O -o /probe/read-only-fsync /source/scripts/qa/read-only-fsync.rs
  ) 9>/tmp/lagrange-kis-live-cargo.lock || fail 'read-only fsync probe compilation failed'
  dkr run --rm --network none --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges:true -v "${raw_volume}:/data/raw" -v "${outside_volume}:/outside" -v "${binary_volume}:/probe:ro" "$alpine" /bin/sh -ec '
    evidence=/data/raw/provider=krx/market=kr/date=2020-01-31/batch=fixture/eod.json
    manifest=/data/raw/manifests/provider=krx/market=kr/manifest.jsonl
    lock=/data/raw/manifests/provider=krx/market=kr/commit.lock
    test "$(stat -c "%u:%g:%a" "$evidence")" = 10001:10001:440
    test "$(stat -c "%u:%g:%a" "$manifest")" = 10001:10001:640
    test "$(stat -c "%u:%g:%a" "$lock")" = 10001:10001:640
    /probe/read-only-fsync "$evidence"
    printf recovered >> /data/raw/manifests/provider=krx/market=kr/manifest.jsonl
    printf lock >> /data/raw/manifests/provider=krx/market=kr/commit.lock
  ' || fail 'UID 10001 cannot use existing Raw files'
  dkr run --rm --network none --user 0:0 -v "${outside_volume}:/outside" "$alpine" /bin/sh -ec '
    test "$(cat /outside/sentinel)" = outside
    test "$(stat -c "%u:%g:%a" /outside/sentinel)" = 12345:12345:600
  ' || fail 'Raw init changed the outside symlink target'
)

install -d -m 0700 \
  "$raw_root/raw" \
  "$runtime_secret_root/postgres" \
  "$runtime_secret_root/candidate-runner" \
  "$runtime_secret_root/research-schema-check" \
  "$runtime_secret_root/research-worker"
[ -d "$raw_root/raw" ] && [ -w "$raw_root/raw" ] || fail 'disposable Raw directory is not writable'
umask 077
if command -v openssl >/dev/null 2>&1; then
  openssl rand -base64 32 | tr -d '\r\n' >"$postgres_secret"
  openssl rand -base64 32 | tr -d '\r\n' >"$research_secret"
else
  head -c 32 /dev/urandom | base64 | tr -d '\r\n' >"$postgres_secret"
  head -c 32 /dev/urandom | base64 | tr -d '\r\n' >"$research_secret"
fi
cp -- "$postgres_secret" "$schema_postgres_secret"
cp -- "$research_secret" "$candidate_secret"
printf '%s' 'unused-in-synthetic-smoke' >"$kis_app_key"
printf '%s' 'unused-in-synthetic-smoke' >"$kis_app_secret"
find "$runtime_secret_root" -type f -exec chmod 0444 {} +

export LAGRANGE_RUNTIME_SECRET_DIR="$(hostpath "$runtime_secret_root")"
export LAGRANGE_DATA_DIR="$(hostpath "$raw_root")"
export LAGRANGE_PGDATA_VOLUME="${project}-pgdata"
export POSTGRES_USER=lagrange POSTGRES_DB=lagrange APP_ENV=qa RESEARCH_FETCH_MODE=synthetic
export RESEARCH_MAX_PUBLICATION_AGE_SECS=315576000
export RESEARCH_RUN_AT_KST="$(TZ=Asia/Seoul date -d '+12 hours' +%H:%M 2>/dev/null || TZ=Asia/Seoul date +%H:%M)"

raw_init_ownership_probe
if [ "$raw_init_only" -eq 1 ]; then
  echo 'RESEARCH_WORKER_SMOKE: raw-init ownership PASS'
  exit 0
fi
created=1
audit_root="$temp_root/context-audit"
audit_dockerfile="$temp_root/context-audit.Dockerfile"
install -d "$audit_root/target" "$audit_root/credentials" "$audit_root/secrets" "$audit_root/data/raw" \
  "$audit_root/crates/sentinel" "$audit_root/data-pipelines/collectors/sentinel" \
  "$audit_root/apps/api-server/auth/sentinel" "$audit_root/tests/fixtures/kr-etf/contract/sentinel" \
  "$audit_root/docs/contracts"
install -d "$audit_root/scripts/qa"
cp "$dockerignore" "$audit_root/.dockerignore"
cp "$root/docs/contracts/owner-beta-paper-audit-projection-v1.json" \
  "$audit_root/docs/contracts/owner-beta-paper-audit-projection-v1.json"
printf '%s\n' '[workspace]' >"$audit_root/Cargo.toml"
printf '%s' 'sentinel-not-a-secret' >"$audit_root/.env"
printf '%s' 'must-not-enter-context' >"$audit_root/target/sentinel"
printf '%s' 'must-not-enter-context' >"$audit_root/credentials/sentinel"
printf '%s' 'must-not-enter-context' >"$audit_root/secrets/sentinel"
printf '%s' 'must-not-enter-context' >"$audit_root/data/raw/sentinel"
printf '%s' 'must-not-enter-context' >"$audit_root/crates/sentinel/context.pem"
printf '%s' 'must-not-enter-context' >"$audit_root/data-pipelines/collectors/sentinel/context.key"
printf '%s' 'must-not-enter-context' >"$audit_root/apps/api-server/auth/sentinel/context.p12"
printf '%s' 'must-not-enter-context' >"$audit_root/tests/fixtures/kr-etf/contract/sentinel/context.pfx"
printf '%s' 'must-not-enter-context' >"$audit_root/docs/contracts/unrelated-sentinel.txt"
cp "$read_only_fsync_probe" "$audit_root/scripts/qa/read-only-fsync.rs"
cat >"$audit_dockerfile" <<'DOCKERFILE'
FROM alpine:3.21@sha256:48b0309ca019d89d40f670aa1bc06e426dc0931948452e8491e3d65087abc07d
COPY . /context
RUN test -f /context/Cargo.toml \
 && test -s /context/docs/contracts/owner-beta-paper-audit-projection-v1.json \
 && test ! -e /context/docs/contracts/unrelated-sentinel.txt \
 && test ! -e /context/.env \
 && test ! -e /context/target/sentinel \
 && test ! -e /context/credentials/sentinel \
 && test ! -e /context/secrets/sentinel \
 && test ! -e /context/data/raw/sentinel \
 && test ! -e /context/crates/sentinel/context.pem \
 && test ! -e /context/data-pipelines/collectors/sentinel/context.key \
 && test ! -e /context/apps/api-server/auth/sentinel/context.p12 \
 && test ! -e /context/tests/fixtures/kr-etf/contract/sentinel/context.pfx \
 && test ! -e /context/scripts/qa/read-only-fsync.rs
DOCKERFILE
dkr build --no-cache -q -t "$context_audit_tag" -f "$(hostpath "$audit_dockerfile")" "$(hostpath "$audit_root")" >/dev/null || fail 'Docker build-context sentinel audit failed'
context_audit_created=1
rc up -d --wait postgres >/dev/null || fail 'PostgreSQL did not become healthy'

research_password="$(<"$research_secret")"
escaped_password="${research_password//\'/\'\'}"
dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T postgres psql -X -q -v ON_ERROR_STOP=1 -U lagrange -d lagrange >/dev/null <<SQL
DO \$roles\$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'migration_owner') THEN CREATE ROLE migration_owner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '$escaped_password'; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app') THEN CREATE ROLE app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '$escaped_password'; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'worker') THEN CREATE ROLE worker LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '$escaped_password'; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'audit_writer') THEN CREATE ROLE audit_writer LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '$escaped_password'; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'research_writer') THEN CREATE ROLE research_writer LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '$escaped_password'; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'admin') THEN CREATE ROLE admin LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD '$escaped_password'; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'daily_input_admitter') THEN
    CREATE ROLE daily_input_admitter LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE
      NOREPLICATION NOBYPASSRLS PASSWORD '$escaped_password';
  END IF;
END
\$roles\$;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE lagrange
  TO migration_owner, app, worker, audit_writer, research_writer, admin, daily_input_admitter;
GRANT USAGE ON SCHEMA public
  TO migration_owner, app, worker, audit_writer, research_writer, admin, daily_input_admitter;
GRANT CREATE ON SCHEMA public TO migration_owner;
SQL
unset escaped_password

if rc run --rm --no-deps research-schema-check >/dev/null 2>&1; then
  fail 'research-schema-check accepted an unmigrated database'
fi
dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T \
  -e "PGPASSWORD=$research_password" postgres \
  psql -X -q -v ON_ERROR_STOP=1 -h 127.0.0.1 -U migration_owner -d lagrange >/dev/null <<'SQL'
CREATE TABLE _sqlx_migrations (
  version bigint PRIMARY KEY,
  description text NOT NULL,
  installed_on timestamptz NOT NULL DEFAULT now(),
  success boolean NOT NULL,
  checksum bytea NOT NULL,
  execution_time bigint NOT NULL
);
SQL

while IFS= read -r migration; do
  transaction_args=(-1)
  if grep -Eq '^-- no-transaction[[:space:]]*$' "$migration"; then transaction_args=(); fi
  dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T \
    -e "PGPASSWORD=$research_password" -e 'PGOPTIONS=-c lock_timeout=5s' postgres \
    psql -X -q -v ON_ERROR_STOP=1 "${transaction_args[@]}" \
      -h 127.0.0.1 -U migration_owner -d lagrange <"$migration" >/dev/null \
    || fail "migration failed: ${migration##*/}"
  migration_name="${migration##*/}"
  migration_base="${migration_name%.up.sql}"
  version=$((10#${migration_base:0:4}))
  description="${migration_base:5}"
  dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T \
    -e "PGPASSWORD=$research_password" postgres \
    psql -X -q -v ON_ERROR_STOP=1 -h 127.0.0.1 -U migration_owner -d lagrange \
    -c "INSERT INTO _sqlx_migrations(version, description, success, checksum, execution_time) VALUES ($version, '$description', true, decode(repeat('00', 32), 'hex'), 0)" </dev/null >/dev/null || fail "migration ledger insert failed: $migration_name"
done < <(find "$root/migrations" -maxdepth 1 -type f -name '*.up.sql' | sort)

ledger_state="$(
  dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T postgres \
    psql -X -qAt -v ON_ERROR_STOP=1 -U lagrange -d lagrange \
    -c "SELECT count(*) FILTER (WHERE version IN (22, 23, 24, 25, 33, 34, 35, 42, 45, 46, 47) AND success) FROM public._sqlx_migrations"
)" || fail 'migration ledger verification query failed'
if [ "$ledger_state" != "11" ]; then
  fail "migration ledger mismatch after applying migrations: $ledger_state"
fi

schema_gate_must_pass() {
  local schema_output
  if ! schema_output="$(rc run --rm --no-deps research-schema-check 2>&1)"; then
    printf '%s\n' "$schema_output" >&2
    fail "research-schema-check rejected $1"
  fi
}
schema_gate_must_fail() {
  if rc run --rm --no-deps research-schema-check >/dev/null 2>&1; then fail "research-schema-check accepted $1"; fi
}
psql_admin() {
  dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T postgres psql -X -q -v ON_ERROR_STOP=1 -U lagrange -d lagrange -c "$1" >/dev/null || fail "schema mutation command failed: $2"
}

schema_gate_must_pass 'the migrated database'
psql_admin 'ALTER TABLE data_batches DROP CONSTRAINT data_batches_fetch_mode_check; ALTER TABLE data_batches ADD CONSTRAINT data_batches_fetch_mode_check CHECK (true)' 'weaken publication CHECK'
schema_gate_must_fail 'a same-name weakened publication CHECK'
psql_admin "ALTER TABLE data_batches DROP CONSTRAINT data_batches_fetch_mode_check; ALTER TABLE data_batches ADD CONSTRAINT data_batches_fetch_mode_check CHECK (fetch_mode IS NULL OR fetch_mode IN ('synthetic', 'credentialed'))" 'restore publication CHECK'
schema_gate_must_pass 'the restored publication CHECK'
psql_admin 'ALTER TABLE data_batches DROP COLUMN storage_path' 'drop publication storage_path'
schema_gate_must_fail 'a dropped publication storage_path column'
psql_admin 'ALTER TABLE data_batches ADD COLUMN storage_path text NOT NULL' 'restore publication storage_path'
schema_gate_must_pass 'the restored publication storage_path column'
psql_admin 'DROP INDEX CONCURRENTLY data_batches_source_file_uq' 'drop source index'
psql_admin 'CREATE INDEX data_batches_source_file_uq ON data_batches (provider)' 'create drifted source index'
schema_gate_must_fail 'a drifted same-name index'
psql_admin 'DROP INDEX CONCURRENTLY data_batches_source_file_uq' 'drop drifted source index'
psql_admin 'CREATE UNIQUE INDEX CONCURRENTLY data_batches_source_file_uq ON data_batches (provider, market, source_batch_id, source_file_name) WHERE source_batch_id IS NOT NULL' 'restore source index'
schema_gate_must_pass 'the restored source index'
psql_admin 'DROP POLICY data_batches_insert_research_writer ON data_batches' 'drop research policy'
schema_gate_must_fail 'a missing research_writer policy'
psql_admin 'CREATE POLICY data_batches_insert_research_writer ON data_batches FOR INSERT TO research_writer WITH CHECK (true)' 'restore research policy'
schema_gate_must_pass 'the restored research_writer policy'
psql_admin 'ALTER TABLE trading_calendar_versions DISABLE TRIGGER trading_calendar_versions_append_only' 'disable append-only trigger'
schema_gate_must_fail 'a disabled append-only trigger'
psql_admin 'ALTER TABLE trading_calendar_versions ENABLE TRIGGER trading_calendar_versions_append_only' 'enable append-only trigger'
schema_gate_must_pass 'the restored append-only trigger'
psql_admin "CREATE OR REPLACE FUNCTION public.trading_calendar_versions_reject_mutation() RETURNS trigger LANGUAGE plpgsql AS \$fn\$ BEGIN IF false THEN RAISE EXCEPTION 'trading_calendar_versions is append-only: % is refused', TG_OP USING ERRCODE = '55000'; END IF; RETURN NULL; END \$fn\$" 'replace append-only function with message-preserving no-op'
schema_gate_must_fail 'a same-name message-preserving no-op append-only function'
psql_admin "CREATE OR REPLACE FUNCTION public.trading_calendar_versions_reject_mutation() RETURNS trigger LANGUAGE plpgsql AS \$fn\$ BEGIN RAISE EXCEPTION 'trading_calendar_versions is append-only: % is refused', TG_OP USING ERRCODE = '55000'; END \$fn\$" 'restore exact append-only function'
schema_gate_must_pass 'the restored exact append-only function'
psql_admin 'GRANT DELETE ON orders TO research_writer' 'grant forbidden order privilege'
schema_gate_must_fail 'a forbidden order-table grant'
psql_admin 'REVOKE DELETE ON orders FROM research_writer' 'revoke forbidden order privilege'
schema_gate_must_pass 'the restored least-privilege role'
psql_admin 'ALTER TABLE data_entitlements OWNER TO lagrange' 'drift entitlement table owner'
schema_gate_must_fail 'a source table owned outside migration_owner'
psql_admin 'ALTER TABLE data_entitlements OWNER TO migration_owner' 'restore entitlement table owner'
schema_gate_must_pass 'the restored source-table ownership'

# The production worker now requires one exact entitlement covering the EOD
# price pin, four common candidate sources, and both universe memberships. Seed
# that narrow synthetic contract
# in the disposable database; no production credential or licensed payload is
# involved.
dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T postgres \
  psql -X -q -v ON_ERROR_STOP=1 -v entitlement_ref="$RESEARCH_ENTITLEMENT_REFERENCE" \
  -U lagrange -d lagrange >/dev/null <<'SQL'
INSERT INTO data_entitlements (
  contract_document_sha256,
  contract_reference,
  status,
  covered_datasets,
  covered_uses,
  effective_from,
  effective_until,
  managed_by
)
VALUES (
  repeat('8', 64),
  :'entitlement_ref',
  'ACTIVE',
  '["krx_eod_bars","krx_investor_flows","krx_market_status","krx_fundamentals","krx_kospi200_membership","krx_kosdaq150_membership","krx_sector_classification"]'::jsonb,
  '["dataset","recommendation","candidate","backtest","paper_view"]'::jsonb,
  DATE '2019-01-01',
  DATE '2030-12-31',
  '00000000-0000-4000-8000-000000000042'::uuid
);
UPDATE candidate_scheduler_control
   SET active = true,
       required_fetch_mode = 'synthetic',
       updated_at = clock_timestamp()
 WHERE control_key = 'scheduler';
-- The committed scoring config is installed at migration time. Re-date only
-- this disposable historical QA fixture so its canonical cutoff remains
-- inside the 2020-01-31 bounded as-of window.
BEGIN;
SET LOCAL ROLE migration_owner;
UPDATE candidate_scoring_configs
   SET created_at = TIMESTAMPTZ '2020-01-31 07:00:00+00'
 WHERE version = 'candidate-score-v1';
COMMIT;
SQL

role_preflight="$(
  dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T \
    -e "PGPASSWORD=$research_password" postgres \
    psql -X -qAt -v ON_ERROR_STOP=1 -h 127.0.0.1 -U research_writer -d lagrange \
      2>/dev/null <<'SQL'
SELECT concat_ws(
  '|',
  current_user,
  session_user,
  pg_get_userbyid((
    SELECT relowner
      FROM pg_class
     WHERE oid = 'public.data_entitlements'::regclass
  )),
  pg_get_userbyid((
    SELECT proowner
      FROM pg_proc
     WHERE oid = 'public.resolve_candidate_contract_entitlement(text,date,date)'::regprocedure
  )),
  has_table_privilege(current_user, 'public.data_entitlements', 'SELECT')
);
SQL
)" || fail 'actual research_writer role preflight query failed'
[ "$role_preflight" = 'research_writer|research_writer|migration_owner|migration_owner|f' ] \
  || fail "actual research_writer ownership/privilege preflight drifted: $role_preflight"

if dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T \
  -e "PGPASSWORD=$research_password" postgres \
  psql -X -qAt -v ON_ERROR_STOP=1 -h 127.0.0.1 -U research_writer -d lagrange \
    -c 'SELECT id FROM public.data_entitlements LIMIT 1' >/dev/null 2>&1; then
  fail 'research_writer unexpectedly received direct data_entitlements SELECT'
fi

resolved_entitlement="$(
  dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T \
    -e "PGPASSWORD=$research_password" postgres \
    psql -X -qAt -v ON_ERROR_STOP=1 -h 127.0.0.1 -U research_writer -d lagrange \
      -v entitlement_ref="$RESEARCH_ENTITLEMENT_REFERENCE" 2>/dev/null <<'SQL'
SELECT public.resolve_candidate_contract_entitlement(
  :'entitlement_ref', DATE '2020-01-01', DATE '2020-01-31'
);
SQL
)" || fail 'research_writer definer could not resolve the exact entitlement'
[[ "$resolved_entitlement" =~ ^[0-9a-f-]{36}$ ]] \
  || fail 'research_writer definer returned an invalid entitlement id'

dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T \
  -e "PGPASSWORD=$research_password" postgres \
  psql -X -q -v ON_ERROR_STOP=1 -h 127.0.0.1 -U research_writer -d lagrange \
    -c "SELECT public.block_candidate_raw_batch_for_inactive_rights(
          '00000000-0000-4000-8000-000000004242'::uuid,'source',repeat('e',64),
          'synthetic','fixture://inactive-candidate-rights',DATE '2020-01-31',
          DATE '2020-01-01',DATE '2020-01-31')" >/dev/null \
  || fail 'research_writer block definer cannot read entitlement state safely'
blocked_probe="$(dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T postgres \
  psql -X -qAt -v ON_ERROR_STOP=1 -U lagrange -d lagrange \
    -c "SELECT state FROM candidate_raw_batch_publications WHERE batch_id='00000000-0000-4000-8000-000000004242'::uuid AND surface='source'")" \
    || fail 'candidate block definer probe query failed'
[ "$blocked_probe" = 'BLOCKED' ] || fail 'candidate block definer did not persist terminal evidence'
unset research_password

# Re-date the fabricated candidate fixture to the legacy EOD smoke session.
# This keeps the committed current-date fixture unchanged while making the
# Docker smoke prove the full EOD -> curation -> candidate publication path.
python3 - \
  "$root/tests/fixtures/kr-candidates/contract" "$candidate_smoke_bundle" \
  "$root/tests/fixtures/kr-etf/contract" "$eod_smoke_bundle" <<'PY'
import datetime
import json
import pathlib
import sys

source = pathlib.Path(sys.argv[1])
target = pathlib.Path(sys.argv[2])
target.mkdir(mode=0o700)
eod_source = pathlib.Path(sys.argv[3])
eod_target = pathlib.Path(sys.argv[4])
eod_target.mkdir(mode=0o700)
replacements = {
    "2026-08-14": "2020-01-31",
    "2026-08-10T00:00:00Z": "2020-01-30T00:00:00Z",
    "2026-08-10T00:05:00Z": "2020-01-30T00:05:00Z",
    "2026-01-01": "2019-01-01",
    "2026-06-30": "2019-12-31",
    "2026-06-01T00:00:00Z": "2020-01-01T00:00:00Z",
    "2026-06-01T00:05:00Z": "2020-01-01T00:05:00Z",
    "2026-06-12": "2020-01-02",
}


def rewrite(value):
    if isinstance(value, str):
        for old, new in replacements.items():
            value = value.replace(old, new)
        return value
    if isinstance(value, list):
        return [rewrite(item) for item in value]
    if isinstance(value, dict):
        return {key: rewrite(item) for key, item in value.items()}
    return value


for path in sorted(source.glob("*.json")):
    payload = rewrite(json.loads(path.read_text(encoding="utf-8")))
    output = target / path.name
    output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

# Health and scheduling require at least five compute-capable members with an
# exact 60-session price and FOREIGN/INSTITUTION flow history. Generate those
# records at the provider boundary instead of seeding curated/source rows with
# supervisor SQL.
symbols = [
    ("069500.KRX", "SYNTHETIC-KODEX200", "G25"),
    ("229200.KRX", "SYNTHETIC-KOSPI200", "G25"),
    ("005930.KRX", "SYNTHETIC-SAMSUNG", "G45"),
    ("000660.KRX", "SYNTHETIC-SKHYNIX", "G45"),
    ("035420.KRX", "SYNTHETIC-NAVER", "G50"),
    ("068270.KRX", "SYNTHETIC-CELLTRION", "G35"),
]
end = datetime.date(2020, 1, 31)
sessions = []
cursor = end
while len(sessions) < 60:
    if cursor.weekday() < 5:
        sessions.append(cursor)
    cursor -= datetime.timedelta(days=1)
sessions.reverse()

membership = json.loads((target / "index-membership-response.json").read_text())
membership["memberships"] = [
    {
        "index_id": universe,
        "instrument": symbol,
        "announced_at": "2019-10-01T00:00:00Z",
        "effective_from": "2019-10-15",
        "effective_until": None,
        "available_at": "2019-10-01T00:05:00Z",
        "source_revision": f"synthetic-{universe}-membership-r1",
    }
    for universe in ("kospi200", "kosdaq150")
    for symbol, _, _ in symbols
]
(target / "index-membership-response.json").write_text(
    json.dumps(membership, indent=2) + "\n", encoding="utf-8"
)

flows = json.loads((target / "investor-flow-response.json").read_text())
flows["flows"] = [
    {
        "instrument": symbol,
        "trade_date": session.isoformat(),
        "investor_class": investor_class,
        "net_amount": float((session.toordinal() % 1000 + instrument_index * 17) * multiplier),
        "net_volume": float((session.toordinal() % 100 + instrument_index * 3) * multiplier),
        "currency": "KRW",
        "volume_unit": "SHARE",
        "source_revision": f"synthetic-flow-{session.isoformat()}",
        "available_at": f"{session.isoformat()}T06:50:00Z",
    }
    for instrument_index, (symbol, _, _) in enumerate(symbols)
    for session in sessions
    for investor_class, multiplier in (("FOREIGN", 1000), ("INSTITUTION", 700))
]
(target / "investor-flow-response.json").write_text(
    json.dumps(flows, indent=2) + "\n", encoding="utf-8"
)

statuses = json.loads((target / "market-status-response.json").read_text())
statuses["statuses"] = [
    {
        "instrument": symbol,
        "trade_date": end.isoformat(),
        "suspended": False,
        "administrative": False,
        "liquidation": False,
        "inactive": False,
        "disqualifying_audit_opinion": False,
        "complete_capital_impairment": False,
        "source_revision": "synthetic-status-r1",
        "available_at": f"{end.isoformat()}T06:45:00Z",
    }
    for symbol, _, _ in symbols
]
(target / "market-status-response.json").write_text(
    json.dumps(statuses, indent=2) + "\n", encoding="utf-8"
)

fundamentals = json.loads((target / "fundamentals-response.json").read_text())
fundamental_metrics = (
    ("revenue_growth", 0.05, 0.01),
    ("operating_margin", 0.10, 0.01),
    ("roe", 0.10, 0.01),
    ("debt_ratio", 0.40, -0.02),
    ("cash_conversion", 0.80, 0.02),
    ("earnings_yield", 0.05, 0.005),
)
fundamentals["fundamentals"] = [
    {
        "instrument": symbol,
        "fiscal_period_start": "2019-01-01",
        "fiscal_period_end": "2019-12-31",
        "period_kind": "ANNUAL",
        "statement_scope": "CONSOLIDATED",
        "metric": metric,
        "value": base + instrument_index * step,
        "currency": None,
        "unit_scale": 1,
        "audited": True,
        "disclosed_at": "2020-01-29T00:00:00Z",
        "available_at": "2020-01-29T00:05:00Z",
        "source_revision": "synthetic-fundamental-r1",
        "restates_source_revision": None,
    }
    for instrument_index, (symbol, _, _) in enumerate(symbols)
    for metric, base, step in fundamental_metrics
]
(target / "fundamentals-response.json").write_text(
    json.dumps(fundamentals, indent=2) + "\n", encoding="utf-8"
)

sectors = json.loads((target / "sector-classification-response.json").read_text())
sectors["sectors"] = [
    {
        "taxonomy_id": "krx-sector",
        "taxonomy_version": "synthetic-2020-h1",
        "instrument": symbol,
        "sector_code": sector_code,
        "sector_name": f"Synthetic sector {sector_code}",
        "fundamental_profile": "NON_FINANCIAL",
        "effective_from": "2019-10-15",
        "effective_until": None,
        "available_at": "2019-10-01T00:05:00Z",
        "source_revision": "synthetic-sector-r1",
    }
    for symbol, _, sector_code in symbols
]
(target / "sector-classification-response.json").write_text(
    json.dumps(sectors, indent=2) + "\n", encoding="utf-8"
)

for path in sorted(eod_source.glob("*.json")):
    output = eod_target / path.name
    output.write_bytes(path.read_bytes())

reference = json.loads((eod_target / "reference-response.json").read_text())
reference["instruments"] = [
    {
        "symbol": symbol,
        "name": name,
        "lot_size": 100,
        "currency": "KRW",
        "kind": "equity-etf",
    }
    for symbol, name, _ in symbols
]
(eod_target / "reference-response.json").write_text(
    json.dumps(reference, indent=2) + "\n", encoding="utf-8"
)

bars = json.loads((eod_target / "bars-response.json").read_text())
bars["instruments"] = [
    {"symbol": symbol, "lot_size": 100, "currency": "KRW"}
    for symbol, _, _ in symbols
]
bars["bars"] = []
for instrument_index, (symbol, _, _) in enumerate(symbols):
    for session in sessions:
        close = 10000 + instrument_index * 1000 + session.toordinal() % 500
        volume = 1_000_000 + instrument_index * 10_000 + session.toordinal() % 1000
        bars["bars"].append(
            {
                "instrument": symbol,
                "date": session.isoformat(),
                "open": close - 10,
                "high": close + 20,
                "low": close - 30,
                "close": close,
                "volume": volume,
                "value": close * volume,
            }
        )
(eod_target / "bars-response.json").write_text(
    json.dumps(bars, indent=2) + "\n", encoding="utf-8"
)

calendar = json.loads((eod_target / "calendar-response.json").read_text())
calendar["calendar_id"] = "krx-rolling-60-synthetic"
calendar["sessions"] = [
    {
        "date": session.isoformat(),
        "weekday": session.strftime("%A"),
        "open_utc": f"{session.isoformat()}T00:00:00Z",
        "close_utc": f"{session.isoformat()}T06:30:00Z",
    }
    for session in sessions
]
(eod_target / "calendar-response.json").write_text(
    json.dumps(calendar, indent=2) + "\n", encoding="utf-8"
)

# Both directories are bind-mounted read-only into the UID 10001 worker.
# Make them traversable and their contents immutable to every container user.
for fixture_root in (target, eod_target):
    for path in fixture_root.glob("*.json"):
        path.chmod(0o444)
    fixture_root.chmod(0o755)
PY

if ! configure_service_build_cache research-worker; then
  echo 'RESEARCH_WORKER_SMOKE: research-worker cache configuration unavailable; real build will run' >&2
  rm -f -- "$compose_override"
fi
started=$SECONDS
build_service_image research-worker \
  || { build_seconds=$((build_seconds + SECONDS - started)); fail 'research-worker image build failed'; }
build_seconds=$((build_seconds + SECONDS - started))
promote_service_build_cache research-worker
if ! configure_service_build_cache candidate-runner; then
  echo 'RESEARCH_WORKER_SMOKE: candidate-runner cache configuration unavailable; real build will run' >&2
  rm -f -- "$compose_override"
fi
started=$SECONDS
build_service_image candidate-runner \
  || { build_seconds=$((build_seconds + SECONDS - started)); fail 'candidate-runner image build failed'; }
build_seconds=$((build_seconds + SECONDS - started))
promote_service_build_cache candidate-runner
if [ "$retained_eod_publication_smoke" = 1 ]; then
  checkout_commit="$(git -C "$root" rev-parse HEAD)" ||
    fail 'retained EOD publication smoke could not resolve the checked-out commit'
  [ "$checkout_commit" = "$LAGRANGE_CODE_COMMIT" ] ||
    fail 'retained EOD publication smoke requires LAGRANGE_CODE_COMMIT to match the checked-out commit'
  (
    cd "$root"
    python3 -B "$root/scripts/qa/retained-eod-publication-smoke.py" \
      --project "$project" --temp-root "$temp_root"
  ) || fail 'real-image retained EOD publication smoke failed'
fi
command -v cargo >/dev/null 2>&1 || fail 'cargo is required to prove the manual --root Raw contract'
started=$SECONDS
manual_output="$(cargo run --quiet --locked -p collectors --bin collectors -- ingest-krx \
  --root "$raw_root" --date 2020-01-31 --mode synthetic \
  --bundle "$eod_smoke_bundle" --now 2020-01-31T08:00:00Z \
  --entitlement-ref "$RESEARCH_ENTITLEMENT_REFERENCE")" || { host_cargo_seconds=$((SECONDS - started)); fail 'manual collectors --root ingest failed'; }
host_cargo_seconds=$((SECONDS - started))
direct_manifest="$raw_root/raw/manifests/provider=krx/market=kr/manifest.jsonl"
[ -f "$direct_manifest" ] || fail "direct host Raw manifest is missing: $direct_manifest"
[ ! -e "$raw_root/raw/raw" ] || fail 'Raw evidence was nested under <data>/raw/raw'
manual_manifest="$(printf '%s' "$manual_output" | python3 -c 'import json,sys; print(json.load(sys.stdin)["manifest"])')" || fail 'manual collectors output was not valid JSON'
[ "$(cd "$(dirname "$manual_manifest")" && pwd)/$(basename "$manual_manifest")" = "$(cd "$(dirname "$direct_manifest")" && pwd)/$(basename "$direct_manifest")" ] || fail "manual --root manifest mismatch: $manual_manifest"
manual_batch_id="$(printf '%s' "$manual_output" | python3 -c 'import json,sys; print(json.load(sys.stdin)["batch_id"])')" || fail 'manual collectors output omitted batch_id'

# Candidate instruments are an explicit Raw-reference approval boundary.  The
# worker registers them itself during price recovery -- it must, because the
# price publication writes candidate_price_instrument_coverage, whose
# instrument_id is a foreign key onto instruments -- so this step exists to
# exercise the narrow research_writer definer on its own, before any
# publication is attempted.
#
# It therefore has to agree with the worker on listed_at.  That column is the
# platform's approved coverage floor, not an exchange listing date, and
# register_candidate_instrument compares the stored row on it while
# ON CONFLICT (id) DO NOTHING prevents any correction.  Read the floor from the
# universe config the worker's constant is pinned to rather than deriving it
# from this fixture's sessions: the earliest session here is 2020-01-20, and
# registering that made the worker's own registration raise 'candidate
# instrument conflicts with canonical instrument master'.
mapfile -t manual_reference_evidence < <(python3 - \
  "$direct_manifest" "$manual_batch_id" "$eod_smoke_bundle" "$root/configs/universes/kr-etf-core-v1.yaml" <<'PY'
import json
import pathlib
import re
import sys

manifest_path = pathlib.Path(sys.argv[1])
batch_id = sys.argv[2]
bundle = pathlib.Path(sys.argv[3])
entries = [
    json.loads(line)
    for line in manifest_path.read_text(encoding="utf-8").splitlines()
    if line.strip()
]
matches = [entry for entry in entries if entry.get("batch_id") == batch_id]
if len(matches) != 1:
    raise SystemExit("manual Raw manifest does not contain one exact batch")
entry = matches[0]
references = [item for item in entry.get("files", []) if item.get("kind") == "reference"]
if len(references) != 1:
    raise SystemExit("manual Raw batch does not contain one reference file")
reference_sha256 = references[0].get("content_hash", "")
if not reference_sha256.startswith("sha256:") or len(reference_sha256) != 71:
    raise SystemExit("manual Raw reference hash is not canonical")
calendar = json.loads((bundle / "calendar-response.json").read_text(encoding="utf-8"))
sessions = [item.get("date") for item in calendar.get("sessions", [])]
if not sessions or any(not value for value in sessions):
    raise SystemExit("manual Raw calendar has no exact sessions")
reference = json.loads((bundle / "reference-response.json").read_text(encoding="utf-8"))
instruments = []
for item in reference.get("instruments", []):
    instrument_id = item.get("symbol")
    symbol, separator, venue = instrument_id.rpartition(".") if isinstance(instrument_id, str) else ("", "", "")
    asset_class = {"equity-etf": "ETF", "etf": "ETF", "equity": "EQUITY"}.get(item.get("kind"))
    if separator != "." or venue != "KRX" or not symbol or asset_class is None or not item.get("name"):
        raise SystemExit("manual Raw reference instrument is not candidate-registerable")
    instruments.append(
        {
            "instrument_id": instrument_id,
            "symbol": symbol,
            "name": item["name"],
            "asset_class": asset_class,
        }
    )
if len(instruments) != 6:
    raise SystemExit("manual Raw reference instrument count drifted")
print(reference_sha256.removeprefix("sha256:"))
print(entry["retrieved_at"])
universe = pathlib.Path(sys.argv[4]).read_text(encoding="utf-8")
coverage_from = re.search(r'^\s*effective_from:\s*"([0-9]{4}-[0-9]{2}-[0-9]{2})"', universe, re.M)
if not coverage_from:
    raise SystemExit("universe config has no exact effective_from")
print(coverage_from.group(1))
print(json.dumps(instruments, ensure_ascii=False, separators=(",", ":")))
PY
)
[ "${#manual_reference_evidence[@]}" -eq 4 ] || fail 'manual Raw reference evidence extraction failed'
manual_reference_sha256="${manual_reference_evidence[0]}"
manual_retrieved_at="${manual_reference_evidence[1]}"
manual_listed_at="${manual_reference_evidence[2]}"
manual_instrument_catalog="${manual_reference_evidence[3]}"
research_password="$(<"$research_secret")"
candidate_instrument_registration_state="$(
  dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T \
    -e "PGPASSWORD=$research_password" postgres \
    psql -X -qAt -v ON_ERROR_STOP=1 -h 127.0.0.1 -U research_writer -d lagrange \
      -v entitlement_id="$resolved_entitlement" \
      -v entitlement_ref="$RESEARCH_ENTITLEMENT_REFERENCE" \
      -v entitlement_date='2020-01-31' \
      -v reference_sha256="$manual_reference_sha256" \
      -v source_revision="$manual_batch_id" \
      -v retrieved_at="$manual_retrieved_at" \
      -v listed_at="$manual_listed_at" \
      -v instrument_catalog="$manual_instrument_catalog" <<'SQL'
WITH fixture AS MATERIALIZED (
  SELECT item.instrument_id, item.symbol, item.name, item.asset_class
    FROM jsonb_to_recordset(:'instrument_catalog'::jsonb) AS item(
      instrument_id text,
      symbol text,
      name text,
      asset_class text
    )
), registered AS MATERIALIZED (
  SELECT public.register_candidate_instrument(
           fixture.instrument_id,
           fixture.symbol,
           fixture.name,
           fixture.asset_class,
           :'listed_at'::date,
           :'entitlement_id'::uuid,
           :'entitlement_ref',
           :'entitlement_date'::date,
           :'reference_sha256',
           :'source_revision',
           :'retrieved_at'::timestamptz
         ) AS inserted
    FROM fixture
)
SELECT concat(count(*) FILTER (WHERE inserted), '|', count(*))
  FROM registered;
SQL
)" || fail 'research_writer could not register exact Raw reference instruments'
unset research_password
[ "$candidate_instrument_registration_state" = '6|6' ] \
  || fail "candidate Raw reference registration drifted: $candidate_instrument_registration_state"
rc run --rm --no-deps research-raw-init || fail 'research-raw-init failed'
rc run --rm --no-deps --entrypoint /bin/sh --user 10001:10001 research-worker -ec '
  manifest="$RESEARCH_RAW_ROOT/raw/manifests/provider=krx/market=kr/manifest.jsonl"
  test -s "$manifest"
  : > "$manifest"
  test ! -s "$manifest"
  probe="$RESEARCH_RAW_ROOT/raw/.qa-write-probe"
  : > "$probe"
  rm -f "$probe"
' || fail 'research-worker UID 10001 cannot prepare the startup orphan'

# Recover the deliberately orphaned EOD batch first without attempting the
# separately re-dated candidate fixture.
if ! recovery_output="$(rc run --rm --no-deps -e RESEARCH_CANDIDATE_ENABLED=false \
  research-worker __research-internal-recover 2>&1)"; then
  printf '%s\n' "$recovery_output" >&2
  rc logs --no-color postgres >&2 || true
  fail 'research-worker did not recover the EOD startup orphan'
fi
rc run --rm --no-deps --entrypoint /bin/sh --user 10001:10001 \
  -e "EXPECTED_BATCH_ID=$manual_batch_id" research-worker -ec '
  manifest="$RESEARCH_RAW_ROOT/raw/manifests/provider=krx/market=kr/manifest.jsonl"
  test "$(grep -Fc "$EXPECTED_BATCH_ID" "$manifest")" -eq 1
' || fail 'startup orphan recovery did not restore the exact manifest row'

candidate_one_shot() {
  rc run --rm --no-deps \
    --volume "$(hostpath "$candidate_smoke_bundle"):/qa/candidate:ro" \
    --volume "$(hostpath "$eod_smoke_bundle"):/qa/eod:ro" \
    -e RESEARCH_CANDIDATE_ENABLED=true \
    -e RESEARCH_CANDIDATE_SYNTHETIC_BUNDLE=/qa/candidate \
    -e RESEARCH_SYNTHETIC_BUNDLE=/qa/eod \
    research-worker --once --date 2020-01-31
}
candidate_one_shot || fail 'candidate source and price publication one-shot failed'

candidate_source_evidence() {
  local value
  value="$(dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T postgres \
    psql -X -qAt -v ON_ERROR_STOP=1 -U lagrange -d lagrange <<'SQL'
WITH published AS (
  SELECT batch_id, surface
    FROM candidate_raw_batch_publications
   WHERE surface = 'source' AND state = 'PUBLISHED'
), bindings AS (
  SELECT binding.*
    FROM candidate_raw_batch_datasets AS binding
    JOIN published
      ON published.batch_id = binding.batch_id
     AND published.surface = binding.surface
)
SELECT concat_ws('|',
  (SELECT count(*) FROM published),
  (SELECT count(*) FROM bindings),
  (SELECT count(*) FROM candidate_universe_snapshots),
  (SELECT count(*) FROM candidate_universe_members),
  (SELECT string_agg(dataset_id, ',' ORDER BY dataset_id) FROM bindings),
  (SELECT string_agg(index_id, ',' ORDER BY index_id) FROM candidate_universe_snapshots)
);
SQL
)" || fail 'candidate multi-universe source evidence query failed'
  expected='1|6|2|12|krx_fundamentals,krx_investor_flows,krx_kosdaq150_membership,krx_kospi200_membership,krx_market_status,krx_sector_classification|kosdaq150,kospi200'
  [ "$value" = "$expected" ] || fail "candidate source evidence mismatch: $value"
  printf '%s' "$value"
}

candidate_before="$(candidate_source_evidence)"

candidate_run_once() {
  rc run --rm --no-deps candidate-runner --once
}

candidate_feed_evidence() {
  local value
  value="$(dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T postgres \
    psql -X -qAt -v ON_ERROR_STOP=1 -U lagrange -d lagrange <<'SQL'
WITH runs AS (
  SELECT run.id, run.universe_key, run.status
    FROM stock_analysis_runs AS run
   WHERE run.as_of_date = DATE '2020-01-31'
), feeds AS (
  SELECT feed.id, feed.universe_key, feed.status
    FROM candidate_feed_snapshots AS feed
   WHERE feed.as_of_date = DATE '2020-01-31'
), item_counts AS (
  SELECT feed.universe_key, count(item.feed_id) AS item_count
    FROM feeds AS feed
    LEFT JOIN candidate_feed_items AS item
      ON item.feed_id = feed.id
   GROUP BY feed.universe_key
)
SELECT concat_ws('|',
  (SELECT count(*) FROM runs),
  (SELECT count(*) FROM runs WHERE status = 'SUCCEEDED'),
  (SELECT string_agg(run.universe_key, ',' ORDER BY registry.sort_order)
     FROM runs AS run
     JOIN candidate_universe_registry AS registry
       ON registry.universe_key = run.universe_key),
  (SELECT count(*) FROM feeds WHERE status = 'PUBLISHED'),
  (SELECT coalesce(sum(item_count), 0) FROM item_counts),
  (SELECT string_agg(item_counts.universe_key || ':' || item_counts.item_count,
                     ',' ORDER BY registry.sort_order)
     FROM item_counts
     JOIN candidate_universe_registry AS registry
       ON registry.universe_key = item_counts.universe_key)
);
SQL
)" || fail 'candidate multi-universe feed evidence query failed'
  expected='2|2|kospi200,kosdaq150|2|10|kospi200:5,kosdaq150:5'
  if [ "$value" != "$expected" ]; then
    dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T postgres \
      psql -X -q -v ON_ERROR_STOP=1 -U lagrange -d lagrange \
      -c "SELECT universe_key, status, error_code, error_message
            FROM stock_analysis_runs
           WHERE as_of_date = DATE '2020-01-31'
           ORDER BY universe_key" >&2 || true
    fail "candidate feed evidence mismatch: $value"
  fi
  printf '%s' "$value"
}

candidate_run_once || fail 'candidate-runner did not publish both universe feeds'
candidate_feed_before="$(candidate_feed_evidence)"
candidate_run_once || fail 'second candidate-runner one-shot failed'
candidate_feed_after="$(candidate_feed_evidence)"
[ "$candidate_feed_before" = "$candidate_feed_after" ] \
  || fail "candidate feed idempotency failed: counts changed from $candidate_feed_before to $candidate_feed_after"

# Recompute after image builds and one-shot work. A cold release build can
# outlive the schedule chosen near script startup and would otherwise trigger
# an unrelated current-date cycle before the daemon health probe.
export RESEARCH_RUN_AT_KST="$(TZ=Asia/Seoul date -d '+2 minutes' +%H:%M 2>/dev/null || TZ=Asia/Seoul date +%H:%M)"
if ! rc up -d --no-deps research-worker >/dev/null; then
  rc ps >&2 || true
  rc logs --no-color db-role-bootstrap db-migrate research-schema-check research-worker >&2 || true
  fail 'research-worker service failed to start'
fi

healthy=0
for _ in $(seq 1 30); do
  if dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T research-worker /usr/local/bin/research-worker healthcheck >/dev/null 2>&1; then healthy=1; break; fi
  sleep 1
done
if [ "$healthy" -ne 1 ]; then
  rc logs --no-color research-worker >&2 || true
  fail 'research-worker did not become functionally healthy'
fi

publication_evidence() {
  local value
  value="$(dkr compose -p "$project" -f "$(hostpath "$compose_file")" exec -T postgres psql -X -qAt -v ON_ERROR_STOP=1 -U lagrange -d lagrange <<'SQL'
WITH source AS (
  SELECT source_batch_id AS id FROM data_batches
  WHERE provider = 'KRX' AND market = 'KR' AND batch_date = DATE '2020-01-31'
  LIMIT 1
)
SELECT concat_ws('|',
  (SELECT count(DISTINCT source_batch_id) FROM data_batches WHERE provider = 'KRX' AND market = 'KR' AND batch_date = DATE '2020-01-31' AND source_batch_id IS NOT NULL),
  (SELECT count(*) FROM data_batches WHERE provider = 'KRX' AND market = 'KR' AND batch_date = DATE '2020-01-31'),
  (SELECT count(source_batch_id) FROM data_batches WHERE provider = 'KRX' AND market = 'KR' AND batch_date = DATE '2020-01-31'),
  (SELECT bool_and(b.source_batch_id = source.id) FROM data_batches b CROSS JOIN source WHERE b.provider = 'KRX' AND b.market = 'KR' AND b.batch_date = DATE '2020-01-31'),
  (SELECT count(*) FROM trading_calendar_versions WHERE exchange = 'KRX'),
  (SELECT count(*) FROM trading_calendars WHERE exchange = 'KRX'),
  (SELECT string_agg(DISTINCT kind, ',' ORDER BY kind) FROM data_batches WHERE provider = 'KRX' AND market = 'KR' AND batch_date = DATE '2020-01-31'),
  (SELECT count(*) FROM trading_calendar_versions v CROSS JOIN source
    WHERE v.exchange = 'KRX' AND v.source_batch_id = source.id),
  (SELECT bool_and(
      c.source_batch_id IS NOT NULL
      AND c.content_sha256 IS NOT NULL
      AND c.retrieved_at IS NOT NULL
      AND EXISTS (
        SELECT 1 FROM data_batches batch
        WHERE batch.source_batch_id = c.source_batch_id
      )
      AND EXISTS (
        SELECT 1 FROM trading_calendar_versions history
        WHERE history.exchange = c.exchange
          AND history.session_date = c.session_date
          AND history.session_type = c.session_type
          AND history.timezone = c.timezone
          AND history.source = c.source
          AND history.source_version = c.source_version
          AND history.content_sha256 = c.content_sha256
      )
    ) FROM trading_calendars c WHERE c.exchange = 'KRX')
) FROM source;
SQL
)"
  local batch_count data_count source_count same_source history_count projection_count kinds source_history_count projection_ok
  IFS='|' read -r batch_count data_count source_count same_source history_count projection_count kinds source_history_count projection_ok <<<"$value"
  [ "$batch_count|$data_count|$source_count|$same_source" = '1|4|4|t' ] \
    || fail "publication source evidence mismatch: $value"
  [ "$history_count" -ge 60 ] && [ "$projection_count" = '60' ] \
    || fail "publication calendar counts mismatch: $value"
  [ "$kinds|$source_history_count|$projection_ok" = 'CALENDAR,CORPORATE_ACTIONS,EOD,REFERENCE|60|t' ] \
    || fail "publication lineage evidence mismatch: $value"
  printf '%s' "$value"
}

before="$(publication_evidence)"
candidate_one_shot || fail 'second research-worker one-shot failed'
after="$(publication_evidence)"
[ "$before" = "$after" ] || fail "idempotency failed: counts changed from $before to $after"
candidate_after="$(candidate_source_evidence)"
[ "$candidate_before" = "$candidate_after" ] \
  || fail "candidate idempotency failed: counts changed from $candidate_before to $candidate_after"
echo "RESEARCH_WORKER_SMOKE: functional PASS ($after; $candidate_after; $candidate_feed_after)"

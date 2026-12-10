#!/usr/bin/env bash
# Ordered production Compose workflow. Default is a read-only plan; --apply is
# explicit operator action after production-config validation succeeds. No path
# here enables live trading or calls a provider by itself.
#
# `infrastructure` and `backfill` retain their isolated image-build behavior.
# `release --apply` is different: it runs only from an installed immutable
# release, consumes its trusted V2 manifest, and never rebuilds serving images.
set -euo pipefail

script_dir=$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
root=$(cd -P "$script_dir/../.." && pwd -P)
source "$script_dir/lib/dotenv.sh"
source "$script_dir/lib/kis-read-compose.sh"

default_compose_file=$root/deploy/compose/compose.yml
default_env_file=$root/deploy/compose/.env
compose_file=${LAGRANGE_COMPOSE_FILE:-$default_compose_file}
env_file=${LAGRANGE_ENV_FILE:-$default_env_file}
release_root=${LAGRANGE_RELEASE_ROOT:-/opt/lagrange}
mode=plan
scope=release
refresh_intraday=0
refresh_market_stream=0
preserve_owner_v2=0
refresh_from_commit=
preserved_owner_from_commit=
bootstrap_intraday_calendar=0
calendar_source_batch_id=
calendar_reuse_existing_source=0
daily_operation=
simulation_operation=
simulation_release_start=0
simulation_resume_api_only=0
simulation_resume_daily_api=0
simulation_resume_daily_control=
simulation_resume_paper_origin=
simulation_daily_config_sha256=
simulation_resume_service=api-server
simulation_resume_args=()
simulation_handoff_report_args=()
simulation_handoff_source_commit=
simulation_handoff_target_commit=
daily_from_commit=
daily_backup_config=
release_lock_fd=
release_override=
simulation_api_override=
release_commit=
service_status_mode=absent
service_status_project=
owner_intraday_quotes_mode=off
owner_intraday_quote_transport=rest
kis_read_coordination_mode=legacy
owner_intraday_session_windows_source=release_v1
owner_beta_access_mode=disabled
owner_beta_paper_mode=disabled
owner_equity_v2_runtime_mode=disabled
retained_eod_publication=0

local_image_services=(
  db-role-bootstrap
  db-migrate
  api-server
  web
  research-worker
  recommendation-runner
  candidate-runner
  owner-beta-runner
  owner-equity-v2-runner
  nt-backtest-worker-1
  nt-backtest-worker-2
  paper-scheduler
)
persistent_local_services=(
  api-server
  web
  research-worker
  recommendation-runner
  candidate-runner
  owner-beta-runner
  owner-equity-v2-runner
  nt-backtest-worker-1
  nt-backtest-worker-2
  paper-scheduler
)

usage() {
  cat <<'EOF'
Usage: scripts/ops/compose-release.sh
       [--scope infrastructure|backfill|release]
       [--plan|--preflight|--apply] [--refresh-intraday|--refresh-market-stream]
       [--refresh-from-commit COMMIT] [--preserve-owner-v2]
       [--preserved-owner-from-commit COMMIT]
       [--daily-prepare|--daily-enable|--daily-disable|--daily-rebind-first-session]
       [--daily-from-commit COMMIT]
       [--daily-backup|--daily-backup-verify|--daily-reconcile] [--backup-config PATH]
       [--retained-eod-publication]
       [--simulation-drain|--simulation-start|--simulation-reconcile-start|--simulation-reconcile-release|--simulation-release-start]
       [--simulation-resume-api-only [--simulation-resume-daily-api]]
       [--bootstrap-intraday-calendar
        (--calendar-source-batch-id UUID|--reuse-existing-source)]

  --plan       Validate static inputs and print the ordered commands (default).
  --preflight  Validate inputs and Compose expansion without starting services.
  --apply      Apply the selected scope in dependency order.
  --refresh-intraday
                    Narrowly reload the already installed API and owner V2
                    quote readers; valid only for release scope and all three
                    modes, with owner-only/shared-required/operational-v1 mode.
  --refresh-market-stream
                    Reload API, Web, then owner V2 with the same immutable
                    transport selection. Also supports quotes-off rollback;
                    requires shared coordination and an existing owner V2 daemon.
                    Active WS apply additionally requires the process-local
                    OWNER_MARKET_STREAM_ROLLOUT_CONFIRM acknowledgement.
  --refresh-from-commit COMMIT
                    For market-stream refresh between immutable releases,
                    verify running services against this installed commit's
                    trusted manifest. Replacement images still use current.
  --preserve-owner-v2
                    With --refresh-market-stream and --refresh-from-commit,
                    refresh only Web then API. Preserve the exact Owner V2
                    container/start and its source revision. Requires unchanged
                    runtime env except release and disabled supplier bindings.
                    The resulting release has explicitly mixed worker revisions.
  --preserved-owner-from-commit COMMIT
                    With --preserve-owner-v2, bind an already preserved Owner to
                    its own installed manifest and runtime env. API/Web still use
                    --refresh-from-commit. Defaults to that commit when omitted.
                    Does not restart, migrate or recollect through the Owner.
  --daily-prepare|--daily-enable|--daily-disable
                    Controlled daily operations on the current installed release.
                    Prepare remains disabled; enable verifies actual API/cohort;
                    disable requires database OFF and complete owned process drain.
  --daily-from-commit COMMIT
                    Installed owner of the previous daily processes for
                    release apply and Daily lifecycle operations. For
                    first-session rebind, the installed config that matches
                    the old database binding.
  --daily-rebind-first-session
                    Move an expired first session forward using two immutable
                    configs. Requires explicit --daily-from-commit, daily OFF,
                    no daily history, and pristine stopped producer/admitter.
                    Leaves daily OFF; never resets epochs or edits config files.
  --daily-backup|--daily-backup-verify|--daily-reconcile
                    Verified encrypted capture, isolated verification, or original
                    identity reconciliation. Reconciliation always leaves daily OFF.
  --retained-eod-publication
                    Include the isolated retained-EOD SQL network overlay during
                    a full release apply, including a pending simulation
                    release-start handoff. The default Compose project must be
                    verified or selected by the service-status policy.
  --backup-config PATH
                    Protected backup config for these three operations only.
  --simulation-drain
                    Fence the bound API and drain the exact simulation worker;
                    independently check DB settlement and leave both stopped.
  --simulation-start
                    Start only the protected simulation overlay and verify
                    its image, runtime policy and official health contract.
  --simulation-reconcile-start
                    Resolve a recorded exact worker start and leave it OFF.
  --simulation-reconcile-release
                    Reobserve an interrupted release start; do not start services.
  --simulation-release-start
                    Explicitly start the release with simulation still OFF,
                    after checking its reader, API image and stopped worker.
  --simulation-resume-api-only
                    With --simulation-release-start, resume only the API of a
                    stopped same-release handoff. --plan prints its service set.
  --simulation-resume-daily-api
                    Retain the verified Daily configuration of that stopped API.
  --scope infrastructure
                    Bootstrap PostgreSQL/migrations/raw/schema only; it does
                    not require KIS, Auth0/TLS, or future dataset pins.
  --scope backfill  Bootstrap PostgreSQL/migrations/raw/research-worker only;
                    it does not require serving Auth0/TLS or dataset pins.
  --scope release    Installed owner-beta/V2 serving release after approved data.
                    It requires the installed strict V2 manifest and starts
                    every local service by exact local Docker image_id with
                    --no-build. It never enables the live profile.

The apply order is host/runtime preflight, Compose config, then the selected
scope. Infrastructure/backfill build their separately approved image sets.
Release does not build: it validates each manifest image ID/revision immediately
before startup, applies a temporary mode-0600 image-ID Compose override, and
checks each persistent local container's actual .Image plus OCI revision after
it starts. One-shot `run` commands use the same build-reset/image-ID override
and omit the opt-in `--build`; they are not claimed as post-start inspected
after --rm.
EOF
}

die() { echo "compose-release: $*" >&2; exit 1; }
blocked() { echo "BLOCKED_EXTERNAL: $*" >&2; exit 2; }

while [ "$#" -gt 0 ]; do
  case "$1" in
    --scope)
      [ "$#" -ge 2 ] || die '--scope needs infrastructure, backfill, or release'
      scope=$2
      shift 2
      ;;
    --retained-eod-publication) retained_eod_publication=1; shift ;;
    --plan) mode=plan; shift ;;
    --preflight) mode=preflight; shift ;;
    --apply) mode=apply; shift ;;
    --daily-prepare|--daily-enable|--daily-disable|--daily-rebind-first-session)
      [ -z "$daily_operation" ] || die 'select one daily operation'
      daily_operation=${1#--daily-}; shift ;;
    --daily-backup|--daily-backup-verify|--daily-reconcile)
      [ -z "$daily_operation" ] || die 'select one daily operation'
      daily_operation=${1#--daily-}; shift ;;
    --simulation-drain|--simulation-start|--simulation-reconcile-start|--simulation-reconcile-release)
      [ -z "$simulation_operation" ] || die 'select one simulation operation'
      simulation_operation=${1#--simulation-}; shift ;;
    --simulation-release-start)
      [ "$simulation_release_start" -eq 0 ] || die 'select simulation release start once'
      simulation_release_start=1; shift ;;
    --simulation-resume-api-only)
      [ "$simulation_resume_api_only" -eq 0 ] || die 'select API-only simulation resume once'
      simulation_resume_api_only=1; shift ;;
    --simulation-resume-daily-api)
      [ "$simulation_resume_daily_api" -eq 0 ] || die 'select Daily API resume once'
      simulation_resume_daily_api=1; shift ;;
    --expected-nightly-daily-control)
      [ "$#" -ge 2 ] && [ -z "$simulation_resume_daily_control" ] &&
        [[ "$2" =~ ^(ENABLED|DISABLED):[1-9][0-9]{0,18}$ ]] || die 'nightly resume requires the original Daily epoch'
      simulation_resume_daily_control=$2; shift 2 ;;
    --expected-nightly-paper-origin)
      [ "$#" -ge 2 ] && [ -z "$simulation_resume_paper_origin" ] &&
        [[ "$2" =~ ^sha256:[0-9a-f]{64}$ ]] || die 'nightly resume requires the original Paper source digest'
      simulation_resume_paper_origin=$2; shift 2 ;;
    --backup-config)
      [ "$#" -ge 2 ] && [ -n "$2" ] && [ -z "$daily_backup_config" ] || die 'backup config needs one path'
      daily_backup_config=$2; shift 2 ;;
    --daily-from-commit)
      [ "$#" -ge 2 ] && [ -n "$2" ] && [ -z "$daily_from_commit" ] || die 'daily source needs one commit'
      daily_from_commit=$2; shift 2 ;;
    --refresh-intraday) refresh_intraday=1; shift ;;
    --refresh-market-stream) refresh_market_stream=1; shift ;;
    --preserve-owner-v2) preserve_owner_v2=1; shift ;;
    --preserved-owner-from-commit)
      [ "$#" -ge 2 ] && [ -n "$2" ] && [ -z "$preserved_owner_from_commit" ] ||
        die '--preserved-owner-from-commit needs one exact installed commit'
      preserved_owner_from_commit=$2
      shift 2
      ;;
    --refresh-from-commit)
      [ "$#" -ge 2 ] && [ -z "$refresh_from_commit" ] ||
        die '--refresh-from-commit needs one exact installed commit'
      refresh_from_commit=$2
      [ -n "$refresh_from_commit" ] || die '--refresh-from-commit must not be empty'
      shift 2
      ;;
    --bootstrap-intraday-calendar) bootstrap_intraday_calendar=1; shift ;;
    --reuse-existing-source) calendar_reuse_existing_source=1; shift ;;
    --calendar-source-batch-id)
      [ "$#" -ge 2 ] || die '--calendar-source-batch-id needs a UUID'
      calendar_source_batch_id=$2
      shift 2
      ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

case "$scope" in
  infrastructure|backfill|release) ;;
  *) die '--scope must be infrastructure, backfill, or release' ;;
esac
if [ "$retained_eod_publication" -eq 1 ]; then
  [ "$scope" = release ] && [ "$mode" = apply ] && [ -z "$daily_operation" ] &&
    [ -z "$simulation_operation" ] && [ "$simulation_resume_api_only" -eq 0 ] &&
    [ "$simulation_resume_daily_api" -eq 0 ] && [ -z "$simulation_resume_daily_control" ] &&
    [ -z "$simulation_resume_paper_origin" ] && [ "$refresh_intraday" -eq 0 ] &&
    [ "$refresh_market_stream" -eq 0 ] && [ "$bootstrap_intraday_calendar" -eq 0 ] &&
    [ -z "$refresh_from_commit" ] && [ "$preserve_owner_v2" -eq 0 ] &&
    [ -z "$preserved_owner_from_commit" ] && [ -z "$daily_backup_config" ] ||
    die '--retained-eod-publication requires a full release apply'
fi
[ "$refresh_intraday" -eq 0 ] || [ "$scope" = release ] ||
  die '--refresh-intraday is valid only with --scope release'
[ "$refresh_market_stream" -eq 0 ] || [ "$scope" = release ] ||
  die '--refresh-market-stream is valid only with --scope release'
if [ -n "$refresh_from_commit" ]; then
  [ "$scope" = release ] && [ "$refresh_market_stream" -eq 1 ] ||
    die '--refresh-from-commit requires --scope release --refresh-market-stream'
  [[ "$refresh_from_commit" =~ ^[0-9a-f]{40}$ ]] &&
    [ "$refresh_from_commit" != 0000000000000000000000000000000000000000 ] ||
    die '--refresh-from-commit must be an exact nonzero lowercase commit'
fi
[ "$preserve_owner_v2" -eq 0 ] ||
  { [ "$refresh_market_stream" -eq 1 ] && [ -n "$refresh_from_commit" ]; } ||
  die '--preserve-owner-v2 requires market-stream refresh and an exact source commit'
if [ -n "$preserved_owner_from_commit" ]; then
  [ "$preserve_owner_v2" -eq 1 ] ||
    die '--preserved-owner-from-commit requires --preserve-owner-v2'
  [[ "$preserved_owner_from_commit" =~ ^[0-9a-f]{40}$ ]] &&
    [ "$preserved_owner_from_commit" != 0000000000000000000000000000000000000000 ] ||
    die '--preserved-owner-from-commit must be an exact nonzero lowercase commit'
fi
[ "$bootstrap_intraday_calendar" -eq 0 ] || [ "$scope" = release ] ||
  die '--bootstrap-intraday-calendar is valid only with --scope release'
[ "$((refresh_intraday + refresh_market_stream + bootstrap_intraday_calendar))" -le 1 ] ||
  die 'select only one intraday operation'
if [ "$bootstrap_intraday_calendar" -eq 1 ]; then
  if [ "$calendar_reuse_existing_source" -eq 1 ]; then
    [ -z "$calendar_source_batch_id" ] ||
      die 'calendar bootstrap selects either an explicit source UUID or --reuse-existing-source'
  else
    [[ "$calendar_source_batch_id" =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]] ||
      die 'calendar bootstrap requires the exact persistent source batch UUID or --reuse-existing-source'
  fi
elif [ -n "$calendar_source_batch_id" ] || [ "$calendar_reuse_existing_source" -eq 1 ]; then
  die '--calendar-source-batch-id requires --bootstrap-intraday-calendar'
fi

if [ -n "$daily_from_commit" ]; then
  [ "$scope" = release ] && [[ "$daily_from_commit" =~ ^[0-9a-f]{40}$ ]] &&
    [ "$daily_from_commit" != 0000000000000000000000000000000000000000 ] ||
    die 'daily source must be one exact installed nonzero commit'
fi
case "$daily_operation" in
  backup|backup-verify|reconcile)
    [ -z "$daily_from_commit" ] || die 'backup operations use only the current installed release' ;;
  *) [ -z "$daily_backup_config" ] || die 'backup config requires a backup operation' ;;
esac
if [ "$simulation_release_start" -eq 1 ]; then
  [ "$scope" = release ] && [ -z "$daily_operation" ] && [ -z "$simulation_operation" ] &&
    [ "$refresh_intraday" -eq 0 ] && [ "$refresh_market_stream" -eq 0 ] &&
    [ "$bootstrap_intraday_calendar" -eq 0 ] || die 'simulation release start cannot combine with another operation'
fi
if [ "$simulation_resume_daily_api" -eq 1 ]; then
  [ "$simulation_resume_api_only" -eq 1 ] || die 'Daily API resume requires API-only simulation resume'
  simulation_resume_args+=(--same-release-daily-api)
fi
if [ -n "$simulation_resume_daily_control" ]; then
  [ "$simulation_resume_api_only" -eq 1 ] && [ "$mode" = apply ] ||
    die 'the original Daily epoch is only accepted by the API-only apply'
  case "$simulation_resume_daily_control" in
    ENABLED:*) [ "$simulation_resume_daily_api" -eq 1 ] || die 'active Daily requires the verified Daily API' ;;
    DISABLED:*) [ -n "$simulation_resume_paper_origin" ] || die 'disabled Daily requires the configured-OFF Paper source' ;;
  esac
elif [ -n "$simulation_resume_paper_origin" ]; then
  die 'the original Paper source requires the original Daily epoch'
fi
if [ "$simulation_resume_api_only" -eq 1 ]; then
  [ "$simulation_release_start" -eq 1 ] && [ -z "$daily_from_commit" ] &&
    [ "$mode" != preflight ] || die 'API-only resume requires simulation release start'
  if [ "$mode" = plan ]; then
    if [ "$simulation_resume_daily_api" -eq 1 ]; then
      printf 'SIMULATION_DAILY_API_RESUME_TARGETS: %s\n' "$simulation_resume_service"
    else
      printf 'SIMULATION_API_RESUME_TARGETS: %s\n' "$simulation_resume_service"
    fi
    exit 0
  fi
  simulation_resume_args+=(--same-release-resume)
fi
if [ -n "$simulation_operation" ]; then
  [ "$scope" = release ] && [ -z "$daily_operation" ] && [ "$refresh_intraday" -eq 0 ] &&
    [ "$refresh_market_stream" -eq 0 ] && [ "$bootstrap_intraday_calendar" -eq 0 ] ||
    die 'simulation drain cannot combine with another operation'
  if [ "$mode" = plan ]; then
    if [ "$simulation_operation" = drain ]; then
      echo 'SIMULATION_PLAN: fence the bound API, drain the exact worker, verify settlement, leave OFF'
    elif [ "$simulation_operation" = start ]; then
      echo 'SIMULATION_PLAN: start the protected overlay and verify its runtime policy'
    else
      echo 'SIMULATION_PLAN: reconcile the recorded operation without automatic service start'
    fi
    exit 0
  fi
  [ "$mode" = apply ] || die 'simulation operation requires --apply'
fi
if [ -n "$daily_operation" ]; then
  [ "$daily_operation" != rebind-first-session ] || [ -n "$daily_from_commit" ] ||
    die 'first-session rebind requires the exact previous installed commit'
  [ "$scope" = release ] && [ "$refresh_intraday" -eq 0 ] &&
    [ "$refresh_market_stream" -eq 0 ] && [ "$bootstrap_intraday_calendar" -eq 0 ] &&
    [ -z "$refresh_from_commit" ] || die 'daily operation cannot combine with another scope'
  [ "$compose_file" = "$default_compose_file" ] && [ "$env_file" = "$default_env_file" ] ||
    die 'daily operation requires the installed protected inputs'
  daily_args=(--operation "$daily_operation" --mode "$mode" --install-root "$release_root")
  case "$daily_operation" in
    backup|backup-verify|reconcile)
      # The existing controller performs locked Paper inventory before selecting
      # any Daily/legacy path; configured Paper uses its live capture resources.
      [ "$daily_operation" != backup-verify ] || daily_args[1]=verify
      [ -z "$daily_backup_config" ] || daily_args+=(--config-file "$daily_backup_config")
      PYTHONDONTWRITEBYTECODE=1 exec /usr/bin/python3 \
        "$script_dir/lib/owner-beta-daily-backup.py" "${daily_args[@]}" ;;
  esac
  [ -z "$daily_from_commit" ] || daily_args+=(--from-commit "$daily_from_commit")
  # Shutdown bypasses unrelated Auth0/provider activation validators. The closed
  # controller still verifies installed manifests, ownership and its DB transport.
  PYTHONDONTWRITEBYTECODE=1 exec /usr/bin/python3 \
    "$script_dir/lib/owner-beta-daily-operations.py" "${daily_args[@]}"
fi

# Every legacy and daily operation addresses this same local daemon explicitly.
docker() {
  command env -u DOCKER_HOST -u DOCKER_CONTEXT -u DOCKER_TLS_VERIFY -u DOCKER_CERT_PATH \
    docker --host unix:///var/run/docker.sock "$@"
}

[ -f "$compose_file" ] && [ ! -L "$compose_file" ] || die "Compose file missing or symlinked: $compose_file"
[ -f "$env_file" ] && [ ! -L "$env_file" ] || blocked "production env file missing or symlinked: $env_file"
bash "$script_dir/validate-production-config.sh" --scope "$scope" --env-file "$env_file"

# Reuse the validator's non-evaluating dotenv contract. In particular, never
# source the env file: a shell interpolation must not become an operator action.
dotenv_load "$env_file" || die "cannot parse production env file: $env_file"
data_dir=$(dotenv_effective_get LAGRANGE_DATA_DIR)
[ -n "$data_dir" ] || die 'production env is missing LAGRANGE_DATA_DIR'
[[ "$data_dir" = /* ]] || die 'LAGRANGE_DATA_DIR must be absolute'
if ! kis_read_compose_configure "$root"; then
  die "$KIS_READ_COMPOSE_ERROR"
fi
command -v docker >/dev/null 2>&1 || blocked 'docker is not installed'
docker compose version >/dev/null 2>&1 || blocked 'Docker Compose v2 is unavailable'
owner_intraday_quotes_mode=$KIS_READ_COMPOSE_OWNER_INTRADAY_QUOTES_MODE
owner_intraday_quote_transport=$KIS_READ_COMPOSE_QUOTE_TRANSPORT
kis_read_coordination_mode=$KIS_READ_COMPOSE_COORDINATION_MODE
owner_intraday_session_windows_source=$KIS_READ_COMPOSE_SESSION_WINDOWS_SOURCE
owner_beta_access_mode=$(dotenv_effective_get OWNER_BETA_ACCESS_MODE)
[ -n "$owner_beta_access_mode" ] || owner_beta_access_mode=disabled
owner_beta_paper_mode=$(dotenv_effective_get OWNER_BETA_PAPER_MODE)
[ -n "$owner_beta_paper_mode" ] || owner_beta_paper_mode=disabled
case "$owner_beta_paper_mode" in
  disabled) ;;
  *) blocked 'owner_beta_paper_enabled_release_gate_closed' ;;
esac
owner_equity_v2_runtime_mode=$(dotenv_effective_get OWNER_EQUITY_V2_RUNTIME_MODE)
[ -n "$owner_equity_v2_runtime_mode" ] || owner_equity_v2_runtime_mode=disabled

if [ "$refresh_intraday" -eq 1 ] && [ "$owner_intraday_quote_transport" != rest ]; then
  die 'market_stream_requires_refresh_market_stream'
fi
if [ "$refresh_market_stream" -eq 1 ]; then
  [ "$kis_read_coordination_mode" = shared_required ] ||
    die 'refresh_market_stream_requires_shared'
  [ "$owner_equity_v2_runtime_mode" = owner_only ] ||
    die 'refresh_market_stream_requires_owner_equity_v2_owner_only'
fi

if [ "$refresh_intraday" -eq 1 ] || [ "$bootstrap_intraday_calendar" -eq 1 ]; then
  [ "$owner_intraday_quotes_mode" = owner_only ] ||
    die 'refresh_intraday_requires_owner_only'
  [ "$kis_read_coordination_mode" = shared_required ] ||
    die 'refresh_intraday_requires_shared'
  [ "$owner_intraday_session_windows_source" = operational_v1 ] ||
    die 'refresh_intraday_requires_operational'
  [ "$owner_equity_v2_runtime_mode" = owner_only ] ||
    die 'refresh_intraday_requires_owner_equity_v2_owner_only'
fi

if [ "$mode" != plan ]; then
  # Host preparation remains a distinct operator action. The release workflow
  # only verifies it and never silently provisions directories or secrets.
  LAGRANGE_DATA_ROOT="$data_dir" bash "$script_dir/provision-linux.sh" --preflight
fi

cleanup_release_override() {
  [ -z "${release_override:-}" ] || rm -f -- "$release_override"
  [ -z "${simulation_api_override:-}" ] || rm -f -- "$simulation_api_override"
}

load_installed_release_manifest() {
  local current_link expected_root manifest
  [ "$scope" = release ] ||
    die 'internal installed-release manifest guard misuse'
  [ "$(id -u)" -eq 0 ] || die 'installed release operation must run as root'
  [ "$compose_file" = "$default_compose_file" ] ||
    die 'release --apply must use the installed release Compose file'
  [ "$env_file" = "$default_env_file" ] ||
    die 'release --apply must use the installed protected Compose env file'

  source "$script_dir/lib/release-image-manifest.sh"
  release_image_manifest_require_absolute_path "$release_root" release-root ||
    die "$RELEASE_IMAGE_MANIFEST_ERROR"
  [ -d "$release_root" ] && [ ! -L "$release_root" ] ||
    die 'release-root is absent or symlinked'
  if ! release_image_manifest_trusted_directory "$release_root" release-root; then
    die "$RELEASE_IMAGE_MANIFEST_ERROR"
  fi
  release_commit=$(dotenv_effective_get LAGRANGE_CODE_COMMIT)
  release_image_manifest_is_commit "$release_commit" ||
    die 'installed release env has no exact LAGRANGE_CODE_COMMIT'
  expected_root=$release_root/releases/$release_commit
  [ "$root" = "$expected_root" ] ||
    die 'release --apply must execute the installed current release script'
  current_link=$release_root/current
  [ -L "$current_link" ] || die 'installed release current link is missing'
  [ "$(readlink -- "$current_link")" = "releases/$release_commit" ] ||
    die 'installed release current link does not match manifest commit'
  [ -f "$compose_file" ] && [ ! -L "$compose_file" ] ||
    die 'installed release Compose file is missing or symlinked'
  if ! release_image_manifest_trusted_file "$env_file" installed-release-env; then
    die "$RELEASE_IMAGE_MANIFEST_ERROR"
  fi
  manifest=$root/.lagrange-release-manifest
  if ! release_image_manifest_trusted_file "$manifest" installed-release-manifest; then
    die "$RELEASE_IMAGE_MANIFEST_ERROR"
  fi
  if ! release_image_manifest_load "$manifest" "$release_commit"; then
    die "$RELEASE_IMAGE_MANIFEST_ERROR"
  fi
}

load_service_status_policy() {
  [ "$scope" = release ] && [ "$mode" = apply ] ||
    die 'internal service-status policy guard misuse'
  source "$script_dir/lib/release-compose-policy.sh"
  release_compose_policy_load "$release_root" "$root" "$release_commit" ||
    die 'service-status policy receipt does not match the installed release'
  service_status_mode=$RELEASE_COMPOSE_POLICY_MODE
  service_status_project=$RELEASE_COMPOSE_POLICY_PROJECT
}

validate_service_status_daemon_gate() {
  local result
  [ "$scope" = release ] && [ "$mode" = apply ] && [ "$service_status_mode" = daemon ] ||
    die 'internal service-status daemon gate misuse'
  result=$(/usr/bin/python3 "$root/scripts/ops/lib/service-status-policy.py" daemon-gate \
    --commit "$release_commit") ||
    die 'service-status daemon conflicts with the active daily timer'
  [ "$result" = 'DAEMON_MODE_GATE: PASS' ] ||
    die 'service-status daemon gate returned an invalid result'
}

acquire_daily_release_lock() {
  local lock before after
  lock=$release_root/.lagrange-release.lock
  if [ ! -e "$lock" ] && [ ! -L "$lock" ]; then
    (umask 077; set -o noclobber; : >"$lock") ||
      die 'cannot create exclusive release lock'
  fi
  release_image_manifest_trusted_file "$lock" release-lock ||
    die "$RELEASE_IMAGE_MANIFEST_ERROR"
  [ "$(stat -c '%h:%s' -- "$lock")" = 1:0 ] ||
    die 'release lock must be empty and single-link'
  before=$(stat -c '%d:%i:%u:%g:%a:%h:%s' -- "$lock") ||
    die 'cannot inspect release lock'
  exec {release_lock_fd}<>"$lock" || die 'cannot open release lock'
  after=$(stat -Lc '%d:%i:%u:%g:%a:%h:%s' -- "/proc/$$/fd/$release_lock_fd") ||
    die 'cannot inspect opened release lock'
  [ "$before" = "$after" ] || die 'release lock identity changed'
  flock --exclusive --nonblock "$release_lock_fd" ||
    die 'another release installation is active'
  [ "$(stat -c '%d:%i:%u:%g:%a:%h:%s' -- "$lock")" = "$before" ] ||
    die 'release lock identity changed'
}


daily_release_guard() {
  local operation=$1
  local -a arguments=(--operation "$operation" --mode apply --install-root "$release_root"
    --lock-fd "$release_lock_fd")
  [ -z "$daily_from_commit" ] || arguments+=(--from-commit "$daily_from_commit")
  if [ "$operation" = guard-nightly-api ]; then
    arguments+=(--expected-nightly-daily-control "$simulation_resume_daily_control")
    if [ -n "$simulation_resume_paper_origin" ]; then
      arguments+=(--expected-nightly-paper-origin "$simulation_resume_paper_origin")
    fi
  fi
  PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 "$script_dir/lib/owner-beta-daily-operations.py" \
    "${arguments[@]}" || die 'daily release is not quiescent'
}

prepare_installed_release_manifest() {
  [ "$scope" = release ] && [ "$mode" = apply ] ||
    die 'internal installed-release manifest guard misuse'
  load_installed_release_manifest
  release_override=$(mktemp -- "$release_root/.release-image-override.$release_commit.XXXXXX") ||
    die 'cannot create temporary immutable image override'
  chmod 0600 -- "$release_override"
  if ! release_image_manifest_write_compose_override "$release_override"; then
    die "cannot write temporary immutable image override: $RELEASE_IMAGE_MANIFEST_ERROR"
  fi
  [ "$(stat -c '%u:%g:%a' -- "$release_override")" = 0:0:600 ] ||
    die 'temporary immutable image override metadata is unsafe'
  trap cleanup_release_override EXIT
}

inspect_manifest_image() {
  local service=$1 expected_id=$2 expected_revision=$3 inspected actual_id actual_revision
  inspected=$(docker image inspect \
    --format '{{.Id}}|{{index .Config.Labels "org.opencontainers.image.revision"}}' \
    "$expected_id") || die "manifest image is absent locally: $service"
  case "$inspected" in
    *'|'*) ;;
    *) die "manifest image inspection omitted its revision label: $service" ;;
  esac
  actual_id=${inspected%%|*}
  actual_revision=${inspected#*|}
  release_image_manifest_is_image_id "$actual_id" ||
    die "manifest image returned a non-local image_id: $service"
  [ "$actual_id" = "$expected_id" ] ||
    die "manifest image_id mismatch: $service"
  [ "$actual_revision" = "$expected_revision" ] ||
    die "manifest image revision mismatch: $service"
}

verify_manifest_images() {
  local service expected_id expected_revision
  release_image_manifest_loaded_state_is_valid || die 'release image manifest state is invalid'
  # Use the loaded manifest's closed V2/12 or V3/13 ordered set. The V3
  # simulation image must be verified even while its profile remains OFF.
  for service in "${RELEASE_IMAGE_MANIFEST_LOADED_SERVICES[@]}"; do
    expected_id=${RELEASE_IMAGE_MANIFEST_IDS[$service]:-}
    expected_revision=${RELEASE_IMAGE_MANIFEST_REVISIONS[$service]:-}
    release_image_manifest_is_image_id "$expected_id" ||
      die "manifest lacks an exact image_id: $service"
    release_image_manifest_is_commit "$expected_revision" ||
      die "manifest lacks an exact revision: $service"
    inspect_manifest_image "$service" "$expected_id" "$expected_revision"
  done
}

run_owner_beta_approval_gate() {
  local wrapper output
  [ "$owner_beta_access_mode" = owner_only ] || return 0
  [ "$owner_beta_paper_mode" = disabled ] || blocked 'owner_beta_paper_enabled_release_gate_closed'
  wrapper=$root/scripts/ops/kis-historical-price-beta-artifact.sh
  [ -f "$wrapper" ] && [ ! -L "$wrapper" ] && [ -x "$wrapper" ] ||
    blocked 'owner_beta_approval_wrapper_unavailable'

  # The installed wrapper binds this request to the same current release,
  # exact research-worker image ID/revision, embedded registry, and dedicated
  # read-only artifact mount. Discard its diagnostics and never repeat the
  # artifact identity or approval hashes in this release workflow's output.
  output=$("$wrapper" --approval-check 2>/dev/null) ||
    blocked 'owner_beta_artifact_not_approved'
  [[ "$output" =~ ^HISTORICAL_PRICE_BETA_APPROVAL\ status=ok\ operation=check\ approval_registry_sha256=sha256:[0-9a-f]{64}\ approval_status=APPROVED\ audience=OWNER_ONLY\ vendor_snapshot=true\ strict_pit=false\ capability=PRICE_RETURN_ONLY\ materialization_status=MATERIALIZED\ registration_status=UNREGISTERED\ publication_status=NOT_PUBLISHED\ instrument_count=11\ session_count=2452\ bar_count=26972$ ]] ||
    blocked 'owner_beta_artifact_not_approved'
  printf 'OWNER_BETA_RELEASE_GATE: PASS access=owner_only paper=disabled\n'
}

run_owner_equity_v2_release_gate() {
  [ "$owner_equity_v2_runtime_mode" = owner_only ] || return 0
  [ "$mode" = apply ] || return 0
  [ "${OWNER_EQUITY_V2_ROLLOUT_CONFIRM:-}" = \
    I_UNDERSTAND_OWNER_EQUITY_V2_READ_ONLY_KIS_CALLS ] ||
    blocked 'owner_equity_v2_rollout_confirmation_required'
  printf 'OWNER_EQUITY_V2_RELEASE_GATE: PASS mode=owner_only confirmation=process_local\n'
}

run_owner_market_stream_release_gate() {
  [ "$mode" = apply ] && [ "$owner_intraday_quotes_mode" = owner_only ] &&
    [ "$owner_intraday_quote_transport" = market_ws ] || return 0
  # The existing REST-only acknowledgement does not authorize a market WS
  # connection. Grant, rights, state and current-day proof remain separate
  # runtime gates; this process-local acknowledgement does not create them.
  [ "${OWNER_MARKET_STREAM_ROLLOUT_CONFIRM:-}" = \
    I_UNDERSTAND_OWNER_MARKET_STREAM_READ_ONLY_WS_CALLS ] ||
    blocked 'owner_market_stream_rollout_confirmation_required'
  printf 'OWNER_MARKET_STREAM_RELEASE_GATE: PASS confirmation=process_local\n'
}

verify_running_container() {
  local service=$1 current_running=${2:-0}
  local expected_id expected_revision container_id inspected actual_id actual_revision
  expected_id=${RELEASE_IMAGE_MANIFEST_IDS[$service]:-}
  expected_revision=${RELEASE_IMAGE_MANIFEST_REVISIONS[$service]:-}
  release_image_manifest_is_image_id "$expected_id" ||
    die "manifest lacks an exact image_id for persistent service: $service"
  release_image_manifest_is_commit "$expected_revision" ||
    die "manifest lacks an exact revision for persistent service: $service"
  if [ "$current_running" -eq 1 ]; then
    mapfile -t container_ids < <(compose ps --status running -q "$service")
  else
    mapfile -t container_ids < <(compose ps -q "$service")
  fi
  [ "${#container_ids[@]}" -eq 1 ] ||
    die "persistent service did not resolve to exactly one container: $service"
  container_id=${container_ids[0]}
  [[ "$container_id" =~ ^[0-9A-Za-z][0-9A-Za-z_.-]*$ ]] ||
    die "persistent service returned an invalid container identifier: $service"
  inspected=$(docker inspect \
    --format '{{.Image}}|{{index .Config.Labels "org.opencontainers.image.revision"}}' \
    "$container_id") || die "cannot inspect persistent service container: $service"
  case "$inspected" in
    *'|'*) ;;
    *) die "persistent service inspection omitted its revision label: $service" ;;
  esac
  actual_id=${inspected%%|*}
  actual_revision=${inspected#*|}
  release_image_manifest_is_image_id "$actual_id" ||
    die "persistent service returned a non-local image_id: $service"
  [ "$actual_id" = "$expected_id" ] ||
    die "persistent service image_id mismatch: $service"
  [ "$actual_revision" = "$expected_revision" ] ||
    die "persistent service image revision mismatch: $service"
}

compose() {
  local -a files=(--env-file "$env_file" -f "$compose_file")
  local -a project_args=()
  files+=("${KIS_READ_COMPOSE_FILE_ARGS[@]}")
  if [ "$simulation_resume_daily_api" -eq 1 ]; then
    [ -n "$simulation_daily_config_sha256" ] || die 'verified Daily config is absent'
    local -x LAGRANGE_DAILY_VERIFIED_CONFIG_SHA256=$simulation_daily_config_sha256
    files+=(-f "$root/deploy/compose/compose.owner-beta-daily.yml")
  fi
  [ -z "$release_override" ] || files+=(-f "$release_override")
  [ -z "$simulation_api_override" ] || files+=(-f "$simulation_api_override")
  if [ "$service_status_mode" != absent ]; then
    files+=(-f "$root/deploy/compose/compose.service-status.yml")
    project_args=(-p "$service_status_project")
  fi
  if [ "$retained_eod_publication" -eq 1 ]; then
    local retained_overlay=$root/deploy/compose/compose.retained-eod-publication.yml
    [ -f "$retained_overlay" ] && [ ! -L "$retained_overlay" ] ||
      die 'retained-EOD Compose overlay is missing or symlinked'
    files+=(-f "$retained_overlay")
    project_args=(-p "$RELEASE_COMPOSE_PROJECT")
  fi
  # The range profile is never selected here. The live profile is explicitly
  # disabled rather than inheriting a shell/ambient COMPOSE_PROFILES value.
  # These process-local, fail-closed sentinels exist only for inactive Compose
  # interpolation; they are never written to .env.
  if [ "$scope" = infrastructure ]; then
    COMPOSE_PARALLEL_LIMIT=1 \
    RESEARCH_APP_ENV=infrastructure-disabled \
    RESEARCH_ENTITLEMENT_REFERENCE=infrastructure-disabled \
    BACKTEST_MIN_FREE_BYTES=0 \
    BACKTEST_MAX_QUEUED_BACKTESTS=0 \
    BACKTEST_RECONCILE_GRACE_SECS=0 \
    BACKTEST_RECONCILE_INTERVAL_SECS=0 \
      RANGE_RAW_BATCH_ID=compose-config-disabled \
      COMPOSE_PROFILES= \
      release_compose_cli "${files[@]}" "${project_args[@]}" "$@"
  else
    COMPOSE_PARALLEL_LIMIT=1 \
      RANGE_RAW_BATCH_ID=compose-config-disabled \
      COMPOSE_PROFILES= \
      release_compose_cli "${files[@]}" "${project_args[@]}" "$@"
  fi
}

release_compose_cli() {
  if [ "$retained_eod_publication" -eq 1 ]; then
    command env -u DOCKER_HOST -u DOCKER_CONTEXT -u DOCKER_TLS_VERIFY -u DOCKER_CERT_PATH \
      -u COMPOSE_FILE -u COMPOSE_PROJECT_NAME -u COMPOSE_PROFILES -u COMPOSE_ENV_FILES \
      -u COMPOSE_PATH_SEPARATOR \
      docker --host unix:///var/run/docker.sock compose "$@"
  else
    docker compose "$@"
  fi
}

verify_refresh_source() (
  # Keep the current target manifest arrays untouched. A transition may select
  # only another trusted manifest in the same installed releases directory.
  if [ -n "$refresh_from_commit" ]; then
    previous_manifest=$release_root/releases/$refresh_from_commit/.lagrange-release-manifest
    release_image_manifest_trusted_file "$previous_manifest" refresh-source-manifest ||
      die "$RELEASE_IMAGE_MANIFEST_ERROR"
    release_image_manifest_load "$previous_manifest" "$refresh_from_commit" ||
      die "$RELEASE_IMAGE_MANIFEST_ERROR"
  fi
  verify_running_container api-server 1
  if [ "$preserve_owner_v2" -eq 1 ]; then
    verify_preserved_owner_source
  else
    verify_running_container owner-equity-v2-runner 1
  fi
  if [ "$refresh_market_stream" -eq 1 ]; then
    verify_running_container web 1
  fi
)

verify_preserved_owner_source() (
  local owner_commit owner_manifest
  owner_commit=${preserved_owner_from_commit:-$refresh_from_commit}
  owner_manifest=$release_root/releases/$owner_commit/.lagrange-release-manifest
  release_image_manifest_trusted_file "$owner_manifest" preserved-owner-source-manifest ||
    die "$RELEASE_IMAGE_MANIFEST_ERROR"
  release_image_manifest_load "$owner_manifest" "$owner_commit" ||
    die "$RELEASE_IMAGE_MANIFEST_ERROR"
  verify_running_container owner-equity-v2-runner 1
)

verify_preserved_owner_config() (
  local key previous_env owner_commit
  local -A target=()
  for key in "${!DOTENV_VALUES[@]}"; do target[$key]=${DOTENV_VALUES[$key]}; done
  owner_commit=${preserved_owner_from_commit:-$refresh_from_commit}
  previous_env=$release_root/releases/$owner_commit/deploy/compose/.env
  release_image_manifest_trusted_file "$previous_env" refresh-source-env ||
    die "$RELEASE_IMAGE_MANIFEST_ERROR"
  dotenv_load "$previous_env" || die 'cannot parse refresh source env'
  [ "$(dotenv_get LAGRANGE_CODE_COMMIT)" = "$owner_commit" ] ||
    die 'refresh source env commit mismatch'
  # The supplier is a separately disabled process, never an Owner V2 input.
  # Compare every other literal, including missing keys, without printing values.
  for key in "${!target[@]}" "${!DOTENV_VALUES[@]}"; do
    case "$key" in LAGRANGE_CODE_COMMIT|RESEARCH_R2_ACTION_SUPPLY_CONFIG_HEX) continue ;; esac
    [ "${target[$key]+set}" = "${DOTENV_VALUES[$key]+set}" ] &&
      [ "${target[$key]-}" = "${DOTENV_VALUES[$key]-}" ] ||
      die "preserved owner runtime env differs: $key"
  done
)

preserved_owner_identity() {
  local id
  id=$(compose ps --status running -q owner-equity-v2-runner)
  [[ "$id" =~ ^[0-9A-Za-z][0-9A-Za-z_.-]*$ ]] || die 'preserved owner identity is ambiguous'
  docker inspect --format '{{.Id}}|{{.State.StartedAt}}' "$id"
}

run_intraday_refresh() {
  # The trusted manifest remains the source of image IDs/revisions for every
  # mode. Plan/preflight inspect only; apply must prove all targeted running
  # targets before the first mutating Compose up.
  verify_manifest_images
  if [ "$preserve_owner_v2" -eq 1 ]; then verify_preserved_owner_config; fi
  if [ -n "$refresh_from_commit" ] && [ "$mode" != apply ]; then
    verify_refresh_source
  fi
  if [ "$mode" = plan ]; then
    if [ "$preserve_owner_v2" -eq 1 ]; then
      echo 'COMPOSE_REFRESH_WEB_API_ORDER: verify source API/Web/Owner; recreate Web then API; preserve exact Owner container/start/source revision'
      echo 'PLAN_ONLY: no service mutation or provider/network call made'
      return 0
    fi
    if [ "$refresh_market_stream" -eq 1 ]; then
      cat <<'EOF'
COMPOSE_REFRESH_MARKET_STREAM_ORDER:
  1. validate the installed current release and every trusted manifest image_id/revision
  2. verify running api-server, web and owner V2 against current, or the explicit installed source commit
  3. recreate api-server, then web, then owner-equity-v2-runner; verify each actual image_id/revision
Quotes-off rollback uses the same order. Active WS requires the separate process-local acknowledgement.
No build, migration, bootstrap, grant/proof/state creation, cache/quota deletion, or live profile is allowed.
EOF
      echo 'Active WS requires OWNER_MARKET_STREAM_ROLLOUT_CONFIRM=I_UNDERSTAND_OWNER_MARKET_STREAM_READ_ONLY_WS_CALLS'
    else
      cat <<'EOF'
COMPOSE_REFRESH_INTRADAY_ORDER:
  1. validate the installed current release and every trusted manifest image_id/revision
  2. verify currently running api-server and owner-equity-v2-runner identities
  3. recreate api-server, then verify its actual image_id/revision
  4. recreate owner-equity-v2-runner, then verify its actual image_id/revision
No build, migration, bootstrap, other service startup, provider call, cache/quota deletion, or live profile is allowed.
EOF
    fi
    echo 'PLAN_ONLY: no service mutation or provider/network call made'
    return 0
  fi
  if [ "$mode" = preflight ]; then
    if [ "$refresh_market_stream" -eq 1 ]; then
      echo 'COMPOSE_REFRESH_MARKET_STREAM_PREFLIGHT: PASS (no service mutation or provider/network call made)'
    else
      echo 'COMPOSE_REFRESH_INTRADAY_PREFLIGHT: PASS (no service mutation or provider/network call made)'
    fi
    return 0
  fi

  verify_refresh_source
  run_owner_equity_v2_release_gate

  run_owner_market_stream_release_gate

  # Do not create the immutable override until all targeted running
  # services have passed their manifest identity gates. The second config
  # validation below binds the eventual Compose mutation to that override.
  if [ -z "$release_override" ]; then
    prepare_installed_release_manifest
    compose config --quiet || die 'Compose interpolation/config validation failed'
  fi

  if [ "$preserve_owner_v2" -eq 1 ]; then
    local owner_before
    owner_before=$(preserved_owner_identity) || die 'cannot bind preserved owner'
    compose up --no-build --pull never --no-deps --force-recreate --wait web
    verify_running_container web 1
    compose up --no-build --pull never --no-deps --force-recreate --wait api-server
    verify_running_container api-server 1
    verify_preserved_owner_source
    [ "$(preserved_owner_identity)" = "$owner_before" ] || die 'preserved owner container/start changed'
    compose ps
    echo 'COMPOSE_REFRESH_WEB_API: PASS (Web then API refreshed; exact source Owner V2 preserved)'
    return 0
  fi

  compose up --no-build --pull never --no-deps --force-recreate --wait api-server
  verify_running_container api-server 1
  if [ "$refresh_market_stream" -eq 1 ]; then
    compose up --no-build --pull never --no-deps --force-recreate --wait web
    verify_running_container web 1
  fi
  compose up --no-build --pull never --no-deps --force-recreate --wait owner-equity-v2-runner
  verify_running_container owner-equity-v2-runner 1
  compose ps
  if [ "$refresh_market_stream" -eq 1 ]; then
    echo 'COMPOSE_REFRESH_MARKET_STREAM: PASS (API, Web and owner V2 recreated sequentially with immutable image IDs)'
  else
    echo 'COMPOSE_REFRESH_INTRADAY: PASS (API and owner-equity-v2-runner recreated sequentially with immutable image IDs)'
  fi
}

run_intraday_calendar_bootstrap() {
  local calendar_date worker_id worker_status
  local -a calendar_command=(--calendar-once --date)
  calendar_date=$(TZ=Asia/Seoul date +%F)
  verify_manifest_images
  if [ "$mode" = plan ]; then
    if [ "$calendar_reuse_existing_source" -eq 1 ]; then
      echo "CALENDAR_BOOTSTRAP_PLAN: date=$calendar_date mode=reuse-existing-source"
    else
      echo "CALENDAR_BOOTSTRAP_PLAN: date=$calendar_date mode=explicit source_batch_id=$calendar_source_batch_id"
    fi
    echo 'PLAN_ONLY: validate the current immutable release; require the research daemon stopped; run one calendar-only command with the research_writer role'
    return 0
  fi
  worker_id=$(compose ps -aq research-worker) || die 'cannot inspect research daemon'
  if [ -n "$worker_id" ]; then
    worker_status=$(docker inspect --format '{{.State.Status}}' "$worker_id") || die 'cannot inspect research daemon status'
    [ "$worker_status" = exited ] || [ "$worker_status" = created ] ||
      die 'calendar bootstrap requires the research daemon stopped'
  fi
  if [ "$mode" = preflight ]; then
    echo 'CALENDAR_BOOTSTRAP_PREFLIGHT: PASS (no provider call or state mutation)'
    return 0
  fi
  run_owner_equity_v2_release_gate
  prepare_installed_release_manifest
  compose config --quiet || die 'Compose interpolation/config validation failed'
  calendar_command+=("$calendar_date")
  if [ "$calendar_reuse_existing_source" -eq 1 ]; then
    calendar_command+=(--reuse-existing-source)
  else
    calendar_command+=(--source-batch-id "$calendar_source_batch_id")
  fi
  compose run --rm --no-deps research-worker "${calendar_command[@]}"
  echo 'CALENDAR_BOOTSTRAP: PASS (exact-date calendar publication; no EOD curation or quote request)'
}

if [ "$refresh_intraday" -eq 1 ] || [ "$refresh_market_stream" -eq 1 ] ||
   [ "$bootstrap_intraday_calendar" -eq 1 ]; then
  load_installed_release_manifest
elif [ "$scope" = release ] && [ "$mode" = apply ]; then
  prepare_installed_release_manifest
fi

if [ "$scope" = release ] && [ "$mode" = apply ] && [ "$bootstrap_intraday_calendar" -eq 0 ]; then
  load_service_status_policy
fi

if [ "$retained_eod_publication" -eq 1 ]; then
  release_compose_project_select "$service_status_mode" "$service_status_project" \
    "$compose_file" "$(dotenv_get COMPOSE_PROJECT_NAME)" ||
    die "$RELEASE_COMPOSE_POLICY_ERROR"
  printf 'RETAINED_EOD_COMPOSE: project=%s overlay=compose.retained-eod-publication.yml\n' \
    "$RELEASE_COMPOSE_PROJECT"
fi

if [ "$scope" = release ] && [ "$mode" = apply ]; then
  acquire_daily_release_lock
  simulation_action=${simulation_operation:-inspect}
  if [ "$simulation_release_start" -eq 1 ]; then
    simulation_action=ready
    if [ "$simulation_resume_api_only" -eq 0 ]; then
      simulation_handoff_report_args+=(--report-handoff-bindings)
    fi
  fi
  simulation_outcome=$(/usr/bin/python3 "$script_dir/lib/owner-beta-simulation-operations.py" transition \
    --install-root "$release_root" --target-release "$root" --commit "$release_commit" \
    --lock-fd "$release_lock_fd" --action "$simulation_action" \
    "${simulation_resume_args[@]}" "${simulation_handoff_report_args[@]}") ||
    die 'simulation maintenance check failed'
  if [ -n "$simulation_operation" ]; then
    case "$simulation_outcome" in
      'SIMULATION_OPERATION: DRAINED_OFF'|'SIMULATION_OPERATION: LEGACY_OFF'|'SIMULATION_OPERATION: STARTED'|'SIMULATION_OPERATION: RECONCILED_OFF'|'SIMULATION_OPERATION: RECONCILED_WORKER_ABSENT'|'SIMULATION_OPERATION: RECONCILED_WORKER_STOPPED'|'SIMULATION_OPERATION: RELEASE_RETRY_READY'|'SIMULATION_OPERATION: RELEASE_START_OBSERVED') ;;
      *) die 'simulation drain returned an invalid result' ;;
    esac
    printf '%s\n' "$simulation_outcome"
    exit 0
  fi
  if [ "$simulation_release_start" -eq 1 ]; then
    if [ "$simulation_resume_api_only" -eq 0 ]; then
      if [[ "$simulation_outcome" =~ ^SIMULATION_OPERATION:\ RELEASE_START_READY\ source=([0-9a-f]{40})\ target=([0-9a-f]{40})$ ]]; then
        simulation_handoff_source_commit=${BASH_REMATCH[1]}
        simulation_handoff_target_commit=${BASH_REMATCH[2]}
      else
        die 'simulation release handoff identities are invalid'
      fi
      [ "$simulation_handoff_target_commit" = "$release_commit" ] ||
        die 'simulation release handoff target does not match this release'
      simulation_outcome='SIMULATION_OPERATION: RELEASE_START_READY'
    else
      [ "$simulation_outcome" = 'SIMULATION_OPERATION: RELEASE_START_READY' ] ||
        die 'simulation release start is not ready'
    fi
  else
    [ "$simulation_outcome" = 'SIMULATION_OPERATION: LEGACY_OFF' ] ||
    die 'simulation maintenance must remain OFF before release operations'
  fi
  daily_release_guard guard-processes
  if [ "$simulation_release_start" -eq 1 ] && [ "$simulation_resume_api_only" -eq 0 ] &&
     [ "$retained_eod_publication" -eq 0 ]; then
    resume_state_helper=$script_dir/lib/retained-eod-resume-state.py
    [ -f "$resume_state_helper" ] && [ ! -L "$resume_state_helper" ] ||
      die 'retained-EOD resume state helper is missing or symlinked'
    release_compose_project_select "$service_status_mode" "$service_status_project" \
      "$compose_file" "$(dotenv_get COMPOSE_PROJECT_NAME)" ||
      die "$RELEASE_COMPOSE_POLICY_ERROR"
    resume_overlay_decision=$(/usr/bin/python3 -I -S -B "$resume_state_helper" \
      --install-root "$release_root" --source-commit "$simulation_handoff_source_commit" \
      --target-commit "$simulation_handoff_target_commit" --commit "$release_commit" \
      --release-root "$root" --project "$RELEASE_COMPOSE_PROJECT") ||
      die 'retained-EOD timer and PostgreSQL network identity disagree'
    case "$resume_overlay_decision" in
      'RETAINED_EOD_RESUME: PRESERVE')
        retained_eod_publication=1
        printf 'RETAINED_EOD_COMPOSE: project=%s overlay=compose.retained-eod-publication.yml source=verified-existing-endpoint\n' \
          "$RELEASE_COMPOSE_PROJECT"
        ;;
      'RETAINED_EOD_RESUME: BASE') ;;
      *) die 'retained-EOD resume state returned an invalid result' ;;
    esac
  fi
  if [ "$simulation_resume_daily_api" -eq 1 ]; then
    source "$script_dir/lib/owner-beta-daily-release.sh"
    daily_release_parse_mode && [ "$DAILY_RELEASE_MODE" = owner_only ] ||
      die 'Daily API resume requires the verified owner-only config'
    simulation_daily_config_sha256=$(/usr/bin/python3 "$script_dir/lib/owner-beta-daily-release.py" verify \
      --release "$root" --commit "$release_commit") || die 'cannot verify Daily API resume config'
    [[ "$simulation_daily_config_sha256" =~ ^sha256:[0-9a-f]{64}$ ]] ||
      die 'invalid Daily API resume config hash'
  fi
  if [ "$refresh_intraday" -eq 1 ] || [ "$refresh_market_stream" -eq 1 ] ||
     [ "$bootstrap_intraday_calendar" -eq 1 ]; then
    daily_release_guard guard
  fi
fi

compose config --quiet || die 'Compose interpolation/config validation failed'

if [ "$bootstrap_intraday_calendar" -eq 1 ]; then
  run_intraday_calendar_bootstrap
  exit 0
fi

if [ "$refresh_intraday" -eq 1 ] || [ "$refresh_market_stream" -eq 1 ]; then
  run_intraday_refresh
  exit 0
fi

if [ "$service_status_mode" = daemon ]; then
  validate_service_status_daemon_gate
fi

if [ "$scope" = infrastructure ]; then
  cat <<'EOF'
COMPOSE_INFRASTRUCTURE_ORDER:
  1. build --pull=false db-role-bootstrap
  2. build --pull=false db-migrate
  3. up --wait postgres
  4. run --rm --no-deps db-role-bootstrap (exit code is the gate)
  5. run --rm --no-deps db-migrate (exit code is the gate)
  6. run --rm --no-deps research-raw-init (exit code is the gate)
  7. run --rm --no-deps research-schema-check (exit code is the gate)
  8. ps; hand off to the explicit backfill scope only after KIS credentials are available
No research-worker/API/Web/recommendation/candidate/backtest/Paper/reverse-proxy or live profile is started, and no provider/API call is made.
EOF
elif [ "$scope" = backfill ]; then
  cat <<'EOF'
COMPOSE_BACKFILL_BOOTSTRAP_ORDER:
  1. build --pull=false db-role-bootstrap
  2. build --pull=false db-migrate
  3. build --pull=false research-worker (worker image only; no worker daemon)
  4. up --wait postgres
  5. run --rm --no-deps db-role-bootstrap (exit code is the gate)
  6. run --rm --no-deps db-migrate (exit code is the gate)
  7. run --rm --no-deps research-raw-init (exit code is the gate)
  8. run --rm --no-deps research-schema-check (exit code is the gate)
  9. ps; run backfill-production.sh one-shot dates, then post-backfill-health.sh --scope backfill --check
No API/Web/recommendation/candidate/backtest/Paper/reverse-proxy or live profile is started.
EOF
else
  cat <<'EOF'
COMPOSE_RELEASE_ORDER:
  1. validate installed strict V2 manifest and every local image_id/revision
  2. generate a mode-0600 temporary Compose override (image: sha256:<id>; build reset)
  3. owner_only only: require the embedded-registry artifact approval before the first Compose up
  4. up --no-build --wait postgres
  5. run --rm --no-deps db-role-bootstrap and db-migrate (no --build)
  6. run --rm --no-deps research-raw-init and research-schema-check (no --build)
  7. up --no-build persistent local services; disabled leaves owner-beta-runner inactive and owner-equity-v2-runner inactive, while each owner_only service starts only after its separate gate; the existing Paper policy remains disabled and its scheduler selection is unchanged
  8. up --no-build reverse-proxy; ps
No serving image rebuild, manifest-less activation, range-raw profile, or live profile is allowed.
EOF
fi

if [ "$mode" = plan ]; then
  echo 'PLAN_ONLY: no build, migration, service start, or network call made'
  exit 0
fi
if [ "$mode" = preflight ]; then
  echo "PREFLIGHT: PASS (scope=$scope)"
  exit 0
fi

if [ "$scope" = infrastructure ]; then
  compose build --pull=false db-role-bootstrap
  compose build --pull=false db-migrate
  compose up --wait postgres
  compose run --rm --no-deps db-role-bootstrap
  compose run --rm --no-deps db-migrate
  compose run --rm --no-deps research-raw-init
  compose run --rm --no-deps research-schema-check
  compose ps
  echo 'COMPOSE_INFRASTRUCTURE: PASS (no worker daemon or provider/API call made; next run backfill after KIS credentials are available)'
  exit 0
fi

if [ "$scope" = backfill ]; then
  compose build --pull=false db-role-bootstrap
  compose build --pull=false db-migrate
  compose build --pull=false research-worker
  compose up --wait postgres
  compose run --rm --no-deps db-role-bootstrap
  compose run --rm --no-deps db-migrate
  compose run --rm --no-deps research-raw-init
  compose run --rm --no-deps research-schema-check
  compose ps
  echo 'COMPOSE_BACKFILL_BOOTSTRAP: PASS (worker image built; run backfill one-shots, then post-backfill-health.sh --scope backfill --check)'
  exit 0
fi

# Owner-beta serving release: optional owner-equity-v2 is added only after its
# separate owner gate. The helper above has bound Compose to the installed
# manifest; no mutable tag is used for these twelve local services.
verify_manifest_images
run_owner_beta_approval_gate
run_owner_equity_v2_release_gate
run_owner_market_stream_release_gate
if [ "$simulation_resume_api_only" -eq 0 ]; then
  compose up --no-build --wait postgres
  # The shared release lock stays held across this DB guard, migrations and startup.
  daily_release_guard guard
  verify_manifest_images
  compose run --rm --no-deps db-role-bootstrap
  compose run --rm --no-deps db-migrate
  compose run --rm --no-deps research-raw-init
  compose run --rm --no-deps research-schema-check
else
  # ready and begin-release independently check the stopped generations and DB
  # settlement. A same-release resume never brings up PostgreSQL or migrates it.
  if [ -n "$simulation_resume_daily_control" ]; then
    daily_release_guard guard-nightly-api
  else
    daily_release_guard guard
  fi
fi
verify_manifest_images
if [ "$simulation_release_start" -eq 1 ]; then
  simulation_outcome=$(/usr/bin/python3 "$script_dir/lib/owner-beta-simulation-operations.py" transition \
    --install-root "$release_root" --target-release "$root" --commit "$release_commit" \
    --lock-fd "$release_lock_fd" --action begin-release "${simulation_resume_args[@]}") || die 'simulation release start recheck failed'
  [[ "$simulation_outcome" =~ ^SIMULATION_OPERATION:\ RELEASE_START_BEGUN\ ([0-9a-f]{32})$ ]] ||
    die 'simulation release start recheck is invalid'
  simulation_api_attempt=${BASH_REMATCH[1]}
  simulation_api_override=$(mktemp -- "$release_root/.simulation-api-override.XXXXXX") ||
    die 'cannot stage simulation API identity'
  chmod 0600 -- "$simulation_api_override"
  cat >"$simulation_api_override" <<EOF
services:
  api-server:
    labels:
      org.lagrange.api-release-attempt: "$simulation_api_attempt"
EOF
fi
# The legacy ordering contract was `compose up --wait --no-deps api-server`;
# owner-beta additionally supplies --no-build before it reaches Docker.
compose up --no-build --wait --no-deps "$simulation_resume_service"
verify_running_container "$simulation_resume_service"
if [ "$simulation_release_start" -eq 1 ]; then
  simulation_outcome=$(/usr/bin/python3 "$script_dir/lib/owner-beta-simulation-operations.py" transition \
    --install-root "$release_root" --target-release "$root" --commit "$release_commit" \
    --lock-fd "$release_lock_fd" --action finish-release "${simulation_resume_args[@]}") || die 'simulation release handoff remains pending'
  [ "$simulation_outcome" = 'SIMULATION_OPERATION: RELEASE_START_FINISHED' ] || die 'simulation release handoff is invalid'
fi
if [ "$simulation_resume_api_only" -eq 1 ]; then
  echo 'COMPOSE_SIMULATION_API_RESUME: PASS'
  exit 0
fi
compose up --no-build --wait --no-deps web
verify_running_container web
# These services remain detached without --wait: their functional healthchecks
# require approved EOD/curated data. post-backfill-health.sh owns that gate;
# use post-backfill-health.sh --check only after the approved backfill path.
# The legacy ordering contract was `compose up --no-deps -d research-worker recommendation-runner candidate-runner`;
# owner-beta/V2 additionally supply --no-build before they reach Docker.
release_worker_services=(
  research-worker recommendation-runner candidate-runner
  nt-backtest-worker-1 nt-backtest-worker-2
)
if [ "$service_status_mode" = daily ]; then
  release_worker_services=(
    recommendation-runner candidate-runner nt-backtest-worker-1 nt-backtest-worker-2
  )
fi
if [ "$owner_beta_access_mode" = disabled ]; then
  release_worker_services+=(paper-scheduler)
elif [ "$owner_beta_access_mode" = owner_only ]; then
  # Explicitly target this profile service only after the immutable approval
  # gate above passed; ambient COMPOSE_PROFILES remains cleared in compose().
  if [ "$service_status_mode" = daily ]; then
    release_worker_services=(
      recommendation-runner candidate-runner owner-beta-runner
      nt-backtest-worker-1 nt-backtest-worker-2
    )
  else
    release_worker_services=(
      research-worker recommendation-runner candidate-runner owner-beta-runner
      nt-backtest-worker-1 nt-backtest-worker-2
    )
  fi
fi
if [ "$owner_equity_v2_runtime_mode" = owner_only ]; then
  # Explicitly target the V2 profile service only after its separate rollout
  # gate passed; ambient COMPOSE_PROFILES remains cleared in compose().
  release_worker_services+=(owner-equity-v2-runner)
fi
compose up --no-build --no-deps -d "${release_worker_services[@]}"
for service in "${release_worker_services[@]}"; do
  verify_running_container "$service"
done
compose up --no-build --wait --no-deps reverse-proxy
compose ps
echo 'COMPOSE_RELEASE: PASS (immutable manifest image IDs bound; run post-backfill-health.sh --scope release --check to assert data readiness)'

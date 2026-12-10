#!/usr/bin/env bash
# Once-daily, read-only KIS incremental EOD runner.
#
# --plan and --check never invoke the provider. --execute obtains the exact
# missing XKRX session list from the published DB snapshot and delegates one
# bounded invocation to backfill-production.sh. That existing path owns the
# research-worker process, TokenManager, chk-holiday snapshot, progress relay,
# and provider safety boundary.
set -euo pipefail

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$script_dir/../.." && pwd)
source "$script_dir/lib/dotenv.sh"
source "$script_dir/lib/db.sh"
source "$script_dir/lib/kis-read-compose.sh"

env_file=${LAGRANGE_ENV_FILE:-$root/deploy/compose/.env}
calendar_dir=${LAGRANGE_XKRX_CALENDAR_DIR:-${KIS_DAILY_CALENDAR_DIR:-/var/lib/lagrange/state/kis-daily/calendar}}
state_dir=${KIS_DAILY_STATE_DIR:-/var/lib/lagrange/state/backfill}
lock_file=${KIS_DAILY_LOCK_FILE:-/var/lib/lagrange/state/backfill/kis-daily.lock}
mode=plan
raw_source=0
action_supply=0
publish_retained_eod=0
raw_check_file=
action_supply_result_file=
max_sessions=10000
today=
range_start=
calendar_selection_file=
calendar_metadata_file=
calendar_identity_line=
calendar_id=
calendar_artifact_sha256=
calendar_artifact_size=
calendar_artifact_range=
calendar_session_count=0
calendar_non_session_count=0
db_snapshot_file=
db_parsed_file=
state_file=
run_identity=

usage() {
  cat <<'EOF'
Usage: scripts/ops/kis-daily-production.sh [--raw-source [--action-supply [--publish-retained-eod]]] [--plan|--check|--execute]

The default --plan validates only the literal production dotenv contract and
the protected operational XKRX calendar artifact. It makes no DB, Docker, or
provider call. Set LAGRANGE_XKRX_CALENDAR_DIR explicitly for a local checked-in
artifact review. --check validates the protected backfill configuration, reads one
published KRX/KR credentialed-EOD DB snapshot, and reports the exact missing
XKRX sessions without starting a worker. --execute takes the same snapshot,
then delegates the exact oldest-first missing list to one
research-worker --backfill-session-dates process through the existing
backfill-production.sh path.

The scheduled unit is 16:30 Asia/Seoul with Persistent=true. Execute requires
BACKFILL_CONFIRM_EXTERNAL=I_UNDERSTAND_READ_ONLY_KIS_CALLS and never enables a
live/order/account surface. State and lock paths are root-owned protected
paths; KIS credential values are not read by this wrapper.

--raw-source selects R2's current-session Raw collection, independent of the
legacy DB publication frontier. After 16:30 KST it verifies today's immutable
source in one provider-free worker; execute captures it only if absent. Closed
days are no-ops. Historical source recovery is an explicit bounded
backfill-production.sh --raw-source operation, not an inferred range. Raw
completion never claims R2 admission, civil-day action coverage, or readiness.
--action-supply additionally checks/captures one bounded civil-day action range
after EOD Raw is available. It requires --raw-source and protected explicit
RESEARCH_R2_ACTION_SUPPLY_CONFIG_HEX (lowercase hex of nonsecret JSON, compatible
with literal dotenv parsing). Its own durable daily reservation prevents
replay after failure. Check mode makes no reservation or provider call.
--publish-retained-eod additionally runs the exact-today retained SQL publisher
after verified Raw and successful action supply. It requires both flags above,
an exact release commit pin, and the explicit internal-network publisher profile.
The publisher cannot access KIS or Curated data. It may inspect retained Raw
and reconcile verified normalized orphans, while SQL publication remains
limited to the designated date. Plan/check remain observational. A manual
replay never creates timer-success evidence.
EOF
}

die() { echo "kis-daily-production: $*" >&2; exit 1; }
blocked() { echo "BLOCKED_EXTERNAL: $*" >&2; exit 2; }
invalid_config() {
  echo 'INVALID_CONFIG: KIS daily production configuration is malformed' >&2
  printf '  - %s\n' "$@" >&2
  exit 1
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --plan) mode=plan; shift ;;
    --check) mode=check; shift ;;
    --execute) mode=execute; shift ;;
    --raw-source) raw_source=1; shift ;;
    --action-supply) action_supply=1; shift ;;
    --publish-retained-eod) publish_retained_eod=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done
[ "$action_supply" -eq 0 ] || [ "$raw_source" -eq 1 ] ||
  die '--action-supply requires --raw-source'
[ "$publish_retained_eod" -eq 0 ] || { [ "$raw_source" -eq 1 ] && [ "$action_supply" -eq 1 ]; } ||
  die '--publish-retained-eod requires --raw-source --action-supply'

if [ "$publish_retained_eod" -eq 1 ] && [ "$mode" != plan ]; then
  retained_policy_helper=$script_dir/lib/release-compose-policy.sh
  [ -f "$retained_policy_helper" ] && [ ! -L "$retained_policy_helper" ] ||
    blocked 'RETAINED_PUBLICATION_POLICY_HELPER_MISSING; no worker, Docker, database, or KIS call was made'
  if ! source "$retained_policy_helper"; then
    blocked 'RETAINED_PUBLICATION_POLICY_HELPER_INVALID; no worker, Docker, database, or KIS call was made'
  fi
fi

cleanup() {
  rm -f -- "$calendar_selection_file" "$calendar_metadata_file" \
    "$db_snapshot_file" "$db_parsed_file" "$raw_check_file" "$action_supply_result_file"
}
trap cleanup EXIT

validate_absolute_path() {
  local path=$1 label=$2 probe
  [ -n "$path" ] || die "$label must not be empty"
  case "$path" in
    /*) ;;
    *) die "$label must be absolute: $path" ;;
  esac
  case "$path" in
    */../*|*/..) die "$label must not contain '..': $path" ;;
  esac
  probe=${path%/}
  [ -n "$probe" ] || probe=/
  while [ "$probe" != / ]; do
    [ ! -L "$probe" ] || die "$label must not traverse a symlink: $probe"
    probe=${probe%/*}
    [ -n "$probe" ] || probe=/
  done
}

validate_date() {
  local value=$1
  [[ "$value" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || return 1
  python3 - "$value" <<'PY'
import datetime as dt
import sys

value = sys.argv[1]
try:
    parsed = dt.date.fromisoformat(value)
except ValueError:
    raise SystemExit(1)
if parsed.isoformat() != value:
    raise SystemExit(1)
PY
}

today=$(TZ=Asia/Seoul date +%F)
validate_date "$today" || die 'Asia/Seoul current date is invalid'
validate_absolute_path "$env_file" production-env-file
validate_absolute_path "$calendar_dir" xkrx-calendar-directory

load_literal_env() {
  [ -f "$env_file" ] || blocked "production env file missing: $env_file"
  [ ! -L "$env_file" ] || die "production env file must not be a symlink: $env_file"
  if ! dotenv_load "$env_file"; then
    invalid_config "${DOTENV_ERRORS[@]}"
  fi
  local data_dir
  data_dir=$(dotenv_get LAGRANGE_DATA_DIR)
  [ -n "$data_dir" ] || invalid_config 'LAGRANGE_DATA_DIR is missing'
  [[ "$data_dir" = /* ]] || invalid_config 'LAGRANGE_DATA_DIR must be absolute'
  case "$data_dir" in
    */../*|*/..) invalid_config 'LAGRANGE_DATA_DIR must not contain ..' ;;
  esac
  if ! dotenv_validate_shell_overrides; then
    invalid_config "${DOTENV_SHELL_ERRORS[@]}"
  fi
}

load_calendar_selection() {
  local start_date=$1 end_date=$2
  validate_date "$start_date" || die 'calendar start date is invalid'
  validate_date "$end_date" || die 'calendar end date is invalid'
  calendar_selection_file=$(mktemp "${TMPDIR:-/tmp}/lagrange-kis-daily-sessions.XXXXXX") ||
    die 'cannot stage the XKRX session selection'
  calendar_metadata_file=$(mktemp "${TMPDIR:-/tmp}/lagrange-kis-daily-metadata.XXXXXX") ||
    die 'cannot stage the XKRX calendar metadata'
  if ! python3 "$root/scripts/ops/xkrx-calendar-bootstrap.py" \
    --emit-sessions --start "$start_date" --end "$end_date" \
    --output-dir "$calendar_dir" >"$calendar_selection_file" 2>"$calendar_metadata_file"; then
    blocked 'XKRX scheduler artifact validation failed; no DB, Docker, worker, or KIS call was made'
  fi

  if ! calendar_identity_line=$(python3 - "$calendar_metadata_file" \
    "$calendar_selection_file" "$start_date" "$end_date" <<'PY'
import datetime as dt
import json
import re
import sys
from pathlib import Path

metadata_path, selection_path, start_text, end_text = sys.argv[1:]
try:
    start = dt.date.fromisoformat(start_text)
    end = dt.date.fromisoformat(end_text)
except ValueError as exc:
    raise SystemExit(f"invalid requested range: {exc}")
if end < start:
    raise SystemExit("requested calendar range is reversed")

metadata_lines = Path(metadata_path).read_text(encoding="utf-8").splitlines()
if len(metadata_lines) != 1:
    raise SystemExit("XKRX emitter metadata must contain exactly one JSON line")
try:
    metadata = json.loads(metadata_lines[0])
except json.JSONDecodeError as exc:
    raise SystemExit(f"XKRX emitter metadata is not valid JSON: {exc}")
if not isinstance(metadata, dict) or metadata.get("schema") != "xkrx-historical-session-selection-v1":
    raise SystemExit("XKRX emitter metadata schema is invalid")
if metadata.get("requested_range") != {"start": start.isoformat(), "end": end.isoformat()}:
    raise SystemExit("XKRX emitter metadata requested range mismatch")
artifact_range = metadata.get("artifact_range")
if not isinstance(artifact_range, dict):
    raise SystemExit("XKRX emitter metadata artifact range is invalid")
try:
    artifact_start = dt.date.fromisoformat(artifact_range["start"])
    artifact_end = dt.date.fromisoformat(artifact_range["end"])
except (KeyError, TypeError, ValueError) as exc:
    raise SystemExit(f"XKRX emitter metadata artifact range is invalid: {exc}")
if not artifact_start <= start <= end <= artifact_end:
    raise SystemExit("requested range is outside the validated XKRX artifact range")
calendar_id = metadata.get("calendar_id")
artifact_sha = metadata.get("artifact_sha256")
artifact_size = metadata.get("artifact_size_bytes")
if not isinstance(calendar_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,127}", calendar_id):
    raise SystemExit("XKRX calendar id is invalid")
if not isinstance(artifact_sha, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", artifact_sha):
    raise SystemExit("XKRX artifact SHA-256 is invalid")
if not isinstance(artifact_size, int) or artifact_size <= 0:
    raise SystemExit("XKRX artifact size is invalid")
try:
    session_count = int(metadata["session_count"])
    non_session_count = int(metadata["skipped_non_session_count"])
except (KeyError, TypeError, ValueError) as exc:
    raise SystemExit(f"XKRX selection counts are invalid: {exc}")
if session_count < 0 or non_session_count < 0:
    raise SystemExit("XKRX selection counts are negative")
if session_count + non_session_count != (end - start).days + 1:
    raise SystemExit("XKRX selection counts do not cover the requested civil range")

dates = Path(selection_path).read_text(encoding="ascii").splitlines()
if any(not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) for value in dates):
    raise SystemExit("XKRX session selection contains a malformed date")
for value in dates:
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError:
        raise SystemExit("XKRX session selection contains an impossible date")
    if parsed.isoformat() != value:
        raise SystemExit("XKRX session selection contains a non-canonical date")
if dates != sorted(dates) or len(dates) != len(set(dates)) or len(dates) != session_count:
    raise SystemExit("XKRX session selection is not sorted, unique, or count-matched")
if any(not (start.isoformat() <= value <= end.isoformat()) for value in dates):
    raise SystemExit("XKRX session selection escapes the requested range")
print("\t".join((
    calendar_id,
    artifact_sha,
    str(artifact_size),
    f"{artifact_start}..{artifact_end}",
    str(session_count),
    str(non_session_count),
)))
PY
  ); then
    blocked 'XKRX scheduler metadata or session list failed closed; no DB, Docker, worker, or KIS call was made'
  fi
  IFS=$'\t' read -r calendar_id calendar_artifact_sha256 calendar_artifact_size \
    calendar_artifact_range calendar_session_count calendar_non_session_count <<<"$calendar_identity_line"
}

ensure_state_directory() {
  local path=$1 probe=$1
  [ "$(id -u)" -eq 0 ] || blocked 'execute must run as root for protected state and lock files'
  validate_absolute_path "$path" protected-state-directory
  [ "$path" != / ] || blocked 'protected state directory is too broad'

  local -a missing=()
  while [ "$probe" != / ]; do
    [ ! -L "$probe" ] || blocked "protected state directory must not traverse a symlink: $probe"
    if [ -e "$probe" ]; then
      [ -d "$probe" ] || blocked "protected state ancestor is not a directory: $probe"
      break
    fi
    missing+=("$probe")
    probe=${probe%/*}
    [ -n "$probe" ] || probe=/
  done

  local existing=$probe shape uid gid mode index current
  while [ "$existing" != / ]; do
    [ ! -L "$existing" ] || blocked "protected state ancestor is a symlink: $existing"
    if [ -e "$existing" ]; then
      [ -d "$existing" ] || blocked "protected state ancestor is not a directory: $existing"
      shape=$(stat -Lc '%u:%g:%a' -- "$existing") || blocked "cannot inspect protected state ancestor: $existing"
      IFS=: read -r uid gid mode <<<"$shape"
      [ "$uid" = 0 ] && [ "$gid" = 0 ] || blocked "protected state ancestor must be root:root: $existing"
      (( 8#$mode & 0022 )) && blocked "protected state ancestor is group/other writable: $existing"
    fi
    existing=${existing%/*}
    [ -n "$existing" ] || existing=/
  done

  for ((index=${#missing[@]} - 1; index >= 0; index--)); do
    current=${missing[index]}
    [ ! -e "$current" ] && [ ! -L "$current" ] || blocked "protected state directory appeared during safe creation: $current"
    mkdir -- "$current" || blocked "cannot create protected state directory: $current"
    chown root:root -- "$current" || blocked "cannot set protected state owner: $current"
    chmod 0700 -- "$current" || blocked "cannot set protected state mode: $current"
  done

  shape=$(stat -Lc '%u:%g:%a:%F' -- "$path") || blocked "cannot inspect protected state directory: $path"
  [ "$shape" = '0:0:700:directory' ] || blocked 'protected state directory must be root:root mode 0700'
}

protected_file_blocked() {
  local label=$1 detail=$2
  if [ "$label" = daily-state ]; then
    blocked 'DAILY_STATE_NOT_APPENDABLE; no worker/Docker/KIS call was made'
  fi
  blocked "$detail"
}

ensure_protected_file() {
  local path=$1 label=$2
  [ ! -L "$path" ] || protected_file_blocked "$label" "$label must not be a symlink: $path"
  if [ ! -e "$path" ]; then
    if ! (umask 077; set -C; : >"$path"); then
      [ ! -L "$path" ] && [ -e "$path" ] ||
        protected_file_blocked "$label" "$label could not be created without following a symlink: $path"
    else
      chown root:root -- "$path" || protected_file_blocked "$label" "cannot set $label owner: $path"
      chmod 0600 -- "$path" || protected_file_blocked "$label" "cannot set $label mode: $path"
    fi
  fi
  [ ! -L "$path" ] && [ -f "$path" ] ||
    protected_file_blocked "$label" "$label must be a regular non-symlink file: $path"
  case "$(stat -Lc '%u:%g:%a:%F' -- "$path")" in
    '0:0:600:regular file'|'0:0:600:regular empty file') ;;
    *) protected_file_blocked "$label" "$label must be root:root mode 0600" ;;
  esac
}

verify_lock_fd_identity() {
  local path_identity fd_identity
  [ ! -L "$lock_file" ] || blocked 'daily lock became a symlink after open'
  path_identity=$(stat -Lc '%d:%i:%u:%g:%a:%F' -- "$lock_file") || blocked 'cannot inspect opened daily lock path'
  fd_identity=$(stat -Lc '%d:%i:%u:%g:%a:%F' -- /proc/$$/fd/9) || blocked 'cannot inspect opened daily lock descriptor'
  [ "$path_identity" = "$fd_identity" ] || blocked 'opened daily lock descriptor does not match its path'
  case "$path_identity" in
    *:0:0:600:regular\ file|*:0:0:600:regular\ empty\ file) ;;
    *) blocked 'daily lock changed owner, mode, or type after open' ;;
  esac
}

acquire_daily_lock() {
  [ "$(id -u)" -eq 0 ] || blocked 'execute must run as root for the single-run lock'
  validate_absolute_path "$lock_file" daily-lock
  local lock_parent
  lock_parent=$(dirname -- "$lock_file")
  ensure_state_directory "$lock_parent"
  case "$lock_file" in
    "$lock_parent"/*) ;;
    *) blocked 'daily lock must be directly below its protected directory' ;;
  esac
  ensure_protected_file "$lock_file" daily-lock
  exec 9>>"$lock_file" || die "cannot open daily lock: $lock_file"
  verify_lock_fd_identity
  flock -n 9 || blocked 'another KIS daily execution already holds the single-run lock'
  verify_lock_fd_identity
}

run_config_validator() {
  bash "$script_dir/validate-production-config.sh" --scope backfill --env-file "$env_file"
  if ! dotenv_validate_shell_overrides; then
    invalid_config "${DOTENV_SHELL_ERRORS[@]}"
  fi
}

snapshot_database() {
  db_init
  db_snapshot_file=$(mktemp "${TMPDIR:-/tmp}/lagrange-kis-daily-db.XXXXXX") || die 'cannot stage the published DB snapshot'
  # A quoted heredoc, not `$'...'` concatenation. The previous form mixed
  # `$"..."` (locale translation, which leaves \n literal and broke psql) with
  # `$'...'` (ANSI-C, which then required escaping every SQL single quote as
  # \'). Both hazards disappear here: newlines and quotes are literal, and the
  # SQL reads as SQL — which also keeps scripts/ops/static-check.sh able to
  # grep the predicates it pins.
  local snapshot_sql
  snapshot_sql=$(cat <<'SQL'
WITH grouped AS (
  SELECT batch_date::date AS batch_date, count(*)::bigint AS eod_rows
    FROM public.data_batches
   WHERE provider='KRX' AND market='KR' AND kind='EOD'
     AND fetch_mode='credentialed'
   GROUP BY batch_date
), rows AS (
  SELECT 0 AS row_order, 'META' AS row_type,
         COALESCE(min(batch_date)::text, '') AS first_date,
         COALESCE(max(batch_date)::text, '') AS last_date,
         count(*)::text AS date_count,
         COALESCE(sum(eod_rows), 0)::text AS row_count
    FROM grouped
  UNION ALL
  SELECT 1, 'DATE', batch_date::text, eod_rows::text, '-', '-'
    FROM grouped
)
SELECT row_type, first_date, last_date, date_count, row_count
  FROM rows ORDER BY row_order, first_date;
SQL
)

  if ! db_psql -qAt -F $'\t' -c "$snapshot_sql" >"$db_snapshot_file"; then
    blocked 'published DB snapshot query failed; no Docker worker or KIS call was made'
  fi
  db_parsed_file=$(mktemp "${TMPDIR:-/tmp}/lagrange-kis-daily-db-parsed.XXXXXX") || die 'cannot stage the parsed DB snapshot'
  if ! python3 - "$db_snapshot_file" "$today" >"$db_parsed_file" 2>/dev/null <<'PY'
import datetime as dt
import re
import sys
from pathlib import Path

snapshot_path, today_text = sys.argv[1:]
today = dt.date.fromisoformat(today_text)
lines = Path(snapshot_path).read_text(encoding="ascii").splitlines()
if not lines:
    raise SystemExit("DB snapshot is empty")

meta = None
dates = []
for line in lines:
    fields = line.split("\t")
    if len(fields) != 5:
        raise SystemExit("DB snapshot row shape is invalid")
    row_type = fields[0]
    if row_type == "META":
        if meta is not None or dates:
            raise SystemExit("DB snapshot has an ambiguous META row")
        meta = fields[1:]
        continue
    if row_type != "DATE" or meta is None or fields[3:] != ["-", "-"]:
        raise SystemExit("DB snapshot row type/order is invalid")
    date_text, eod_count = fields[1], fields[2]
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date_text):
        raise SystemExit("DB snapshot contains a malformed date")
    try:
        parsed = dt.date.fromisoformat(date_text)
        count = int(eod_count)
    except ValueError:
        raise SystemExit("DB snapshot contains an invalid date/count")
    if parsed.isoformat() != date_text or parsed > today:
        raise SystemExit("DB snapshot contains a non-canonical or future date")
    if count != 1:
        raise SystemExit("DB snapshot contains an ambiguous EOD date")
    dates.append(date_text)

if meta is None:
    raise SystemExit("DB snapshot META row is missing")
if len(dates) == 0:
    raise SystemExit("DB has no credentialed KRX/KR EOD publication frontier")
if dates != sorted(dates) or len(dates) != len(set(dates)):
    raise SystemExit("DB snapshot dates are not sorted and unique")
first_text, last_text, date_count_text, row_count_text = meta
try:
    date_count = int(date_count_text)
    row_count = int(row_count_text)
except ValueError:
    raise SystemExit("DB snapshot META counts are invalid")
if first_text != dates[0] or last_text != dates[-1]:
    raise SystemExit("DB snapshot META range does not match DATE rows")
if date_count != len(dates) or row_count != len(dates):
    raise SystemExit("DB snapshot META counts do not match DATE rows")

print(f"META\t{first_text}\t{last_text}\t{date_count}\t{row_count}")
for date_text in dates:
    print(f"DATE\t{date_text}\t1\t-\t-")
PY
  then
    blocked 'published DB state is missing, malformed, future-dated, or ambiguous; no worker or KIS call was made'
  fi
}

load_literal_env

if [ "$mode" = plan ]; then
  load_calendar_selection "$today" "$today"
  if [ "$raw_source" -eq 1 ]; then
    cat <<EOF
KIS_DAILY_RAW_PLAN: current-session ETF11 Raw source collection
  target=$today sessions=$calendar_session_count earliest=16:30KST
  calendar=$calendar_id $calendar_artifact_sha256
  state=EOD_RAW_STATE_V1; no legacy publication-state reuse
  history=explicit bounded recovery; no inferred automatic catchup
  action_supply=$action_supply (explicit protected configuration; one reserved range/day)
  retained_sql=$publish_retained_eod (execute only after successful Raw/action phases)
  publication=false curated=false db=false ready=false
PLAN_ONLY: no DB, Docker, provider, secret-value, or state operation made
EOF
    exit 0
  fi
  cat <<EOF
KIS_DAILY_PLAN: read-only incremental ETF EOD
  schedule: one systemd activation daily at 16:30 Asia/Seoul (Persistent=true)
  validated XKRX scheduler: calendar_id=$calendar_id artifact_sha256=$calendar_artifact_sha256
  artifact range: $calendar_artifact_range
  today session count: $calendar_session_count (non-session skips: $calendar_non_session_count)
  source scope: KIS read-only market data; DB logical provider KRX/KR; universe etf
  execution: one exact missing-session list through backfill-production.sh --auto-resume
  safety: protected single-run lock; one worker process owns one TokenManager and one chk-holiday snapshot
PLAN_ONLY: no DB, Docker, worker, KIS, secret-value, or state operation made
EOF
  exit 0
fi

if [ "$mode" = execute ]; then
  acquire_daily_lock
  run_config_validator
else
  run_config_validator
fi

if [ "$publish_retained_eod" -eq 1 ] && [ "$mode" = execute ]; then
  release_commit=$(dotenv_effective_get LAGRANGE_CODE_COMMIT)
  if [[ ! "$release_commit" =~ ^[a-f0-9]{40}$ ]] ||
    [[ ! "${LAGRANGE_CODE_COMMIT:-}" =~ ^[a-f0-9]{40}$ ]] ||
    [ "$LAGRANGE_CODE_COMMIT" != "$release_commit" ]; then
    blocked 'RETAINED_PUBLICATION_RELEASE_PIN_MISMATCH; no worker, Docker, database, or KIS call was made'
  fi
  [ -z "${LAGRANGE_PAPER_WITNESS_FD:-}" ] ||
    blocked 'RETAINED_PUBLICATION_WITNESS_UNSUPPORTED; no worker, Docker, database, or KIS call was made'
fi

# R2 consumes source evidence directly. Do not use legacy canonical publication
# as a proxy for it: a valid cash action may intentionally block that normalizer.
if [ "$raw_source" -eq 1 ]; then
  load_calendar_selection "$today" "$today"
  if [ "$calendar_session_count" -eq 0 ]; then
    echo "KIS_DAILY_RAW: NO_SESSION date=$today (no worker/Docker/KIS call)"
    exit 0
  fi
  [ "$calendar_session_count" -eq 1 ] || blocked 'current-session selection is ambiguous'
  raw_now_hm=$(TZ=Asia/Seoul date +%H:%M)
  if [[ "$raw_now_hm" < 16:30 ]]; then
    echo "KIS_DAILY_RAW: DEFERRED_TODAY date=$today earliest=16:30KST"
    exit 0
  fi
  kis_read_compose_configure "$root" || blocked "$KIS_READ_COMPOSE_ERROR"
  retained_compose_policy_mode=absent
  retained_compose_project=
  if [ "$publish_retained_eod" -eq 1 ]; then
    release_compose_policy_load /opt/lagrange "$root" "$(dotenv_effective_get LAGRANGE_CODE_COMMIT)" ||
      blocked "$RELEASE_COMPOSE_POLICY_ERROR; retained SQL was not invoked"
    retained_compose_policy_mode=$RELEASE_COMPOSE_POLICY_MODE
    release_compose_project_select "$retained_compose_policy_mode" \
      "$RELEASE_COMPOSE_POLICY_PROJECT" "$root/deploy/compose/compose.yml" \
      "$(dotenv_get COMPOSE_PROJECT_NAME)" ||
      blocked "$RELEASE_COMPOSE_POLICY_ERROR; retained SQL was not invoked"
    retained_compose_project=$RELEASE_COMPOSE_PROJECT
  fi
  if [ "$action_supply" -eq 1 ]; then
    # This nonsecret configuration comes only from the validated dotenv, never
    # an ambient shell override. The worker validates the complete bound schema.
    RESEARCH_R2_ACTION_SUPPLY_CONFIG_HEX=$(dotenv_get RESEARCH_R2_ACTION_SUPPLY_CONFIG_HEX)
    [ -n "$RESEARCH_R2_ACTION_SUPPLY_CONFIG_HEX" ] &&
      [ "${#RESEARCH_R2_ACTION_SUPPLY_CONFIG_HEX}" -le 8192 ] ||
      blocked 'explicit action-supply configuration is missing or oversized'
    export RESEARCH_R2_ACTION_SUPPLY_CONFIG_HEX
    if [ "$mode" = execute ]; then
      [ "${BACKFILL_CONFIRM_EXTERNAL:-}" = I_UNDERSTAND_READ_ONLY_KIS_CALLS ] ||
        blocked 'execution is disabled until BACKFILL_CONFIRM_EXTERNAL is explicitly set'
    fi
  fi
  export RANGE_RAW_BATCH_ID=${RANGE_RAW_BATCH_ID:-compose-config-disabled}
  compose=(docker compose --env-file "$env_file" -f "$root/deploy/compose/compose.yml")
  compose+=("${KIS_READ_COMPOSE_FILE_ARGS[@]}")
  if [ "$publish_retained_eod" -eq 1 ]; then
    if [ "$retained_compose_policy_mode" != absent ]; then
      service_status_overlay=$root/deploy/compose/compose.service-status.yml
      [ -f "$service_status_overlay" ] && [ ! -L "$service_status_overlay" ] ||
        blocked 'service-status Compose overlay is missing or symlinked; retained SQL was not invoked'
      compose+=(-f "$service_status_overlay")
    fi
    retained_overlay=$root/deploy/compose/compose.retained-eod-publication.yml
    [ -f "$retained_overlay" ] && [ ! -L "$retained_overlay" ] ||
      blocked 'retained-EOD Compose overlay is missing or symlinked; retained SQL was not invoked'
    compose+=(-f "$retained_overlay" -p "$retained_compose_project")
    compose=(env -u DOCKER_HOST -u DOCKER_CONTEXT -u DOCKER_TLS_VERIFY -u DOCKER_CERT_PATH \
      -u COMPOSE_FILE -u COMPOSE_PROJECT_NAME -u COMPOSE_PROFILES -u COMPOSE_ENV_FILES \
      -u COMPOSE_PATH_SEPARATOR docker --host unix:///var/run/docker.sock "${compose[@]:1}")
  fi
  witness_compose() {
    local phase=$1; shift
    if [ -n "${LAGRANGE_PAPER_WITNESS_FD:-}" ]; then
      python3 "$script_dir/lib/owner-beta-paper-evidence.py" compose "$phase" -- "${compose[@]}" "$@"
    else
      "${compose[@]}" "$@"
    fi
  }
  run_action_supply() {
    [ "$action_supply" -eq 1 ] || return 0
    local args=(--r2-action-supply)
    [ "$mode" != check ] || args+=(--check)
    local action_rc
    if [ "$mode" = execute ] && [ "$publish_retained_eod" -eq 1 ]; then
      action_supply_result_file=$(mktemp "${TMPDIR:-/tmp}/lagrange-r2-action-result.XXXXXX") ||
        die 'cannot stage action-supply result'
      if witness_compose action run --rm --no-deps -e RESEARCH_R2_ACTION_SUPPLY_CONFIG_HEX \
        research-worker "${args[@]}" | tee "$action_supply_result_file"; then
        if ! python3 - "$action_supply_result_file" <<'PY'
import json
import sys
from pathlib import Path

try:
    data = Path(sys.argv[1]).read_bytes()
    if len(data) > 8192:
        raise ValueError()
    lines = data.splitlines()
    if len(lines) != 1:
        raise ValueError()

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError()
            result[key] = value
        return result

    def reject_constant(_):
        raise ValueError()

    value = json.loads(
        lines[0],
        object_pairs_hook=unique,
        parse_constant=reject_constant,
    )
    if not isinstance(value, dict) or value.get("outcome") not in {
        "ALREADY_COVERED", "VERIFIED_PRIOR_CAPTURE", "RAW_CAPTURE_INDEPENDENTLY_VERIFIED"
    }:
        raise ValueError()
except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError, RecursionError):
    raise SystemExit(1)
PY
        then
          rm -f -- "$action_supply_result_file"
          action_supply_result_file=
          printf 'KIS_DAILY_ACTION_SUPPLY_FAILED: date=%s status=2 reason=nonqualifying_result\n' "$today"
          return 2
        fi
        rm -f -- "$action_supply_result_file"
        action_supply_result_file=
      else
        action_rc=$?
        rm -f -- "$action_supply_result_file"
        action_supply_result_file=
        printf 'KIS_DAILY_ACTION_SUPPLY_FAILED: date=%s status=%s\n' "$today" "$action_rc"
        return "$action_rc"
      fi
      printf 'KIS_DAILY_ACTION_SUPPLY_COMPLETED: date=%s\n' "$today"
    elif witness_compose action run --rm --no-deps -e RESEARCH_R2_ACTION_SUPPLY_CONFIG_HEX \
      research-worker "${args[@]}"; then
      if [ "$mode" = execute ] && [ "$publish_retained_eod" -eq 1 ]; then
        printf 'KIS_DAILY_ACTION_SUPPLY_COMPLETED: date=%s\n' "$today"
      fi
    else
      action_rc=$?
      if [ "$mode" = execute ] && [ "$publish_retained_eod" -eq 1 ]; then
        printf 'KIS_DAILY_ACTION_SUPPLY_FAILED: date=%s status=%s\n' "$today" "$action_rc"
      fi
      return "$action_rc"
    fi
  }
  unset LAGRANGE_KIS_DAILY_OBSERVATION
  timer_trigger_proof=
  timer_trigger_invocation_id=
  raw_capture_completed=0
  raw_source_reused=0
  if [[ "$mode" == execute && -z "${LAGRANGE_PAPER_WITNESS_FD:-}" &&
        -n "${LAGRANGE_CODE_COMMIT:-}" && -n "${INVOCATION_ID:-}" ]] &&
      timer_trigger_proof=$(python3 -IB "$script_dir/lib/kis-daily-timer-trigger.py" "$LAGRANGE_CODE_COMMIT" "$INVOCATION_ID"); then
    if [[ "$timer_trigger_proof" =~ ^KIS_DAILY_TIMER_TRIGGER\ revision=([0-9a-f]{40})\ realtime_us=[1-9][0-9]{0,18}\ monotonic_us=[1-9][0-9]{0,18}$ ]] &&
      [[ "${BASH_REMATCH[1]}" = "$LAGRANGE_CODE_COMMIT" ]]; then
      export LAGRANGE_KIS_DAILY_OBSERVATION=1
      timer_trigger_invocation_id=$INVOCATION_ID
      printf '%s\n' "$timer_trigger_proof"
    else
      timer_trigger_proof=
      echo 'KIS_DAILY_TIMER_TRIGGER_UNPROVEN' >&2
    fi
  else
    timer_trigger_proof=
  fi

  check_raw_source() {
    local observation
    if ! witness_compose precheck run --rm --no-deps research-worker \
      --eod-raw-check-session-dates "$today" >"$raw_check_file"; then
      blocked 'EOD_RAW_CHECK_FAILED; no source capture started'
    fi
    if ! observation=$(python3 - "$raw_check_file" "$today" <<'PY'
import json, sys, uuid
from pathlib import Path
try:
    lines = Path(sys.argv[1]).read_bytes()
    if len(lines) > 8192:
        raise ValueError()
    records = [json.loads(line) for line in lines.splitlines()]
    if len(records) != 2 or any(not isinstance(r, dict) for r in records):
        raise ValueError()
    event, terminal = records
    if (event.get("status"), event.get("event"), event.get("phase"), event.get("target_date")) != (
        "event", "eod_source_checked", "raw_check", sys.argv[2]
    ):
        raise ValueError()
    present = event.get("source_present")
    if not isinstance(present, bool):
        raise ValueError()
    batch_id = ""
    if present:
        batch_id = event.get("batch_id")
        parsed = uuid.UUID(batch_id)
        if str(parsed) != batch_id or parsed.int == 0:
            raise ValueError()
    elif event.get("batch_id") is not None:
        raise ValueError()
    if (terminal.get("status"), terminal.get("phase"), terminal.get("outcome"), terminal.get("sessions")) != (
        "ok", "raw_check", "raw_checked", 1
    ):
        raise ValueError()
    if any(r.get(k) is not False for r in records for k in ("ready", "publication", "curated", "db")):
        raise ValueError()
    print(("yes" if present else "no") + "\t" + batch_id)
except (ValueError, TypeError, AttributeError, OSError):
    raise SystemExit("EOD_RAW_CHECK_INVALID")
PY
    ); then
      blocked 'EOD_RAW_CHECK_INVALID; no source capture started'
    fi
    IFS=$'\t' read -r raw_present raw_batch_id <<<"$observation"
    [ "$raw_present" = yes ] || [ "$raw_present" = no ] ||
      blocked 'EOD_RAW_CHECK_INVALID; no source capture started'
    if [ "$raw_present" = yes ]; then
      [[ "$raw_batch_id" =~ ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$ ]] ||
        blocked 'EOD_RAW_CHECK_INVALID; no source capture started'
    else
      [ -z "$raw_batch_id" ] || blocked 'EOD_RAW_CHECK_INVALID; no source capture started'
    fi
    if [ "${1:-announce}" = announce ]; then
      echo "KIS_DAILY_RAW_CHECK: date=$today source_present=$raw_present publication=false ready=false"
    fi
  }
  emit_raw_receipt() {
    [ "$publish_retained_eod" -eq 1 ] && [ "$mode" = execute ] || return 0
    [ "$raw_present" = yes ] && [ -n "$raw_batch_id" ] ||
      blocked 'RETAINED_PUBLICATION_RAW_RECEIPT_MISSING; SQL was not invoked'
    printf 'KIS_DAILY_RAW_RECEIPT: date=%s source_batch_id=%s reused_existing_source=%s\n' \
      "$today" "$raw_batch_id" "$([ "$raw_source_reused" -eq 1 ] && printf true || printf false)"
  }
  emit_capture_completion() {
    [ "$mode" = execute ] && [ "$raw_capture_completed" -eq 1 ] &&
      [ -n "$timer_trigger_proof" ] || return 0
    printf 'KIS_DAILY_CAPTURE_COMPLETED date=%s action_supply=%s calendar_sha256=%s\n' \
      "$today" "$action_supply" "$calendar_artifact_sha256"
  }
  run_retained_publication() {
    [ "$publish_retained_eod" -eq 1 ] || return 0
    [ "$raw_present" = yes ] && [ -n "$raw_batch_id" ] ||
      blocked 'RETAINED_PUBLICATION_RAW_RECEIPT_MISSING; SQL was not invoked'
    printf 'KIS_DAILY_RETAINED_PUBLICATION_START: date=%s release=%s\n' \
      "$today" "$LAGRANGE_CODE_COMMIT"
    # This service has only the existing research DB secret and an internal
    # Postgres network. It has no provider credentials, egress, or Curated mount.
    # Keep stdout/stderr and the exact exit status from the publisher visible.
    local publication_rc
    if "${compose[@]}" --profile retained-eod-publisher run --rm --no-deps --pull never \
      research-retained-eod-publisher --publish-retained-eod --date "$today"; then
      if [ -n "$timer_trigger_proof" ]; then
        printf 'KIS_DAILY_RETAINED_PUBLICATION_COMPLETED date=%s %s\n' \
          "$today" "invocation_id=$timer_trigger_invocation_id ${timer_trigger_proof#KIS_DAILY_TIMER_TRIGGER }"
      fi
    else
      publication_rc=$?
      if [ -n "$timer_trigger_proof" ]; then
        printf 'KIS_DAILY_RETAINED_PUBLICATION_FAILED: date=%s status=%s invocation_id=%s %s\n' \
          "$today" "$publication_rc" "$timer_trigger_invocation_id" \
          "${timer_trigger_proof#KIS_DAILY_TIMER_TRIGGER }"
      else
        printf 'KIS_DAILY_RETAINED_PUBLICATION_FAILED: date=%s status=%s\n' \
          "$today" "$publication_rc"
      fi
      return "$publication_rc"
    fi
  }

  raw_check_file=$(mktemp "${TMPDIR:-/tmp}/lagrange-eod-raw-check.XXXXXX") ||
    die 'cannot stage Raw source observation'
  check_raw_source
  if [ "$mode" = check ] || [ "$raw_present" = yes ]; then
    if [ "$mode" = execute ]; then
      [ "$publish_retained_eod" -eq 0 ] || raw_source_reused=1
      emit_raw_receipt
    fi
    run_action_supply
    emit_capture_completion
    if [ "$mode" = execute ] && [ "$publish_retained_eod" -eq 1 ]; then
      run_retained_publication
    fi
    exit 0
  fi
  [ "${BACKFILL_CONFIRM_EXTERNAL:-}" = I_UNDERSTAND_READ_ONLY_KIS_CALLS ] ||
    blocked 'execution is disabled until BACKFILL_CONFIRM_EXTERNAL is explicitly set'
  state_file=${KIS_DAILY_STATE_FILE:-$state_dir/kis-daily-raw-${today}.tsv}
  validate_absolute_path "$state_file" daily-raw-state-file
  backfill_compose_args=()
  if [ "$publish_retained_eod" -eq 1 ]; then
    backfill_compose_args=(--retained-eod-compose-project "$retained_compose_project")
  fi
  LAGRANGE_ENV_FILE="$env_file" LAGRANGE_XKRX_CALENDAR_DIR="$calendar_dir" \
    LAGRANGE_BACKFILL_STATE="$state_file" \
    bash "$script_dir/backfill-production.sh" --raw-source \
      --start "$today" --end "$today" --session-dates "$today" --auto-resume --execute \
      "${backfill_compose_args[@]}"
  if [ "$publish_retained_eod" -eq 1 ]; then
    check_raw_source quiet
    [ "$raw_present" = yes ] || blocked 'RETAINED_PUBLICATION_RAW_RECEIPT_MISSING; SQL was not invoked'
    emit_raw_receipt
  fi
  raw_capture_completed=1
  run_action_supply
  emit_capture_completion
  if [ "$publish_retained_eod" -eq 1 ]; then
    run_retained_publication
    exit 0
  fi
  exit 0
fi

snapshot_database
range_start=$(awk -F '\t' '$1 == "META" {print $2; exit}' "$db_parsed_file")
[ -n "$range_start" ] || blocked 'DB snapshot did not provide a publication frontier'
load_calendar_selection "$range_start" "$today"

declare -A published_dates=()
published_count=0
while IFS=$'\t' read -r row_type date_text eod_count ignored_one ignored_two; do
  [ "$row_type" = DATE ] || continue
  published_dates["$date_text"]=1
  published_count=$((published_count + 1))
done <"$db_parsed_file"
[ "$published_count" -gt 0 ] || blocked 'DB publication frontier is empty'

declare -A session_dates=()
while IFS= read -r date_text || [ -n "$date_text" ]; do
  [ -n "$date_text" ] || continue
  session_dates["$date_text"]=1
done <"$calendar_selection_file"

for date_text in "${!published_dates[@]}"; do
  [ -n "${session_dates[$date_text]+set}" ] || blocked "DB-published date is not present in the validated XKRX session artifact: $date_text"
done

pending_dates=()
while IFS= read -r date_text || [ -n "$date_text" ]; do
  [ -n "$date_text" ] || continue
  if [ -z "${published_dates[$date_text]+set}" ]; then
    pending_dates+=("$date_text")
  fi
done <"$calendar_selection_file"

# Never collect the current session before the exchange has closed.
#
# The timer is Persistent=true, so a host that was down at 16:30 fires this once
# shortly after the next boot -- at any hour. `today` is a member of the
# calendar selection and, being unpublished, would join pending_dates; the
# collector would then request today's "daily" bars mid-session and commit
# intraday values into an IMMUTABLE EOD Raw batch. Raw is never rewritten, so
# that record would stay wrong forever and would silently feed every later
# backtest -- fabricated point-in-time evidence, which principle 6 forbids.
#
# KRX regular trading closes 15:30 KST and the scheduled run is 16:30 KST, so
# treat the scheduled hour as the earliest safe moment. Dropping today is
# fail-closed: the next run collects it once the day is genuinely complete.
kis_daily_close_guard() {
  local now_hm kept=() dropped=0
  now_hm=$(TZ=Asia/Seoul date '+%H:%M')
  [[ "$now_hm" < "${KIS_DAILY_EARLIEST_TODAY_KST:-16:30}" ]] || return 0
  local date_text
  for date_text in ${pending_dates+"${pending_dates[@]}"}; do
    if [ "$date_text" = "$today" ]; then
      dropped=1
    else
      kept+=("$date_text")
    fi
  done
  [ "$dropped" -eq 1 ] || return 0
  pending_dates=(${kept+"${kept[@]}"})
  printf 'BACKFILL_DEFERRED_TODAY date=%s now=%s KST earliest=%s (session not closed; immutable EOD Raw must not hold intraday values)\n' \
    "$today" "$now_hm" "${KIS_DAILY_EARLIEST_TODAY_KST:-16:30}" >&2
}
kis_daily_close_guard

[ "${#pending_dates[@]}" -le "$max_sessions" ] || blocked "exact missing XKRX session list exceeds the worker bound of $max_sessions"
if [ "${#pending_dates[@]}" -eq 0 ]; then
  echo "KIS_DAILY: PASS (published=$published_count sessions=$calendar_session_count skipped_non_sessions=$calendar_non_session_count; no worker/Docker/KIS call)"
  exit 0
fi

session_dates_csv=$(IFS=,; printf '%s' "${pending_dates[*]}")
[ "${#session_dates_csv}" -le 1000000 ] || blocked 'exact missing XKRX session list is too large for one worker invocation'

if [ "$mode" = check ]; then
  echo "KIS_DAILY_CHECK: published=$published_count sessions=$calendar_session_count missing=${#pending_dates[@]}"
  echo "  range=$range_start..$today oldest_missing=${pending_dates[0]} newest_missing=${pending_dates[$((${#pending_dates[@]} - 1))]}"
  echo "  exact_missing_session_dates=$session_dates_csv"
  echo 'CHECK_ONLY: no worker, Docker, or KIS call made'
  exit 0
fi

[ "${BACKFILL_CONFIRM_EXTERNAL:-}" = I_UNDERSTAND_READ_ONLY_KIS_CALLS ] || blocked 'execution is disabled until BACKFILL_CONFIRM_EXTERNAL is explicitly set'

state_file=${KIS_DAILY_STATE_FILE:-$state_dir/kis-daily-${today}.tsv}
validate_absolute_path "$state_file" daily-state-file
state_parent=$(dirname -- "$state_file")
ensure_state_directory "$state_parent"
case "$state_file" in
  "$state_parent"/*) ;;
  *) blocked 'daily state must be a direct file below its protected state directory' ;;
esac
ensure_protected_file "$state_file" daily-state

code_commit=$(dotenv_effective_get LAGRANGE_CODE_COMMIT)
entitlement_reference=$(dotenv_get RESEARCH_ENTITLEMENT_REFERENCE)
[ -n "$code_commit" ] || die 'production env is missing LAGRANGE_CODE_COMMIT'
[ -n "$entitlement_reference" ] || die 'production env is missing RESEARCH_ENTITLEMENT_REFERENCE'
identity_payload=$(cat <<EOF
schema=4
start_date=$range_start
end_date=$today
universe=etf
code_commit=$code_commit
entitlement_reference=$entitlement_reference
source_scope=kis/kr|kis-normalized/kr|KRX/KR|etf
calendar_id=$calendar_id
calendar_artifact_sha256=$calendar_artifact_sha256
calendar_artifact_range=$calendar_artifact_range
EOF
)
run_identity=$(printf '%s' "$identity_payload" | sha256sum | awk '{print $1}')
[[ "$run_identity" =~ ^[0-9a-f]{64}$ ]] || die 'could not derive daily backfill run identity'

state_diagnostic=
set +e
state_diagnostic=$(python3 "$script_dir/lib/kis-daily-state.py" \
  "$state_file" "$run_identity" "$db_parsed_file" "$range_start" "$today" 2>&1)
state_validator_rc=$?
set -e
if [ "$state_validator_rc" -ne 0 ] || [ -n "$state_diagnostic" ]; then
  case "$state_diagnostic" in
    DAILY_STATE_MISSING|DAILY_STATE_STALE|DAILY_STATE_MALFORMED|DAILY_STATE_NOT_APPENDABLE) ;;
    *) state_diagnostic=DAILY_STATE_MALFORMED ;;
  esac
  blocked "$state_diagnostic; no worker/Docker/KIS call was made"
fi

echo "KIS_DAILY_EXECUTE: range=$range_start..$today missing=${#pending_dates[@]} state=$state_file"
echo "  exact_missing_session_dates=$session_dates_csv"
echo '  worker_contract=one research-worker --backfill-session-dates process; shared TokenManager/chk-holiday snapshot'

set +e
# Backfill revalidates this exact check/close-filtered list as a subset of the
# full-range XKRX selection before it can write state or invoke the worker.
LAGRANGE_ENV_FILE="$env_file" \
LAGRANGE_XKRX_CALENDAR_DIR="$calendar_dir" \
LAGRANGE_BACKFILL_STATE="$state_file" \
  bash "$script_dir/backfill-production.sh" \
    --start "$range_start" --end "$today" --session-dates "$session_dates_csv" \
    --universe etf --auto-resume --execute
worker_rc=$?
set -e
case "$worker_rc" in
  0) exit 0 ;;
  74|75) exit "$worker_rc" ;;
  *) exit "$worker_rc" ;
esac

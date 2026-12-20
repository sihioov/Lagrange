#!/usr/bin/env bash
set -euo pipefail

DEFAULT_ARTIFACT_ROOT=/var/lib/lagrange/data/curated/etf11-v3
RESEARCH_REL=scripts/research/etf11
CARGO_TARGET_DIR=/data/.cargo-target
ARTIFACT_ROOT=$DEFAULT_ARTIFACT_ROOT
OUTPUT_DIR=
SEGMENT=
ALPHA_REPO=
ALPHA_REPO_SEEN=0
EVAL_LOCK_FILE=
EVAL_LOCK_FILE_SEEN=0
PREFLIGHT_ONLY=0
ARTIFACT_ROOT_SEEN=0
ALLOW_REPEAT_EVALUATION=0
ALLOW_REPEAT_EVALUATION_SEEN=0
CREATED_OUTPUT_DIR=0
EVAL_LOCK_PREEXISTED=0
EVAL_LOCK_CLAIMED_THIS_RUN=0
STUDY_COMPLETED=0
RUN_OUTPUTS_ARMED=0
EVAL_STDERR_TMP=
EVAL_LOCK_TEMP=
FACTOR_OUTPUT=
BASELINE_OUTPUT=
OPTIMIZER_OUTPUT=
ALPHA_OUTPUT=
PANEL_OUTPUT=
PANEL_PARQUET_OUTPUT=

cleanup() {
  local exit_status=$?
  if [[ -n "$EVAL_STDERR_TMP" ]]; then
    rm -f -- "$EVAL_STDERR_TMP" 2>/dev/null || true
  fi
  if [[ -n "$EVAL_LOCK_TEMP" ]]; then
    rm -f -- "$EVAL_LOCK_TEMP" 2>/dev/null || true
  fi
  if ((PREFLIGHT_ONLY == 0 && STUDY_COMPLETED == 0)); then
    if ((RUN_OUTPUTS_ARMED == 1)); then
      for output_file in \
        "$FACTOR_OUTPUT" "$BASELINE_OUTPUT" "$OPTIMIZER_OUTPUT" \
        "${ALPHA_OUTPUT:-}" "${PANEL_OUTPUT:-}" "${PANEL_PARQUET_OUTPUT:-}"; do
        if [[ -n "$output_file" ]]; then
          rm -f -- "$output_file" 2>/dev/null || true
        fi
      done
    fi
    if ((CREATED_OUTPUT_DIR == 1)); then
      rmdir -- "$OUTPUT_DIR" 2>/dev/null || true
    fi
    if ((EVAL_LOCK_CLAIMED_THIS_RUN == 1 && EVAL_LOCK_PREEXISTED == 0)); then
      rm -f -- "$EVAL_LOCK_FILE" 2>/dev/null || true
    fi
  fi
  return "$exit_status"
}
trap cleanup EXIT

usage() {
  cat <<'EOF'
Usage: scripts/ops/run-etf11-real-study.sh --segment <exploration|evaluation> --output-dir <abs-path> [options]

Preflight and run one approved ETF11 v3 study segment without printing prices
or returns. Evaluation is a single held-out run and requires an explicit choice.

Options:
  --help                         Show this help and exit
  --preflight-only               Run resource, path, and offline-check preflight only
  --allow-repeat-evaluation       Reuse held-out evaluation only with explicit Owner approval
  --segment <name>               Required: exploration or evaluation
  --artifact-root <abs-path>     Approved artifact directory (default: /var/lib/lagrange/data/curated/etf11-v3)
  --output-dir <abs-path>        Required private destination outside the Git repository
  --alpha-repo <abs-path>        Optional standalone lagrange-alpha checkout
  --evaluation-lock-file <abs-path> Shared single-use evaluation lock (evaluation only)

For local Cargo builds, set LAGRANGE_HEAVY_LOCK_DIR to an existing shared
private mode-0700 directory if XDG_RUNTIME_DIR is unavailable.
EOF
}

fail() {
  printf 'ETF11 study preflight failed: %s\n' "$1" >&2
  exit 1
}

while (($#)); do
  case "$1" in
    --help)
      usage
      exit 0
      ;;
    --preflight-only)
      ((PREFLIGHT_ONLY == 0)) || fail 'duplicate --preflight-only'
      PREFLIGHT_ONLY=1
      shift
      ;;
    --allow-repeat-evaluation)
      ((ALLOW_REPEAT_EVALUATION_SEEN == 0)) || fail 'duplicate --allow-repeat-evaluation'
      ALLOW_REPEAT_EVALUATION=1
      ALLOW_REPEAT_EVALUATION_SEEN=1
      shift
      ;;
    --segment)
      (($# >= 2)) || fail '--segment requires exploration or evaluation'
      [[ -z "$SEGMENT" ]] || fail 'duplicate --segment'
      SEGMENT=$2
      shift 2
      ;;
    --artifact-root)
      (($# >= 2)) || fail '--artifact-root requires an absolute path'
      ((ARTIFACT_ROOT_SEEN == 0)) || fail 'duplicate --artifact-root'
      ARTIFACT_ROOT_SEEN=1
      ARTIFACT_ROOT=$2
      shift 2
      ;;
    --output-dir)
      (($# >= 2)) || fail '--output-dir requires an absolute path'
      [[ -z "$OUTPUT_DIR" ]] || fail 'duplicate --output-dir'
      OUTPUT_DIR=$2
      shift 2
      ;;
    --alpha-repo)
      (($# >= 2)) || fail '--alpha-repo requires an absolute path'
      ((ALPHA_REPO_SEEN == 0)) || fail 'duplicate --alpha-repo'
      ALPHA_REPO_SEEN=1
      ALPHA_REPO=$2
      shift 2
      ;;
    --evaluation-lock-file)
      (($# >= 2)) || fail '--evaluation-lock-file requires an absolute path'
      ((EVAL_LOCK_FILE_SEEN == 0)) || fail 'duplicate --evaluation-lock-file'
      EVAL_LOCK_FILE_SEEN=1
      EVAL_LOCK_FILE=$2
      shift 2
      ;;
    *)
      fail "unknown argument: $1"
      ;;
  esac
done

[[ "$SEGMENT" == exploration || "$SEGMENT" == evaluation ]] || fail '--segment must be exploration or evaluation'
[[ -n "$OUTPUT_DIR" ]] || fail '--output-dir is required'
[[ "$ARTIFACT_ROOT" == /* ]] || fail '--artifact-root must be absolute'
[[ "$OUTPUT_DIR" == /* ]] || fail '--output-dir must be absolute'
if ((ALPHA_REPO_SEEN == 1)); then
  [[ "$ALPHA_REPO" == /* ]] || fail '--alpha-repo must be absolute'
fi
if ((EVAL_LOCK_FILE_SEEN == 1)); then
  [[ "$EVAL_LOCK_FILE" == /* ]] || fail '--evaluation-lock-file must be absolute'
fi

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
REPO_ROOT=$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel) || fail 'cannot identify the Git repository root'
REPO_ROOT=$(realpath -e -- "$REPO_ROOT") || fail 'cannot resolve the Git repository root'
OUTPUT_DIR=$(realpath -m -- "$OUTPUT_DIR") || fail 'cannot resolve --output-dir'
if ((ALPHA_REPO_SEEN == 1)); then
  ALPHA_REPO=$(realpath -m -- "$ALPHA_REPO") || fail 'cannot resolve --alpha-repo'
fi
case "$OUTPUT_DIR/" in
  "$REPO_ROOT/"*) fail '--output-dir must be strictly outside the Git repository root' ;;
esac
[[ "$OUTPUT_DIR" != "$REPO_ROOT" ]] || fail '--output-dir must be strictly outside the Git repository root'

if [[ "$SEGMENT" == evaluation ]]; then
  if ((EVAL_LOCK_FILE_SEEN == 0)); then
    EVAL_LOCK_FILE="$(dirname -- "$OUTPUT_DIR")/.etf11-evaluation-consumed.lock"
  fi
fi
if ((EVAL_LOCK_FILE_SEEN == 1)) || [[ "$SEGMENT" == evaluation ]]; then
  EVAL_LOCK_LEXICAL=$(realpath -m -s -- "$EVAL_LOCK_FILE") || fail 'cannot normalize --evaluation-lock-file'
  EVAL_LOCK_FILE=$(realpath -m -- "$EVAL_LOCK_FILE") || fail 'cannot resolve --evaluation-lock-file'
  for lock_path in "$EVAL_LOCK_LEXICAL" "$EVAL_LOCK_FILE"; do
    case "$lock_path/" in
      "$REPO_ROOT/"*) fail '--evaluation-lock-file must be strictly outside the Git repository root' ;;
    esac
    [[ "$lock_path" != "$REPO_ROOT" ]] || fail '--evaluation-lock-file must be strictly outside the Git repository root'
  done
fi

read -r MEM_AVAILABLE_KIB SWAP_FREE_KIB < <(
  awk '$1 == "MemAvailable:" { mem = $2 } $1 == "SwapFree:" { swap = $2 } END { if (mem ~ /^[0-9]+$/ && swap ~ /^[0-9]+$/) print mem, swap }' /proc/meminfo
)
[[ "${MEM_AVAILABLE_KIB:-}" =~ ^[0-9]+$ && "${SWAP_FREE_KIB:-}" =~ ^[0-9]+$ ]] || fail 'cannot read MemAvailable and SwapFree from /proc/meminfo'
printf 'MemAvailable=%s MiB (required >= 3072), SwapFree=%s MiB (required >= 1024)\n' \
  "$(awk -v value="$MEM_AVAILABLE_KIB" 'BEGIN { printf "%.1f", value / 1024 }')" \
  "$(awk -v value="$SWAP_FREE_KIB" 'BEGIN { printf "%.1f", value / 1024 }')"
((MEM_AVAILABLE_KIB >= 3072 * 1024)) || fail 'MemAvailable is below 3072 MiB'
((SWAP_FREE_KIB >= 1024 * 1024)) || fail 'SwapFree is below 1024 MiB'

if [[ ! -d "$ARTIFACT_ROOT" || ! -r "$ARTIFACT_ROOT" || ! -x "$ARTIFACT_ROOT" ]]; then
  fail "approved artifact root is not readable by this UID/GID; invoke as a user with the required lagrange group access: $ARTIFACT_ROOT"
fi

if ((ALPHA_REPO_SEEN == 1)); then
  [[ -f "$ALPHA_REPO/pyproject.toml" && -f "$ALPHA_REPO/src/lagrange_alpha/evaluate.py" ]] \
    || fail '--alpha-repo must contain pyproject.toml and src/lagrange_alpha/evaluate.py'
fi
if [[ "$SEGMENT" == evaluation ]]; then
  EVAL_LOCK_PARENT=$(dirname -- "$EVAL_LOCK_FILE")
  [[ -d "$EVAL_LOCK_PARENT" && -w "$EVAL_LOCK_PARENT" ]] || fail 'evaluation lock parent must already exist and be writable'
  if [[ -e "$EVAL_LOCK_FILE" || -L "$EVAL_LOCK_FILE" ]]; then
    EVAL_LOCK_PREEXISTED=1
    [[ -f "$EVAL_LOCK_FILE" && ! -L "$EVAL_LOCK_FILE" ]] || fail 'evaluation lock must be a regular non-symlink file'
    if ((ALLOW_REPEAT_EVALUATION == 0)); then
      fail "held-out evaluation was already consumed under $(dirname -- "$EVAL_LOCK_FILE") ($EVAL_LOCK_FILE); pass --allow-repeat-evaluation only with explicit Owner approval"
    fi
  fi
fi

if [[ ! -e "$OUTPUT_DIR" ]]; then
  OUTPUT_PARENT=$(dirname -- "$OUTPUT_DIR")
  [[ -d "$OUTPUT_PARENT" && -w "$OUTPUT_PARENT" ]] || fail 'the output directory parent must already exist and be writable'
  (umask 077 && mkdir -m 0700 -- "$OUTPUT_DIR") || fail 'cannot create --output-dir with mode 0700'
  CREATED_OUTPUT_DIR=1
fi
[[ -d "$OUTPUT_DIR" && ! -L "$OUTPUT_DIR" ]] || fail '--output-dir must be a real directory, not a symlink'
OUTPUT_META=$(stat -c '%a:%u' -- "$OUTPUT_DIR") || fail 'cannot inspect --output-dir ownership and mode'
[[ "$OUTPUT_META" == "700:$(id -u)" ]] || fail '--output-dir must be owned by the current UID and have mode 0700'
[[ -w "$OUTPUT_DIR" ]] || fail '--output-dir is not writable by the current UID'

FACTOR_OUTPUT="$OUTPUT_DIR/aq04b-$SEGMENT.json"
BASELINE_OUTPUT="$OUTPUT_DIR/aq05a-$SEGMENT.json"
OPTIMIZER_OUTPUT="$OUTPUT_DIR/aq05b-$SEGMENT.json"
for output_file in "$FACTOR_OUTPUT" "$BASELINE_OUTPUT" "$OPTIMIZER_OUTPUT"; do
  [[ ! -e "$output_file" && ! -L "$output_file" ]] || fail "refusing to overwrite existing output: $output_file"
done
if ((ALPHA_REPO_SEEN == 1)); then
  ALPHA_OUTPUT="$OUTPUT_DIR/lagrange-alpha-$SEGMENT.json"
  PANEL_OUTPUT="$OUTPUT_DIR/etf11-panel-$SEGMENT.jsonl"
  PANEL_PARQUET_OUTPUT="$OUTPUT_DIR/etf11-panel-$SEGMENT.parquet"
  [[ ! -e "$ALPHA_OUTPUT" && ! -L "$ALPHA_OUTPUT" ]] || fail "refusing to overwrite existing output: $ALPHA_OUTPUT"
  [[ ! -e "$PANEL_OUTPUT" && ! -L "$PANEL_OUTPUT" ]] || fail "refusing to overwrite existing output: $PANEL_OUTPUT"
  [[ ! -e "$PANEL_PARQUET_OUTPUT" && ! -L "$PANEL_PARQUET_OUTPUT" ]] || fail "refusing to overwrite existing output: $PANEL_PARQUET_OUTPUT"
fi
RUN_OUTPUTS_ARMED=1

run_check() {
  local label=$1
  shift
  local status
  if "$@" >/dev/null 2>&1; then
    status=0
  else
    status=$?
  fi
  printf '%s exit=%s\n' "$label" "$status"
  ((status == 0)) || exit "$status"
}

RESEARCH_DIR="$REPO_ROOT/$RESEARCH_REL"
run_check 'factor.uv_sync' bash -c 'cd -- "$1" && uv sync --project "$2" --locked --offline' _ "$RESEARCH_DIR" "$RESEARCH_DIR/factor"
run_check 'portfolio.uv_sync' bash -c 'cd -- "$1" && uv sync --project "$2" --locked --offline' _ "$RESEARCH_DIR" "$RESEARCH_DIR/portfolio"
run_check 'check_panel.py' python3 "$RESEARCH_DIR/check_panel.py"
run_check 'portfolio.check_baseline' bash -c 'cd -- "$1" && python3 -m portfolio.check_baseline' _ "$RESEARCH_DIR"
run_check 'factor.check_report' bash -c 'cd -- "$1" && uv run --project "$2" --locked --offline python -m factor.check_report' _ "$RESEARCH_DIR" "$RESEARCH_DIR/factor"
run_check 'portfolio.check_report' bash -c 'cd -- "$1" && uv run --project "$2" --locked --offline python -m portfolio.check_report' _ "$RESEARCH_DIR" "$RESEARCH_DIR/portfolio"
if ((ALPHA_REPO_SEEN == 1)); then
  ALPHA_PYTHON=()
  ALPHA_VENV_PYTHON="$ALPHA_REPO/.venv/bin/python"
  if [[ -x "$ALPHA_VENV_PYTHON" ]] \
    && "$ALPHA_VENV_PYTHON" -c 'import lagrange_alpha.evaluate, polars, numpy' >/dev/null 2>&1; then
    ALPHA_PYTHON=("$ALPHA_VENV_PYTHON")
    printf 'lagrange_alpha.python=preprovisioned_venv\n'
  else
    run_check 'lagrange_alpha.uv_sync' uv sync --project "$ALPHA_REPO" --locked --offline
    ALPHA_PYTHON=(uv run --project "$ALPHA_REPO" --locked --offline python)
  fi
  run_check 'lagrange_alpha.import_check' "${ALPHA_PYTHON[@]}" -c 'import lagrange_alpha.evaluate, polars, numpy'
fi

if ((PREFLIGHT_ONLY == 1)); then
  printf 'preflight_scope: artifact_dir_readable=true artifact_prefix_verified=false (panel.py --verify-prefix runs in full execution)\n'
  exit 0
fi

LOCK_DIR=${LAGRANGE_HEAVY_LOCK_DIR:-${XDG_RUNTIME_DIR:-}}
[[ "$LOCK_DIR" == /* ]] || fail 'local Rust builds require an existing owner-private XDG_RUNTIME_DIR or LAGRANGE_HEAVY_LOCK_DIR outside the worktree'
python3 - "$LOCK_DIR" "$REPO_ROOT" <<'PY' || fail 'XDG_RUNTIME_DIR must be an existing symlink-free mode-0700 directory owned by the current UID and outside the repository'
import os
import stat
import sys
from pathlib import Path

directory = Path(sys.argv[1])
repo = Path(sys.argv[2]).resolve()
current = Path(directory.anchor)
for part in directory.parts[1:]:
    current /= part
    info = current.lstat()
    if stat.S_ISLNK(info.st_mode):
        raise SystemExit(1)
info = directory.lstat()
if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
    raise SystemExit(1)
resolved = directory.resolve()
if resolved == repo or repo in resolved.parents:
    raise SystemExit(1)
PY

LOCK_FILE="$LOCK_DIR/lagrange-dev-check-heavy.lock"
if [[ -e "$LOCK_FILE" || -L "$LOCK_FILE" ]]; then
  [[ -f "$LOCK_FILE" && ! -L "$LOCK_FILE" ]] || fail 'shared Cargo lock must be a regular non-symlink file'
  LOCK_META=$(stat -c '%a:%u' -- "$LOCK_FILE") || fail 'cannot inspect the shared Cargo lock'
  [[ "$LOCK_META" == "600:$(id -u)" ]] || fail 'shared Cargo lock must be owned by the current UID with mode 0600'
else
  (umask 077 && set -o noclobber && : > "$LOCK_FILE") 2>/dev/null || fail 'cannot create the shared Cargo lock'
fi
exec 9>>"$LOCK_FILE"
flock -n 9 || fail 'another local heavy command holds the shared Cargo lock'

export ALLOW_LOCAL_CARGO=1
export CARGO_BUILD_JOBS=2
export CARGO_TARGET_DIR
AQ_PANEL_BIN="$CARGO_TARGET_DIR/debug/examples/aq_panel"
AQ_REPLAY_BIN="$CARGO_TARGET_DIR/debug/examples/aq_replay"

run_check 'aq_panel build' cargo build --manifest-path "$REPO_ROOT/Cargo.toml" --locked --package job-queue --example aq_panel
[[ -x "$AQ_PANEL_BIN" ]] || fail 'aq_panel build did not produce its expected executable'
AQ_PANEL_SHA256="sha256:$(sha256sum -- "$AQ_PANEL_BIN" | awk '{print $1}')"
export AQ_PANEL_BIN AQ_PANEL_SHA256

export AQ_REPLAY_GIT_COMMIT
AQ_REPLAY_GIT_COMMIT=$(git -C "$REPO_ROOT" rev-parse HEAD)
export AQ_REPLAY_TOOLCHAIN="rustc-$(rustc --version | awk '{print $2}')"
export AQ_REPLAY_TARGET
AQ_REPLAY_TARGET=$(rustc -vV | sed -n 's/^host: //p')
export AQ_REPLAY_PROFILE=dev
run_check 'aq_replay build' cargo build --manifest-path "$REPO_ROOT/Cargo.toml" --locked --package job-queue --example aq_replay
[[ -x "$AQ_REPLAY_BIN" ]] || fail 'aq_replay build did not produce its expected executable'
AQ_REPLAY_SHA256="sha256:$(sha256sum -- "$AQ_REPLAY_BIN" | awk '{print $1}')"
export AQ_REPLAY_BIN AQ_REPLAY_SHA256
flock -u 9

run_check 'panel.py --verify-prefix' python3 "$RESEARCH_DIR/panel.py" --artifact-root "$ARTIFACT_ROOT" --verify-prefix

if [[ "$SEGMENT" == evaluation ]]; then
  CONSUMED_AT_UTC=$(date -u +%Y-%m-%dT%H:%M:%SZ) || fail 'cannot timestamp held-out evaluation consumption'
  if ((ALLOW_REPEAT_EVALUATION == 1)); then
    EVAL_LOCK_TEMP=$(umask 077 && mktemp -- "${EVAL_LOCK_FILE}.tmp.XXXXXX") || fail 'cannot prepare the held-out evaluation lock'
    if ! {
      printf 'consumed_at_utc=%s\n' "$CONSUMED_AT_UTC"
      printf 'output_dir=%s\n' "$OUTPUT_DIR"
    } > "$EVAL_LOCK_TEMP"; then
      rm -f -- "$EVAL_LOCK_TEMP"
      fail 'cannot write the held-out evaluation lock'
    fi
    chmod 0600 -- "$EVAL_LOCK_TEMP" || fail 'cannot secure the held-out evaluation lock'
    mv -fT -- "$EVAL_LOCK_TEMP" "$EVAL_LOCK_FILE" || fail 'cannot update the held-out evaluation lock'
  else
    if ! (
      umask 077
      set -o noclobber
      {
        printf 'consumed_at_utc=%s\n' "$CONSUMED_AT_UTC"
        printf 'output_dir=%s\n' "$OUTPUT_DIR"
      } > "$EVAL_LOCK_FILE"
    ); then
      fail 'cannot claim the held-out evaluation lock; it may already be consumed'
    fi
  fi
  EVAL_LOCK_CLAIMED_THIS_RUN=1
fi

run_check "$FACTOR_OUTPUT" bash -c 'cd -- "$1" && uv run --project "$2" --locked --offline python -m factor.report --artifact-root "$3" --segment "$4" --output "$5"' _ "$RESEARCH_DIR" "$RESEARCH_DIR/factor" "$ARTIFACT_ROOT" "$SEGMENT" "$FACTOR_OUTPUT"
run_check "$BASELINE_OUTPUT" bash -c 'cd -- "$1" && python3 -m portfolio.baseline --artifact-root "$2" --segment "$3" --output "$4"' _ "$RESEARCH_DIR" "$ARTIFACT_ROOT" "$SEGMENT" "$BASELINE_OUTPUT"
run_check "$OPTIMIZER_OUTPUT" bash -c 'cd -- "$1" && uv run --project "$2" --locked --offline python -m portfolio.report --artifact-root "$3" --segment "$4" --output "$5"' _ "$RESEARCH_DIR" "$RESEARCH_DIR/portfolio" "$ARTIFACT_ROOT" "$SEGMENT" "$OPTIMIZER_OUTPUT"

if ((ALPHA_REPO_SEEN == 1)); then
  run_check 'etf11-panel.export' python3 -c '
import json
import os
import sys
from pathlib import Path

research_dir, artifact_root, output_path = map(Path, sys.argv[1:])
sys.path.insert(0, str(research_dir))
from panel import load_panel

descriptor = os.open(output_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
try:
    os.fchmod(descriptor, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", closefd=True) as output:
        for row in load_panel(Path(artifact_root)).rows:
            output.write(json.dumps(vars(row), allow_nan=False, separators=(",", ":")))
            output.write("\n")
except BaseException:
    try:
        os.close(descriptor)
    except OSError:
        pass
    try:
        os.unlink(output_path)
    except OSError:
        pass
    raise
' "$RESEARCH_DIR" "$ARTIFACT_ROOT" "$PANEL_OUTPUT"

  run_check 'etf11-panel.parquet.export' "${ALPHA_PYTHON[@]}" -c '
import io
import os
import sys
from pathlib import Path

import polars as pl

source_path, output_path = map(Path, sys.argv[1:])
buffer = io.BytesIO()
pl.read_ndjson(source_path, infer_schema_length=None).write_parquet(buffer)
descriptor = os.open(output_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
try:
    os.fchmod(descriptor, 0o600)
    with os.fdopen(descriptor, "wb", closefd=True) as output:
        output.write(buffer.getvalue())
except BaseException:
    try:
        os.close(descriptor)
    except OSError:
        pass
    try:
        os.unlink(output_path)
    except OSError:
        pass
    raise
' "$PANEL_OUTPUT" "$PANEL_PARQUET_OUTPUT"

  ALPHA_ARGS=(
    "${ALPHA_PYTHON[@]}" -m lagrange_alpha.evaluate
    --jsonl "$PANEL_OUTPUT"
    --segment "$SEGMENT"
    --output "$ALPHA_OUTPUT"
  )
  if [[ "$SEGMENT" == evaluation ]]; then
    ALPHA_ARGS+=(--evaluation-lock-file "$EVAL_LOCK_FILE")
    if ((EVAL_LOCK_CLAIMED_THIS_RUN == 1 || ALLOW_REPEAT_EVALUATION == 1)); then
      ALPHA_ARGS+=(--allow-repeat-evaluation)
    fi
  fi

  EVAL_STDERR_TMP=$(umask 077 && mktemp) || fail 'cannot prepare private lagrange_alpha.evaluate diagnostics'
  ALPHA_EXIT=0
  if "${ALPHA_ARGS[@]}" >/dev/null 2>"$EVAL_STDERR_TMP"; then
    :
  else
    ALPHA_EXIT=$?
  fi
  if ((ALPHA_EXIT != 0)); then
    python3 - "$EVAL_STDERR_TMP" <<'PY'
import re
import sys
from pathlib import Path

try:
    message = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
except OSError:
    message = ""
message = "".join(character if character.isprintable() else " " for character in message)
message = re.sub(r"[0-9]+(?:\.[0-9]+)?", "<num>", message)
message = " ".join(message.split())[:1000] or "no diagnostic"
print(f"lagrange_alpha.evaluate failed: {message}", file=sys.stderr)
PY
  fi
  ALPHA_STATUS=$(python3 -c '
import json
import re
import sys
from pathlib import Path

report_path = Path(sys.argv[1])
exit_code = int(sys.argv[2])
performance_passed = False
promoted = []
ohlc_fidelity = "unknown"
try:
    report = json.loads(report_path.read_text(encoding="utf-8"))
    runtime = report.get("runtime")
    performance_passed = isinstance(runtime, dict) and runtime.get("performance_gate_passed") is True
    fidelity = report.get("ohlc_fidelity")
    if isinstance(fidelity, str) and re.fullmatch(r"[A-Za-z0-9_.-]+", fidelity):
        ohlc_fidelity = fidelity
    gates = report.get("promotion_gates")
    if isinstance(gates, dict):
        promoted = sorted(
            name for name, gate in gates.items()
            if isinstance(name, str)
            and re.fullmatch(r"[A-Za-z0-9_.-]+", name)
            and isinstance(gate, dict)
            and gate.get("promoted") is True
        )
except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
    pass
print(
    "lagrange_alpha.evaluate exit={} performance_gate_passed={} promoted_candidates={} ohlc_fidelity={}".format(
        exit_code,
        str(performance_passed).lower(),
        ",".join(promoted) if promoted else "none",
        ohlc_fidelity,
    )
)
' "$ALPHA_OUTPUT" "$ALPHA_EXIT" 2>/dev/null) || ALPHA_STATUS="lagrange_alpha.evaluate exit=$ALPHA_EXIT performance_gate_passed=false promoted_candidates=none ohlc_fidelity=unknown"
  printf '%s\n' "$ALPHA_STATUS"
  ((ALPHA_EXIT == 0)) || exit "$ALPHA_EXIT"
fi

STUDY_COMPLETED=1
exit 0

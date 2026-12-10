#!/usr/bin/env bash
# Provider-free fixture coverage for immutable release install/start contracts
# and encrypted backups. It never talks to a Docker daemon, DB, systemd, or a
# provider; every Docker/system command below is a fixture binary.
set -euo pipefail

script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(cd "$script_dir/../.." && pwd)
ops=$root/scripts/ops

# Establish one root-like process for every root-only fixture. Inside it, run
# fixture commands directly; do not nest fakeroot around individual commands.
# A runner absence is an explicit test-environment failure, never PASS-on-skip.
if [ "$(id -u)" -ne 0 ]; then
  if [ "${LAGRANGE_PRODUCTION_OPS_ROOT_FIXTURE_CHILD:-0}" = 1 ]; then
    echo 'TEST_ENVIRONMENT_ERROR: production-ops root fixture did not obtain root identity' >&2
    exit 1
  fi
  if unshare -Ur true >/dev/null 2>&1; then
    exec unshare -Ur env LAGRANGE_PRODUCTION_OPS_ROOT_FIXTURE_CHILD=1 \
      bash "$script_dir/production-ops-self-test.sh" "$@"
  fi
  if command -v fakeroot >/dev/null 2>&1; then
    exec fakeroot env LAGRANGE_PRODUCTION_OPS_ROOT_FIXTURE_CHILD=1 \
      bash "$script_dir/production-ops-self-test.sh" "$@"
  fi
  echo 'TEST_ENVIRONMENT_ERROR: production-ops root fixture requires user namespaces or fakeroot' >&2
  exit 1
fi

# Run the focused simulation suites before installing any fixture PATH shims.
# Their exit status remains part of the existing production-ops entrypoint.
python3 -B "$ops/test_owner_beta_simulation_operations.py"
python3 -B "$ops/test_owner_beta_simulation_backup.py"

# Protected install readers reject writable or non-root ancestors, and the
# release flow executes a wrapper from the installed release. /run is root-owned
# but some hosted runners mount it noexec, so keep this uniquely owned fixture
# below /var/lib, like the backup fixture.
tmp=$(mktemp -d /var/lib/lagrange-production-ops.XXXXXX)
backup_fixture=
trap 'rm -rf -- "$tmp"; if [ -n "$backup_fixture" ]; then rm -rf -- "$backup_fixture"; fi' EXIT

bash "$ops/production-ops-static-check.sh" >/dev/null

plan=$(bash "$ops/deploy-production-release.sh" --dry-run \
  --commit 1111111111111111111111111111111111111111)
grep -Fq 'DRY_RUN: no Git archive' <<<"$plan"
backup_plan=$(bash "$ops/run-production-backup.sh" --plan)
grep -Fq 'PLAN_ONLY: no protected config/key read' <<<"$backup_plan"
install_plan=$(bash "$ops/install-production-backup.sh" --dry-run)
grep -Fq 'never starts them' <<<"$install_plan"

# fakeroot cannot change the host /tmp mode. This fixture-only stat shim models
# the root-owned non-writable test hierarchy while leaving the host untouched.
# It is applied solely to immutable-release fixture subprocesses.
trust_bin=$tmp/trust-bin
mkdir -p "$trust_bin"
real_stat=$(command -v stat)
real_install=$(command -v install)
real_tar=$(command -v tar)
cat >"$trust_bin/stat" <<'SH'
#!/usr/bin/env bash
set -euo pipefail
format=
previous=
for argument in "$@"; do
  if [ "$previous" = -c ]; then
    format=$argument
    previous=
    continue
  fi
  previous=$argument
done
target=${!#}
case "$target" in
  /|/tmp|"${FAKE_TRUST_ROOT:?}"|"${FAKE_TRUST_ROOT:?}"/*) ;;
  *) exec "${REAL_STAT_BIN:?}" "$@" ;;
esac
mode=755
case "$target" in
  "${FAKE_UNTRUSTED_MANIFEST:-/not-a-fixture-path}") mode=644 ;;
  */.lagrange-release|*/.lagrange-release-manifest|*/.lagrange-release.lock|*/.env|*/production*.env|*/image-manifest-*|*/.release-image-override.*)
    mode=600
    ;;
esac
case "$format" in
  %u:%g:%a) printf '0:0:%s\n' "$mode" ;;
  %u:%a) printf '0:%s\n' "$mode" ;;
  %a) printf '%s\n' "$mode" ;;
  *) exec "${REAL_STAT_BIN:?}" "$@" ;;
esac
SH
chmod 0755 "$trust_bin/stat"
cat >"$trust_bin/install" <<'SH'
#!/usr/bin/env bash
set -euo pipefail
filtered=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    -o|-g|--owner|--group) [ "$#" -ge 2 ] || exit 97; shift 2 ;;
    --owner=*|--group=*) shift ;;
    *) filtered+=("$1"); shift ;;
  esac
done
exec "${REAL_INSTALL_BIN:?}" "${filtered[@]}"
SH
cat >"$trust_bin/chown" <<'SH'
#!/usr/bin/env bash
# fakeroot cannot always map chown(2) in restricted CI filesystems. The release
# fixture's stat shim supplies the simulated root metadata, so this is a narrow
# no-op for its one staging ownership normalization call.
set -euo pipefail
exit 0
SH
chmod 0755 "$trust_bin/install" "$trust_bin/chown"

# A PATH shim works only if the shell and env(1) really select it. On a file
# system mounted noexec both skip it without a message and run the real tool,
# so a fixture that must never reach a Docker daemon would reach one. Stop with
# typed facts instead: the shim name and whether the directory is noexec.
require_effective_shims() {
  local dir=$1 name resolved noexec=false
  shift
  if findmnt -no OPTIONS -T "$dir" 2>/dev/null | tr ',' '\n' | grep -qx noexec; then
    noexec=true
  fi
  for name in "$@"; do
    resolved=$(PATH="$dir:$PATH" command -v "$name" || true)
    if [ "$resolved" != "$dir/$name" ] || ! [ -x "$dir/$name" ]; then
      printf 'PRODUCTION_OPS_TEST_ENVIRONMENT_ERROR: shim=%s effective=false noexec=%s\n' \
        "$name" "$noexec" >&2
      exit 1
    fi
  done
  printf 'PRODUCTION_OPS_TEST_ENVIRONMENT: shims=%s effective=true noexec=%s\n' "$#" "$noexec"
}
require_effective_shims "$trust_bin" stat install chown

# The fixture is a clean Git repository. Protected env/manifest files stay
# outside Git exactly as in production; the known workbook remains the sole
# allowed untracked path and is excluded from the archive.
release_fixture=$tmp/release
mkdir -p "$release_fixture/repo/scripts/ops/lib" "$release_fixture/repo/deploy/compose" \
  "$release_fixture/repo/nt" "$release_fixture/repo/configs" \
  "$release_fixture/repo/migrations" "$release_fixture/install"
chmod 0700 "$release_fixture"
chmod 0755 "$release_fixture/install"
cp "$ops/deploy-production-release.sh" "$release_fixture/repo/scripts/ops/"
cp "$ops/compose-release.sh" "$release_fixture/repo/scripts/ops/"
cp "$ops/lib/release-image-manifest.sh" "$release_fixture/repo/scripts/ops/lib/"
cp "$ops/lib/release-compose-policy.sh" "$release_fixture/repo/scripts/ops/lib/"
cp "$ops/lib/dotenv.sh" "$release_fixture/repo/scripts/ops/lib/"
cp "$ops/lib/owner-beta-daily-release.sh" "$release_fixture/repo/scripts/ops/lib/"
cp "$ops/lib/owner-beta-daily-release.py" "$release_fixture/repo/scripts/ops/lib/"
cp "$ops/lib/owner-beta-paper-release.py" "$release_fixture/repo/scripts/ops/lib/"
for paper_source in owner-beta-paper-lifecycle.py owner-beta-paper-serving.py owner-beta-paper-operations.py \
  owner-beta-paper-evidence.py owner-beta-daily-base.py; do
  cp "$ops/lib/$paper_source" "$release_fixture/repo/scripts/ops/lib/"
done
# Test-only CLI collaborator, sealed into this disposable Git fixture.
python3 - "$release_fixture" <<'PAPER_COMPONENT_GENERATOR'
import sys
from pathlib import Path
body = r'''# Test-local CLI collaborator: COMPONENT_ONLY/P3_NOT_EXERCISED.
# Genuine P3 remains mandatory in the separate hosted G1 -> G2 path.
import fcntl
import hashlib
import os
import re
import stat
import sys
from pathlib import Path

BASE = Path(__FIXTURE_BASE__)
TRACE = BASE / "paper-component.calls"
FAULT = BASE / "paper-component.fail"

def require(value):
    if not value:
        raise ValueError("FIXTURE_PAPER_COMPONENT_SCOPE")

def plain(path, directory=False):
    require(path.is_absolute() and str(path) == os.path.normpath(str(path)))
    require(BASE.resolve() == BASE and not BASE.is_symlink())
    relative = path.relative_to(BASE)
    cursor = BASE
    for part in relative.parts:
        cursor = cursor / part
        require(not cursor.is_symlink())
    require(path.is_dir() if directory else path.is_file())
    info = path.stat()
    require(info.st_uid == os.geteuid())
    if not directory:
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    return path.read_bytes() if not directory else None

def main():
    args = sys.argv[1:]
    require(args and args[0] in ("stage", "verify", "reader-guard", "history-preflight"))
    verb, args = args[0], args[1:]
    values, no_reserve, inventory = {}, False, False
    while args:
        key, args = args[0], args[1:]
        if key == "--no-reserve":
            require(verb == "reader-guard" and not no_reserve)
            no_reserve = True
        elif key == "--history-inventory":
            # --history-present stays refused: this scenario has no Paper marker.
            require(verb == "reader-guard" and not inventory)
            inventory = True
        else:
            require(key in ("--install-root", "--target-release", "--commit",
                            "--manifest-sha256", "--lock-fd")
                    and key not in values and args)
            values[key], args = args[0], args[1:]
    expected = {"--install-root", "--target-release", "--commit"}
    if verb == "stage":
        expected.add("--manifest-sha256")
    if verb in ("reader-guard", "history-preflight"):
        # Without a marker the guard proves absence itself under the held lock.
        require(verb == "history-preflight" or inventory)
        expected.add("--lock-fd")
    else:
        require(not inventory)
    require(set(values) == expected)
    commit = values["--commit"]
    require(re.fullmatch("[0-9a-f]{40}", commit))
    root, target = Path(values["--install-root"]), Path(values["--target-release"])
    require(root.parent == BASE and re.fullmatch(r"install|negative-install-[a-z0-9-]+", root.name))
    plain(root, True)
    require(target.parent == root / "releases")
    plain(target, True)
    if verb in ("stage", "history-preflight"):
        require(re.fullmatch(re.escape(".staging." + commit + ".") + r"[A-Za-z0-9]{6}", target.name))
    else:
        require(target.name == commit)
    if "--lock-fd" in values:
        require(re.fullmatch("[0-9]{1,5}", values["--lock-fd"]) and int(values["--lock-fd"]) >= 3)
        lock = root / ".lagrange-release.lock"
        held = os.fstat(int(values["--lock-fd"]))
        named = os.lstat(lock)
        require(stat.S_ISREG(held.st_mode) and held.st_size == 0
                and (held.st_dev, held.st_ino) == (named.st_dev, named.st_ino))
        # A second open file description must be refused: the caller holds the lock.
        probe = os.open(lock, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            try:
                fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = False
            except BlockingIOError:
                locked = True
        finally:
            os.close(probe)
        require(locked)
    require(plain(target / ".lagrange-release") == (commit + "\n").encode())
    manifest = plain(target / ".lagrange-release-manifest")
    if verb == "stage":
        require(values["--manifest-sha256"] == "sha256:" + hashlib.sha256(manifest).hexdigest())
    # A collaborator invocation is valid only in this component's absent-Paper
    # filesystem scenario. This observation says nothing about database history.
    require(not any(root.glob(".owner-beta-paper*")))
    require(not any(target.glob(".owner-beta-paper*")))
    require(not os.path.lexists(target / "deploy/owner-beta-paper"))
    env = plain(target / "deploy/compose/.env").decode("ascii")
    modes = [line.split("=", 1)[1] for line in env.splitlines()
             if line.startswith("OWNER_BETA_PAPER_MODE=")]
    require(modes in ([], ["disabled"]))
    require(not any(line.startswith("OWNER_BETA_PAPER_MODE_FILE=") for line in env.splitlines()))
    fault = None
    if os.path.lexists(FAULT):
        fault = plain(FAULT).decode("ascii").strip()
        require(fault in ("stage", "verify", "reader-guard", "history-preflight"))
    fd = os.open(TRACE, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1 and info.st_size < 65536)
        mode = "preflight" if verb == "history-preflight" else ("no-reserve" if no_reserve else "reserve")
        row = "\t".join((verb, commit, str(target), mode, "inventory" if "--lock-fd" in values else "-")) + "\n"
        require(os.write(fd, row.encode("ascii")) == len(row))
    finally:
        os.close(fd)
    require(fault != verb)
    if verb == "reader-guard":
        print("PAPER_READER_GUARD: LEGACY_OFF")
    elif verb == "history-preflight":
        print("PAPER_HISTORY_PREFLIGHT: ABSENT")

if __name__ != "__main__":
    raise RuntimeError("FIXTURE_PAPER_COMPONENT_SCOPE")
try:
    main()
except (ValueError, OSError, UnicodeError):
    print("FIXTURE_PAPER_COMPONENT_SCOPE", file=sys.stderr)
    raise SystemExit(1)
'''
ancestor = Path(sys.argv[1])
target = ancestor / "repo/scripts/ops/lib/owner-beta-paper-release.py"
target.write_text(body.replace("__FIXTURE_BASE__", repr(str(ancestor))))
target.chmod(0o644)
PAPER_COMPONENT_GENERATOR
echo 'PRODUCTION_OPS_COMPONENT: COMPONENT_ONLY/P3_NOT_EXERCISED'
cp "$ops/lib/kis-read-compose.sh" "$release_fixture/repo/scripts/ops/lib/"
# Include the real Paper source bundle before sealing the fixture Git archive.
# The copied CLI below scopes this installer component to absent Paper state.
# Whole producer/ELF/history validation remains mandatory in hosted G1 -> G2.
for paper_source in \
  deploy/db/owner-beta-paper-audit.sql \
  docs/contracts/owner-beta-paper-audit-projection-v1.json \
  docs/contracts/owner-beta-paper-operations-v1.schema.json \
  docs/contracts/owner-beta-paper-operations-archive-v1.schema.json \
  migrations/0068_owner_beta_paper_operations_v1.up.sql; do
  mkdir -p "$release_fixture/repo/$(dirname "$paper_source")"
  cp "$root/$paper_source" "$release_fixture/repo/$paper_source"
done
# Legacy fake-Docker lane has no daily history; new daily behavior has dedicated
# actual-root, failure-order and actual Docker transport tests in CI.
cat >"$release_fixture/repo/scripts/ops/lib/owner-beta-daily-operations.py" <<'PY'
import os, sys
args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
if args.get("--mode") != "apply" or os.fstat(int(args["--lock-fd"])).st_size != 0:
    raise SystemExit(2)
if args.get("--operation") == "guard-nightly-api":
    if args.get("--expected-nightly-daily-control") != "DISABLED:4" or not os.environ.get("FAKE_NIGHTLY_PAPER_ORIGIN"):
        raise SystemExit(2)
    if args.get("--expected-nightly-paper-origin") != os.environ["FAKE_NIGHTLY_PAPER_ORIGIN"]:
        raise SystemExit(1)
    print("DAILY_OPERATION: NIGHTLY_WRITERS_QUIESCENT")
    raise SystemExit(0)
if args.get("--operation") not in ("guard", "guard-processes"):
    raise SystemExit(2)
print("DAILY_OPERATION: LEGACY_OFF")
PY
# The shell fixture substitutes only the privileged transport. The separate
# simulation operations tests exercise the actual controller and fake Docker.
cat >"$release_fixture/repo/scripts/ops/lib/owner-beta-simulation-operations.py" <<'PY'
import os, sys
if sys.argv[1] != "transition":
    raise SystemExit(2)
args = dict(zip(sys.argv[2::2], sys.argv[3::2]))
if os.fstat(int(args["--lock-fd"])).st_size != 0:
    raise SystemExit(2)
action = args["--action"]
if action == "activate":
    target = args["--install-root"]
    tmp = target + "/.current.fixture"
    os.symlink("releases/" + args["--commit"], tmp)
    os.replace(tmp, target + "/current")
    print("SIMULATION_OPERATION: LEGACY_OFF_ACTIVATED")
elif action == "inspect":
    print("SIMULATION_OPERATION: " + ("MAINTENANCE_REQUIRED" if os.environ.get("FAKE_SIM_REQUIRED") == "1" else "LEGACY_OFF"))
elif action == "drain":
    print("SIMULATION_OPERATION: DRAINED_OFF")
elif action == "start":
    print("SIMULATION_OPERATION: STARTED")
elif action == "ready":
    if os.environ.get("FAKE_SIM_NOT_READY") == "1":
        raise SystemExit(1)
    if "--report-handoff-bindings" in sys.argv:
        source = os.environ.get("FAKE_HANDOFF_SOURCE_COMMIT", args["--commit"])
        print("SIMULATION_OPERATION: RELEASE_START_READY source=" + source + " target=" + args["--commit"])
    else:
        print("SIMULATION_OPERATION: RELEASE_START_READY")
elif action == "begin-release":
    print("SIMULATION_OPERATION: RELEASE_START_BEGUN " + "a" * 32)
elif action == "finish-release":
    print("SIMULATION_OPERATION: RELEASE_START_FINISHED")
elif action == "dispose-failed-start":
    # The installer must hold the release lock and current must already be the
    # requested release; this action never publishes or switches anything.
    import fcntl
    probe = os.open(args["--install-root"] + "/.lagrange-release.lock", os.O_RDONLY | os.O_NOFOLLOW)
    try:
        fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
        raise SystemExit(3)
    except BlockingIOError:
        pass
    finally:
        os.close(probe)
    commit = args["--commit"]
    if (os.readlink(args["--install-root"] + "/current") != "releases/" + commit or
            args["--target-release"] != args["--install-root"] + "/releases/" + commit):
        raise SystemExit(4)
    trace = os.environ.get("FAKE_SIM_DISPOSE_TRACE")
    if trace:
        with open(trace, "a") as stream:
            stream.write(commit + "\n")
    print("SIMULATION_OPERATION: " + os.environ.get("FAKE_SIM_DISPOSE_OUTPUT", "FAILED_START_DISPOSED"))
else:
    raise SystemExit(2)
PY
cat >"$release_fixture/repo/scripts/ops/lib/retained-eod-resume-state.py" <<'PY'
import argparse
import os
parser = argparse.ArgumentParser()
for option in ("install-root", "source-commit", "target-commit", "commit", "release-root", "project"):
    parser.add_argument("--" + option, required=True)
args = parser.parse_args()
source, target = args.source_commit, args.target_commit
pinned = os.environ.get("FAKE_RETAINED_PINNED", "0") == "1"
enabled = os.environ.get("FAKE_RETAINED_TIMER_ENABLED", "0") == "1"
endpoint = os.environ.get("FAKE_RETAINED_ENDPOINT", "0") == "1"
if source == target:
    decision = "PRESERVE" if pinned and endpoint else "BASE"
else:
    if endpoint and not pinned or pinned and enabled:
        raise SystemExit(2)
    decision = "BASE"
log_path = os.environ.get("FAKE_RETAINED_HELPER_LOG")
if log_path:
    with open(log_path, "a", encoding="ascii") as sink:
        sink.write(source + "|" + target + "|" + decision + "\n")
print("RETAINED_EOD_RESUME: " + decision)
PY
cat >"$release_fixture/repo/scripts/ops/lib/owner-beta-simulation-release.py" <<'PY'
import sys
if sys.argv[1] != "reader-check":
    raise SystemExit(2)
print("SIMULATION_READER_REQUIRED")
PY
cat >"$release_fixture/repo/scripts/ops/lib/service-status-policy.py" <<'PY'
import sys
if sys.argv[1] != "startup":
    raise SystemExit(2)
print("absent")
PY
printf '%s\n' '#!/usr/bin/env bash' 'exit 0' \
  >"$release_fixture/repo/scripts/ops/validate-production-config.sh"
printf '%s\n' '#!/usr/bin/env bash' 'exit 0' \
  >"$release_fixture/repo/scripts/ops/provision-linux.sh"
cat >"$release_fixture/repo/scripts/ops/kis-historical-price-beta-artifact.sh" <<'SH'
#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' approval-check >>"${COMPOSE_FAKE_LOG:?}"
printf '%s\n' "$*" >"${OWNER_BETA_FAKE_ARGS:?}"
[ "${OWNER_BETA_FAKE_APPROVAL_FAIL:-0}" = 0 ] || exit 2
if [ "${OWNER_BETA_FAKE_APPROVAL_BAD_OUTPUT:-0}" = 1 ]; then
  printf 'HISTORICAL_PRICE_BETA_APPROVAL status=ok operation=check approval_status=APPROVED\n'
  exit 0
fi
printf '%s\n' 'HISTORICAL_PRICE_BETA_APPROVAL status=ok operation=check approval_registry_sha256=sha256:eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee approval_status=APPROVED audience=OWNER_ONLY vendor_snapshot=true strict_pit=false capability=PRICE_RETURN_ONLY materialization_status=MATERIALIZED registration_status=UNREGISTERED publication_status=NOT_PUBLISHED instrument_count=11 session_count=2452 bar_count=26972'
SH
chmod 0755 "$release_fixture/repo/scripts/ops/"*.sh
cp "$root/deploy/compose/compose.yml" \
  "$release_fixture/repo/deploy/compose/compose.yml"
cp "$root/deploy/compose/compose.intraday.yml" \
  "$release_fixture/repo/deploy/compose/compose.intraday.yml"
cp "$root/deploy/compose/compose.market-stream.yml" \
  "$release_fixture/repo/deploy/compose/compose.market-stream.yml"
cp "$root/deploy/compose/compose.service-status.yml" \
  "$release_fixture/repo/deploy/compose/compose.service-status.yml"
cp "$root/deploy/compose/compose.retained-eod-publication.yml" \
  "$release_fixture/repo/deploy/compose/compose.retained-eod-publication.yml"
printf '%s\n' fixture >"$release_fixture/repo/nt/fixture"
printf '%s\n' fixture >"$release_fixture/repo/configs/fixture"
printf '%s\n' fixture >"$release_fixture/repo/migrations/fixture"
git -C "$release_fixture/repo" init -q
git -C "$release_fixture/repo" config user.name test
git -C "$release_fixture/repo" config user.email test@example.invalid
git -C "$release_fixture/repo" add .
git -C "$release_fixture/repo" commit -qm first
commit_one=$(git -C "$release_fixture/repo" rev-parse HEAD)
mkdir -p "$release_fixture/repo/docs"
printf '%s' official-workbook-fixture \
  >"$release_fixture/repo/docs/kis_openapi_entiredocs_20260818_030007.xlsx"
printf 'LAGRANGE_DATA_DIR=/var/lib/lagrange/data\nLAGRANGE_CODE_COMMIT=%s\n' "$commit_one" \
  >"$release_fixture/production.env"
chmod 0600 "$release_fixture/production.env"

write_image_manifest() {
  local path=$1 commit=$2 service index image_id
  {
    printf '%s\n' LAGRANGE_RELEASE_MANIFEST_V3
    printf 'commit|%s\n' "$commit"
    index=0
    for service in db-role-bootstrap db-migrate api-server web research-worker \
      recommendation-runner candidate-runner owner-beta-runner owner-equity-v2-runner nt-backtest-worker-1 \
      nt-backtest-worker-2 paper-scheduler owner-beta-simulation-runner; do
      index=$((index + 1))
      image_id=$(printf 'sha256:%064d' "$index")
      printf 'image|%s|lagrange-station-%s:%s|%s|%s\n' \
        "$service" "$service" "$commit" "$image_id" "$commit"
    done
  } >"$path"
  chmod 0600 "$path"
}

run_release() {
  local before=0 status=0
  if [ -f "$release_fixture/paper-component.calls" ]; then
    before=$(wc -l <"$release_fixture/paper-component.calls")
  fi
  env PATH="$trust_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
    REAL_INSTALL_BIN="$real_install" \
    "$@" || status=$?
  if [ "$status" -eq 0 ]; then
    python3 - "$release_fixture" "$before" "$@" <<'PAPER_COMPONENT_ORDER' || return 1
import os
import sys
from pathlib import Path
base, offset = Path(sys.argv[1]), int(sys.argv[2])
args = sys.argv[3:]
mode = next(item for item in args if item in ("--apply", "--check", "--rollback"))
commit = args[args.index("--commit") + 1]
root = Path(args[args.index("--install-root") + 1])
rows = [line.split("\t") for line in (base / "paper-component.calls").read_text().splitlines()][offset:]
expected = (["stage", "history-preflight", "verify", "reader-guard"] if mode == "--apply"
            else ["reader-guard"])
assert [row[0] for row in rows] == expected
assert all(row[1] == commit for row in rows)
assert rows[-1][3] == ("no-reserve" if mode == "--check" else "reserve")
# No marker exists: every history decision is proven by the guard, under the held lock.
assert [row[4] for row in rows if row[0] in ("history-preflight", "reader-guard")] == \
    ["inventory"] * (2 if mode == "--apply" else 1)
for row in rows:
    if row[0] in ("stage", "history-preflight"):
        assert Path(row[2]).parent == root / "releases" and Path(row[2]).name.startswith(".staging.")
    else:
        assert Path(row[2]) == root / "releases" / commit
assert not any(root.glob(".owner-beta-paper*"))
assert not os.path.lexists(root / "releases" / commit / "deploy/owner-beta-paper")
PAPER_COMPONENT_ORDER
  fi
  return "$status"
}

run_bad_env_apply() {
  local name=$1 env_file=$2 expected=$3 sentinel=$4 negative_install out calls_before
  calls_before=$(wc -l <"$release_fixture/paper-component.calls")
  negative_install=$release_fixture/negative-install-$name
  out=$tmp/env-$name.out
  mkdir -p "$negative_install"
  chmod 0755 "$negative_install"
  if (
    # The shell value deliberately matches the requested commit. It must not
    # rescue any missing, malformed, duplicate, or wrong protected-file pin.
    export LAGRANGE_CODE_COMMIT=$commit_one
    run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
      --apply --commit "$commit_one" --env-source "$env_file" \
      --install-root "$negative_install" --release-manifest "$manifest_one"
  ) >"$out" 2>&1; then
    echo "production-ops-self-test: invalid protected env unexpectedly passed: $name" >&2
    exit 1
  fi
  [ "$(wc -l <"$release_fixture/paper-component.calls")" -eq "$calls_before" ]
  grep -Fq "$expected" "$out"
  if grep -Fq "$sentinel" "$out"; then
    echo "production-ops-self-test: protected env sentinel leaked: $name" >&2
    exit 1
  fi
  [ ! -e "$negative_install/current" ] && [ ! -L "$negative_install/current" ]
  [ ! -e "$negative_install/releases/$commit_one" ] &&
    [ ! -L "$negative_install/releases/$commit_one" ]
  for name in deploy nt configs migrations scripts; do
    [ ! -e "$negative_install/$name" ] && [ ! -L "$negative_install/$name" ]
  done
}

manifest_one=$release_fixture/image-manifest-one
write_image_manifest "$manifest_one" "$commit_one"
if run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --apply --commit "$commit_one" --env-source "$release_fixture/production.env" \
  --install-root "$release_fixture/install" >"$tmp/missing-manifest.out" 2>&1; then
  echo 'production-ops-self-test: manifest-less apply unexpectedly passed' >&2
  exit 1
fi
grep -Fq -- '--apply requires --release-manifest' "$tmp/missing-manifest.out"

run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --apply --commit "$commit_one" --env-source "$release_fixture/production.env" \
  --install-root "$release_fixture/install" --release-manifest "$manifest_one"
[ "$(readlink "$release_fixture/install/current")" = "releases/$commit_one" ]
[ "$(stat -c %a "$release_fixture/install/releases/$commit_one/deploy/compose/.env")" = 600 ]
grep -Fxq "LAGRANGE_CODE_COMMIT=$commit_one" \
  "$release_fixture/install/releases/$commit_one/deploy/compose/.env"
[ "$(stat -c %a "$release_fixture/install/releases/$commit_one/.lagrange-release-manifest")" = 600 ]
[ "$(sha256sum "$manifest_one" | awk '{print $1}')" = \
  "$(sha256sum "$release_fixture/install/releases/$commit_one/.lagrange-release-manifest" | awk '{print $1}')" ]
[ ! -e "$release_fixture/install/releases/$commit_one/docs/kis_openapi_entiredocs_20260818_030007.xlsx" ]

# Inject dependency failures only in fresh, disposable component installs.
for component_verb in stage history-preflight verify reader-guard; do
  negative_install=$release_fixture/negative-install-component-$component_verb
  calls_before=$(wc -l <"$release_fixture/paper-component.calls")
  printf '%s\n' "$component_verb" >"$release_fixture/paper-component.fail"
  chmod 0600 "$release_fixture/paper-component.fail"
  if run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
    --apply --commit "$commit_one" --env-source "$release_fixture/production.env" \
    --install-root "$negative_install" --release-manifest "$manifest_one" \
    >"$tmp/component-$component_verb.out" 2>&1; then
    echo 'production-ops-self-test: component failure did not propagate' >&2
    exit 1
  fi
  rm -- "$release_fixture/paper-component.fail"
  case "$component_verb" in
    stage) expected_calls=1 ;; history-preflight) expected_calls=2 ;;
    verify) expected_calls=3 ;; reader-guard) expected_calls=4 ;;
  esac
  [ "$(( $(wc -l <"$release_fixture/paper-component.calls") - calls_before ))" -eq "$expected_calls" ]
  [ "$(tail -n 1 "$release_fixture/paper-component.calls" | cut -f1)" = "$component_verb" ]
  [ ! -e "$negative_install/current" ] && [ ! -L "$negative_install/current" ]
  case "$component_verb" in
    stage|history-preflight)
      # A refusal before publication leaves no release directory to strand.
      [ ! -e "$negative_install/releases/$commit_one" ] &&
        [ ! -L "$negative_install/releases/$commit_one" ] ;;
  esac
  [ "$(readlink "$release_fixture/install/current")" = "releases/$commit_one" ]
done
python3 - "$release_fixture" "$commit_one" <<'PAPER_COMPONENT_REFUSALS'
import os
import subprocess
import sys
from pathlib import Path
base, commit = Path(sys.argv[1]), sys.argv[2]
root = base / "install"
cli = base / "repo/scripts/ops/lib/owner-beta-paper-release.py"
args = [sys.executable, str(cli), "reader-guard", "--install-root", str(root),
        "--target-release", str(root / "releases" / commit), "--commit", commit]
trace = base / "paper-component.calls"
before = trace.read_bytes()
for extra in (["--history-present"], ["--commit", commit]):
    assert subprocess.run(args + extra, capture_output=True, timeout=5).returncode != 0
    assert trace.read_bytes() == before
outside = list(args)
outside[outside.index("--target-release") + 1] = str(base / "repo")
assert subprocess.run(outside, capture_output=True, timeout=5).returncode != 0
assert trace.read_bytes() == before
marker = root / ".owner-beta-paper-reader-floor"
marker.symlink_to("absent-component-marker")
try:
    assert subprocess.run(args, capture_output=True, timeout=5).returncode != 0
    assert trace.read_bytes() == before
finally:
    marker.unlink()
PAPER_COMPONENT_REFUSALS

run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --check --commit "$commit_one" --install-root "$release_fixture/install" >"$tmp/check.out"
grep -Fq 'PRODUCTION_RELEASE_CHECK: PASS' "$tmp/check.out"

if ! (
  # A shell override must not change the protected installed env binding.
  export LAGRANGE_CODE_COMMIT=2222222222222222222222222222222222222222
  run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
    --check --commit "$commit_one" --install-root "$release_fixture/install"
); then
  echo 'production-ops-self-test: shell commit override changed valid installed binding' >&2
  exit 1
fi

env_sentinel=PROTECTED_ENV_SENTINEL_DO_NOT_PRINT_8c8f5d3c
wrong_pin_env=$release_fixture/production-wrong-pin.env
printf 'LAGRANGE_DATA_DIR=/var/lib/lagrange/data\nLAGRANGE_CODE_COMMIT=2222222222222222222222222222222222222222\nENV_SENTINEL=%s\n' \
  "$env_sentinel" >"$wrong_pin_env"
chmod 0600 "$wrong_pin_env"
run_bad_env_apply wrong-pin "$wrong_pin_env" \
  'env-source LAGRANGE_CODE_COMMIT does not match requested release commit' "$env_sentinel"

missing_pin_env=$release_fixture/production-missing-pin.env
printf 'LAGRANGE_DATA_DIR=/var/lib/lagrange/data\nENV_SENTINEL=%s\n' \
  "$env_sentinel" >"$missing_pin_env"
chmod 0600 "$missing_pin_env"
run_bad_env_apply missing-pin "$missing_pin_env" \
  'env-source LAGRANGE_CODE_COMMIT is missing' "$env_sentinel"

empty_pin_env=$release_fixture/production-empty-pin.env
printf 'LAGRANGE_DATA_DIR=/var/lib/lagrange/data\nLAGRANGE_CODE_COMMIT=\nENV_SENTINEL=%s\n' \
  "$env_sentinel" >"$empty_pin_env"
chmod 0600 "$empty_pin_env"
run_bad_env_apply empty-pin "$empty_pin_env" \
  'env-source LAGRANGE_CODE_COMMIT is invalid' "$env_sentinel"

duplicate_pin_env=$release_fixture/production-duplicate-pin.env
printf 'LAGRANGE_DATA_DIR=/var/lib/lagrange/data\nLAGRANGE_CODE_COMMIT=%s\nLAGRANGE_CODE_COMMIT=2222222222222222222222222222222222222222\nENV_SENTINEL=%s\n' \
  "$commit_one" "$env_sentinel" >"$duplicate_pin_env"
chmod 0600 "$duplicate_pin_env"
run_bad_env_apply duplicate-pin "$duplicate_pin_env" \
  'env-source has invalid dotenv syntax' "$env_sentinel"

invalid_pin_env=$release_fixture/production-invalid-pin.env
printf 'LAGRANGE_DATA_DIR=/var/lib/lagrange/data\nLAGRANGE_CODE_COMMIT=not-a-commit\nENV_SENTINEL=%s\n' \
  "$env_sentinel" >"$invalid_pin_env"
chmod 0600 "$invalid_pin_env"
run_bad_env_apply invalid-pin "$invalid_pin_env" \
  'env-source LAGRANGE_CODE_COMMIT is invalid' "$env_sentinel"

if run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --check --commit "$commit_one" --install-root "$release_fixture/install" \
  --release-manifest "$manifest_one" >"$tmp/external-check.out" 2>&1; then
  echo 'production-ops-self-test: check accepted a second manifest unexpectedly' >&2
  exit 1
fi
grep -Fq -- '--release-manifest is allowed only with --apply' "$tmp/external-check.out"

# --dispose-failed-simulation-start: lock, then validate_current, then the
# simulation transition; it never publishes or switches. run_release is not used
# because its order probe only understands apply/check/rollback.
dispose_trace=$tmp/dispose.trace
dispose_install=$release_fixture/install
dispose_release() {
  env PATH="$trust_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
    REAL_INSTALL_BIN="$real_install" FAKE_SIM_DISPOSE_TRACE="$dispose_trace" "$@"
}
dispose_current_before=$(readlink "$dispose_install/current")
dispose_releases_before=$(ls -A "$dispose_install/releases")
dispose_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --dispose-failed-simulation-start --commit "$commit_one" --install-root "$dispose_install" \
  >"$tmp/dispose.out"
grep -Fq "PRODUCTION_FAILED_SIMULATION_START_DISPOSED: PASS commit=$commit_one" "$tmp/dispose.out"
[ "$(cat "$dispose_trace")" = "$commit_one" ]
[ "$(readlink "$dispose_install/current")" = "$dispose_current_before" ]
[ "$(ls -A "$dispose_install/releases")" = "$dispose_releases_before" ]
if dispose_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --dispose-failed-simulation-start --commit 3333333333333333333333333333333333333333 \
  --install-root "$dispose_install" >"$tmp/dispose-other.out" 2>&1; then
  echo 'production-ops-self-test: disposition accepted a commit that is not current' >&2
  exit 1
fi
grep -Fq 'current does not name the requested release' "$tmp/dispose-other.out"
if dispose_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --dispose-failed-simulation-start --commit "$commit_one" --install-root "$dispose_install" \
  --env-source "$release_fixture/production.env" >"$tmp/dispose-inputs.out" 2>&1; then
  echo 'production-ops-self-test: disposition accepted an external input' >&2
  exit 1
fi
grep -Fq -- '--env-source is allowed only with --apply' "$tmp/dispose-inputs.out"
if dispose_release env FAKE_SIM_DISPOSE_OUTPUT=OTHER bash \
  "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --dispose-failed-simulation-start --commit "$commit_one" --install-root "$dispose_install" \
  >"$tmp/dispose-bad.out" 2>&1; then
  echo 'production-ops-self-test: disposition accepted an unexpected result' >&2
  exit 1
fi
grep -Fq 'failed simulation start disposition result is invalid' "$tmp/dispose-bad.out"
exec {dispose_lock_fd}<>"$dispose_install/.lagrange-release.lock"
flock --exclusive --nonblock "$dispose_lock_fd"
if dispose_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --dispose-failed-simulation-start --commit "$commit_one" --install-root "$dispose_install" \
  >"$tmp/dispose-locked.out" 2>&1; then
  exec {dispose_lock_fd}>&-
  echo 'production-ops-self-test: disposition ran while the release lock was held' >&2
  exit 1
fi
exec {dispose_lock_fd}>&-
grep -Fq 'another release installation is active' "$tmp/dispose-locked.out"
# Only the success run and the unexpected-result run reached the transition.
[ "$(wc -l <"$dispose_trace")" -eq 2 ]
[ "$(readlink "$dispose_install/current")" = "$dispose_current_before" ]

bad_mode_manifest=$release_fixture/image-manifest-bad-mode
cp "$manifest_one" "$bad_mode_manifest"
chmod 0644 "$bad_mode_manifest"
if env PATH="$trust_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  FAKE_UNTRUSTED_MANIFEST="$bad_mode_manifest" \
  bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
    --apply --commit "$commit_one" --env-source "$release_fixture/production.env" \
    --install-root "$release_fixture/install" --release-manifest "$bad_mode_manifest" \
    >"$tmp/bad-mode.out" 2>&1; then
  echo 'production-ops-self-test: unsafe external manifest unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'release-manifest must be root:root mode 0600' "$tmp/bad-mode.out"

bad_shape_manifest=$release_fixture/image-manifest-bad-shape
cp "$manifest_one" "$bad_shape_manifest"
printf 'image|api-server|lagrange-station-api-server:%s|sha256:%064d|%s\n' \
  "$commit_one" 99 "$commit_one" >>"$bad_shape_manifest"
chmod 0600 "$bad_shape_manifest"
if run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --apply --commit "$commit_one" --env-source "$release_fixture/production.env" \
  --install-root "$release_fixture/install" --release-manifest "$bad_shape_manifest" \
  >"$tmp/bad-shape.out" 2>&1; then
  echo 'production-ops-self-test: duplicate manifest record unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'manifest record count is not canonical' "$tmp/bad-shape.out"

bad_separator_manifest=$release_fixture/image-manifest-bad-separator
cp "$manifest_one" "$bad_separator_manifest"
sed -i '3s/$/|/' "$bad_separator_manifest"
chmod 0600 "$bad_separator_manifest"
if run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --apply --commit "$commit_one" --env-source "$release_fixture/production.env" \
  --install-root "$release_fixture/install" --release-manifest "$bad_separator_manifest" \
  >"$tmp/bad-separator.out" 2>&1; then
  echo 'production-ops-self-test: trailing manifest separator unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'manifest image record has a trailing separator' "$tmp/bad-separator.out"

printf '%s\n' second >"$release_fixture/repo/second"
git -C "$release_fixture/repo" add second
git -C "$release_fixture/repo" commit -qm second
commit_two=$(git -C "$release_fixture/repo" rev-parse HEAD)
printf 'LAGRANGE_DATA_DIR=/var/lib/lagrange/data\nLAGRANGE_CODE_COMMIT=%s\n' "$commit_two" \
  >"$release_fixture/production-two.env"
chmod 0600 "$release_fixture/production-two.env"
manifest_two=$release_fixture/image-manifest-two
write_image_manifest "$manifest_two" "$commit_two"
run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --apply --commit "$commit_two" --env-source "$release_fixture/production-two.env" \
  --install-root "$release_fixture/install" --release-manifest "$manifest_two"
[ "$(readlink "$release_fixture/install/current")" = "releases/$commit_two" ]

installed_two_env=$release_fixture/install/releases/$commit_two/deploy/compose/.env
installed_one_env=$release_fixture/install/releases/$commit_one/deploy/compose/.env
cp "$installed_two_env" "$tmp/installed-two-env.valid"
sed "s/^LAGRANGE_CODE_COMMIT=.*/LAGRANGE_CODE_COMMIT=$commit_one/" \
  "$installed_two_env" >"$tmp/installed-two-env.wrong"
chmod 0600 "$tmp/installed-two-env.wrong"
mv -- "$tmp/installed-two-env.wrong" "$installed_two_env"
if run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --check --commit "$commit_two" --install-root "$release_fixture/install" \
  >"$tmp/check-installed-env-mismatch.out" 2>&1; then
  echo 'production-ops-self-test: check accepted inconsistent installed env' >&2
  exit 1
fi
grep -Fq 'release-compose-env LAGRANGE_CODE_COMMIT does not match requested release commit' \
  "$tmp/check-installed-env-mismatch.out"
[ "$(readlink "$release_fixture/install/current")" = "releases/$commit_two" ]
cp "$tmp/installed-two-env.valid" "$installed_two_env"
chmod 0600 "$installed_two_env"

cp "$installed_one_env" "$tmp/installed-one-env.valid"
sed "s/^LAGRANGE_CODE_COMMIT=.*/LAGRANGE_CODE_COMMIT=$commit_two/" \
  "$installed_one_env" >"$tmp/installed-one-env.wrong"
chmod 0600 "$tmp/installed-one-env.wrong"
mv -- "$tmp/installed-one-env.wrong" "$installed_one_env"
if run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --rollback --commit "$commit_one" --install-root "$release_fixture/install" \
  >"$tmp/rollback-installed-env-mismatch.out" 2>&1; then
  echo 'production-ops-self-test: rollback accepted inconsistent installed env' >&2
  exit 1
fi
grep -Fq 'release-compose-env LAGRANGE_CODE_COMMIT does not match requested release commit' \
  "$tmp/rollback-installed-env-mismatch.out"
[ "$(readlink "$release_fixture/install/current")" = "releases/$commit_two" ]
cp "$tmp/installed-one-env.valid" "$installed_one_env"
chmod 0600 "$installed_one_env"

# LEGACY_FAILURE_WITNESS_BEGIN
# Emit only a closed fixture phase and source location. Captured command output
# and protected fixture values stay private when a silent assertion fails.
legacy_fixture_stage=POST_ROLLBACK
legacy_fixture_failure() {
  local witness_status=$1 witness_line=$2 witness_stage
  trap - ERR
  case "$legacy_fixture_stage" in
    POST_ROLLBACK|LEGACY_MANIFEST|SOURCE_UNTRACKED|SOURCE_TRACKED|COMPOSE|BACKUP|FINAL)
      witness_stage=$legacy_fixture_stage ;;
    *) witness_stage=UNKNOWN ;;
  esac
  [[ "$witness_status" =~ ^[0-9]+$ ]] || witness_status=1
  if [ "$witness_status" -lt 1 ] || [ "$witness_status" -gt 255 ]; then witness_status=1; fi
  [[ "$witness_line" =~ ^[0-9]+$ ]] || witness_line=0
  printf 'PRODUCTION_OPS_FIXTURE_FAILURE: stage=%s line=%s exit=%s\n' \
    "$witness_stage" "$witness_line" "$witness_status" >&2
  exit "$witness_status"
}
set -E
trap 'legacy_fixture_failure "$?" "$LINENO"' ERR
# LEGACY_FAILURE_WITNESS_END

run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --rollback --commit "$commit_one" --install-root "$release_fixture/install"
[ "$(readlink "$release_fixture/install/current")" = "releases/$commit_one" ]

legacy_fixture_stage=LEGACY_MANIFEST
legacy_commit=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
legacy_release=$release_fixture/install/releases/$legacy_commit
mkdir -p "$legacy_release/deploy/compose"
printf '%s\n' "$legacy_commit" >"$legacy_release/.lagrange-release"
printf '%s\n' 'services: {}' >"$legacy_release/deploy/compose/compose.yml"
printf '%s\n' 'LAGRANGE_DATA_DIR=/var/lib/lagrange/data' >"$legacy_release/deploy/compose/.env"
chmod 0600 "$legacy_release/.lagrange-release" "$legacy_release/deploy/compose/.env"
if run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --rollback --commit "$legacy_commit" --install-root "$release_fixture/install" \
  >"$tmp/legacy.out" 2>&1; then
  echo 'production-ops-self-test: legacy manifest-less rollback unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'legacy manifest-less release is blocked' "$tmp/legacy.out"

legacy_fixture_stage=SOURCE_UNTRACKED
touch "$release_fixture/repo/untracked-secret"
if run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --apply --commit "$commit_two" --env-source "$release_fixture/production-two.env" \
  --install-root "$release_fixture/install" --release-manifest "$manifest_two" \
  >"$tmp/dirty.out" 2>&1; then
  echo 'production-ops-self-test: dirty release source unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'repository must have no tracked changes or unapproved untracked files' "$tmp/dirty.out"
rm "$release_fixture/repo/untracked-secret"
legacy_fixture_stage=SOURCE_TRACKED
printf '%s\n' tracked-dirty >>"$release_fixture/repo/second"
if run_release bash "$release_fixture/repo/scripts/ops/deploy-production-release.sh" \
  --apply --commit "$commit_two" --env-source "$release_fixture/production-two.env" \
  --install-root "$release_fixture/install" --release-manifest "$manifest_two" \
  >"$tmp/tracked-dirty.out" 2>&1; then
  echo 'production-ops-self-test: tracked-dirty release source unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'repository must have no tracked changes or unapproved untracked files' "$tmp/tracked-dirty.out"
git -C "$release_fixture/repo" checkout -- second

legacy_fixture_stage=COMPOSE
# The compose fixture starts no real container. It captures the generated
# override and emulates local image/container inspection only.
compose_bin=$release_fixture/compose-bin
compose_log=$release_fixture/compose.log
override_capture=$release_fixture/override.yml
owner_beta_args=$release_fixture/owner-beta-args
mkdir -p "$compose_bin"
cat >"$compose_bin/docker" <<'SH'
#!/usr/bin/env bash
set -euo pipefail
[ "${1:-}" = --host ] && [ "${2:-}" = unix:///var/run/docker.sock ] || exit 96
shift 2
printf '%s\n' "$*" >>"${COMPOSE_FAKE_LOG:?}"
image_id_for_service() {
  case "$1" in
    db-role-bootstrap) index=1 ;;
    db-migrate) index=2 ;;
    api-server) index=3 ;;
    web) index=4 ;;
    research-worker) index=5 ;;
    recommendation-runner) index=6 ;;
    candidate-runner) index=7 ;;
    owner-beta-runner) index=8 ;;
    owner-equity-v2-runner) index=9 ;;
    nt-backtest-worker-1) index=10 ;;
    nt-backtest-worker-2) index=11 ;;
    paper-scheduler) index=12 ;;
    *) exit 97 ;;
  esac
  printf 'sha256:%064d' "$index"
}
capture_override() {
  local prior= argument
  for argument in "$@"; do
    if [ "$prior" = -f ] && [[ "$argument" == */.release-image-override.* ]]; then
      cp -- "$argument" "${COMPOSE_OVERRIDE_CAPTURE:?}"
      return 0
    fi
    prior=$argument
  done
}
if [ "${1:-}" = compose ]; then
  shift
  if [[ "$*" == *' build --pull=false '* ]]; then
    printf 'compose_parallel=%s\n' "${COMPOSE_PARALLEL_LIMIT:-missing}" >>"${COMPOSE_FAKE_LOG:?}"
  fi
  capture_override "$@" || true
  command_name=
  for argument in "$@"; do
    case "$argument" in version|config|build|up|run|ps) command_name=$argument; break ;; esac
  done
  case "$command_name" in
    version|config|up|run) exit 0 ;;
    build)
      [ "${COMPOSE_PARALLEL_LIMIT:-}" = 1 ] || exit 98
      exit 0
      ;;
    ps)
      if [[ " $* " == *' -q '* ]]; then
        service=${!#}
        printf 'ctr-%s\n' "$service"
      fi
      exit 0
      ;;
    *) echo 'unexpected fake Compose command' >&2; exit 98 ;;
  esac
fi
if [ "${1:-}" = image ] && [ "${2:-}" = inspect ]; then
  target=${!#}
  actual=${PRODUCTION_FAKE_IMAGE_ID:-$target}
  printf '%s|%s\n' "$actual" "${PRODUCTION_FAKE_COMMIT:?}"
  exit 0
fi
if [ "${1:-}" = inspect ]; then
  target=${!#}
  service=${target#ctr-}
  image_id=$(image_id_for_service "$service")
  if [ "${PRODUCTION_FAKE_CONTAINER_MISMATCH_SERVICE:-}" = "$service" ]; then
    image_id=$(printf 'sha256:%064d' 99)
  fi
  printf '%s|%s\n' "$image_id" "${PRODUCTION_FAKE_COMMIT:?}"
  exit 0
fi
echo 'unexpected fake Docker command' >&2
exit 98
SH
chmod 0755 "$compose_bin/docker"
require_effective_shims "$compose_bin" docker

installed_env=$release_fixture/install/releases/$commit_one/deploy/compose/.env
installed_base=$release_fixture/install/releases/$commit_one/deploy/compose/compose.yml
installed_overlay=$release_fixture/install/releases/$commit_one/deploy/compose/compose.intraday.yml
installed_stream_overlay=$release_fixture/install/releases/$commit_one/deploy/compose/compose.market-stream.yml
disabled_env_backup=$release_fixture/disabled.env.backup
stream_fixture_metadata=(
  'OWNER_INTRADAY_QUOTE_TRANSPORT=market_ws'
  'OWNER_MARKET_STREAM_ORIGIN=https://quotes.example'
  'KIS_MARKET_STREAM_CREDENTIAL_SLOT_ID=00000000-0000-4000-8000-000000000001'
  'KIS_MARKET_STREAM_GRANT_ID=00000000-0000-4000-8000-000000000002'
  'KIS_MARKET_STREAM_CONTRACT_SHA256=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
)

fixture_die() {
  echo "production-ops-self-test: $*" >&2
  exit 1
}

assert_compose_file_order() {
  local expected_overlay=$1 expected_stream_overlay=${2:-} line compose_calls=0 expected_files actual_files overlay_args
  while IFS= read -r line; do
    case "$line" in
      'compose version'|'approval-check'|'image inspect '*|'inspect '*)
        continue
        ;;
      'compose '*)
        compose_calls=$((compose_calls + 1))
        expected_files=2
        if [ -n "$expected_overlay" ]; then
          expected_files=3
          overlay_args="-f $expected_overlay"
          if [ -n "$expected_stream_overlay" ]; then
            expected_files=4
            overlay_args+=" -f $expected_stream_overlay"
          fi
          case "$line" in
            "compose --env-file $installed_env -f $installed_base $overlay_args -f $release_fixture/install/.release-image-override.$commit_one."*)
              ;;
            *) fixture_die "unexpected Compose file order: $line" ;;
          esac
        else
          case "$line" in
            "compose --env-file $installed_env -f $installed_base -f $release_fixture/install/.release-image-override.$commit_one."*)
              ;;
            *) fixture_die "unexpected default Compose file order: $line" ;;
          esac
        fi
        actual_files=$(grep -o ' -f ' <<<"$line" | wc -l)
        [ "$actual_files" -eq "$expected_files" ] ||
          fixture_die "generated image override was not last: $line"
        ;;
      '')
        ;;
      *) fixture_die "unexpected fake Docker call: $line" ;;
    esac
  done <"$compose_log"
  [ "$compose_calls" -gt 0 ] || fixture_die 'fake Compose did not receive a config/start call'
}

assert_no_compose_startup() {
  if grep -Eq '^compose .* (config|up|run|ps)( |$)' "$compose_log"; then
    fixture_die 'rejected release reached Compose config/startup'
  fi
}

assert_web_runtime_contract() {
  local web_block build_block
  web_block=$(awk '
    /^  web:/ { in_web = 1 }
    in_web { print }
    in_web && /^  [[:alnum:]_-]+:/ && $0 !~ /^  web:/ { exit }
  ' "$installed_base")
  [ -n "$web_block" ] || fixture_die 'installed Compose fixture has no web service'
  grep -Fq 'OWNER_INTRADAY_QUOTES_MODE: ${OWNER_INTRADAY_QUOTES_MODE:-off}' <<<"$web_block" ||
    fixture_die 'Web intraday mode default is not off'
  [ "$(grep -Ec '^[[:space:]]+OWNER_INTRADAY_QUOTES_MODE:' <<<"$web_block")" -eq 1 ] ||
    fixture_die 'Web intraday mode is not a single runtime environment value'
  build_block=$(sed '/^    environment:/q' <<<"$web_block")
  if grep -Fq 'OWNER_INTRADAY_QUOTES_MODE:' <<<"$build_block"; then
    fixture_die 'Web intraday mode escaped into build configuration'
  fi
  if grep -Eiq '^[[:space:]]+[A-Za-z0-9_-]+:.*(KIS_|kis-read-coordination|session-windows|OWNER_INTRADAY_SESSION|NEXT_PUBLIC_|_FILE:|SECRET|PASSWORD|TOKEN)' <<<"$web_block"; then
    fixture_die 'Web fixture gained credentials or intraday coordination/session state'
  fi
}

run_intraday_case() {
  local name=$1 quotes_mode=$2 coordination_mode=$3 output expected_overlay expected_stream_overlay
  local stream_ack=()
  cp "$disabled_env_backup" "$installed_env"
  printf '%s\n' \
    "OWNER_INTRADAY_QUOTES_MODE=$quotes_mode" \
    "KIS_READ_COORDINATION_MODE=$coordination_mode" >>"$installed_env"
  if [ "$quotes_mode" = owner_only ]; then
    printf '%s\n' "${stream_fixture_metadata[@]}" >>"$installed_env"
    stream_ack=(OWNER_MARKET_STREAM_ROLLOUT_CONFIRM=I_UNDERSTAND_OWNER_MARKET_STREAM_READ_ONLY_WS_CALLS)
  fi
  : >"$compose_log"
  output=$tmp/compose-intraday-$name.out
  if ! env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
    REAL_INSTALL_BIN="$real_install" \
    COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
    PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
    "${stream_ack[@]}" \
    bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
    >"$output" 2>&1; then
    sed -n '1,120p' "$output" >&2
    fixture_die "intraday case failed: $name"
  fi
  grep -Fq 'COMPOSE_RELEASE: PASS' "$output" ||
    fixture_die "intraday case did not pass: $name"
  expected_overlay=
  expected_stream_overlay=
  [ "$coordination_mode" = shared_required ] && expected_overlay=$installed_overlay
  [ "$quotes_mode" = owner_only ] && expected_stream_overlay=$installed_stream_overlay
  assert_compose_file_order "$expected_overlay" "$expected_stream_overlay"
}

env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
  PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-pass.out"
grep -Fq 'COMPOSE_RELEASE: PASS' "$tmp/compose-pass.out"
cp "$installed_env" "$disabled_env_backup"
assert_compose_file_order ''
assert_web_runtime_contract
[ "$(grep -c '^    image: sha256:' "$override_capture")" -eq 13 ]
[ "$(grep -c '^    build: !reset null$' "$override_capture")" -eq 13 ]
grep -Fqx '  owner-beta-simulation-runner:' "$override_capture"
if grep -Eq '(^| )build( |$)' "$compose_log"; then
  echo 'production-ops-self-test: immutable release tried to rebuild an image' >&2
  exit 1
fi
for service in db-role-bootstrap db-migrate api-server web research-worker \
  recommendation-runner candidate-runner owner-beta-runner owner-equity-v2-runner nt-backtest-worker-1 \
  nt-backtest-worker-2 paper-scheduler owner-beta-simulation-runner; do
  grep -Fq -- "image inspect --format {{.Id}}|{{index .Config.Labels \"org.opencontainers.image.revision\"}} sha256:" \
    "$compose_log"
done

# The explicit helper stub simulates the validated daily receipt result. This
# case proves that result reaches only the intended Compose overlay, project,
# and worker selection; no real installer, Docker daemon, or systemd command
# is involved.
status_policy_helper=$release_fixture/install/current/scripts/ops/lib/service-status-policy.py
cat >"$status_policy_helper" <<'PY'
import sys
if sys.argv[1] != "startup":
    raise SystemExit(2)
print("daily|status-fixture")
PY
cp "$disabled_env_backup" "$installed_env"
: >"$compose_log"
env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" COMPOSE_FAKE_LOG="$compose_log" \
  COMPOSE_OVERRIDE_CAPTURE="$override_capture" PRODUCTION_FAKE_COMMIT="$commit_one" \
  LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-daily-status.out" || {
    sed -n '1,40p' "$tmp/compose-daily-status.out" >&2
    fixture_die 'daily service-status release fixture failed'
  }
grep -Fq 'COMPOSE_RELEASE: PASS' "$tmp/compose-daily-status.out" ||
  fixture_die 'daily service-status release fixture did not finish'
status_start=$(grep '^compose .* up .*--no-build .*--no-deps -d ' "$compose_log" || true)
[ -n "$status_start" ] || fixture_die 'daily status release did not issue the worker startup command'
[[ "$status_start" == *"-f $release_fixture/install/releases/$commit_one/deploy/compose/compose.service-status.yml"* ]] ||
  fixture_die 'daily status receipt did not select the optional read-only overlay'
[[ "$status_start" == *'-p status-fixture'* ]] ||
  fixture_die 'daily status receipt did not bind the fixed Compose project'
[[ "$status_start" != *'research-worker'* ]] ||
  fixture_die 'daily status receipt did not exclude research-worker from future release startup'

# Supported market-stream receipt/mount refresh and the rejected legacy REST-only
# intraday flag are covered by kis-read-compose-self-test.sh with the real parser.

# Full daemon-mode release startup reaches its separate daily-timer safety
# gate; the fixture returns the typed conflict before Compose starts anything.
cat >"$status_policy_helper" <<'PY'
import sys
if sys.argv[1] == "startup":
    print("daemon|status-fixture")
elif sys.argv[1] == "daemon-gate":
    raise SystemExit(1)
else:
    raise SystemExit(2)
PY
cp "$disabled_env_backup" "$installed_env"
: >"$compose_log"
if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" COMPOSE_FAKE_LOG="$compose_log" \
  COMPOSE_OVERRIDE_CAPTURE="$override_capture" PRODUCTION_FAKE_COMMIT="$commit_one" \
  LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-daemon-gate-conflict.out" 2>&1; then
  fixture_die 'daemon release startup ignored the conflicting daily-timer gate'
fi
grep -Fq 'service-status daemon conflicts with the active daily timer' \
  "$tmp/compose-daemon-gate-conflict.out" || fixture_die 'daemon release did not report the daily-timer conflict'
if grep -Eq '^compose .* up ' "$compose_log"; then
  fixture_die 'daemon release started Compose workloads before the daily-timer gate'
fi

cat >"$status_policy_helper" <<'PY'
import sys
if sys.argv[1] != "startup":
    raise SystemExit(2)
print("absent")
PY
cp "$disabled_env_backup" "$installed_env"
: >"$compose_log"
env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" COMPOSE_FAKE_LOG="$compose_log" \
  COMPOSE_OVERRIDE_CAPTURE="$override_capture" PRODUCTION_FAKE_COMMIT="$commit_one" \
  LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-legacy-after-status.out"
grep -Fq 'COMPOSE_RELEASE: PASS' "$tmp/compose-legacy-after-status.out"
for service in api-server web research-worker recommendation-runner candidate-runner \
  nt-backtest-worker-1 nt-backtest-worker-2 paper-scheduler; do
  grep -Fq "inspect --format {{.Image}}|{{index .Config.Labels \"org.opencontainers.image.revision\"}} ctr-$service" \
    "$compose_log"
done
if grep -Fq 'owner-beta-runner' "$compose_log"; then
  echo 'production-ops-self-test: disabled release activated owner-beta-runner' >&2
  exit 1
fi
if grep -Fq 'owner-equity-v2-runner' "$compose_log"; then
  echo 'production-ops-self-test: disabled release activated owner-equity-v2-runner' >&2
  exit 1
fi
if grep -Eiq '(^| )(down|stop)( |$)' "$compose_log"; then
  echo 'production-ops-self-test: successful immutable release stopped a service' >&2
  exit 1
fi

# The wrapper dispatches explicit maintenance and never follows a simulation
# drain with the normal release startup. Transport is fixture-only here; the
# Python tests exercise the real generation/fence and inventory functions.
: >"$compose_log"
env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" COMPOSE_FAKE_LOG="$compose_log" \
  COMPOSE_OVERRIDE_CAPTURE="$override_capture" PRODUCTION_FAKE_COMMIT="$commit_one" \
  LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --simulation-drain --apply \
  >"$tmp/simulation-drain.out"
grep -Fxq 'SIMULATION_OPERATION: DRAINED_OFF' "$tmp/simulation-drain.out"
if grep -Eq '^compose .* up ' "$compose_log"; then
  fixture_die 'simulation drain unexpectedly resumed services'
fi
: >"$compose_log"
if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" COMPOSE_FAKE_LOG="$compose_log" FAKE_SIM_REQUIRED=1 \
  COMPOSE_OVERRIDE_CAPTURE="$override_capture" PRODUCTION_FAKE_COMMIT="$commit_one" \
  LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/simulation-guard.out" 2>&1; then
  fixture_die 'release applied without simulation maintenance'
fi
grep -Fq 'simulation maintenance must remain OFF' "$tmp/simulation-guard.out"
if grep -Eq '^compose .* up ' "$compose_log"; then
  fixture_die 'simulation guard allowed release startup'
fi
: >"$compose_log"
if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" COMPOSE_FAKE_LOG="$compose_log" FAKE_SIM_NOT_READY=1 \
  COMPOSE_OVERRIDE_CAPTURE="$override_capture" PRODUCTION_FAKE_COMMIT="$commit_one" \
  LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --simulation-release-start --apply \
  >"$tmp/simulation-start-rejected.out" 2>&1; then
  fixture_die 'explicit release startup bypassed simulation readiness'
fi
if grep -Eq '^compose .* up ' "$compose_log"; then
  fixture_die 'failed simulation readiness started services'
fi
: >"$compose_log"
env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" COMPOSE_FAKE_LOG="$compose_log" FAKE_SIM_REQUIRED=1 \
  COMPOSE_OVERRIDE_CAPTURE="$override_capture" PRODUCTION_FAKE_COMMIT="$commit_one" \
  LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --simulation-release-start --apply \
  >"$tmp/simulation-start-explicit.out"
grep -Eq '^compose .* up .*api-server' "$compose_log" || fixture_die 'explicit release startup omitted API'
if grep -Eq '^compose .* up .*owner-beta-simulation-runner' "$compose_log"; then
  fixture_die 'explicit release startup also started simulation worker'
fi

# Same-release nightly API resume must not run the broad release startup.
: >"$compose_log"
env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" COMPOSE_FAKE_LOG="$compose_log" FAKE_SIM_REQUIRED=1 \
  COMPOSE_OVERRIDE_CAPTURE="$override_capture" PRODUCTION_FAKE_COMMIT="$commit_one" \
  LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" \
    --scope release --simulation-release-start --simulation-resume-api-only --apply \
  >"$tmp/simulation-api-resume.out"
grep -Fxq 'COMPOSE_SIMULATION_API_RESUME: PASS' "$tmp/simulation-api-resume.out"
[ "$(grep -Ec '^compose .* up ' "$compose_log")" = 1 ] ||
  fixture_die 'API-only simulation resume selected more than one startup command'
grep -Eq '^compose .* up --no-build --wait --no-deps api-server$' "$compose_log" ||
  fixture_die 'API-only simulation resume omitted the isolated API startup'
if grep -Eq '^compose .* run .* (db-role-bootstrap|db-migrate|research-raw-init|research-schema-check)( |$)' "$compose_log"; then
  fixture_die 'API-only simulation resume ran a release initialization service'
fi

# The installed API-only wrapper must forward both protected configured-OFF
# values to the inherited-lock check and must never start on a refusal.
paper_origin=$(printf 'sha256:%064d' 1)
run_configured_paper_resume() {
  env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
    REAL_INSTALL_BIN="$real_install" COMPOSE_FAKE_LOG="$compose_log" FAKE_SIM_REQUIRED=1 \
    FAKE_NIGHTLY_PAPER_ORIGIN="$paper_origin" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
    PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
    bash "$release_fixture/install/current/scripts/ops/compose-release.sh" \
      --scope release --simulation-release-start --simulation-resume-api-only --apply "$@"
}
: >"$compose_log"
run_configured_paper_resume --expected-nightly-daily-control DISABLED:4 \
  --expected-nightly-paper-origin "$paper_origin" >"$tmp/configured-paper-api-resume.out"
grep -Fxq 'COMPOSE_SIMULATION_API_RESUME: PASS' "$tmp/configured-paper-api-resume.out"
[ "$(grep -Ec '^compose .* up ' "$compose_log")" = 1 ] ||
  fixture_die 'configured-OFF resume selected more than the API startup'
grep -Eq '^compose .* up --no-build --wait --no-deps api-server$' "$compose_log"

: >"$compose_log"
if run_configured_paper_resume --expected-nightly-daily-control DISABLED:4 \
    --expected-nightly-paper-origin "$(printf 'sha256:%064d' 2)" >"$tmp/configured-paper-api-refused.out" 2>&1; then
  fixture_die 'configured-OFF resume accepted a different Paper origin'
fi
grep -Fq 'daily release is not quiescent' "$tmp/configured-paper-api-refused.out"
if grep -Eq '^compose .* up ' "$compose_log"; then
  fixture_die 'failed configured-OFF guard started a service'
fi

# Post-switch order on a root with a pending simulation release handoff and an
# observer still bound to the old commit (runbook "First Paper-capable release on
# a pre-Paper root"). The two stubs model only the observer receipt and the
# handoff phases of owner-beta-simulation-operations.py transition; this proves
# the wrapper's gate order and flag dispatch, not the real controller, observer
# or Compose. Every refusal must leave the handoff and Compose untouched.
order_state=$tmp/post-switch-order
mkdir -m 0700 "$order_state"
printf '%s\n' switched >"$order_state/handoff"
simulation_helper=$release_fixture/install/current/scripts/ops/lib/owner-beta-simulation-operations.py
cp "$simulation_helper" "$tmp/simulation-operations-helper.orig"
cat >"$status_policy_helper" <<'PY'
import os, sys
if sys.argv[1] != "startup":
    raise SystemExit(2)
if not os.path.exists(os.environ["FAKE_ORDER_STATE"] + "/observer-rebound"):
    raise SystemExit(1)
print("absent")
PY
cat >"$simulation_helper" <<'PY'
import os, sys
if sys.argv[1] != "transition":
    raise SystemExit(2)
args = dict(zip(sys.argv[2::2], sys.argv[3::2]))
if os.fstat(int(args["--lock-fd"])).st_size != 0:
    raise SystemExit(2)
state = os.environ["FAKE_ORDER_STATE"] + "/handoff"
with open(state) as stream:
    phase = stream.read().strip()
action = args["--action"]
if phase == "absent" and action == "inspect":
    print("SIMULATION_OPERATION: LEGACY_OFF")
    raise SystemExit(0)
# With a handoff pending, only these phase moves exist; anything else is PENDING.
moves = {("ready", "switched"): (None, "RELEASE_START_READY"),
         ("begin-release", "switched"): ("api-starting", "RELEASE_START_BEGUN " + "a" * 32),
         ("finish-release", "api-starting"): ("api-started", "RELEASE_START_FINISHED"),
         ("start", "api-started"): ("absent", "STARTED")}
if (action, phase) not in moves:
    raise SystemExit(1)
following, outcome = moves[(action, phase)]
if following is not None:
    with open(state, "w") as stream:
        stream.write(following + "\n")
if action == "ready" and "--report-handoff-bindings" in sys.argv:
    source = os.environ.get("FAKE_HANDOFF_SOURCE_COMMIT", args["--commit"])
    outcome += " source=" + source + " target=" + args["--commit"]
print("SIMULATION_OPERATION: " + outcome)
PY
order_release() {
  local name=$1
  shift
  : >"$compose_log"
  env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
    REAL_INSTALL_BIN="$real_install" COMPOSE_FAKE_LOG="$compose_log" FAKE_ORDER_STATE="$order_state" \
    COMPOSE_OVERRIDE_CAPTURE="$override_capture" PRODUCTION_FAKE_COMMIT="$commit_one" \
    FAKE_HANDOFF_SOURCE_COMMIT="${FAKE_HANDOFF_SOURCE_COMMIT:-$commit_one}" \
    FAKE_RETAINED_PINNED="${FAKE_RETAINED_PINNED:-0}" \
    FAKE_RETAINED_ENDPOINT="${FAKE_RETAINED_ENDPOINT:-0}" \
    FAKE_RETAINED_TIMER_ENABLED="${FAKE_RETAINED_TIMER_ENABLED:-0}" \
    FAKE_RETAINED_HELPER_LOG="$tmp/retained-resume-helper.log" \
    LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
    bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply "$@" \
    >"$tmp/order-$name.out" 2>&1
}
order_refused() {
  local name=$1 message=$2 phase=$3
  shift 3
  ! order_release "$name" "$@" || fixture_die "post-switch order accepted $name"
  grep -Fq "$message" "$tmp/order-$name.out" || fixture_die "post-switch order: $name was not refused by its gate"
  assert_no_compose_startup
  [ "$(cat "$order_state/handoff")" = "$phase" ] || fixture_die "post-switch order: $name changed the handoff"
}
order_observer='service-status policy receipt does not match the installed release'
order_refused release-before-rebind "$order_observer" switched --simulation-release-start
order_refused simulation-before-rebind "$order_observer" switched --simulation-start
order_refused plain-before-rebind "$order_observer" switched
: >"$order_state/observer-rebound"
order_refused plain-pending 'simulation maintenance check failed' switched
order_refused simulation-before-release 'simulation maintenance check failed' switched --simulation-start
retained_helper_log=$tmp/retained-resume-helper.log
: >"$retained_helper_log"
FAKE_HANDOFF_SOURCE_COMMIT="$commit_one" FAKE_RETAINED_PINNED=1 FAKE_RETAINED_ENDPOINT=1 \
  FAKE_RETAINED_TIMER_ENABLED=0 order_release same-release-preserve --simulation-release-start ||
  fixture_die 'same-release retained resume failed'
grep -Fq -- 'compose.retained-eod-publication.yml' "$compose_log" ||
  fixture_die 'same-release retained resume dropped the publisher overlay'
grep -Fq "$commit_one|$commit_one|PRESERVE" "$retained_helper_log" ||
  fixture_die 'same-release resume did not preserve the applied endpoint'

printf '%s\n' switched >"$order_state/handoff"
FAKE_HANDOFF_SOURCE_COMMIT="$commit_two" FAKE_RETAINED_PINNED=1 FAKE_RETAINED_ENDPOINT=1 \
  FAKE_RETAINED_TIMER_ENABLED=0 order_release cross-release-off --simulation-release-start ||
  fixture_die 'cross-release OFF handoff failed'
! grep -Fq -- 'compose.retained-eod-publication.yml' "$compose_log" ||
  fixture_die 'cross-release OFF handoff retained the publisher overlay'
grep -Fq "$commit_two|$commit_one|BASE" "$retained_helper_log" ||
  fixture_die 'cross-release OFF did not use the protected handoff identity'

printf '%s\n' switched >"$order_state/handoff"
helper_lines_before=$(wc -l <"$retained_helper_log")
FAKE_HANDOFF_SOURCE_COMMIT="$commit_two" FAKE_RETAINED_PINNED=1 FAKE_RETAINED_ENDPOINT=1 \
  FAKE_RETAINED_TIMER_ENABLED=0 order_release opted-in-target --simulation-release-start \
  --retained-eod-publication || fixture_die 'explicit retained target transition failed'
[ "$(wc -l <"$retained_helper_log")" = "$helper_lines_before" ] ||
  fixture_die 'explicit opted-in target was routed through automatic OFF/preserve logic'
grep -Fq -- 'compose.retained-eod-publication.yml' "$compose_log" ||
  fixture_die 'explicit opted-in target omitted the publisher overlay'
grep -Fq 'COMPOSE_RELEASE: PASS' "$tmp/order-same-release-preserve.out" || fixture_die 'post-switch same-release start did not finish'
grep -Fq 'COMPOSE_RELEASE: PASS' "$tmp/order-opted-in-target.out" || fixture_die 'explicit retained target did not finish'
grep -Eq '^compose .* up .*api-server' "$compose_log" || fixture_die 'post-switch release start omitted API'
! grep -Eq '^compose .* up .*owner-beta-simulation-runner' "$compose_log" ||
  fixture_die 'post-switch release start also started the simulation worker'
[ "$(cat "$order_state/handoff")" = api-started ] || fixture_die 'post-switch release start left the wrong phase'
order_refused release-start-repeated 'simulation maintenance check failed' api-started --simulation-release-start
order_release simulation-start --simulation-start || fixture_die 'post-switch simulation start failed'
[ "$(tail -n 1 "$tmp/order-simulation-start.out")" = 'SIMULATION_OPERATION: STARTED' ] ||
  fixture_die 'post-switch simulation start returned the wrong result'
order_release plain-after-order || fixture_die 'plain release apply still refused after the post-switch order'
grep -Fq 'COMPOSE_RELEASE: PASS' "$tmp/order-plain-after-order.out" ||
  fixture_die 'plain release apply after the post-switch order did not finish'
cp "$tmp/simulation-operations-helper.orig" "$simulation_helper"
cat >"$status_policy_helper" <<'PY'
import sys
if sys.argv[1] != "startup":
    raise SystemExit(2)
print("absent")
PY

# Existing release --apply fences remain active around the new overlay choice:
# an external protected env/base, a source checkout, and a missing installed
# manifest must all fail before Compose config or startup.
external_env=$release_fixture/external.env
cp "$disabled_env_backup" "$external_env"
chmod 0600 "$external_env"
: >"$compose_log"
if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  LAGRANGE_ENV_FILE="$external_env" \
  COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
  PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-external-env.out" 2>&1; then
  echo 'production-ops-self-test: external env apply unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'release --apply must use the installed protected Compose env file' \
  "$tmp/compose-external-env.out"
assert_no_compose_startup

external_compose=$release_fixture/external-compose.yml
cp "$installed_base" "$external_compose"
: >"$compose_log"
if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  LAGRANGE_COMPOSE_FILE="$external_compose" \
  COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
  PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-external-base.out" 2>&1; then
  echo 'production-ops-self-test: external Compose base apply unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'release --apply must use the installed release Compose file' \
  "$tmp/compose-external-base.out"
assert_no_compose_startup

source_apply_fixture=$release_fixture/source-apply
mkdir -p "$source_apply_fixture/scripts/ops/lib" "$source_apply_fixture/deploy/compose"
cp "$ops/compose-release.sh" "$source_apply_fixture/scripts/ops/"
cp "$ops/lib/release-image-manifest.sh" "$source_apply_fixture/scripts/ops/lib/"
cp "$ops/lib/release-compose-policy.sh" "$source_apply_fixture/scripts/ops/lib/"
cp "$ops/lib/dotenv.sh" "$source_apply_fixture/scripts/ops/lib/"
cp "$ops/lib/kis-read-compose.sh" "$source_apply_fixture/scripts/ops/lib/"
printf '%s\n' '#!/usr/bin/env bash' 'exit 0' \
  >"$source_apply_fixture/scripts/ops/validate-production-config.sh"
printf '%s\n' '#!/usr/bin/env bash' 'exit 0' \
  >"$source_apply_fixture/scripts/ops/provision-linux.sh"
cp "$installed_base" "$source_apply_fixture/deploy/compose/compose.yml"
cp "$disabled_env_backup" "$source_apply_fixture/deploy/compose/.env"
chmod 0755 "$source_apply_fixture/scripts/ops/"*.sh
chmod 0600 "$source_apply_fixture/deploy/compose/.env"
: >"$compose_log"
if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
  PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$source_apply_fixture/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-source-checkout.out" 2>&1; then
  echo 'production-ops-self-test: source checkout apply unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'release --apply must execute the installed current release script' \
  "$tmp/compose-source-checkout.out"
assert_no_compose_startup

installed_manifest=$release_fixture/install/releases/$commit_one/.lagrange-release-manifest
manifest_saved=$release_fixture/installed-manifest.saved
mv "$installed_manifest" "$manifest_saved"
: >"$compose_log"
if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
  PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-missing-manifest.out" 2>&1; then
  echo 'production-ops-self-test: missing installed manifest apply unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'installed-release-manifest must be a regular non-symlink file' \
  "$tmp/compose-missing-manifest.out"
assert_no_compose_startup
mv "$manifest_saved" "$installed_manifest"

# D2 overlay selection uses only the parsed protected env values. The first
# release above proves missing keys retain legacy/off defaults; these explicit
# cases prove that shared coordination selects its fixed overlay; active quotes
# additionally select the fixed WS overlay with reviewed fixture metadata.
run_intraday_case explicit-legacy-off off legacy
run_intraday_case shared-off off shared_required
run_intraday_case shared-owner-only owner_only shared_required

cp "$disabled_env_backup" "$installed_env"
printf '%s\n' \
  'OWNER_INTRADAY_QUOTES_MODE=owner_only' \
  'KIS_READ_COORDINATION_MODE=legacy' "${stream_fixture_metadata[@]}" >>"$installed_env"
: >"$compose_log"
if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
  PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-intraday-contradiction.out" 2>&1; then
  echo 'production-ops-self-test: intraday/coordination contradiction unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'owner_intraday_quotes_requires_shared' "$tmp/compose-intraday-contradiction.out"
assert_no_compose_startup

overlay_saved=$release_fixture/compose.intraday.saved
cp "$disabled_env_backup" "$installed_env"
printf '%s\n' \
  'OWNER_INTRADAY_QUOTES_MODE=off' \
  'KIS_READ_COORDINATION_MODE=shared_required' >>"$installed_env"
mv "$installed_overlay" "$overlay_saved"
: >"$compose_log"
if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
  PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-intraday-missing.out" 2>&1; then
  echo 'production-ops-self-test: missing intraday overlay unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'intraday overlay missing or symlinked' "$tmp/compose-intraday-missing.out"
assert_no_compose_startup
mv "$overlay_saved" "$installed_overlay"

mv "$installed_overlay" "$overlay_saved"
ln -s "$overlay_saved" "$installed_overlay"
: >"$compose_log"
if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
  PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-intraday-symlink.out" 2>&1; then
  echo 'production-ops-self-test: symlinked intraday overlay unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'intraday overlay missing or symlinked' "$tmp/compose-intraday-symlink.out"
assert_no_compose_startup
rm -f -- "$installed_overlay"
mv "$overlay_saved" "$installed_overlay"
cp "$disabled_env_backup" "$installed_env"

# Switch only the protected fixture policy to owner-only. The release and its
# twelve-image manifest remains unchanged; the host approval gate must run before
# the first Compose up, owner-beta-runner must enter the started subset only
# after that gate, and Paper must remain absent.
installed_env=$release_fixture/install/releases/$commit_one/deploy/compose/.env
cp "$installed_env" "$release_fixture/disabled.env.backup"
printf '%s\n' \
  'OWNER_BETA_ACCESS_MODE=owner_only' \
  'OWNER_BETA_PRICE_INPUT_MODE=sealed_v1' \
  'OWNER_BETA_EQUITY_SIGNALS_MODE=sealed_v1' \
  'OWNER_BETA_PAPER_MODE=disabled' \
  >>"$installed_env"
: >"$compose_log"
env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
  OWNER_BETA_FAKE_ARGS="$owner_beta_args" \
  PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-owner-beta-pass.out"
grep -Fxq 'OWNER_BETA_RELEASE_GATE: PASS access=owner_only paper=disabled' \
  "$tmp/compose-owner-beta-pass.out"
grep -Fxq -- '--approval-check' "$owner_beta_args"
approval_line=$(grep -n '^approval-check$' "$compose_log" | cut -d: -f1)
first_up_line=$(grep -n 'compose .* up ' "$compose_log" | head -n1 | cut -d: -f1)
[ -n "$approval_line" ] && [ -n "$first_up_line" ] && [ "$approval_line" -lt "$first_up_line" ]
if grep -Fq 'paper-scheduler' "$compose_log"; then
  echo 'production-ops-self-test: owner-only release reached Paper scheduler' >&2
  exit 1
fi
grep -Fq 'up --no-build --no-deps -d research-worker recommendation-runner candidate-runner owner-beta-runner nt-backtest-worker-1 nt-backtest-worker-2' \
  "$compose_log" || {
  echo 'production-ops-self-test: owner-only release did not explicitly start owner-beta-runner' >&2
  exit 1
}
grep -Fq 'inspect --format {{.Image}}|{{index .Config.Labels "org.opencontainers.image.revision"}} ctr-owner-beta-runner' \
  "$compose_log" || {
  echo 'production-ops-self-test: owner-only release did not verify owner-beta-runner image' >&2
  exit 1
}
if grep -Fq 'sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc' \
   "$owner_beta_args" "$compose_log" "$tmp/compose-owner-beta-pass.out"; then
  echo 'production-ops-self-test: owner-beta candidate escaped the host approval seam' >&2
  exit 1
fi

for failure_mode in fail bad-output; do
  : >"$compose_log"
  extra_env=(OWNER_BETA_FAKE_APPROVAL_FAIL=0 OWNER_BETA_FAKE_APPROVAL_BAD_OUTPUT=0)
  case "$failure_mode" in
    fail) extra_env=(OWNER_BETA_FAKE_APPROVAL_FAIL=1 OWNER_BETA_FAKE_APPROVAL_BAD_OUTPUT=0) ;;
    bad-output) extra_env=(OWNER_BETA_FAKE_APPROVAL_FAIL=0 OWNER_BETA_FAKE_APPROVAL_BAD_OUTPUT=1) ;;
  esac
  if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
     REAL_INSTALL_BIN="$real_install" \
     COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
     OWNER_BETA_FAKE_ARGS="$owner_beta_args" "${extra_env[@]}" \
     PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
     bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
     >"$tmp/compose-owner-beta-$failure_mode.out" 2>&1; then
    echo "production-ops-self-test: owner-beta $failure_mode unexpectedly passed" >&2
    exit 1
  fi
  grep -Fq 'owner_beta_artifact_not_approved' "$tmp/compose-owner-beta-$failure_mode.out"
  if grep -Eq 'compose .* up ' "$compose_log"; then
    echo "production-ops-self-test: owner-beta $failure_mode reached Compose up" >&2
    exit 1
  fi
done
cp "$release_fixture/disabled.env.backup" "$installed_env"

# V2 has an independent owner-only release gate. Its profile must remain
# inactive by default, and a process-local confirmation is required before a
# release can explicitly target the queue worker.
printf '%s\n' 'OWNER_EQUITY_V2_RUNTIME_MODE=owner_only' >>"$installed_env"
: >"$compose_log"
if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
  PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-v2-missing-confirmation.out" 2>&1; then
  echo 'production-ops-self-test: V2 release without confirmation unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'owner_equity_v2_rollout_confirmation_required' "$tmp/compose-v2-missing-confirmation.out"
if grep -Eq 'compose .* up ' "$compose_log"; then
  echo 'production-ops-self-test: V2 release without confirmation reached Compose up' >&2
  exit 1
fi

: >"$compose_log"
env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
  OWNER_EQUITY_V2_ROLLOUT_CONFIRM=I_UNDERSTAND_OWNER_EQUITY_V2_READ_ONLY_KIS_CALLS \
  PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-v2-pass.out"
grep -Fxq 'OWNER_EQUITY_V2_RELEASE_GATE: PASS mode=owner_only confirmation=process_local' \
  "$tmp/compose-v2-pass.out"
grep -Fq 'up --no-build --no-deps -d research-worker recommendation-runner candidate-runner nt-backtest-worker-1 nt-backtest-worker-2 paper-scheduler owner-equity-v2-runner' \
  "$compose_log" || {
  echo 'production-ops-self-test: V2 owner-only release did not explicitly start the V2 worker' >&2
  exit 1
}
grep -Fq 'inspect --format {{.Image}}|{{index .Config.Labels "org.opencontainers.image.revision"}} ctr-owner-equity-v2-runner' \
  "$compose_log" || {
  echo 'production-ops-self-test: V2 owner-only release did not verify the V2 worker image' >&2
  exit 1
}
cp "$release_fixture/disabled.env.backup" "$installed_env"

: >"$compose_log"
if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
  PRODUCTION_FAKE_COMMIT="$commit_one" PRODUCTION_FAKE_CONTAINER_MISMATCH_SERVICE=web \
  LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-container-mismatch.out" 2>&1; then
  echo 'production-ops-self-test: running-container image mismatch unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'persistent service image_id mismatch: web' "$tmp/compose-container-mismatch.out"
if grep -Eiq '(^| )(down|stop)( |$)' "$compose_log"; then
  echo 'production-ops-self-test: mismatch path automatically stopped or rolled back services' >&2
  exit 1
fi

: >"$compose_log"
if env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
  REAL_INSTALL_BIN="$real_install" \
  COMPOSE_FAKE_LOG="$compose_log" COMPOSE_OVERRIDE_CAPTURE="$override_capture" \
  PRODUCTION_FAKE_COMMIT="$commit_one" \
  PRODUCTION_FAKE_IMAGE_ID=sha256:9999999999999999999999999999999999999999999999999999999999999999 \
  LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
  bash "$release_fixture/install/current/scripts/ops/compose-release.sh" --scope release --apply \
  >"$tmp/compose-image-mismatch.out" 2>&1; then
  echo 'production-ops-self-test: pre-start image mismatch unexpectedly passed' >&2
  exit 1
fi
grep -Fq 'manifest image_id mismatch: db-role-bootstrap' "$tmp/compose-image-mismatch.out"
if grep -Eq 'compose .* up ' "$compose_log"; then
  echo 'production-ops-self-test: pre-start image mismatch reached startup' >&2
  exit 1
fi

# Infrastructure and backfill builds must never submit a multi-service Compose
# build graph. The fake Docker client also proves a caller-supplied parallel
# limit is overridden to one before any build request reaches Compose.
for scope in infrastructure backfill; do
  : >"$compose_log"
  if ! env PATH="$trust_bin:$compose_bin:$PATH" FAKE_TRUST_ROOT="$tmp" REAL_STAT_BIN="$real_stat" \
    REAL_INSTALL_BIN="$real_install" COMPOSE_FAKE_LOG="$compose_log" \
    COMPOSE_OVERRIDE_CAPTURE="$override_capture" COMPOSE_PARALLEL_LIMIT=99 \
    PRODUCTION_FAKE_COMMIT="$commit_one" LAGRANGE_RELEASE_ROOT="$release_fixture/install" \
    bash "$release_fixture/install/current/scripts/ops/compose-release.sh" \
    --scope "$scope" --apply >"$tmp/compose-$scope-build.out" 2>&1; then
    echo "production-ops-self-test: $scope single-service build workflow failed" >&2
    cat "$tmp/compose-$scope-build.out" >&2
    exit 1
  fi
  case "$scope" in
    infrastructure)
      expected_builds=(db-role-bootstrap db-migrate)
      expected_build_count=2
      ;;
    backfill)
      expected_builds=(db-role-bootstrap db-migrate research-worker)
      expected_build_count=3
      ;;
  esac
  for service in "${expected_builds[@]}"; do
    grep -Fq "build --pull=false $service" "$compose_log"
  done
  [ "$(grep -c ' build --pull=false ' "$compose_log")" -eq "$expected_build_count" ]
  if grep -Eq 'build --pull=false db-role-bootstrap db-migrate([[:space:]]|$)' \
     "$compose_log" ||
     grep -Eq 'build --pull=false db-role-bootstrap db-migrate research-worker([[:space:]]|$)' \
     "$compose_log"; then
    echo "production-ops-self-test: $scope submitted a multi-service build" >&2
    exit 1
  fi
  if grep -E '^compose_parallel=' "$compose_log" | grep -Fv 'compose_parallel=1' >/dev/null; then
    echo "production-ops-self-test: $scope did not force Compose parallelism to one" >&2
    exit 1
  fi
done

legacy_fixture_stage=BACKUP
# Preserve the encrypted backup fixture: fake Docker proves the backup scripts
# use isolated commands without a daemon or protected content in output.
# The backup controller validates every release-root ancestor. Its fixture
# therefore needs a real root-owned, non-writable ancestor, unlike the fake
# Compose fixture under /tmp.
backup_fixture=$(mktemp -d /var/lib/lagrange-production-backup.XXXXXX)
ownership_bin=$tmp/ownership-bin
mkdir -p "$ownership_bin"
cp "$trust_bin/install" "$ownership_bin/install"
cp "$trust_bin/chown" "$ownership_bin/chown"
cat >"$ownership_bin/tar" <<'SH'
#!/usr/bin/env bash
set -euo pipefail
for argument in "$@"; do
  case "$argument" in
    -x|-*x*|--extract)
      exec "${REAL_TAR_BIN:?}" --no-same-owner "$@"
      ;;
  esac
done
exec "${REAL_TAR_BIN:?}" "$@"
SH
chmod 0755 "$ownership_bin/tar"
mkdir -p "$backup_fixture"/{bin,data/raw,data/curated,backups,state,locks,compose}
# The fixture must not discover a daily reader floor in the host's default
# /opt/lagrange installation. Every legacy backup invocation stays in this root.
mkdir -p "$backup_fixture/release-root"
export LAGRANGE_RELEASE_ROOT=$backup_fixture/release-root
chmod 0700 "$backup_fixture" "$backup_fixture/backups" "$backup_fixture/state" \
  "$backup_fixture/locks" "$backup_fixture/compose" "$backup_fixture/release-root"
# The legacy encryption fixture has no database. Give the runner an isolated,
# protected synthetic empty-history response; the real inventory and its
# refusal cases are exercised by the simulation operations suites.
backup_commit=2222222222222222222222222222222222222222
mkdir -p "$backup_fixture/release-root/releases/$backup_commit" "$backup_fixture/installed-ops/lib"
: >"$backup_fixture/release-root/.lagrange-release.lock"
chmod 0600 "$backup_fixture/release-root/.lagrange-release.lock"
backup_runner=$backup_fixture/installed-ops/run-production-backup.sh
cp "$ops/run-production-backup.sh" "$backup_runner"
chmod 0755 "$backup_runner"
# This encryption fixture has no database. Like the simulation dependency
# below, its Paper inspector is a test double; the Paper suites exercise the
# actual inspector. Check the shell adapter's binding and held lock here, and
# verify below that a failed inventory prevents any backup work.
cat >"$backup_fixture/installed-ops/lib/owner-beta-paper-backup.py" <<'PY'
import fcntl
import os
import stat


def inspect_locked_install(root, release, commit, lock_fd):
    if (release != root + "/releases/" + commit or
            not os.path.islink(root + "/current") or
            os.readlink(root + "/current") != "releases/" + commit):
        raise RuntimeError("fixture binding")
    lock = root + "/.lagrange-release.lock"
    expected = os.stat(lock, follow_symlinks=False)
    held = os.fstat(lock_fd)
    if (not stat.S_ISREG(held.st_mode) or held.st_nlink != 1 or
            stat.S_IMODE(held.st_mode) != 0o600 or
            (held.st_dev, held.st_ino) != (expected.st_dev, expected.st_ino)):
        raise RuntimeError("fixture lock identity")
    probe = os.open(lock, os.O_RDWR | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            raise RuntimeError("fixture lock not held")
    finally:
        os.close(probe)
    if os.environ.get("FAKE_PAPER_HISTORY_FAIL") == "1":
        raise RuntimeError("fixture unknown history")
    return "LEGACY_EMPTY"
PY
chmod 0644 "$backup_fixture/installed-ops/lib/owner-beta-paper-backup.py"
cat >"$backup_fixture/installed-ops/lib/owner-beta-simulation-operations.py" <<'PY'
import os
import sys

args = sys.argv[1:]
if (len(args) != 11 or args[0] != "transition" or
        args[1] != "--install-root" or args[3] != "--target-release" or
        args[5] != "--commit" or args[7] != "--lock-fd" or
        args[9:] != ["--action", "inspect"]):
    raise SystemExit(1)
root, target, commit = args[2], args[4], args[6]
if (target != root + "/releases/" + commit or
        not os.path.islink(root + "/current") or
        os.readlink(root + "/current") != "releases/" + commit or
        os.path.lexists(root + "/.owner-beta-simulation-reader-floor") or
        os.path.lexists(target + "/.owner-beta-simulation") or
        os.path.lexists(target + "/.owner-beta-simulation-receipt")):
    raise SystemExit(1)
print("SIMULATION_OPERATION: LEGACY_OFF")
PY
chmod 0644 "$backup_fixture/installed-ops/lib/owner-beta-simulation-operations.py"
printf '%s' raw-fixture-secret >"$backup_fixture/data/raw/row"
printf '%s' curated-fixture-secret >"$backup_fixture/data/curated/row"
printf '%s\n' 'services: {}' >"$backup_fixture/compose/compose.yml"
printf '%s\n' 'APP_ENV=production' >"$backup_fixture/compose/.env"
printf '4%.0s' {1..64} >"$backup_fixture/key"
chmod 0600 "$backup_fixture/compose/.env" "$backup_fixture/key"
cat >"$backup_fixture/bin/docker" <<'SH'
#!/usr/bin/env bash
set -eu
printf '%s\n' "$*" >>"$FAKE_DOCKER_LOG"
if [ "${1:-}" = compose ]; then
  case " $* " in
    *' version '*) exit 0 ;;
    *' exec '*) printf '%s' FAKE_CUSTOM_DATABASE_DUMP; exit 0 ;;
  esac
fi
if [ "${1:-}" = run ]; then exit 0; fi
exit 1
SH
chmod 0755 "$backup_fixture/bin/docker"
write_backup_config() {
  local cap=$1
  cat >"$backup_fixture/backup.conf" <<EOF
BACKUP_ROOT=$backup_fixture/backups
DATA_ROOT=$backup_fixture/data
COMPOSE_FILE=$backup_fixture/compose/compose.yml
COMPOSE_ENV_FILE=$backup_fixture/compose/.env
COMPOSE_PROJECT=lagrange-test
LAGRANGE_CODE_COMMIT=2222222222222222222222222222222222222222
KEY_FILE=$backup_fixture/key
LOCK_FILE=$backup_fixture/locks/backup.lock
METRICS_FILE=$backup_fixture/state/backup.prom
MAX_TOTAL_BYTES=$cap
MIN_FREE_BYTES=1
RETENTION_DAYS=365
MIN_KEEP=1
POSTGRES_SERVICE=postgres
POSTGRES_IMAGE=postgres:18.4
EOF
  chmod 0600 "$backup_fixture/backup.conf"
}
write_backup_config 999999999
export FAKE_DOCKER_LOG=$backup_fixture/docker.log

printf '%s' fixture-backup-secret-must-never-leak >"$backup_fixture/key"
require_effective_shims "$ownership_bin" install chown tar
require_effective_shims "$backup_fixture/bin" docker
if PATH="$backup_fixture/bin:$ownership_bin:$PATH" REAL_INSTALL_BIN="$real_install" REAL_TAR_BIN="$real_tar" \
  bash "$ops/run-production-backup.sh" --check \
  --config-file "$backup_fixture/backup.conf" >"$backup_fixture/bad-key.out" 2>&1; then
  echo 'production-ops-self-test: malformed backup key unexpectedly passed' >&2
  exit 1
fi
if grep -Fq fixture-backup-secret-must-never-leak "$backup_fixture/bad-key.out"; then
  echo 'production-ops-self-test: malformed key value leaked' >&2
  exit 1
fi
printf '4%.0s' {1..64} >"$backup_fixture/key"

cat >"$backup_fixture/bin/systemctl" <<'SH'
#!/usr/bin/env bash
set -eu
printf '%s\n' "$*" >>"$FAKE_SYSTEMCTL_LOG"
SH
chmod 0755 "$backup_fixture/bin/systemctl"
mkdir -p "$backup_fixture/install-bin" "$backup_fixture/systemd" "$backup_fixture/etc"
chmod 0755 "$backup_fixture/install-bin" "$backup_fixture/systemd" "$backup_fixture/etc"
export FAKE_SYSTEMCTL_LOG=$backup_fixture/systemctl.log
require_effective_shims "$backup_fixture/bin" docker systemctl
PATH="$backup_fixture/bin:$ownership_bin:$PATH" REAL_INSTALL_BIN="$real_install" REAL_TAR_BIN="$real_tar" \
  FAKE_SYSTEMCTL_LOG="$FAKE_SYSTEMCTL_LOG" \
  bash "$ops/install-production-backup.sh" --apply \
  --config-source "$backup_fixture/backup.conf" \
  --install-bin "$backup_fixture/install-bin" --systemd-dir "$backup_fixture/systemd" \
  --config-target "$backup_fixture/etc/backup.conf" >"$backup_fixture/install.out"
grep -Fxq daemon-reload "$FAKE_SYSTEMCTL_LOG"
grep -Fq 'enable lagrange-production-backup.timer lagrange-production-backup-verify.timer' \
  "$FAKE_SYSTEMCTL_LOG"
if grep -Eq -- '--now|(^| )start( |$)' "$FAKE_SYSTEMCTL_LOG"; then
  echo 'production-ops-self-test: installer unexpectedly started a unit' >&2
  exit 1
fi
[ ! -s "$FAKE_DOCKER_LOG" ]
if PATH="$backup_fixture/bin:$ownership_bin:$PATH" REAL_INSTALL_BIN="$real_install" REAL_TAR_BIN="$real_tar" \
  FAKE_SYSTEMCTL_LOG="$FAKE_SYSTEMCTL_LOG" \
  bash "$ops/install-production-backup.sh" --apply \
  --config-source "$backup_fixture/backup.conf" \
  --install-bin "$backup_fixture/install-bin" --systemd-dir "$backup_fixture/systemd" \
  --config-target "$backup_fixture/etc/backup.conf" >"$backup_fixture/install-existing.out" 2>&1; then
  echo 'production-ops-self-test: installer overwrote existing targets' >&2
  exit 1
fi
grep -Fq 'refusing to overwrite existing target' "$backup_fixture/install-existing.out"

if PATH="$backup_fixture/bin:$ownership_bin:$PATH" REAL_INSTALL_BIN="$real_install" REAL_TAR_BIN="$real_tar" \
  FAKE_DOCKER_LOG="$FAKE_DOCKER_LOG" \
  bash "$backup_runner" --run --config-file "$backup_fixture/backup.conf" \
  >"$backup_fixture/no-current.out" 2>&1; then
  echo 'production-ops-self-test: backup accepted unknown simulation history' >&2
  exit 1
fi
grep -Fq 'simulation history cannot be determined without a current release' \
  "$backup_fixture/no-current.out"
ln -s "releases/$backup_commit" "$backup_fixture/release-root/current"

# Unknown Paper history must stop before Docker or encrypted backup creation.
if PATH="$backup_fixture/bin:$ownership_bin:$PATH" REAL_INSTALL_BIN="$real_install" REAL_TAR_BIN="$real_tar" \
  FAKE_DOCKER_LOG="$FAKE_DOCKER_LOG" FAKE_PAPER_HISTORY_FAIL=1 \
  bash "$backup_runner" --run --config-file "$backup_fixture/backup.conf" \
  >"$backup_fixture/paper-unknown.out" 2>&1; then
  echo 'production-ops-self-test: backup accepted unknown Paper history' >&2
  exit 1
fi
grep -Fq 'paper history inventory failed' "$backup_fixture/paper-unknown.out"
[ ! -s "$FAKE_DOCKER_LOG" ]
[ -z "$(find "$backup_fixture/backups" -mindepth 1 -print -quit)" ]

PATH="$backup_fixture/bin:$ownership_bin:$PATH" REAL_INSTALL_BIN="$real_install" REAL_TAR_BIN="$real_tar" \
  FAKE_DOCKER_LOG="$FAKE_DOCKER_LOG" \
  bash "$backup_runner" --run --config-file "$backup_fixture/backup.conf" \
  >"$backup_fixture/run-one.out"
first_set=$(find "$backup_fixture/backups" -maxdepth 1 -type d -name 'backup-*' -print -quit)
[ -n "$first_set" ]
[ -f "$first_set/COMPLETE" ] && [ -f "$first_set/VERIFIED" ]
if grep -aEq 'raw-fixture-secret|curated-fixture-secret|4444444444' \
  "$first_set"/*.enc "$backup_fixture/run-one.out"; then
  echo 'production-ops-self-test: backup output leaked protected fixture content' >&2
  exit 1
fi
first_size=$(du -sb "$first_set" | awk '{print $1}')
write_backup_config $((first_size + 2048))
sleep 1
PATH="$backup_fixture/bin:$ownership_bin:$PATH" REAL_INSTALL_BIN="$real_install" REAL_TAR_BIN="$real_tar" \
  FAKE_DOCKER_LOG="$FAKE_DOCKER_LOG" \
  bash "$backup_runner" --run --config-file "$backup_fixture/backup.conf" \
  >"$backup_fixture/run-two.out"
[ "$(find "$backup_fixture/backups" -maxdepth 1 -type d -name 'backup-*' | wc -l)" -eq 1 ]
grep -Fq 'PRODUCTION_BACKUP_PRUNED' "$backup_fixture/run-two.out"
grep -Fq -- '--network none --read-only --user 999:999' "$FAKE_DOCKER_LOG"
PATH="$backup_fixture/bin:$ownership_bin:$PATH" REAL_INSTALL_BIN="$real_install" REAL_TAR_BIN="$real_tar" \
  FAKE_DOCKER_LOG="$FAKE_DOCKER_LOG" \
  bash "$backup_runner" --verify-latest \
  --config-file "$backup_fixture/backup.conf" >"$backup_fixture/verify.out"
grep -Fq 'isolated=true' "$backup_fixture/verify.out"

legacy_fixture_stage=FINAL
echo 'PRODUCTION_OPS_SELF_TEST: PASS'

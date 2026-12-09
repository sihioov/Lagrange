#!/bin/sh
# Common L1 production build layout controller.
#
# The file is POSIX-sh executable because the verified-artifacts stage runs
# these exact bytes with the Python standard library. Sourcing it from the
# Bash image-build controller exposes only the frozen host API.

RBL_FORMAT=lagrange-build-layout-v1
RBL_ARTIFACT_FORMAT=lagrange-rust-artifact-v1
RBL_BUNDLE_FORMAT=lagrange-rust-artifact-bundle-v1
RBL_ARCHIVE_REQUEST_FORMAT=lagrange-image-files-v1
RBL_ARCHIVE_RESULT_FORMAT=lagrange-image-files-result-v1
RBL_GUARD_VERSION=common-1
RBL_PLATFORM=linux/amd64
RBL_LOCK_PREFIX=/tmp/lagrange-production-image-build
RBL_RUNTIME_INVENTORY_FORMAT=lagrange-runtime-payload-inventory-v1
RBL_DOCKERIGNORE_SHA256=9edb37bbd381c75c9eadedc05808a4154b2d1e80281c11bdae3b4b8892c9f6bb

rbl_die() {
  printf '%s\n' "release-build-layout: $*" >&2
  return 1
}

rbl_require_command() {
  command -v "$1" >/dev/null 2>&1 || {
    rbl_die "required command is unavailable: $1"
    return 1
  }
}

rbl_commit_ok() {
  python3 - "$1" <<'PY'
import re, sys
value = sys.argv[1] if len(sys.argv) == 2 else ""
if not re.fullmatch(r"[0-9a-f]{40}", value) or set(value) == {"0"}:
    raise SystemExit(1)
PY
}

rbl_namespace_ok() {
  rbl_namespace_value=$1
  [ -n "$rbl_namespace_value" ] || return 1
  rbl_namespace_length=$(printf '%s' "$rbl_namespace_value" | wc -c)
  [ "$rbl_namespace_length" -le 48 ] || return 1
  case "$rbl_namespace_value" in
    [a-z0-9]*)
      case "$rbl_namespace_value" in *[!a-z0-9._-]*) return 1 ;; esac
      ;;
    *) return 1 ;;
  esac
}

# Bind the D4-only Cargo feature and D8 official compiler identity through
# every request, producer receipt and consumer bundle. This helper has no
# side effects beyond reading its explicit JSON inputs.
rbl_validate_feature_contract() {
  [ "$#" -ge 2 ] || {
    rbl_die 'feature contract arguments are invalid'
    return 1
  }
  rbl_feature_mode=$1
  shift
  python3 - "$rbl_feature_mode" "$@" <<'PY'
import hashlib, json, os, re, sys

def pairs(items):
    result={}
    for key,value in items:
        if key in result: raise ValueError("duplicate-json-key")
        result[key]=value
    return result

def load(path):
    return json.load(open(path,encoding="utf-8",newline=""),object_pairs_hook=pairs,
                     parse_constant=lambda value: (_ for _ in ()).throw(ValueError("non-finite")))

def selected_features(layout, recipe_id):
    recipes=layout.get("recipes")
    if not isinstance(recipes,dict): raise SystemExit("feature-recipes-invalid")
    if set(recipes)!={"D1","D2","D3","D4","D5","D6","D7","D8"}:
        raise SystemExit("feature-recipe-set-invalid")
    recipe=recipes.get(recipe_id)
    if not isinstance(recipe,dict): raise SystemExit("feature-recipe-unknown")
    features=recipe.get("features",[])
    if (not isinstance(features,list) or any(not isinstance(item,str) for item in features) or
            len(features)!=len(set(features))):
        raise SystemExit("feature-list-invalid")
    expected=["market-stream-provisioning"] if recipe_id=="D4" else []
    if features!=expected: raise SystemExit("feature-recipe-invalid")
    if recipe_id=="D4":
        if recipe.get("package")!="job-queue" or recipe.get("bins")!=[
                "owner-equity-v2-runner","kis-market-stream-state"]:
            raise SystemExit("feature-d4-bins-invalid")
        if recipe.get("runtime_binaries")!=[
                {"bin":"owner-equity-v2-runner","image":"/usr/local/bin/owner-equity-v2-runner"},
                {"bin":"kis-market-stream-state","image":"/usr/local/bin/kis-market-stream-state"}]:
            raise SystemExit("feature-d4-runtime-binaries-invalid")
    if recipe_id=="D7":
        expected_d7={
            "dockerfile":"deploy/runtime/Dockerfile.paper-runner",
            "package":"api-server",
            "bins":["paper-runner","owner-beta-paper-ops-native"],
            "compile_commit":"present",
            "external_inputs":["configs/evidence/kr-stock-price-beta-v1-approved-artifacts.json",
                                "configs/operations/service-status-catalog.json","migrations"],
            "clean_packages":["api-server","api-server-auth","auth","collectors","data-go-client",
                              "domain","factor-engine","job-queue","kis-client","market-data",
                              "opendart-client","portfolio-model","r5-close-custody","result-model","risk-gateway","selector"],
            "runtime_binaries":[{"bin":"paper-runner","image":"/usr/local/bin/paper-runner-bin"},
                                 {"bin":"owner-beta-paper-ops-native","image":"/usr/local/bin/owner-beta-paper-ops-native-bin"}],
            "runtime_payload":"paper","checkpoints":[],
        }
        if recipe!=expected_d7: raise SystemExit("feature-d7-recipe-invalid")
    if recipe_id=="D8":
        expected_d8={
            "dockerfile":"crates/job-queue/Dockerfile.owner-beta-simulation-runner",
            "package":"job-queue",
            "bins":["owner-beta-simulation-runner"],
            "features":[],
            "compile_commit":"present",
            "external_inputs":["configs/universes/kr-etf-core-v1.yaml","migrations"],
            "clean_packages":["auth","collectors","data-go-client","domain","factor-engine",
                               "job-queue","kis-client","market-data","opendart-client",
                               "portfolio-model","r5-close-custody","selector"],
            "runtime_binaries":[{"bin":"owner-beta-simulation-runner",
                                  "image":"/usr/local/bin/owner-beta-simulation-runner"}],
            "runtime_payload":"simulation",
            "checkpoints":[],
        }
        if recipe!=expected_d8: raise SystemExit("feature-d8-recipe-invalid")
    return recipe, expected

def expected_compile_env(recipe_id, request):
    commit=request.get("source_commit")
    if not isinstance(commit,str) or re.fullmatch(r"[0-9a-f]{40}",commit) is None or set(commit)=={"0"}:
        raise SystemExit("feature-source-commit-invalid")
    expected={
        "CARGO_BUILD_JOBS":"2",
        "CARGO_TARGET_DIR":"/cargo-target",
        "RUSTFLAGS":"<unset>",
        "LAGRANGE_CODE_COMMIT":commit if request.get("compile_commit")=="present" else "<unset>",
    }
    if recipe_id=="D8":
        for key in ("input_sha256","recipe_sha256"):
            if not isinstance(request.get(key),str) or re.fullmatch(r"[0-9a-f]{64}",request[key]) is None:
                raise SystemExit("feature-official-hash-invalid")
        expected.update({
            "R4_SIMULATION_BUILD_GIT_COMMIT":commit,
            "R4_SIMULATION_BUILD_TOOLCHAIN":"1.97.1",
            "R4_SIMULATION_BUILD_TARGET":"x86_64-unknown-linux-musl",
            "R4_SIMULATION_BUILD_PROFILE":"release",
            "R4_SIMULATION_BUILD_ORIGIN":"official-release-v1",
            "R4_SIMULATION_BUILD_SOURCE_INPUT_SHA256":request["input_sha256"],
            "R4_SIMULATION_BUILD_RECIPE_SHA256":request["recipe_sha256"],
        })
    return expected

def h_digest(request):
    material={
        "format":"lagrange-build-layout-h-v1",
        "k_sha256":request["k_sha256"],
        "package":request["package"],
        "bins":request["bins"],
        "recipe":request["recipe"],
        "recipe_sha256":request["recipe_sha256"],
        "transitive_package_hashes":request["transitive_package_hashes"],
        "resolution_inputs":request["resolution_inputs"],
        "compile_env":request["compile_env"],
        "features":request["features"],
        "profile":request["profile"],
        "platform":request["platform"],
        "host_triple":request["host_triple"],
    }
    return hashlib.sha256(json.dumps(material,sort_keys=True,separators=(",",":")).encode("utf-8")).hexdigest()

def request_contract(layout, request):
    required={"bins","cache_key","cache_namespace","clean_packages","compile_commit","compile_env",
              "features","format","guard_version","h_sha256","helper_sha256","host_triple",
              "input_sha256","k_sha256","layout_sha256","package","package_hashes","payloads",
              "platform","profile","recipe","recipe_sha256","resolution_inputs","source_commit",
              "transitive_package_hashes"}
    if not isinstance(request,dict) or set(request)!=required or request.get("format")!="lagrange-rust-artifact-request-v1":
        raise SystemExit("feature-request-schema-invalid")
    recipe_id=request.get("recipe")
    recipe,features=selected_features(layout,recipe_id)
    for key in ("package","bins","compile_commit","clean_packages"):
        if request.get(key)!=recipe.get(key): raise SystemExit("feature-request-recipe-mismatch")
    if request.get("features")!=features: raise SystemExit("feature-request-selection-mismatch")
    if (request.get("platform")!="linux/amd64" or request.get("host_triple")!="x86_64-unknown-linux-musl" or
            request.get("profile")!="release" or request.get("guard_version")!="common-1"):
        raise SystemExit("feature-request-platform-invalid")
    for key in ("cache_key","helper_sha256","input_sha256","k_sha256","layout_sha256","recipe_sha256"):
        if not isinstance(request.get(key),str) or re.fullmatch(r"[0-9a-f]{64}",request[key]) is None:
            raise SystemExit("feature-request-hash-invalid")
    if request.get("compile_env")!=expected_compile_env(recipe_id,request):
        raise SystemExit("feature-request-compile-env-invalid")
    argv=["cargo","build","--locked","--release","--package",recipe["package"]]
    if features: argv.extend(["--features",",".join(features)])
    argv.append("--bin")
    expected={"argv":argv,"default_features":True,"locked":True,
              "message_format":"json-render-diagnostics","verbose":True}
    if request.get("resolution_inputs")!=expected:
        raise SystemExit("feature-resolution-input-mismatch")
    if request.get("h_sha256")!=h_digest(request):
        raise SystemExit("feature-request-h-binding-invalid")
    return recipe,features

def artifact_contract(layout, request, artifact):
    recipe,features=request_contract(layout,request)
    required={"binary_mode","binary_sha256","bin","cache_key","cargo_success","compile_env","features",
              "format","h_sha256","host_triple","input_sha256","package","platform","profile",
              "recipe_sha256","source_commit"}
    if not isinstance(artifact,dict) or set(artifact)!=required or artifact.get("bin") not in recipe["bins"]:
        raise SystemExit("feature-artifact-schema-invalid")
    expected={
        "format":"lagrange-rust-artifact-v1","source_commit":request["source_commit"],
        "package":request["package"],"platform":"linux/amd64",
        "host_triple":"x86_64-unknown-linux-musl","profile":"release","features":features,
        "compile_env":request["compile_env"],"cache_key":request["cache_key"],
        "input_sha256":request["input_sha256"],"recipe_sha256":request["recipe_sha256"],
        "h_sha256":request["h_sha256"],"cargo_success":True,"binary_mode":"0755",
    }
    for key,value in expected.items():
        if artifact.get(key)!=value: raise SystemExit("feature-artifact-binding-invalid")
    if not isinstance(artifact.get("binary_sha256"),str) or re.fullmatch(r"[0-9a-f]{64}",artifact["binary_sha256"]) is None:
        raise SystemExit("feature-artifact-binary-hash-invalid")
    return recipe,features

def bundle_contract(layout, request, bundle):
    recipe,features=request_contract(layout,request)
    required={"bins","cache_key","cache_namespace","compile_env","features","format","guard_version",
              "h_sha256","helper_sha256","host_triple","k_sha256","layout_sha256","payloads",
              "platform","profile","recipe","recipe_sha256","source_commit","source_input_sha256"}
    if not isinstance(bundle,dict) or set(bundle)!=required or bundle.get("format")!="lagrange-rust-artifact-bundle-v1":
        raise SystemExit("feature-bundle-schema-invalid")
    expected={key:request[key] for key in ("bins","cache_key","cache_namespace","compile_env","features",
              "guard_version","h_sha256","helper_sha256","host_triple","k_sha256","layout_sha256",
              "platform","profile","recipe","recipe_sha256","source_commit")}
    expected["source_input_sha256"]=request["input_sha256"]
    for key,value in expected.items():
        if bundle.get(key)!=value: raise SystemExit("feature-bundle-binding-invalid")
    if bundle.get("bins")!=recipe["bins"]: raise SystemExit("feature-bundle-bins-invalid")
    return recipe,features

mode=sys.argv[1]
if mode=="layout":
    if len(sys.argv)!=3: raise SystemExit("feature-layout-arguments-invalid")
    layout=load(sys.argv[2])
    if layout.get("builder",{}).get("features")!=[]:
        raise SystemExit("feature-global-builder-invalid")
    recipes=layout.get("recipes")
    if not isinstance(recipes,dict): raise SystemExit("feature-recipes-invalid")
    for recipe_id in recipes: selected_features(layout,recipe_id)
elif mode=="request":
    if len(sys.argv)!=4: raise SystemExit("feature-request-arguments-invalid")
    layout,request=load(sys.argv[2]),load(sys.argv[3])
    request_contract(layout,request)
elif mode=="artifact":
    if len(sys.argv)!=5: raise SystemExit("feature-artifact-arguments-invalid")
    layout,request,artifact=load(sys.argv[2]),load(sys.argv[3]),load(sys.argv[4])
    artifact_contract(layout,request,artifact)
elif mode=="bundle":
    if len(sys.argv)!=6: raise SystemExit("feature-bundle-arguments-invalid")
    layout,request,bundle=load(sys.argv[2]),load(sys.argv[3]),load(sys.argv[4])
    producer_root=sys.argv[5]
    recipe,features=bundle_contract(layout,request,bundle)
    for bin_name in recipe["bins"]:
        artifact=load(os.path.join(producer_root,bin_name,"artifact.json"))
        if artifact.get("bin")!=bin_name: raise SystemExit("feature-consumer-artifact-mismatch")
        artifact_contract(layout,request,artifact)
else:
    raise SystemExit("feature-contract-mode-invalid")
PY
}

rbl_abs_path_ok() {
  rbl_path=$1
  case "$rbl_path" in
    /*) : ;;
    *) return 1 ;;
  esac
  case "$rbl_path" in
    *'//'*) return 1 ;;
    */../*|*/..|*/./*|*/.) return 1 ;;
    */) return 1 ;;
    /|/etc|/opt|/usr|/usr/local|/var|/var/lib|/tmp|/run) return 1 ;;
  esac
  python3 - "$rbl_path" <<'PY'
import os, sys
path = sys.argv[1]
if any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
    raise SystemExit(1)
if os.path.normpath(path) != path or os.path.realpath(path) != path:
    raise SystemExit(1)
PY
}

rbl_drained_readers_attestation_binding() {
  [ "$#" -eq 2 ] || {
    rbl_die 'drained-readers attestation arguments are invalid'
    return 1
  }
  RBL_DRAINED_ATTESTATION_PATH=$1 RBL_DRAINED_ATTESTATION_COMMIT=$2 python3 - <<'PY'
import calendar, datetime, hashlib, json, os, re, stat

path = os.environ["RBL_DRAINED_ATTESTATION_PATH"]
commit = os.environ["RBL_DRAINED_ATTESTATION_COMMIT"]
if (not path.startswith("/") or path.startswith("//") or "\x00" in path or
        os.path.normpath(path) != path or os.path.realpath(path) != path):
    raise SystemExit("drained-readers-attestation-path-invalid")
if not re.fullmatch(r"[0-9a-f]{40}", commit) or set(commit) == {"0"}:
    raise SystemExit("drained-readers-attestation-commit-invalid")

def pairs(items):
    value = {}
    for key, item in items:
        if key in value:
            raise ValueError("duplicate-json-key")
        value[key] = item
    return value

def reject_constant(value):
    raise ValueError("non-finite-json-number")

def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")

def read_private_file():
    before = os.lstat(path)
    if (stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode) or
            before.st_uid != os.geteuid() or stat.S_IMODE(before.st_mode) != 0o600):
        raise ValueError("drained-readers-attestation-file-unsafe")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        opened = os.fstat(fd)
        if ((opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino) or
                not stat.S_ISREG(opened.st_mode) or opened.st_uid != os.geteuid() or
                stat.S_IMODE(opened.st_mode) != 0o600):
            raise ValueError("drained-readers-attestation-file-raced")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            raw = handle.read(65536 + 1)
        after = os.fstat(fd)
        if len(raw) > 65536:
            raise ValueError("drained-readers-attestation-file-too-large")
        if ((before.st_size, before.st_mtime_ns, before.st_ctime_ns) !=
                (after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            raise ValueError("drained-readers-attestation-file-changed")
        return raw
    finally:
        os.close(fd)

def parse_time(value, label):
    if not isinstance(value, str):
        raise ValueError(label + "-type")
    match = re.fullmatch(
        r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})(?:\.([0-9]{1,9}))?Z",
        value)
    if not match:
        raise ValueError(label + "-syntax")
    try:
        stamp = datetime.datetime.strptime(match.group(1), "%Y-%m-%dT%H:%M:%S")
    except ValueError as error:
        raise ValueError(label + "-syntax") from error
    fraction = (match.group(2) or "").ljust(9, "0")
    return calendar.timegm(stamp.timetuple()) * 1000000000 + int(fraction or "0")

raw = read_private_file()
try:
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs,
                       parse_constant=reject_constant)
except (UnicodeError, json.JSONDecodeError, ValueError) as error:
    raise SystemExit("drained-readers-attestation-json-invalid") from error
if raw != canonical(value):
    raise SystemExit("drained-readers-attestation-not-canonical")
required = {"containers", "expires_at_utc", "format", "observed_at_utc",
            "project", "scope", "target_commit"}
disabled_daily = isinstance(value, dict) and value.get("format") == \
    "lagrange-build-drained-readers-attestation-v2"
if disabled_daily:
    required.add("disabled_daily")
if not isinstance(value, dict) or set(value) != required:
    raise SystemExit("drained-readers-attestation-schema")
if (value["format"] not in ("lagrange-build-drained-readers-attestation-v1",
                            "lagrange-build-drained-readers-attestation-v2") or
        value["scope"] != "image-build-only" or value["project"] != "lagrange-station" or
        value["target_commit"] != commit):
    raise SystemExit("drained-readers-attestation-binding")

now_ns = __import__("time").time_ns()
observed_ns = parse_time(value["observed_at_utc"], "drained-readers-observed")
expires_ns = parse_time(value["expires_at_utc"], "drained-readers-expiry")
if (observed_ns > now_ns or expires_ns <= now_ns or expires_ns <= observed_ns or
        expires_ns - observed_ns > 12 * 60 * 60 * 1000000000):
    raise SystemExit("drained-readers-attestation-expired")

expected_names = sorted(("lagrange-station-owner-equity-v2-runner-1",
                         "lagrange-station-research-worker-1"))
if disabled_daily:
    # This is an operator attestation, not a DB query or an activation grant.
    # The publisher must observe the exact installed release's daily control
    # OFF and zero running jobs, then bind that protected observation's hash.
    # The actual stopped container is checked at every build checkpoint below.
    daily = value["disabled_daily"]
    if (not isinstance(daily, dict) or set(daily) != {
            "enabled", "running_jobs", "activation_epoch", "owner_user_id",
            "policy_sha256", "source_release", "control_observation_sha256"} or
            daily["enabled"] is not False or type(daily["running_jobs"]) is not int or
            daily["running_jobs"] != 0 or type(daily["activation_epoch"]) is not int or
            not 0 <= daily["activation_epoch"] <= 2**63 - 1 or
            not isinstance(daily["owner_user_id"], str) or not re.fullmatch(
                r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", daily["owner_user_id"]) or
            daily["owner_user_id"] == "00000000-0000-0000-0000-000000000000"):
        raise SystemExit("drained-readers-disabled-daily-invalid")
    for field, width in (("policy_sha256", 64), ("source_release", 40),
                         ("control_observation_sha256", 64)):
        if (not isinstance(daily[field], str) or not re.fullmatch(
                r"[0-9a-f]{" + str(width) + r"}", daily[field]) or set(daily[field]) == {"0"}):
            raise SystemExit("drained-readers-disabled-daily-binding")
    expected_names = sorted(expected_names + ["lagrange-station-owner-beta-runner-1"])
container_keys = {"container_id", "container_name", "dead", "exit_code",
                  "finished_at_utc", "health_status", "image_id", "oom_killed",
                  "paused", "restarting", "restart_count", "running",
                  "started_at_utc", "status"}
containers = value["containers"]
if not isinstance(containers, list) or [
        item.get("container_name") if isinstance(item, dict) else None
        for item in containers] != expected_names:
    raise SystemExit("drained-readers-attestation-container-names")
for item in containers:
    if not isinstance(item, dict) or set(item) != container_keys:
        raise SystemExit("drained-readers-attestation-container-schema")
    name = item["container_name"]
    if (not re.fullmatch(r"[0-9a-f]{64}", item["container_id"]) or
            not re.fullmatch(r"sha256:[0-9a-f]{64}", item["image_id"]) or
            item["health_status"] not in ("healthy", "unhealthy", "starting", "absent") or
            type(item["restart_count"]) is not int or item["restart_count"] < 0 or
            type(item["exit_code"]) is not int or
            item["exit_code"] != (2 if name == "lagrange-station-research-worker-1" else 0) or
            item["status"] != "exited" or
            any(type(item[field]) is not bool or item[field] for field in
                ("dead", "oom_killed", "paused", "restarting", "running"))):
        raise SystemExit("drained-readers-attestation-stopped-state")
    started_ns = parse_time(item["started_at_utc"], "drained-readers-started")
    finished_ns = parse_time(item["finished_at_utc"], "drained-readers-finished")
    if started_ns > finished_ns or finished_ns > observed_ns:
        raise SystemExit("drained-readers-attestation-lifecycle")

binding = {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "fields": value}
print(json.dumps(binding, sort_keys=True, separators=(",", ":")))
PY
}

rbl_root() {
  if [ -n "${RELEASE_BUILD_LAYOUT_SOURCE_ROOT:-}" ]; then
    printf '%s\n' "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT"
    return 0
  fi
  git rev-parse --show-toplevel 2>/dev/null
}

rbl_config_path() {
  rbl_root_path=$(rbl_root) || return 1
  printf '%s\n' "$rbl_root_path/deploy/build/release-build-layout.json"
}

rbl_helper_path() {
  rbl_root_path=$(rbl_root) || return 1
  printf '%s\n' "$rbl_root_path/scripts/ops/lib/release-build-layout.sh"
}

rbl_sha256_file() {
  rbl_file=$1
  [ -f "$rbl_file" ] && [ ! -L "$rbl_file" ] || {
    rbl_die "not a regular file: $rbl_file"
    return 1
  }
  sha256sum -- "$rbl_file" | awk '{print $1}'
}

rbl_validate_layout() {
  rbl_layout=$1
  [ -f "$rbl_layout" ] && [ ! -L "$rbl_layout" ] || {
    rbl_die "layout config is missing or symlinked"
    return 1
  }
  python3 - "$rbl_layout" <<'PY' || return 1
import json, sys
def pairs(items):
    value = {}
    for key, item in items:
        if key in value: raise ValueError("duplicate-json-key")
        value[key] = item
    return value
def reject(value): raise ValueError("non-finite-json-number")
value = json.load(open(sys.argv[1], encoding="utf-8", newline=""),
                  object_pairs_hook=pairs, parse_constant=reject)
if not isinstance(value, dict): raise SystemExit("layout-not-object")
required = {"format","schema_version","layout","guard_version","platform","builder",
            "source_inventory","packages","runtime_payloads","recipes","services","batches","gates","archive"}
if set(value) != required: raise SystemExit("layout-keys-invalid")
if (value["format"], value["schema_version"], value["layout"],
    value["guard_version"], value["platform"]) != (
        "lagrange-build-layout-v1", 1, "common", "common-1", "linux/amd64"):
    raise SystemExit("layout-selection-invalid")
builder = value["builder"]
if not isinstance(builder, dict) or builder.get("profile") != "release" or builder.get("jobs") != "2":
    raise SystemExit("builder-contract-invalid")
if builder.get("target_dir") != "/cargo-target" or builder.get("workdir") != "/build":
    raise SystemExit("builder-path-contract-invalid")
if builder.get("features") != [] or builder.get("rustflags") is not None:
    raise SystemExit("builder-feature-contract-invalid")
if (not isinstance(builder.get("native_packages"), list) or
        builder["native_packages"] != sorted(set(builder["native_packages"]))):
    raise SystemExit("native-package-contract-invalid")
inventory = value["source_inventory"]
for field in ("root_files", "package_dirs", "external_compile_inputs"):
    if (not isinstance(inventory.get(field), list) or
            not inventory[field] or any(not isinstance(x, str) for x in inventory[field])):
        raise SystemExit("source-inventory-invalid")
if len(inventory["package_dirs"]) != 17 or len(set(inventory["package_dirs"])) != 17:
    raise SystemExit("workspace-member-inventory-invalid")
packages = value["packages"]
expected_packages = {
    "api-server","api-server-auth","auth","collectors","data-go-client","domain",
    "factor-engine","job-queue","kis-client","market-data","migration-contract",
    "opendart-client","portfolio-model","r5-close-custody","result-model","risk-gateway","selector"
}
if not isinstance(packages, dict) or set(packages) != expected_packages:
    raise SystemExit("package-inventory-keys-invalid")
if {record.get("path") for record in packages.values() if isinstance(record, dict)} != set(inventory["package_dirs"]):
    raise SystemExit("package-inventory-paths-invalid")
all_external = set()
for name, record in packages.items():
    if not isinstance(record, dict) or set(record) != {"path","external_compile_inputs","local_dependencies"}:
        raise SystemExit("package-record-keys-invalid")
    if (not isinstance(record["path"], str) or record["path"] not in inventory["package_dirs"] or
            not isinstance(record["external_compile_inputs"], list) or
            not isinstance(record["local_dependencies"], list) or
            len(record["external_compile_inputs"]) != len(set(record["external_compile_inputs"])) or
            record["local_dependencies"] != sorted(set(record["local_dependencies"])) or
            any(not isinstance(item, str) for item in record["external_compile_inputs"]) or
            any(item not in expected_packages or item == name for item in record["local_dependencies"])):
        raise SystemExit("package-record-invalid")
    all_external.update(record["external_compile_inputs"])
if all_external != set(inventory["external_compile_inputs"]):
    raise SystemExit("package-external-inventory-invalid")
# The pinned package graph is intentionally acyclic.  This is a declaration
# check; the builder later compares it with Cargo metadata using Cargo's own
# parser instead of a host TOML parser.
remaining = {name:set(record["local_dependencies"]) for name,record in packages.items()}
seen = set()
while remaining:
    ready = sorted(name for name,deps in remaining.items() if deps <= seen)
    if not ready: raise SystemExit("package-graph-cycle")
    for name in ready:
        seen.add(name); del remaining[name]
recipes = value["recipes"]
if set(recipes) != {"D1","D2","D3","D4","D5","D6","D7","D8"}:
    raise SystemExit("recipe-set-invalid")
expected_recipe_payloads = {"D2":"backtest","D5":"backtest","D6":"collectors","D7":"paper","D8":"simulation"}
expected_d7 = {
    "dockerfile":"deploy/runtime/Dockerfile.paper-runner",
    "package":"api-server",
    "bins":["paper-runner","owner-beta-paper-ops-native"],
    "compile_commit":"present",
    "external_inputs":["configs/evidence/kr-stock-price-beta-v1-approved-artifacts.json",
                        "configs/operations/service-status-catalog.json","migrations"],
    "clean_packages":["api-server","api-server-auth","auth","collectors","data-go-client",
                       "domain","factor-engine","job-queue","kis-client","market-data",
                       "opendart-client","portfolio-model","r5-close-custody","result-model","risk-gateway","selector"],
    "runtime_binaries":[{"bin":"paper-runner","image":"/usr/local/bin/paper-runner-bin"},
                         {"bin":"owner-beta-paper-ops-native","image":"/usr/local/bin/owner-beta-paper-ops-native-bin"}],
    "runtime_payload":"paper","checkpoints":[],
}
if recipes["D7"] != expected_d7: raise SystemExit("recipe-d7-closed-contract-invalid")
expected_d8 = {
    "dockerfile":"crates/job-queue/Dockerfile.owner-beta-simulation-runner",
    "package":"job-queue",
    "bins":["owner-beta-simulation-runner"],
    "features":[],
    "compile_commit":"present",
    "external_inputs":["configs/universes/kr-etf-core-v1.yaml","migrations"],
    "clean_packages":["auth","collectors","data-go-client","domain","factor-engine",
                       "job-queue","kis-client","market-data","opendart-client",
                       "portfolio-model","r5-close-custody","selector"],
    "runtime_binaries":[{"bin":"owner-beta-simulation-runner",
                          "image":"/usr/local/bin/owner-beta-simulation-runner"}],
    "runtime_payload":"simulation",
    "checkpoints":[],
}
if recipes["D8"] != expected_d8: raise SystemExit("recipe-d8-closed-contract-invalid")
bin_count = 0
for recipe_id in sorted(recipes):
    recipe = recipes[recipe_id]
    required_recipe = {"dockerfile","package","bins","compile_commit","external_inputs",
                       "clean_packages","runtime_binaries","checkpoints"}
    optional_recipe = {"runtime_payload","backtest_commit_literal","features"}
    if (set(recipe) - (required_recipe | optional_recipe) or
            not required_recipe.issubset(recipe)):
        raise SystemExit("recipe-keys-invalid")
    if recipe["compile_commit"] not in ("unset", "present") or not recipe["bins"]:
        raise SystemExit("recipe-compile-contract-invalid")
    if len(recipe["bins"]) != len(set(recipe["bins"])):
        raise SystemExit("recipe-bin-duplicates")
    if len(recipe["runtime_binaries"]) != len(recipe["bins"]):
        raise SystemExit("runtime-bin-contract-invalid")
    if recipe["package"] not in packages or recipe["external_inputs"] != packages[recipe["package"]]["external_compile_inputs"]:
        raise SystemExit("recipe-package-input-contract-invalid")
    if recipe.get("runtime_payload") != expected_recipe_payloads.get(recipe_id):
        raise SystemExit("recipe-runtime-payload-contract-invalid")
    bin_count += len(recipe["bins"])
if bin_count != 20: raise SystemExit("production-bin-count-invalid")
payloads=value["runtime_payloads"]
if not isinstance(payloads,dict) or set(payloads)!={"backtest","collectors","database","paper","simulation"}:
    raise SystemExit("runtime-payload-groups-invalid")
if payloads["simulation"] != [{
        "source":"deploy/runtime/owner-beta-simulation-entrypoint",
        "image":"/usr/local/bin/owner-beta-simulation-entrypoint"}]:
    raise SystemExit("runtime-payload-simulation-contract-invalid")
services = value["services"]
expected_services = {
    "db-role-bootstrap","db-migrate","api-server","web","research-worker",
    "recommendation-runner","candidate-runner","owner-beta-runner",
    "owner-equity-v2-runner","nt-backtest-worker-1","nt-backtest-worker-2","paper-scheduler",
    "owner-beta-simulation-runner"
}
if set(services) != expected_services: raise SystemExit("service-set-invalid")
if services["owner-beta-simulation-runner"] != {"kind":"rust","recipe":"D8"}:
    raise SystemExit("service-d8-contract-invalid")
for service, record in services.items():
    if set(record) != {"kind", "recipe"} or record["kind"] not in ("database","web","rust"):
        raise SystemExit("service-record-invalid")
    if record["kind"] == "rust" and record["recipe"] not in recipes:
        raise SystemExit("service-recipe-invalid")
    if record["kind"] != "rust" and record["recipe"] is not None:
        raise SystemExit("nonproducer-recipe-invalid")
expected_batches=[
    {"id":"B1","services":["db-role-bootstrap","db-migrate","api-server"]},
    {"id":"B2","services":["web","research-worker","recommendation-runner"]},
    {"id":"B3","services":["candidate-runner","owner-beta-runner","owner-equity-v2-runner"]},
    {"id":"B4","services":["nt-backtest-worker-1","nt-backtest-worker-2"]},
    {"id":"B5","services":["paper-scheduler","owner-beta-simulation-runner"]},
]
if value["batches"] != expected_batches:
    raise SystemExit("batch-shape-invalid")
if value["gates"].get("consumer_batches") != ["B1","B2","B3","B4","B5"]:
    raise SystemExit("consumer-batch-gates-invalid")
if (value["archive"].get("request_format") != "lagrange-image-files-v1" or
        value["archive"].get("result_format") != "lagrange-image-files-result-v1" or
        value["archive"].get("chunk_bytes") != 1048576):
    raise SystemExit("archive-format-invalid")
PY
  rbl_validate_feature_contract layout "$rbl_layout"
}

rbl_validate_cargo_metadata_graph() {
  [ "$#" -eq 3 ] || {
    rbl_die 'Cargo metadata graph validator arguments are invalid'
    return 1
  }
  rbl_metadata=$1
  rbl_layout=$2
  rbl_build_root=$3
  RBL_LAYOUT=$rbl_layout RBL_BUILD_ROOT=$rbl_build_root python3 - "$rbl_metadata" <<'PY'
import json,os,sys
value=json.load(open(sys.argv[1],encoding="utf-8"))
if not isinstance(value,dict) or not isinstance(value.get("packages"),list) or not isinstance(value.get("workspace_members"),list):
    raise SystemExit("cargo-metadata-shape-invalid")
layout=json.load(open(os.environ["RBL_LAYOUT"],encoding="utf-8"))
root=os.path.abspath(os.environ["RBL_BUILD_ROOT"])
expected=layout["packages"]
records={}
for package in value["packages"]:
    if not isinstance(package,dict) or not isinstance(package.get("name"),str) or not isinstance(package.get("manifest_path"),str):
        raise SystemExit("cargo-metadata-package-invalid")
    manifest=os.path.abspath(package["manifest_path"])
    if not manifest.startswith(root+os.sep) or not manifest.endswith("/Cargo.toml"):
        raise SystemExit("cargo-metadata-path-invalid")
    records[package["name"]]=package
if set(records)!=set(expected): raise SystemExit("cargo-metadata-member-set-invalid")
for name,record in expected.items():
    package=records[name]
    actual=os.path.relpath(os.path.dirname(package["manifest_path"]),root).replace(os.sep,"/")
    if actual!=record["path"]: raise SystemExit("cargo-metadata-member-path-invalid")
    local=[]
    for dependency in package.get("dependencies",[]):
        if not isinstance(dependency,dict): raise SystemExit("cargo-metadata-dependency-invalid")
        if "kind" not in dependency:
            raise SystemExit("cargo-metadata-dependency-kind-invalid")
        kind=dependency["kind"]
        if kind is not None and (not isinstance(kind,str) or kind not in ("build","dev")):
            raise SystemExit("cargo-metadata-dependency-kind-invalid")
        if kind == "dev":
            continue
        candidate=dependency.get("name")
        path=dependency.get("path")
        if candidate in expected and path is not None:
            local.append(candidate)
    if sorted(set(local)) != record["local_dependencies"]:
        raise SystemExit("cargo-metadata-local-graph-invalid")

PY
}

# D4 binds the opt-in initializer alias in addition to the generic package graph.
# The production builder must pass both validators before changing its target.
rbl_validate_d4_cargo_targets() {
  [ "$#" -eq 3 ] || {
    rbl_die 'D4 Cargo target validator arguments are invalid'
    return 1
  }
  RBL_LAYOUT=$2 RBL_BUILD_ROOT=$3 python3 - "$1" <<'PY'
import json,os,sys
value=json.load(open(sys.argv[1],encoding="utf-8"))
layout=json.load(open(os.environ["RBL_LAYOUT"],encoding="utf-8"))
root=os.path.abspath(os.environ["RBL_BUILD_ROOT"])
if not isinstance(value,dict) or not isinstance(value.get("packages"),list):
    raise SystemExit("cargo-metadata-shape-invalid")
records={}
for package in value["packages"]:
    if not isinstance(package,dict) or not isinstance(package.get("name"),str) or package["name"] in records:
        raise SystemExit("cargo-metadata-package-invalid")
    records[package["name"]]=package
job_queue=records.get("job-queue")
if not isinstance(job_queue,dict) or not isinstance(job_queue.get("targets"),list):
    raise SystemExit("cargo-metadata-targets-invalid")
targets=job_queue["targets"]
for name in layout["recipes"]["D4"]["bins"]:
    matches=[target for target in targets if isinstance(target,dict) and target.get("name")==name]
    if len(matches)!=1 or matches[0].get("kind") != ["bin"]:
        raise SystemExit("cargo-metadata-d4-target-invalid")
    target=matches[0]
    required_features=target.get("required-features",[])
    if name=="kis-market-stream-state":
        expected_source=os.path.realpath(os.path.join(root,"crates/kis-client/src/bin/kis-market-stream-state.rs"))
        if required_features != ["market-stream-provisioning"] or os.path.realpath(target.get("src_path","")) != expected_source:
            raise SystemExit("cargo-metadata-initializer-alias-invalid")
    elif required_features:
        raise SystemExit("cargo-metadata-runner-required-features-invalid")
for name in layout["recipes"]["D8"]["bins"]:
    matches=[target for target in targets if isinstance(target,dict) and target.get("name")==name]
    if len(matches)!=1 or matches[0].get("kind") != ["bin"]:
        raise SystemExit("cargo-metadata-d8-target-invalid")
    target=matches[0]
    expected_source=os.path.realpath(os.path.join(root,"crates/job-queue/src/bin/owner-beta-simulation-runner.rs"))
    if (target.get("required-features",[]) or
            os.path.realpath(target.get("src_path","")) != expected_source):
        raise SystemExit("cargo-metadata-d8-target-source-invalid")
PY
}

rbl_clean_worktree() {
  rbl_root_path=$1
  rbl_status=$(git -c "safe.directory=$rbl_root_path" -C "$rbl_root_path" \
    status --porcelain=v1 --untracked-files=all 2>/dev/null) ||
    {
      rbl_die 'cannot inspect source worktree status'
      return 1
    }
  while IFS= read -r rbl_status_line; do
    [ -z "$rbl_status_line" ] && continue
    [ "$rbl_status_line" = '?? docs/kis_openapi_entiredocs_20260818_030007.xlsx' ] || {
      rbl_die 'source worktree is not clean (tracked or unapproved untracked changes present)'
      return 1
    }
  done <<EOF
$rbl_status
EOF
}

# Produce the one authoritative host-side runtime payload view. Git's index
# selects files without descending into ignored/untracked directories; every
# selected worktree ancestor, type, mode and byte hash is then measured. The
# matcher below intentionally implements only the frozen final security and
# generated-output deny rules, and the exact .dockerignore hash forces review
# before that policy may change.
rbl_runtime_payload_inventory() {
  rbl_runtime_source=$1
  rbl_runtime_layout=$2
  RBL_RUNTIME_SOURCE=$rbl_runtime_source RBL_RUNTIME_LAYOUT=$rbl_runtime_layout \
  RBL_RUNTIME_FORMAT=$RBL_RUNTIME_INVENTORY_FORMAT \
  RBL_DOCKERIGNORE_HASH=$RBL_DOCKERIGNORE_SHA256 python3 - <<'PY'
import hashlib, json, os, posixpath, re, stat, subprocess

root=os.path.abspath(os.environ["RBL_RUNTIME_SOURCE"])
layout_path=os.path.abspath(os.environ["RBL_RUNTIME_LAYOUT"])
expected_ignore=os.environ["RBL_DOCKERIGNORE_HASH"]

def pairs(items):
    value={}
    for key,item in items:
        if key in value: raise ValueError("duplicate-json-key")
        value[key]=item
    return value
def reject(value): raise ValueError("non-finite-json-number")
def sha(path):
    digest=hashlib.sha256()
    with open(path,"rb") as handle:
        for chunk in iter(lambda:handle.read(1024*1024),b""): digest.update(chunk)
    return digest.hexdigest()
def relative(value):
    if (not isinstance(value,str) or not value or value.startswith("/") or "\\" in value or
            any(ord(char)<32 or ord(char)==127 for char in value) or
            posixpath.normpath(value)!=value or value=="." or value.startswith("../") or
            "/../" in value or value.endswith("/..") or "//" in value):
        raise SystemExit("runtime-payload-path-invalid")
    return value
def image_path(value):
    if not isinstance(value,str) or not value.startswith("/") or value.endswith("/") or "\\" in value:
        raise SystemExit("runtime-payload-image-path-invalid")
    relative(value[1:])
    return value
def docker_excluded(value):
    parts=value.split("/")
    exact={".git",".worktrees","target",".venv","node_modules",".next",
           "__pycache__",".pytest_cache","credentials","secrets","raw"}
    for name in parts:
        if name in exact or name==".env" or name.startswith(".env.") or name.endswith(".env"):
            return True
        if re.search(r"\.py[cod]$",name) or name.endswith((".pem",".key",".p12",".pfx")):
            return True
    return False
def lstat(path,reason):
    try: return os.lstat(path)
    except FileNotFoundError: raise SystemExit(reason)
def require_ancestors(rel,terminal):
    parts=rel.split("/")
    for index in range(1,len(parts)+1):
        current="/".join(parts[:index])
        info=lstat(os.path.join(root,current),"runtime-payload-entry-missing")
        if index<len(parts):
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                raise SystemExit("runtime-payload-ancestor-invalid")
        elif terminal=="file":
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                raise SystemExit("runtime-payload-entry-invalid")
        elif stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise SystemExit("runtime-payload-directory-invalid")

root_info=lstat(root,"runtime-payload-root-missing")
if (stat.S_ISLNK(root_info.st_mode) or not stat.S_ISDIR(root_info.st_mode) or
        os.path.realpath(root)!=root):
    raise SystemExit("runtime-payload-root-invalid")
layout_info=lstat(layout_path,"runtime-payload-layout-missing")
if stat.S_ISLNK(layout_info.st_mode) or not stat.S_ISREG(layout_info.st_mode):
    raise SystemExit("runtime-payload-layout-invalid")
ignore_path=os.path.join(root,".dockerignore")
ignore_info=lstat(ignore_path,"runtime-payload-dockerignore-missing")
if stat.S_ISLNK(ignore_info.st_mode) or not stat.S_ISREG(ignore_info.st_mode):
    raise SystemExit("runtime-payload-dockerignore-invalid")
ignore_hash=sha(ignore_path)
if ignore_hash!=expected_ignore: raise SystemExit("runtime-payload-dockerignore-policy-drift")

layout=json.load(open(layout_path,encoding="utf-8",newline=""),
                 object_pairs_hook=pairs,parse_constant=reject)
groups=layout.get("runtime_payloads")
if not isinstance(groups,dict) or set(groups)!={"backtest","collectors","database","paper","simulation"}:
    raise SystemExit("runtime-payload-groups-invalid")
if groups["simulation"] != [{"source":"deploy/runtime/owner-beta-simulation-entrypoint",
                             "image":"/usr/local/bin/owner-beta-simulation-entrypoint"}]:
    raise SystemExit("runtime-payload-simulation-contract-invalid")

result={}
for group in sorted(groups):
    values=groups[group]
    if not isinstance(values,list) or not values:
        raise SystemExit("runtime-payload-group-invalid")
    observed=[]
    seen_sources=set()
    for item in values:
        if not isinstance(item,dict) or set(item)!={"source","image"}:
            raise SystemExit("runtime-payload-record-invalid")
        source=relative(item["source"]); image=image_path(item["image"])
        if source in seen_sources: raise SystemExit("runtime-payload-source-duplicate")
        seen_sources.add(source)
        if docker_excluded(source): raise SystemExit("runtime-payload-docker-excluded")
        source_path=os.path.join(root,source)
        source_info=lstat(source_path,"runtime-payload-source-missing")
        if stat.S_ISLNK(source_info.st_mode) or not (stat.S_ISREG(source_info.st_mode) or stat.S_ISDIR(source_info.st_mode)):
            raise SystemExit("runtime-payload-source-invalid")
        if group=="simulation" and (not stat.S_ISREG(source_info.st_mode) or
                                     stat.S_IMODE(source_info.st_mode)!=0o755):
            raise SystemExit("runtime-payload-simulation-mode-invalid")
        raw=subprocess.run(
            ["git","-c","safe.directory="+root,"-C",root,"ls-files","--stage","-z","--",source],
            check=True,stdout=subprocess.PIPE).stdout
        tracked={}
        for row in raw.split(b"\0"):
            if not row: continue
            try:
                metadata,path_bytes=row.split(b"\t",1)
                mode,_object_id,stage=metadata.decode("ascii").split()
                path=path_bytes.decode("utf-8")
            except (ValueError,UnicodeDecodeError):
                raise SystemExit("runtime-payload-git-record-invalid")
            path=relative(path)
            if path in tracked or stage!="0" or mode not in ("100644","100755"):
                raise SystemExit("runtime-payload-tracked-type-invalid")
            if docker_excluded(path): raise SystemExit("runtime-payload-docker-excluded")
            tracked[path]=mode
        if not tracked: raise SystemExit("runtime-payload-untracked-or-empty")
        if group=="simulation" and tracked!={source:"100755"}:
            raise SystemExit("runtime-payload-simulation-git-mode-invalid")
        if stat.S_ISREG(source_info.st_mode):
            if set(tracked)!={source}: raise SystemExit("runtime-payload-file-selection-invalid")
        elif any(not path.startswith(source+"/") for path in tracked):
            raise SystemExit("runtime-payload-directory-selection-invalid")

        directories=set()
        if stat.S_ISDIR(source_info.st_mode): directories.add(source)
        for path in tracked:
            require_ancestors(path,"file")
            parent=posixpath.dirname(path)
            while parent and (parent==source or parent.startswith(source+"/")):
                directories.add(parent)
                parent=posixpath.dirname(parent)
        entries=[]
        for path in sorted(directories):
            require_ancestors(path,"directory")
            info=os.lstat(os.path.join(root,path))
            entries.append({"kind":"directory","mode":format(stat.S_IMODE(info.st_mode),"04o"),
                            "path":path,"sha256":None})
        for path in sorted(tracked):
            info=os.lstat(os.path.join(root,path))
            entries.append({"kind":"file","mode":format(stat.S_IMODE(info.st_mode),"04o"),
                            "path":path,"sha256":sha(os.path.join(root,path))})
        # Match the strict in-image walk: a directory and its descendants
        # precede the next sibling, including names such as config-old.
        entries.sort(key=lambda entry:entry["path"].split("/"))
        rows=[]
        for entry in entries:
            marker="d" if entry["kind"]=="directory" else "f"
            digest="-" if entry["sha256"] is None else entry["sha256"]
            rows.append(f'{marker}\t{entry["mode"]}\t{entry["path"]}\t{digest}\n'.encode())
        observed.append({"entries":entries,"image":image,"source":source,
                         "tree_sha256":hashlib.sha256(b"".join(rows)).hexdigest()})
    result[group]=observed
value={"dockerignore_sha256":ignore_hash,"format":os.environ["RBL_RUNTIME_FORMAT"],
       "payload_groups":result}
print(json.dumps(value,sort_keys=True,separators=(",",":")))
PY
}

rbl_runtime_payload_inventory_current() {
  rbl_runtime_current=$(rbl_runtime_payload_inventory \
    "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT" \
    "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json") || return 1
  rbl_runtime_current_hash=$(printf '%s\n' "$rbl_runtime_current" | sha256sum | awk '{print $1}') || return 1
  [ "$rbl_runtime_current_hash" = "$RELEASE_BUILD_LAYOUT_RUNTIME_INVENTORY_SHA256" ] || {
    rbl_die 'runtime payload inventory changed after initialization'
    return 1
  }
  printf '%s\n' "$rbl_runtime_current"
}

# Copy only entries selected by rbl_runtime_payload_inventory. No directory is
# enumerated here; each selected source is revalidated against its recorded
# type/mode/hash immediately before and after copying.
rbl_runtime_payload_copy() {
  rbl_runtime_copy_source=$1
  rbl_runtime_copy_destination=$2
  rbl_runtime_copy_group=$3
  rbl_runtime_copy_inventory=$4
  RBL_RUNTIME_COPY_SOURCE=$rbl_runtime_copy_source \
  RBL_RUNTIME_COPY_DESTINATION=$rbl_runtime_copy_destination \
  RBL_RUNTIME_COPY_GROUP=$rbl_runtime_copy_group \
  RBL_RUNTIME_COPY_INVENTORY=$rbl_runtime_copy_inventory \
  RBL_RUNTIME_FORMAT=$RBL_RUNTIME_INVENTORY_FORMAT \
  RBL_DOCKERIGNORE_HASH=$RBL_DOCKERIGNORE_SHA256 python3 - <<'PY'
import hashlib,json,os,shutil,stat

source=os.path.abspath(os.environ["RBL_RUNTIME_COPY_SOURCE"])
destination=os.path.abspath(os.environ["RBL_RUNTIME_COPY_DESTINATION"])
group=os.environ["RBL_RUNTIME_COPY_GROUP"]
inventory=json.loads(os.environ["RBL_RUNTIME_COPY_INVENTORY"])
if (inventory.get("format")!=os.environ["RBL_RUNTIME_FORMAT"] or
        inventory.get("dockerignore_sha256")!=os.environ["RBL_DOCKERIGNORE_HASH"]):
    raise SystemExit("runtime-copy-inventory-invalid")
groups=inventory.get("payload_groups")
if not isinstance(groups,dict): raise SystemExit("runtime-copy-groups-invalid")
selected_payloads=[] if not group else groups.get(group)
if not isinstance(selected_payloads,list): raise SystemExit("runtime-copy-group-invalid")
if not os.path.isdir(source) or os.path.islink(source) or not os.path.isdir(destination) or os.path.islink(destination):
    raise SystemExit("runtime-copy-root-invalid")
def sha(path):
    digest=hashlib.sha256()
    with open(path,"rb") as handle:
        for chunk in iter(lambda:handle.read(1024*1024),b""): digest.update(chunk)
    return digest.hexdigest()
def under(root,path):
    return os.path.commonpath((root,os.path.abspath(path)))==root
def selected_path(root,rel):
    path=os.path.join(root,rel)
    if not under(root,path): raise SystemExit("runtime-copy-path-escape")
    return path
def verify(entry):
    path=selected_path(source,entry["path"])
    try: info=os.lstat(path)
    except FileNotFoundError: raise SystemExit("runtime-copy-source-missing")
    mode=format(stat.S_IMODE(info.st_mode),"04o")
    if mode!=entry["mode"]: raise SystemExit("runtime-copy-source-mode-changed")
    if entry["kind"]=="directory":
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or entry["sha256"] is not None:
            raise SystemExit("runtime-copy-source-directory-invalid")
    elif entry["kind"]=="file":
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or sha(path)!=entry["sha256"]:
            raise SystemExit("runtime-copy-source-file-invalid")
    else: raise SystemExit("runtime-copy-entry-kind-invalid")
    return path,info
payloads=[]
for payload in selected_payloads:
    if not isinstance(payload,dict) or set(payload)!={"entries","image","source","tree_sha256"}:
        raise SystemExit("runtime-copy-payload-invalid")
    entries=payload["entries"]
    if not isinstance(entries,list) or not entries: raise SystemExit("runtime-copy-entries-invalid")
    directories=[entry for entry in entries if entry.get("kind")=="directory"]
    files=[entry for entry in entries if entry.get("kind")=="file"]
    for entry in sorted(directories,key=lambda value:(value["path"].count("/"),value["path"])):
        src,info=verify(entry); dst=selected_path(destination,entry["path"])
        if os.path.lexists(dst):
            current=os.lstat(dst)
            if stat.S_ISLNK(current.st_mode) or not stat.S_ISDIR(current.st_mode):
                raise SystemExit("runtime-copy-destination-conflict")
        else: os.makedirs(dst,exist_ok=False)
        os.chmod(dst,stat.S_IMODE(info.st_mode))
    for entry in sorted(files,key=lambda value:value["path"]):
        src,before=verify(entry); dst=selected_path(destination,entry["path"])
        os.makedirs(os.path.dirname(dst),exist_ok=True)
        if os.path.lexists(dst): raise SystemExit("runtime-copy-destination-conflict")
        shutil.copyfile(src,dst)
        os.chmod(dst,stat.S_IMODE(before.st_mode))
        os.utime(dst,ns=(before.st_atime_ns,before.st_mtime_ns))
        _src,after=verify(entry)
        if ((before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=
                (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns) or
                sha(dst)!=entry["sha256"] or
                format(stat.S_IMODE(os.lstat(dst).st_mode),"04o")!=entry["mode"]):
            raise SystemExit("runtime-copy-source-changed")
    for entry in sorted(directories,key=lambda value:(-value["path"].count("/"),value["path"])):
        src,info=verify(entry); dst=selected_path(destination,entry["path"])
        os.chmod(dst,stat.S_IMODE(info.st_mode)); os.utime(dst,ns=(info.st_atime_ns,info.st_mtime_ns))
    payloads.append({"source":payload["source"],"image":payload["image"],
                     "tree_sha256":payload["tree_sha256"]})
print(json.dumps(payloads,sort_keys=True,separators=(",",":")))
PY
}

# Compare an actual bundle payload tree with the selected source inventory.
# Expected paths come from Git, but actual payload roots are walked in full so
# no unexpected regular file, directory, symlink or special entry is filtered.
rbl_runtime_payload_verify_copy() {
  rbl_runtime_verify_bundle=$1
  rbl_runtime_verify_group=$2
  rbl_runtime_verify_inventory=$3
  RBL_RUNTIME_VERIFY_BUNDLE=$rbl_runtime_verify_bundle \
  RBL_RUNTIME_VERIFY_GROUP=$rbl_runtime_verify_group \
  RBL_RUNTIME_VERIFY_INVENTORY=$rbl_runtime_verify_inventory \
  RBL_RUNTIME_FORMAT=$RBL_RUNTIME_INVENTORY_FORMAT \
  RBL_DOCKERIGNORE_HASH=$RBL_DOCKERIGNORE_SHA256 python3 - <<'PY'
import hashlib,json,os,stat

bundle=os.path.abspath(os.environ["RBL_RUNTIME_VERIFY_BUNDLE"])
group=os.environ["RBL_RUNTIME_VERIFY_GROUP"]
inventory=json.loads(os.environ["RBL_RUNTIME_VERIFY_INVENTORY"])
if (inventory.get("format")!=os.environ["RBL_RUNTIME_FORMAT"] or
        inventory.get("dockerignore_sha256")!=os.environ["RBL_DOCKERIGNORE_HASH"]):
    raise SystemExit("runtime-verify-inventory-invalid")
groups=inventory.get("payload_groups")
if not isinstance(groups,dict): raise SystemExit("runtime-verify-groups-invalid")
payloads=[] if not group else groups.get(group)
if not isinstance(payloads,list): raise SystemExit("runtime-verify-group-invalid")
if not os.path.isdir(bundle) or os.path.islink(bundle): raise SystemExit("runtime-verify-bundle-invalid")
def sha(path):
    digest=hashlib.sha256()
    with open(path,"rb") as handle:
        for chunk in iter(lambda:handle.read(1024*1024),b""): digest.update(chunk)
    return digest.hexdigest()
def path(rel):
    candidate=os.path.abspath(os.path.join(bundle,rel))
    if os.path.commonpath((bundle,candidate))!=bundle: raise SystemExit("runtime-verify-path-escape")
    return candidate
expected={}
payload_roots=set()
for payload in payloads:
    if not isinstance(payload,dict) or set(payload)!={"entries","image","source","tree_sha256"}:
        raise SystemExit("runtime-verify-payload-invalid")
    payload_roots.add(payload["source"].split("/",1)[0])
    for entry in payload["entries"]:
        old=expected.get(entry["path"])
        if old is not None and old!=entry: raise SystemExit("runtime-verify-entry-conflict")
        expected[entry["path"]]=entry
        parent=os.path.dirname(entry["path"])
        while parent and parent!=".":
            expected.setdefault(parent,{"kind":"ancestor","mode":None,"path":parent,"sha256":None})
            parent=os.path.dirname(parent)
for root in sorted(payload_roots):
    root_path=path(root)
    try: root_info=os.lstat(root_path)
    except FileNotFoundError: raise SystemExit("runtime-verify-payload-missing")
    if stat.S_ISLNK(root_info.st_mode) or not stat.S_ISDIR(root_info.st_mode):
        raise SystemExit("runtime-verify-root-invalid")
    for current,dirs,files in os.walk(root_path,topdown=True,followlinks=False):
        dirs.sort(); files.sort()
        current_rel=os.path.relpath(current,bundle).replace(os.sep,"/")
        if current_rel not in expected: raise SystemExit("runtime-verify-extra-entry")
        for name in dirs:
            candidate=os.path.join(current,name); rel=os.path.relpath(candidate,bundle).replace(os.sep,"/")
            info=os.lstat(candidate)
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                raise SystemExit("runtime-verify-directory-invalid")
            if rel not in expected: raise SystemExit("runtime-verify-extra-entry")
        for name in files:
            candidate=os.path.join(current,name); rel=os.path.relpath(candidate,bundle).replace(os.sep,"/")
            info=os.lstat(candidate)
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                raise SystemExit("runtime-verify-file-invalid")
            if rel not in expected: raise SystemExit("runtime-verify-extra-entry")
for rel,entry in sorted(expected.items()):
    candidate=path(rel)
    try: info=os.lstat(candidate)
    except FileNotFoundError: raise SystemExit("runtime-verify-entry-missing")
    if entry["kind"] in ("directory","ancestor"):
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise SystemExit("runtime-verify-directory-invalid")
        if entry["kind"]=="directory" and format(stat.S_IMODE(info.st_mode),"04o")!=entry["mode"]:
            raise SystemExit("runtime-verify-mode-mismatch")
    elif entry["kind"]=="file":
        if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or
                format(stat.S_IMODE(info.st_mode),"04o")!=entry["mode"] or sha(candidate)!=entry["sha256"]):
            raise SystemExit("runtime-verify-file-mismatch")
    else: raise SystemExit("runtime-verify-kind-invalid")
def digest(candidate,rel):
    info=os.lstat(candidate)
    if stat.S_ISLNK(info.st_mode): raise SystemExit("runtime-verify-symlink")
    if stat.S_ISDIR(info.st_mode):
        rows=[f"d\t{stat.S_IMODE(info.st_mode):04o}\t{rel}\t-\n".encode()]
        for child in sorted(os.listdir(candidate)):
            rows+=digest(os.path.join(candidate,child),rel+"/"+child)
        return rows
    if not stat.S_ISREG(info.st_mode): raise SystemExit("runtime-verify-special")
    return [f"f\t{stat.S_IMODE(info.st_mode):04o}\t{rel}\t{sha(candidate)}\n".encode()]
result=[]
for payload in payloads:
    actual=hashlib.sha256(b"".join(digest(path(payload["source"]),payload["source"]))).hexdigest()
    if actual!=payload["tree_sha256"]: raise SystemExit("runtime-verify-tree-mismatch")
    result.append({"source":payload["source"],"image":payload["image"],"tree_sha256":actual})
print(json.dumps(result,sort_keys=True,separators=(",",":")))
PY
}

rbl_hash_source() {
  rbl_source=$1
  rbl_layout=$2
  if [ "$#" -ge 3 ]; then rbl_use_git=$3; else rbl_use_git=0; fi
  python3 - "$rbl_source" "$rbl_layout" "$rbl_use_git" <<'PY'
import hashlib, json, os, stat, subprocess, sys
root, layout_path, use_git = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3] == "1"
def pairs(items):
    value = {}
    for key, item in items:
        if key in value: raise ValueError("duplicate-json-key")
        value[key] = item
    return value
layout = json.load(open(layout_path, encoding="utf-8"), object_pairs_hook=pairs)
inventory = layout["source_inventory"]
specs = inventory["root_files"] + inventory["package_dirs"] + inventory["external_compile_inputs"]
selected = set()
def reject_rel(rel):
    if (not rel or rel.startswith("/") or os.path.normpath(rel) != rel or
            rel == "." or rel.startswith("../")):
        raise SystemExit("source-path-invalid")
    if (rel == ".git" or rel.startswith(".git/") or rel == ".env" or
            rel.startswith(".env/") or rel == ".cargo" or rel.startswith(".cargo/")):
        raise SystemExit("forbidden-source-entry")
def tracked(spec):
    if use_git:
        proc = subprocess.run(
            ["git", "-c", "safe.directory=" + root, "-C", root, "ls-files", "-z", "--", spec],
            check=True, stdout=subprocess.PIPE)
        paths = [item.decode("utf-8") for item in proc.stdout.split(b"\0") if item]
    else:
        base = os.path.join(root, spec)
        paths = []
        if os.path.isfile(base) and not os.path.islink(base):
            paths = [spec]
        elif os.path.isdir(base) and not os.path.islink(base):
            for current, dirs, files in os.walk(base, topdown=True, followlinks=False):
                dirs.sort(); files.sort()
                for name in files:
                    paths.append(os.path.relpath(os.path.join(current, name), root))
                for name in dirs:
                    if os.path.islink(os.path.join(current, name)):
                        raise SystemExit("source-directory-symlink")
        else:
            raise SystemExit("source-entry-missing")
    if not paths: raise SystemExit("source-entry-untracked-or-empty")
    return paths
for spec in specs:
    reject_rel(spec)
    for rel in tracked(spec):
        reject_rel(rel)
        selected.add(rel)
for rel in list(selected):
    parent = os.path.dirname(rel)
    while parent and parent != ".":
        selected.add(parent)
        parent = os.path.dirname(parent)
records = []
for rel in sorted(selected):
    path = os.path.join(root, rel)
    info = os.lstat(path)
    mode = stat.S_IMODE(info.st_mode)
    if stat.S_ISLNK(info.st_mode): raise SystemExit("source-symlink")
    if stat.S_ISDIR(info.st_mode):
        records.append(f"d\t{mode:04o}\t{rel}\t-\n".encode())
    elif stat.S_ISREG(info.st_mode):
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        records.append(f"f\t{mode:04o}\t{rel}\t{digest.hexdigest()}\n".encode())
    else:
        raise SystemExit("source-special-file")
print(hashlib.sha256(b"".join(records)).hexdigest())
PY
}

# P is deliberately per-package rather than a coarse source-tree hash.  It
# records the package tree and only that package's frozen external compile
# inputs, including type/mode/content and declared-path presence but never
# mtime.  The host walks Git-tracked inputs; the copied compiler context has
# no Git metadata and is remeasured from its exact validated filesystem tree.
rbl_package_hashes() {
  rbl_source=$1
  rbl_layout=$2
  if [ "$#" -ge 3 ]; then rbl_use_git=$3; else rbl_use_git=0; fi
  python3 - "$rbl_source" "$rbl_layout" "$rbl_use_git" <<'PY'
import hashlib, json, os, stat, subprocess, sys
root=os.path.abspath(sys.argv[1])
layout_path=os.path.abspath(sys.argv[2])
use_git=sys.argv[3] == "1"
def pairs(items):
    value={}
    for key,item in items:
        if key in value: raise ValueError("duplicate-json-key")
        value[key]=item
    return value
def reject(value): raise ValueError("non-finite-json-number")
layout=json.load(open(layout_path,encoding="utf-8",newline=""),object_pairs_hook=pairs,parse_constant=reject)
packages=layout.get("packages")
if not isinstance(packages,dict): raise SystemExit("package-layout-missing")
def relative(value):
    if (not isinstance(value,str) or not value or value.startswith("/") or "\\" in value or
            os.path.normpath(value)!=value or value=="." or value.startswith("../") or
            "/../" in value or value.endswith("/..") or value==".git" or value.startswith(".git/")):
        raise SystemExit("package-input-path-invalid")
    return value
def tracked(spec):
    spec=relative(spec)
    base=os.path.join(root,spec)
    if not os.path.lexists(base): raise SystemExit("package-input-missing")
    info=os.lstat(base)
    if stat.S_ISLNK(info.st_mode) or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        raise SystemExit("package-input-special")
    if use_git:
        proc=subprocess.run(["git","-c","safe.directory="+root,"-C",root,"ls-files","-z","--",spec],
                            check=True,stdout=subprocess.PIPE)
        values=[item.decode("utf-8") for item in proc.stdout.split(b"\0") if item]
        if not values: raise SystemExit("package-input-untracked-or-empty")
        for value in values:
            relative(value)
        return values
    if stat.S_ISREG(info.st_mode): return [spec]
    values=[]
    for current,dirs,files in os.walk(base,topdown=True,followlinks=False):
        dirs.sort(); files.sort()
        for name in dirs:
            path=os.path.join(current,name)
            if os.path.islink(path): raise SystemExit("package-directory-symlink")
        for name in files:
            path=os.path.join(current,name)
            if os.path.islink(path): raise SystemExit("package-file-symlink")
            if not os.path.isfile(path): raise SystemExit("package-file-special")
            values.append(os.path.relpath(path,root))
    if not values: raise SystemExit("package-input-empty")
    return values
def record_path(rel,domain,records):
    rel=relative(rel)
    path=os.path.join(root,rel)
    info=os.lstat(path)
    mode=stat.S_IMODE(info.st_mode)
    if stat.S_ISLNK(info.st_mode): raise SystemExit("package-entry-symlink")
    if stat.S_ISDIR(info.st_mode):
        records.append(f"{domain}\td\t{mode:04o}\t{rel}\t-\n".encode())
    elif stat.S_ISREG(info.st_mode):
        digest=hashlib.sha256()
        with open(path,"rb") as handle:
            for chunk in iter(lambda:handle.read(1024*1024),b""): digest.update(chunk)
        records.append(f"{domain}\tf\t{mode:04o}\t{rel}\t{digest.hexdigest()}\n".encode())
    else: raise SystemExit("package-entry-special")
def selected_records(spec,domain):
    values=set(tracked(spec))
    values.add(relative(spec))
    for rel in list(values):
        parent=os.path.dirname(rel)
        limit=relative(spec)
        while parent and parent != ".":
            values.add(parent)
            if parent == limit: break
            parent=os.path.dirname(parent)
    records=[]
    for rel in sorted(values): record_path(rel,domain,records)
    return records
result={}
for name in sorted(packages):
    record=packages[name]
    if not isinstance(record,dict): raise SystemExit("package-record-invalid")
    rows=[]
    rows += selected_records(record["path"],"package")
    for external in record["external_compile_inputs"]:
        rows += selected_records(external,"external")
    # Several declared files share parent directories.  A parent mode is one
    # physical input record, not a duplicate requirement; layout bytes already
    # bind the declared input list through K/H.
    material=(f"lagrange-build-layout-p-v1\t{name}\n".encode()+b"".join(sorted(set(rows))))
    result[name]=hashlib.sha256(material).hexdigest()
print(json.dumps(result,sort_keys=True,separators=(",",":")))
PY
}

rbl_tree_hash() {
  rbl_tree=$1
  python3 - "$rbl_tree" <<'PY'
import hashlib, os, stat, sys
root = os.path.abspath(sys.argv[1])
if not os.path.isdir(root) or os.path.islink(root): raise SystemExit("tree-root-invalid")
records = []
for current, dirs, files in os.walk(root, topdown=True, followlinks=False):
    dirs.sort(); files.sort()
    kept = []
    for name in dirs:
        path = os.path.join(current, name); info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise SystemExit("tree-directory-invalid")
        kept.append(name)
        records.append(f"d\t{stat.S_IMODE(info.st_mode):04o}\t{os.path.relpath(path, root)}\t-\n".encode())
    dirs[:] = kept
    for name in files:
        path = os.path.join(current, name); info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise SystemExit("tree-file-invalid")
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        records.append(f"f\t{stat.S_IMODE(info.st_mode):04o}\t{os.path.relpath(path, root)}\t{digest.hexdigest()}\n".encode())
records.sort()
print(hashlib.sha256(b"".join(records)).hexdigest())
PY
}

rbl_recipe_json() {
  rbl_recipe=$1
  rbl_layout=$2
  python3 - "$rbl_layout" "$rbl_recipe" <<'PY'
import json, sys
value = json.load(open(sys.argv[1], encoding="utf-8"))
recipe = value["recipes"].get(sys.argv[2])
if recipe is None: raise SystemExit("unknown-recipe")
print(json.dumps(recipe, sort_keys=True, separators=(",", ":")))
PY
}

rbl_recipe_hash() {
  rbl_root_path=$1
  rbl_recipe=$2
  rbl_layout=$3
  rbl_dockerfile=$rbl_root_path/$(python3 - "$rbl_layout" "$rbl_recipe" <<'PY'
import json, sys
value = json.load(open(sys.argv[1], encoding="utf-8"))
print(value["recipes"][sys.argv[2]]["dockerfile"])
PY
)
  rbl_recipe_json_value=$(rbl_recipe_json "$rbl_recipe" "$rbl_layout") || return 1
  RBL_RECIPE_JSON=$rbl_recipe_json_value RBL_RECIPE_DOCKERFILE=$rbl_dockerfile python3 - <<'PY'
import hashlib, os
digest = hashlib.sha256()
with open(os.environ["RBL_RECIPE_DOCKERFILE"], "rb") as handle:
    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
        digest.update(chunk)
digest.update(b"\n")
digest.update(os.environ["RBL_RECIPE_JSON"].encode("utf-8"))
print(digest.hexdigest())
PY
}

rbl_validate_native_identity() {
  rbl_identity_path=$1
  [ -f "$rbl_identity_path" ] && [ ! -L "$rbl_identity_path" ] ||
    {
      rbl_die 'native identity is not a regular file'
      return 1
    }
  RBL_NATIVE_IDENTITY=$rbl_identity_path python3 - <<'PY'
import json, os, re, stat
path=os.path.abspath(os.environ["RBL_NATIVE_IDENTITY"])
info=os.lstat(path)
if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600:
    raise SystemExit("native-identity-permission-invalid")
def pairs(items):
    value={}
    for key,item in items:
        if key in value: raise ValueError("duplicate-json-key")
        value[key]=item
    return value
def reject(value): raise ValueError("non-finite-json-number")
value=json.load(open(path,encoding="utf-8",newline=""),object_pairs_hook=pairs,parse_constant=reject)
expected={"format","target_platform","host_triple","rustc_vv","cargo_version",
          "apk_info_vv","apk_installed_packages","native_packages","compiler_env"}
if not isinstance(value,dict) or set(value) != expected:
    raise SystemExit("native-identity-schema-invalid")
if value["format"] != "lagrange-build-layout-native-v3" or value["target_platform"] != "linux/amd64":
    raise SystemExit("native-identity-binding-invalid")
rustc=value["rustc_vv"]
if not isinstance(rustc,str) or not rustc.endswith("\n"):
    raise SystemExit("native-rustc-output-invalid")
hosts=re.findall(r"^host:\s*(\S+)\s*$",rustc,re.MULTILINE)
if hosts != ["x86_64-unknown-linux-musl"]:
    raise SystemExit("native-host-triple-invalid")
if value["host_triple"] != hosts[0]:
    raise SystemExit("native-host-binding-invalid")
if not isinstance(value["cargo_version"],str) or not re.fullmatch(r"cargo \S+ \([^\n]+\)",value["cargo_version"]):
    raise SystemExit("native-cargo-version-invalid")
if not isinstance(value["apk_info_vv"],str) or not value["apk_info_vv"]:
    raise SystemExit("native-apk-inventory-invalid")
packages=value["native_packages"]
fixed=["build-base","musl-dev","openssl-dev","pkgconf","postgresql-dev"]
if packages != fixed:
    raise SystemExit("native-package-set-invalid")
inventory=value["apk_installed_packages"]
if not isinstance(inventory,list) or not inventory:
    raise SystemExit("native-apk-packages-invalid")
normalized=[]
names=set()
provide_aliases=set()
primary_name=re.compile(r"[A-Za-z0-9][A-Za-z0-9._+\-]*")
provided_name=re.compile(r"[A-Za-z0-9,\[\]:/][A-Za-z0-9._+,\[\]:/\-]*")
apk_version=re.compile(r"[0-9]+(?:\.[0-9]+)*[a-z]?(?:_(?:alpha|beta|pre|rc|cvs|svn|git|hg|p)[0-9]*)*(?:~[0-9a-f]+)?(?:-r[0-9]+)?")
def exact(value,pattern,label):
    if not isinstance(value,str) or pattern.fullmatch(value) is None:
        raise SystemExit(label)
    return value
def provide_alias(value):
    if not isinstance(value,str):
        raise SystemExit("native-apk-provides-invalid")
    if value.count("=")>1:
        raise SystemExit("native-apk-provides-invalid")
    if "=" in value:
        alias,version=value.split("=",1)
        if provided_name.fullmatch(alias) is None or apk_version.fullmatch(version) is None:
            raise SystemExit("native-apk-provides-invalid")
        return alias
    return exact(value,provided_name,"native-apk-provides-invalid")
for record in inventory:
    if not isinstance(record,dict) or set(record)!={"name","version","provides","status"}:
        raise SystemExit("native-apk-package-schema-invalid")
    name=exact(record["name"],primary_name,"native-apk-package-name-invalid")
    version=exact(record["version"],apk_version,"native-apk-package-version-invalid")
    if record["status"] != ["installed"]:
        raise SystemExit("native-apk-package-status-invalid")
    provides=record["provides"]
    if not isinstance(provides,list):
        raise SystemExit("native-apk-provides-invalid")
    if name in names:
        raise SystemExit("native-apk-package-duplicate")
    names.add(name)
    local_tokens=set()
    local_aliases=set()
    for provided in provides:
        alias=provide_alias(provided)
        if provided in local_tokens or alias in local_aliases:
            raise SystemExit("native-apk-provides-duplicate")
        local_tokens.add(provided)
        local_aliases.add(alias)
        provide_aliases.add(alias)
    normalized.append({"name":name,"version":version,"provides":sorted(provides),
                       "status":["installed"]})
normalized.sort(key=lambda record:record["name"])
if inventory != normalized:
    raise SystemExit("native-apk-inventory-not-normalized")
for package in fixed:
    if package not in names and package not in provide_aliases:
        raise SystemExit("native-package-inventory-missing")
if value["compiler_env"] != {"CARGO_BUILD_JOBS":"2","CARGO_TARGET_DIR":"/cargo-target","RUSTFLAGS":"<unset>"}:
    raise SystemExit("native-compiler-env-invalid")
PY
}

rbl_compare_native_identity() {
  rbl_expected_native=$1
  rbl_current_native=$2
  cmp -s -- "$rbl_expected_native" "$rbl_current_native" || {
    rbl_die 'native identity changed after COPY under /build'
    return 1
  }
}

rbl_k_hash() {
  rbl_root_path=$1
  rbl_recipe=$2
  rbl_layout=$3
  rbl_common_dockerfile=$rbl_root_path/deploy/build/Dockerfile.rust-artifacts
  rbl_native_identity=$RELEASE_BUILD_LAYOUT_STATE_ROOT/native-identity.json
  [ -f "$rbl_common_dockerfile" ] && [ ! -L "$rbl_common_dockerfile" ] || return 1
  if [ -f "$rbl_native_identity" ] && [ ! -L "$rbl_native_identity" ]; then
    rbl_validate_native_identity "$rbl_native_identity" || return 1
  fi
  RBL_ROOT=$rbl_root_path RBL_LAYOUT=$rbl_layout RBL_DOCKERFILE=$rbl_common_dockerfile \
  RBL_NATIVE_IDENTITY=$rbl_native_identity RBL_LAYOUT_HASH=$RELEASE_BUILD_LAYOUT_CONFIG_SHA256 \
  RBL_HELPER_HASH=$RELEASE_BUILD_LAYOUT_HELPER_SHA256 python3 - <<'PY'
import hashlib, json, os, stat
root=os.path.abspath(os.environ["RBL_ROOT"])
layout=json.load(open(os.environ["RBL_LAYOUT"],encoding="utf-8"))
dockerfile=os.path.abspath(os.environ["RBL_DOCKERFILE"])
records={}
for rel in ["Cargo.toml","Cargo.lock","rust-toolchain.toml"]:
    path=os.path.join(root,rel); info=os.lstat(path)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode): raise SystemExit("k-input-missing")
    records[rel]={"mode":format(stat.S_IMODE(info.st_mode),"04o"),"sha256":hashlib.sha256(open(path,"rb").read()).hexdigest()}
for rel in layout["source_inventory"]["package_dirs"]:
    path=os.path.join(root,rel,"Cargo.toml")
    if os.path.isfile(path) and not os.path.islink(path):
        info=os.lstat(path)
        records[rel+"/Cargo.toml"]={"mode":format(stat.S_IMODE(info.st_mode),"04o"),"sha256":hashlib.sha256(open(path,"rb").read()).hexdigest()}
value={
  "format":"lagrange-build-layout-k-v2","platform":layout["platform"],
  "builder":{key:layout["builder"][key] for key in ("rust_image","host_triple","target_dir","workdir","profile","jobs","features","rustflags","native_packages","build_python")},
  "manifest_inputs":records,
  "common_artifact_dockerfile_sha256":hashlib.sha256(open(dockerfile,"rb").read()).hexdigest(),
  "helper_sha256":os.environ["RBL_HELPER_HASH"],"layout_schema_sha256":os.environ["RBL_LAYOUT_HASH"],
  "paths":{"workdir":"/build","target_dir":"/cargo-target"},
  "compiler_env":{"CARGO_BUILD_JOBS":"2","CARGO_TARGET_DIR":"/cargo-target","RUSTFLAGS":"<unset>"},"guard_version":"common-1"
}
identity=os.environ["RBL_NATIVE_IDENTITY"]
if os.path.isfile(identity) and not os.path.islink(identity):
    info=os.lstat(identity)
    if stat.S_IMODE(info.st_mode)!=0o600 or info.st_uid!=os.geteuid(): raise SystemExit("native-identity-permission-invalid")
    raw=open(identity,"rb").read()
    native=json.loads(raw.decode("utf-8"))
    if native.get("format")!="lagrange-build-layout-native-v3" or native.get("target_platform")!="linux/amd64" or native.get("host_triple")!="x86_64-unknown-linux-musl":
        raise SystemExit("native-identity-contract-invalid")
    if native.get("compiler_env") != value["compiler_env"]: raise SystemExit("native-identity-env-invalid")
    value["native_identity_sha256"]=hashlib.sha256(raw).hexdigest()
else:
    value["native_identity_sha256"]="P0-pending"
print(hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest())
PY
}

rbl_service_record() {
  rbl_service=$1
  rbl_layout=$2
  python3 - "$rbl_layout" "$rbl_service" <<'PY'
import json, sys
value = json.load(open(sys.argv[1], encoding="utf-8"))
record = value["services"].get(sys.argv[2])
if record is None: raise SystemExit("unknown-service")
print(json.dumps(record, sort_keys=True, separators=(",", ":")))
PY
}

rbl_recipe_for_service() {
  rbl_service_record "$1" "$2" | python3 -c 'import json,sys; print(json.load(sys.stdin)["recipe"] or "NONE")'
}

rbl_assert_root_commit() {
  rbl_root_path=$1
  rbl_commit=$2
  rbl_commit_ok "$rbl_commit" || {
    rbl_die 'commit is not exact lowercase 40-hex'
    return 1
  }
  rbl_head=$(git -c "safe.directory=$rbl_root_path" -C "$rbl_root_path" \
    rev-parse --verify 'HEAD^{commit}' 2>/dev/null) ||
    {
      rbl_die 'source root is not a Git worktree with a commit'
      return 1
    }
  [ "$rbl_head" = "$rbl_commit" ] || {
    rbl_die 'commit does not match source root HEAD'
    return 1
  }
  rbl_clean_worktree "$rbl_root_path" || return 1
}

release_build_layout_plan() {
  rbl_commit=$1
  rbl_root_path=$(rbl_root) || {
    rbl_die 'cannot resolve source root'
    return 1
  }
  rbl_assert_root_commit "$rbl_root_path" "$rbl_commit" || return 1
  rbl_layout=$rbl_root_path/deploy/build/release-build-layout.json
  rbl_validate_layout "$rbl_layout" || return 1
  rbl_runtime_inventory=$(rbl_runtime_payload_inventory "$rbl_root_path" "$rbl_layout") || return 1
  rbl_runtime_inventory_hash=$(printf '%s\n' "$rbl_runtime_inventory" | sha256sum | awk '{print $1}') || return 1
  rbl_source_hash=$(rbl_hash_source "$rbl_root_path" "$rbl_layout" 1) || return 1
  rbl_helper_hash=$(rbl_sha256_file "$(rbl_helper_path)") || return 1
  rbl_layout_hash=$(rbl_sha256_file "$rbl_layout") || return 1
  rbl_resource_policy=$rbl_root_path/scripts/ops/lib/build-resource-policy.py
  [ -f "$rbl_resource_policy" ] && [ ! -L "$rbl_resource_policy" ] || {
    rbl_die 'build resource policy module is missing or symlinked'
    return 1
  }
  rbl_resource_policy_hash=$(rbl_sha256_file "$rbl_resource_policy") || return 1
  printf 'RELEASE_BUILD_LAYOUT_PLAN format=%s layout=common platform=%s\n' "$RBL_FORMAT" "$RBL_PLATFORM"
  printf '  source_root=%s commit=%s source_input_sha256=%s\n' "$rbl_root_path" "$rbl_commit" "$rbl_source_hash"
  printf '  helper_sha256=%s layout_sha256=%s resource_policy_sha256=%s cache_namespace=product\n' \
    "$rbl_helper_hash" "$rbl_layout_hash" "$rbl_resource_policy_hash"
  printf '  runtime_payload_inventory_sha256=%s dockerignore_sha256=%s\n' \
    "$rbl_runtime_inventory_hash" "$RBL_DOCKERIGNORE_SHA256"
  printf '%s\n' '  producer_order=D1:api-server,D6:collectors[3+3+2+2],D2:job-queue,D3:owner-beta,D4:owner-equity-v2,D5:backtest,D7:paper,D8:owner-beta-simulation-runner'
  printf '%s\n' '  consumer_batches=B1[db-role-bootstrap,db-migrate,api-server],B2[web,research-worker,recommendation-runner],B3[candidate-runner,owner-beta-runner,owner-equity-v2-runner],B4[nt-backtest-worker-1,nt-backtest-worker-2],B5[paper-scheduler,owner-beta-simulation-runner]'
  printf '%s\n' '  gate_order=prepare,native,producer-after-each-bin,collector-3+3+2+2,consumer-B1+B2+B3+B4+B5,final-bytes'
  printf '%s\n' 'PLAN_ONLY: no Docker, state mutation, archive save, container lifecycle, provider call, or product binary execution'
}

rbl_private_dir() {
  rbl_dir=$1
  if [ -e "$rbl_dir" ] || [ -L "$rbl_dir" ]; then
    [ -d "$rbl_dir" ] && [ ! -L "$rbl_dir" ] || {
      rbl_die "private path is not a directory: $rbl_dir"
      return 1
    }
    [ "$(stat -c '%u:%a' -- "$rbl_dir")" = "$(id -u):700" ] ||
      {
        rbl_die "private directory ownership/mode is unsafe: $rbl_dir"
        return 1
      }
  else
    mkdir -m 0700 -- "$rbl_dir" || {
      rbl_die "cannot create private directory: $rbl_dir"
      return 1
    }
    [ "$(stat -c '%u:%a' -- "$rbl_dir")" = "$(id -u):700" ] ||
      {
        rbl_die "new private directory ownership/mode is unsafe: $rbl_dir"
        return 1
      }
  fi
}

release_build_layout_lock() {
  if [ "${RELEASE_BUILD_LAYOUT_LOCK_HELD:-0}" = 1 ]; then
    rbl_uid=$(id -u)
    rbl_expected_lock=$RBL_LOCK_PREFIX-$rbl_uid
    rbl_lock_dir=${RELEASE_BUILD_LAYOUT_LOCK_DIR:-}
    [ "$rbl_lock_dir" = "$rbl_expected_lock" ] ||
      {
        rbl_die 'inherited lock directory is not the canonical uid path'
        return 1
      }
    python3 - "$rbl_expected_lock" <<'PY'
import fcntl, os, stat, sys
path = sys.argv[1]
info = os.lstat(path)
fdinfo = os.fstat(9)
fd_path = os.readlink("/proc/self/fd/9")
if (not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode) or
        os.path.abspath(fd_path) != os.path.abspath(path) or
        (info.st_dev, info.st_ino) != (fdinfo.st_dev, fdinfo.st_ino) or
        info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700):
    raise SystemExit("held-lock-identity-invalid")
try:
    fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    raise SystemExit("held-lock-not-owned")
PY
    return $?
  fi
  rbl_uid=$(id -u)
  rbl_lock_dir=$RBL_LOCK_PREFIX-$rbl_uid
  rbl_new_lock=0
  if [ -e "$rbl_lock_dir" ] || [ -L "$rbl_lock_dir" ]; then
    [ -d "$rbl_lock_dir" ] && [ ! -L "$rbl_lock_dir" ] || {
      rbl_die 'whole-build lock path is not a directory'
      return 1
    }
    [ "$(stat -c '%u:%a' -- "$rbl_lock_dir")" = "$rbl_uid:700" ] ||
      {
        rbl_die 'whole-build lock ownership/mode is unsafe'
        return 1
      }
  else
    mkdir -m 0700 -- "$rbl_lock_dir" || {
      rbl_die 'cannot create whole-build lock directory'
      return 1
    }
    rbl_new_lock=1
  fi
  [ "$(stat -c '%u:%a' -- "$rbl_lock_dir")" = "$rbl_uid:700" ] ||
    {
      rbl_die 'whole-build lock ownership/mode is unsafe'
      return 1
    }
  exec 9<"$rbl_lock_dir" || {
    rbl_die 'cannot open whole-build lock directory'
    return 1
  }
  flock -n 9 || {
    rbl_die 'another build layout invocation owns the whole-build lock'
    return 1
  }
  RELEASE_BUILD_LAYOUT_LOCK_HELD=1
  RELEASE_BUILD_LAYOUT_LOCK_DIR=$rbl_lock_dir
  export RELEASE_BUILD_LAYOUT_LOCK_HELD RELEASE_BUILD_LAYOUT_LOCK_DIR
}

release_build_layout_init() {
  [ "${RELEASE_BUILD_LAYOUT_INITIALIZED:-0}" != 1 ] || {
    rbl_die 'layout state is already initialized in this shell'
    return 1
  }
  [ "$#" -eq 4 ] || [ "$#" -eq 5 ] || {
    rbl_die 'layout init needs source root, commit, state root, cache namespace, and optional execution mode'
    return 1
  }
  rbl_source_root=$1
  rbl_commit=$2
  rbl_state_root=$3
  rbl_namespace=$4
  rbl_execution_mode=${5:-production}
  case "$rbl_execution_mode" in
    production) ;;
    hosted)
      [ "$rbl_namespace" = product ] || {
        rbl_die 'hosted execution must retain the product cache namespace'
        return 1
      }
      ;;
    *) rbl_die 'layout execution mode is invalid'; return 1 ;;
  esac
  rbl_abs_path_ok "$rbl_source_root" || {
    rbl_die 'source root is not canonical absolute'
    return 1
  }
  rbl_abs_path_ok "$rbl_state_root" || {
    rbl_die 'state root is not canonical absolute'
    return 1
  }
  rbl_assert_root_commit "$rbl_source_root" "$rbl_commit" || return 1
  rbl_namespace_ok "$rbl_namespace" || {
    rbl_die 'cache namespace is invalid'
    return 1
  }
  case "$rbl_state_root" in
    "$rbl_source_root"|"$rbl_source_root"/*)
      rbl_die 'state root must be outside source root'
      return 1
      ;;
  esac
  rbl_layout=$rbl_source_root/deploy/build/release-build-layout.json
  rbl_validate_layout "$rbl_layout" || return 1
  # Validate every runtime group before the whole-build lock, state mutation,
  # native setup or producer compilation. Later consumers independently
  # rederive this inventory and must match this initialized binding.
  rbl_runtime_inventory=$(rbl_runtime_payload_inventory "$rbl_source_root" "$rbl_layout") || return 1
  rbl_runtime_inventory_hash=$(printf '%s\n' "$rbl_runtime_inventory" | sha256sum | awk '{print $1}') || return 1
  rbl_drained_attestation_binding=
  if [ -n "${RELEASE_BUILD_DRAINED_READERS_ATTESTATION:-}" ]; then
    rbl_drained_attestation_binding=$(rbl_drained_readers_attestation_binding \
      "$RELEASE_BUILD_DRAINED_READERS_ATTESTATION" "$rbl_commit") || {
      rbl_die 'drained-readers attestation is invalid'
      return 1
    }
  fi
  # The descriptor is held before any state directory is created or mutated.
  release_build_layout_lock || return 1
  # The official CLI derives state as <manifest-parent>/.lagrange-build-state/<commit>.
  # Create and validate that one private container only after the whole-run
  # lock is held; benchmark-supplied state roots retain their existing parent
  # contract and are not broadened by this product-specific path.
  rbl_state_parent=$(dirname -- "$rbl_state_root")
  if [ "$(basename -- "$rbl_state_parent")" = .lagrange-build-state ]; then
    rbl_private_dir "$rbl_state_parent" || return 1
  fi
  rbl_private_dir "$rbl_state_root" || return 1
  for rbl_child in contexts producers bundles images verification gates logs overrides; do
    rbl_private_dir "$rbl_state_root/$rbl_child" || return 1
  done
  rbl_source_hash=$(rbl_hash_source "$rbl_source_root" "$rbl_layout" 1) || return 1
  rbl_helper_hash=$(rbl_sha256_file "$rbl_source_root/scripts/ops/lib/release-build-layout.sh") || return 1
  rbl_layout_hash=$(rbl_sha256_file "$rbl_layout") || return 1
  rbl_resource_policy=$rbl_source_root/scripts/ops/lib/build-resource-policy.py
  [ -f "$rbl_resource_policy" ] && [ ! -L "$rbl_resource_policy" ] || {
    rbl_die 'build resource policy module is missing or symlinked'
    return 1
  }
  rbl_resource_policy_hash=$(rbl_sha256_file "$rbl_resource_policy") || return 1
  rbl_hosted_policy_hash=
  if [ "$rbl_execution_mode" = hosted ]; then
    rbl_hosted_policy=$rbl_source_root/scripts/ops/lib/hosted-release-build-policy.py
    [ -f "$rbl_hosted_policy" ] && [ ! -L "$rbl_hosted_policy" ] || {
      rbl_die 'hosted release build policy is missing or symlinked'
      return 1
    }
    rbl_hosted_policy_hash=$(rbl_sha256_file "$rbl_hosted_policy") || return 1
  fi
  rbl_run_path=$rbl_state_root/run.json
  RBL_RUN_PATH=$rbl_run_path RBL_SOURCE_ROOT=$rbl_source_root RBL_COMMIT=$rbl_commit \
  RBL_STATE_ROOT=$rbl_state_root RBL_NAMESPACE=$rbl_namespace RBL_SOURCE_HASH=$rbl_source_hash \
  RBL_EXECUTION_MODE=$rbl_execution_mode \
  RBL_HELPER_HASH=$rbl_helper_hash RBL_LAYOUT_HASH=$rbl_layout_hash \
  RBL_RESOURCE_POLICY_HASH=$rbl_resource_policy_hash \
  RBL_HOSTED_POLICY_SHA256=$rbl_hosted_policy_hash \
  RBL_RUNTIME_INVENTORY_HASH=$rbl_runtime_inventory_hash \
  RBL_DRAINED_ATTESTATION_BINDING=$rbl_drained_attestation_binding python3 - <<'PY' || return 1
import json, os, stat, time
path = os.environ["RBL_RUN_PATH"]
drained_binding = os.environ.get("RBL_DRAINED_ATTESTATION_BINDING", "")
drained_value = json.loads(drained_binding) if drained_binding else None
value = {
  "format":"lagrange-build-layout-run-v1",
  "source_root":os.environ["RBL_SOURCE_ROOT"],
  "source_commit":os.environ["RBL_COMMIT"],
  "state_root":os.environ["RBL_STATE_ROOT"],
  "cache_namespace":os.environ["RBL_NAMESPACE"],
  "source_input_sha256":os.environ["RBL_SOURCE_HASH"],
  "runtime_payload_inventory_sha256":os.environ["RBL_RUNTIME_INVENTORY_HASH"],
  "helper_sha256":os.environ["RBL_HELPER_HASH"],
  "layout_sha256":os.environ["RBL_LAYOUT_HASH"],
  "resource_policy_sha256":os.environ["RBL_RESOURCE_POLICY_HASH"],
  "guard_version":"common-1",
  "platform":"linux/amd64",
  "created_at_unix_ns":time.time_ns(),
  "gate_inputs":{
    "systemd_unit":os.environ.get("RELEASE_BUILD_SYSTEMD_UNIT",""),
    "systemd_manager":os.environ.get("RELEASE_BUILD_SYSTEMD_MANAGER","system"),
    "health_units":os.environ.get("RELEASE_BUILD_HEALTH_UNITS",""),
    "health_containers":os.environ.get("RELEASE_BUILD_HEALTH_CONTAINERS",""),
    "research_exception":os.environ.get("RELEASE_BUILD_RESEARCH_EXCEPTION",""),
    "drained_readers_attestation":drained_value
  }
}
if os.environ["RBL_EXECUTION_MODE"] == "hosted":
    value["execution_mode"] = "hosted"
    value["hosted_policy_sha256"] = os.environ["RBL_HOSTED_POLICY_SHA256"]
encoded = (json.dumps(value, sort_keys=True, separators=(",",":")) + "\n").encode()
if os.path.lexists(path):
    info = os.lstat(path)
    if (not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or
            stat.S_IMODE(info.st_mode) != 0o600 or info.st_uid != os.geteuid()):
        raise SystemExit("run-record-unsafe")
    current = json.loads(open(path, "rb").read().decode())
    compare_keys=["format","source_root","source_commit","state_root","cache_namespace",
                "source_input_sha256","runtime_payload_inventory_sha256",
                "helper_sha256","layout_sha256","resource_policy_sha256","guard_version",
                "platform","gate_inputs"]
    if os.environ["RBL_EXECUTION_MODE"] == "hosted":
        compare_keys.append("execution_mode")
        compare_keys.append("hosted_policy_sha256")
    for key in compare_keys:
        if current.get(key) != value[key]:
            raise SystemExit("run-binding-changed")
else:
    fd = os.open(path, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(encoded); handle.flush(); os.fsync(handle.fileno())
PY
  RELEASE_BUILD_LAYOUT_INITIALIZED=1
  RELEASE_BUILD_LAYOUT_SOURCE_ROOT=$rbl_source_root
  RELEASE_BUILD_LAYOUT_COMMIT=$rbl_commit
  RELEASE_BUILD_LAYOUT_STATE_ROOT=$rbl_state_root
  RELEASE_BUILD_LAYOUT_CACHE_NAMESPACE=$rbl_namespace
  RELEASE_BUILD_LAYOUT_EXECUTION_MODE=$rbl_execution_mode
  RELEASE_BUILD_LAYOUT_SOURCE_INPUT_SHA256=$rbl_source_hash
  RELEASE_BUILD_LAYOUT_HELPER_SHA256=$rbl_helper_hash
  RELEASE_BUILD_LAYOUT_CONFIG_SHA256=$rbl_layout_hash
  RELEASE_BUILD_LAYOUT_RESOURCE_POLICY_SHA256=$rbl_resource_policy_hash
  RELEASE_BUILD_LAYOUT_RUNTIME_INVENTORY_SHA256=$rbl_runtime_inventory_hash
  export RELEASE_BUILD_LAYOUT_INITIALIZED RELEASE_BUILD_LAYOUT_SOURCE_ROOT RELEASE_BUILD_LAYOUT_COMMIT
  export RELEASE_BUILD_LAYOUT_STATE_ROOT RELEASE_BUILD_LAYOUT_CACHE_NAMESPACE
  export RELEASE_BUILD_LAYOUT_EXECUTION_MODE
  export RELEASE_BUILD_LAYOUT_SOURCE_INPUT_SHA256 RELEASE_BUILD_LAYOUT_HELPER_SHA256
  export RELEASE_BUILD_LAYOUT_CONFIG_SHA256 RELEASE_BUILD_LAYOUT_RESOURCE_POLICY_SHA256
  export RELEASE_BUILD_LAYOUT_RUNTIME_INVENTORY_SHA256
  RELEASE_BUILD_LAYOUT_HOSTED_POLICY_SHA256=$rbl_hosted_policy_hash
  export RELEASE_BUILD_LAYOUT_HOSTED_POLICY_SHA256
}

rbl_make_context() {
  rbl_recipe=$1
  rbl_state_root=$2
  rbl_layout=$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json
  rbl_context_base=$rbl_state_root/contexts
  rbl_recipe_hash_value=$(rbl_recipe_hash "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT" "$rbl_recipe" "$rbl_layout") || return 1
  rbl_k_hash_value=$(rbl_k_hash "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT" "$rbl_recipe" "$rbl_layout") || return 1
  rbl_package_hashes_value=$(rbl_package_hashes "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT" "$rbl_layout" 1) || return 1
  # K is the compatibility identity of the one common producer.  Namespace
  # qualifies the mounts independently; recipe identity remains in H/request.
  rbl_cache_key=$rbl_k_hash_value
  rbl_partial=$rbl_context_base/.partial-context-$rbl_recipe-$$
  rbl_private_dir "$rbl_partial" || return 1
  RBL_SOURCE_ROOT=$RELEASE_BUILD_LAYOUT_SOURCE_ROOT RBL_LAYOUT=$rbl_layout RBL_PARTIAL=$rbl_partial \
  RBL_NATIVE_IDENTITY=$rbl_state_root/native-identity.json \
  RBL_RECIPE=$rbl_recipe RBL_COMMIT=$RELEASE_BUILD_LAYOUT_COMMIT RBL_SOURCE_HASH=$RELEASE_BUILD_LAYOUT_SOURCE_INPUT_SHA256 \
  RBL_RECIPE_HASH=$rbl_recipe_hash_value RBL_CACHE_KEY=$rbl_cache_key \
  RBL_HELPER_HASH=$RELEASE_BUILD_LAYOUT_HELPER_SHA256 RBL_LAYOUT_HASH=$RELEASE_BUILD_LAYOUT_CONFIG_SHA256 \
  RBL_NAMESPACE=$RELEASE_BUILD_LAYOUT_CACHE_NAMESPACE RBL_K_HASH=$rbl_k_hash_value \
  RBL_PACKAGE_HASHES=$rbl_package_hashes_value python3 - <<'PY' || return 1
import hashlib, json, os, shutil, stat, subprocess, sys
source = os.path.abspath(os.environ["RBL_SOURCE_ROOT"])
layout_path = os.path.abspath(os.environ["RBL_LAYOUT"])
partial = os.path.abspath(os.environ["RBL_PARTIAL"])
layout = json.load(open(layout_path, encoding="utf-8"))
inventory = layout["source_inventory"]
package_hashes = json.loads(os.environ["RBL_PACKAGE_HASHES"])
if set(package_hashes) != set(layout["packages"]) or any(
        not isinstance(value,str) or len(value)!=64 for value in package_hashes.values()):
    raise SystemExit("context-package-hashes-invalid")
def tracked(spec):
    out = subprocess.run(
        ["git","-c","safe.directory="+source,"-C",source,"ls-files","-z","--",spec],
        check=True, stdout=subprocess.PIPE).stdout
    values = [item.decode("utf-8") for item in out.split(b"\0") if item]
    if not values: raise SystemExit("context-input-untracked-or-empty")
    return values
selected = set()
for spec in inventory["root_files"] + inventory["package_dirs"] + inventory["external_compile_inputs"]:
    for rel in tracked(spec):
        selected.add(rel)
        parent = os.path.dirname(rel)
        while parent and parent != ".":
            selected.add(parent)
            parent = os.path.dirname(parent)
def copy_entry(rel):
    src = os.path.join(source, rel)
    dst = os.path.join(partial, rel)
    info = os.lstat(src)
    if stat.S_ISLNK(info.st_mode) or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        raise SystemExit("context-special-or-symlink")
    if stat.S_ISDIR(info.st_mode):
        os.makedirs(dst, exist_ok=True)
        os.chmod(dst, stat.S_IMODE(info.st_mode))
        os.utime(dst, ns=(info.st_atime_ns, info.st_mtime_ns), follow_symlinks=False)
    else:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst, follow_symlinks=False)
        os.chmod(dst, stat.S_IMODE(info.st_mode))
        os.utime(dst, ns=(info.st_atime_ns, info.st_mtime_ns), follow_symlinks=False)
for rel in sorted(selected, key=lambda x:(x.count("/"), x)):
    copy_entry(rel)
release_dir = os.path.join(partial, ".release-build")
os.makedirs(release_dir, mode=0o700)
helper = os.path.join(source, "scripts/ops/lib/release-build-layout.sh")
config = layout_path
shutil.copyfile(helper, os.path.join(release_dir, "release-build-layout.sh"))
shutil.copyfile(config, os.path.join(release_dir, "release-build-layout.json"))
os.chmod(os.path.join(release_dir, "release-build-layout.sh"), 0o755)
os.chmod(os.path.join(release_dir, "release-build-layout.json"), 0o644)
# P0 may create the first context without a measured native identity.  A
# compiler context is assembled only after that identity exists, and carries
# the exact bytes that the derived stage must remeasure before Cargo.
native_identity=os.environ["RBL_NATIVE_IDENTITY"]
if os.path.lexists(native_identity):
    info=os.lstat(native_identity)
    if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or
            stat.S_IMODE(info.st_mode)!=0o600 or info.st_uid!=os.geteuid()):
        raise SystemExit("context-native-identity-invalid")
    shutil.copyfile(native_identity, os.path.join(release_dir, "expected-native-identity.json"))
    os.chmod(os.path.join(release_dir, "expected-native-identity.json"), 0o600)
recipe = layout["recipes"][os.environ["RBL_RECIPE"]]
payloads = layout["runtime_payloads"].get(recipe.get("runtime_payload",""), [])
def closure(name, visiting=None, result=None):
    if visiting is None: visiting=set()
    if result is None: result=set()
    if name in visiting: raise SystemExit("package-graph-cycle")
    if name in result: return result
    visiting.add(name)
    for dependency in layout["packages"][name]["local_dependencies"]:
        closure(dependency, visiting, result)
    visiting.remove(name); result.add(name)
    return result
transitive = [recipe["package"]] + sorted(closure(recipe["package"]) - {recipe["package"]})
features = recipe.get("features", [])
resolution_argv = ["cargo","build","--locked","--release","--package",recipe["package"]]
if features:
    resolution_argv.extend(["--features", ",".join(features)])
resolution_argv.append("--bin")
resolution_inputs = {
  "argv":resolution_argv,
  "default_features":True,
  "locked":True,
  "message_format":"json-render-diagnostics",
  "verbose":True
}
compile_env={
  "CARGO_BUILD_JOBS":"2",
  "CARGO_TARGET_DIR":"/cargo-target",
  "RUSTFLAGS":"<unset>",
  "LAGRANGE_CODE_COMMIT":(os.environ["RBL_COMMIT"] if recipe["compile_commit"] == "present" else "<unset>")
}
if os.environ["RBL_RECIPE"]=="D8":
    compile_env.update({
      "R4_SIMULATION_BUILD_GIT_COMMIT":os.environ["RBL_COMMIT"],
      "R4_SIMULATION_BUILD_TOOLCHAIN":"1.97.1",
      "R4_SIMULATION_BUILD_TARGET":"x86_64-unknown-linux-musl",
      "R4_SIMULATION_BUILD_PROFILE":"release",
      "R4_SIMULATION_BUILD_ORIGIN":"official-release-v1",
      "R4_SIMULATION_BUILD_SOURCE_INPUT_SHA256":os.environ["RBL_SOURCE_HASH"],
      "R4_SIMULATION_BUILD_RECIPE_SHA256":os.environ["RBL_RECIPE_HASH"],
    })
request = {
  "format":"lagrange-rust-artifact-request-v1",
  "recipe":os.environ["RBL_RECIPE"],
  "package":recipe["package"],
  "bins":recipe["bins"],
  "compile_commit":recipe["compile_commit"],
  "source_commit":os.environ["RBL_COMMIT"],
  "platform":"linux/amd64",
  "host_triple":"x86_64-unknown-linux-musl",
  "profile":"release",
  "features":features,
  "compile_env":compile_env,
  "clean_packages":recipe["clean_packages"],
  "package_hashes":package_hashes,
  "transitive_package_hashes":[{"package":name,"p_sha256":package_hashes[name]} for name in transitive],
  "resolution_inputs":resolution_inputs,
  "input_sha256":os.environ["RBL_SOURCE_HASH"],
  "recipe_sha256":os.environ["RBL_RECIPE_HASH"],
  "k_sha256":os.environ["RBL_K_HASH"],
  "cache_key":os.environ["RBL_CACHE_KEY"],
  "helper_sha256":os.environ["RBL_HELPER_HASH"],
  "layout_sha256":os.environ["RBL_LAYOUT_HASH"],
  "guard_version":"common-1",
  "cache_namespace":os.environ["RBL_NAMESPACE"],
  "payloads":[{"source":item["source"],"image":item["image"]} for item in payloads]
}
h_material={
  "format":"lagrange-build-layout-h-v1",
  "k_sha256":request["k_sha256"],
  "package":request["package"],
  "bins":request["bins"],
  "recipe":request["recipe"],
  "recipe_sha256":request["recipe_sha256"],
  "transitive_package_hashes":request["transitive_package_hashes"],
  "resolution_inputs":request["resolution_inputs"],
  "compile_env":request["compile_env"],
  "features":request["features"],
  "profile":request["profile"],
  "platform":request["platform"],
  "host_triple":request["host_triple"]
}
request["h_sha256"]=hashlib.sha256(json.dumps(h_material,sort_keys=True,separators=(",",":")).encode("utf-8")).hexdigest()
with open(os.path.join(release_dir, "request.json"), "w", encoding="utf-8", newline="\n") as handle:
    handle.write(json.dumps(request, sort_keys=True, separators=(",",":")) + "\n")
os.chmod(os.path.join(release_dir, "request.json"), 0o600)
PY
  rbl_validate_feature_contract request "$rbl_layout" "$rbl_partial/.release-build/request.json" || return 1
  rbl_transport_hash=$(rbl_tree_hash "$rbl_partial") || return 1
  rbl_context=$rbl_context_base/context-$rbl_transport_hash
  if [ -e "$rbl_context" ] || [ -L "$rbl_context" ]; then
    [ -d "$rbl_context" ] && [ ! -L "$rbl_context" ] || {
      rbl_die 'content-addressed context is not a directory'
      return 1
    }
    [ "$(rbl_tree_hash "$rbl_context")" = "$rbl_transport_hash" ] || {
      rbl_die 'context digest collision or mutation'
      return 1
    }
    rm -rf -- "$rbl_partial"
  else
    mv -- "$rbl_partial" "$rbl_context" || return 1
  fi
  printf '%s\n' "$rbl_context"
}

rbl_request_value() {
  rbl_request=$1
  rbl_key=$2
  python3 - "$rbl_request" "$rbl_key" <<'PY'
import json, sys
value=json.load(open(sys.argv[1], encoding="utf-8"))
item=value.get(sys.argv[2])
if item is None: raise SystemExit("request-field-missing")
if isinstance(item, (dict,list)): print(json.dumps(item,sort_keys=True,separators=(",",":")))
else: print(item)
PY
}

rbl_verify_producer() {
  rbl_dir=$1
  rbl_recipe=$2
  rbl_bin=$3
  rbl_request=$4
  [ -d "$rbl_dir" ] && [ ! -L "$rbl_dir" ] || return 1
  rbl_feature_layout=$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json
  rbl_validate_feature_contract artifact "$rbl_feature_layout" "$rbl_request" \
    "$rbl_dir/artifact.json" || return 1
  RBL_PRODUCER=$rbl_dir RBL_RECIPE=$rbl_recipe RBL_BIN=$rbl_bin RBL_REQUEST=$rbl_request \
  python3 - <<'PY'
import hashlib, json, os, re, stat
directory=os.path.abspath(os.environ["RBL_PRODUCER"])
request=json.load(open(os.environ["RBL_REQUEST"],encoding="utf-8"))
bin_name=os.environ["RBL_BIN"]
allowed={"artifact.json","COMPLETE","bin","cargo.jsonl","cargo.stderr","cargo-summary.json","timing.json"}
# Observation custody only; these snapshots never replace the verifier below.
def observation_snapshot(path):
    info=os.lstat(path)
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or info.st_nlink!=1:
        raise ValueError("unsafe observation original")
    return [info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns,
            info.st_uid,stat.S_IMODE(info.st_mode),info.st_nlink]
observation_paths={name:os.path.join(directory,name) for name in allowed if name!="bin"}
observation_paths["binary"]=os.path.join(directory,"bin",bin_name)
observation_paths["request"]=os.environ["RBL_REQUEST"]
try:
    observation_before={name:observation_snapshot(path) for name,path in observation_paths.items()}
except Exception:
    observation_before=None
def regular(path):
    try: info=os.lstat(path)
    except OSError: return False
    return stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
def directory_ok(path):
    try: info=os.lstat(path)
    except OSError: return False
    return stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
if not directory_ok(directory) or set(os.listdir(directory)) != allowed:
    raise SystemExit("producer-layout-invalid")
for name in ("artifact.json","COMPLETE","cargo.jsonl","cargo.stderr","cargo-summary.json","timing.json"):
    if not regular(os.path.join(directory,name)): raise SystemExit("producer-evidence-missing")
if request.get("recipe")=="D8":
    if any(stat.S_IMODE(os.lstat(os.path.join(directory,name)).st_mode)!=0o644
           for name in ("artifact.json","COMPLETE")):
        raise SystemExit("producer-d8-receipt-mode-invalid")
bindir=os.path.join(directory,"bin")
if not directory_ok(bindir) or set(os.listdir(bindir)) != {bin_name}: raise SystemExit("producer-bin-layout-invalid")
binary=os.path.join(bindir,bin_name)
if not regular(binary) or stat.S_IMODE(os.stat(binary).st_mode) != 0o755: raise SystemExit("producer-binary-mode-invalid")
def pairs(items):
    value={}
    for key,item in items:
        if key in value: raise ValueError("duplicate-json-key")
        value[key]=item
    return value
def reject(v): raise ValueError("non-finite-json-number")
record=json.load(open(os.path.join(directory,"artifact.json"),encoding="utf-8",newline=""),
                 object_pairs_hook=pairs,parse_constant=reject)
artifact_raw=open(os.path.join(directory,"artifact.json"),"rb").read()
if artifact_raw != (json.dumps(record,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8"):
    raise SystemExit("artifact-json-not-canonical")
required={"binary_mode","binary_sha256","bin","cache_key","cargo_success","compile_env","features",
          "format","h_sha256","host_triple","input_sha256","package","platform","profile","recipe_sha256",
          "source_commit"}
if set(record) != required: raise SystemExit("artifact-json-keys-invalid")
expected={
  "format":"lagrange-rust-artifact-v1","source_commit":request["source_commit"],
  "package":request["package"],"bin":bin_name,"platform":"linux/amd64",
  "host_triple":"x86_64-unknown-linux-musl","profile":"release","features":request["features"],
  "compile_env":request["compile_env"],"cache_key":request["cache_key"],
  "input_sha256":request["input_sha256"],"recipe_sha256":request["recipe_sha256"],
  "h_sha256":request["h_sha256"],"cargo_success":True,"binary_mode":"0755"
}
for key,value in expected.items():
    if record.get(key) != value: raise SystemExit("artifact-field-mismatch-"+key)
if not re.fullmatch(r"[0-9a-f]{64}",record["binary_sha256"]): raise SystemExit("binary-hash-invalid")
digest=hashlib.sha256()
with open(binary,"rb") as handle:
    for chunk in iter(lambda:handle.read(1024*1024),b""): digest.update(chunk)
if digest.hexdigest()!=record["binary_sha256"]: raise SystemExit("binary-hash-mismatch")
raw=open(os.path.join(directory,"artifact.json"),"rb").read()
if open(os.path.join(directory,"COMPLETE"),"rb").read() != (hashlib.sha256(raw).hexdigest()+"\n").encode():
    raise SystemExit("complete-mismatch")
summary_raw=open(os.path.join(directory,"cargo-summary.json"),"rb").read()
summary=json.loads(summary_raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=reject)
if summary_raw != (json.dumps(summary,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8"):
    raise SystemExit("cargo-summary-not-canonical")
if set(summary) != {"format","cargo_success","observed_bin","package","fresh_count","compiling_count","executable","cargo_ms"} or \
        summary.get("format") != "lagrange-cargo-summary-v1" or summary.get("cargo_success") is not True or \
        summary.get("observed_bin") != bin_name or summary.get("package") != request["package"] or \
        summary.get("executable") != "/cargo-target/release/"+bin_name or \
        type(summary.get("fresh_count")) is not int or summary["fresh_count"] < 0 or \
        type(summary.get("compiling_count")) is not int or summary["compiling_count"] < 0 or \
        type(summary.get("cargo_ms")) is not int or summary["cargo_ms"] < 0:
    raise SystemExit("cargo-summary-invalid")
timing_raw=open(os.path.join(directory,"timing.json"),"rb").read()
timing=json.loads(timing_raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=reject)
if timing_raw != (json.dumps(timing,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8"):
    raise SystemExit("timing-json-not-canonical")
if set(timing) != {"format","cargo_ms"} or timing.get("format") != "lagrange-cargo-timing-v1" or \
        type(timing.get("cargo_ms")) is not int or timing["cargo_ms"] < 0:
    raise SystemExit("timing-invalid")
seen_target=False
for raw in open(os.path.join(directory,"cargo.jsonl"),encoding="utf-8"):
    if not raw.strip(): continue
    try: event=json.loads(raw)
    except (ValueError,json.JSONDecodeError): raise SystemExit("cargo-json-invalid")
    if event.get("reason") == "compiler-artifact" and (event.get("target") or {}).get("name") == bin_name:
        if event.get("executable") != "/cargo-target/release/"+bin_name: raise SystemExit("cargo-json-executable-invalid")
        seen_target=True
if not seen_target or not __import__("re").search(r"(?:^|\s)(?:Fresh|Compiling)\s",open(os.path.join(directory,"cargo.stderr"),encoding="utf-8").read()):
    raise SystemExit("cargo-evidence-invalid")
# Private helper wire, after all existing verification. No new receipt fields.
try:
    if os.environ.get("PAPER_STATE_ROOT") and observation_before is not None:
        after={name:observation_snapshot(path) for name,path in observation_paths.items()}
        request_raw=open(os.environ["RBL_REQUEST"],"rb").read(65537)
        if (after==observation_before and after=={name:observation_snapshot(path) for name,path in observation_paths.items()} and len(request_raw)<=65536 and
                request_raw==(json.dumps(request,sort_keys=True,separators=(",",":"))+"\n").encode()):
            value={"request_sha256":hashlib.sha256(request_raw).hexdigest(),"files":after}
            print("RBL_PRODUCER_ORIGINALS|"+json.dumps(value,sort_keys=True,separators=(",",":")),file=__import__("sys").stderr)
except Exception:
    pass
PY
}

rbl_capture_attempt_marker() {
  case "${1-}" in
    producer-D[1-7]-[a-z0-9][a-z0-9_-]*|producer-D8-owner-beta-simulation-runner) : ;;
    *) return 0 ;;
  esac
  case "${2-}" in
    SHELL_VALIDATE|PYTHON_SETUP|HISTORY_VALIDATE|PRIOR_ARCHIVE|ACTIVE_LOG_OPEN|\
    CHILD_PENDING|CHILD_RETURNED|CHILD_SPAWN_ERROR|LOG_SYNC|COMPLETED_ARCHIVE|\
    COMPLETED_RECEIPT|COMPLETE) : ;;
    *) return 0 ;;
  esac
  case "${3-}" in
    UNKNOWN|SPAWN_ERROR|0|[1-9]|[1-9][0-9]|1[0-9][0-9]|2[0-4][0-9]|25[0-5]|\
    -[1-9]|-[1-9][0-9]|-1[0-9][0-9]|-2[0-4][0-9]|-25[0-5]) : ;;
    *) return 0 ;;
  esac
  [ -n "${PAPER_STATE_ROOT:-}" ] || return 0
  [ -f "$PAPER_STATE_ROOT/logs/helper-server.stderr.log" ] || return 0
  printf 'RBL_CAPTURE_ATTEMPT|%s|%s\n' "$2" "$3" >&2 || :
  return 0
}

rbl_capture_attempt_log() {
  rbl_capture_attempt_marker "${3-}" SHELL_VALIDATE UNKNOWN || :
  rbl_attempt_state=$1
  rbl_attempt_log=$2
  rbl_attempt_label=$3
  shift 3
  [ "$#" -gt 0 ] || {
    rbl_die 'attempt log capture needs a command'
    return 1
  }
  rbl_abs_path_ok "$rbl_attempt_state" || {
    rbl_die 'attempt log state root is not canonical'
    return 1
  }
  case "$rbl_attempt_label" in
    native-identity|producer-D[1-7]-[a-z0-9][a-z0-9_-]*|producer-D8-owner-beta-simulation-runner) : ;;
    *)
      rbl_die 'attempt log label is not canonical'
      return 1
      ;;
  esac
  rbl_attempt_expected=$rbl_attempt_state/logs/$rbl_attempt_label.log
  [ "$rbl_attempt_log" = "$rbl_attempt_expected" ] || {
    rbl_die 'attempt log path does not match its label'
    return 1
  }
  rbl_private_dir "$rbl_attempt_state/logs" || return 1
  rbl_attempt_history=$rbl_attempt_state/logs/attempt-history
  rbl_private_dir "$rbl_attempt_history" || return 1
  rbl_attempt_history=$rbl_attempt_history/$rbl_attempt_label
  rbl_private_dir "$rbl_attempt_history" || return 1
  rbl_private_dir "$rbl_attempt_history/objects" || return 1
  rbl_private_dir "$rbl_attempt_history/receipts" || return 1
  RBL_ATTEMPT_LOG=$rbl_attempt_log RBL_ATTEMPT_HISTORY=$rbl_attempt_history \
  RBL_ATTEMPT_LABEL=$rbl_attempt_label python3 - "$@" <<'PY'
import hashlib, json, os, re, stat, subprocess, sys, tempfile, time

active=os.environ["RBL_ATTEMPT_LOG"]
history=os.environ["RBL_ATTEMPT_HISTORY"]
label=os.environ["RBL_ATTEMPT_LABEL"]
argv=sys.argv[1:]
objects=os.path.join(history,"objects")
receipts=os.path.join(history,"receipts")
capture_phases=("SHELL_VALIDATE","PYTHON_SETUP","HISTORY_VALIDATE","PRIOR_ARCHIVE",
                "ACTIVE_LOG_OPEN","CHILD_PENDING","CHILD_RETURNED","CHILD_SPAWN_ERROR",
                "LOG_SYNC","COMPLETED_ARCHIVE","COMPLETED_RECEIPT","COMPLETE")
child_failure_codes=frozenset((
    "archive-format-invalid",
    "batch-shape-invalid",
    "builder-binary-invalid",
    "builder-commit-env-mismatch",
    "builder-compile-env-value-invalid",
    "builder-contract-invalid",
    "builder-feature-contract-invalid",
    "builder-h-binding-invalid",
    "builder-package-cycle",
    "builder-package-hash-invalid",
    "builder-package-set-invalid",
    "builder-path-contract-invalid",
    "builder-recipe-binding-invalid",
    "builder-request-format-invalid",
    "builder-request-hash-mismatch",
    "builder-request-target-mismatch",
    "builder-resolution-input-invalid",
    "builder-source-package-binding-invalid",
    "builder-transitive-p-invalid",
    "cargo-executable-mismatch",
    "cargo-json-invalid",
    "cargo-metadata-d4-target-invalid",
    "cargo-metadata-d8-target-invalid",
    "cargo-metadata-d8-target-source-invalid",
    "cargo-metadata-dependency-invalid",
    "cargo-metadata-dependency-kind-invalid",
    "cargo-metadata-initializer-alias-invalid",
    "cargo-metadata-local-graph-invalid",
    "cargo-metadata-member-path-invalid",
    "cargo-metadata-member-set-invalid",
    "cargo-metadata-package-invalid",
    "cargo-metadata-path-invalid",
    "cargo-metadata-runner-required-features-invalid",
    "cargo-metadata-shape-invalid",
    "cargo-metadata-targets-invalid",
    "cargo-target-event-missing",
    "cargo-verbose-evidence-missing",
    "consumer-batch-gates-invalid",
    "duplicate-json-key",
    "feature-artifact-arguments-invalid",
    "feature-artifact-binary-hash-invalid",
    "feature-artifact-binding-invalid",
    "feature-artifact-schema-invalid",
    "feature-bundle-arguments-invalid",
    "feature-bundle-binding-invalid",
    "feature-bundle-bins-invalid",
    "feature-bundle-schema-invalid",
    "feature-consumer-artifact-mismatch",
    "feature-contract-mode-invalid",
    "feature-d4-bins-invalid",
    "feature-d4-runtime-binaries-invalid",
    "feature-d7-recipe-invalid",
    "feature-d8-recipe-invalid",
    "feature-global-builder-invalid",
    "feature-layout-arguments-invalid",
    "feature-list-invalid",
    "feature-official-hash-invalid",
    "feature-recipe-invalid",
    "feature-recipe-set-invalid",
    "feature-recipe-unknown",
    "feature-recipes-invalid",
    "feature-request-arguments-invalid",
    "feature-request-compile-env-invalid",
    "feature-request-h-binding-invalid",
    "feature-request-hash-invalid",
    "feature-request-platform-invalid",
    "feature-request-recipe-mismatch",
    "feature-request-schema-invalid",
    "feature-request-selection-mismatch",
    "feature-resolution-input-mismatch",
    "feature-source-commit-invalid",
    "layout-keys-invalid",
    "layout-not-object",
    "layout-selection-invalid",
    "native-apk-inventory-invalid",
    "native-apk-inventory-not-normalized",
    "native-apk-package-duplicate",
    "native-apk-package-schema-invalid",
    "native-apk-package-status-invalid",
    "native-apk-packages-invalid",
    "native-apk-provides-duplicate",
    "native-apk-provides-invalid",
    "native-cargo-version-invalid",
    "native-compiler-env-invalid",
    "native-host-binding-invalid",
    "native-host-triple-invalid",
    "native-identity-binding-invalid",
    "native-identity-permission-invalid",
    "native-identity-schema-invalid",
    "native-package-contract-invalid",
    "native-package-inventory-missing",
    "native-package-set-invalid",
    "native-platform-invalid",
    "native-rustc-output-invalid",
    "native-tool-identity-invalid",
    "non-finite",
    "non-finite-json-number",
    "noncanonical-json",
    "nonproducer-recipe-invalid",
    "package-external-inventory-invalid",
    "package-graph-cycle",
    "package-inventory-keys-invalid",
    "package-inventory-paths-invalid",
    "package-record-invalid",
    "package-record-keys-invalid",
    "production-bin-count-invalid",
    "recipe-bin-duplicates",
    "recipe-compile-contract-invalid",
    "recipe-d7-closed-contract-invalid",
    "recipe-d8-closed-contract-invalid",
    "recipe-keys-invalid",
    "recipe-package-input-contract-invalid",
    "recipe-runtime-payload-contract-invalid",
    "recipe-set-invalid",
    "requested-executable-not-elf64-x86-64",
    "runtime-bin-contract-invalid",
    "runtime-payload-groups-invalid",
    "runtime-payload-simulation-contract-invalid",
    "service-d8-contract-invalid",
    "service-recipe-invalid",
    "service-record-invalid",
    "service-set-invalid",
    "source-inventory-invalid",
    "target-guard-binding-changed",
    "target-guard-not-pending",
    "target-guard-not-regular",
    "target-guard-package-graph-invalid",
    "target-guard-package-hash-invalid",
    "target-guard-package-set-invalid",
    "workspace-member-inventory-invalid",
))
child_failure_aliases={
    "builder helper hash does not match host-supplied binding": "builder-helper-hash-binding-invalid",
    "builder layout hash does not match request binding": "builder-layout-hash-binding-invalid",
    "builder request/tool files are missing": "builder-request-tools-missing",
    "builder target platform is not linux/amd64": "builder-target-platform-invalid",
    "empty Cargo clean package": "builder-empty-clean-package",
    "pinned Cargo metadata validation failed": "builder-pinned-cargo-metadata-failed",
    "requested Cargo executable is missing": "builder-executable-missing",
    "requested Cargo executable is not executable": "builder-executable-not-executable",
    "target guard produced an empty reverse clean closure": "builder-target-guard-empty-clean-closure",
    "target guard returned an unknown clean action": "builder-target-guard-action-invalid",
    "validated feature selection changed before Cargo": "builder-features-changed-before-cargo",
}
child_failure_public_codes=(child_failure_codes | frozenset(child_failure_aliases.values()) |
                             frozenset(("builder-cargo-build-failed",)))

def capture_marker(phase,child_status):
    if (phase not in capture_phases or
            not (label.startswith("producer-D") and
                 (len(label)>10 and label[10] in "1234567" or
                  label=="producer-D8-owner-beta-simulation-runner"))):
        return
    if child_status not in ("UNKNOWN","SPAWN_ERROR") and type(child_status) is not int:
        return
    if type(child_status) is int and not -255<=child_status<=255:
        return
    try:
        root=os.environ.get("PAPER_STATE_ROOT","")
        path=os.path.join(root,"logs","helper-server.stderr.log")
        if not root or not os.path.isabs(root) or os.path.realpath(path)!=path:
            return
        fd=sys.stderr.fileno()
        opened=os.fstat(fd)
        named=os.stat(path,follow_symlinks=False)
        if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink!=1 or
                opened.st_uid!=os.geteuid() or stat.S_IMODE(opened.st_mode)!=0o600 or
                (opened.st_dev,opened.st_ino)!=(named.st_dev,named.st_ino) or
                not stat.S_ISREG(named.st_mode) or named.st_nlink!=1 or
                named.st_uid!=os.geteuid() or stat.S_IMODE(named.st_mode)!=0o600):
            return
        line=("RBL_CAPTURE_ATTEMPT|%s|%s\n" % (phase,child_status)).encode("ascii")
        if os.write(fd,line)!=len(line):
            return
    except (OSError,ValueError,UnicodeError,AttributeError,TypeError):
        return

def capture_child_failure_marker(code,cargo_witness=None):
    if (type(code) is not str or (code not in child_failure_public_codes and code != "UNKNOWN")):
        return
    if not (label.startswith("producer-D") and
            (len(label)>10 and label[10] in "1234567" or
             label=="producer-D8-owner-beta-simulation-runner")):
        return
    try:
        root=os.environ.get("PAPER_STATE_ROOT","")
        path=os.path.join(root,"logs","helper-server.stderr.log")
        if not root or not os.path.isabs(root) or os.path.realpath(path)!=path:
            return
        fd=sys.stderr.fileno()
        opened=os.fstat(fd)
        named=os.stat(path,follow_symlinks=False)
        if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink!=1 or
                opened.st_uid!=os.geteuid() or stat.S_IMODE(opened.st_mode)!=0o600 or
                (opened.st_dev,opened.st_ino)!=(named.st_dev,named.st_ino) or
                not stat.S_ISREG(named.st_mode) or named.st_nlink!=1 or
                named.st_uid!=os.geteuid() or stat.S_IMODE(named.st_mode)!=0o600):
            return
        suffix=""
        if code=="builder-cargo-build-failed" and type(cargo_witness) is dict:
            wire=cargo_witness.get("wire")
            parts=label.split("-",2)
            if len(parts)==3 and cargo_failure_wire(wire,parts[1],parts[2]) is not None:
                suffix="RBL_CAPTURE_CARGO_FAILURE|"+wire+"\n"
        line=("RBL_CAPTURE_CHILD_FAILURE|%s\n%s" % (code,suffix)).encode("ascii")
        if os.write(fd,line)!=len(line):
            return
    except Exception:
        return

capture_marker("PYTHON_SETUP","UNKNOWN")

def private_directory(path):
    if (not path.startswith("/") or path.startswith("//") or os.path.normpath(path)!=path or
            os.path.realpath(path)!=path):
        raise ValueError("attempt-history-path-invalid")
    info=os.lstat(path)
    if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or
            info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o700):
        raise ValueError("attempt-history-directory-unsafe")

def checked_regular_fd(path, flags):
    before=os.lstat(path)
    if (stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode) or
            before.st_uid!=os.geteuid() or stat.S_IMODE(before.st_mode)!=0o600):
        raise ValueError("attempt-log-file-unsafe")
    fd=os.open(path,flags|getattr(os,"O_NOFOLLOW",0))
    opened=os.fstat(fd)
    if ((before.st_dev,before.st_ino)!=(opened.st_dev,opened.st_ino) or
            not stat.S_ISREG(opened.st_mode) or opened.st_uid!=os.geteuid() or
            stat.S_IMODE(opened.st_mode)!=0o600):
        os.close(fd)
        raise ValueError("attempt-log-file-raced")
    return fd,opened

def stable_digest(fd,expected):
    os.lseek(fd,0,os.SEEK_SET)
    digest=hashlib.sha256()
    size=0
    while True:
        chunk=os.read(fd,1024*1024)
        if not chunk:
            break
        digest.update(chunk)
        size+=len(chunk)
    after=os.fstat(fd)
    if ((expected.st_dev,expected.st_ino,expected.st_size,expected.st_mtime_ns,expected.st_ctime_ns)!=
            (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns) or
            size!=expected.st_size):
        raise ValueError("attempt-log-file-changed")
    return digest.hexdigest(),size

def copy_object(fd,source_info):
    digest,size=stable_digest(fd,source_info)
    object_path=os.path.join(objects,digest+".bytes")
    created=False
    try:
        object_fd=os.open(object_path,os.O_RDWR|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
    except FileExistsError:
        object_fd,object_info=checked_regular_fd(object_path,os.O_RDONLY)
        try:
            existing_digest,existing_size=stable_digest(object_fd,object_info)
        finally:
            os.close(object_fd)
        if existing_digest!=digest or existing_size!=size:
            raise ValueError("attempt-history-object-no-clobber")
    else:
        try:
            opened=os.fstat(object_fd)
            if (not stat.S_ISREG(opened.st_mode) or opened.st_uid!=os.geteuid() or
                    stat.S_IMODE(opened.st_mode)!=0o600):
                raise ValueError("attempt-history-object-unsafe")
            os.lseek(fd,0,os.SEEK_SET)
            remaining=size
            while remaining:
                chunk=os.read(fd,min(1024*1024,remaining))
                if not chunk:
                    raise ValueError("attempt-log-short-read")
                wrote=0
                while wrote<len(chunk):
                    count=os.write(object_fd,chunk[wrote:])
                    if count<=0:
                        raise OSError("attempt-history-short-write")
                    wrote+=count
                remaining-=len(chunk)
            os.fsync(object_fd)
            final_digest,final_size=stable_digest(object_fd,os.fstat(object_fd))
            if final_digest!=digest or final_size!=size:
                raise ValueError("attempt-history-object-mismatch")
            created=True
        except BaseException:
            try: os.unlink(object_path)
            except OSError: pass
            raise
        finally:
            os.close(object_fd)
    after=os.fstat(fd)
    if ((source_info.st_dev,source_info.st_ino,source_info.st_size,source_info.st_mtime_ns,source_info.st_ctime_ns)!=
            (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)):
        raise ValueError("attempt-log-file-changed")
    return digest,size,created

def cargo_failure_wire(value, recipe, bin_name):
    if type(recipe) is not str or type(bin_name) is not str or type(value) is not str or len(value)>512:
        return None
    parts=value.split("|")
    if len(parts)!=7 or parts[:2]!=[recipe,bin_name]:
        return None
    if bin_name not in {"D1":("api-server",),
                        "D7":("paper-runner","owner-beta-paper-ops-native"),
                        "D8":("owner-beta-simulation-runner",)}.get(recipe,()):
        return None
    status,code,path,line,column=parts[2:]
    if not re.fullmatch(r"[1-9][0-9]{0,2}",status) or int(status)>255:
        return None
    if [code,path,line,column]==["UNKNOWN","UNKNOWN","0","0"]:
        return value
    if (not re.fullmatch(r"E[0-9]{4}",code) or
            not re.fullmatch(r"(?:crates/(?:api-server|auth|data-go-client|domain|factor-engine|job-queue|kis-client|market-data|opendart-client|portfolio-model|r5-close-custody|result-model|risk-gateway|selector)|apps/api-server/auth|data-pipelines/collectors|tests/integration/migration-contract)/(?:[a-z0-9_/-]+/)?[a-z0-9_-]+\.rs",path) or
            "//" in path or len(path)>240 or
            not re.fullmatch(r"[1-9][0-9]{0,6}",line) or
            not re.fullmatch(r"[1-9][0-9]{0,5}",column)):
        return None
    return value

def completed_child_failure_code(fd,active_path,active_identity,completed_info,
                                 expected_digest,expected_size,child_status,attempt_label,cargo_witness=None):
    try:
        if (type(child_status) is not int or child_status==0 or
                not -255<=child_status<=255 or type(expected_size) is not int or
                expected_size<1 or expected_size>1048576 or
                type(expected_digest) is not str or
                not re.fullmatch(r"[0-9a-f]{64}",expected_digest)):
            return "UNKNOWN"
        if attempt_label=="producer-D8-owner-beta-simulation-runner":
            producer_bin="owner-beta-simulation-runner"
        else:
            label_match=re.fullmatch(r"producer-D[1-7]-([a-z0-9][a-z0-9_-]*)",attempt_label)
            if label_match is None:
                return "UNKNOWN"
            producer_bin=label_match.group(1)
        def snapshot(info):
            return (info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_nlink,
                    info.st_size,info.st_mtime_ns,info.st_ctime_ns)
        def safe(info):
            return (stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid() and
                    stat.S_IMODE(info.st_mode)==0o600 and info.st_nlink==1 and
                    (info.st_dev,info.st_ino)==active_identity and
                    info.st_size==expected_size)
        original=snapshot(completed_info)
        if (not safe(completed_info) or completed_info.st_size>1048576 or
                active_identity!=(completed_info.st_dev,completed_info.st_ino)):
            return "UNKNOWN"
        before=os.fstat(fd)
        named_before=os.stat(active_path,follow_symlinks=False)
        if (not safe(before) or not safe(named_before) or
                snapshot(before)!=original or snapshot(named_before)!=original):
            return "UNKNOWN"
        offset_before=os.lseek(fd,0,os.SEEK_CUR)
        chunks=[]
        offset=0
        remaining=expected_size
        while remaining:
            chunk=os.pread(fd,min(65536,remaining),offset)
            if not chunk:
                return "UNKNOWN"
            chunks.append(chunk)
            offset+=len(chunk)
            remaining-=len(chunk)
        data=b"".join(chunks)
        after=os.fstat(fd)
        named_after=os.stat(active_path,follow_symlinks=False)
        offset_after=os.lseek(fd,0,os.SEEK_CUR)
        if (len(data)!=expected_size or offset_after!=offset_before or
                not safe(after) or not safe(named_after) or
                snapshot(after)!=original or snapshot(named_after)!=original or
                hashlib.sha256(data).hexdigest()!=expected_digest):
            return "UNKNOWN"
        text=data.decode("utf-8",errors="strict")
        found=set()
        cargo_lines=[]
        for line in text.split("\n"):
            prefix=re.match(r"^#[0-9]+ [0-9]+(?:\.[0-9]+)? ",line)
            if prefix is not None:
                line=line[prefix.end():]
            if line.startswith("RBL_CARGO_FAILURE"):
                cargo_lines.append(line)
            code=None
            if line in child_failure_codes:
                code=line
            elif line.startswith("ValueError: "):
                candidate=line[len("ValueError: "):]
                if candidate in child_failure_codes:
                    code=candidate
            elif line.startswith("release-build-layout: "):
                message=line[len("release-build-layout: "):]
                if message in child_failure_aliases:
                    code=child_failure_aliases[message]
                elif message=="Cargo build failed for "+producer_bin:
                    code="builder-cargo-build-failed"
            if code is not None:
                found.add(code)
        result=next(iter(found)) if len(found)==1 else "UNKNOWN"
        if (result=="builder-cargo-build-failed" and type(cargo_witness) is dict and
                len(cargo_lines)==1 and cargo_lines[0].startswith("RBL_CARGO_FAILURE|")):
            recipe=attempt_label.split("-")[1]
            wire=cargo_failure_wire(cargo_lines[0][len("RBL_CARGO_FAILURE|"):],recipe,producer_bin)
            if wire is not None: cargo_witness["wire"]=wire
        return result
    except Exception:
        return "UNKNOWN"

def completed_guard_observation(fd,active_path,active_identity,completed_info,
                                expected_digest,expected_size,attempt_label,request_raw):
    """Optional projection from the captured original, never a build authority."""
    try:
        if not 0<expected_size<=1048576 or not isinstance(request_raw,bytes) or len(request_raw)>65536:
            return None
        def snap(info):
            return (info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_nlink,
                    info.st_size,info.st_mtime_ns,info.st_ctime_ns)
        original=snap(completed_info)
        if (not stat.S_ISREG(completed_info.st_mode) or completed_info.st_uid!=os.geteuid() or
                stat.S_IMODE(completed_info.st_mode)!=0o600 or completed_info.st_nlink!=1 or
                active_identity!=(completed_info.st_dev,completed_info.st_ino) or
                expected_size!=completed_info.st_size or snap(os.fstat(fd))!=original or
                snap(os.stat(active_path,follow_symlinks=False))!=original):
            return None
        data=os.pread(fd,expected_size,0)
        if (len(data)!=expected_size or hashlib.sha256(data).hexdigest()!=expected_digest or
                snap(os.fstat(fd))!=original or snap(os.stat(active_path,follow_symlinks=False))!=original):
            return None
        def pairs(items):
            value={}
            for key,item in items:
                if key in value: raise ValueError("duplicate observation key")
                value[key]=item
            return value
        request=json.loads(request_raw,object_pairs_hook=pairs)
        matches=[]
        lines=data.decode("utf-8").splitlines()
        cargo_records=[]
        for line in lines:
            prefix=re.match(r"^#[0-9]+ [0-9]+(?:\.[0-9]+)? ",line)
            if prefix: line=line[prefix.end():]
            if line.startswith("RBL_CARGO_PROGRESS"):
                if not line.startswith("RBL_CARGO_PROGRESS|") or len(line)>8192:
                    return None
                cargo=json.loads(line[len("RBL_CARGO_PROGRESS|"):],object_pairs_hook=pairs)
                if (json.dumps(cargo,sort_keys=True,separators=(",",":"))!=line[len("RBL_CARGO_PROGRESS|"):] or
                        set(cargo)!={"format","request_sha256","recipe","bin","marker","status"} or
                        cargo.get("format")!="lagrange-cargo-call-observation-v1" or
                        cargo.get("request_sha256")!=hashlib.sha256(request_raw).hexdigest() or
                        cargo.get("recipe")!=request.get("recipe") or cargo.get("bin") not in request.get("bins",[]) or
                        cargo.get("marker") not in ("CARGO_CALL_SITE","CARGO_RETURNED")):
                    return None
                cargo_records.append(cargo)
            if line.startswith("RBL_TARGET_GUARD"):
                if not line.startswith("RBL_TARGET_GUARD|") or len(line)>8192: return None
                matches.append(line[len("RBL_TARGET_GUARD|"):])
        if cargo_records:
            phases=[item["marker"] for item in cargo_records]
            if phases not in (["CARGO_CALL_SITE"],["CARGO_CALL_SITE","CARGO_RETURNED"]):
                return None
            if cargo_records[0].get("status")!="UNKNOWN": return None
            if len(cargo_records)==2:
                returned=cargo_records[1].get("status")
                if (not isinstance(returned,str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,2})",returned)
                        or int(returned)>255):
                    return None
        if len(matches)!=1: return None
        raw=matches[0]
        value=json.loads(raw,object_pairs_hook=pairs)
        if (raw!=json.dumps(value,sort_keys=True,separators=(",",":")) or
                set(value)!={"request_sha256","binding_sha256","recipe","bin","mode","changed","clean"} or
                value["request_sha256"]!=hashlib.sha256(request_raw).hexdigest() or
                value["recipe"]!=request["recipe"] or value["bin"] not in request["bins"] or
                attempt_label!="producer-"+value["recipe"]+"-"+value["bin"] or
                not re.fullmatch(r"D[1-8]",value["recipe"]) or
                not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}",value["bin"]) or
                not re.fullmatch(r"[0-9a-f]{64}",value["binding_sha256"]) or
                value["mode"] not in ("reset","reuse","clean")):
            return None
        for key in ("changed","clean"):
            names=value[key]
            if (not isinstance(names,list) or len(names)>32 or
                    any(not isinstance(n,str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}",n) or
                        n not in request["package_hashes"] for n in names) or names!=sorted(set(names))):
                return None
        return raw
    except Exception:
        return None

def pending_open_marker(active_info):
    """Best-effort identity handoff for one current producer log; never authority."""
    try:
        request_path=os.environ.get("RBL_OBSERVATION_REQUEST","")
        state=os.environ.get("PAPER_STATE_ROOT","")
        if (not state or not os.path.isabs(state) or os.path.realpath(state)!=state or
                not re.fullmatch(re.escape(state)+r"/contexts/context-[0-9a-f]{64}/\.release-build/request\.json",request_path)):
            return
        label_match=re.fullmatch(r"producer-(D[1-8])-([a-z0-9][a-z0-9_-]{0,63})",label)
        if label_match is None:
            return
        recipe,bin_name=label_match.groups()
        request_fd,request_info=checked_regular_fd(request_path,os.O_RDONLY|getattr(os,"O_NONBLOCK",0))
        try:
            if request_info.st_size>65536:
                return
            request_raw=os.read(request_fd,65537)
            after=os.fstat(request_fd)
            named=os.stat(request_path,follow_symlinks=False)
            snap=lambda info:(info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_nlink,
                              info.st_size,info.st_mtime_ns,info.st_ctime_ns)
            if (len(request_raw)!=request_info.st_size or len(request_raw)>65536 or
                    not request_raw.endswith(b"\n") or snap(after)!=snap(request_info) or
                    snap(named)!=snap(request_info)):
                return
        finally:
            os.close(request_fd)
        def pairs(items):
            value={}
            for key,item in items:
                if key in value: raise ValueError("duplicate request key")
                value[key]=item
            return value
        request=json.loads(request_raw.decode("utf-8"),object_pairs_hook=pairs,
                           parse_constant=lambda value: (_ for _ in ()).throw(ValueError("non-finite")))
        request_keys={"bins","cache_key","cache_namespace","clean_packages","compile_commit","compile_env",
                      "features","format","guard_version","h_sha256","helper_sha256","host_triple",
                      "input_sha256","k_sha256","layout_sha256","package","package_hashes","payloads",
                      "platform","profile","recipe","recipe_sha256","resolution_inputs","source_commit",
                      "transitive_package_hashes"}
        if (request_raw!=(json.dumps(request,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8") or
                not isinstance(request,dict) or set(request)!=request_keys or
                request.get("format")!="lagrange-rust-artifact-request-v1" or
                request.get("recipe")!=recipe or bin_name not in request.get("bins",[]) or
                label!="producer-"+recipe+"-"+bin_name or
                not isinstance(request.get("bins"),list) or
                not stat.S_ISREG(active_info.st_mode) or active_info.st_uid!=os.geteuid() or
                stat.S_IMODE(active_info.st_mode)!=0o600 or active_info.st_nlink!=1):
            return
        marker={"format":"lagrange-paper-fixture-pending-open-v1",
                "request_sha256":hashlib.sha256(request_raw).hexdigest(),
                "recipe":recipe,"bin":bin_name,"attempt_label":label,
                "log_identity":{"dev":active_info.st_dev,"ino":active_info.st_ino,
                                "uid":active_info.st_uid,"mode":stat.S_IMODE(active_info.st_mode),
                                "nlink":active_info.st_nlink}}
        wire=("RBL_CAPTURE_PENDING|"+json.dumps(marker,sort_keys=True,separators=(",",":"))+"\n").encode("ascii")
        if len(wire)>8192:
            return
        helper_path=os.path.join(state,"logs","helper-server.stderr.log")
        fd=sys.stderr.fileno()
        opened=os.fstat(fd)
        named=os.stat(helper_path,follow_symlinks=False)
        if (not stat.S_ISREG(opened.st_mode) or opened.st_uid!=os.geteuid() or
                stat.S_IMODE(opened.st_mode)!=0o600 or opened.st_nlink!=1 or
                (opened.st_dev,opened.st_ino)!=(named.st_dev,named.st_ino) or
                not stat.S_ISREG(named.st_mode) or named.st_uid!=os.geteuid() or
                stat.S_IMODE(named.st_mode)!=0o600 or named.st_nlink!=1):
            return
        if os.write(fd,wire)!=len(wire):
            return
    except Exception:
        return

def receipt(phase,exit_code,digest,size):
    value={
        "active_log":os.path.basename(active),"attempt_label":label,
        "exit_code":exit_code,"format":"lagrange-build-log-attempt-v1",
        "phase":phase,"raw_bytes":size,"raw_path":"objects/"+digest+".bytes",
        "raw_sha256":digest,"time_unix_ns":time.time_ns()
    }
    data=(json.dumps(value,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8")
    fd,path=tempfile.mkstemp(prefix="attempt-",suffix=".json",dir=receipts)
    try:
        os.fchmod(fd,0o600)
        info=os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or
                stat.S_IMODE(info.st_mode)!=0o600):
            raise ValueError("attempt-history-receipt-unsafe")
        offset=0
        while offset<len(data):
            wrote=os.write(fd,data[offset:])
            if wrote<=0:
                raise OSError("attempt-history-receipt-short-write")
            offset+=wrote
        os.fsync(fd)
    except BaseException:
        try: os.unlink(path)
        except OSError: pass
        raise
    finally:
        os.close(fd)

for directory in (history,objects,receipts):
    if directory==history:
        capture_marker("HISTORY_VALIDATE","UNKNOWN")
    private_directory(directory)

capture_marker("PRIOR_ARCHIVE","UNKNOWN")
if os.path.lexists(active):
    prior_fd,prior_info=checked_regular_fd(active,os.O_RDONLY)
    try:
        prior_digest,prior_size,prior_created=copy_object(prior_fd,prior_info)
    finally:
        os.close(prior_fd)
    if prior_created:
        receipt("pre-replace-unlinked",None,prior_digest,prior_size)

capture_marker("ACTIVE_LOG_OPEN","UNKNOWN")
if os.path.lexists(active):
    active_fd,active_info=checked_regular_fd(active,os.O_WRONLY)
    try:
        os.ftruncate(active_fd,0)
        os.fsync(active_fd)
    except BaseException:
        os.close(active_fd)
        raise
else:
    active_fd=os.open(active,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
    active_info=os.fstat(active_fd)
    if (not stat.S_ISREG(active_info.st_mode) or active_info.st_uid!=os.geteuid() or
            stat.S_IMODE(active_info.st_mode)!=0o600):
        os.close(active_fd)
        raise ValueError("attempt-log-new-file-unsafe")

try:
    child_status="UNKNOWN"
    pending_open_marker(active_info)
    capture_marker("CHILD_PENDING",child_status)
    try:
        result=subprocess.run(argv,stdin=subprocess.DEVNULL,stdout=active_fd,
                              stderr=subprocess.STDOUT,check=False)
        child_status=result.returncode if type(result.returncode) is int and -255<=result.returncode<=255 else "UNKNOWN"
        exit_code=result.returncode
        capture_marker("CHILD_RETURNED",child_status)
    except OSError:
        child_status="SPAWN_ERROR"
        capture_marker("CHILD_SPAWN_ERROR",child_status)
        exit_code=127
    capture_marker("LOG_SYNC",child_status)
    os.fsync(active_fd)
finally:
    os.close(active_fd)

capture_marker("COMPLETED_ARCHIVE",child_status)
completed_fd,completed_info=checked_regular_fd(active,os.O_RDONLY)
try:
    completed_digest,completed_size,_=copy_object(completed_fd,completed_info)
    child_failure_code="UNKNOWN"
    cargo_witness={}
    guard_observation=None
    try:
        request_path=os.environ.get("RBL_OBSERVATION_REQUEST","")
        context_parent=os.path.join(os.path.dirname(os.path.dirname(active)),"contexts")
        if (request_path and re.fullmatch(re.escape(context_parent)+r"/context-[0-9a-f]{64}/\.release-build/request\.json",request_path)):
            request_fd,request_info=checked_regular_fd(request_path,os.O_RDONLY)
            try:
                request_raw=os.pread(request_fd,65537,0)
                if len(request_raw)<=65536:
                    guard_observation=completed_guard_observation(
                        completed_fd,active,(active_info.st_dev,active_info.st_ino),completed_info,
                        completed_digest,completed_size,label,request_raw)
            finally:
                os.close(request_fd)
    except Exception:
        pass
    if type(child_status) is int and child_status!=0:
        child_failure_code=completed_child_failure_code(
            completed_fd,active,(active_info.st_dev,active_info.st_ino),completed_info,
            completed_digest,completed_size,child_status,label,cargo_witness)
finally:
    os.close(completed_fd)
capture_marker("COMPLETED_RECEIPT",child_status)
receipt("completed",exit_code,completed_digest,completed_size)
capture_marker("COMPLETE",child_status)
if guard_observation is not None:
    try: print("RBL_CAPTURE_GUARD|"+guard_observation,file=sys.stderr,flush=True)
    except Exception: pass
if type(child_status) is int and child_status!=0:
    capture_child_failure_marker(child_failure_code,cargo_witness)
raise SystemExit(exit_code)
PY
}

rbl_produce_native() {
  rbl_context=$1
  rbl_state_root=$2
  rbl_identity=$rbl_state_root/native-identity.json
  if [ -e "$rbl_identity" ] || [ -L "$rbl_identity" ]; then
    rbl_validate_native_identity "$rbl_identity" || return 1
    return 0
  fi
  rbl_partial=$rbl_state_root/contexts/.partial-native-$$
  [ ! -e "$rbl_partial" ] && [ ! -L "$rbl_partial" ] ||
    {
      rbl_die "stale native identity staging path: $rbl_partial"
      return 1
    }
  rbl_private_dir "$rbl_partial" || return 1
  rbl_log=$rbl_state_root/logs/native-identity.log
  if rbl_capture_attempt_log "$rbl_state_root" "$rbl_log" native-identity \
      docker buildx build --pull=false --progress=plain --platform "$RBL_PLATFORM" \
      --file "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/Dockerfile.rust-artifacts" \
      --target native --output "type=local,dest=$rbl_partial" \
      --build-arg=RUST_ARTIFACT_CACHE_NAMESPACE="$RELEASE_BUILD_LAYOUT_CACHE_NAMESPACE" \
      "$rbl_context"; then
    :
  else
    rbl_die "native identity export failed (see $rbl_log)" || return 1
  fi
  rbl_exported=$rbl_partial/.release-build/native-identity.json
  rbl_validate_native_identity "$rbl_exported" || return 1
  install -m 0600 -- "$rbl_exported" "$rbl_identity" || return 1
  rbl_validate_native_identity "$rbl_identity" || return 1
  rm -rf -- "$rbl_partial"
}

rbl_import_paper_build_timings() {
  python3 - "$1" "$2" <<'PY'
import os, stat, sys
from pathlib import Path

source, destination = map(Path, sys.argv[1:])
if not source.is_symlink() and source.is_dir():
    for extension, limit in (("html", 4 * 1024 * 1024), ("json", 4096)):
        path = source / ("cargo." + extension)
        try:
            info = path.lstat()
            if stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit:
                os.chmod(path, 0o600, follow_symlinks=False)
                path.replace(destination.with_suffix("." + extension))
        except OSError:
            pass
PY
}

rbl_producer_phase_marker() {
  case "${1-}" in
    NATIVE_IDENTITY|CURRENT_K|REQUEST_K|STALE_K|PRIVATE_OUTPUT|RECIPE|ATTEMPT|\
    OUTPUT_PRODUCER|OUTPUT_NATIVE|VERIFY_PRODUCER|NO_CLOBBER|MOVE|\
    NATIVE_IDENTITY_COMPARE|NATIVE_IDENTITY_INSTALL|OUTPUT_PATH) ;;
    *) return 0 ;;
  esac
  case "${2-}" in
    [1-9]|[1-9][0-9]|1[0-9][0-9]|2[0-4][0-9]|25[0-5]) ;;
    *) return 0 ;;
  esac
  [ -n "${PAPER_STATE_ROOT:-}" ] || return 0
  [ -f "$PAPER_STATE_ROOT/logs/helper-server.stderr.log" ] || return 0
  printf 'RBL_PRODUCE_BIN_PHASE|%s|%s\n' "$1" "$2" >&2 || :
  return 0
}

rbl_produce_bin() {
  rbl_recipe=$1
  rbl_bin=$2
  rbl_context=$3
  rbl_state_root=$4
  rbl_request=$rbl_context/.release-build/request.json
  rbl_output=$rbl_state_root/producers/$rbl_recipe/$rbl_bin
  rbl_validate_native_identity "$rbl_state_root/native-identity.json" || {
    rbl_produce_bin_status=$?
    rbl_producer_phase_marker NATIVE_IDENTITY "$rbl_produce_bin_status" || :
    return 1
  }
  rbl_current_k=$(rbl_k_hash "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT" "$rbl_recipe" \
    "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json") || {
      rbl_produce_bin_status=$?
      rbl_producer_phase_marker CURRENT_K "$rbl_produce_bin_status" || :
      return 1
    }
  rbl_request_k=$(rbl_request_value "$rbl_request" k_sha256) || {
    rbl_produce_bin_status=$?
    rbl_producer_phase_marker REQUEST_K "$rbl_produce_bin_status" || :
    return 1
  }
  [ "$rbl_request_k" = "$rbl_current_k" ] || {
    rbl_die 'producer context has a pending or stale native compatibility key'
    rbl_producer_phase_marker STALE_K 1 || :
    return 1
  }
  if [ -d "$rbl_output" ] && rbl_verify_producer "$rbl_output" "$rbl_recipe" "$rbl_bin" "$rbl_request"; then
    printf '%s\n' "$rbl_output"
    return 0
  fi
  rbl_private_dir "$rbl_state_root/producers" || {
    rbl_produce_bin_status=$?
    rbl_producer_phase_marker PRIVATE_OUTPUT "$rbl_produce_bin_status" || :
    return 1
  }
  rbl_private_dir "$rbl_state_root/producers/$rbl_recipe" || {
    rbl_produce_bin_status=$?
    rbl_producer_phase_marker PRIVATE_OUTPUT "$rbl_produce_bin_status" || :
    return 1
  }
  rbl_partial=$rbl_state_root/producers/.partial-$rbl_recipe-$rbl_bin-$$
  rbl_dockerfile=$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/Dockerfile.rust-artifacts
  if [ "${5:-}" = 1 ] && [ "$rbl_recipe:$rbl_bin" = D1:api-server ]; then
    rbl_cache_staging=$rbl_state_root/tmp/paper-d1-cache
    rbl_partial=$rbl_cache_staging/export
    rbl_dockerfile=$rbl_cache_staging/Dockerfile
    set -- --build-context "paper-d1-input=$rbl_cache_staging/input"
  else
    set --
  fi
  rbl_private_dir "$rbl_partial" || {
    rbl_produce_bin_status=$?
    rbl_producer_phase_marker PRIVATE_OUTPUT "$rbl_produce_bin_status" || :
    return 1
  }
  rbl_recipe_json_value=$(rbl_recipe_json "$rbl_recipe" "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json") || {
    rbl_produce_bin_status=$?
    rbl_producer_phase_marker RECIPE "$rbl_produce_bin_status" || :
    return 1
  }
  rbl_package=$(printf '%s' "$rbl_recipe_json_value" | python3 -c 'import json,sys; print(json.load(sys.stdin)["package"])')
  rbl_compile_commit=$(printf '%s' "$rbl_recipe_json_value" | python3 -c 'import json,sys; print(json.load(sys.stdin)["compile_commit"])')
  rbl_log=$RELEASE_BUILD_LAYOUT_STATE_ROOT/logs/producer-$rbl_recipe-$rbl_bin.log
  rbl_args="--pull=false --progress=plain --platform $RBL_PLATFORM"
  rbl_timings_prefix=
  if [ "${RBL_PAPER_BUILD_TIMINGS:-}" = 1 ] && [ "${PAPER_STATE_ROOT:-}" = "$rbl_state_root" ]; then
    case "$rbl_recipe:$rbl_bin" in
      D1:api-server|D6:research-worker|D2:recommendation-runner)
        rbl_args="$rbl_args --build-arg=RBL_PAPER_BUILD_TIMINGS=1"
        rbl_timings_prefix=$rbl_state_root/logs/paper-timings-$rbl_recipe-$rbl_bin
        rm -f -- "$rbl_timings_prefix.html" "$rbl_timings_prefix.json" 2>/dev/null || :
        ;;
    esac
  fi
  if [ "$rbl_compile_commit" = present ]; then
    rbl_commit_arg="--build-arg=LAGRANGE_CODE_COMMIT=$RELEASE_BUILD_LAYOUT_COMMIT"
  else
    rbl_commit_arg=
  fi
  # This is the sole producer invocation path. It is intentionally one bin per
  # call; D2/D6 never become an artificial multi-bin Cargo command.
  if RBL_OBSERVATION_REQUEST="$rbl_request" rbl_capture_attempt_log "$rbl_state_root" "$rbl_log" "producer-$rbl_recipe-$rbl_bin" \
      docker buildx build $rbl_args \
      --file "$rbl_dockerfile" --target artifacts --output "type=local,dest=$rbl_partial" "$@" \
      --build-arg=CARGO_PACKAGE=$rbl_package \
      --build-arg=CARGO_BIN=$rbl_bin \
      --build-arg=RUST_ARTIFACT_CACHE_NAMESPACE=$RELEASE_BUILD_LAYOUT_CACHE_NAMESPACE \
      --build-arg=RUST_ARTIFACT_CACHE_KEY=$(rbl_request_value "$rbl_request" cache_key) \
      --build-arg=RUST_ARTIFACT_INPUT_SHA256=$(rbl_request_value "$rbl_request" input_sha256) \
      --build-arg=RUST_ARTIFACT_RECIPE_SHA256=$(rbl_request_value "$rbl_request" recipe_sha256) \
      --build-arg=RUST_ARTIFACT_HELPER_SHA256=$RELEASE_BUILD_LAYOUT_HELPER_SHA256 \
      --build-arg=RUST_ARTIFACT_LAYOUT_SHA256=$RELEASE_BUILD_LAYOUT_CONFIG_SHA256 \
      $rbl_commit_arg "$rbl_context"; then
    :
  else
    rbl_produce_bin_status=$?
    rbl_die "producer failed: $rbl_recipe/$rbl_bin (see $rbl_log)" || :
    rbl_producer_phase_marker ATTEMPT "$rbl_produce_bin_status" || :
    return 1
  fi
  rbl_produced=$rbl_partial/.release-build/producer/$rbl_bin
  rbl_native=$rbl_partial/.release-build/native-identity.json
  [ -d "$rbl_produced" ] || {
    rbl_die "producer output is missing: $rbl_recipe/$rbl_bin"
    rbl_producer_phase_marker OUTPUT_PRODUCER 1 || :
    return 1
  }
  [ -f "$rbl_native" ] || {
    rbl_die "native identity output is missing: $rbl_recipe/$rbl_bin"
    rbl_producer_phase_marker OUTPUT_NATIVE 1 || :
    return 1
  }
  rbl_verify_producer "$rbl_produced" "$rbl_recipe" "$rbl_bin" "$rbl_request" || {
    rbl_produce_bin_status=$?
    rbl_producer_phase_marker VERIFY_PRODUCER "$rbl_produce_bin_status" || :
    return 1
  }
  if [ -e "$rbl_output" ] || [ -L "$rbl_output" ]; then
    [ -d "$rbl_output" ] && [ "$(rbl_tree_hash "$rbl_output")" = "$(rbl_tree_hash "$rbl_produced")" ] ||
      {
        rbl_die "producer no-clobber mismatch: $rbl_recipe/$rbl_bin"
        rbl_producer_phase_marker NO_CLOBBER 1 || :
        return 1
      }
  else
    mv -- "$rbl_produced" "$rbl_output" || {
      rbl_produce_bin_status=$?
      rbl_producer_phase_marker MOVE "$rbl_produce_bin_status" || :
      return 1
    }
  fi
  rbl_identity=$RELEASE_BUILD_LAYOUT_STATE_ROOT/native-identity.json
  if [ -e "$rbl_identity" ]; then
    if cmp -s -- "$rbl_identity" "$rbl_native"; then
      :
    else
      rbl_produce_bin_status=$?
      rbl_die 'native compiler identity changed during one run'
      rbl_producer_phase_marker NATIVE_IDENTITY_COMPARE "$rbl_produce_bin_status" || :
      return 1
    fi
  else
    install -m 0600 -- "$rbl_native" "$rbl_identity" || {
      rbl_produce_bin_status=$?
      rbl_producer_phase_marker NATIVE_IDENTITY_INSTALL "$rbl_produce_bin_status" || :
      return 1
    }
  fi
  if [ -n "$rbl_timings_prefix" ]; then
    rbl_import_paper_build_timings "$rbl_partial/.paper-build-timings" "$rbl_timings_prefix" 2>/dev/null || :
  fi
  printf '%s\n' "$rbl_output" || {
    rbl_produce_bin_status=$?
    rbl_producer_phase_marker OUTPUT_PATH "$rbl_produce_bin_status" || :
    return "$rbl_produce_bin_status"
  }
}

rbl_entry_hash() {
  rbl_entry_root=$1
  rbl_entry_rel=$2
  RBL_ENTRY_ROOT=$rbl_entry_root RBL_ENTRY_REL=$rbl_entry_rel python3 - <<'PY'
import hashlib, os, stat
root = os.path.abspath(os.environ["RBL_ENTRY_ROOT"])
rel = os.environ["RBL_ENTRY_REL"]
path = os.path.join(root, rel)
if os.path.normpath(rel) != rel or rel.startswith("/") or rel == ".." or rel.startswith("../"):
    raise SystemExit("entry-path-invalid")
def walk(path, name, records):
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode) or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        raise SystemExit("entry-special-or-symlink")
    if stat.S_ISDIR(info.st_mode):
        records.append(f"d\t{stat.S_IMODE(info.st_mode):04o}\t{name}\t-\n".encode())
        for child in sorted(os.listdir(path)):
            walk(os.path.join(path, child), name + "/" + child if name else child, records)
    else:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        records.append(f"f\t{stat.S_IMODE(info.st_mode):04o}\t{name}\t{digest.hexdigest()}\n".encode())
records = []
walk(path, rel, records)
print(hashlib.sha256(b"".join(records)).hexdigest())
PY
}

rbl_bundle_tree_hash() {
  rbl_bundle=$1
  RBL_BUNDLE=$rbl_bundle python3 - <<'PY'
import hashlib, os, stat
root=os.path.abspath(os.environ["RBL_BUNDLE"])
records=[]
for current, dirs, files in os.walk(root, topdown=True, followlinks=False):
    dirs.sort(); files.sort()
    kept=[]
    for name in dirs:
        path=os.path.join(current,name); info=os.lstat(path)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise SystemExit("bundle-directory-invalid")
        kept.append(name)
        rel=os.path.relpath(path,root)
        records.append(f"d\t{stat.S_IMODE(info.st_mode):04o}\t{rel}\t-\n".encode())
    dirs[:]=kept
    for name in files:
        path=os.path.join(current,name)
        if os.path.relpath(path,root)==".release-build/complete":
            continue
        info=os.lstat(path)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise SystemExit("bundle-file-invalid")
        digest=hashlib.sha256()
        with open(path,"rb") as handle:
            for chunk in iter(lambda:handle.read(1024*1024),b""):
                digest.update(chunk)
        records.append(f"f\t{stat.S_IMODE(info.st_mode):04o}\t{os.path.relpath(path,root)}\t{digest.hexdigest()}\n".encode())
print(hashlib.sha256(b"".join(sorted(records))).hexdigest())
PY
}

rbl_copy_entry() {
  rbl_copy_source=$1
  rbl_copy_destination=$2
  RBL_COPY_SOURCE=$rbl_copy_source RBL_COPY_DESTINATION=$rbl_copy_destination python3 - <<'PY'
import os, shutil, stat
source=os.path.abspath(os.environ["RBL_COPY_SOURCE"])
destination=os.path.abspath(os.environ["RBL_COPY_DESTINATION"])
def copy_one(src,dst):
    info=os.lstat(src)
    if stat.S_ISLNK(info.st_mode) or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        raise SystemExit("copy-source-special-or-symlink")
    if stat.S_ISDIR(info.st_mode):
        os.makedirs(dst, exist_ok=True)
        os.chmod(dst, stat.S_IMODE(info.st_mode))
        for name in sorted(os.listdir(src)):
            copy_one(os.path.join(src,name),os.path.join(dst,name))
        os.utime(dst,ns=(info.st_atime_ns,info.st_mtime_ns))
    else:
        os.makedirs(os.path.dirname(dst),exist_ok=True)
        shutil.copyfile(src,dst)
        os.chmod(dst,stat.S_IMODE(info.st_mode))
        os.utime(dst,ns=(info.st_atime_ns,info.st_mtime_ns))
copy_one(source,destination)
PY
}

rbl_bundle_create() {
  rbl_recipe=$1
  rbl_state_root=$2
  rbl_layout=$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json
  # Shell functions have no local variables under POSIX sh.  Keep the target
  # separate from rbl_bundle_verify's public argument variable so verification
  # of the staging tree cannot redirect this final no-clobber move into itself.
  rbl_bundle_target=$rbl_state_root/bundles/$rbl_recipe
  if [ -e "$rbl_bundle_target" ] || [ -L "$rbl_bundle_target" ]; then
    [ -d "$rbl_bundle_target" ] && [ ! -L "$rbl_bundle_target" ] ||
      {
        rbl_die "bundle path is not a directory: $rbl_bundle_target"
        return 1
      }
    rbl_bundle_verify "$rbl_bundle_target" "$rbl_recipe" >/dev/null || return 1
    printf '%s\n' "$rbl_bundle_target"
    return 0
  fi
  rbl_context=$(rbl_make_context "$rbl_recipe" "$rbl_state_root") || return 1
  rbl_partial=$rbl_state_root/bundles/.partial-$rbl_recipe-$$
  [ ! -e "$rbl_partial" ] && [ ! -L "$rbl_partial" ] ||
    {
      rbl_die "stale private bundle staging path: $rbl_partial"
      return 1
    }
  rbl_private_dir "$rbl_partial" || return 1
  rbl_private_dir "$rbl_partial/.release-build" || return 1
  mkdir -- "$rbl_partial/target" || return 1
  mkdir -- "$rbl_partial/target/release" || return 1
  rbl_request=$rbl_context/.release-build/request.json
  for rbl_bin in $(rbl_recipe_json "$rbl_recipe" "$rbl_layout" |
      python3 -c 'import json,sys; print("\n".join(json.load(sys.stdin)["bins"]))'); do
    rbl_producer=$rbl_state_root/producers/$rbl_recipe/$rbl_bin
    rbl_verify_producer "$rbl_producer" "$rbl_recipe" "$rbl_bin" "$rbl_request" || return 1
    rbl_copy_entry "$rbl_producer" "$rbl_partial/.release-build/producer/$rbl_bin" || return 1
    install -m 0755 -- "$rbl_producer/bin/$rbl_bin" "$rbl_partial/target/release/$rbl_bin" || return 1
  done
  install -m 0644 -- "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json" \
    "$rbl_partial/.release-build/release-build-layout.json" || return 1
  install -m 0755 -- "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/scripts/ops/lib/release-build-layout.sh" \
    "$rbl_partial/.release-build/release-build-layout.sh" || return 1
  install -m 0600 -- "$rbl_request" "$rbl_partial/.release-build/request.json" || return 1
  install -m 0600 -- "$RELEASE_BUILD_LAYOUT_STATE_ROOT/native-identity.json" \
    "$rbl_partial/.release-build/native-identity.json" || return 1
  rbl_recipe_json_value=$(rbl_recipe_json "$rbl_recipe" "$rbl_layout") || return 1
  rbl_runtime_inventory_value=$(rbl_runtime_payload_inventory_current) || return 1
  rbl_runtime_payload_group=$(printf '%s\n' "$rbl_recipe_json_value" |
    python3 -c 'import json,sys; print(json.load(sys.stdin).get("runtime_payload",""))') || return 1
  rbl_payloads_json=$(rbl_runtime_payload_copy "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT" \
    "$rbl_partial" "$rbl_runtime_payload_group" "$rbl_runtime_inventory_value") || return 1
  RBL_PARTIAL=$rbl_partial RBL_RECIPE=$rbl_recipe RBL_REQUEST=$rbl_partial/.release-build/request.json \
  RBL_RECIPE_JSON=$rbl_recipe_json_value RBL_SOURCE_COMMIT=$RELEASE_BUILD_LAYOUT_COMMIT \
  RBL_SOURCE_HASH=$RELEASE_BUILD_LAYOUT_SOURCE_INPUT_SHA256 RBL_PAYLOADS_JSON=$rbl_payloads_json \
  RBL_RECIPE_HASH=$(rbl_recipe_hash "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT" "$rbl_recipe" "$rbl_layout") \
  RBL_HELPER_HASH=$RELEASE_BUILD_LAYOUT_HELPER_SHA256 RBL_LAYOUT_HASH=$RELEASE_BUILD_LAYOUT_CONFIG_SHA256 \
  RBL_CACHE_NAMESPACE=$RELEASE_BUILD_LAYOUT_CACHE_NAMESPACE RBL_CACHE_KEY=$(rbl_request_value "$rbl_request" cache_key) \
  RBL_K_HASH=$(rbl_request_value "$rbl_request" k_sha256) \
  python3 - <<'PY' || return 1
import json, os
partial=os.path.abspath(os.environ["RBL_PARTIAL"])
request=json.load(open(os.environ["RBL_REQUEST"],encoding="utf-8"))
recipe=json.loads(os.environ["RBL_RECIPE_JSON"])
payloads=json.loads(os.environ["RBL_PAYLOADS_JSON"])
bundle={
  "format":"lagrange-rust-artifact-bundle-v1","recipe":os.environ["RBL_RECIPE"],
  "bins":recipe["bins"],"source_commit":os.environ["RBL_SOURCE_COMMIT"],
  "source_input_sha256":os.environ["RBL_SOURCE_HASH"],"recipe_sha256":os.environ["RBL_RECIPE_HASH"],
  "h_sha256":request["h_sha256"],
  "helper_sha256":os.environ["RBL_HELPER_HASH"],"layout_sha256":os.environ["RBL_LAYOUT_HASH"],
  "k_sha256":os.environ["RBL_K_HASH"],
  "cache_key":os.environ["RBL_CACHE_KEY"],"cache_namespace":os.environ["RBL_CACHE_NAMESPACE"],
  "guard_version":"common-1","platform":"linux/amd64","host_triple":"x86_64-unknown-linux-musl",
  "profile":"release","features":request["features"],"compile_env":request["compile_env"],"payloads":payloads
}
path=os.path.join(partial,".release-build","bundle.json")
with open(path,"w",encoding="utf-8",newline="\n") as handle:
    handle.write(json.dumps(bundle,sort_keys=True,separators=(",",":"))+"\n")
os.chmod(path,0o600)
PY
  rbl_complete=$(rbl_bundle_tree_hash "$rbl_partial") || return 1
  printf '%s\n' "$rbl_complete" >"$rbl_partial/.release-build/complete"
  chmod 0600 "$rbl_partial/.release-build/complete"
  rbl_bundle_verify "$rbl_partial" "$rbl_recipe" >/dev/null || return 1
  mv -- "$rbl_partial" "$rbl_bundle_target" || return 1
  printf '%s\n' "$rbl_bundle_target"
}

rbl_bundle_verify() {
  rbl_bundle=$1
  rbl_recipe=$2
  rbl_layout=$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json
  rbl_validate_layout "$rbl_layout" || return 1
  rbl_current_package_hashes=$(rbl_package_hashes "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT" "$rbl_layout" 1) || return 1
  rbl_current_recipe_hash=$(rbl_recipe_hash "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT" "$rbl_recipe" "$rbl_layout") || return 1
  [ -d "$rbl_bundle" ] && [ ! -L "$rbl_bundle" ] || return 1
  rbl_validate_feature_contract bundle "$rbl_layout" \
    "$rbl_bundle/.release-build/request.json" "$rbl_bundle/.release-build/bundle.json" \
    "$rbl_bundle/.release-build/producer" || return 1
  rbl_runtime_inventory_value=$(rbl_runtime_payload_inventory_current) || return 1
  rbl_runtime_payload_group=$(rbl_recipe_json "$rbl_recipe" "$rbl_layout" |
    python3 -c 'import json,sys; print(json.load(sys.stdin).get("runtime_payload",""))') || return 1
  rbl_verified_payloads=$(rbl_runtime_payload_verify_copy "$rbl_bundle" \
    "$rbl_runtime_payload_group" "$rbl_runtime_inventory_value") || return 1
  RBL_BUNDLE=$rbl_bundle RBL_RECIPE=$rbl_recipe RBL_LAYOUT=$rbl_layout \
  RBL_SOURCE_ROOT=$RELEASE_BUILD_LAYOUT_SOURCE_ROOT RBL_SOURCE_COMMIT=$RELEASE_BUILD_LAYOUT_COMMIT \
  RBL_SOURCE_HASH=$RELEASE_BUILD_LAYOUT_SOURCE_INPUT_SHA256 RBL_HELPER_HASH=$RELEASE_BUILD_LAYOUT_HELPER_SHA256 \
  RBL_LAYOUT_HASH=$RELEASE_BUILD_LAYOUT_CONFIG_SHA256 RBL_PACKAGE_HASHES=$rbl_current_package_hashes \
  RBL_RECIPE_HASH=$rbl_current_recipe_hash RBL_VERIFIED_PAYLOADS=$rbl_verified_payloads \
  python3 - <<'PY' || return 1
import hashlib, json, os, re, stat
bundle=os.path.abspath(os.environ["RBL_BUNDLE"])
layout=json.load(open(os.environ["RBL_LAYOUT"],encoding="utf-8"))
recipe=layout["recipes"].get(os.environ["RBL_RECIPE"])
if recipe is None: raise SystemExit("bundle-recipe-unknown")
def pairs(items):
    result={}
    for key,value in items:
        if key in result: raise ValueError("duplicate-json-key")
        result[key]=value
    return result
def reject(v): raise ValueError("non-finite-json-number")
def regular(path,mode=None):
    info=os.lstat(path)
    return stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode) and (mode is None or stat.S_IMODE(info.st_mode)==mode)
def directory(path):
    info=os.lstat(path)
    return stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
release=os.path.join(bundle,".release-build")
if not directory(release) or not directory(os.path.join(bundle,"target")) or not directory(os.path.join(bundle,"target/release")):
    raise SystemExit("bundle-required-directory-missing")
allowed={"bundle.json","complete","native-identity.json","release-build-layout.json","release-build-layout.sh","request.json","producer"}
if set(os.listdir(release)) != allowed: raise SystemExit("bundle-release-entries-invalid")
for name,mode in (("bundle.json",0o600),("complete",0o600),("native-identity.json",0o600),("request.json",0o600),("release-build-layout.json",0o644),("release-build-layout.sh",0o755)):
    if not regular(os.path.join(release,name),mode): raise SystemExit("bundle-release-file-invalid")
request_raw=open(os.path.join(release,"request.json"),"rb").read()
bundle_raw=open(os.path.join(release,"bundle.json"),"rb").read()
request=json.loads(request_raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=reject)
record=json.loads(bundle_raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=reject)
if request_raw != (json.dumps(request,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8") or bundle_raw != (json.dumps(record,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8"):
    raise SystemExit("bundle-json-not-canonical")
required={"bins","cache_key","cache_namespace","compile_env","features","format","guard_version","h_sha256","helper_sha256","host_triple","k_sha256","layout_sha256","payloads","platform","profile","recipe","recipe_sha256","source_commit","source_input_sha256"}
if set(record) != required: raise SystemExit("bundle-json-keys-invalid")
if record["format"]!="lagrange-rust-artifact-bundle-v1" or record["recipe"]!=os.environ["RBL_RECIPE"] or record["source_commit"]!=os.environ["RBL_SOURCE_COMMIT"] or record["source_input_sha256"]!=os.environ["RBL_SOURCE_HASH"] or record["helper_sha256"]!=os.environ["RBL_HELPER_HASH"] or record["layout_sha256"]!=os.environ["RBL_LAYOUT_HASH"] or record["recipe_sha256"]!=os.environ["RBL_RECIPE_HASH"]:
    raise SystemExit("bundle-binding-invalid")
if record["k_sha256"]!=request.get("k_sha256") or record["cache_key"]!=request.get("cache_key"):
    raise SystemExit("bundle-cache-binding-invalid")
if record["h_sha256"]!=request.get("h_sha256"):
    raise SystemExit("bundle-h-binding-invalid")
if record["bins"]!=recipe["bins"] or record["platform"]!="linux/amd64" or record["host_triple"]!="x86_64-unknown-linux-musl" or record["profile"]!="release" or record["features"]!=request.get("features") or record["compile_env"]!=request["compile_env"]:
    raise SystemExit("bundle-compiler-binding-invalid")
request_keys={"bins","cache_key","cache_namespace","clean_packages","compile_commit","compile_env","features","format","guard_version","h_sha256","helper_sha256","host_triple","input_sha256","k_sha256","layout_sha256","package","package_hashes","payloads","platform","profile","recipe","recipe_sha256","resolution_inputs","source_commit","transitive_package_hashes"}
if set(request) != request_keys or request.get("format")!="lagrange-rust-artifact-request-v1" or request.get("recipe")!=os.environ["RBL_RECIPE"] or request.get("package")!=recipe["package"] or request.get("bins")!=recipe["bins"] or request.get("features")!=recipe.get("features",[]) or request.get("source_commit")!=os.environ["RBL_SOURCE_COMMIT"] or request.get("input_sha256")!=os.environ["RBL_SOURCE_HASH"] or request.get("recipe_sha256")!=os.environ["RBL_RECIPE_HASH"]:
    raise SystemExit("bundle-request-invalid")
expected_hashes=json.loads(os.environ["RBL_PACKAGE_HASHES"])
if request.get("package_hashes") != expected_hashes or set(expected_hashes) != set(layout["packages"]):
    raise SystemExit("bundle-package-hashes-invalid")
def closure(name,visiting=None,result=None):
    if visiting is None: visiting=set()
    if result is None: result=set()
    if name in visiting: raise SystemExit("bundle-package-cycle")
    if name in result: return result
    visiting.add(name)
    for dependency in layout["packages"][name]["local_dependencies"]: closure(dependency,visiting,result)
    visiting.remove(name); result.add(name)
    return result
if request["package"] != recipe["package"] or request["bins"] != recipe["bins"] or request["compile_commit"] != recipe["compile_commit"] or request["clean_packages"] != recipe["clean_packages"]:
    raise SystemExit("bundle-recipe-request-invalid")
transitive=[request["package"]]+sorted(closure(request["package"])-{request["package"]})
if request["transitive_package_hashes"] != [{"package":name,"p_sha256":expected_hashes[name]} for name in transitive]:
    raise SystemExit("bundle-transitive-p-invalid")
resolution_argv=["cargo","build","--locked","--release","--package",request["package"]]
if request["features"]: resolution_argv.extend(["--features",",".join(request["features"])])
resolution_argv.append("--bin")
resolution={"argv":resolution_argv,"default_features":True,"locked":True,"message_format":"json-render-diagnostics","verbose":True}
if request["resolution_inputs"] != resolution: raise SystemExit("bundle-resolution-input-invalid")
expected_env={"CARGO_BUILD_JOBS":"2","CARGO_TARGET_DIR":"/cargo-target","RUSTFLAGS":"<unset>","LAGRANGE_CODE_COMMIT":request["source_commit"] if request["compile_commit"]=="present" else "<unset>"}
if request["recipe"]=="D8":
    expected_env.update({
      "R4_SIMULATION_BUILD_GIT_COMMIT":request["source_commit"],
      "R4_SIMULATION_BUILD_TOOLCHAIN":"1.97.1",
      "R4_SIMULATION_BUILD_TARGET":"x86_64-unknown-linux-musl",
      "R4_SIMULATION_BUILD_PROFILE":"release",
      "R4_SIMULATION_BUILD_ORIGIN":"official-release-v1",
      "R4_SIMULATION_BUILD_SOURCE_INPUT_SHA256":request["input_sha256"],
      "R4_SIMULATION_BUILD_RECIPE_SHA256":request["recipe_sha256"],
    })
if request["compile_env"] != expected_env: raise SystemExit("bundle-compile-env-invalid")
h_material={"format":"lagrange-build-layout-h-v1","k_sha256":request["k_sha256"],"package":request["package"],"bins":request["bins"],"recipe":request["recipe"],"recipe_sha256":request["recipe_sha256"],"transitive_package_hashes":request["transitive_package_hashes"],"resolution_inputs":request["resolution_inputs"],"compile_env":request["compile_env"],"features":request["features"],"profile":request["profile"],"platform":request["platform"],"host_triple":request["host_triple"]}
if not re.fullmatch(r"[0-9a-f]{64}",request["h_sha256"]) or request["h_sha256"] != hashlib.sha256(json.dumps(h_material,sort_keys=True,separators=(",",":")).encode()).hexdigest():
    raise SystemExit("bundle-h-invalid")
if set(os.listdir(os.path.join(bundle,"target"))) != {"release"} or set(os.listdir(os.path.join(bundle,"target","release"))) != set(recipe["bins"]):
    raise SystemExit("bundle-target-entries-invalid")
if not directory(os.path.join(release,"producer")) or set(os.listdir(os.path.join(release,"producer"))) != set(recipe["bins"]):
    raise SystemExit("bundle-producer-entries-invalid")
verified_payloads=json.loads(os.environ["RBL_VERIFIED_PAYLOADS"])
expected_payload_descriptors=[{"source":item["source"],"image":item["image"]}
                              for item in layout["runtime_payloads"].get(recipe.get("runtime_payload",""),[])]
if ([{"source":item["source"],"image":item["image"]} for item in verified_payloads]
        != expected_payload_descriptors or record.get("payloads")!=verified_payloads):
    raise SystemExit("bundle-payload-record-invalid")
allowed_roots={".release-build","target"}|{item["source"].split("/",1)[0] for item in verified_payloads}
if set(os.listdir(bundle)) != allowed_roots: raise SystemExit("bundle-root-entries-invalid")
for rel in ("release-build-layout.sh","release-build-layout.json"):
    digest=__import__("hashlib").sha256(open(os.path.join(release,rel),"rb").read()).hexdigest()
    if digest != (record["helper_sha256"] if rel.endswith(".sh") else record["layout_sha256"]):
        raise SystemExit("bundle-tool-hash-invalid")
complete=open(os.path.join(release,"complete"),"r",encoding="ascii").read().strip()
if not re.fullmatch(r"[0-9a-f]{64}",complete): raise SystemExit("bundle-complete-invalid")
PY
  rbl_validate_native_identity "$rbl_bundle/.release-build/native-identity.json" || return 1
  rbl_request=$rbl_bundle/.release-build/request.json
  for rbl_bin in $(rbl_recipe_json "$rbl_recipe" "$rbl_layout" |
      python3 -c 'import json,sys; print("\n".join(json.load(sys.stdin)["bins"]))'); do
    rbl_verify_producer "$rbl_bundle/.release-build/producer/$rbl_bin" "$rbl_recipe" "$rbl_bin" "$rbl_request" || return 1
    cmp -s -- "$rbl_bundle/.release-build/producer/$rbl_bin/bin/$rbl_bin" \
      "$rbl_bundle/target/release/$rbl_bin" || return 1
  done
  rbl_expected_complete=$(rbl_bundle_tree_hash "$rbl_bundle") || return 1
  [ "$(tr -d '\n' <"$rbl_bundle/.release-build/complete")" = "$rbl_expected_complete" ] ||
    {
      rbl_die 'bundle complete marker does not match bundle contents'
      return 1
    }
  rbl_expected_digest=$(rbl_tree_hash "$rbl_bundle") || return 1
  printf '%s\n' "$rbl_expected_digest"
}

release_build_layout_prepare() {
  [ "${RELEASE_BUILD_LAYOUT_INITIALIZED:-0}" = 1 ] || {
    rbl_die 'release-build-layout-init must run before prepare'
    return 1
  }
  rbl_service=$1
  rbl_commit=$2
  rbl_state_root=$3
  [ "$rbl_commit" = "$RELEASE_BUILD_LAYOUT_COMMIT" ] ||
    {
      rbl_die 'prepare commit does not match initialized source commit'
      return 1
    }
  [ "$rbl_state_root" = "$RELEASE_BUILD_LAYOUT_STATE_ROOT" ] ||
    {
      rbl_die 'prepare state root does not match initialized state'
      return 1
    }
  rbl_recipe=$(rbl_recipe_for_service "$rbl_service" "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json") || return 1
  if [ "$rbl_recipe" = NONE ]; then
    case "$rbl_service" in
      db-role-bootstrap|db-migrate|web) printf '%s\n' NONE; return 0 ;;
      *) rbl_die "service unexpectedly has no producer recipe: $rbl_service"; return 1 ;;
    esac
  fi
  release_build_layout_gate "prepare:$rbl_service" 0 || return 1
  # Build the first transport with a pending K only to reach the native stage.
  # No producer is allowed to start until the measured P0 identity is bound and
  # the context/request have been regenerated with the actual K.
  rbl_context=$(rbl_make_context "$rbl_recipe" "$rbl_state_root") || return 1
  rbl_produce_native "$rbl_context" "$rbl_state_root" || return 1
  rbl_context=$(rbl_make_context "$rbl_recipe" "$rbl_state_root") || return 1
  release_build_layout_gate "native:$rbl_recipe" 0 || return 1
  rbl_index=0
  for rbl_bin in $(rbl_recipe_json "$rbl_recipe" "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json" |
      python3 -c 'import json,sys; print("\n".join(json.load(sys.stdin)["bins"]))'); do
    rbl_index=$((rbl_index + 1))
    rbl_produce_bin "$rbl_recipe" "$rbl_bin" "$rbl_context" "$rbl_state_root" >/dev/null || return 1
    release_build_layout_gate "producer:$rbl_recipe:$rbl_bin" 0 || return 1
    case "$rbl_recipe:$rbl_index" in
      D6:3|D6:6|D6:8|D6:10)
        release_build_layout_gate "collector-checkpoint:$rbl_recipe:$rbl_index" 0 || return 1 ;;
    esac
  done
  rbl_bundle_create "$rbl_recipe" "$rbl_state_root" >/dev/null || return 1
  rbl_bundle_verify "$rbl_state_root/bundles/$rbl_recipe" "$rbl_recipe" >/dev/null || return 1
  printf '%s\n' "$rbl_state_root/bundles/$rbl_recipe"
}

release_build_layout_verify_bundle() {
  rbl_service=$1
  rbl_commit=$2
  rbl_bundle=$3
  [ "${RELEASE_BUILD_LAYOUT_INITIALIZED:-0}" = 1 ] || {
    rbl_die 'release-build-layout-init must run before verify-bundle'
    return 1
  }
  [ "$rbl_commit" = "$RELEASE_BUILD_LAYOUT_COMMIT" ] ||
    {
      rbl_die 'bundle commit does not match initialized source commit'
      return 1
    }
  rbl_recipe=$(rbl_recipe_for_service "$rbl_service" "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json") || return 1
  [ "$rbl_recipe" != NONE ] || {
    rbl_die 'verify-bundle is only valid for a Rust service'
    return 1
  }
  rbl_bundle_verify "$rbl_bundle" "$rbl_recipe" || return 1
}

release_build_layout_write_override() {
  rbl_service=$1
  rbl_bundle=$2
  rbl_new_file=$3
  [ "${RELEASE_BUILD_LAYOUT_INITIALIZED:-0}" = 1 ] || {
    rbl_die 'release-build-layout-init must run before write-override'
    return 1
  }
  rbl_recipe=$(rbl_recipe_for_service "$rbl_service" "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json") || return 1
  [ "$rbl_recipe" != NONE ] || {
    rbl_die 'write-override is only valid for a Rust service'
    return 1
  }
  rbl_bundle_verify "$rbl_bundle" "$rbl_recipe" >/dev/null || return 1
  [ ! -e "$rbl_new_file" ] && [ ! -L "$rbl_new_file" ] || {
    rbl_die 'override output already exists'
    return 1
  }
  rbl_parent=$(dirname -- "$rbl_new_file")
  [ -d "$rbl_parent" ] && [ ! -L "$rbl_parent" ] || {
    rbl_die 'override parent is not a directory'
    return 1
  }
  RBL_OVERRIDE=$rbl_new_file RBL_SERVICE=$rbl_service RBL_BUNDLE=$rbl_bundle \
  RBL_COMMIT=$RELEASE_BUILD_LAYOUT_COMMIT RBL_HELPER=$RELEASE_BUILD_LAYOUT_HELPER_SHA256 \
  RBL_BUNDLE_HASH=$(rbl_tree_hash "$rbl_bundle") python3 - <<'PY'
import json, os, re
service=os.environ["RBL_SERVICE"]
if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,127}",service): raise SystemExit("override-service-invalid")
values={
  "LAGRANGE_CODE_COMMIT":os.environ["RBL_COMMIT"],
  "RUST_ARTIFACT_SOURCE":"verified-artifacts",
  "RUST_ARTIFACT_HELPER_SHA256":os.environ["RBL_HELPER"],
  "RUST_ARTIFACT_BUNDLE_SHA256":os.environ["RBL_BUNDLE_HASH"],
}
value={"services":{service:{"build":{"args":values,"additional_contexts":{"release_artifacts":os.environ["RBL_BUNDLE"]}}}}}
data=(json.dumps(value,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8")
path=os.environ["RBL_OVERRIDE"]
fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
with os.fdopen(fd,"wb") as handle:
    handle.write(data); handle.flush(); os.fsync(handle.fileno())
PY
}

release_build_layout_gate() {
  [ "${RELEASE_BUILD_LAYOUT_INITIALIZED:-0}" = 1 ] || {
    rbl_die 'release-build-layout-init must run before gate'
    return 1
  }
  [ "$#" -eq 2 ] || {
    rbl_die 'gate needs exactly label and previous exit'
    return 1
  }
  rbl_gate_label=$1
  rbl_gate_previous=$2
  case "$rbl_gate_label" in
    ''|*[!A-Za-z0-9_.:-]*) rbl_die 'gate label is not canonical'; return 1 ;;
  esac
  case "$rbl_gate_previous" in
    ''|*[!0-9]*) rbl_die 'gate previous exit is not numeric'; return 1 ;;
  esac
  rbl_gate_drained_binding=
  rbl_gate_drained_status=absent
  if [ -n "${RELEASE_BUILD_DRAINED_READERS_ATTESTATION:-}" ]; then
    if rbl_gate_drained_binding=$(rbl_drained_readers_attestation_binding \
      "$RELEASE_BUILD_DRAINED_READERS_ATTESTATION" "$RELEASE_BUILD_LAYOUT_COMMIT" 2>/dev/null); then
      rbl_gate_drained_status=valid
    else
      rbl_gate_drained_status=invalid
    fi
  fi
  RBL_GATE_LABEL=$rbl_gate_label RBL_GATE_PREVIOUS=$rbl_gate_previous \
  RBL_GATE_DRAINED_STATUS=$rbl_gate_drained_status \
  RBL_GATE_DRAINED_BINDING=$rbl_gate_drained_binding \
  RBL_GATE_STATE=$RELEASE_BUILD_LAYOUT_STATE_ROOT \
  RBL_GATE_NAMESPACE=$RELEASE_BUILD_LAYOUT_CACHE_NAMESPACE \
  RBL_GATE_EXECUTION_MODE=$RELEASE_BUILD_LAYOUT_EXECUTION_MODE \
  RBL_GATE_HOSTED_POLICY_SHA256=$RELEASE_BUILD_LAYOUT_HOSTED_POLICY_SHA256 \
  python3 - <<'PY'
import calendar, datetime, hashlib, json, os, posixpath, re, runpy, selectors, stat, subprocess, tempfile, time

state_root=os.path.abspath(os.environ["RBL_GATE_STATE"])
label=os.environ["RBL_GATE_LABEL"]
previous=int(os.environ["RBL_GATE_PREVIOUS"])
gate_dir=os.path.join(state_root,"gates")
records_path=os.path.join(gate_dir,"gates.jsonl")
state_path=os.path.join(gate_dir,"gate-state.json")
drained_names=sorted(("lagrange-station-owner-equity-v2-runner-1",
                      "lagrange-station-research-worker-1"))
full_container_inventory={
    "lagrange-station-postgres-1","lagrange-station-reverse-proxy-1",
    "lagrange-station-api-server-1","lagrange-station-web-1",
    "lagrange-station-research-worker-1","lagrange-station-recommendation-runner-1",
    "lagrange-station-candidate-runner-1","lagrange-station-owner-beta-runner-1",
    "lagrange-station-owner-equity-v2-runner-1","lagrange-station-nt-backtest-worker-1-1",
    "lagrange-station-nt-backtest-worker-2-1"
}

class GateFailure(Exception):
    pass

def pairs(items):
    value={}
    for key,item in items:
        if key in value: raise ValueError("duplicate-json-key")
        value[key]=item
    return value

def reject_constant(value):
    raise ValueError("non-finite-json-number")

def load_resource_policy():
    source_root=os.path.abspath(os.environ.get("RELEASE_BUILD_LAYOUT_SOURCE_ROOT",""))
    if (not source_root.startswith("/") or os.path.realpath(source_root)!=source_root):
        raise ValueError("resource-policy-source-invalid")
    path=os.path.join(source_root,"scripts/ops/lib/build-resource-policy.py")
    if os.path.realpath(path)!=path:
        raise ValueError("resource-policy-path-invalid")
    info=os.lstat(path)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise ValueError("resource-policy-file-invalid")
    expected=os.environ.get("RELEASE_BUILD_LAYOUT_RESOURCE_POLICY_SHA256","")
    if not re.fullmatch(r"[0-9a-f]{64}",expected):
        raise ValueError("resource-policy-hash-invalid")
    with open(path,"rb") as handle:
        raw=handle.read(256*1024+1)
    if len(raw)>256*1024 or hashlib.sha256(raw).hexdigest()!=expected:
        raise ValueError("resource-policy-hash-mismatch")
    namespace=runpy.run_path(path,run_name="lagrange_build_resource_policy")
    if (not callable(namespace.get("parse_observation")) or
            not callable(namespace.get("read_observation")) or
            not callable(namespace.get("failure_reason"))):
        raise ValueError("resource-policy-api-invalid")
    with open(path,"rb") as handle:
        raw_after=handle.read(256*1024+1)
        if len(raw_after)>256*1024 or hashlib.sha256(raw_after).hexdigest()!=expected:
            raise ValueError("resource-policy-changed")
    return namespace,expected

def canonical(value):
    return (json.dumps(value,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8")

def owned_directory(path):
    info=os.lstat(path)
    if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or
            info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o700):
        raise ValueError("private-directory-unsafe")

def owned_regular(path,limit):
    if (not path.startswith("/") or path.startswith("//") or os.path.normpath(path)!=path or
            os.path.realpath(path)!=path or "\x00" in path):
        raise ValueError("private-path-invalid")
    before=os.lstat(path)
    if (stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode) or
            before.st_uid!=os.geteuid() or stat.S_IMODE(before.st_mode)!=0o600):
        raise ValueError("private-file-unsafe")
    flags=os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)
    fd=os.open(path,flags)
    try:
        opened=os.fstat(fd)
        if ((opened.st_dev,opened.st_ino)!=(before.st_dev,before.st_ino) or
                not stat.S_ISREG(opened.st_mode) or opened.st_uid!=os.geteuid() or
                stat.S_IMODE(opened.st_mode)!=0o600):
            raise ValueError("private-file-raced")
        with os.fdopen(fd,"rb",closefd=False) as handle:
            raw=handle.read(limit+1)
        after=os.fstat(fd)
        if len(raw)>limit:
            raise ValueError("private-file-too-large")
        if (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):
            raise ValueError("private-file-changed")
        return raw
    finally:
        os.close(fd)

def current_drained_binding():
    status=os.environ.get("RBL_GATE_DRAINED_STATUS","absent")
    if status=="absent": return None
    if status!="valid": raise ValueError("drained-readers-attestation-invalid")
    raw=os.environ.get("RBL_GATE_DRAINED_BINDING","")
    value=json.loads(raw,object_pairs_hook=pairs,parse_constant=reject_constant)
    if not isinstance(value,dict) or set(value)!={"fields","path","sha256"}:
        raise ValueError("drained-readers-attestation-binding")
    if (not isinstance(value["path"],str) or not isinstance(value["sha256"],str) or
            not re.fullmatch(r"[0-9a-f]{64}",value["sha256"]) or
            not isinstance(value["fields"],dict)):
        raise ValueError("drained-readers-attestation-binding")
    return value

def prepare_drained(binding):
    if binding is None: return None
    fields=binding["fields"]
    return {
        "binding":binding,"project":fields["project"],
        "observed_ns":docker_timestamp(fields["observed_at_utc"]),
        "by_name":{item["container_name"]:item for item in fields["containers"]}
    }

def load_run_record():
    run_path=os.path.join(state_root,"run.json")
    raw=owned_regular(run_path,1024*1024)
    value=json.loads(raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=reject_constant)
    if (raw!=canonical(value) or not isinstance(value,dict) or
            value.get("format")!="lagrange-build-layout-run-v1" or
            not isinstance(value.get("gate_inputs"),dict)):
        raise ValueError("run-record-invalid")
    return value

def load_run_attestation():
    return load_run_record()["gate_inputs"].get("drained_readers_attestation")

def load_hosted_policy(run_record):
    source_root=os.path.abspath(os.environ.get("RELEASE_BUILD_LAYOUT_SOURCE_ROOT",""))
    path=os.path.join(source_root,"scripts/ops/lib/hosted-release-build-policy.py")
    expected=run_record.get("hosted_policy_sha256")
    if (run_record.get("execution_mode")!="hosted" or
            run_record.get("cache_namespace")!="product" or
            not re.fullmatch(r"[0-9a-f]{64}",str(expected)) or
            expected!=os.environ.get("RBL_GATE_HOSTED_POLICY_SHA256") or
            os.path.realpath(path)!=path):
        raise ValueError("hosted-policy-binding-invalid")
    info=os.lstat(path)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise ValueError("hosted-policy-file-invalid")
    with open(path,"rb") as handle:
        raw=handle.read(256*1024+1)
    if len(raw)>256*1024 or hashlib.sha256(raw).hexdigest()!=expected:
        raise ValueError("hosted-policy-hash-mismatch")
    namespace=runpy.run_path(path,run_name="lagrange_hosted_release_build_policy")
    required=("validate_runner_identity","parse_os_release","reject_production_cohorts",
              "validate_systemd_inventory","parse_docker_container_inventory")
    if any(not callable(namespace.get(name)) for name in required):
        raise ValueError("hosted-policy-api-invalid")
    with open(path,"rb") as handle:
        raw_after=handle.read(256*1024+1)
    if len(raw_after)>256*1024 or hashlib.sha256(raw_after).hexdigest()!=expected:
        raise ValueError("hosted-policy-changed")
    return namespace,expected

def hosted_identity(policy):
    fields={name:os.environ.get(name,"") for name in (
        "GITHUB_ACTIONS","GITHUB_REPOSITORY","GITHUB_REF","GITHUB_EVENT_NAME",
        "GITHUB_WORKFLOW_REF","GITHUB_JOB","GITHUB_SHA","GITHUB_WORKSPACE",
        "GITHUB_RUN_ID","GITHUB_RUN_ATTEMPT","RUNNER_OS","RUNNER_ARCH",
        "RUNNER_ENVIRONMENT","SUDO_USER","SUDO_UID")}
    with open("/etc/os-release",encoding="ascii") as handle:
        os_release=policy["parse_os_release"](handle.read())
    source_root=os.environ.get("RELEASE_BUILD_LAYOUT_SOURCE_ROOT","")
    source_info=os.stat(source_root,follow_symlinks=False)
    runner_uid=int(os.environ.get("SUDO_UID","0"))
    remote=run_bounded(["git","-c","safe.directory="+source_root,"-C",source_root,
                        "remote","get-url","origin"])
    if not command_ok(remote):
        raise ValueError("hosted-runner-source-invalid")
    remote_url=remote["stdout"].decode("utf-8").strip()
    identity=policy["validate_runner_identity"](
        fields=fields,os_release=os_release,machine=os.uname().machine,
        commit=os.environ.get("RELEASE_BUILD_LAYOUT_COMMIT",""),source_root=source_root,
        source_owner_uid=source_info.st_uid,runner_uid=runner_uid,remote_url=remote_url)
    return identity

def hosted_cohort_inventory(policy):
    installed=run_bounded(["systemctl","list-unit-files","--type=service",
                           "--no-legend","--no-pager","systemd-journald.service","lagrange*"])
    loaded=run_bounded(["systemctl","list-units","--all","--type=service",
                        "--no-legend","--no-pager","systemd-journald.service","lagrange*"])
    containers=run_bounded(["docker","ps","--all","--format","{{.Names}}"])
    evidence["hosted_isolation"]={
        "installed_units":command_evidence(installed),
        "loaded_units":command_evidence(loaded),
        "containers":command_evidence(containers),
        "production_root_present":os.path.lexists("/opt/lagrange")}
    if not command_ok(installed) or not command_ok(loaded) or not command_ok(containers):
        raise ValueError("hosted-cohort-inventory-failed")
    installed_units,loaded_units=policy["validate_systemd_inventory"](
        installed["stdout"],loaded["stdout"])
    policy["reject_production_cohorts"](
        systemd_units=installed_units+loaded_units,
        containers=policy["parse_docker_container_inventory"](containers["stdout"]),
        production_root_present=os.path.lexists("/opt/lagrange"))

def command_empty():
    return {
        "exit":None,"timeout":False,"limit":False,"stdout_eof":False,"stderr_eof":False,
        "child_reaped":False,"complete":False,"stop_requested":False,"failure":"not-run",
        "elapsed_ns":0,"stdout_bytes":0,"stderr_bytes":0,"line_count":0,
        "record_count":0,"max_line_bytes":0,"partial_final_line_bytes":0,
        "stdout":b"","stderr":b""
    }

def command_evidence(result):
    return {
        "exit":result["exit"],"timeout":result["timeout"],"limit":result["limit"],
        "stdout_eof":result["stdout_eof"],"stderr_eof":result["stderr_eof"],
        "child_reaped":result["child_reaped"],"complete":result["complete"],
        "stop_requested":result["stop_requested"],"failure":result["failure"],
        "elapsed_ns":result["elapsed_ns"],"stdout_bytes":result["stdout_bytes"],
        "stderr_bytes":result["stderr_bytes"],"line_count":result["line_count"],
        "record_count":result["record_count"],"max_line_bytes":result["max_line_bytes"],
        "partial_final_line_bytes":result["partial_final_line_bytes"],
        "stdout_sha256":hashlib.sha256(result["stdout"]).hexdigest(),
        "stderr_sha256":hashlib.sha256(result["stderr"]).hexdigest()
    }

empty_command=command_evidence(command_empty())
evidence={
    "mem_available_kib":"unknown","swap_free_kib":"unknown",
    "memory_psi_some_avg10":"unknown","memory_psi_full_avg10":"unknown",
    "resource_policy_sha256":"unknown",
    "process_scan":empty_command,
    "build_unit":{"manager":"unknown","selected":{},"command":empty_command},
    "units":{},"containers":{},
    "journal":{
        "status":"unknown","boot_id":"unknown","since":"unknown","since_us":"unknown",
        "until":"unknown","count":"unknown","oom_count":"unknown",
        "probe":empty_command,"range":empty_command
    }
}

def append_record(value):
    data=canonical(value)
    flags=os.O_WRONLY|os.O_APPEND|os.O_CREAT|getattr(os,"O_NOFOLLOW",0)
    fd=os.open(records_path,flags,0o600)
    try:
        info=os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.geteuid() or
                stat.S_IMODE(info.st_mode)!=0o600):
            raise ValueError("gate-record-unsafe")
        offset=0
        while offset<len(data):
            wrote=os.write(fd,data[offset:])
            if wrote<=0: raise OSError("gate-record-short-write")
            offset+=wrote
        os.fsync(fd)
    finally:
        os.close(fd)

def fail(reason):
    value={
        "format":"lagrange-build-gate-record-v2","label":label,
        "previous_exit":previous,"status":"FAIL","reason":reason,
        "time_unix_ns":time.time_ns(),"evidence":evidence
    }
    append_record(value)
    raise GateFailure()

def record_pass():
    value={
        "format":"lagrange-build-gate-record-v2","label":label,
        "previous_exit":previous,"status":"PASS",
        "reason":("image-build-only-drained-readers" if "drained_readers_attestation" in evidence else
                   ("image-build-only-known-incident" if "research_exception" in evidence else "healthy")),
        "time_unix_ns":time.time_ns(),"evidence":evidence
    }
    append_record(value)

def valid_list(raw,kind):
    if not raw or re.search(r"\s",raw) or raw.startswith(",") or raw.endswith(",") or ",," in raw:
        raise ValueError("invalid-"+kind+"-list")
    values=raw.split(",")
    if not 1<=len(values)<=16 or len(values)!=len(set(values)):
        raise ValueError("invalid-"+kind+"-list-count")
    pattern=(r"[A-Za-z0-9][A-Za-z0-9_.:@-]*\.service" if kind=="unit"
             else r"[A-Za-z0-9][A-Za-z0-9_.-]*")
    if any(not re.fullmatch(pattern,item) for item in values):
        raise ValueError("invalid-"+kind+"-name")
    if kind=="container" and "lagrange-station-research-worker-1" not in values:
        raise ValueError("research-worker-container-missing")
    return values

def normalized_boot(value):
    if not isinstance(value,str): raise ValueError("boot-id-type")
    value=value.replace("-","").lower()
    if not re.fullmatch(r"[0-9a-f]{32}",value): raise ValueError("boot-id-invalid")
    return value

def decimal(value,positive=False):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]+",value):
        raise ValueError("decimal-invalid")
    result=int(value)
    if positive and result<=0: raise ValueError("decimal-not-positive")
    return result

def timestamp(text):
    if not isinstance(text,str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",text):
        raise ValueError("timestamp-invalid")
    return int(datetime.datetime.strptime(text,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp())

def docker_timestamp(text):
    if not isinstance(text,str): raise ValueError("docker-timestamp-invalid")
    match=re.fullmatch(r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})(?:\.([0-9]{1,9}))?Z",text)
    if not match: raise ValueError("docker-timestamp-invalid")
    try:
        value=datetime.datetime.strptime(match.group(1),"%Y-%m-%dT%H:%M:%S")
    except ValueError as error:
        raise ValueError("docker-timestamp-invalid") from error
    fraction=(match.group(2) or "").ljust(9,"0")
    seconds=calendar.timegm(value.timetuple())
    return seconds*1000000000+int(fraction or "0")

def utc_text(microseconds):
    # Query exactly the interval that parse_range validates, including the
    # fractional first and last seconds. Avoid a floating-point round trip.
    seconds, fraction = divmod(microseconds, 1000000)
    return datetime.datetime.fromtimestamp(seconds,datetime.timezone.utc).replace(
        microsecond=fraction).strftime("%Y-%m-%d %H:%M:%S.%f UTC")

def secure_exception(path,now_ns):
    if not path:
        return None
    raw=owned_regular(path,65536)
    value=json.loads(raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=reject_constant)
    if raw!=canonical(value):
        raise ValueError("research-exception-not-canonical")
    fixed={"format":"lagrange-build-research-exception-v1","scope":"image-build-only",
           "container_name":"lagrange-station-research-worker-1","known_error_code":"PRICE_CURATION_FAILED"}
    keys=set(fixed)|{"container_id","image_id","observed_at_utc","expires_at_utc","initial_restart_count","known_exit_code"}
    if not isinstance(value,dict) or set(value)!=keys or any(value.get(key)!=item for key,item in fixed.items()):
        raise ValueError("research-exception-contract")
    if (not isinstance(value["container_id"],str) or not re.fullmatch(r"[0-9a-f]{64}",value["container_id"]) or
            not isinstance(value["image_id"],str) or not re.fullmatch(r"sha256:[0-9a-f]{64}",value["image_id"])):
        raise ValueError("research-exception-identity")
    if type(value["initial_restart_count"]) is not int or value["initial_restart_count"]<0:
        raise ValueError("research-exception-count")
    if type(value["known_exit_code"]) is not int or value["known_exit_code"]!=2:
        raise ValueError("research-exception-exit")
    observed=timestamp(value["observed_at_utc"])
    expires=timestamp(value["expires_at_utc"])
    if not observed*1000000000<=now_ns<expires*1000000000 or expires>observed+86400:
        raise ValueError("research-exception-expired")
    binding={"path":path,"sha256":hashlib.sha256(raw).hexdigest(),"fields":value}
    return {"binding":binding,"observed_ns":observed*1000000000,"expires_ns":expires*1000000000}

def run_bounded(argv,stdout_limit=65536,stderr_limit=65536,deadline_seconds=10,
                line_limit=None,record_limit=None):
    result=command_empty()
    result["failure"]=None
    started=time.monotonic_ns()
    deadline=started+deadline_seconds*1000000000
    child=None
    selector=selectors.DefaultSelector()
    streams={}
    chunks={"stdout":bytearray(),"stderr":bytearray()}
    line_bytes=0
    line_nonblank=False

    def remaining():
        return max(0.0,(deadline-time.monotonic_ns())/1000000000)

    def set_failure(reason):
        if result["failure"] is None:
            result["failure"]=reason

    def consume_stdout(data):
        nonlocal line_bytes,line_nonblank
        if line_limit is None:
            return
        parts=data.split(b"\n")
        for index,part in enumerate(parts):
            ended=index<len(parts)-1
            line_bytes+=len(part)+int(ended)
            line_nonblank=line_nonblank or bool(part.strip())
            result["max_line_bytes"]=max(result["max_line_bytes"],line_bytes)
            result["partial_final_line_bytes"]=line_bytes
            if line_bytes>=line_limit:
                result["limit"]=True
                set_failure("line-byte-limit")
                return
            if ended:
                result["line_count"]+=1
                if line_nonblank:
                    result["record_count"]+=1
                    if record_limit is not None and result["record_count"]>=record_limit:
                        result["limit"]=True
                        set_failure("record-limit")
                        return
                line_bytes=0
                line_nonblank=False
                result["partial_final_line_bytes"]=0

    try:
        child=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                               env={**os.environ,"LC_ALL":"C"})
        for name,stream in (("stdout",child.stdout),("stderr",child.stderr)):
            os.set_blocking(stream.fileno(),False)
            selector.register(stream,selectors.EVENT_READ,name)
            streams[name]=stream
        while selector.get_map() and result["failure"] is None:
            if time.monotonic_ns()>=deadline:
                result["timeout"]=True
                set_failure("deadline")
                break
            events=selector.select(remaining())
            if not events:
                if time.monotonic_ns()>=deadline:
                    result["timeout"]=True
                    set_failure("deadline")
                continue
            for key,_ in events:
                name=key.data
                allowance=(stdout_limit if name=="stdout" else stderr_limit)-len(chunks[name])
                if allowance<=0:
                    result["limit"]=True
                    set_failure(name+"-byte-limit")
                    break
                try:
                    data=os.read(key.fd,min(65536,allowance))
                except BlockingIOError:
                    continue
                except OSError:
                    set_failure("capture-io")
                    break
                if not data:
                    result[name+"_eof"]=True
                    selector.unregister(key.fileobj)
                    key.fileobj.close()
                    continue
                chunks[name].extend(data)
                if len(chunks[name])>= (stdout_limit if name=="stdout" else stderr_limit):
                    result["limit"]=True
                    set_failure(name+"-byte-limit")
                    break
                if name=="stdout":
                    consume_stdout(data)
                    if result["failure"] is not None:
                        break
        if result["failure"] is None:
            if not result["stdout_eof"] or not result["stderr_eof"]:
                set_failure("incomplete-stream")
            elif line_limit is not None and line_bytes:
                set_failure("partial-final-record")
            else:
                remain=remaining()
                if remain<=0:
                    result["timeout"]=True
                    set_failure("deadline")
                else:
                    try:
                        child.wait(timeout=remain)
                    except subprocess.TimeoutExpired:
                        result["timeout"]=True
                        set_failure("deadline")
    except OSError:
        set_failure("capture-spawn-or-io")
    finally:
        if child is not None and child.poll() is None:
            result["stop_requested"]=True
            try:
                child.kill()
                child.wait(timeout=remaining())
            except (OSError,subprocess.TimeoutExpired):
                pass
        for stream in streams.values():
            try: stream.close()
            except OSError: pass
        selector.close()
        if child is not None:
            result["exit"]=child.returncode
            result["child_reaped"]=child.returncode is not None
        if not result["child_reaped"]:
            set_failure("termination-unproven")
        result["elapsed_ns"]=time.monotonic_ns()-started
        if result["elapsed_ns"]>=deadline_seconds*1000000000:
            result["timeout"]=True
            set_failure("deadline")
        result["stdout"]=bytes(chunks["stdout"])
        result["stderr"]=bytes(chunks["stderr"])
        result["stdout_bytes"]=len(result["stdout"])
        result["stderr_bytes"]=len(result["stderr"])
        result["complete"]=(result["failure"] is None and result["stdout_eof"] and
                            result["stderr_eof"] and result["child_reaped"] and
                            not result["timeout"] and not result["limit"])
    return result

def command_ok(result):
    return result["complete"] and result["exit"]==0 and result["stderr_bytes"]==0

def systemd_show(manager,name,properties):
    command=["systemctl"]+(["--user"] if manager=="user" else [])+["show",name,"--property="+",".join(properties)]
    result=run_bounded(command)
    if not command_ok(result):
        raise ValueError("systemd-command-invalid")
    values={}
    try:
        lines=result["stdout"].decode("utf-8").splitlines()
    except UnicodeDecodeError:
        raise ValueError("systemd-output-encoding")
    for line in lines:
        if "=" not in line: raise ValueError("systemd-output-line")
        key,value=line.split("=",1)
        if key in values or key not in properties: raise ValueError("systemd-output-keys")
        values[key]=value
    if set(values)!=set(properties): raise ValueError("systemd-output-property-set")
    return values,command_evidence(result)

def in_build_cgroup(expected):
    if (not isinstance(expected,str) or expected=="/" or not expected.startswith("/") or
            expected.startswith("//") or posixpath.normpath(expected)!=expected or
            "/../" in expected or expected.endswith("/..")):
        raise ValueError("build-cgroup-invalid")
    found=False
    for raw in open("/proc/self/cgroup",encoding="ascii"):
        fields=raw.rstrip("\n").rsplit(":",1)
        if len(fields)!=2: raise ValueError("build-cgroup-row")
        observed=fields[1]
        if not observed.startswith("/") or posixpath.normpath(observed)!=observed:
            raise ValueError("build-cgroup-row")
        if observed==expected or observed.startswith(expected+"/"):
            found=True
    return found

def parse_probe(raw,boot):
    try:
        text=raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("probe-encoding")
    if not text.endswith("\n") or text.count("\n")!=1:
        raise ValueError("probe-count")
    value=json.loads(text,object_pairs_hook=pairs,parse_constant=reject_constant)
    required={"__REALTIME_TIMESTAMP","__CURSOR","_BOOT_ID","_TRANSPORT","MESSAGE"}
    if not isinstance(value,dict) or not required.issubset(value):
        raise ValueError("probe-fields")
    if (not isinstance(value["__REALTIME_TIMESTAMP"],str) or
            not re.fullmatch(r"[0-9]+",value["__REALTIME_TIMESTAMP"]) or
            int(value["__REALTIME_TIMESTAMP"])<=0 or
            not isinstance(value["__CURSOR"],str) or not value["__CURSOR"] or
            normalized_boot(value["_BOOT_ID"])!=boot or value["_TRANSPORT"]!="kernel" or
            not isinstance(value["MESSAGE"],str)):
        raise ValueError("probe-contract")

def parse_range(raw,boot,since_us,until_us,capture_count):
    try:
        text=raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("range-encoding")
    if text and not text.endswith("\n"):
        raise ValueError("range-partial-final-record")
    count=0
    oom=0
    pattern=re.compile(r"out of memory|oom[-_ ]?kill|killed process",re.I)
    for raw_line in text.splitlines(keepends=True):
        if not raw_line.endswith("\n") or not raw_line.strip():
            raise ValueError("range-jsonl-line")
        value=json.loads(raw_line,object_pairs_hook=pairs,parse_constant=reject_constant)
        required={"__REALTIME_TIMESTAMP","__CURSOR","_BOOT_ID","_TRANSPORT","MESSAGE"}
        if not isinstance(value,dict) or not required.issubset(value):
            raise ValueError("range-fields")
        stamp=value["__REALTIME_TIMESTAMP"]
        if (not isinstance(stamp,str) or not re.fullmatch(r"[0-9]+",stamp) or int(stamp)<=0 or
                not isinstance(value["__CURSOR"],str) or not value["__CURSOR"] or
                normalized_boot(value["_BOOT_ID"])!=boot or value["_TRANSPORT"]!="kernel" or
                not isinstance(value["MESSAGE"],str)):
            raise ValueError("range-contract")
        point=int(stamp)
        if point<since_us or point>until_us:
            raise ValueError("range-outside-window")
        count+=1
        if count>=100000:
            raise ValueError("range-record-limit")
        if pattern.search(value["MESSAGE"]):
            oom+=1
    if count!=capture_count:
        raise ValueError("range-capture-count-mismatch")
    return count,oom

def parse_container(raw,name,exception,drained,now_ns):
    try:
        text=raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("container-encoding")
    if not text.endswith("\n") or text.count("\n")!=1:
        raise ValueError("container-line")
    fields=text[:-1].split("\t")
    if len(fields)!=14:
        raise ValueError("container-columns")
    ident,running,restarting,oom,health,restarts,project,image_id,exit_code,status,paused,dead,started,finished=fields
    if (not re.fullmatch(r"[0-9a-f]{64}",ident) or running not in ("true","false") or
            restarting not in ("true","false") or oom not in ("true","false") or
            not re.fullmatch(r"[0-9]+",restarts) or project!="lagrange-station" or
            not re.fullmatch(r"sha256:[0-9a-f]{64}",image_id) or not re.fullmatch(r"[0-9]+",exit_code)):
        raise ValueError("container-fields")
    restart_count=int(restarts)
    is_research=(exception is not None and name=="lagrange-station-research-worker-1")
    if is_research:
        grant=exception["binding"]["fields"]
        interval=30*1000000000
        elapsed=now_ns-exception["observed_ns"]
        if elapsed<0: raise ValueError("research-time")
        restart_limit=grant["initial_restart_count"]+(elapsed+interval-1)//interval+2
        if (ident!=grant["container_id"] or image_id!=grant["image_id"] or running!="true" or
                oom!="false" or health not in ("healthy","unhealthy","starting") or
                (restarting=="true" and exit_code!="2") or
                (restarting=="false" and exit_code not in ("0","2")) or
                not grant["initial_restart_count"]<=restart_count<=restart_limit):
            raise ValueError("research-container-invalid")
        return {
            "id":ident,"running":running,"restarting":restarting,"oom_killed":oom,
            "health_status":health,"restart_count":restart_count,"project":project,
            "image_id":image_id,"exit_code":int(exit_code),"monitored_at_unix_ns":now_ns,
            "monitored_at_utc":datetime.datetime.fromtimestamp(now_ns//1000000000,datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "restart_limit":restart_limit
        }
    drained_spec=drained["by_name"].get(name) if drained is not None else None
    if drained_spec is not None:
        if status!="exited" or paused!="false" or dead!="false":
            raise ValueError("drained-readers-state-invalid")
        started_ns=docker_timestamp(started)
        finished_ns=docker_timestamp(finished)
        if (running!="false" or restarting!="false" or
                dead!="false" or oom!="false" or health not in ("healthy","unhealthy","starting","absent") or
                started_ns>finished_ns or finished_ns>drained["observed_ns"]):
            raise ValueError("drained-readers-state-invalid")
        expected={
            "id":drained_spec["container_id"],"running":"false","restarting":"false",
            "oom_killed":"false","health_status":drained_spec["health_status"],
            "restart_count":drained_spec["restart_count"],"project":drained["project"],
            "image_id":drained_spec["image_id"],"exit_code":drained_spec["exit_code"],
            "status":"exited","paused":"false","dead":"false",
            "started_at_utc":drained_spec["started_at_utc"],
            "finished_at_utc":drained_spec["finished_at_utc"]
        }
        observed={
            "id":ident,"running":running,"restarting":restarting,"oom_killed":oom,
            "health_status":health,"restart_count":restart_count,"project":project,
            "image_id":image_id,"exit_code":int(exit_code),"status":status,
            "paused":paused,"dead":dead,"started_at_utc":started,
            "finished_at_utc":finished
        }
        if observed!=expected:
            raise ValueError("drained-readers-state-invalid")
        return observed
    if (running,restarting,oom,health,exit_code)!=("true","false","false","healthy","0"):
        raise ValueError("container-health-invalid")
    return {
        "id":ident,"running":running,"restarting":restarting,"oom_killed":oom,
        "health_status":health,"restart_count":restart_count,"project":project,
        "image_id":image_id,"exit_code":0
    }

def state_sample_valid(sample,exception):
    required={"id","running","restarting","oom_killed","health_status","restart_count","project",
              "image_id","exit_code","monitored_at_unix_ns","monitored_at_utc","restart_limit"}
    if not isinstance(sample,dict) or set(sample)!=required:
        raise ValueError("research-state-schema")
    grant=exception["binding"]["fields"]
    if sample["id"]!=grant["container_id"] or sample["image_id"]!=grant["image_id"]:
        raise ValueError("research-state-identity")
    if (sample["running"]!="true" or sample["oom_killed"]!="false" or
            sample["health_status"] not in ("healthy","unhealthy","starting") or
            sample["restarting"] not in ("true","false") or
            sample["project"]!="lagrange-station" or
            type(sample["restart_count"]) is not int or type(sample["restart_limit"]) is not int or
            type(sample["exit_code"]) is not int or type(sample["monitored_at_unix_ns"]) is not int or
            not isinstance(sample["monitored_at_utc"],str) or
            sample["monitored_at_unix_ns"]<exception["observed_ns"] or
            sample["monitored_at_unix_ns"]>=exception["expires_ns"]):
        raise ValueError("research-state-fields")
    expected_utc=datetime.datetime.fromtimestamp(
        sample["monitored_at_unix_ns"]//1000000000,datetime.timezone.utc
    ).strftime("%Y-%m-%dT%H:%M:%SZ")
    if sample["monitored_at_utc"]!=expected_utc:
        raise ValueError("research-state-time")
    if ((sample["restarting"]=="true" and sample["exit_code"]!=2) or
            (sample["restarting"]=="false" and sample["exit_code"] not in (0,2))):
        raise ValueError("research-state-exit")
    interval=30*1000000000
    limit=grant["initial_restart_count"]+((sample["monitored_at_unix_ns"]-exception["observed_ns"])+interval-1)//interval+2
    if sample["restart_limit"]!=limit or not grant["initial_restart_count"]<=sample["restart_count"]<=limit:
        raise ValueError("research-state-restart")

def load_state():
    if not os.path.lexists(state_path):
        return None
    raw=owned_regular(state_path,1024*1024)
    value=json.loads(raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=reject_constant)
    if raw!=canonical(value):
        raise ValueError("gate-state-not-canonical")
    return value

def write_state(value):
    data=canonical(value)
    fd,temporary=tempfile.mkstemp(prefix=".gate-state-",dir=gate_dir)
    try:
        os.fchmod(fd,0o600)
        with os.fdopen(fd,"wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary,state_path)
    except BaseException:
        try: os.close(fd)
        except OSError: pass
        try: os.unlink(temporary)
        except OSError: pass
        raise

def next_state(old,boot,since_us,since,unit_selected,container_selected,exception,drained):
    base={"format":"lagrange-build-gate-state-v2","boot_id":boot,"journal_since":since,
          "journal_since_us":since_us,"units":unit_selected,"containers":container_selected}
    research_name="lagrange-station-research-worker-1"
    drained_state_names=set(drained["by_name"]) if drained is not None else set()
    if old is None:
        if exception is not None:
            base["research_exception"]={
                "binding":exception["binding"],"first_observation":container_selected[research_name],
                "latest_observation":container_selected[research_name]
            }
        if drained is not None:
            base["drained_readers_attestation"]={
                "binding":drained["binding"],
                "first_observation":{name:container_selected[name] for name in drained_state_names},
                "latest_observation":{name:container_selected[name] for name in drained_state_names}
            }
        return base
    has_exception=exception is not None
    has_drained=drained is not None
    old_has_exception="research_exception" in old
    old_has_drained="drained_readers_attestation" in old
    if old_has_exception and not has_exception:
        raise ValueError("research-exception-removed")
    if has_exception and not old_has_exception:
        raise ValueError("research-exception-added")
    if old_has_drained and not has_drained:
        raise ValueError("drained-readers-attestation-removed")
    if has_drained and not old_has_drained:
        raise ValueError("drained-readers-attestation-added")
    base_keys=set(base)
    optional=(
        ({"research_exception"} if has_exception else set()) |
        ({"drained_readers_attestation"} if has_drained else set())
    )
    if set(old)!=(base_keys|optional):
        raise ValueError("gate-state-schema")
    if (old.get("format")!="lagrange-build-gate-state-v2" or old["boot_id"]!=boot or
            old["journal_since_us"]!=since_us or old["journal_since"]!=since):
        raise ValueError("gate-origin-changed")
    if old["units"]!=unit_selected or set(old["containers"])!=set(container_selected):
        raise ValueError("gate-identity-changed")
    if not has_exception and not has_drained:
        if old["containers"]!=container_selected:
            raise ValueError("container-identity-changed")
        return old
    if has_exception:
        prior=old["research_exception"]
        if not isinstance(prior,dict) or set(prior)!={"binding","first_observation","latest_observation"}:
            raise ValueError("research-exception-state")
        if prior["binding"]!=exception["binding"]:
            raise ValueError("research-exception-binding-changed")
        first=prior["first_observation"]
        latest=prior["latest_observation"]
        current=container_selected[research_name]
        if old["containers"].get(research_name)!=first:
            raise ValueError("research-exception-origin-changed")
        for sample in (first,latest,current):
            state_sample_valid(sample,exception)
        for name,value in container_selected.items():
            if name!=research_name and old["containers"].get(name)!=value:
                raise ValueError("container-identity-changed")
        if (current["monitored_at_unix_ns"]<latest["monitored_at_unix_ns"] or
                current["restart_count"]<latest["restart_count"]):
            raise ValueError("research-restart-or-time-decreased")
    if has_drained:
        prior=old["drained_readers_attestation"]
        if (not isinstance(prior,dict) or
                set(prior)!={"binding","first_observation","latest_observation"}):
            raise ValueError("drained-readers-state-schema")
        if prior["binding"]!=drained["binding"]:
            raise ValueError("drained-readers-attestation-binding-changed")
        first=prior["first_observation"]
        latest=prior["latest_observation"]
        if (not isinstance(first,dict) or not isinstance(latest,dict) or
                set(first)!=drained_state_names or set(latest)!=drained_state_names):
            raise ValueError("drained-readers-state-schema")
        for name in drained_state_names:
            if (old["containers"].get(name)!=first[name] or
                    first[name]!=latest[name] or container_selected.get(name)!=first[name]):
                raise ValueError("drained-readers-state-changed")
        for name,value in container_selected.items():
            if name not in drained_state_names and old["containers"].get(name)!=value:
                raise ValueError("container-identity-changed")
    next_value=json.loads(json.dumps(old,sort_keys=True,separators=(",",":")))
    if has_exception:
        next_value["research_exception"]["latest_observation"]=container_selected[research_name]
    if has_drained:
        next_value["drained_readers_attestation"]["latest_observation"]={
            name:container_selected[name] for name in drained_state_names
        }
    return next_value

try:
    owned_directory(gate_dir)
    if previous!=0:
        fail("previous-step-failed")
    try:
        run_record=load_run_record()
    except (OSError,ValueError,UnicodeError,json.JSONDecodeError):
        fail("run-record-invalid")
    namespace=run_record.get("cache_namespace")
    execution_mode=run_record.get("execution_mode","production")
    if (namespace!=os.environ.get("RBL_GATE_NAMESPACE") or
            execution_mode!=os.environ.get("RBL_GATE_EXECUTION_MODE","production")):
        fail("gate-namespace-changed")
    hosted=(execution_mode=="hosted")
    if hosted:
        unit=""
        manager="hosted-runner"
        units=[]
        containers=[]
    else:
        unit=os.environ.get("RELEASE_BUILD_SYSTEMD_UNIT","")
        manager=os.environ.get("RELEASE_BUILD_SYSTEMD_MANAGER","system")
        if manager not in ("system","user") or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:@-]*\.service",unit):
            fail("systemd-binding-invalid")
        units=valid_list(os.environ.get("RELEASE_BUILD_HEALTH_UNITS",""),"unit")
        containers=valid_list(os.environ.get("RELEASE_BUILD_HEALTH_CONTAINERS",""),"container")
    try:
        drained_binding=current_drained_binding()
        run_drained_binding=load_run_attestation()
    except (OSError,ValueError,UnicodeError,json.JSONDecodeError):
        fail("drained-readers-attestation-invalid")
    if drained_binding is None and run_drained_binding is not None:
        fail("drained-readers-attestation-removed")
    if drained_binding is not None and run_drained_binding is None:
        fail("drained-readers-attestation-added")
    if drained_binding is not None and drained_binding!=run_drained_binding:
        evidence["drained_readers_attestation"]=drained_binding
        fail("drained-readers-attestation-binding-changed")
    try:
        drained=prepare_drained(drained_binding)
    except (KeyError,TypeError,ValueError):
        fail("drained-readers-attestation-invalid")
    if drained is not None:
        evidence["drained_readers_attestation"]=drained["binding"]
        if (set(containers)!=full_container_inventory or len(containers)!=11 or
                any(name not in containers for name in drained_names)):
            fail("drained-readers-container-inventory-invalid")
    if hosted and (drained is not None or os.environ.get("RELEASE_BUILD_RESEARCH_EXCEPTION","")):
        fail("hosted-build-attestation-forbidden")
    now_ns=time.time_ns()
    try:
        exception=secure_exception(os.environ.get("RELEASE_BUILD_RESEARCH_EXCEPTION",""),now_ns)
    except (OSError,ValueError,UnicodeError,json.JSONDecodeError,OverflowError):
        fail("research-exception-invalid")
    if exception is not None:
        evidence["research_exception"]=exception["binding"]
    if exception is not None and drained is not None:
        fail("drained-readers-attestation-mutually-exclusive")
    try:
        resource_policy,resource_policy_hash=load_resource_policy()
        evidence["resource_policy_sha256"]=resource_policy_hash
        observation=resource_policy["read_observation"]()
        resource_reason=resource_policy["failure_reason"](observation)
    except Exception:
        fail("resource-observation-invalid")
    evidence["mem_available_kib"]=observation["MemAvailable"]
    evidence["swap_free_kib"]=observation["SwapFree"]
    evidence["memory_psi_some_avg10"]=observation["memory_psi_some_avg10"]
    evidence["memory_psi_full_avg10"]=observation["memory_psi_full_avg10"]
    if resource_reason is not None:
        fail(resource_reason)
    process=run_bounded(["ps","-eo","comm="])
    evidence["process_scan"]=command_evidence(process)
    if not command_ok(process):
        fail("process-scan-failed")
    try:
        process_names=[item.strip() for item in process["stdout"].decode("utf-8").splitlines() if item.strip()]
    except UnicodeDecodeError:
        fail("process-scan-failed")
    if any(item in ("cargo","rustc","rustdoc") for item in process_names):
        fail("compiler-process-active")
    if hosted:
        try:
            hosted_policy,hosted_policy_hash=load_hosted_policy(run_record)
            evidence["hosted_runner"]=hosted_identity(hosted_policy)
            hosted_cohort_inventory(hosted_policy)
            evidence["hosted_isolation"]["policy_sha256"]=hosted_policy_hash
        except (OSError,ValueError,KeyError,TypeError,UnicodeError,json.JSONDecodeError):
            fail("hosted-runner-or-isolation-invalid")
        evidence["build_unit"]={"manager":"github-hosted-runner","selected":{"mode":"foreground"},"command":empty_command}
        unit_selected={}
    else:
        build_properties=["LoadState","ActiveState","SubState","ExecMainStatus","MainPID","ControlGroup","Nice","IOSchedulingClass","IOSchedulingPriority"]
        build,build_command=systemd_show(manager,unit,build_properties)
        evidence["build_unit"]={"manager":manager,"selected":build,"command":build_command}
        if (build["LoadState"],build["ActiveState"],build["SubState"],build["ExecMainStatus"])!=("loaded","active","running","0"):
            fail("build-service-not-running")
        decimal(build["MainPID"],positive=True)
        nice=decimal(build["Nice"])
        io_priority=decimal(build["IOSchedulingPriority"])
        if not 1<=nice<=19:
            fail("build-service-priority-invalid")
        if build["IOSchedulingClass"] in ("idle","3"):
            pass
        elif build["IOSchedulingClass"] in ("best-effort","2") and 5<=io_priority<=7:
            pass
        else:
            fail("build-service-priority-invalid")
        if not in_build_cgroup(build["ControlGroup"]):
            fail("apply-not-running-inside-build-service")
        unit_selected={}
        for name in units:
            selected,command=systemd_show("system",name,["LoadState","ActiveState","SubState","ExecMainStatus","MainPID","NRestarts"])
            evidence["units"][name]={"selected":selected,"command":command,"manager":"system"}
            if ((selected["LoadState"],selected["ActiveState"],selected["SubState"],selected["ExecMainStatus"])!=
                    ("loaded","active","running","0")):
                fail("systemd-health-invalid")
            decimal(selected["MainPID"],positive=True)
            decimal(selected["NRestarts"])
            unit_selected[name]=selected
    boot=normalized_boot(open("/proc/sys/kernel/random/boot_id",encoding="ascii").read().strip())
    try:
        old=load_state()
    except (OSError,ValueError,UnicodeError,json.JSONDecodeError):
        fail("gate-identity-changed")
    if old is not None:
        if not isinstance(old,dict):
            fail("gate-state-invalid")
        since_us=old.get("journal_since_us")
        since=old.get("journal_since")
        if type(since_us) is not int or since_us<0 or since!=utc_text(since_us):
            fail("gate-origin-changed")
        if old.get("boot_id")!=boot:
            fail("gate-origin-changed")
    else:
        since_us=now_ns//1000-1800*1000000
        since=utc_text(since_us)
    until_us=now_ns//1000
    until=utc_text(until_us)
    evidence["journal"].update({"boot_id":boot,"since":since,"since_us":since_us,"until":until})
    probe=run_bounded(["journalctl","-k","-b","--no-pager","-o","json","-n","1"])
    evidence["journal"]["probe"]=command_evidence(probe)
    if not command_ok(probe):
        evidence["journal"]["status"]="FAIL"
        fail("kernel-journal-unestablished")
    try:
        parse_probe(probe["stdout"],boot)
    except (ValueError,UnicodeError,json.JSONDecodeError):
        evidence["journal"]["status"]="FAIL"
        fail("kernel-journal-unestablished")
    scan=run_bounded(["journalctl","-k","-b","--no-pager","-o","json","--since",since,"--until",until,"--no-tail"],
                     stdout_limit=64*1024*1024,stderr_limit=64*1024,deadline_seconds=10,
                     line_limit=1024*1024,record_limit=100000)
    evidence["journal"]["range"]=command_evidence(scan)
    if not command_ok(scan):
        evidence["journal"]["status"]="FAIL"
        fail("journal-range-invalid")
    try:
        journal_count,oom_count=parse_range(scan["stdout"],boot,since_us,until_us,scan["record_count"])
    except (ValueError,UnicodeError,json.JSONDecodeError):
        evidence["journal"]["status"]="FAIL"
        fail("journal-range-invalid")
    evidence["journal"]["count"]=journal_count
    evidence["journal"]["oom_count"]=oom_count
    if oom_count:
        evidence["journal"]["status"]="FAIL"
        fail("kernel-oom-observed")
    evidence["journal"]["status"]="PASS"
    container_selected={}
    if not hosted:
        docker_format='{{.Id}}{{printf "\t"}}{{.State.Running}}{{printf "\t"}}{{.State.Restarting}}{{printf "\t"}}{{.State.OOMKilled}}{{printf "\t"}}{{if .State.Health}}{{.State.Health.Status}}{{else}}absent{{end}}{{printf "\t"}}{{.RestartCount}}{{printf "\t"}}{{if index .Config.Labels "com.docker.compose.project"}}{{index .Config.Labels "com.docker.compose.project"}}{{else}}absent{{end}}{{printf "\t"}}{{.Image}}{{printf "\t"}}{{.State.ExitCode}}{{printf "\t"}}{{.State.Status}}{{printf "\t"}}{{.State.Paused}}{{printf "\t"}}{{.State.Dead}}{{printf "\t"}}{{.State.StartedAt}}{{printf "\t"}}{{.State.FinishedAt}}'
        for name in containers:
            inspected=run_bounded(["docker","inspect","--type","container","--format",docker_format,name])
            evidence["containers"][name]={"command":command_evidence(inspected),"selected":None}
            if not command_ok(inspected):
                fail("container-inspect-failed")
            try:
                selected=parse_container(inspected["stdout"],name,exception,drained,now_ns)
            except (ValueError,UnicodeError):
                fail("drained-readers-state-invalid" if drained is not None and name in drained_names else
                     "container-health-invalid")
            evidence["containers"][name]["selected"]=selected
            container_selected[name]=selected
    try:
        next_value=next_state(old,boot,since_us,since,unit_selected,container_selected,exception,drained)
    except ValueError as error:
        state_reason={
            "research-exception-removed":"research-exception-removed",
            "research-exception-added":"research-exception-added",
            "research-exception-binding-changed":"research-exception-binding-changed",
            "research-restart-or-time-decreased":"research-restart-or-time-decreased",
            "drained-readers-attestation-removed":"drained-readers-attestation-removed",
            "drained-readers-attestation-added":"drained-readers-attestation-added",
            "drained-readers-attestation-binding-changed":"drained-readers-attestation-binding-changed",
            "drained-readers-state-changed":"drained-readers-state-changed",
            "drained-readers-state-schema":"drained-readers-state-schema",
        }.get(str(error),"gate-identity-changed")
        fail(state_reason)
    write_state(next_value)
    record_pass()
except GateFailure:
    raise SystemExit(1)
except (OSError,ValueError,KeyError,TypeError,UnicodeError,json.JSONDecodeError,OverflowError):
    try:
        fail("observation-invalid")
    except GateFailure:
        raise SystemExit(1)
PY
}

release_build_layout_archive_scan() {
  rbl_archive=$1
  rbl_image_id=$2
  rbl_platform=$3
  rbl_commit=$4
  rbl_request=$5
  rbl_result=$6
  RBL_ARCHIVE=$rbl_archive RBL_IMAGE_ID=$rbl_image_id RBL_PLATFORM=$rbl_platform \
  RBL_COMMIT=$rbl_commit RBL_REQUEST=$rbl_request RBL_RESULT=$rbl_result python3 - <<'PY'
import gzip, hashlib, io, json, os, posixpath, re, stat, tarfile, tempfile

def canonical_host_path(value):
    # Reject aliases before reading any input or creating a verification result.
    # Normalizing here would hide a violation of the public path contract.
    if (not os.path.isabs(value) or
            any(ord(ch)<32 or ord(ch)==127 for ch in value) or
            os.path.normpath(value)!=value or os.path.realpath(value)!=value):
        raise SystemExit("host-path-not-canonical")
    return value

archive=canonical_host_path(os.environ["RBL_ARCHIVE"])
request_path=canonical_host_path(os.environ["RBL_REQUEST"])
result_path=canonical_host_path(os.environ["RBL_RESULT"])
image_id=os.environ["RBL_IMAGE_ID"]
platform=os.environ["RBL_PLATFORM"]
commit=os.environ["RBL_COMMIT"]
if not re.fullmatch(r"sha256:[0-9a-f]{64}",image_id): raise SystemExit("image-id-invalid")
if platform!="linux/amd64" or not re.fullmatch(r"[0-9a-f]{40}",commit): raise SystemExit("binding-invalid")
for path in (archive,request_path):
    info=os.lstat(path)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode): raise SystemExit("input-not-regular")
if os.path.lexists(result_path): raise SystemExit("result-already-exists")
parent=os.path.dirname(result_path)
if not os.path.isdir(parent) or os.path.islink(parent): raise SystemExit("result-parent-invalid")

def pairs(items):
    result={}
    for key,value in items:
        if key in result: raise ValueError("duplicate-json-key")
        result[key]=value
    return result
def reject_constant(value): raise ValueError("non-finite-json-number")
request_raw=open(request_path,"rb").read()
request=json.loads(request_raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=reject_constant)
if not isinstance(request,dict) or set(request)!={"format","files","nonempty_directories"} or request["format"]!="lagrange-image-files-v1" or not isinstance(request["files"],list) or not request["files"] or not isinstance(request["nonempty_directories"],list):
    raise SystemExit("request-schema-invalid")
def canonical_path(value):
    if not isinstance(value,str) or not value or value.startswith("/") or "\\" in value or value.endswith("/") or "\x00" in value or posixpath.normpath(value)!=value or value=="." or value.startswith("../") or "/../" in value or value.endswith("/..") or "/./" in value or value.endswith("/."):
        raise ValueError("image-path-invalid")
    parts=value.split("/")
    if any(not part or part in (".","..") for part in parts): raise ValueError("image-path-invalid")
    return value
files={}
for item in request["files"]:
    if not isinstance(item,dict) or set(item)!={"path","sha256","executable","elf","contains_hex"}: raise SystemExit("file-requirement-schema-invalid")
    path=canonical_path(item["path"])
    if path in files: raise SystemExit("duplicate-file-path")
    digest=item["sha256"]
    if digest is not None and (not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest)): raise SystemExit("file-sha256-invalid")
    if type(item["executable"]) is not bool or type(item["elf"]) is not bool or not isinstance(item["contains_hex"],list):
        raise SystemExit("file-requirement-type-invalid")
    patterns=[]
    for literal in item["contains_hex"]:
        if not isinstance(literal,str) or not literal or len(literal)%2 or not re.fullmatch(r"[0-9a-f]+",literal):
            raise SystemExit("file-literal-invalid")
        patterns.append(bytes.fromhex(literal))
    files[path]={"sha256":digest,"executable":item["executable"],"elf":item["elf"],"patterns":patterns}
directories=[]
for item in request["nonempty_directories"]:
    path=canonical_path(item)
    if path in directories: raise SystemExit("duplicate-directory-path")
    directories.append(path)
requested=list(files)+directories
for file_path in files:
    if file_path in directories:
        raise SystemExit("file-directory-path-conflict")
    for other_file in files:
        if other_file != file_path and other_file.startswith(file_path+"/"):
            raise SystemExit("regular-file-parent-path-conflict")
    for directory_path in directories:
        if directory_path.startswith(file_path+"/"):
            raise SystemExit("regular-file-parent-path-conflict")

def file_hash(path):
    digest=hashlib.sha256()
    with open(path,"rb") as handle:
        for chunk in iter(lambda:handle.read(1024*1024),b""): digest.update(chunk)
    return digest.hexdigest()
archive_info=os.stat(archive)
archive_sha=file_hash(archive)

def tar_name(raw,is_dir=False):
    if not isinstance(raw,str) or not raw or "\x00" in raw or "\\" in raw or raw.startswith("/") or raw.startswith("./") or "//" in raw:
        raise ValueError("tar-path-invalid")
    if is_dir:
        raw=raw.rstrip("/")
    if not raw or posixpath.normpath(raw)!=raw or raw=="." or raw.startswith("../") or "/../" in raw or raw.endswith("/..") or "/./" in raw or raw.endswith("/."):
        raise ValueError("tar-path-invalid")
    return raw

tmp=tempfile.TemporaryDirectory(prefix=".release-image-scan-",dir=parent)
blobs={}
try:
    with tarfile.open(archive,mode="r|*") as outer:
        seen=set()
        for member in outer:
            name=tar_name(member.name,member.isdir())
            if name in seen: raise SystemExit("archive-duplicate-entry")
            seen.add(name)
            if member.isdir(): continue
            if not member.isfile(): raise SystemExit("archive-special-entry")
            stream=outer.extractfile(member)
            if stream is None: raise SystemExit("archive-member-unreadable")
            fd,path=tempfile.mkstemp(prefix="blob-",dir=tmp.name)
            size=0
            with os.fdopen(fd,"wb") as handle:
                while True:
                    chunk=stream.read(1024*1024)
                    if not chunk: break
                    size+=len(chunk); handle.write(chunk)
            if size != member.size: raise SystemExit("archive-member-size-mismatch")
            blobs[name]={"path":path,"size":size,"sha256":file_hash(path)}
    def blob_path(digest):
        if not isinstance(digest,str) or not re.fullmatch(r"sha256:[0-9a-f]{64}",digest): raise ValueError("descriptor-digest-invalid")
        name="blobs/sha256/"+digest[7:]
        if name not in blobs: raise ValueError("descriptor-blob-missing")
        return blobs[name]
    def digest_blob(digest):
        item=blob_path(digest)
        # A digest-named member is not bound merely by its pathname.  This is
        # also the root binding for direct manifest/index archives, which have
        # no parent descriptor to perform this check.
        if item["sha256"]!=digest[7:]: raise ValueError("digest-blob-binding-invalid")
        return item
    def descriptor(value):
        if not isinstance(value,dict) or not isinstance(value.get("digest"),str) or type(value.get("size")) is not int or value["size"]<0:
            raise ValueError("descriptor-invalid")
        item=digest_blob(value["digest"])
        if item["size"]!=value["size"]: raise ValueError("descriptor-binding-invalid")
        return item
    def read_item(item):
        with open(item["path"],"rb") as handle: return handle.read()
    def read_blob(digest):
        return read_item(digest_blob(digest))
    def load_json_blob(digest):
        return json.loads(read_blob(digest).decode("utf-8"),object_pairs_hook=pairs,parse_constant=reject_constant)
    index_bytes=None
    index_object=None
    index_item=blobs.get("index.json")
    # Docker save's top-level index has no descriptor.  Treat it as a root
    # only after its actual bytes match the supplied image ID; otherwise it is
    # not an authority for the selected image.
    if index_item is not None and index_item["sha256"]==image_id[7:]:
        index_bytes=read_item(index_item)
        index_object=json.loads(index_bytes.decode("utf-8"),object_pairs_hook=pairs,parse_constant=reject_constant)
    selected=[]
    visited=set()
    def is_attestation(desc):
        annotations=desc.get("annotations") or {}
        return annotations.get("vnd.docker.reference.type")=="attestation-manifest"
    def walk_index(digest,obj,depth=0):
        if depth>8 or digest in visited: raise ValueError("index-cycle-or-depth")
        visited.add(digest)
        if not isinstance(obj,dict) or obj.get("schemaVersion")!=2 or not isinstance(obj.get("manifests"),list) or not obj["manifests"]:
            raise ValueError("index-schema-invalid")
        candidates=[]
        for desc in obj["manifests"]:
            item=descriptor(desc)
            if is_attestation(desc): continue
            media=str(desc.get("mediaType",""))
            if "image.index" in media:
                child=load_json_blob(desc["digest"]); child_candidates=walk_index(desc["digest"],child,depth+1)
                candidates.extend(child_candidates); continue
            if "image.manifest" not in media and "manifest" not in media: continue
            p=desc.get("platform")
            if p is not None and (not isinstance(p,dict) or p.get("os")!="linux" or p.get("architecture")!="amd64"):
                continue
            candidates.append(desc["digest"])
        if not candidates: raise ValueError("runnable-manifest-missing")
        return candidates
    def resolve_manifest(digest):
        value=load_json_blob(digest)
        if not isinstance(value,dict) or value.get("schemaVersion")!=2 or not isinstance(value.get("config"),dict) or not isinstance(value.get("layers"),list):
            raise ValueError("manifest-schema-invalid")
        config_desc=value["config"]; descriptor(config_desc)
        layers=[]
        for item in value["layers"]:
            if not isinstance(item,dict): raise ValueError("layer-descriptor-invalid")
            layers.append(descriptor(item))
        config=load_json_blob(config_desc["digest"])
        if not isinstance(config,dict) or config.get("os")!="linux" or config.get("architecture")!="amd64": raise ValueError("config-platform-invalid")
        labels=((config.get("config") or {}).get("Labels") or {})
        if not isinstance(labels,dict) or labels.get("org.opencontainers.image.revision")!=commit: raise ValueError("config-revision-invalid")
        return digest,config_desc["digest"],layers
    config_root=False
    if index_object is not None and hashlib.sha256(index_bytes).hexdigest()==image_id[7:]:
        candidates=walk_index(image_id,index_object)
    elif "blobs/sha256/"+image_id[7:] in blobs:
        direct=load_json_blob(image_id)
        if isinstance(direct,dict) and "manifests" in direct:
            candidates=walk_index(image_id,direct)
        elif isinstance(direct,dict) and "config" in direct and "layers" in direct:
            candidates=[image_id]
        elif isinstance(direct,dict) and "rootfs" in direct and index_item is not None:
            # Docker's ImageID is the config hash, not the manifest hash.
            # Follow only index descriptors whose verified manifest names
            # that exact config; bind its ordered uncompressed layers below.
            config_root=True
            saved_index=json.loads(read_item(index_item).decode("utf-8"),object_pairs_hook=pairs,parse_constant=reject_constant)
            candidates=[]
            for digest in walk_index("sha256:"+index_item["sha256"],saved_index):
                value=load_json_blob(digest)
                if isinstance(value,dict) and isinstance(value.get("config"),dict) and value["config"].get("digest")==image_id:
                    candidates.append(digest)
        else:
            candidates=[]
    else:
        candidates=[]
    if len(set(candidates))!=1:
        if candidates: raise SystemExit("multiple-runnable-manifests")
        raise SystemExit("image-root-not-bound")
    manifest_digest,config_digest,layer_blobs=resolve_manifest(candidates[0])
    if config_root:
        config=load_json_blob(config_digest)
        rootfs=config.get("rootfs")
        if (config_digest!=image_id or not isinstance(rootfs,dict) or rootfs.get("type")!="layers" or
                not isinstance(rootfs.get("diff_ids"),list) or len(rootfs["diff_ids"])!=len(layer_blobs) or
                any(not isinstance(value,str) or not re.fullmatch(r"sha256:[0-9a-f]{64}",value) for value in rootfs["diff_ids"])):
            raise ValueError("descriptor-binding-invalid")
        for item,expected in zip(layer_blobs,rootfs["diff_ids"]):
            actual=hashlib.sha256()
            with open(item["path"],"rb") as handle:
                compressed=handle.read(2)==b"\x1f\x8b"
                handle.seek(0)
                stream=gzip.GzipFile(fileobj=handle) if compressed else handle
                try:
                    for chunk in iter(lambda:stream.read(1024*1024),b""): actual.update(chunk)
                finally:
                    if stream is not handle: stream.close()
            if "sha256:"+actual.hexdigest()!=expected: raise ValueError("descriptor-binding-invalid")

    patterns={literal for item in files.values() for literal in item["patterns"]}
    entries={"":{"kind":"dir","mode":0o755}}
    def remove_tree(path,layer_entries):
        for key in list(entries):
            if key and (key==path or key.startswith(path+"/")):
                del entries[key]
                layer_entries.discard(key)
    def remove_lower_tree(path,lower_entries,layer_entries):
        # OCI whiteout semantics hide the lower filesystem.  Additions in the
        # same tar layer remain visible regardless of tar member ordering.
        for key in list(entries):
            if key and key in lower_entries and key not in layer_entries and (not path or key==path or key.startswith(path+"/")):
                del entries[key]
    def ensure_parent(path,layer_entries):
        parent=posixpath.dirname(path)
        if not parent: return
        parts=parent.split("/")
        current=""
        for part in parts:
            current=part if not current else current+"/"+part
            old=entries.get(current)
            if old is None: entries[current]={"kind":"dir","mode":0o755}
            elif old["kind"]!="dir": raise ValueError("layer-parent-not-directory")
            # An upper-layer child makes its directory chain part of that
            # layer for whiteout/opaque precedence, even if the directory was
            # inherited rather than emitted as a separate tar member.
            layer_entries.add(current)
    def hardlink_target(name,raw_target):
        target=tar_name(raw_target)
        if target==name: raise SystemExit("layer-hardlink-self-target")
        current=""
        for part in target.split("/")[:-1]:
            current=part if not current else current+"/"+part
            ancestor=entries.get(current)
            if ancestor is None: raise SystemExit("layer-hardlink-target-missing")
            if ancestor["kind"]!="dir": raise SystemExit("layer-hardlink-target-parent-not-directory")
        target_entry=entries.get(target)
        if target_entry is None: raise SystemExit("layer-hardlink-target-missing")
        if target_entry["kind"]!="file": raise SystemExit("layer-hardlink-target-not-regular")
        return target
    def apply_layer(item):
        lower_entries=set(entries)
        layer_entries=set()
        source=open(item["path"],"rb")
        stream=source
        if open(item["path"],"rb").read(2)==b"\x1f\x8b":
            source.seek(0); stream=gzip.GzipFile(fileobj=source)
        else: source.seek(0)
        layer_seen=set()
        with tarfile.open(fileobj=stream,mode="r|") as layer:
            for member in layer:
                raw=member.name
                # Python tarfile exposes the conventional root directory
                # header as exactly ".".  It is the sole layer-only exception
                # to tar_name: no non-directory dot entry or dot-prefixed
                # descendant is accepted, and outer archive paths stay strict.
                if raw==".":
                    if not member.isdir(): raise SystemExit("layer-root-entry-not-directory")
                    name=""
                else:
                    name=tar_name(raw,member.isdir())
                if name in layer_seen: raise SystemExit("layer-duplicate-entry")
                layer_seen.add(name)
                base=posixpath.basename(name); parent=posixpath.dirname(name)
                if base==".wh..wh..opq":
                    remove_lower_tree(parent,lower_entries,layer_entries)
                    continue
                if base.startswith(".wh."):
                    target=posixpath.join(parent,base[4:]) if parent else base[4:]
                    if target in ("",".",".."): raise SystemExit("whiteout-target-invalid")
                    remove_lower_tree(target,lower_entries,layer_entries); continue
                if name:
                    ensure_parent(name,layer_entries)
                if member.isdir():
                    # A later directory entry updates that directory's metadata
                    # but does not hide lower descendants.  Only replacement of
                    # a non-directory ancestor removes its former tree.
                    existing=entries.get(name)
                    if existing is not None and existing["kind"]!="dir":
                        remove_tree(name,layer_entries)
                    entries[name]={"kind":"dir","mode":member.mode & 0o7777}
                    layer_entries.add(name)
                    continue
                if member.islnk():
                    if member.size!=0: raise SystemExit("layer-hardlink-body-invalid")
                    target=hardlink_target(name,member.linkname)
                    remove_tree(name,layer_entries)
                    # A hardlink is retained only as non-regular overlay state.
                    # Its target bytes are never copied into this entry, so it
                    # cannot satisfy a selected file or make a selected
                    # directory nonempty.
                    entries[name]={"kind":"hardlink","mode":member.mode & 0o7777,"target":target}
                    layer_entries.add(name)
                    continue
                if member.issym():
                    remove_tree(name,layer_entries); entries[name]={"kind":"symlink","mode":member.mode & 0o7777,"target":member.linkname}; layer_entries.add(name); continue
                if not member.isfile(): raise SystemExit("layer-special-entry")
                stream_member=layer.extractfile(member)
                if stream_member is None: raise SystemExit("layer-file-unreadable")
                digest=hashlib.sha256(); total=0; prefix=b""; tail=b""; found=set()
                first=True
                while True:
                    chunk=stream_member.read(1024*1024)
                    if not chunk: break
                    total+=len(chunk); digest.update(chunk)
                    if first: prefix=chunk[:64]; first=False
                    joined=tail+chunk
                    for literal in patterns:
                        if literal in joined: found.add(literal)
                    keep=max((len(x) for x in patterns),default=1)-1
                    tail=joined[-keep:] if keep else b""
                if total!=member.size: raise SystemExit("layer-file-size-mismatch")
                remove_tree(name,layer_entries)
                entries[name]={"kind":"file","mode":member.mode & 0o7777,"size":total,"sha256":digest.hexdigest(),
                  "elf":(len(prefix)>=20 and prefix[:4]==b"\x7fELF" and prefix[4]==2 and prefix[5]==1 and int.from_bytes(prefix[18:20],"little")==62),
                  "contains":found}
                layer_entries.add(name)
        try: stream.close()
        except Exception: pass
        source.close()
    for item in layer_blobs: apply_layer(item)
    def selected_entry(path):
        # A selected image path is never permitted to resolve through a
        # symlink.  Base-image links elsewhere remain representable, but they
        # cannot satisfy a binary or payload requirement.
        current=""
        for part in path.split("/")[:-1]:
            current=part if not current else current+"/"+part
            parent=entries.get(current)
            if parent is None: raise SystemExit("selected-parent-missing")
            if parent["kind"]=="symlink": raise SystemExit("selected-path-link")
            if parent["kind"]!="dir": raise SystemExit("selected-parent-not-directory")
        entry=entries.get(path)
        if entry is None: raise SystemExit("selected-path-missing")
        if entry["kind"]=="symlink": raise SystemExit("selected-path-link")
        return entry
    output_files={}
    for path,requirement in files.items():
        entry=selected_entry(path)
        if entry["kind"]!="file": raise SystemExit("selected-path-not-regular")
        if requirement["sha256"] is not None and requirement["sha256"]!=entry["sha256"]: raise SystemExit("selected-file-hash-mismatch")
        if requirement["executable"] and not (entry["mode"] & 0o111): raise SystemExit("selected-file-not-executable")
        if requirement["elf"] and not entry["elf"]: raise SystemExit("selected-file-not-elf64-x86-64")
        if any(literal not in entry["contains"] for literal in requirement["patterns"]): raise SystemExit("selected-file-literal-missing")
        output_files[path]={"sha256":entry["sha256"],"mode":format(entry["mode"],"04o"),"size":entry["size"],"elf":entry["elf"]}
    for path in directories:
        entry=selected_entry(path)
        if entry["kind"]!="dir": raise SystemExit("selected-directory-not-real")
        prefix=path+"/"
        if not any(value["kind"]=="file" and (key==path or key.startswith(prefix)) for key,value in entries.items()):
            raise SystemExit("selected-directory-empty")
    after=os.stat(archive)
    if (after.st_size,after.st_mtime_ns,after.st_ctime_ns)!=(archive_info.st_size,archive_info.st_mtime_ns,archive_info.st_ctime_ns):
        raise SystemExit("archive-changed-during-read")
    result={
      "format":"lagrange-image-files-result-v1","image_id":image_id,
      "manifest_digest":manifest_digest,"config_digest":config_digest,"platform":platform,
      "source_commit":commit,"archive_sha256":archive_sha,"request_sha256":hashlib.sha256(request_raw).hexdigest(),
      "files":{key:output_files[key] for key in sorted(output_files)},
      "nonempty_directories":sorted(directories)
    }
    data=(json.dumps(result,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8")
    fd=os.open(result_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as handle:
        handle.write(data); handle.flush(); os.fsync(handle.fileno())
finally:
    tmp.cleanup()
PY
}

rbl_product_request() {
  rbl_service=$1
  rbl_commit=$2
  rbl_bundle=$3
  rbl_request_path=$4
  rbl_expected_path=$5
  rbl_runtime_inventory_value=$(rbl_runtime_payload_inventory_current) || return 1
  RBL_SERVICE=$rbl_service RBL_COMMIT=$rbl_commit RBL_BUNDLE=$rbl_bundle \
  RBL_SOURCE_ROOT=$RELEASE_BUILD_LAYOUT_SOURCE_ROOT \
  RBL_LAYOUT=$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json \
  RBL_REQUEST_PATH=$rbl_request_path RBL_EXPECTED_PATH=$rbl_expected_path \
  RBL_RUNTIME_INVENTORY=$rbl_runtime_inventory_value \
  RBL_RUNTIME_FORMAT=$RBL_RUNTIME_INVENTORY_FORMAT \
  RBL_DOCKERIGNORE_HASH=$RBL_DOCKERIGNORE_SHA256 python3 - <<'PY'
import hashlib, json, os, posixpath, stat, struct

service=os.environ["RBL_SERVICE"]
commit=os.environ["RBL_COMMIT"]
source_root=os.path.abspath(os.environ["RBL_SOURCE_ROOT"])
layout=json.load(open(os.environ["RBL_LAYOUT"],encoding="utf-8"))
bundle=os.path.abspath(os.environ["RBL_BUNDLE"]) if os.environ["RBL_BUNDLE"] else None
runtime_inventory=json.loads(os.environ["RBL_RUNTIME_INVENTORY"])
if (runtime_inventory.get("format")!=os.environ["RBL_RUNTIME_FORMAT"] or
        runtime_inventory.get("dockerignore_sha256")!=os.environ["RBL_DOCKERIGNORE_HASH"]):
    raise SystemExit("product-runtime-inventory-invalid")

def canonical_image(value):
    if not isinstance(value,str) or not value.startswith("/") or value.endswith("/") or "\\" in value:
        raise SystemExit("product-image-path-invalid")
    rel=value[1:]
    if not rel or posixpath.normpath(rel)!=rel or rel=="." or rel.startswith("../") or "/../" in rel or "/./" in rel:
        raise SystemExit("product-image-path-invalid")
    if any(part in ("",".","..") for part in rel.split("/")): raise SystemExit("product-image-path-invalid")
    return rel

def source_rel(value):
    if not isinstance(value,str) or not value or value.startswith("/") or posixpath.normpath(value)!=value or value=="." or value.startswith("../") or "/../" in value:
        raise SystemExit("product-source-path-invalid")
    return value

def source_path(rel):
    rel=source_rel(rel)
    path=os.path.join(source_root,rel)
    if os.path.commonpath((source_root,os.path.abspath(path))) != source_root:
        raise SystemExit("product-source-escape")
    return path

def sha256_file(path):
    digest=hashlib.sha256()
    with open(path,"rb") as handle:
        for chunk in iter(lambda:handle.read(1024*1024),b""): digest.update(chunk)
    return digest.hexdigest()

def is_elf(path):
    with open(path,"rb") as handle: head=handle.read(20)
    return len(head)>=20 and head[:4]==b"\x7fELF" and head[4]==2 and head[5]==1 and struct.unpack("<H",head[18:20])[0]==62

files={}
expected={}
directories=set()

# These are the only source-payload modes changed by the frozen final-image
# recipes.  Keep source inventory modes intact; this table describes only the
# mode expected after the named Dockerfile instruction has run.
runtime_mode_transforms={
    ("db-role-bootstrap","database","deploy/db/migrate.sh","/usr/local/bin/lagrange-migrate"):0o755,
    ("db-role-bootstrap","database","deploy/db/bootstrap-roles.sh","/usr/local/bin/lagrange-bootstrap-roles"):0o755,
    ("db-role-bootstrap","database","deploy/db/daily-control.sh","/usr/local/bin/lagrange-daily-control"):0o755,
    ("db-migrate","database","deploy/db/migrate.sh","/usr/local/bin/lagrange-migrate"):0o755,
    ("db-migrate","database","deploy/db/bootstrap-roles.sh","/usr/local/bin/lagrange-bootstrap-roles"):0o755,
    ("db-migrate","database","deploy/db/daily-control.sh","/usr/local/bin/lagrange-daily-control"):0o755,
    ("paper-scheduler","paper","deploy/runtime/paper-runner-entrypoint","/usr/local/bin/paper-runner"):0o755,
}
runtime_mode_contracts={
    "database":{
        "dockerfile":"deploy/db/Dockerfile",
        "instruction":"RUN chmod 0755 /usr/local/bin/lagrange-migrate /usr/local/bin/lagrange-bootstrap-roles /usr/local/bin/lagrange-daily-control",
        "destinations":("/usr/local/bin/lagrange-migrate","/usr/local/bin/lagrange-bootstrap-roles","/usr/local/bin/lagrange-daily-control"),
    },
    "paper":{
        "dockerfile":"deploy/runtime/Dockerfile.paper-runner",
        "instruction":"RUN chmod 0755 /usr/local/bin/paper-runner /usr/local/bin/paper-runner-bin /usr/local/bin/owner-beta-paper-ops-native-bin",
        "destinations":("/usr/local/bin/paper-runner","/usr/local/bin/paper-runner-bin","/usr/local/bin/owner-beta-paper-ops-native-bin"),
    },
}

def service_runtime_group(name):
    record=layout.get("services",{}).get(name)
    if not isinstance(record,dict): return None
    if record.get("kind")=="database": return "database"
    if record.get("kind")=="rust":
        recipe=layout.get("recipes",{}).get(record.get("recipe"))
        if isinstance(recipe,dict): return recipe.get("runtime_payload")
    return None

for key,mode in runtime_mode_transforms.items():
    mode_service,group,source,image=key
    contract=runtime_mode_contracts.get(group)
    declared=layout.get("runtime_payloads",{}).get(group)
    if (mode!=0o755 or contract is None or image not in contract["destinations"] or
            service_runtime_group(mode_service)!=group or not isinstance(declared,list) or
            {"source":source,"image":image} not in declared):
        raise SystemExit("product-image-mode-contract-drift")
for group,contract in runtime_mode_contracts.items():
    dockerfile=source_path(contract["dockerfile"])
    try: info=os.lstat(dockerfile)
    except FileNotFoundError: raise SystemExit("product-image-mode-contract-drift")
    if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or
            os.path.realpath(dockerfile)!=dockerfile):
        raise SystemExit("product-image-mode-contract-drift")
    try:
        with open(dockerfile,encoding="utf-8",newline="") as handle: lines=handle.read().split("\n")
    except UnicodeError: raise SystemExit("product-image-mode-contract-drift")
    instruction=contract["instruction"]
    related=[line for line in lines if ("chmod" in line or "--chmod" in line) and
             any(destination in line for destination in contract["destinations"])]
    if lines.count(instruction)!=1 or related!=[instruction]:
        raise SystemExit("product-image-mode-contract-drift")

def runtime_image_mode(group,source,image,source_mode):
    return runtime_mode_transforms.get((service,group,source,image),source_mode)

def add_file(image, digest, executable, elf, patterns, mode):
    image=canonical_image(image)
    item={"path":image,"sha256":digest,"executable":bool(executable),"elf":bool(elf),"contains_hex":sorted(patterns)}
    old=files.get(image)
    if old is not None and old != item: raise SystemExit("product-selected-path-conflict")
    files[image]=item
    expected[image]={"sha256":digest,"mode":(format(mode,"04o") if mode is not None else None)}

def selected_source(entry):
    path=source_path(entry["path"])
    try: info=os.lstat(path)
    except FileNotFoundError: raise SystemExit("product-source-entry-missing")
    if format(stat.S_IMODE(info.st_mode),"04o")!=entry["mode"]:
        raise SystemExit("product-source-mode-changed")
    if entry["kind"]=="directory":
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or entry["sha256"] is not None:
            raise SystemExit("product-source-directory-invalid")
    elif entry["kind"]=="file":
        if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or
                sha256_file(path)!=entry["sha256"]):
            raise SystemExit("product-source-file-invalid")
    else: raise SystemExit("product-source-kind-invalid")
    return path,info

def add_source_entry(group,payload):
    if not isinstance(payload,dict) or set(payload)!={"entries","image","source","tree_sha256"}:
        raise SystemExit("product-runtime-payload-invalid")
    source=source_rel(payload["source"])
    image=canonical_image(payload["image"])
    if group=="simulation" and (source!="deploy/runtime/owner-beta-simulation-entrypoint" or
                                image!="usr/local/bin/owner-beta-simulation-entrypoint"):
        raise SystemExit("product-simulation-payload-identity-invalid")
    entries=payload["entries"]
    if not isinstance(entries,list) or not entries:
        raise SystemExit("product-runtime-payload-entries-invalid")
    root_entry=next((entry for entry in entries if entry.get("path")==source),None)
    if root_entry is None: raise SystemExit("product-runtime-payload-root-missing")
    if root_entry.get("kind")=="file":
        if len(entries)!=1: raise SystemExit("product-runtime-file-payload-invalid")
        path,info=selected_source(root_entry)
        source_mode=stat.S_IMODE(info.st_mode)
        image_mode=runtime_image_mode(group,root_entry["path"],"/"+image,source_mode)
        if group=="simulation":
            if source_mode!=0o755: raise SystemExit("product-simulation-source-mode-invalid")
            image_mode=0o755
        add_file("/"+image,root_entry["sha256"],bool(image_mode&0o111),
                 is_elf(path),[],image_mode)
        return
    if root_entry.get("kind")!="directory": raise SystemExit("product-runtime-directory-payload-invalid")
    directories.add(image)
    for entry in entries:
        path,info=selected_source(entry)
        if entry["kind"]!="file": continue
        relative=posixpath.relpath(entry["path"],source)
        if relative=="." or relative.startswith("../"):
            raise SystemExit("product-runtime-entry-outside-payload")
        source_mode=stat.S_IMODE(info.st_mode)
        image_path="/"+image+"/"+relative
        image_mode=runtime_image_mode(group,entry["path"],image_path,source_mode)
        add_file(image_path,entry["sha256"],bool(image_mode&0o111),
                 is_elf(path),[],image_mode)

def add_payloads(name):
    values=runtime_inventory.get("payload_groups",{}).get(name)
    declared=layout["runtime_payloads"].get(name)
    if not isinstance(values,list) or not isinstance(declared,list):
        raise SystemExit("product-runtime-payload-group-invalid")
    if ([{"source":item.get("source"),"image":item.get("image")} for item in values]
            != declared):
        raise SystemExit("product-runtime-payload-declaration-mismatch")
    for item in values: add_source_entry(name,item)

record=layout["services"].get(service)
if record is None: raise SystemExit("product-service-unknown")
kind=record["kind"]
if kind=="rust":
    recipe_id=record["recipe"]
    recipe=layout["recipes"].get(recipe_id)
    if recipe is None or not bundle: raise SystemExit("product-bundle-missing")
    release=os.path.join(bundle,".release-build")
    for item in recipe["runtime_binaries"]:
        name=item["bin"]
        receipt_path=os.path.join(release,"producer",name,"artifact.json")
        receipt=json.load(open(receipt_path,encoding="utf-8"))
        if receipt.get("source_commit")!=commit or receipt.get("bin")!=name or receipt.get("binary_mode")!="0755":
            raise SystemExit("product-receipt-binding-invalid")
        patterns=[]
        if recipe_id=="D5" and recipe.get("backtest_commit_literal")==item["image"]:
            patterns=[commit.encode("ascii").hex()]
        add_file(item["image"],receipt.get("binary_sha256"),True,True,patterns,0o755)
    if recipe.get("runtime_payload"):
        add_payloads(recipe["runtime_payload"])
    if recipe_id=="D8":
        if (service!="owner-beta-simulation-runner" or recipe.get("bins")!=["owner-beta-simulation-runner"] or
                recipe.get("runtime_payload")!="simulation"):
            raise SystemExit("product-d8-service-contract-invalid")
        name="owner-beta-simulation-runner"
        request_path=os.path.join(release,"request.json")
        producer=os.path.join(release,"producer",name)
        artifact_path=os.path.join(producer,"artifact.json")
        complete_path=os.path.join(producer,"COMPLETE")
        for path in (request_path,artifact_path,complete_path):
            try: info=os.lstat(path)
            except FileNotFoundError: raise SystemExit("product-d8-receipt-missing")
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                raise SystemExit("product-d8-receipt-file-invalid")
        request_record=json.load(open(request_path,encoding="utf-8",newline=""))
        artifact_raw=open(artifact_path,"rb").read()
        artifact=json.loads(artifact_raw.decode("utf-8"))
        complete_raw=open(complete_path,"rb").read()
        artifact_keys={"binary_mode","binary_sha256","bin","cache_key","cargo_success","compile_env",
                       "features","format","h_sha256","host_triple","input_sha256","package",
                       "platform","profile","recipe_sha256","source_commit"}
        expected_env={
            "CARGO_BUILD_JOBS":"2","CARGO_TARGET_DIR":"/cargo-target","RUSTFLAGS":"<unset>",
            "LAGRANGE_CODE_COMMIT":commit,
            "R4_SIMULATION_BUILD_GIT_COMMIT":commit,
            "R4_SIMULATION_BUILD_TOOLCHAIN":"1.97.1",
            "R4_SIMULATION_BUILD_TARGET":"x86_64-unknown-linux-musl",
            "R4_SIMULATION_BUILD_PROFILE":"release",
            "R4_SIMULATION_BUILD_ORIGIN":"official-release-v1",
            "R4_SIMULATION_BUILD_SOURCE_INPUT_SHA256":request_record.get("input_sha256"),
            "R4_SIMULATION_BUILD_RECIPE_SHA256":request_record.get("recipe_sha256"),
        }
        expected_artifact={
            "format":"lagrange-rust-artifact-v1","source_commit":commit,"package":"job-queue",
            "bin":name,"platform":"linux/amd64","host_triple":"x86_64-unknown-linux-musl",
            "profile":"release","features":[],"compile_env":expected_env,
            "cache_key":request_record.get("cache_key"),"input_sha256":request_record.get("input_sha256"),
            "recipe_sha256":request_record.get("recipe_sha256"),"h_sha256":request_record.get("h_sha256"),
            "cargo_success":True,"binary_mode":"0755",
        }
        canonical=(json.dumps(artifact,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8")
        if (not isinstance(request_record,dict) or request_record.get("recipe")!="D8" or
                request_record.get("source_commit")!=commit or request_record.get("package")!="job-queue" or
                request_record.get("bins")!=[name] or request_record.get("compile_env")!=expected_env or
                set(artifact)!=artifact_keys or artifact_raw!=canonical or
                any(artifact.get(key)!=value for key,value in expected_artifact.items()) or
                complete_raw!=(hashlib.sha256(artifact_raw).hexdigest()+"\n").encode("ascii")):
            raise SystemExit("product-d8-receipt-binding-invalid")
        add_file("/usr/share/lagrange/owner-beta-simulation/artifact.json",
                 hashlib.sha256(artifact_raw).hexdigest(),False,False,[],0o444)
        add_file("/usr/share/lagrange/owner-beta-simulation/COMPLETE",
                 hashlib.sha256(complete_raw).hexdigest(),False,False,[],0o444)
elif kind=="database":
    add_file("/usr/local/bin/sqlx",None,True,True,[],None)
    add_payloads("database")
elif kind=="web":
    # Next's standalone copy is rooted at /app and retains the workspace
    # server path used by Compose. Generated output is intentionally bound by
    # presence/nonempty checks rather than pretending it has a source hash.
    add_file("/app/apps/web/server.js",None,False,False,[],None)
    directories.update(("app/apps/web/.next","app/apps/web/.next/static"))
else:
    raise SystemExit("product-service-kind-invalid")

request={"format":"lagrange-image-files-v1",
         "files":[files[key] for key in sorted(files)],
         "nonempty_directories":sorted(directories)}
expected_value={"format":"lagrange-product-image-expectations-v1",
                "files":{key:expected[key] for key in sorted(expected)},
                "nonempty_directories":sorted(directories)}
def write_or_match(path,value):
    data=(json.dumps(value,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8")
    parent=os.path.dirname(path)
    if not os.path.isdir(parent) or os.path.islink(parent): raise SystemExit("product-request-parent-invalid")
    if os.path.lexists(path):
        info=os.lstat(path)
        if (not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or
                stat.S_IMODE(info.st_mode)!=0o600 or info.st_uid!=os.geteuid()):
            raise SystemExit("product-request-existing-unsafe")
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
        try:
            opened=os.fstat(fd)
            if ((opened.st_dev,opened.st_ino)!=(info.st_dev,info.st_ino) or
                    not stat.S_ISREG(opened.st_mode) or stat.S_IMODE(opened.st_mode)!=0o600 or
                    opened.st_uid!=os.geteuid()):
                raise SystemExit("product-request-existing-raced")
            with os.fdopen(fd,"rb",closefd=False) as handle:
                current=handle.read()
            if current!=data: raise SystemExit("product-request-binding-changed")
        finally:
            os.close(fd)
        return
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as handle:
        handle.write(data); handle.flush(); os.fsync(handle.fileno())
write_or_match(os.environ["RBL_REQUEST_PATH"],request)
write_or_match(os.environ["RBL_EXPECTED_PATH"],expected_value)
PY
}

release_build_layout_verify_image() {
  [ "${RELEASE_BUILD_LAYOUT_INITIALIZED:-0}" = 1 ] || {
    rbl_die 'release-build-layout-init must run before verify-image'
    return 1
  }
  rbl_service=$1
  rbl_commit=$2
  rbl_image_id=$3
  rbl_state_root=$4
  [ "$rbl_commit" = "$RELEASE_BUILD_LAYOUT_COMMIT" ] ||
    {
      rbl_die 'image commit does not match initialized source commit'
      return 1
    }
  [ "$rbl_state_root" = "$RELEASE_BUILD_LAYOUT_STATE_ROOT" ] ||
    {
      rbl_die 'image state root does not match initialized state'
      return 1
    }
  case "$rbl_image_id" in
    sha256:[0-9a-f][0-9a-f]* ) : ;;
    * ) rbl_die 'image ID is not a canonical sha256 identity'; return 1 ;;
  esac
  printf '%s' "$rbl_image_id" | grep -Eq '^sha256:[0-9a-f]{64}$' ||
    {
      rbl_die 'image ID is not a canonical sha256 identity'
      return 1
    }
  rbl_service_record "$rbl_service" "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json" >/dev/null || return 1
  rbl_bundle=
  rbl_recipe=$(rbl_recipe_for_service "$rbl_service" "$RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/release-build-layout.json") || return 1
  if [ "$rbl_recipe" != NONE ]; then
    rbl_bundle=$rbl_state_root/bundles/$rbl_recipe
    rbl_bundle_verify "$rbl_bundle" "$rbl_recipe" >/dev/null || return 1
  fi
  rbl_request=$rbl_state_root/verification/$rbl_service-request.json
  rbl_expected=$rbl_state_root/verification/$rbl_service-expectations.json
  rbl_image_result_target=$rbl_state_root/verification/$rbl_service.json
  rbl_product_request "$rbl_service" "$rbl_commit" "$rbl_bundle" "$rbl_request" "$rbl_expected" || return 1
  rbl_archive=$rbl_state_root/images/archive-${rbl_image_id#sha256:}.tar
  if [ -e "$rbl_archive" ] || [ -L "$rbl_archive" ]; then
    [ -f "$rbl_archive" ] && [ ! -L "$rbl_archive" ] || {
      rbl_die 'cached image archive is not a regular file'
      return 1
    }
    [ "$(stat -c '%u:%a' -- "$rbl_archive")" = "$(id -u):600" ] ||
      {
        rbl_die 'cached image archive ownership/mode is unsafe'
        return 1
      }
  else
    rbl_archive_partial=$rbl_state_root/images/.partial-$rbl_service-$$.tar
    [ ! -e "$rbl_archive_partial" ] && [ ! -L "$rbl_archive_partial" ] ||
      {
        rbl_die 'stale image archive staging path'
        return 1
      }
    rbl_image_log=$rbl_state_root/logs/image-save-$rbl_service.log
    docker image save --output "$rbl_archive_partial" "$rbl_image_id" >"$rbl_image_log" 2>&1 ||
      {
        rbl_die "docker image save failed for $rbl_service (see $rbl_image_log)"
        return 1
      }
    chmod 0600 -- "$rbl_archive_partial"
    mv -- "$rbl_archive_partial" "$rbl_archive" || return 1
  fi
  if [ -e "$rbl_image_result_target" ] || [ -L "$rbl_image_result_target" ]; then
    [ -f "$rbl_image_result_target" ] && [ ! -L "$rbl_image_result_target" ] && \
      [ "$(stat -c '%u:%a' -- "$rbl_image_result_target")" = "$(id -u):600" ] || {
      rbl_die 'existing image verification record is unsafe'
      return 1
    }
    rbl_image_result_probe=$rbl_state_root/verification/.partial-$rbl_service-$$.json
    [ ! -e "$rbl_image_result_probe" ] && [ ! -L "$rbl_image_result_probe" ] || {
      rbl_die 'stale image verification staging path'
      return 1
    }
    release_build_layout_archive_scan "$rbl_archive" "$rbl_image_id" "$RBL_PLATFORM" \
      "$rbl_commit" "$rbl_request" "$rbl_image_result_probe" || return 1
    cmp -s -- "$rbl_image_result_probe" "$rbl_image_result_target" || {
      rbl_die 'existing image verification record does not bind current image bytes'
      return 1
    }
    rm -f -- "$rbl_image_result_probe" || return 1
  else
    release_build_layout_archive_scan "$rbl_archive" "$rbl_image_id" "$RBL_PLATFORM" \
      "$rbl_commit" "$rbl_request" "$rbl_image_result_target" || return 1
  fi
  rbl_result=$rbl_image_result_target
  RBL_RESULT=$rbl_result RBL_EXPECTED=$rbl_expected RBL_SERVICE=$rbl_service \
  RBL_COMMIT=$rbl_commit python3 - <<'PY'
import json, os, re, stat
result=json.load(open(os.environ["RBL_RESULT"],encoding="utf-8"))
expected=json.load(open(os.environ["RBL_EXPECTED"],encoding="utf-8"))
if result.get("format")!="lagrange-image-files-result-v1" or result.get("source_commit")!=os.environ["RBL_COMMIT"]:
    raise SystemExit("product-result-binding-invalid")
if set(result.get("files",{})) != set(expected["files"]): raise SystemExit("product-file-set-invalid")
if result.get("nonempty_directories") != expected["nonempty_directories"]: raise SystemExit("product-directory-set-invalid")
for path,need in expected["files"].items():
    got=result["files"][path]
    if need["sha256"] is not None and got["sha256"]!=need["sha256"]: raise SystemExit("product-file-hash-invalid")
    if need["mode"] is not None and got["mode"]!=need["mode"]: raise SystemExit("product-file-mode-invalid")
    if not re.fullmatch(r"[0-9a-f]{64}",got["sha256"]): raise SystemExit("product-result-sha-invalid")
PY
}

rbl_builder_native_identity() {
  rbl_clear_simulation_build_identity
  rbl_builder_output=$1
  rbl_native_dir=$rbl_builder_output/.release-build
  rbl_target_platform=${TARGETPLATFORM:-}
  [ "$rbl_target_platform" = "$RBL_PLATFORM" ] || {
    rbl_die 'builder target platform is not linux/amd64'
    return 1
  }
  mkdir -p -- "$rbl_native_dir" || return 1
  rustc -vV >"$rbl_native_dir/.rustc-vv" || {
    rbl_die 'rustc identity export failed'
    return 1
  }
  cargo -V >"$rbl_native_dir/.cargo-version" || {
    rbl_die 'cargo identity export failed'
    return 1
  }
  apk info -vv >"$rbl_native_dir/.apk-info" || {
    rbl_die 'apk identity export failed'
    return 1
  }
  apk query --installed --all-matches --format json \
    --fields name,version,provides,status '*' >"$rbl_native_dir/.apk-installed-json" || {
    rbl_die 'installed APK identity export failed'
    return 1
  }
  RBL_NATIVE_DIR=$rbl_native_dir RBL_TARGET_PLATFORM=$rbl_target_platform python3 - <<'PY' || return 1
import json, os, stat
directory=os.path.abspath(os.environ["RBL_NATIVE_DIR"])
rustc=open(os.path.join(directory,".rustc-vv"),encoding="utf-8").read()
cargo=open(os.path.join(directory,".cargo-version"),encoding="utf-8").read().strip()
apk=open(os.path.join(directory,".apk-info"),encoding="utf-8").read()
def pairs(items):
    value={}
    for key,item in items:
        if key in value: raise ValueError("duplicate-json-key")
        value[key]=item
    return value
def reject(value): raise ValueError("non-finite-json-number")
installed=json.load(open(os.path.join(directory,".apk-installed-json"),encoding="utf-8",newline=""),
                    object_pairs_hook=pairs,parse_constant=reject)
import re
hosts=re.findall(r"^host:\s*(\S+)\s*$",rustc,re.MULTILINE)
if not rustc.endswith("\n") or not cargo.startswith("cargo ") or hosts != ["x86_64-unknown-linux-musl"]:
    raise SystemExit("native-tool-identity-invalid")
if os.environ["RBL_TARGET_PLATFORM"] != "linux/amd64": raise SystemExit("native-platform-invalid")
if not isinstance(installed,list) or not installed:
    raise SystemExit("native-apk-packages-invalid")
normalized=[]
names=set()
provide_aliases=set()
primary_name=re.compile(r"[A-Za-z0-9][A-Za-z0-9._+\-]*")
provided_name=re.compile(r"[A-Za-z0-9,\[\]:/][A-Za-z0-9._+,\[\]:/\-]*")
apk_version=re.compile(r"[0-9]+(?:\.[0-9]+)*[a-z]?(?:_(?:alpha|beta|pre|rc|cvs|svn|git|hg|p)[0-9]*)*(?:~[0-9a-f]+)?(?:-r[0-9]+)?")
def exact(value,pattern,label):
    if not isinstance(value,str) or pattern.fullmatch(value) is None:
        raise SystemExit(label)
    return value
def provide_alias(value):
    if not isinstance(value,str):
        raise SystemExit("native-apk-provides-invalid")
    if value.count("=")>1:
        raise SystemExit("native-apk-provides-invalid")
    if "=" in value:
        alias,version=value.split("=",1)
        if provided_name.fullmatch(alias) is None or apk_version.fullmatch(version) is None:
            raise SystemExit("native-apk-provides-invalid")
        return alias
    return exact(value,provided_name,"native-apk-provides-invalid")
for record in installed:
    if not isinstance(record,dict) or not {"name","version","status"}.issubset(record) or set(record)-{"name","version","provides","status"}:
        raise SystemExit("native-apk-package-schema-invalid")
    name=exact(record["name"],primary_name,"native-apk-package-name-invalid")
    version=exact(record["version"],apk_version,"native-apk-package-version-invalid")
    if record["status"] != ["installed"]:
        raise SystemExit("native-apk-package-status-invalid")
    provides=record.get("provides",[])
    if not isinstance(provides,list):
        raise SystemExit("native-apk-provides-invalid")
    if name in names:
        raise SystemExit("native-apk-package-duplicate")
    names.add(name)
    local_tokens=set()
    local_aliases=set()
    for provided in provides:
        alias=provide_alias(provided)
        if provided in local_tokens or alias in local_aliases:
            raise SystemExit("native-apk-provides-duplicate")
        local_tokens.add(provided)
        local_aliases.add(alias)
        provide_aliases.add(alias)
    normalized.append({"name":name,"version":version,"provides":sorted(provides),
                       "status":["installed"]})
normalized.sort(key=lambda record:record["name"])
fixed=["build-base","musl-dev","openssl-dev","pkgconf","postgresql-dev"]
for package in fixed:
    if package not in names and package not in provide_aliases:
        raise SystemExit("native-package-inventory-missing")
value={
  "format":"lagrange-build-layout-native-v3","target_platform":"linux/amd64",
  "host_triple":hosts[0],"rustc_vv":rustc,"cargo_version":cargo,
  "apk_info_vv":apk,"apk_installed_packages":normalized,"native_packages":fixed,
  "compiler_env":{"CARGO_BUILD_JOBS":"2","CARGO_TARGET_DIR":"/cargo-target","RUSTFLAGS":"<unset>"}
}
path=os.path.join(directory,"native-identity.json")
with open(path,"w",encoding="utf-8",newline="\n") as handle:
    handle.write(json.dumps(value,sort_keys=True,separators=(",",":"))+"\n")
os.chmod(path,0o600)
for name in (".rustc-vv",".cargo-version",".apk-info",".apk-installed-json"):
    os.unlink(os.path.join(directory,name))
PY
  rbl_validate_native_identity "$rbl_native_dir/native-identity.json" || return 1
}

rbl_builder_guard() {
  rbl_request=$1
  rbl_layout=$2
  rbl_guard=/cargo-target/.lagrange-build-layout-guard.json
  RBL_REQUEST=$rbl_request RBL_LAYOUT=$rbl_layout RBL_GUARD=$rbl_guard \
  RBL_NAMESPACE=$RUST_ARTIFACT_CACHE_NAMESPACE \
  python3 - <<'PY'
import hashlib, json, os, re, stat, sys, tempfile
def pairs(items):
    value={}
    for key,item in items:
        if key in value: raise ValueError("duplicate-json-key")
        value[key]=item
    return value
def load(path,canonical=True):
    raw=open(path,"rb").read()
    value=json.loads(raw.decode("utf-8"),object_pairs_hook=pairs,
                     parse_constant=lambda value: (_ for _ in ()).throw(ValueError("non-finite")))
    if canonical and raw != (json.dumps(value,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8"):
        raise ValueError("noncanonical-json")
    return value
request=load(os.environ["RBL_REQUEST"])
layout=load(os.environ["RBL_LAYOUT"],canonical=False)
path=os.environ["RBL_GUARD"]
expected={
  "format":"lagrange-build-target-guard-v2","k_sha256":request["k_sha256"],
  "cache_key":request["cache_key"],"cache_namespace":os.environ["RBL_NAMESPACE"],
  "platform":"linux/amd64","profile":"release","target_dir":"/cargo-target",
  "guard_version":"common-1"
}
packages=layout.get("packages")
if not isinstance(packages,dict) or set(request.get("package_hashes",{})) != set(packages):
    raise SystemExit("target-guard-package-set-invalid")
if any(not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{64}",value)
       for value in request["package_hashes"].values()):
    raise SystemExit("target-guard-package-hash-invalid")
for name,record in packages.items():
    if not isinstance(record,dict) or not isinstance(record.get("local_dependencies"),list):
        raise SystemExit("target-guard-package-graph-invalid")
    if any(item not in packages or item == name for item in record["local_dependencies"]):
        raise SystemExit("target-guard-package-graph-invalid")
reverse={name:set() for name in packages}
for name,record in packages.items():
    for dependency in record["local_dependencies"]: reverse[dependency].add(name)
def closure(changed):
    result=set(changed); pending=list(changed)
    while pending:
        name=pending.pop()
        for dependent in sorted(reverse[name]):
            if dependent not in result:
                result.add(dependent); pending.append(dependent)
    return sorted(result)
changed=[]
valid=False
if os.path.lexists(path):
    info=os.lstat(path)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode): raise SystemExit("target-guard-not-regular")
    try: current=load(path)
    except (OSError,ValueError): current=None
    expected_keys={"format","status","binding","package_hashes","last_bin","last_binary_sha256"}
    if (isinstance(current,dict) and set(current)==expected_keys and current.get("format")=="lagrange-build-target-guard-v2" and
            current.get("status")=="complete" and current.get("binding")==expected and
            isinstance(current.get("package_hashes"),dict) and
            set(current["package_hashes"])==set(packages) and
            all(isinstance(value,str) and re.fullmatch(r"[0-9a-f]{64}",value) for value in current["package_hashes"].values()) and
            isinstance(current.get("last_bin"),str) and
            isinstance(current.get("last_binary_sha256"),str) and re.fullmatch(r"[0-9a-f]{64}",current["last_binary_sha256"])):
        valid=True
if not valid:
    # A stale, malformed, pending, or unknown ledger means this K-qualified
    # target mount is recreated. Registry and Git mounts are never touched.
    mode="reset"
else:
    changed=sorted(name for name in packages if current["package_hashes"][name] != request["package_hashes"][name])
    mode=("clean:"+",".join(closure(changed))) if changed else "reuse"
value={"format":"lagrange-build-target-guard-v2","status":"pending","binding":expected,
       "package_hashes":request["package_hashes"]}
parent=os.path.dirname(path)
fd,tmp=tempfile.mkstemp(prefix=".guard-",dir=parent)
with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as handle:
    handle.write(json.dumps(value,sort_keys=True,separators=(",",":"))+"\n"); handle.flush(); os.fsync(handle.fileno())
os.chmod(tmp,0o600); os.replace(tmp,path)
# Record the actual decision before clean/build; Cargo output stays private.
try:
    bin_name=os.environ.get("CARGO_BIN")
    request_raw=open(os.environ["RBL_REQUEST"],"rb").read(65537)
    if bin_name in request["bins"] and len(request_raw)<=65536:
        observation={"request_sha256":hashlib.sha256(request_raw).hexdigest(),
                     "binding_sha256":hashlib.sha256(json.dumps(expected,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
                     "recipe":request["recipe"],"bin":bin_name,"mode":mode.split(":",1)[0],
                     "changed":changed,"clean":closure(changed) if changed else []}
        print("RBL_TARGET_GUARD|"+json.dumps(observation,sort_keys=True,separators=(",",":")),file=sys.stderr)
except Exception:
    pass
print(mode)
PY
}

rbl_builder_finish_guard() {
  rbl_request=$1
  rbl_binary=$2
  rbl_guard=/cargo-target/.lagrange-build-layout-guard.json
  RBL_REQUEST=$rbl_request RBL_GUARD=$rbl_guard RBL_BINARY=$rbl_binary python3 - <<'PY'
import hashlib, json, os, re, stat, tempfile
request=json.load(open(os.environ["RBL_REQUEST"],encoding="utf-8"))
path=os.environ["RBL_GUARD"]
current=json.load(open(path,encoding="utf-8"))
if (not isinstance(current,dict) or set(current)!={"format","status","binding","package_hashes"} or
        current.get("format")!="lagrange-build-target-guard-v2" or current.get("status")!="pending"):
    raise SystemExit("target-guard-not-pending")
if current.get("binding",{}).get("cache_key")!=request["cache_key"] or current.get("package_hashes")!=request.get("package_hashes"):
    raise SystemExit("target-guard-binding-changed")
binary=os.environ["RBL_BINARY"]
h=hashlib.sha256()
with open(binary,"rb") as handle:
    for chunk in iter(lambda:handle.read(1024*1024),b""): h.update(chunk)
current={"format":"lagrange-build-target-guard-v2","status":"complete","binding":current["binding"],"package_hashes":current["package_hashes"],"last_bin":os.path.basename(binary),"last_binary_sha256":h.hexdigest()}
fd,tmp=tempfile.mkstemp(prefix=".guard-",dir=os.path.dirname(path))
with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as handle:
    handle.write(json.dumps(current,sort_keys=True,separators=(",",":"))+"\n"); handle.flush(); os.fsync(handle.fileno())
os.chmod(tmp,0o600); os.replace(tmp,path)
PY
}

rbl_builder_write_receipt() {
  rbl_request=$1
  rbl_producer=$2
  rbl_bin=$3
  rbl_cargo_json=$4
  rbl_cargo_stderr=$5
  rbl_cargo_ms=$6
  RBL_REQUEST=$rbl_request RBL_PRODUCER=$rbl_producer RBL_BIN=$rbl_bin \
  RBL_CARGO_JSON=$rbl_cargo_json RBL_CARGO_STDERR=$rbl_cargo_stderr RBL_CARGO_MS=$rbl_cargo_ms python3 - <<'PY'
import hashlib, json, os, re, stat
request=json.load(open(os.environ["RBL_REQUEST"],encoding="utf-8"))
producer=os.path.abspath(os.environ["RBL_PRODUCER"])
bin_name=os.environ["RBL_BIN"]
binary=os.path.join(producer,"bin",bin_name)
if not os.path.isfile(binary) or os.path.islink(binary) or stat.S_IMODE(os.stat(binary).st_mode)!=0o755: raise SystemExit("builder-binary-invalid")
h=hashlib.sha256()
with open(binary,"rb") as handle:
    for chunk in iter(lambda:handle.read(1024*1024),b""): h.update(chunk)
record={
  "binary_mode":"0755","binary_sha256":h.hexdigest(),"bin":bin_name,"cache_key":request["cache_key"],
  "cargo_success":True,"compile_env":request["compile_env"],"features":request["features"],
  "format":"lagrange-rust-artifact-v1","host_triple":request["host_triple"],
  "input_sha256":request["input_sha256"],"package":request["package"],"platform":request["platform"],
  "profile":request["profile"],"recipe_sha256":request["recipe_sha256"],"source_commit":request["source_commit"],
  "h_sha256":request["h_sha256"]
}
path=os.path.join(producer,"artifact.json")
with open(path,"w",encoding="utf-8",newline="\n") as handle:
    handle.write(json.dumps(record,sort_keys=True,separators=(",",":"))+"\n")
if request.get("recipe")=="D8": os.chmod(path,0o644)
record_hash=hashlib.sha256(open(path,"rb").read()).hexdigest()
complete_path=os.path.join(producer,"COMPLETE")
with open(complete_path,"w",encoding="ascii",newline="\n") as handle: handle.write(record_hash+"\n")
if request.get("recipe")=="D8": os.chmod(complete_path,0o644)
summary={"format":"lagrange-cargo-summary-v1","cargo_success":True,"observed_bin":bin_name,"package":request["package"],"fresh_count":0,"compiling_count":0,"executable":"/cargo-target/release/"+bin_name}
observed_target=False
for raw in open(os.environ["RBL_CARGO_JSON"],encoding="utf-8"):
    if not raw.strip(): continue
    try: event=json.loads(raw)
    except (ValueError,json.JSONDecodeError): raise SystemExit("cargo-json-invalid")
    if event.get("reason")=="compiler-artifact":
        fresh=event.get("fresh")
        summary["fresh_count"] += int(fresh is True)
        summary["compiling_count"] += int(fresh is False)
        target=event.get("target") or {}
        if target.get("name")==bin_name:
            executable=event.get("executable")
            if executable != "/cargo-target/release/"+bin_name: raise SystemExit("cargo-executable-mismatch")
            observed_target=True
if not observed_target: raise SystemExit("cargo-target-event-missing")
stderr=open(os.environ["RBL_CARGO_STDERR"],encoding="utf-8").read()
if not re.search(r"(?:^|\s)(?:Fresh|Compiling)\s",stderr): raise SystemExit("cargo-verbose-evidence-missing")
summary["cargo_ms"]=int(os.environ["RBL_CARGO_MS"])
with open(os.path.join(producer,"cargo-summary.json"),"w",encoding="utf-8",newline="\n") as handle:
    handle.write(json.dumps(summary,sort_keys=True,separators=(",",":"))+"\n")
with open(os.path.join(producer,"timing.json"),"w",encoding="utf-8",newline="\n") as handle:
    json.dump({"format":"lagrange-cargo-timing-v1","cargo_ms":int(os.environ["RBL_CARGO_MS"])},handle,sort_keys=True,separators=(",",":")); handle.write("\n")
PY
}

rbl_clear_simulation_build_identity() {
  unset R4_SIMULATION_BUILD_GIT_COMMIT R4_SIMULATION_BUILD_TOOLCHAIN
  unset R4_SIMULATION_BUILD_TARGET R4_SIMULATION_BUILD_PROFILE
  unset R4_SIMULATION_BUILD_WORKFLOW_RUN_ID R4_SIMULATION_BUILD_WORKFLOW_RUN_ATTEMPT
  unset R4_SIMULATION_BUILD_ORIGIN R4_SIMULATION_BUILD_SOURCE_INPUT_SHA256
  unset R4_SIMULATION_BUILD_RECIPE_SHA256
}

rbl_request_compile_env_value() {
  rbl_env_request=$1
  rbl_env_key=$2
  python3 - "$rbl_env_request" "$rbl_env_key" <<'PY'
import json,sys
request=json.load(open(sys.argv[1],encoding="utf-8",newline=""))
value=request.get("compile_env",{}).get(sys.argv[2])
if not isinstance(value,str): raise SystemExit("builder-compile-env-value-invalid")
print(value)
PY
}

# Export only the closed compile environment represented by a validated
# request. All inherited official-build values are cleared before metadata,
# clean or compilation commands can observe them.
rbl_builder_export_compile_environment() {
  [ "$#" -eq 2 ] || return 1
  rbl_compile_request=$1
  rbl_compile_layout=$2
  rbl_clear_simulation_build_identity
  rbl_validate_feature_contract request "$rbl_compile_layout" "$rbl_compile_request" || return 1
  export CARGO_BUILD_JOBS=2 CARGO_TARGET_DIR=/cargo-target
  unset RUSTFLAGS
  rbl_compile_commit=$(rbl_request_compile_env_value "$rbl_compile_request" LAGRANGE_CODE_COMMIT) || return 1
  if [ "$rbl_compile_commit" = '<unset>' ]; then
    unset LAGRANGE_CODE_COMMIT
  else
    export LAGRANGE_CODE_COMMIT=$rbl_compile_commit
  fi
  rbl_compile_recipe=$(rbl_request_value "$rbl_compile_request" recipe) || return 1
  if [ "$rbl_compile_recipe" = D8 ]; then
    rbl_simulation_git_commit=$(rbl_request_compile_env_value "$rbl_compile_request" R4_SIMULATION_BUILD_GIT_COMMIT) || return 1
    rbl_simulation_toolchain=$(rbl_request_compile_env_value "$rbl_compile_request" R4_SIMULATION_BUILD_TOOLCHAIN) || return 1
    rbl_simulation_target=$(rbl_request_compile_env_value "$rbl_compile_request" R4_SIMULATION_BUILD_TARGET) || return 1
    rbl_simulation_profile=$(rbl_request_compile_env_value "$rbl_compile_request" R4_SIMULATION_BUILD_PROFILE) || return 1
    rbl_simulation_origin=$(rbl_request_compile_env_value "$rbl_compile_request" R4_SIMULATION_BUILD_ORIGIN) || return 1
    rbl_simulation_source_hash=$(rbl_request_compile_env_value "$rbl_compile_request" R4_SIMULATION_BUILD_SOURCE_INPUT_SHA256) || return 1
    rbl_simulation_recipe_hash=$(rbl_request_compile_env_value "$rbl_compile_request" R4_SIMULATION_BUILD_RECIPE_SHA256) || return 1
    export R4_SIMULATION_BUILD_GIT_COMMIT=$rbl_simulation_git_commit
    export R4_SIMULATION_BUILD_TOOLCHAIN=$rbl_simulation_toolchain
    export R4_SIMULATION_BUILD_TARGET=$rbl_simulation_target
    export R4_SIMULATION_BUILD_PROFILE=$rbl_simulation_profile
    export R4_SIMULATION_BUILD_ORIGIN=$rbl_simulation_origin
    export R4_SIMULATION_BUILD_SOURCE_INPUT_SHA256=$rbl_simulation_source_hash
    export R4_SIMULATION_BUILD_RECIPE_SHA256=$rbl_simulation_recipe_hash
  fi
}

# Best-effort request-bound phase markers. They describe the shell call site
# and returned command status only; they never claim a compiler started.
rbl_cargo_progress_marker() {
  [ "$#" -eq 2 ] || return 0
  case "$1" in CARGO_CALL_SITE|CARGO_RETURNED) ;; *) return 0 ;; esac
  case "$2" in UNKNOWN|0|[1-9]|[1-9][0-9]|[1-9][0-9][0-9]) ;; *) return 0 ;; esac
  RBL_REQUEST=$rbl_request RBL_RECIPE=$rbl_compile_recipe RBL_BIN=$CARGO_BIN \
  RBL_CARGO_MARKER=$1 RBL_CARGO_STATUS=$2 python3 - <<'PY'
import hashlib,json,os,re
try:
    path=os.environ["RBL_REQUEST"]
    with open(path,"rb") as handle: raw=handle.read(65537)
    if len(raw)>65536 or not raw.endswith(b"\n"): raise ValueError()
    def pairs(items):
        value={}
        for key,item in items:
            if key in value: raise ValueError()
            value[key]=item
        return value
    request=json.loads(raw.decode("utf-8"),object_pairs_hook=pairs,
                       parse_constant=lambda _value: (_ for _ in ()).throw(ValueError()))
    if (raw!=(json.dumps(request,sort_keys=True,separators=(",",":"))+"\n").encode() or
            request.get("recipe")!=os.environ["RBL_RECIPE"] or
            os.environ["RBL_BIN"] not in request.get("bins",[])):
        raise ValueError()
    marker=os.environ["RBL_CARGO_MARKER"]
    status=os.environ["RBL_CARGO_STATUS"]
    if marker not in ("CARGO_CALL_SITE","CARGO_RETURNED"): raise ValueError()
    if marker=="CARGO_CALL_SITE" and status!="UNKNOWN": raise ValueError()
    if marker=="CARGO_RETURNED" and (not re.fullmatch(r"(?:0|[1-9][0-9]{0,2})",status) or int(status)>255): raise ValueError()
    value={"format":"lagrange-cargo-call-observation-v1",
           "request_sha256":hashlib.sha256(raw).hexdigest(),
           "recipe":request["recipe"],"bin":os.environ["RBL_BIN"],
           "marker":marker,"status":status}
    print("RBL_CARGO_PROGRESS|"+json.dumps(value,sort_keys=True,separators=(",",":")),flush=True)
except Exception:
    pass
PY
  return 0
}

# Limit the snapshots to the real Cargo call on the BuildKit worker.
rbl_run_paper_timed_cargo() {
  python3 - "$@" <<'PY'
import json, os, stat, subprocess, sys, tempfile, time
from pathlib import Path

def cpu_ticks():
    try:
        with open("/proc/stat", "rb") as handle:
            fields = handle.readline(1024).split()
        if fields[:1] == [b"cpu"] and len(fields) >= 9:
            # Linux already includes guest and guest_nice in user and nice.
            return [int(field) for field in fields[1:9]]
    except (OSError, ValueError):
        pass
    return None

def memory_some_total():
    try:
        with open("/proc/pressure/memory", "rb") as handle:
            rows = handle.read(4096).splitlines()
        for row in rows:
            fields = row.split()
            if fields[:1] == [b"some"]:
                for field in fields[1:]:
                    if field.startswith(b"total="):
                        return int(field[len(b"total="):])
    except (OSError, ValueError):
        pass
    return None

def cpu_percentages(before, after):
    if before is not None and after is not None:
        delta = [end - start for start, end in zip(before, after)]
        total = sum(delta)
        if total > 0 and min(delta) >= 0:
            user, nice, system, _idle, iowait, irq, softirq, _steal = delta
            busy = user + nice + system + irq + softirq
            return round(100 * busy / total, 3), round(100 * iowait / total, 3)
    return None, None

output = Path(sys.argv[1])
command = sys.argv[2:]
collection_start = time.monotonic_ns()
timing_link = Path(os.environ["CARGO_TARGET_DIR"]) / "cargo-timings"
scratch = None
try:
    # Cargo writes both a dated report and a stable link. Keep both out of
    # the target cache and recover a dangling link from a cancelled build.
    if timing_link.is_symlink():
        old_target = timing_link.readlink()
        if (old_target.parent == Path("/tmp") and old_target.name.startswith("lagrange-paper-timings-")
                and not old_target.exists()):
            timing_link.unlink()
    scratch = tempfile.TemporaryDirectory(prefix="lagrange-paper-timings-", dir="/tmp",
                                          ignore_cleanup_errors=True)
    timing_link.symlink_to(scratch.name, target_is_directory=True)
except OSError:
    if scratch is not None:
        scratch.cleanup()
    scratch = None

try:
    cpu_before = cpu_ticks()
    memory_before = memory_some_total()
    cargo_start = time.monotonic_ns()
    try:
        status = subprocess.run(command + (["--timings"] if scratch is not None else []),
                                stdin=subprocess.DEVNULL, check=False).returncode
    except OSError as error:
        status = 127 if isinstance(error, FileNotFoundError) else 126
    cargo_end = time.monotonic_ns()
    memory_after = memory_some_total()
    cpu_after = cpu_ticks()

    if status == 0:
        cpu_busy, iowait = cpu_percentages(cpu_before, cpu_after)
        memory_stall = (memory_after - memory_before if
                        memory_before is not None and memory_after is not None and
                        memory_after >= memory_before else None)
        try:
            output.mkdir(mode=0o700)
            if scratch is not None:
                report = Path(scratch.name) / "cargo-timing.html"
                limit = 4 * 1024 * 1024
                fd = os.open(report, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(fd, "rb") as handle:
                    info = os.fstat(handle.fileno())
                    if stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit:
                        data = handle.read(limit + 1)
                        if 0 < len(data) <= limit:
                            (output / "cargo.html").write_bytes(data)
        except OSError:
            pass
        try:
            value = {
                "host_cpu_busy_pct": cpu_busy,
                "host_iowait_pct": iowait,
                "host_memory_some_stall_us": memory_stall,
                "collection_ms": round((cargo_start - collection_start +
                                        time.monotonic_ns() - cargo_end) / 1_000_000, 3),
            }
            (output / "cargo.json").write_text(json.dumps(value) + "\n", encoding="ascii")
        except OSError:
            pass
finally:
    if scratch is not None:
        try:
            timing_link.unlink()
        except OSError:
            pass
        scratch.cleanup()

raise SystemExit(128 - status if status < 0 else status)
PY
}

# Optional failure evidence only: errors here never change the Cargo result.
# The identity is recorded before Cargo opens its original JSON output. No raw
# diagnostic, rendered message, environment value or stderr is forwarded.
# Status is the returned Cargo command status, never a compiler-start/signal claim.
# Keep just the first validated primary error; unavailable evidence stays UNKNOWN.
rbl_cargo_failure_witness() {
  python3 - "$@" <<'PY_CARGO'
import os,re,stat,sys,json
def cargo_failure_wire(value, recipe, bin_name):
    if type(recipe) is not str or type(bin_name) is not str or type(value) is not str or len(value)>512:
        return None
    parts=value.split("|")
    if len(parts)!=7 or parts[:2]!=[recipe,bin_name]:
        return None
    if bin_name not in {"D1":("api-server",),
                        "D7":("paper-runner","owner-beta-paper-ops-native"),
                        "D8":("owner-beta-simulation-runner",)}.get(recipe,()):
        return None
    status,code,path,line,column=parts[2:]
    if not re.fullmatch(r"[1-9][0-9]{0,2}",status) or int(status)>255:
        return None
    if [code,path,line,column]==["UNKNOWN","UNKNOWN","0","0"]:
        return value
    if (not re.fullmatch(r"E[0-9]{4}",code) or
            not re.fullmatch(r"(?:crates/(?:api-server|auth|data-go-client|domain|factor-engine|job-queue|kis-client|market-data|opendart-client|portfolio-model|r5-close-custody|result-model|risk-gateway|selector)|apps/api-server/auth|data-pipelines/collectors|tests/integration/migration-contract)/(?:[a-z0-9_/-]+/)?[a-z0-9_-]+\.rs",path) or
            "//" in path or len(path)>240 or
            not re.fullmatch(r"[1-9][0-9]{0,6}",line) or
            not re.fullmatch(r"[1-9][0-9]{0,5}",column)):
        return None
    return value

def snapshot(info):
    return (info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_nlink,
            info.st_size,info.st_mtime_ns,info.st_ctime_ns)

def coded_location(path,identity,root):
    fd=-1
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        before=os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid!=os.geteuid() or
                stat.S_IMODE(before.st_mode)!=0o600 or before.st_nlink!=1 or
                identity!=f"{before.st_dev}:{before.st_ino}" or
                not 0<before.st_size<=8388608 or os.path.realpath(path)!=path or
                snapshot(os.stat(path,follow_symlinks=False))!=snapshot(before)):
            return "UNKNOWN|UNKNOWN|0|0"
        data=os.pread(fd,before.st_size+1,0)
        if (len(data)!=before.st_size or not data.endswith(b"\n") or
                snapshot(os.fstat(fd))!=snapshot(before) or
                snapshot(os.stat(path,follow_symlinks=False))!=snapshot(before)):
            return "UNKNOWN|UNKNOWN|0|0"
        def pairs(items):
            result={}
            for key,value in items:
                if key in result: raise ValueError()
                result[key]=value
            return result
        def nonfinite(_):
            raise ValueError()
        lines=data.splitlines()
        if len(lines)>20000: raise ValueError()
        found="UNKNOWN|UNKNOWN|0|0"
        seen=set()
        for line in lines:
            if not line or len(line)>131072 or line in seen: raise ValueError()
            seen.add(line)
            event=json.loads(line.decode("utf-8",errors="strict"),object_pairs_hook=pairs,parse_constant=nonfinite)
            if type(event) is not dict or event.get("reason") not in {
                    "compiler-message","compiler-artifact","build-script-executed","build-finished"}:
                raise ValueError()
            if event.get("reason")=="build-finished" and event.get("success") is not False:
                raise ValueError()
            if event.get("reason")!="compiler-message": continue
            message=event.get("message")
            if type(message) is not dict: raise ValueError()
            if message.get("level")!="error": continue
            code=message.get("code")
            if code is None: continue
            if type(code) is not dict or type(code.get("code")) is not str: raise ValueError()
            if not re.fullmatch(r"E[0-9]{4}",code["code"]): continue
            spans=message.get("spans")
            if type(spans) is not list: raise ValueError()
            for span in spans:
                if type(span) is not dict: raise ValueError()
                if span.get("is_primary") is not True: continue
                name=span.get("file_name")
                row,col=span.get("line_start"),span.get("column_start")
                if type(name) is not str or type(row) is not int or type(col) is not int: raise ValueError()
                if name.startswith(root+"/"): name=name[len(root)+1:]
                candidate=f"{code['code']}|{name}|{row}|{col}"
                if cargo_failure_wire("D1|api-server|1|"+candidate,"D1","api-server") is None:
                    continue
                source=os.path.join(root,name)
                if os.path.realpath(source)!=source or not stat.S_ISREG(os.stat(source,follow_symlinks=False).st_mode):
                    continue
                if found=="UNKNOWN|UNKNOWN|0|0": found=candidate
        return found
    except Exception:
        return "UNKNOWN|UNKNOWN|0|0"
    finally:
        if fd>=0: os.close(fd)

try:
    if len(sys.argv)==3 and sys.argv[1]=="prepare":
        fd=os.open(sys.argv[2],os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        try:
            info=os.fstat(fd)
            print(f"{info.st_dev}:{info.st_ino}")
        finally: os.close(fd)
    elif len(sys.argv)==8 and sys.argv[1]=="report":
        _,_,path,identity,status,recipe,bin_name,root=sys.argv
        prefix=f"{recipe}|{bin_name}|{status}|"
        if cargo_failure_wire(prefix+"UNKNOWN|UNKNOWN|0|0",recipe,bin_name) is not None:
            print("RBL_CARGO_FAILURE|"+prefix+coded_location(path,identity,root))
except Exception:
    pass
PY_CARGO
}

rbl_paper_d1_cache_prepare() {
  [ -x /paper-d1-cache-input/rustc-wrapper ] || return 1
  mkdir -m 0700 -- /tmp/paper-d1-cache || return 1
  cat > /tmp/paper-d1-cache/rustc-wrapper <<'D1_WRAPPER' || return 1
#!/bin/sh
if [ "${CARGO_PKG_NAME:-}" = polars-core ]; then
  exec /usr/bin/python3 -I -B /paper-d1-cache-input/rustc-wrapper "$@"
fi
exec "$@"
D1_WRAPPER
  chmod 0500 /tmp/paper-d1-cache/rustc-wrapper || return 1
  if [ -f /paper-d1-cache-input/cache.bin ]; then
    install -m 0600 -- /paper-d1-cache-input/cache.bin /tmp/paper-d1-cache/cache.bin ||
      rm -f -- /tmp/paper-d1-cache/cache.bin || return 1
  fi
}

rbl_paper_d1_cache_export() {
  rbl_cache_export=$1/paper-d1-cache-private
  [ -f /tmp/paper-d1-cache/result ] || return 0
  mkdir -m 0700 -- "$rbl_cache_export" || return 0
  if [ "$(cat /tmp/paper-d1-cache/result)" = miss ] && [ -f /tmp/paper-d1-cache/cache.bin ] &&
      [ "$(wc -c </tmp/paper-d1-cache/cache.bin)" -le 536870912 ]; then
    mv -- /tmp/paper-d1-cache/cache.bin "$rbl_cache_export/cache.bin" || :
  fi
  mv -- /tmp/paper-d1-cache/result "$rbl_cache_export/result" || :
}

rbl_builder_compile() {
  rbl_paper_build_timings=${RBL_PAPER_BUILD_TIMINGS:-}
  unset RBL_PAPER_BUILD_TIMINGS
  rbl_clear_simulation_build_identity
  rbl_paper_d1_cache_enabled=${PAPER_D1_CACHE_EXPERIMENT:-}
  unset PAPER_D1_CACHE_EXPERIMENT
  rbl_request=$1
  rbl_output=$2
  rbl_request_dir=$(dirname -- "$rbl_request")
  rbl_helper=$rbl_request_dir/release-build-layout.sh
  rbl_layout=$rbl_request_dir/release-build-layout.json
  rbl_expected_native=$rbl_request_dir/expected-native-identity.json
  [ -f "$rbl_request" ] && [ -f "$rbl_helper" ] && [ -f "$rbl_layout" ] && \
    [ -f "$rbl_expected_native" ] || {
      rbl_die 'builder request/tool files are missing'
      return 1
    }
  [ "$(rbl_sha256_file "$rbl_helper")" = "$RUST_ARTIFACT_HELPER_SHA256" ] ||
    {
      rbl_die 'builder helper hash does not match host-supplied binding'
      return 1
    }
  [ "$(rbl_sha256_file "$rbl_layout")" = "$RUST_ARTIFACT_LAYOUT_SHA256" ] ||
    {
      rbl_die 'builder layout hash does not match request binding'
      return 1
    }
  rbl_validate_layout "$rbl_layout" || return 1
  rbl_validate_feature_contract request "$rbl_layout" "$rbl_request" || return 1
  rbl_build_root=$(dirname -- "$rbl_request_dir")
  rbl_actual_source_hash=$(rbl_hash_source "$rbl_build_root" "$rbl_layout" 0) || return 1
  rbl_actual_package_hashes=$(rbl_package_hashes "$rbl_build_root" "$rbl_layout" 0) || return 1
  RBL_REQUEST=$rbl_request RBL_PACKAGE=$CARGO_PACKAGE RBL_BIN=$CARGO_BIN \
  RBL_COMMIT=${LAGRANGE_CODE_COMMIT:-} RBL_SOURCE_HASH=$rbl_actual_source_hash \
  RBL_PACKAGE_HASHES=$rbl_actual_package_hashes RBL_LAYOUT=$rbl_layout \
  RBL_INPUT=$RUST_ARTIFACT_INPUT_SHA256 RBL_RECIPE=$RUST_ARTIFACT_RECIPE_SHA256 \
  RBL_CACHE=$RUST_ARTIFACT_CACHE_KEY python3 - <<'PY' || return 1
import hashlib, json, os, re
def pairs(items):
    result={}
    for key,item in items:
        if key in result: raise ValueError("duplicate-json-key")
        result[key]=item
    return result
def load(path):
    return json.load(open(path,encoding="utf-8",newline=""),object_pairs_hook=pairs,
                     parse_constant=lambda value: (_ for _ in ()).throw(ValueError("non-finite")))
value=load(os.environ["RBL_REQUEST"])
layout=load(os.environ["RBL_LAYOUT"])
required={"bins","cache_key","cache_namespace","clean_packages","compile_commit","compile_env","features","format","guard_version","h_sha256","helper_sha256","host_triple","input_sha256","k_sha256","layout_sha256","package","package_hashes","payloads","platform","profile","recipe","recipe_sha256","resolution_inputs","source_commit","transitive_package_hashes"}
if set(value)!=required or value.get("format")!="lagrange-rust-artifact-request-v1": raise SystemExit("builder-request-format-invalid")
if value.get("package")!=os.environ["RBL_PACKAGE"] or os.environ["RBL_BIN"] not in value.get("bins",[]): raise SystemExit("builder-request-target-mismatch")
if value.get("input_sha256")!=os.environ["RBL_INPUT"] or value.get("recipe_sha256")!=os.environ["RBL_RECIPE"] or value.get("cache_key")!=os.environ["RBL_CACHE"]: raise SystemExit("builder-request-hash-mismatch")
if value.get("input_sha256")!=os.environ["RBL_SOURCE_HASH"] or value.get("package_hashes")!=json.loads(os.environ["RBL_PACKAGE_HASHES"]): raise SystemExit("builder-source-package-binding-invalid")
packages=layout.get("packages")
if not isinstance(packages,dict) or set(value["package_hashes"])!=set(packages): raise SystemExit("builder-package-set-invalid")
if any(not isinstance(item,str) or not re.fullmatch(r"[0-9a-f]{64}",item) for item in value["package_hashes"].values()): raise SystemExit("builder-package-hash-invalid")
recipe=layout.get("recipes",{}).get(value["recipe"])
if not isinstance(recipe,dict) or recipe.get("package")!=value["package"] or recipe.get("bins")!=value["bins"] or recipe.get("compile_commit")!=value["compile_commit"] or recipe.get("clean_packages")!=value["clean_packages"] or recipe.get("features",[])!=value.get("features"): raise SystemExit("builder-recipe-binding-invalid")
def closure(name,visiting=None,result=None):
    if visiting is None: visiting=set()
    if result is None: result=set()
    if name in visiting: raise SystemExit("builder-package-cycle")
    if name in result: return result
    visiting.add(name)
    for dependency in packages[name]["local_dependencies"]: closure(dependency,visiting,result)
    visiting.remove(name); result.add(name)
    return result
transitive=[value["package"]]+sorted(closure(value["package"])-{value["package"]})
if value.get("transitive_package_hashes") != [{"package":name,"p_sha256":value["package_hashes"][name]} for name in transitive]: raise SystemExit("builder-transitive-p-invalid")
resolution_argv=["cargo","build","--locked","--release","--package",value["package"]]
if value["features"]: resolution_argv.extend(["--features",",".join(value["features"])])
resolution_argv.append("--bin")
resolution={"argv":resolution_argv,"default_features":True,"locked":True,"message_format":"json-render-diagnostics","verbose":True}
if value.get("resolution_inputs")!=resolution: raise SystemExit("builder-resolution-input-invalid")
policy=value.get("compile_env",{}).get("LAGRANGE_CODE_COMMIT")
actual=os.environ.get("RBL_COMMIT","")
if policy not in ("<unset>",actual): raise SystemExit("builder-commit-env-mismatch")
h_material={"format":"lagrange-build-layout-h-v1","k_sha256":value["k_sha256"],"package":value["package"],"bins":value["bins"],"recipe":value["recipe"],"recipe_sha256":value["recipe_sha256"],"transitive_package_hashes":value["transitive_package_hashes"],"resolution_inputs":value["resolution_inputs"],"compile_env":value["compile_env"],"features":value["features"],"profile":value["profile"],"platform":value["platform"],"host_triple":value["host_triple"]}
if value.get("h_sha256") != hashlib.sha256(json.dumps(h_material,sort_keys=True,separators=(",",":")).encode()).hexdigest(): raise SystemExit("builder-h-binding-invalid")
PY
  rbl_validate_native_identity "$rbl_expected_native" || return 1
  rbl_builder_native_identity "$rbl_output" || return 1
  rbl_compare_native_identity "$rbl_expected_native" \
    "$rbl_output/.release-build/native-identity.json" || return 1
  rbl_metadata=/tmp/lagrange-build-layout-metadata-$$.json
  cargo metadata --locked --offline --no-deps --format-version 1 >"$rbl_metadata" ||
    {
      rbl_die 'pinned Cargo metadata validation failed'
      return 1
    }
  rbl_validate_cargo_metadata_graph "$rbl_metadata" "$rbl_layout" "$rbl_build_root" || return 1
  rbl_validate_d4_cargo_targets "$rbl_metadata" "$rbl_layout" "$rbl_build_root" || return 1
  rm -f -- "$rbl_metadata"
  rbl_clean_mode=$(rbl_builder_guard "$rbl_request" "$rbl_layout") || return 1
  case "$rbl_clean_mode" in
  reset)
    # This target mount is already K-qualified.  A malformed or interrupted
    # ledger recreates only its release artifacts; registry/Git mounts remain.
    cargo clean --release || return 1
    ;;
  clean:*)
    rbl_clean_packages=${rbl_clean_mode#clean:}
    [ -n "$rbl_clean_packages" ] || {
      rbl_die 'target guard produced an empty reverse clean closure'
      return 1
    }
    old_ifs=$IFS; IFS=,
    for rbl_package in $rbl_clean_packages; do
      [ -n "$rbl_package" ] || {
        rbl_die 'empty Cargo clean package'
        return 1
      }
      cargo clean --release --package "$rbl_package" || return 1
    done
    IFS=$old_ifs
    ;;
  reuse) : ;;
  *) rbl_die 'target guard returned an unknown clean action'; return 1 ;;
  esac
  mkdir -p -- "$rbl_output/.release-build/producer/$CARGO_BIN" "$rbl_output/.release-build"
  rbl_producer=$rbl_output/.release-build/producer/$CARGO_BIN
  mkdir -p -- "$rbl_producer/bin"
  rbl_start=$(python3 -c 'import time; print(time.time_ns())')
  rbl_cargo_status=0
  rbl_builder_export_compile_environment "$rbl_request" "$rbl_layout" || return 1
  # -vv mixes build-script text into JSON stdout. Single -v keeps the
  # Fresh/Compiling evidence on stderr without that additional stdout.
  rbl_features_json=$(rbl_request_value "$rbl_request" features) || return 1
  case "$rbl_features_json" in
    '[]') set -- ;;
    '["market-stream-provisioning"]') set -- --features market-stream-provisioning ;;
    *) rbl_die 'validated feature selection changed before Cargo'; return 1 ;;
  esac
  set -- cargo build --locked --release --package "$CARGO_PACKAGE" "$@" --bin "$CARGO_BIN" \
    --message-format=json-render-diagnostics -v
  case "$rbl_paper_build_timings:$rbl_compile_recipe:$CARGO_BIN" in
    1:D1:api-server|1:D6:research-worker|1:D2:recommendation-runner)
      set -- rbl_run_paper_timed_cargo "$rbl_output/.paper-build-timings" "$@" ;;
  esac
  rbl_cargo_log_identity=$(rbl_cargo_failure_witness prepare "$rbl_producer/cargo.jsonl") || rbl_cargo_log_identity=
  if [ "$rbl_paper_d1_cache_enabled" = 1 ] && [ "$rbl_compile_recipe:$CARGO_BIN" = D1:api-server ] &&
      rbl_paper_d1_cache_prepare && PAPER_D1_CACHE_ID=$(rbl_request_value "$rbl_request" k_sha256); then
    export PAPER_D1_CACHE_ID RUSTC_WRAPPER=/tmp/paper-d1-cache/rustc-wrapper
  fi
  rbl_cargo_progress_marker CARGO_CALL_SITE UNKNOWN || :
  "$@" >"$rbl_producer/cargo.jsonl" \
    2>"$rbl_producer/cargo.stderr" || rbl_cargo_status=$?
  rbl_cargo_progress_marker CARGO_RETURNED "$rbl_cargo_status" || :
  rbl_end=$(python3 -c 'import time; print(time.time_ns())')
  rbl_cargo_ms=$(( (rbl_end - rbl_start) / 1000000 ))
  [ "$rbl_cargo_status" -eq 0 ] || {
    rbl_cargo_failure_witness report "$rbl_producer/cargo.jsonl" "$rbl_cargo_log_identity" \
      "$rbl_cargo_status" "$rbl_compile_recipe" "$CARGO_BIN" "$rbl_build_root" || :
    rbl_die "Cargo build failed for $CARGO_BIN"
    return 1
  }
  rbl_binary=/cargo-target/release/$CARGO_BIN
  [ -f "$rbl_binary" ] && [ ! -L "$rbl_binary" ] || {
    rbl_die 'requested Cargo executable is missing'
    return 1
  }
  [ -x "$rbl_binary" ] || {
    rbl_die 'requested Cargo executable is not executable'
    return 1
  }
  RBL_BINARY=$rbl_binary python3 - <<'PY' || return 1
import os,struct
path=os.environ["RBL_BINARY"]
with open(path,"rb") as handle: head=handle.read(20)
if len(head)<20 or head[:4]!=b"\x7fELF" or head[4]!=2 or head[5]!=1 or struct.unpack("<H",head[18:20])[0]!=62:
    raise SystemExit("requested-executable-not-elf64-x86-64")
PY
  install -m 0755 -- "$rbl_binary" "$rbl_producer/bin/$CARGO_BIN"
  rbl_builder_write_receipt "$rbl_request" "$rbl_producer" "$CARGO_BIN" \
    "$rbl_producer/cargo.jsonl" "$rbl_producer/cargo.stderr" "$rbl_cargo_ms" || return 1
  rbl_builder_finish_guard "$rbl_request" "$rbl_binary" || return 1
  if [ "$rbl_paper_d1_cache_enabled" = 1 ] && [ "$rbl_compile_recipe:$CARGO_BIN" = D1:api-server ]; then
    rbl_paper_d1_cache_export "$rbl_output"
  fi
}

rbl_guard_build() {
  rbl_request=$1
  rbl_bundle=$2
  rbl_output=$3
  [ -f "$rbl_request" ] && [ -d "$rbl_bundle" ] && [ ! -L "$rbl_bundle" ] ||
    {
      rbl_die 'verified artifact bundle paths are invalid'
      return 1
    }
  rbl_layout=$rbl_bundle/.release-build/release-build-layout.json
  rbl_helper=$rbl_bundle/.release-build/release-build-layout.sh
  [ -f "$rbl_layout" ] && [ -f "$rbl_helper" ] ||
    {
      rbl_die 'verified artifact tools are missing'
      return 1
    }
  rbl_validate_feature_contract bundle "$rbl_layout" "$rbl_request" \
    "$rbl_bundle/.release-build/bundle.json" "$rbl_bundle/.release-build/producer" || return 1
  rbl_validate_native_identity "$rbl_bundle/.release-build/native-identity.json" || return 1
  RBL_REQUEST=$rbl_request RBL_BUNDLE=$rbl_bundle RBL_LAYOUT=$rbl_layout \
  RBL_HELPER=$rbl_helper RBL_OUTPUT=$rbl_output python3 - <<'PY'
import hashlib, json, os, re, shutil, stat, struct

bundle=os.path.abspath(os.environ["RBL_BUNDLE"])
release=os.path.join(bundle,".release-build")
request_path=os.path.abspath(os.environ["RBL_REQUEST"])
layout_path=os.path.abspath(os.environ["RBL_LAYOUT"])
helper_path=os.path.abspath(os.environ["RBL_HELPER"])
output=os.path.abspath(os.environ["RBL_OUTPUT"])

def pairs(items):
    result={}
    for key,value in items:
        if key in result: raise ValueError("duplicate-json-key")
        result[key]=value
    return result
def reject(value): raise ValueError("non-finite-json-number")
def regular(path,mode=None):
    info=os.lstat(path)
    return stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode) and (mode is None or stat.S_IMODE(info.st_mode)==mode)
def directory(path):
    info=os.lstat(path)
    return stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
def raw_json(path,canonical=True):
    raw=open(path,"rb").read()
    value=json.loads(raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=reject)
    if canonical and raw != (json.dumps(value,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8"):
        raise SystemExit("guard-json-not-canonical")
    return value,raw
def sha(path):
    digest=hashlib.sha256()
    with open(path,"rb") as handle:
        for chunk in iter(lambda:handle.read(1024*1024),b""): digest.update(chunk)
    return digest.hexdigest()
def rel_path(value):
    if (not isinstance(value,str) or not value or value.startswith("/") or "\\" in value or
            "\x00" in value or os.path.normpath(value)!=value or value=="." or
            value.startswith("../") or "/../" in value or value.endswith("/..")):
        raise SystemExit("guard-path-invalid")
    return value
def elf(path):
    with open(path,"rb") as handle: head=handle.read(20)
    return len(head)>=20 and head[:4]==b"\x7fELF" and head[4]==2 and head[5]==1 and struct.unpack("<H",head[18:20])[0]==62
def tree_hash(root):
    records=[]
    for current,dirs,files in os.walk(root,topdown=True,followlinks=False):
        dirs.sort(); files.sort(); kept=[]
        for name in dirs:
            path=os.path.join(current,name); info=os.lstat(path)
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode): raise SystemExit("guard-tree-directory-invalid")
            kept.append(name)
            records.append(f"d\t{stat.S_IMODE(info.st_mode):04o}\t{os.path.relpath(path,root)}\t-\n".encode())
        dirs[:]=kept
        for name in files:
            path=os.path.join(current,name); rel=os.path.relpath(path,root); info=os.lstat(path)
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode): raise SystemExit("guard-tree-file-invalid")
            if rel==".release-build/complete": continue
            records.append(f"f\t{stat.S_IMODE(info.st_mode):04o}\t{rel}\t{sha(path)}\n".encode())
    return hashlib.sha256(b"".join(sorted(records))).hexdigest()
def entry_hash(path, rel):
    records=[]
    def walk(current,name):
        info=os.lstat(current)
        if stat.S_ISLNK(info.st_mode) or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            raise SystemExit("guard-payload-entry-invalid")
        if stat.S_ISDIR(info.st_mode):
            records.append(f"d\t{stat.S_IMODE(info.st_mode):04o}\t{name}\t-\n".encode())
            for child in sorted(os.listdir(current)): walk(os.path.join(current,child),name+"/"+child)
        else:
            records.append(f"f\t{stat.S_IMODE(info.st_mode):04o}\t{name}\t{sha(current)}\n".encode())
    walk(path,rel)
    return hashlib.sha256(b"".join(records)).hexdigest()

if not directory(bundle) or not directory(release): raise SystemExit("guard-bundle-root-invalid")
if request_path != os.path.join(release,"request.json") or not os.path.samefile(request_path,os.path.join(release,"request.json")):
    raise SystemExit("guard-request-path-invalid")
if layout_path != os.path.join(release,"release-build-layout.json") or helper_path != os.path.join(release,"release-build-layout.sh"):
    raise SystemExit("guard-tool-path-invalid")
expected_release={"bundle.json","complete","native-identity.json","release-build-layout.json","release-build-layout.sh","request.json","producer"}
if set(os.listdir(release))!=expected_release: raise SystemExit("guard-release-entries-invalid")
for name,mode in (("bundle.json",0o600),("complete",0o600),("native-identity.json",0o600),("request.json",0o600),("release-build-layout.json",0o644),("release-build-layout.sh",0o755)):
    if not regular(os.path.join(release,name),mode): raise SystemExit("guard-release-entry-invalid")
if not directory(os.path.join(release,"producer")) or not directory(os.path.join(bundle,"target")) or not directory(os.path.join(bundle,"target","release")):
    raise SystemExit("guard-required-directory-invalid")

request,request_raw=raw_json(request_path)
layout,_=raw_json(layout_path,canonical=False)
bundle_record,_=raw_json(os.path.join(release,"bundle.json"))
request_keys={"bins","cache_key","cache_namespace","clean_packages","compile_commit","compile_env","features","format","guard_version","h_sha256","helper_sha256","host_triple","input_sha256","k_sha256","layout_sha256","package","package_hashes","payloads","platform","profile","recipe","recipe_sha256","resolution_inputs","source_commit","transitive_package_hashes"}
if set(request)!=request_keys or request.get("format")!="lagrange-rust-artifact-request-v1": raise SystemExit("guard-request-schema-invalid")
if layout.get("format")!="lagrange-build-layout-v1" or layout.get("layout")!="common" or layout.get("guard_version")!="common-1": raise SystemExit("guard-layout-invalid")
if request.get("guard_version")!="common-1" or request.get("platform")!="linux/amd64" or request.get("host_triple")!="x86_64-unknown-linux-musl" or request.get("profile")!="release":
    raise SystemExit("guard-compiler-binding-invalid")
if not re.fullmatch(r"[0-9a-f]{40}",request.get("source_commit","")): raise SystemExit("guard-source-commit-invalid")
for key in ("input_sha256","recipe_sha256","k_sha256","cache_key","helper_sha256","layout_sha256","h_sha256"):
    if not re.fullmatch(r"[0-9a-f]{64}",request.get(key,"")): raise SystemExit("guard-hash-invalid")
if request["helper_sha256"] != os.environ.get("RUST_ARTIFACT_HELPER_SHA256"):
    raise SystemExit("guard-helper-binding-invalid")
if sha(helper_path)!=request["helper_sha256"] or sha(layout_path)!=request["layout_sha256"]:
    raise SystemExit("guard-tool-hash-invalid")
recipe=layout.get("recipes",{}).get(request.get("recipe"))
if not isinstance(recipe,dict) or recipe.get("package")!=request["package"] or recipe.get("bins")!=request["bins"] or recipe.get("compile_commit")!=request["compile_commit"] or recipe.get("clean_packages")!=request["clean_packages"] or recipe.get("features",[])!=request.get("features"):
    raise SystemExit("guard-recipe-invalid")
if request["recipe"]=="D8" and layout.get("runtime_payloads",{}).get("simulation") != [
        {"source":"deploy/runtime/owner-beta-simulation-entrypoint",
         "image":"/usr/local/bin/owner-beta-simulation-entrypoint"}]:
    raise SystemExit("guard-d8-runtime-payload-invalid")
packages=layout.get("packages")
if not isinstance(packages,dict) or set(request.get("package_hashes",{})) != set(packages):
    raise SystemExit("guard-package-set-invalid")
if any(not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{64}",value) for value in request["package_hashes"].values()):
    raise SystemExit("guard-package-hash-invalid")
def closure(name,visiting=None,result=None):
    if visiting is None: visiting=set()
    if result is None: result=set()
    if name in visiting: raise SystemExit("guard-package-cycle")
    if name in result: return result
    visiting.add(name)
    record=packages.get(name)
    if not isinstance(record,dict) or not isinstance(record.get("local_dependencies"),list): raise SystemExit("guard-package-graph-invalid")
    for dependency in record["local_dependencies"]:
        if dependency not in packages: raise SystemExit("guard-package-graph-invalid")
        closure(dependency,visiting,result)
    visiting.remove(name); result.add(name)
    return result
transitive=[request["package"]]+sorted(closure(request["package"])-{request["package"]})
if request.get("transitive_package_hashes") != [{"package":name,"p_sha256":request["package_hashes"][name]} for name in transitive]:
    raise SystemExit("guard-transitive-p-invalid")
resolution_argv=["cargo","build","--locked","--release","--package",request["package"]]
if request["features"]: resolution_argv.extend(["--features",",".join(request["features"])])
resolution_argv.append("--bin")
resolution={"argv":resolution_argv,"default_features":True,"locked":True,"message_format":"json-render-diagnostics","verbose":True}
if request.get("resolution_inputs") != resolution: raise SystemExit("guard-resolution-input-invalid")
expected_env={"CARGO_BUILD_JOBS":"2","CARGO_TARGET_DIR":"/cargo-target","RUSTFLAGS":"<unset>","LAGRANGE_CODE_COMMIT":request["source_commit"] if request["compile_commit"]=="present" else "<unset>"}
if request["recipe"]=="D8":
    expected_env.update({
      "R4_SIMULATION_BUILD_GIT_COMMIT":request["source_commit"],
      "R4_SIMULATION_BUILD_TOOLCHAIN":"1.97.1",
      "R4_SIMULATION_BUILD_TARGET":"x86_64-unknown-linux-musl",
      "R4_SIMULATION_BUILD_PROFILE":"release",
      "R4_SIMULATION_BUILD_ORIGIN":"official-release-v1",
      "R4_SIMULATION_BUILD_SOURCE_INPUT_SHA256":request["input_sha256"],
      "R4_SIMULATION_BUILD_RECIPE_SHA256":request["recipe_sha256"],
    })
if request.get("compile_env")!=expected_env: raise SystemExit("guard-compile-env-invalid")
expected_payloads=[{"source":item["source"],"image":item["image"]} for item in layout.get("runtime_payloads",{}).get(recipe.get("runtime_payload",""),[])]
if request.get("payloads")!=expected_payloads: raise SystemExit("guard-payload-set-invalid")
h_material={"format":"lagrange-build-layout-h-v1","k_sha256":request["k_sha256"],"package":request["package"],"bins":request["bins"],"recipe":request["recipe"],"recipe_sha256":request["recipe_sha256"],"transitive_package_hashes":request["transitive_package_hashes"],"resolution_inputs":request["resolution_inputs"],"compile_env":request["compile_env"],"features":request["features"],"profile":request["profile"],"platform":request["platform"],"host_triple":request["host_triple"]}
if request["h_sha256"]!=hashlib.sha256(json.dumps(h_material,sort_keys=True,separators=(",",":")).encode("utf-8")).hexdigest(): raise SystemExit("guard-hash-binding-invalid")

bundle_keys={"bins","cache_key","cache_namespace","compile_env","features","format","guard_version","h_sha256","helper_sha256","host_triple","k_sha256","layout_sha256","payloads","platform","profile","recipe","recipe_sha256","source_commit","source_input_sha256"}
if set(bundle_record)!=bundle_keys or bundle_record.get("format")!="lagrange-rust-artifact-bundle-v1": raise SystemExit("guard-bundle-schema-invalid")
for key in ("bins","cache_key","cache_namespace","compile_env","features","guard_version","h_sha256","helper_sha256","host_triple","k_sha256","layout_sha256","platform","profile","recipe","recipe_sha256","source_commit"):
    if bundle_record.get(key)!=request.get(key): raise SystemExit("guard-bundle-binding-invalid")
if bundle_record.get("source_input_sha256")!=request.get("input_sha256"): raise SystemExit("guard-bundle-source-invalid")

native,_=raw_json(os.path.join(release,"native-identity.json"))
native_keys={"apk_info_vv","apk_installed_packages","cargo_version","compiler_env","format","host_triple","native_packages","rustc_vv","target_platform"}
if set(native)!=native_keys or native.get("format")!="lagrange-build-layout-native-v3" or native.get("target_platform")!="linux/amd64" or native.get("host_triple")!="x86_64-unknown-linux-musl": raise SystemExit("guard-native-schema-invalid")
if native.get("compiler_env")!={"CARGO_BUILD_JOBS":"2","CARGO_TARGET_DIR":"/cargo-target","RUSTFLAGS":"<unset>"}: raise SystemExit("guard-native-env-invalid")
if native.get("native_packages")!=["build-base","musl-dev","openssl-dev","pkgconf","postgresql-dev"] or not isinstance(native.get("apk_installed_packages"),list) or not native["apk_installed_packages"] or not isinstance(native.get("apk_info_vv"),str) or not native["apk_info_vv"] or not isinstance(native.get("rustc_vv"),str) or not re.search(r"^host:\s*x86_64-unknown-linux-musl\s*$",native["rustc_vv"],re.MULTILINE) or not isinstance(native.get("cargo_version"),str) or not native["cargo_version"].startswith("cargo "):
    raise SystemExit("guard-native-identity-invalid")
complete=open(os.path.join(release,"complete"),"rb").read()
if complete!=(tree_hash(bundle)+"\n").encode("ascii"): raise SystemExit("guard-complete-invalid")

allowed_roots={".release-build","target"}
for payload in expected_payloads: allowed_roots.add(rel_path(payload["source"]).split("/",1)[0])
if set(os.listdir(bundle)) != allowed_roots: raise SystemExit("guard-bundle-root-entries-invalid")
if set(os.listdir(os.path.join(bundle,"target"))) != {"release"} or set(os.listdir(os.path.join(bundle,"target","release"))) != set(recipe["bins"]): raise SystemExit("guard-target-entries-invalid")
if set(os.listdir(os.path.join(release,"producer"))) != set(recipe["bins"]): raise SystemExit("guard-producer-parent-entries-invalid")
observed_payloads=[]
for payload in expected_payloads:
    rel=rel_path(payload["source"]); candidate=os.path.join(bundle,rel)
    if not os.path.lexists(candidate): raise SystemExit("guard-payload-missing")
    if request["recipe"]=="D8":
        info=os.lstat(candidate)
        if (rel!="deploy/runtime/owner-beta-simulation-entrypoint" or
                payload.get("image")!="/usr/local/bin/owner-beta-simulation-entrypoint" or
                stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or
                stat.S_IMODE(info.st_mode)!=0o755):
            raise SystemExit("guard-d8-runtime-payload-mode-invalid")
    observed_payloads.append({"source":rel,"image":payload["image"],"tree_sha256":entry_hash(candidate,rel)})
if bundle_record.get("payloads") != observed_payloads: raise SystemExit("guard-payload-binding-invalid")
receipt_sidecars={}
for name in recipe["bins"]:
    producer=os.path.join(release,"producer",name)
    if not directory(producer) or set(os.listdir(producer))!={"artifact.json","COMPLETE","bin","cargo.jsonl","cargo.stderr","cargo-summary.json","timing.json"}: raise SystemExit("guard-producer-entries-invalid")
    artifact_path=os.path.join(producer,"artifact.json")
    producer_complete_path=os.path.join(producer,"COMPLETE")
    if not regular(artifact_path) or not regular(producer_complete_path):
        raise SystemExit("guard-producer-receipt-file-invalid")
    if request["recipe"]=="D8" and (not regular(artifact_path,0o644) or
                                     not regular(producer_complete_path,0o644)):
        raise SystemExit("guard-d8-producer-receipt-mode-invalid")
    artifact,artifact_raw=raw_json(artifact_path)
    artifact_keys={"binary_mode","binary_sha256","bin","cache_key","cargo_success","compile_env","features","format","h_sha256","host_triple","input_sha256","package","platform","profile","recipe_sha256","source_commit"}
    if set(artifact)!=artifact_keys or artifact.get("format")!="lagrange-rust-artifact-v1" or artifact.get("bin")!=name or artifact.get("binary_mode")!="0755" or artifact.get("cargo_success") is not True: raise SystemExit("guard-artifact-schema-invalid")
    for key,expected in (("cache_key",request["cache_key"]),("compile_env",request["compile_env"]),("features",request["features"]),("h_sha256",request["h_sha256"]),("host_triple","x86_64-unknown-linux-musl"),("input_sha256",request["input_sha256"]),("package",request["package"]),("platform","linux/amd64"),("profile","release"),("recipe_sha256",request["recipe_sha256"]),("source_commit",request["source_commit"])):
        if artifact.get(key)!=expected: raise SystemExit("guard-artifact-binding-invalid")
    producer_complete=open(producer_complete_path,"rb").read()
    if not re.fullmatch(r"[0-9a-f]{64}",artifact.get("binary_sha256","")) or producer_complete!=(hashlib.sha256(artifact_raw).hexdigest()+"\n").encode("ascii"): raise SystemExit("guard-artifact-complete-invalid")
    if request["recipe"] in ("D1","D7","D8"):
        receipt_sidecars[name]={"artifact.json":artifact_raw,"COMPLETE":producer_complete}
    bindir=os.path.join(producer,"bin"); target=os.path.join(bundle,"target","release",name)
    if not directory(bindir) or set(os.listdir(bindir))!={name} or not regular(os.path.join(bindir,name),0o755) or not regular(target,0o755) or sha(target)!=artifact["binary_sha256"] or sha(os.path.join(bindir,name))!=artifact["binary_sha256"] or not elf(target): raise SystemExit("guard-binary-binding-invalid")
    summary,_=raw_json(os.path.join(producer,"cargo-summary.json"))
    if set(summary)!={"format","cargo_success","observed_bin","package","fresh_count","compiling_count","executable","cargo_ms"} or summary.get("format")!="lagrange-cargo-summary-v1" or summary.get("cargo_success") is not True or summary.get("observed_bin")!=name or summary.get("package")!=request["package"] or summary.get("executable")!="/cargo-target/release/"+name or type(summary.get("fresh_count")) is not int or summary["fresh_count"]<0 or type(summary.get("compiling_count")) is not int or summary["compiling_count"]<0 or type(summary.get("cargo_ms")) is not int or summary["cargo_ms"]<0: raise SystemExit("guard-cargo-summary-invalid")
    timing,_=raw_json(os.path.join(producer,"timing.json"))
    if set(timing)!={"format","cargo_ms"} or timing.get("format")!="lagrange-cargo-timing-v1" or type(timing.get("cargo_ms")) is not int or timing["cargo_ms"]<0 or not regular(os.path.join(producer,"cargo.jsonl")) or not regular(os.path.join(producer,"cargo.stderr")): raise SystemExit("guard-cargo-evidence-invalid")
    seen_target=False
    for raw in open(os.path.join(producer,"cargo.jsonl"),encoding="utf-8"):
        if not raw.strip(): continue
        try: event=json.loads(raw)
        except (ValueError,json.JSONDecodeError): raise SystemExit("guard-cargo-json-invalid")
        if event.get("reason")=="compiler-artifact" and (event.get("target") or {}).get("name")==name:
            if event.get("executable")!="/cargo-target/release/"+name: raise SystemExit("guard-cargo-executable-invalid")
            seen_target=True
    if not seen_target or not re.search(r"(?:^|\s)(?:Fresh|Compiling)\s",open(os.path.join(producer,"cargo.stderr"),encoding="utf-8").read()): raise SystemExit("guard-cargo-evidence-invalid")

if os.path.lexists(output):
    if not directory(output): raise SystemExit("guard-output-invalid")
else:
    os.makedirs(output,mode=0o755)
def copy_one(src,dst):
    info=os.lstat(src)
    if stat.S_ISLNK(info.st_mode) or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)): raise SystemExit("guard-payload-entry-invalid")
    if stat.S_ISDIR(info.st_mode):
        os.makedirs(dst,exist_ok=True); os.chmod(dst,stat.S_IMODE(info.st_mode))
        for child in sorted(os.listdir(src)): copy_one(os.path.join(src,child),os.path.join(dst,child))
        os.utime(dst,ns=(info.st_atime_ns,info.st_mtime_ns))
    else:
        os.makedirs(os.path.dirname(dst),exist_ok=True); shutil.copyfile(src,dst); os.chmod(dst,stat.S_IMODE(info.st_mode)); os.utime(dst,ns=(info.st_atime_ns,info.st_mtime_ns))
for item in recipe["runtime_binaries"]:
    copy_one(os.path.join(bundle,"target","release",item["bin"]),os.path.join(output,"target","release",item["bin"]))
for item in expected_payloads:
    source=rel_path(item["source"]); src=os.path.join(bundle,source)
    if not os.path.lexists(src): raise SystemExit("guard-payload-missing")
    copy_one(src,os.path.join(output,source))
if request["recipe"] in ("D1","D7","D8"):
    if request["recipe"]=="D8":
        pair=receipt_sidecars.get("owner-beta-simulation-runner")
        if pair is None: raise SystemExit("guard-d8-receipt-missing")
        receipt_parent=output
        for part in ("provenance","owner-beta-simulation-runner"):
            receipt_parent=os.path.join(receipt_parent,part)
            if os.path.lexists(receipt_parent):
                if not directory(receipt_parent): raise SystemExit("guard-receipt-directory-invalid")
            else:
                os.mkdir(receipt_parent,0o755)
        if set(os.listdir(receipt_parent)) not in (set(),{"artifact.json","COMPLETE"}):
            raise SystemExit("guard-receipt-directory-entries-invalid")
        for file_name,raw in pair.items():
            path=os.path.join(receipt_parent,file_name)
            if os.path.lexists(path):
                if not regular(path,0o444) or open(path,"rb").read()!=raw:
                    raise SystemExit("guard-receipt-existing-mismatch")
                continue
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o444)
            with os.fdopen(fd,"wb") as handle:
                handle.write(raw); handle.flush(); os.fsync(handle.fileno())
            os.chmod(path,0o444)
    else:
        expected_bins={"D1":["api-server"],"D7":["paper-runner","owner-beta-paper-ops-native"]}[request["recipe"]]
        if set(receipt_sidecars)!=set(expected_bins): raise SystemExit("guard-receipt-bin-set-invalid")
        expected_modes={"artifact.json":0o444,"COMPLETE":0o444}
        provenance_root=os.path.join(output,"provenance")
        if os.path.lexists(provenance_root):
            if not directory(provenance_root) or stat.S_IMODE(os.lstat(provenance_root).st_mode)!=0o755:
                raise SystemExit("guard-receipt-root-invalid")
            if set(os.listdir(provenance_root)) not in (set(),set(expected_bins)):
                raise SystemExit("guard-receipt-root-entries-invalid")
        receipt_destinations=[]
        for bin_name in expected_bins:
            receipt_parent=os.path.join(output,"provenance",bin_name)
            relative=os.path.relpath(receipt_parent,output).split(os.sep)
            current=output
            if os.path.lexists(current) and not directory(current): raise SystemExit("guard-output-invalid")
            for part in relative:
                current=os.path.join(current,part)
                if os.path.lexists(current) and (not directory(current) or
                        stat.S_IMODE(os.lstat(current).st_mode)!=0o755):
                    raise SystemExit("guard-receipt-directory-invalid")
            if os.path.lexists(receipt_parent) and set(os.listdir(receipt_parent)) not in (set(),{"artifact.json","COMPLETE"}):
                raise SystemExit("guard-receipt-directory-entries-invalid")
            for file_name,raw in receipt_sidecars[bin_name].items():
                path=os.path.join(receipt_parent,file_name)
                if os.path.lexists(path) and (not regular(path,expected_modes[file_name]) or open(path,"rb").read()!=raw):
                    raise SystemExit("guard-receipt-existing-mismatch")
            receipt_destinations.append((bin_name,receipt_parent))
        # Validate every target before publishing any pair. This keeps a failed
        # multi-bin D7 transfer from exposing a partial set of producer proofs.
        for bin_name,receipt_parent in receipt_destinations:
            current=output
            relative=os.path.relpath(receipt_parent,output).split(os.sep)
            for part in relative:
                current=os.path.join(current,part)
                if not os.path.lexists(current):
                    os.mkdir(current,0o755); os.chmod(current,0o755)
            for file_name,raw in receipt_sidecars[bin_name].items():
                path=os.path.join(receipt_parent,file_name)
                if os.path.lexists(path): continue
                fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,expected_modes[file_name])
                with os.fdopen(fd,"wb") as handle:
                    handle.write(raw); handle.flush(); os.fsync(handle.fileno())
                os.chmod(path,expected_modes[file_name])
PY
}

rbl_execution_value=$(printenv RELEASE_BUILD_LAYOUT_EXECUTION 2>/dev/null || true)
rbl_first_arg=
[ "$#" -gt 0 ] && rbl_first_arg=$1
if [ "$rbl_execution_value" = 1 ] || [ "$rbl_first_arg" = --builder ] || [ "$rbl_first_arg" = --guard-build ]; then
  case "$1" in
    --native)
      shift
      rbl_builder_native_identity "$1" || exit 1
      ;;
    --builder)
      shift
      rbl_builder_compile "$1" "$2" || exit 1
      ;;
    --guard-build)
      shift
      rbl_guard_request=$1
      rbl_guard_bundle=$2
      rbl_guard_output=$3
      # Product Dockerfiles perform the helper hash check before dispatch.  The
      # dispatch still revalidates the immutable bundle and copies only the
      # declared original paths.
      [ -n "$RUST_ARTIFACT_BUNDLE_SHA256" ] || {
        rbl_die 'bundle hash build argument is empty'
        exit 1
      }
      [ "$(rbl_tree_hash "$rbl_guard_bundle")" = "$RUST_ARTIFACT_BUNDLE_SHA256" ] ||
        {
          rbl_die 'artifact bundle hash does not match host binding'
          exit 1
        }
      rbl_guard_build "$rbl_guard_request" "$rbl_guard_bundle" "$rbl_guard_output" || exit 1
      ;;
    *) rbl_die 'unknown builder dispatch'; exit 1 ;;
  esac
fi

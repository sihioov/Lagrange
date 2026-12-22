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
RBL_SOURCED_DIR=
if [ -n "${BASH_VERSION:-}" ]; then
  eval 'if [ -n "${BASH_SOURCE[0]:-}" ]; then RBL_SOURCED_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd || true); fi'
fi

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
            "clean_packages":["api-server","api-server-auth","auth","collectors",
                              "domain","factor-engine","job-queue","kis-client","market-data","market-stream",
                              "portfolio-model","r5-close-custody","result-model","risk-gateway","selector"],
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
            "clean_packages":["auth","collectors","domain","factor-engine",
                               "job-queue","kis-client","market-data","market-stream",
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
  rbl_py_dir=$(rbl_py_lib_dir) || return 1
  RBL_DRAINED_ATTESTATION_PATH=$1 RBL_DRAINED_ATTESTATION_COMMIT=$2 python3 "$rbl_py_dir/attestation.py"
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

rbl_py_lib_dir() {
  if [ -n "${RBL_LIB_DIR:-}" ]; then
    printf '%s\n' "$RBL_LIB_DIR"
    return 0
  fi
  rbl_helper_file=$(rbl_helper_path 2>/dev/null || true)
  if [ -n "$rbl_helper_file" ]; then
    rbl_candidate_dir=$(dirname "$rbl_helper_file")/release_build_layout
    if [ -d "$rbl_candidate_dir" ]; then
      printf '%s\n' "$rbl_candidate_dir"
      return 0
    fi
  fi
  if [ -n "${RBL_SOURCED_DIR:-}" ] && [ -d "$RBL_SOURCED_DIR/release_build_layout" ]; then
    printf '%s\n' "$RBL_SOURCED_DIR/release_build_layout"
    return 0
  fi
  if [ -n "$rbl_helper_file" ]; then
    printf '%s\n' "$(dirname "$rbl_helper_file")/release_build_layout"
    return 0
  fi
  rbl_die 'unable to locate release_build_layout Python library directory'
  return 1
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
if len(inventory["package_dirs"]) != 16 or len(set(inventory["package_dirs"])) != 16:
    raise SystemExit("workspace-member-inventory-invalid")
packages = value["packages"]
expected_packages = {
    "api-server","api-server-auth","auth","collectors","domain",
    "factor-engine","job-queue","kis-client","market-data","market-stream","migration-contract",
    "portfolio-model","r5-close-custody","result-model","risk-gateway","selector"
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
    "clean_packages":["api-server","api-server-auth","auth","collectors",
                       "domain","factor-engine","job-queue","kis-client","market-data","market-stream",
                       "portfolio-model","r5-close-custody","result-model","risk-gateway","selector"],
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
    "clean_packages":["auth","collectors","domain","factor-engine",
                       "job-queue","kis-client","market-data","market-stream",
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
        expected_source=os.path.realpath(os.path.join(root,"crates/job-queue/src/bin/kis-market-stream-state.rs"))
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
  RBL_DOCKERIGNORE_HASH=$RBL_DOCKERIGNORE_SHA256 python3 "$(rbl_py_lib_dir)/runtime_payload.py" inventory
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
  RBL_DOCKERIGNORE_HASH=$RBL_DOCKERIGNORE_SHA256 python3 "$(rbl_py_lib_dir)/runtime_payload.py" copy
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
  RBL_DOCKERIGNORE_HASH=$RBL_DOCKERIGNORE_SHA256 python3 "$(rbl_py_lib_dir)/runtime_payload.py" verify-copy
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
  RBL_PACKAGE_HASHES=$rbl_package_hashes_value python3 "$(rbl_py_lib_dir)/bundle.py" make-context || return 1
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
  python3 "$(rbl_py_lib_dir)/bundle.py" verify-producer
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
  RBL_ATTEMPT_LABEL=$rbl_attempt_label python3 "$(rbl_py_lib_dir)/attempt_log.py" "$@"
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
  rbl_args="--pull=false --progress=plain --platform $RBL_PLATFORM --file $RELEASE_BUILD_LAYOUT_SOURCE_ROOT/deploy/build/Dockerfile.rust-artifacts --target artifacts --output type=local,dest=$rbl_partial"
  if [ "$rbl_compile_commit" = present ]; then
    rbl_commit_arg="--build-arg=LAGRANGE_CODE_COMMIT=$RELEASE_BUILD_LAYOUT_COMMIT"
  else
    rbl_commit_arg=
  fi
  # This is the sole producer invocation path. It is intentionally one bin per
  # call; D2/D6 never become an artificial multi-bin Cargo command.
  if RBL_OBSERVATION_REQUEST="$rbl_request" rbl_capture_attempt_log "$rbl_state_root" "$rbl_log" "producer-$rbl_recipe-$rbl_bin" \
      docker buildx build $rbl_args \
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
  printf '%s\n' "$rbl_output" || {
    rbl_produce_bin_status=$?
    rbl_producer_phase_marker OUTPUT_PATH "$rbl_produce_bin_status" || :
    return "$rbl_produce_bin_status"
  }
}

rbl_entry_hash() {
  rbl_entry_root=$1
  rbl_entry_rel=$2
  rbl_py_dir=$(rbl_py_lib_dir) || return 1
  RBL_ENTRY_ROOT=$rbl_entry_root RBL_ENTRY_REL=$rbl_entry_rel python3 "$rbl_py_dir/bundle.py" entry-hash
}

rbl_bundle_tree_hash() {
  rbl_bundle=$1
  rbl_py_dir=$(rbl_py_lib_dir) || return 1
  RBL_BUNDLE=$rbl_bundle python3 "$rbl_py_dir/bundle.py" bundle-tree-hash
}

rbl_copy_entry() {
  rbl_copy_source=$1
  rbl_copy_destination=$2
  rbl_py_dir=$(rbl_py_lib_dir) || return 1
  RBL_COPY_SOURCE=$rbl_copy_source RBL_COPY_DESTINATION=$rbl_copy_destination python3 "$rbl_py_dir/bundle.py" copy-entry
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
  python3 "$(rbl_py_lib_dir)/bundle.py" bundle-create || return 1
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
  python3 "$(rbl_py_lib_dir)/bundle.py" bundle-verify || return 1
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
  python3 "$(rbl_py_lib_dir)/gate.py"
}

release_build_layout_archive_scan() {
  rbl_archive=$1
  rbl_image_id=$2
  rbl_platform=$3
  rbl_commit=$4
  rbl_request=$5
  rbl_result=$6
  RBL_ARCHIVE=$rbl_archive RBL_IMAGE_ID=$rbl_image_id RBL_PLATFORM=$rbl_platform \
  RBL_COMMIT=$rbl_commit RBL_REQUEST=$rbl_request RBL_RESULT=$rbl_result python3 "$(rbl_py_lib_dir)/archive_scan.py" archive-scan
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
  RBL_DOCKERIGNORE_HASH=$RBL_DOCKERIGNORE_SHA256 python3 "$(rbl_py_lib_dir)/archive_scan.py" product-request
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
            not re.fullmatch(r"(?:crates/(?:api-server|auth|domain|factor-engine|job-queue|kis-client|market-data|market-stream|portfolio-model|r5-close-custody|result-model|risk-gateway|selector)|apps/api-server/auth|data-pipelines/collectors|tests/integration/migration-contract)/(?:[a-z0-9_/-]+/)?[a-z0-9_-]+\.rs",path) or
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

rbl_builder_compile() {
  rbl_clear_simulation_build_identity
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
  rbl_cargo_log_identity=$(rbl_cargo_failure_witness prepare "$rbl_producer/cargo.jsonl") || rbl_cargo_log_identity=
  rbl_cargo_progress_marker CARGO_CALL_SITE UNKNOWN || :
  cargo build --locked --release --package "$CARGO_PACKAGE" "$@" --bin "$CARGO_BIN" \
    --message-format=json-render-diagnostics -v >"$rbl_producer/cargo.jsonl" \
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

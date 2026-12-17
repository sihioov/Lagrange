#!/usr/bin/env python3
"""Host-only context, producer verification, and bundle assembly/verification helpers."""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys


def make_context():
    source = os.path.abspath(os.environ["RBL_SOURCE_ROOT"])
    layout_path = os.path.abspath(os.environ["RBL_LAYOUT"])
    partial = os.path.abspath(os.environ["RBL_PARTIAL"])
    layout = json.load(open(layout_path, encoding="utf-8"))
    inventory = layout["source_inventory"]
    package_hashes = json.loads(os.environ["RBL_PACKAGE_HASHES"])
    if set(package_hashes) != set(layout["packages"]) or any(
            not isinstance(value, str) or len(value) != 64 for value in package_hashes.values()):
        raise SystemExit("context-package-hashes-invalid")

    def tracked(spec):
        out = subprocess.run(
            ["git", "-c", "safe.directory=" + source, "-C", source, "ls-files", "-z", "--", spec],
            check=True, stdout=subprocess.PIPE).stdout
        values = [item.decode("utf-8") for item in out.split(b"\0") if item]
        if not values:
            raise SystemExit("context-input-untracked-or-empty")
        return values

    selected = set()
    for spec in inventory["root_files"] + inventory["package_dirs"] + inventory["external_compile_inputs"]:
        for rel in tracked(spec):
            selected.add(rel)
            parent = os.path.dirname(rel)
            while parent and parent != ".":
                selected.add(parent)
                parent = os.path.dirname(parent)

    def copy_entry_rel(rel):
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

    for rel in sorted(selected, key=lambda x: (x.count("/"), x)):
        copy_entry_rel(rel)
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
    native_identity = os.environ["RBL_NATIVE_IDENTITY"]
    if os.path.lexists(native_identity):
        info = os.lstat(native_identity)
        if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or
                stat.S_IMODE(info.st_mode) != 0o600 or info.st_uid != os.geteuid()):
            raise SystemExit("context-native-identity-invalid")
        shutil.copyfile(native_identity, os.path.join(release_dir, "expected-native-identity.json"))
        os.chmod(os.path.join(release_dir, "expected-native-identity.json"), 0o600)
    recipe = layout["recipes"][os.environ["RBL_RECIPE"]]
    payloads = layout["runtime_payloads"].get(recipe.get("runtime_payload", ""), [])

    def closure(name, visiting=None, result=None):
        if visiting is None:
            visiting = set()
        if result is None:
            result = set()
        if name in visiting:
            raise SystemExit("package-graph-cycle")
        if name in result:
            return result
        visiting.add(name)
        for dependency in layout["packages"][name]["local_dependencies"]:
            closure(dependency, visiting, result)
        visiting.remove(name)
        result.add(name)
        return result

    transitive = [recipe["package"]] + sorted(closure(recipe["package"]) - {recipe["package"]})
    features = recipe.get("features", [])
    resolution_argv = ["cargo", "build", "--locked", "--release", "--package", recipe["package"]]
    if features:
        resolution_argv.extend(["--features", ",".join(features)])
    resolution_argv.append("--bin")
    resolution_inputs = {
        "argv": resolution_argv,
        "default_features": True,
        "locked": True,
        "message_format": "json-render-diagnostics",
        "verbose": True,
    }
    compile_env = {
        "CARGO_BUILD_JOBS": "2",
        "CARGO_TARGET_DIR": "/cargo-target",
        "RUSTFLAGS": "<unset>",
        "LAGRANGE_CODE_COMMIT": (os.environ["RBL_COMMIT"] if recipe["compile_commit"] == "present" else "<unset>"),
    }
    if os.environ["RBL_RECIPE"] == "D8":
        compile_env.update({
            "R4_SIMULATION_BUILD_GIT_COMMIT": os.environ["RBL_COMMIT"],
            "R4_SIMULATION_BUILD_TOOLCHAIN": "1.97.1",
            "R4_SIMULATION_BUILD_TARGET": "x86_64-unknown-linux-musl",
            "R4_SIMULATION_BUILD_PROFILE": "release",
            "R4_SIMULATION_BUILD_ORIGIN": "official-release-v1",
            "R4_SIMULATION_BUILD_SOURCE_INPUT_SHA256": os.environ["RBL_SOURCE_HASH"],
            "R4_SIMULATION_BUILD_RECIPE_SHA256": os.environ["RBL_RECIPE_HASH"],
        })
    request = {
        "format": "lagrange-rust-artifact-request-v1",
        "recipe": os.environ["RBL_RECIPE"],
        "package": recipe["package"],
        "bins": recipe["bins"],
        "compile_commit": recipe["compile_commit"],
        "source_commit": os.environ["RBL_COMMIT"],
        "platform": "linux/amd64",
        "host_triple": "x86_64-unknown-linux-musl",
        "profile": "release",
        "features": features,
        "compile_env": compile_env,
        "clean_packages": recipe["clean_packages"],
        "package_hashes": package_hashes,
        "transitive_package_hashes": [{"package": name, "p_sha256": package_hashes[name]} for name in transitive],
        "resolution_inputs": resolution_inputs,
        "input_sha256": os.environ["RBL_SOURCE_HASH"],
        "recipe_sha256": os.environ["RBL_RECIPE_HASH"],
        "k_sha256": os.environ["RBL_K_HASH"],
        "cache_key": os.environ["RBL_CACHE_KEY"],
        "helper_sha256": os.environ["RBL_HELPER_HASH"],
        "layout_sha256": os.environ["RBL_LAYOUT_HASH"],
        "guard_version": "common-1",
        "cache_namespace": os.environ["RBL_NAMESPACE"],
        "payloads": [{"source": item["source"], "image": item["image"]} for item in payloads],
    }
    h_material = {
        "format": "lagrange-build-layout-h-v1",
        "k_sha256": request["k_sha256"],
        "package": request["package"],
        "bins": request["bins"],
        "recipe": request["recipe"],
        "recipe_sha256": request["recipe_sha256"],
        "transitive_package_hashes": request["transitive_package_hashes"],
        "resolution_inputs": request["resolution_inputs"],
        "compile_env": request["compile_env"],
        "features": request["features"],
        "profile": request["profile"],
        "platform": request["platform"],
        "host_triple": request["host_triple"],
    }
    request["h_sha256"] = hashlib.sha256(
        json.dumps(h_material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    with open(os.path.join(release_dir, "request.json"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(request, sort_keys=True, separators=(",", ":")) + "\n")
    os.chmod(os.path.join(release_dir, "request.json"), 0o600)


def verify_producer():
    directory = os.path.abspath(os.environ["RBL_PRODUCER"])
    request = json.load(open(os.environ["RBL_REQUEST"], encoding="utf-8"))
    bin_name = os.environ["RBL_BIN"]
    allowed = {"artifact.json", "COMPLETE", "bin", "cargo.jsonl", "cargo.stderr", "cargo-summary.json", "timing.json"}

    # Observation custody only; these snapshots never replace the verifier below.
    def observation_snapshot(path):
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1:
            raise ValueError("unsafe observation original")
        return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns,
                info.st_uid, stat.S_IMODE(info.st_mode), info.st_nlink]

    observation_paths = {name: os.path.join(directory, name) for name in allowed if name != "bin"}
    observation_paths["binary"] = os.path.join(directory, "bin", bin_name)
    observation_paths["request"] = os.environ["RBL_REQUEST"]
    try:
        observation_before = {name: observation_snapshot(path) for name, path in observation_paths.items()}
    except Exception:
        observation_before = None

    def regular(path):
        try:
            info = os.lstat(path)
        except OSError:
            return False
        return stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)

    def directory_ok(path):
        try:
            info = os.lstat(path)
        except OSError:
            return False
        return stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)

    if not directory_ok(directory) or set(os.listdir(directory)) != allowed:
        raise SystemExit("producer-layout-invalid")
    for name in ("artifact.json", "COMPLETE", "cargo.jsonl", "cargo.stderr", "cargo-summary.json", "timing.json"):
        if not regular(os.path.join(directory, name)):
            raise SystemExit("producer-evidence-missing")
    if request.get("recipe") == "D8":
        if any(stat.S_IMODE(os.lstat(os.path.join(directory, name)).st_mode) != 0o644
               for name in ("artifact.json", "COMPLETE")):
            raise SystemExit("producer-d8-receipt-mode-invalid")
    bindir = os.path.join(directory, "bin")
    if not directory_ok(bindir) or set(os.listdir(bindir)) != {bin_name}:
        raise SystemExit("producer-bin-layout-invalid")
    binary = os.path.join(bindir, bin_name)
    if not regular(binary) or stat.S_IMODE(os.stat(binary).st_mode) != 0o755:
        raise SystemExit("producer-binary-mode-invalid")

    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError("duplicate-json-key")
            value[key] = item
        return value

    def reject(v):
        raise ValueError("non-finite-json-number")

    record = json.load(open(os.path.join(directory, "artifact.json"), encoding="utf-8", newline=""),
                       object_pairs_hook=pairs, parse_constant=reject)
    artifact_raw = open(os.path.join(directory, "artifact.json"), "rb").read()
    if artifact_raw != (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"):
        raise SystemExit("artifact-json-not-canonical")
    required = {"binary_mode", "binary_sha256", "bin", "cache_key", "cargo_success", "compile_env", "features",
                "format", "h_sha256", "host_triple", "input_sha256", "package", "platform", "profile", "recipe_sha256",
                "source_commit"}
    if set(record) != required:
        raise SystemExit("artifact-json-keys-invalid")
    expected = {
        "format": "lagrange-rust-artifact-v1", "source_commit": request["source_commit"],
        "package": request["package"], "bin": bin_name, "platform": "linux/amd64",
        "host_triple": "x86_64-unknown-linux-musl", "profile": "release", "features": request["features"],
        "compile_env": request["compile_env"], "cache_key": request["cache_key"],
        "input_sha256": request["input_sha256"], "recipe_sha256": request["recipe_sha256"],
        "h_sha256": request["h_sha256"], "cargo_success": True, "binary_mode": "0755",
    }
    for key, value in expected.items():
        if record.get(key) != value:
            raise SystemExit("artifact-field-mismatch-" + key)
    if not re.fullmatch(r"[0-9a-f]{64}", record["binary_sha256"]):
        raise SystemExit("binary-hash-invalid")
    digest = hashlib.sha256()
    with open(binary, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != record["binary_sha256"]:
        raise SystemExit("binary-hash-mismatch")
    raw = open(os.path.join(directory, "artifact.json"), "rb").read()
    if open(os.path.join(directory, "COMPLETE"), "rb").read() != (hashlib.sha256(raw).hexdigest() + "\n").encode():
        raise SystemExit("complete-mismatch")
    summary_raw = open(os.path.join(directory, "cargo-summary.json"), "rb").read()
    summary = json.loads(summary_raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject)
    if summary_raw != (json.dumps(summary, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"):
        raise SystemExit("cargo-summary-not-canonical")
    if set(summary) != {"format", "cargo_success", "observed_bin", "package", "fresh_count", "compiling_count", "executable", "cargo_ms"} or \
            summary.get("format") != "lagrange-cargo-summary-v1" or summary.get("cargo_success") is not True or \
            summary.get("observed_bin") != bin_name or summary.get("package") != request["package"] or \
            summary.get("executable") != "/cargo-target/release/" + bin_name or \
            type(summary.get("fresh_count")) is not int or summary["fresh_count"] < 0 or \
            type(summary.get("compiling_count")) is not int or summary["compiling_count"] < 0 or \
            type(summary.get("cargo_ms")) is not int or summary["cargo_ms"] < 0:
        raise SystemExit("cargo-summary-invalid")
    timing_raw = open(os.path.join(directory, "timing.json"), "rb").read()
    timing = json.loads(timing_raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject)
    if timing_raw != (json.dumps(timing, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"):
        raise SystemExit("timing-json-not-canonical")
    if set(timing) != {"format", "cargo_ms"} or timing.get("format") != "lagrange-cargo-timing-v1" or \
            type(timing.get("cargo_ms")) is not int or timing["cargo_ms"] < 0:
        raise SystemExit("timing-invalid")
    seen_target = False
    for raw in open(os.path.join(directory, "cargo.jsonl"), encoding="utf-8"):
        if not raw.strip():
            continue
        try:
            event = json.loads(raw)
        except (ValueError, json.JSONDecodeError):
            raise SystemExit("cargo-json-invalid")
        if event.get("reason") == "compiler-artifact" and (event.get("target") or {}).get("name") == bin_name:
            if event.get("executable") != "/cargo-target/release/" + bin_name:
                raise SystemExit("cargo-json-executable-invalid")
            seen_target = True
    if not seen_target or not re.search(r"(?:^|\s)(?:Fresh|Compiling)\s", open(os.path.join(directory, "cargo.stderr"), encoding="utf-8").read()):
        raise SystemExit("cargo-evidence-invalid")
    # Private helper wire, after all existing verification. No new receipt fields.
    try:
        if os.environ.get("PAPER_STATE_ROOT") and observation_before is not None:
            after = {name: observation_snapshot(path) for name, path in observation_paths.items()}
            request_raw = open(os.environ["RBL_REQUEST"], "rb").read(65537)
            if (after == observation_before and after == {name: observation_snapshot(path) for name, path in observation_paths.items()} and len(request_raw) <= 65536 and
                    request_raw == (json.dumps(request, sort_keys=True, separators=(",", ":")) + "\n").encode()):
                value = {"request_sha256": hashlib.sha256(request_raw).hexdigest(), "files": after}
                print("RBL_PRODUCER_ORIGINALS|" + json.dumps(value, sort_keys=True, separators=(",", ":")), file=sys.stderr)
    except Exception:
        pass


def entry_hash():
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


def bundle_tree_hash():
    root = os.path.abspath(os.environ["RBL_BUNDLE"])
    records = []
    for current, dirs, files in os.walk(root, topdown=True, followlinks=False):
        dirs.sort()
        files.sort()
        kept = []
        for name in dirs:
            path = os.path.join(current, name)
            info = os.lstat(path)
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                raise SystemExit("bundle-directory-invalid")
            kept.append(name)
            rel = os.path.relpath(path, root)
            records.append(f"d\t{stat.S_IMODE(info.st_mode):04o}\t{rel}\t-\n".encode())
        dirs[:] = kept
        for name in files:
            path = os.path.join(current, name)
            if os.path.relpath(path, root) == ".release-build/complete":
                continue
            info = os.lstat(path)
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                raise SystemExit("bundle-file-invalid")
            digest = hashlib.sha256()
            with open(path, "rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
            records.append(f"f\t{stat.S_IMODE(info.st_mode):04o}\t{os.path.relpath(path, root)}\t{digest.hexdigest()}\n".encode())
    print(hashlib.sha256(b"".join(sorted(records))).hexdigest())


def copy_entry():
    source = os.path.abspath(os.environ["RBL_COPY_SOURCE"])
    destination = os.path.abspath(os.environ["RBL_COPY_DESTINATION"])

    def copy_one(src, dst):
        info = os.lstat(src)
        if stat.S_ISLNK(info.st_mode) or not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            raise SystemExit("copy-source-special-or-symlink")
        if stat.S_ISDIR(info.st_mode):
            os.makedirs(dst, exist_ok=True)
            os.chmod(dst, stat.S_IMODE(info.st_mode))
            for name in sorted(os.listdir(src)):
                copy_one(os.path.join(src, name), os.path.join(dst, name))
            os.utime(dst, ns=(info.st_atime_ns, info.st_mtime_ns))
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
            os.chmod(dst, stat.S_IMODE(info.st_mode))
            os.utime(dst, ns=(info.st_atime_ns, info.st_mtime_ns))

    copy_one(source, destination)


def bundle_create():
    partial = os.path.abspath(os.environ["RBL_PARTIAL"])
    request = json.load(open(os.environ["RBL_REQUEST"], encoding="utf-8"))
    recipe = json.loads(os.environ["RBL_RECIPE_JSON"])
    payloads = json.loads(os.environ["RBL_PAYLOADS_JSON"])
    bundle = {
        "format": "lagrange-rust-artifact-bundle-v1", "recipe": os.environ["RBL_RECIPE"],
        "bins": recipe["bins"], "source_commit": os.environ["RBL_SOURCE_COMMIT"],
        "source_input_sha256": os.environ["RBL_SOURCE_HASH"], "recipe_sha256": os.environ["RBL_RECIPE_HASH"],
        "h_sha256": request["h_sha256"],
        "helper_sha256": os.environ["RBL_HELPER_HASH"], "layout_sha256": os.environ["RBL_LAYOUT_HASH"],
        "k_sha256": os.environ["RBL_K_HASH"],
        "cache_key": os.environ["RBL_CACHE_KEY"], "cache_namespace": os.environ["RBL_CACHE_NAMESPACE"],
        "guard_version": "common-1", "platform": "linux/amd64", "host_triple": "x86_64-unknown-linux-musl",
        "profile": "release", "features": request["features"], "compile_env": request["compile_env"], "payloads": payloads,
    }
    path = os.path.join(partial, ".release-build", "bundle.json")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(bundle, sort_keys=True, separators=(",", ":")) + "\n")
    os.chmod(path, 0o600)


def bundle_verify():
    bundle = os.path.abspath(os.environ["RBL_BUNDLE"])
    layout = json.load(open(os.environ["RBL_LAYOUT"], encoding="utf-8"))
    recipe = layout["recipes"].get(os.environ["RBL_RECIPE"])
    if recipe is None:
        raise SystemExit("bundle-recipe-unknown")

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate-json-key")
            result[key] = value
        return result

    def reject(v):
        raise ValueError("non-finite-json-number")

    def regular(path, mode=None):
        info = os.lstat(path)
        return stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode) and (mode is None or stat.S_IMODE(info.st_mode) == mode)

    def directory(path):
        info = os.lstat(path)
        return stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)

    release = os.path.join(bundle, ".release-build")
    if not directory(release) or not directory(os.path.join(bundle, "target")) or not directory(os.path.join(bundle, "target/release")):
        raise SystemExit("bundle-required-directory-missing")
    allowed = {"bundle.json", "complete", "native-identity.json", "release-build-layout.json", "release-build-layout.sh", "request.json", "producer"}
    if set(os.listdir(release)) != allowed:
        raise SystemExit("bundle-release-entries-invalid")
    for name, mode in (("bundle.json", 0o600), ("complete", 0o600), ("native-identity.json", 0o600), ("request.json", 0o600), ("release-build-layout.json", 0o644), ("release-build-layout.sh", 0o755)):
        if not regular(os.path.join(release, name), mode):
            raise SystemExit("bundle-release-file-invalid")
    request_raw = open(os.path.join(release, "request.json"), "rb").read()
    bundle_raw = open(os.path.join(release, "bundle.json"), "rb").read()
    request = json.loads(request_raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject)
    record = json.loads(bundle_raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject)
    if request_raw != (json.dumps(request, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8") or bundle_raw != (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"):
        raise SystemExit("bundle-json-not-canonical")
    required = {"bins", "cache_key", "cache_namespace", "compile_env", "features", "format", "guard_version", "h_sha256", "helper_sha256", "host_triple", "k_sha256", "layout_sha256", "payloads", "platform", "profile", "recipe", "recipe_sha256", "source_commit", "source_input_sha256"}
    if set(record) != required:
        raise SystemExit("bundle-json-keys-invalid")
    if record["format"] != "lagrange-rust-artifact-bundle-v1" or record["recipe"] != os.environ["RBL_RECIPE"] or record["source_commit"] != os.environ["RBL_SOURCE_COMMIT"] or record["source_input_sha256"] != os.environ["RBL_SOURCE_HASH"] or record["helper_sha256"] != os.environ["RBL_HELPER_HASH"] or record["layout_sha256"] != os.environ["RBL_LAYOUT_HASH"] or record["recipe_sha256"] != os.environ["RBL_RECIPE_HASH"]:
        raise SystemExit("bundle-binding-invalid")
    if record["k_sha256"] != request.get("k_sha256") or record["cache_key"] != request.get("cache_key"):
        raise SystemExit("bundle-cache-binding-invalid")
    if record["h_sha256"] != request.get("h_sha256"):
        raise SystemExit("bundle-h-binding-invalid")
    if record["bins"] != recipe["bins"] or record["platform"] != "linux/amd64" or record["host_triple"] != "x86_64-unknown-linux-musl" or record["profile"] != "release" or record["features"] != request.get("features") or record["compile_env"] != request["compile_env"]:
        raise SystemExit("bundle-compiler-binding-invalid")
    request_keys = {"bins", "cache_key", "cache_namespace", "clean_packages", "compile_commit", "compile_env", "features", "format", "guard_version", "h_sha256", "helper_sha256", "host_triple", "input_sha256", "k_sha256", "layout_sha256", "package", "package_hashes", "payloads", "platform", "profile", "recipe", "recipe_sha256", "resolution_inputs", "source_commit", "transitive_package_hashes"}
    if set(request) != request_keys or request.get("format") != "lagrange-rust-artifact-request-v1" or request.get("recipe") != os.environ["RBL_RECIPE"] or request.get("package") != recipe["package"] or request.get("bins") != recipe["bins"] or request.get("features") != recipe.get("features", []) or request.get("source_commit") != os.environ["RBL_SOURCE_COMMIT"] or request.get("input_sha256") != os.environ["RBL_SOURCE_HASH"] or request.get("recipe_sha256") != os.environ["RBL_RECIPE_HASH"]:
        raise SystemExit("bundle-request-invalid")
    expected_hashes = json.loads(os.environ["RBL_PACKAGE_HASHES"])
    if request.get("package_hashes") != expected_hashes or set(expected_hashes) != set(layout["packages"]):
        raise SystemExit("bundle-package-hashes-invalid")

    def closure(name, visiting=None, result=None):
        if visiting is None:
            visiting = set()
        if result is None:
            result = set()
        if name in visiting:
            raise SystemExit("bundle-package-cycle")
        if name in result:
            return result
        visiting.add(name)
        for dependency in layout["packages"][name]["local_dependencies"]:
            closure(dependency, visiting, result)
        visiting.remove(name)
        result.add(name)
        return result

    if request["package"] != recipe["package"] or request["bins"] != recipe["bins"] or request["compile_commit"] != recipe["compile_commit"] or request["clean_packages"] != recipe["clean_packages"]:
        raise SystemExit("bundle-recipe-request-invalid")
    transitive = [request["package"]] + sorted(closure(request["package"]) - {request["package"]})
    if request["transitive_package_hashes"] != [{"package": name, "p_sha256": expected_hashes[name]} for name in transitive]:
        raise SystemExit("bundle-transitive-p-invalid")
    resolution_argv = ["cargo", "build", "--locked", "--release", "--package", request["package"]]
    if request["features"]:
        resolution_argv.extend(["--features", ",".join(request["features"])])
    resolution_argv.append("--bin")
    resolution = {"argv": resolution_argv, "default_features": True, "locked": True, "message_format": "json-render-diagnostics", "verbose": True}
    if request["resolution_inputs"] != resolution:
        raise SystemExit("bundle-resolution-input-invalid")
    expected_env = {"CARGO_BUILD_JOBS": "2", "CARGO_TARGET_DIR": "/cargo-target", "RUSTFLAGS": "<unset>", "LAGRANGE_CODE_COMMIT": request["source_commit"] if request["compile_commit"] == "present" else "<unset>"}
    if request["recipe"] == "D8":
        expected_env.update({
            "R4_SIMULATION_BUILD_GIT_COMMIT": request["source_commit"],
            "R4_SIMULATION_BUILD_TOOLCHAIN": "1.97.1",
            "R4_SIMULATION_BUILD_TARGET": "x86_64-unknown-linux-musl",
            "R4_SIMULATION_BUILD_PROFILE": "release",
            "R4_SIMULATION_BUILD_ORIGIN": "official-release-v1",
            "R4_SIMULATION_BUILD_SOURCE_INPUT_SHA256": request["input_sha256"],
            "R4_SIMULATION_BUILD_RECIPE_SHA256": request["recipe_sha256"],
        })
    if request["compile_env"] != expected_env:
        raise SystemExit("bundle-compile-env-invalid")
    h_material = {"format": "lagrange-build-layout-h-v1", "k_sha256": request["k_sha256"], "package": request["package"], "bins": request["bins"], "recipe": request["recipe"], "recipe_sha256": request["recipe_sha256"], "transitive_package_hashes": request["transitive_package_hashes"], "resolution_inputs": request["resolution_inputs"], "compile_env": request["compile_env"], "features": request["features"], "profile": request["profile"], "platform": request["platform"], "host_triple": request["host_triple"]}
    if not re.fullmatch(r"[0-9a-f]{64}", request["h_sha256"]) or request["h_sha256"] != hashlib.sha256(json.dumps(h_material, sort_keys=True, separators=(",", ":")).encode()).hexdigest():
        raise SystemExit("bundle-h-invalid")
    if set(os.listdir(os.path.join(bundle, "target"))) != {"release"} or set(os.listdir(os.path.join(bundle, "target", "release"))) != set(recipe["bins"]):
        raise SystemExit("bundle-target-entries-invalid")
    if not directory(os.path.join(release, "producer")) or set(os.listdir(os.path.join(release, "producer"))) != set(recipe["bins"]):
        raise SystemExit("bundle-producer-entries-invalid")
    verified_payloads = json.loads(os.environ["RBL_VERIFIED_PAYLOADS"])
    expected_payload_descriptors = [{"source": item["source"], "image": item["image"]}
                                    for item in layout["runtime_payloads"].get(recipe.get("runtime_payload", ""), [])]
    if ([{"source": item["source"], "image": item["image"]} for item in verified_payloads]
            != expected_payload_descriptors or record.get("payloads") != verified_payloads):
        raise SystemExit("bundle-payload-record-invalid")
    allowed_roots = {".release-build", "target"} | {item["source"].split("/", 1)[0] for item in verified_payloads}
    if set(os.listdir(bundle)) != allowed_roots:
        raise SystemExit("bundle-root-entries-invalid")
    for rel in ("release-build-layout.sh", "release-build-layout.json"):
        digest = hashlib.sha256(open(os.path.join(release, rel), "rb").read()).hexdigest()
        if digest != (record["helper_sha256"] if rel.endswith(".sh") else record["layout_sha256"]):
            raise SystemExit("bundle-tool-hash-invalid")
    complete = open(os.path.join(release, "complete"), "r", encoding="ascii").read().strip()
    if not re.fullmatch(r"[0-9a-f]{64}", complete):
        raise SystemExit("bundle-complete-invalid")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if len(args) != 1:
        raise SystemExit("bundle-command-invalid")
    cmd = args[0]
    if cmd == "make-context":
        make_context()
    elif cmd == "verify-producer":
        verify_producer()
    elif cmd == "entry-hash":
        entry_hash()
    elif cmd == "bundle-tree-hash":
        bundle_tree_hash()
    elif cmd == "copy-entry":
        copy_entry()
    elif cmd == "bundle-create":
        bundle_create()
    elif cmd == "bundle-verify":
        bundle_verify()
    else:
        raise SystemExit("bundle-command-invalid")


if __name__ == "__main__":
    main()

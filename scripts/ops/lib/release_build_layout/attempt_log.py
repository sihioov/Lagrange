#!/usr/bin/env python3
"""Host-only attempt log capture and completed-child failure classifier."""

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time

capture_phases = (
    "SHELL_VALIDATE", "PYTHON_SETUP", "HISTORY_VALIDATE", "PRIOR_ARCHIVE",
    "ACTIVE_LOG_OPEN", "CHILD_PENDING", "CHILD_RETURNED", "CHILD_SPAWN_ERROR",
    "LOG_SYNC", "COMPLETED_ARCHIVE", "COMPLETED_RECEIPT", "COMPLETE",
)
child_failure_codes = frozenset((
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
child_failure_aliases = {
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
child_failure_public_codes = (
    child_failure_codes
    | frozenset(child_failure_aliases.values())
    | frozenset(("builder-cargo-build-failed",))
)


def cargo_failure_wire(value, recipe, bin_name):
    if type(recipe) is not str or type(bin_name) is not str or type(value) is not str or len(value) > 512:
        return None
    parts = value.split("|")
    if len(parts) != 7 or parts[:2] != [recipe, bin_name]:
        return None
    if bin_name not in {"D1": ("api-server",),
                        "D7": ("paper-runner", "owner-beta-paper-ops-native"),
                        "D8": ("owner-beta-simulation-runner",)}.get(recipe, ()):
        return None
    status, code, path, line, column = parts[2:]
    if not re.fullmatch(r"[1-9][0-9]{0,2}", status) or int(status) > 255:
        return None
    if [code, path, line, column] == ["UNKNOWN", "UNKNOWN", "0", "0"]:
        return value
    if (not re.fullmatch(r"E[0-9]{4}", code) or
            not re.fullmatch(r"(?:crates/(?:api-server|auth|domain|factor-engine|job-queue|kis-client|market-data|market-stream|portfolio-model|r5-close-custody|result-model|risk-gateway|selector)|apps/api-server/auth|data-pipelines/collectors|tests/integration/migration-contract)/(?:[a-z0-9_/-]+/)?[a-z0-9_-]+\.rs", path) or
            "//" in path or len(path) > 240 or
            not re.fullmatch(r"[1-9][0-9]{0,6}", line) or
            not re.fullmatch(r"[1-9][0-9]{0,5}", column)):
        return None
    return value


def completed_child_failure_code(fd, active_path, active_identity, completed_info,
                                 expected_digest, expected_size, child_status, attempt_label, cargo_witness=None):
    try:
        if (type(child_status) is not int or child_status == 0 or
                not -255 <= child_status <= 255 or type(expected_size) is not int or
                expected_size < 1 or expected_size > 1048576 or
                type(expected_digest) is not str or
                not re.fullmatch(r"[0-9a-f]{64}", expected_digest)):
            return "UNKNOWN"
        if attempt_label == "producer-D8-owner-beta-simulation-runner":
            producer_bin = "owner-beta-simulation-runner"
        else:
            label_match = re.fullmatch(r"producer-D[1-7]-([a-z0-9][a-z0-9_-]*)", attempt_label)
            if label_match is None:
                return "UNKNOWN"
            producer_bin = label_match.group(1)

        def snapshot(info):
            return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_nlink,
                    info.st_size, info.st_mtime_ns, info.st_ctime_ns)

        def safe(info):
            return (stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and
                    stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1 and
                    (info.st_dev, info.st_ino) == active_identity and
                    info.st_size == expected_size)

        original = snapshot(completed_info)
        if (not safe(completed_info) or completed_info.st_size > 1048576 or
                active_identity != (completed_info.st_dev, completed_info.st_ino)):
            return "UNKNOWN"
        before = os.fstat(fd)
        named_before = os.stat(active_path, follow_symlinks=False)
        if (not safe(before) or not safe(named_before) or
                snapshot(before) != original or snapshot(named_before) != original):
            return "UNKNOWN"
        offset_before = os.lseek(fd, 0, os.SEEK_CUR)
        chunks = []
        offset = 0
        remaining = expected_size
        while remaining:
            chunk = os.pread(fd, min(65536, remaining), offset)
            if not chunk:
                return "UNKNOWN"
            chunks.append(chunk)
            offset += len(chunk)
            remaining -= len(chunk)
        data = b"".join(chunks)
        after = os.fstat(fd)
        named_after = os.stat(active_path, follow_symlinks=False)
        offset_after = os.lseek(fd, 0, os.SEEK_CUR)
        if (len(data) != expected_size or offset_after != offset_before or
                not safe(after) or not safe(named_after) or
                snapshot(after) != original or snapshot(named_after) != original or
                hashlib.sha256(data).hexdigest() != expected_digest):
            return "UNKNOWN"
        text = data.decode("utf-8", errors="strict")
        found = set()
        cargo_lines = []
        for line in text.split("\n"):
            prefix = re.match(r"^#[0-9]+ [0-9]+(?:\.[0-9]+)? ", line)
            if prefix is not None:
                line = line[prefix.end():]
            if line.startswith("RBL_CARGO_FAILURE"):
                cargo_lines.append(line)
            code = None
            if line in child_failure_codes:
                code = line
            elif line.startswith("ValueError: "):
                candidate = line[len("ValueError: "):]
                if candidate in child_failure_codes:
                    code = candidate
            elif line.startswith("release-build-layout: "):
                message = line[len("release-build-layout: "):]
                if message in child_failure_aliases:
                    code = child_failure_aliases[message]
                elif message == "Cargo build failed for " + producer_bin:
                    code = "builder-cargo-build-failed"
            if code is not None:
                found.add(code)
        result = next(iter(found)) if len(found) == 1 else "UNKNOWN"
        if (result == "builder-cargo-build-failed" and type(cargo_witness) is dict and
                len(cargo_lines) == 1 and cargo_lines[0].startswith("RBL_CARGO_FAILURE|")):
            recipe = attempt_label.split("-")[1]
            wire = cargo_failure_wire(cargo_lines[0][len("RBL_CARGO_FAILURE|"):], recipe, producer_bin)
            if wire is not None:
                cargo_witness["wire"] = wire
        return result
    except Exception:
        return "UNKNOWN"


def completed_guard_observation(fd, active_path, active_identity, completed_info,
                                expected_digest, expected_size, attempt_label, request_raw):
    """Optional projection from the captured original, never a build authority."""
    try:
        if not 0 < expected_size <= 1048576 or not isinstance(request_raw, bytes) or len(request_raw) > 65536:
            return None

        def snap(info):
            return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_nlink,
                    info.st_size, info.st_mtime_ns, info.st_ctime_ns)

        original = snap(completed_info)
        if (not stat.S_ISREG(completed_info.st_mode) or completed_info.st_uid != os.geteuid() or
                stat.S_IMODE(completed_info.st_mode) != 0o600 or completed_info.st_nlink != 1 or
                active_identity != (completed_info.st_dev, completed_info.st_ino) or
                expected_size != completed_info.st_size or snap(os.fstat(fd)) != original or
                snap(os.stat(active_path, follow_symlinks=False)) != original):
            return None
        data = os.pread(fd, expected_size, 0)
        if (len(data) != expected_size or hashlib.sha256(data).hexdigest() != expected_digest or
                snap(os.fstat(fd)) != original or snap(os.stat(active_path, follow_symlinks=False)) != original):
            return None

        def pairs(items):
            value = {}
            for key, item in items:
                if key in value:
                    raise ValueError("duplicate observation key")
                value[key] = item
            return value

        request = json.loads(request_raw, object_pairs_hook=pairs)
        matches = []
        lines = data.decode("utf-8").splitlines()
        cargo_records = []
        for line in lines:
            prefix = re.match(r"^#[0-9]+ [0-9]+(?:\.[0-9]+)? ", line)
            if prefix:
                line = line[prefix.end():]
            if line.startswith("RBL_CARGO_PROGRESS"):
                if not line.startswith("RBL_CARGO_PROGRESS|") or len(line) > 8192:
                    return None
                cargo = json.loads(line[len("RBL_CARGO_PROGRESS|"):], object_pairs_hook=pairs)
                if (json.dumps(cargo, sort_keys=True, separators=(",", ":")) != line[len("RBL_CARGO_PROGRESS|"):] or
                        set(cargo) != {"format", "request_sha256", "recipe", "bin", "marker", "status"} or
                        cargo.get("format") != "lagrange-cargo-call-observation-v1" or
                        cargo.get("request_sha256") != hashlib.sha256(request_raw).hexdigest() or
                        cargo.get("recipe") != request.get("recipe") or cargo.get("bin") not in request.get("bins", []) or
                        cargo.get("marker") not in ("CARGO_CALL_SITE", "CARGO_RETURNED")):
                    return None
                cargo_records.append(cargo)
            if line.startswith("RBL_TARGET_GUARD"):
                if not line.startswith("RBL_TARGET_GUARD|") or len(line) > 8192:
                    return None
                matches.append(line[len("RBL_TARGET_GUARD|"):])
        if cargo_records:
            phases = [item["marker"] for item in cargo_records]
            if phases not in (["CARGO_CALL_SITE"], ["CARGO_CALL_SITE", "CARGO_RETURNED"]):
                return None
            if cargo_records[0].get("status") != "UNKNOWN":
                return None
            if len(cargo_records) == 2:
                returned = cargo_records[1].get("status")
                if (not isinstance(returned, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,2})", returned)
                        or int(returned) > 255):
                    return None
        if len(matches) != 1:
            return None
        raw = matches[0]
        value = json.loads(raw, object_pairs_hook=pairs)
        if (raw != json.dumps(value, sort_keys=True, separators=(",", ":")) or
                set(value) != {"request_sha256", "binding_sha256", "recipe", "bin", "mode", "changed", "clean"} or
                value["request_sha256"] != hashlib.sha256(request_raw).hexdigest() or
                value["recipe"] != request["recipe"] or value["bin"] not in request["bins"] or
                attempt_label != "producer-" + value["recipe"] + "-" + value["bin"] or
                not re.fullmatch(r"D[1-8]", value["recipe"]) or
                not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value["bin"]) or
                not re.fullmatch(r"[0-9a-f]{64}", value["binding_sha256"]) or
                value["mode"] not in ("reset", "reuse", "clean")):
            return None
        for key in ("changed", "clean"):
            names = value[key]
            if (not isinstance(names, list) or len(names) > 32 or
                    any(not isinstance(n, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", n) or
                        n not in request["package_hashes"] for n in names) or names != sorted(set(names))):
                return None
        return raw
    except Exception:
        return None


label = ""


def capture_child_failure_marker(code, cargo_witness=None, attempt_label=None):
    target_label = label if attempt_label is None else attempt_label
    if (type(code) is not str or (code not in child_failure_public_codes and code != "UNKNOWN")):
        return
    if not (target_label.startswith("producer-D") and
            (len(target_label) > 10 and target_label[10] in "1234567" or
             target_label == "producer-D8-owner-beta-simulation-runner")):
        return
    try:
        root = os.environ.get("PAPER_STATE_ROOT", "")
        path = os.path.join(root, "logs", "helper-server.stderr.log")
        if not root or not os.path.isabs(root) or os.path.realpath(path) != path:
            return
        fd = sys.stderr.fileno()
        opened = os.fstat(fd)
        named = os.stat(path, follow_symlinks=False)
        if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1 or
                opened.st_uid != os.geteuid() or stat.S_IMODE(opened.st_mode) != 0o600 or
                (opened.st_dev, opened.st_ino) != (named.st_dev, named.st_ino) or
                not stat.S_ISREG(named.st_mode) or named.st_nlink != 1 or
                named.st_uid != os.geteuid() or stat.S_IMODE(named.st_mode) != 0o600):
            return
        suffix = ""
        if code == "builder-cargo-build-failed" and type(cargo_witness) is dict:
            wire = cargo_witness.get("wire")
            parts = target_label.split("-", 2)
            if len(parts) == 3 and cargo_failure_wire(wire, parts[1], parts[2]) is not None:
                suffix = "RBL_CAPTURE_CARGO_FAILURE|" + wire + "\n"
        line = ("RBL_CAPTURE_CHILD_FAILURE|%s\n%s" % (code, suffix)).encode("ascii")
        if os.write(fd, line) != len(line):
            return
    except Exception:
        return


def main(argv=None):
    active = os.environ["RBL_ATTEMPT_LOG"]
    history = os.environ["RBL_ATTEMPT_HISTORY"]
    attempt_label = os.environ["RBL_ATTEMPT_LABEL"]
    cmd_argv = sys.argv[1:] if argv is None else list(argv)
    objects = os.path.join(history, "objects")
    receipts = os.path.join(history, "receipts")

    def capture_marker(phase, child_status):
        if (phase not in capture_phases or
                not (attempt_label.startswith("producer-D") and
                     (len(attempt_label) > 10 and attempt_label[10] in "1234567" or
                      attempt_label == "producer-D8-owner-beta-simulation-runner"))):
            return
        if child_status not in ("UNKNOWN", "SPAWN_ERROR") and type(child_status) is not int:
            return
        if type(child_status) is int and not -255 <= child_status <= 255:
            return
        try:
            root = os.environ.get("PAPER_STATE_ROOT", "")
            path = os.path.join(root, "logs", "helper-server.stderr.log")
            if not root or not os.path.isabs(root) or os.path.realpath(path) != path:
                return
            fd = sys.stderr.fileno()
            opened = os.fstat(fd)
            named = os.stat(path, follow_symlinks=False)
            if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1 or
                    opened.st_uid != os.geteuid() or stat.S_IMODE(opened.st_mode) != 0o600 or
                    (opened.st_dev, opened.st_ino) != (named.st_dev, named.st_ino) or
                    not stat.S_ISREG(named.st_mode) or named.st_nlink != 1 or
                    named.st_uid != os.geteuid() or stat.S_IMODE(named.st_mode) != 0o600):
                return
            line = ("RBL_CAPTURE_ATTEMPT|%s|%s\n" % (phase, child_status)).encode("ascii")
            if os.write(fd, line) != len(line):
                return
        except (OSError, ValueError, UnicodeError, AttributeError, TypeError):
            return

    capture_marker("PYTHON_SETUP", "UNKNOWN")

    def private_directory(path):
        if (not path.startswith("/") or path.startswith("//") or os.path.normpath(path) != path or
                os.path.realpath(path) != path):
            raise ValueError("attempt-history-path-invalid")
        info = os.lstat(path)
        if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or
                info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700):
            raise ValueError("attempt-history-directory-unsafe")

    def checked_regular_fd(path, flags):
        before = os.lstat(path)
        if (stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode) or
                before.st_uid != os.geteuid() or stat.S_IMODE(before.st_mode) != 0o600):
            raise ValueError("attempt-log-file-unsafe")
        fd = os.open(path, flags | getattr(os, "O_NOFOLLOW", 0))
        opened = os.fstat(fd)
        if ((before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino) or
                not stat.S_ISREG(opened.st_mode) or opened.st_uid != os.geteuid() or
                stat.S_IMODE(opened.st_mode) != 0o600):
            os.close(fd)
            raise ValueError("attempt-log-file-raced")
        return fd, opened

    def stable_digest(fd, expected):
        os.lseek(fd, 0, os.SEEK_SET)
        digest = hashlib.sha256()
        size = 0
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
        after = os.fstat(fd)
        if ((expected.st_dev, expected.st_ino, expected.st_size, expected.st_mtime_ns, expected.st_ctime_ns) !=
                (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns) or
                size != expected.st_size):
            raise ValueError("attempt-log-file-changed")
        return digest.hexdigest(), size

    def copy_object(fd, source_info):
        digest, size = stable_digest(fd, source_info)
        object_path = os.path.join(objects, digest + ".bytes")
        created = False
        try:
            object_fd = os.open(object_path, os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        except FileExistsError:
            object_fd, object_info = checked_regular_fd(object_path, os.O_RDONLY)
            try:
                existing_digest, existing_size = stable_digest(object_fd, object_info)
            finally:
                os.close(object_fd)
            if existing_digest != digest or existing_size != size:
                raise ValueError("attempt-history-object-no-clobber")
        else:
            try:
                opened = os.fstat(object_fd)
                if (not stat.S_ISREG(opened.st_mode) or opened.st_uid != os.geteuid() or
                        stat.S_IMODE(opened.st_mode) != 0o600):
                    raise ValueError("attempt-history-object-unsafe")
                os.lseek(fd, 0, os.SEEK_SET)
                remaining = size
                while remaining:
                    chunk = os.read(fd, min(1024 * 1024, remaining))
                    if not chunk:
                        raise ValueError("attempt-log-short-read")
                    wrote = 0
                    while wrote < len(chunk):
                        count = os.write(object_fd, chunk[wrote:])
                        if count <= 0:
                            raise OSError("attempt-history-short-write")
                        wrote += count
                    remaining -= len(chunk)
                os.fsync(object_fd)
                final_digest, final_size = stable_digest(object_fd, os.fstat(object_fd))
                if final_digest != digest or final_size != size:
                    raise ValueError("attempt-history-object-mismatch")
                created = True
            except BaseException:
                try:
                    os.unlink(object_path)
                except OSError:
                    pass
                raise
            finally:
                os.close(object_fd)
        after = os.fstat(fd)
        if ((source_info.st_dev, source_info.st_ino, source_info.st_size, source_info.st_mtime_ns, source_info.st_ctime_ns) !=
                (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            raise ValueError("attempt-log-file-changed")
        return digest, size, created

    def pending_open_marker(active_info):
        """Best-effort identity handoff for one current producer log; never authority."""
        try:
            request_path = os.environ.get("RBL_OBSERVATION_REQUEST", "")
            state = os.environ.get("PAPER_STATE_ROOT", "")
            if (not state or not os.path.isabs(state) or os.path.realpath(state) != state or
                    not re.fullmatch(re.escape(state) + r"/contexts/context-[0-9a-f]{64}/\.release-build/request\.json", request_path)):
                return
            label_match = re.fullmatch(r"producer-(D[1-8])-([a-z0-9][a-z0-9_-]{0,63})", attempt_label)
            if label_match is None:
                return
            recipe, bin_name = label_match.groups()
            request_fd, request_info = checked_regular_fd(request_path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
            try:
                if request_info.st_size > 65536:
                    return
                request_raw = os.read(request_fd, 65537)
                after = os.fstat(request_fd)
                named = os.stat(request_path, follow_symlinks=False)
                snap = lambda info: (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_nlink,
                                     info.st_size, info.st_mtime_ns, info.st_ctime_ns)
                if (len(request_raw) != request_info.st_size or len(request_raw) > 65536 or
                        not request_raw.endswith(b"\n") or snap(after) != snap(request_info) or
                        snap(named) != snap(request_info)):
                    return
            finally:
                os.close(request_fd)

            def pairs(items):
                value = {}
                for key, item in items:
                    if key in value:
                        raise ValueError("duplicate request key")
                    value[key] = item
                return value

            request = json.loads(request_raw.decode("utf-8"), object_pairs_hook=pairs,
                                 parse_constant=lambda value: (_ for _ in ()).throw(ValueError("non-finite")))
            request_keys = {"bins", "cache_key", "cache_namespace", "clean_packages", "compile_commit", "compile_env",
                            "features", "format", "guard_version", "h_sha256", "helper_sha256", "host_triple",
                            "input_sha256", "k_sha256", "layout_sha256", "package", "package_hashes", "payloads",
                            "platform", "profile", "recipe", "recipe_sha256", "resolution_inputs", "source_commit",
                            "transitive_package_hashes"}
            if (request_raw != (json.dumps(request, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8") or
                    not isinstance(request, dict) or set(request) != request_keys or
                    request.get("format") != "lagrange-rust-artifact-request-v1" or
                    request.get("recipe") != recipe or bin_name not in request.get("bins", []) or
                    attempt_label != "producer-" + recipe + "-" + bin_name or
                    not isinstance(request.get("bins"), list) or
                    not stat.S_ISREG(active_info.st_mode) or active_info.st_uid != os.geteuid() or
                    stat.S_IMODE(active_info.st_mode) != 0o600 or active_info.st_nlink != 1):
                return
            marker = {"format": "lagrange-paper-fixture-pending-open-v1",
                      "request_sha256": hashlib.sha256(request_raw).hexdigest(),
                      "recipe": recipe, "bin": bin_name, "attempt_label": attempt_label,
                      "log_identity": {"dev": active_info.st_dev, "ino": active_info.st_ino,
                                       "uid": active_info.st_uid, "mode": stat.S_IMODE(active_info.st_mode),
                                       "nlink": active_info.st_nlink}}
            wire = ("RBL_CAPTURE_PENDING|" + json.dumps(marker, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
            if len(wire) > 8192:
                return
            helper_path = os.path.join(state, "logs", "helper-server.stderr.log")
            fd = sys.stderr.fileno()
            opened = os.fstat(fd)
            named = os.stat(helper_path, follow_symlinks=False)
            if (not stat.S_ISREG(opened.st_mode) or opened.st_uid != os.geteuid() or
                    stat.S_IMODE(opened.st_mode) != 0o600 or opened.st_nlink != 1 or
                    (opened.st_dev, opened.st_ino) != (named.st_dev, named.st_ino) or
                    not stat.S_ISREG(named.st_mode) or named.st_uid != os.geteuid() or
                    stat.S_IMODE(named.st_mode) != 0o600 or named.st_nlink != 1):
                return
            if os.write(fd, wire) != len(wire):
                return
        except Exception:
            return

    def receipt(phase, exit_code, digest, size):
        value = {
            "active_log": os.path.basename(active), "attempt_label": attempt_label,
            "exit_code": exit_code, "format": "lagrange-build-log-attempt-v1",
            "phase": phase, "raw_bytes": size, "raw_path": "objects/" + digest + ".bytes",
            "raw_sha256": digest, "time_unix_ns": time.time_ns(),
        }
        data = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        fd, path = tempfile.mkstemp(prefix="attempt-", suffix=".json", dir=receipts)
        try:
            os.fchmod(fd, 0o600)
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or
                    stat.S_IMODE(info.st_mode) != 0o600):
                raise ValueError("attempt-history-receipt-unsafe")
            offset = 0
            while offset < len(data):
                wrote = os.write(fd, data[offset:])
                if wrote <= 0:
                    raise OSError("attempt-history-receipt-short-write")
                offset += wrote
            os.fsync(fd)
        except BaseException:
            try:
                os.unlink(path)
            except OSError:
                pass
            raise
        finally:
            os.close(fd)

    for directory in (history, objects, receipts):
        if directory == history:
            capture_marker("HISTORY_VALIDATE", "UNKNOWN")
        private_directory(directory)

    capture_marker("PRIOR_ARCHIVE", "UNKNOWN")
    if os.path.lexists(active):
        prior_fd, prior_info = checked_regular_fd(active, os.O_RDONLY)
        try:
            prior_digest, prior_size, prior_created = copy_object(prior_fd, prior_info)
        finally:
            os.close(prior_fd)
        if prior_created:
            receipt("pre-replace-unlinked", None, prior_digest, prior_size)

    capture_marker("ACTIVE_LOG_OPEN", "UNKNOWN")
    if os.path.lexists(active):
        active_fd, active_info = checked_regular_fd(active, os.O_WRONLY)
        try:
            os.ftruncate(active_fd, 0)
            os.fsync(active_fd)
        except BaseException:
            os.close(active_fd)
            raise
    else:
        active_fd = os.open(active, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        active_info = os.fstat(active_fd)
        if (not stat.S_ISREG(active_info.st_mode) or active_info.st_uid != os.geteuid() or
                stat.S_IMODE(active_info.st_mode) != 0o600):
            os.close(active_fd)
            raise ValueError("attempt-log-new-file-unsafe")

    try:
        child_status = "UNKNOWN"
        pending_open_marker(active_info)
        capture_marker("CHILD_PENDING", child_status)
        try:
            result = subprocess.run(cmd_argv, stdin=subprocess.DEVNULL, stdout=active_fd,
                                    stderr=subprocess.STDOUT, check=False)
            child_status = result.returncode if type(result.returncode) is int and -255 <= result.returncode <= 255 else "UNKNOWN"
            exit_code = result.returncode
            capture_marker("CHILD_RETURNED", child_status)
        except OSError:
            child_status = "SPAWN_ERROR"
            capture_marker("CHILD_SPAWN_ERROR", child_status)
            exit_code = 127
        capture_marker("LOG_SYNC", child_status)
        os.fsync(active_fd)
    finally:
        os.close(active_fd)

    capture_marker("COMPLETED_ARCHIVE", child_status)
    completed_fd, completed_info = checked_regular_fd(active, os.O_RDONLY)
    try:
        completed_digest, completed_size, _ = copy_object(completed_fd, completed_info)
        child_failure_code = "UNKNOWN"
        cargo_witness = {}
        guard_observation = None
        try:
            request_path = os.environ.get("RBL_OBSERVATION_REQUEST", "")
            context_parent = os.path.join(os.path.dirname(os.path.dirname(active)), "contexts")
            if (request_path and re.fullmatch(re.escape(context_parent) + r"/context-[0-9a-f]{64}/\.release-build/request\.json", request_path)):
                request_fd, request_info = checked_regular_fd(request_path, os.O_RDONLY)
                try:
                    request_raw = os.pread(request_fd, 65537, 0)
                    if len(request_raw) <= 65536:
                        guard_observation = completed_guard_observation(
                            completed_fd, active, (active_info.st_dev, active_info.st_ino), completed_info,
                            completed_digest, completed_size, attempt_label, request_raw)
                finally:
                    os.close(request_fd)
        except Exception:
            pass
        if type(child_status) is int and child_status != 0:
            child_failure_code = completed_child_failure_code(
                completed_fd, active, (active_info.st_dev, active_info.st_ino), completed_info,
                completed_digest, completed_size, child_status, attempt_label, cargo_witness)
    finally:
        os.close(completed_fd)
    capture_marker("COMPLETED_RECEIPT", child_status)
    receipt("completed", exit_code, completed_digest, completed_size)
    capture_marker("COMPLETE", child_status)
    if guard_observation is not None:
        try:
            print("RBL_CAPTURE_GUARD|" + guard_observation, file=sys.stderr, flush=True)
        except Exception:
            pass
    if type(child_status) is int and child_status != 0:
        capture_child_failure_marker(child_failure_code, cargo_witness, attempt_label)
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Host-only runtime payload inventory, copy, and verify helpers."""

import hashlib
import json
import os
import posixpath
import re
import shutil
import stat
import subprocess
import sys


def inventory():
    root = os.path.abspath(os.environ["RBL_RUNTIME_SOURCE"])
    layout_path = os.path.abspath(os.environ["RBL_RUNTIME_LAYOUT"])
    expected_ignore = os.environ["RBL_DOCKERIGNORE_HASH"]

    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError("duplicate-json-key")
            value[key] = item
        return value

    def reject(value):
        raise ValueError("non-finite-json-number")

    def sha(path):
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def relative(value):
        if (not isinstance(value, str) or not value or value.startswith("/") or "\\" in value or
                any(ord(char) < 32 or ord(char) == 127 for char in value) or
                posixpath.normpath(value) != value or value == "." or value.startswith("../") or
                "/../" in value or value.endswith("/..") or "//" in value):
            raise SystemExit("runtime-payload-path-invalid")
        return value

    def image_path(value):
        if not isinstance(value, str) or not value.startswith("/") or value.endswith("/") or "\\" in value:
            raise SystemExit("runtime-payload-image-path-invalid")
        relative(value[1:])
        return value

    def docker_excluded(value):
        parts = value.split("/")
        exact = {".git", ".worktrees", "target", ".venv", "node_modules", ".next",
                 "__pycache__", ".pytest_cache", "credentials", "secrets", "raw"}
        for name in parts:
            if name in exact or name == ".env" or name.startswith(".env.") or name.endswith(".env"):
                return True
            if re.search(r"\.py[cod]$", name) or name.endswith((".pem", ".key", ".p12", ".pfx")):
                return True
        return False

    def lstat(path, reason):
        try:
            return os.lstat(path)
        except FileNotFoundError:
            raise SystemExit(reason)

    def require_ancestors(rel, terminal):
        parts = rel.split("/")
        for index in range(1, len(parts) + 1):
            current = "/".join(parts[:index])
            info = lstat(os.path.join(root, current), "runtime-payload-entry-missing")
            if index < len(parts):
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                    raise SystemExit("runtime-payload-ancestor-invalid")
            elif terminal == "file":
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                    raise SystemExit("runtime-payload-entry-invalid")
            elif stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                raise SystemExit("runtime-payload-directory-invalid")

    root_info = lstat(root, "runtime-payload-root-missing")
    if (stat.S_ISLNK(root_info.st_mode) or not stat.S_ISDIR(root_info.st_mode) or
            os.path.realpath(root) != root):
        raise SystemExit("runtime-payload-root-invalid")
    layout_info = lstat(layout_path, "runtime-payload-layout-missing")
    if stat.S_ISLNK(layout_info.st_mode) or not stat.S_ISREG(layout_info.st_mode):
        raise SystemExit("runtime-payload-layout-invalid")
    ignore_path = os.path.join(root, ".dockerignore")
    ignore_info = lstat(ignore_path, "runtime-payload-dockerignore-missing")
    if stat.S_ISLNK(ignore_info.st_mode) or not stat.S_ISREG(ignore_info.st_mode):
        raise SystemExit("runtime-payload-dockerignore-invalid")
    ignore_hash = sha(ignore_path)
    if ignore_hash != expected_ignore:
        raise SystemExit("runtime-payload-dockerignore-policy-drift")

    layout = json.load(open(layout_path, encoding="utf-8", newline=""),
                       object_pairs_hook=pairs, parse_constant=reject)
    groups = layout.get("runtime_payloads")
    if not isinstance(groups, dict) or set(groups) != {"backtest", "collectors", "database", "paper", "simulation"}:
        raise SystemExit("runtime-payload-groups-invalid")
    if groups["simulation"] != [{"source": "deploy/runtime/owner-beta-simulation-entrypoint",
                                 "image": "/usr/local/bin/owner-beta-simulation-entrypoint"}]:
        raise SystemExit("runtime-payload-simulation-contract-invalid")

    result = {}
    for group in sorted(groups):
        values = groups[group]
        if not isinstance(values, list) or not values:
            raise SystemExit("runtime-payload-group-invalid")
        observed = []
        seen_sources = set()
        for item in values:
            if not isinstance(item, dict) or set(item) != {"source", "image"}:
                raise SystemExit("runtime-payload-record-invalid")
            source = relative(item["source"])
            image = image_path(item["image"])
            if source in seen_sources:
                raise SystemExit("runtime-payload-source-duplicate")
            seen_sources.add(source)
            if docker_excluded(source):
                raise SystemExit("runtime-payload-docker-excluded")
            source_path = os.path.join(root, source)
            source_info = lstat(source_path, "runtime-payload-source-missing")
            if stat.S_ISLNK(source_info.st_mode) or not (stat.S_ISREG(source_info.st_mode) or stat.S_ISDIR(source_info.st_mode)):
                raise SystemExit("runtime-payload-source-invalid")
            if group == "simulation" and (not stat.S_ISREG(source_info.st_mode) or
                                          stat.S_IMODE(source_info.st_mode) != 0o755):
                raise SystemExit("runtime-payload-simulation-mode-invalid")
            raw = subprocess.run(
                ["git", "-c", "safe.directory=" + root, "-C", root, "ls-files", "--stage", "-z", "--", source],
                check=True, stdout=subprocess.PIPE).stdout
            tracked = {}
            for row in raw.split(b"\0"):
                if not row:
                    continue
                try:
                    metadata, path_bytes = row.split(b"\t", 1)
                    mode, _object_id, stage = metadata.decode("ascii").split()
                    path = path_bytes.decode("utf-8")
                except (ValueError, UnicodeDecodeError):
                    raise SystemExit("runtime-payload-git-record-invalid")
                path = relative(path)
                if path in tracked or stage != "0" or mode not in ("100644", "100755"):
                    raise SystemExit("runtime-payload-tracked-type-invalid")
                if docker_excluded(path):
                    raise SystemExit("runtime-payload-docker-excluded")
                tracked[path] = mode
            if not tracked:
                raise SystemExit("runtime-payload-untracked-or-empty")
            if group == "simulation" and tracked != {source: "100755"}:
                raise SystemExit("runtime-payload-simulation-git-mode-invalid")
            if stat.S_ISREG(source_info.st_mode):
                if set(tracked) != {source}:
                    raise SystemExit("runtime-payload-file-selection-invalid")
            elif any(not path.startswith(source + "/") for path in tracked):
                raise SystemExit("runtime-payload-directory-selection-invalid")

            directories = set()
            if stat.S_ISDIR(source_info.st_mode):
                directories.add(source)
            for path in tracked:
                require_ancestors(path, "file")
                parent = posixpath.dirname(path)
                while parent and (parent == source or parent.startswith(source + "/")):
                    directories.add(parent)
                    parent = posixpath.dirname(parent)
            entries = []
            for path in sorted(directories):
                require_ancestors(path, "directory")
                info = os.lstat(os.path.join(root, path))
                entries.append({"kind": "directory", "mode": format(stat.S_IMODE(info.st_mode), "04o"),
                                "path": path, "sha256": None})
            for path in sorted(tracked):
                info = os.lstat(os.path.join(root, path))
                entries.append({"kind": "file", "mode": format(stat.S_IMODE(info.st_mode), "04o"),
                                "path": path, "sha256": sha(os.path.join(root, path))})
            # Match the strict in-image walk: a directory and its descendants
            # precede the next sibling, including names such as config-old.
            entries.sort(key=lambda entry: entry["path"].split("/"))
            rows = []
            for entry in entries:
                marker = "d" if entry["kind"] == "directory" else "f"
                digest = "-" if entry["sha256"] is None else entry["sha256"]
                rows.append(f'{marker}\t{entry["mode"]}\t{entry["path"]}\t{digest}\n'.encode())
            observed.append({"entries": entries, "image": image, "source": source,
                             "tree_sha256": hashlib.sha256(b"".join(rows)).hexdigest()})
        result[group] = observed
    value = {"dockerignore_sha256": ignore_hash, "format": os.environ["RBL_RUNTIME_FORMAT"],
             "payload_groups": result}
    print(json.dumps(value, sort_keys=True, separators=(",", ":")))


def copy():
    source = os.path.abspath(os.environ["RBL_RUNTIME_COPY_SOURCE"])
    destination = os.path.abspath(os.environ["RBL_RUNTIME_COPY_DESTINATION"])
    group = os.environ["RBL_RUNTIME_COPY_GROUP"]
    inventory_doc = json.loads(os.environ["RBL_RUNTIME_COPY_INVENTORY"])
    if (inventory_doc.get("format") != os.environ["RBL_RUNTIME_FORMAT"] or
            inventory_doc.get("dockerignore_sha256") != os.environ["RBL_DOCKERIGNORE_HASH"]):
        raise SystemExit("runtime-copy-inventory-invalid")
    groups = inventory_doc.get("payload_groups")
    if not isinstance(groups, dict):
        raise SystemExit("runtime-copy-groups-invalid")
    selected_payloads = [] if not group else groups.get(group)
    if not isinstance(selected_payloads, list):
        raise SystemExit("runtime-copy-group-invalid")
    if not os.path.isdir(source) or os.path.islink(source) or not os.path.isdir(destination) or os.path.islink(destination):
        raise SystemExit("runtime-copy-root-invalid")

    def sha(path):
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def under(root, path):
        return os.path.commonpath((root, os.path.abspath(path))) == root

    def selected_path(root, rel):
        path = os.path.join(root, rel)
        if not under(root, path):
            raise SystemExit("runtime-copy-path-escape")
        return path

    def verify(entry):
        path = selected_path(source, entry["path"])
        try:
            info = os.lstat(path)
        except FileNotFoundError:
            raise SystemExit("runtime-copy-source-missing")
        mode = format(stat.S_IMODE(info.st_mode), "04o")
        if mode != entry["mode"]:
            raise SystemExit("runtime-copy-source-mode-changed")
        if entry["kind"] == "directory":
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or entry["sha256"] is not None:
                raise SystemExit("runtime-copy-source-directory-invalid")
        elif entry["kind"] == "file":
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or sha(path) != entry["sha256"]:
                raise SystemExit("runtime-copy-source-file-invalid")
        else:
            raise SystemExit("runtime-copy-entry-kind-invalid")
        return path, info

    payloads = []
    for payload in selected_payloads:
        if not isinstance(payload, dict) or set(payload) != {"entries", "image", "source", "tree_sha256"}:
            raise SystemExit("runtime-copy-payload-invalid")
        entries = payload["entries"]
        if not isinstance(entries, list) or not entries:
            raise SystemExit("runtime-copy-entries-invalid")
        directories = [entry for entry in entries if entry.get("kind") == "directory"]
        files = [entry for entry in entries if entry.get("kind") == "file"]
        for entry in sorted(directories, key=lambda value: (value["path"].count("/"), value["path"])):
            src, info = verify(entry)
            dst = selected_path(destination, entry["path"])
            if os.path.lexists(dst):
                current = os.lstat(dst)
                if stat.S_ISLNK(current.st_mode) or not stat.S_ISDIR(current.st_mode):
                    raise SystemExit("runtime-copy-destination-conflict")
            else:
                os.makedirs(dst, exist_ok=False)
            os.chmod(dst, stat.S_IMODE(info.st_mode))
        for entry in sorted(files, key=lambda value: value["path"]):
            src, before = verify(entry)
            dst = selected_path(destination, entry["path"])
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.lexists(dst):
                raise SystemExit("runtime-copy-destination-conflict")
            shutil.copyfile(src, dst)
            os.chmod(dst, stat.S_IMODE(before.st_mode))
            os.utime(dst, ns=(before.st_atime_ns, before.st_mtime_ns))
            _src, after = verify(entry)
            if ((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) !=
                    (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns) or
                    sha(dst) != entry["sha256"] or
                    format(stat.S_IMODE(os.lstat(dst).st_mode), "04o") != entry["mode"]):
                raise SystemExit("runtime-copy-source-changed")
        for entry in sorted(directories, key=lambda value: (-value["path"].count("/"), value["path"])):
            src, info = verify(entry)
            dst = selected_path(destination, entry["path"])
            os.chmod(dst, stat.S_IMODE(info.st_mode))
            os.utime(dst, ns=(info.st_atime_ns, info.st_mtime_ns))
        payloads.append({"source": payload["source"], "image": payload["image"],
                         "tree_sha256": payload["tree_sha256"]})
    print(json.dumps(payloads, sort_keys=True, separators=(",", ":")))


def verify_copy():
    bundle = os.path.abspath(os.environ["RBL_RUNTIME_VERIFY_BUNDLE"])
    group = os.environ["RBL_RUNTIME_VERIFY_GROUP"]
    inventory_doc = json.loads(os.environ["RBL_RUNTIME_VERIFY_INVENTORY"])
    if (inventory_doc.get("format") != os.environ["RBL_RUNTIME_FORMAT"] or
            inventory_doc.get("dockerignore_sha256") != os.environ["RBL_DOCKERIGNORE_HASH"]):
        raise SystemExit("runtime-verify-inventory-invalid")
    groups = inventory_doc.get("payload_groups")
    if not isinstance(groups, dict):
        raise SystemExit("runtime-verify-groups-invalid")
    payloads = [] if not group else groups.get(group)
    if not isinstance(payloads, list):
        raise SystemExit("runtime-verify-group-invalid")
    if not os.path.isdir(bundle) or os.path.islink(bundle):
        raise SystemExit("runtime-verify-bundle-invalid")

    def sha(path):
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def path(rel):
        candidate = os.path.abspath(os.path.join(bundle, rel))
        if os.path.commonpath((bundle, candidate)) != bundle:
            raise SystemExit("runtime-verify-path-escape")
        return candidate

    expected = {}
    payload_roots = set()
    for payload in payloads:
        if not isinstance(payload, dict) or set(payload) != {"entries", "image", "source", "tree_sha256"}:
            raise SystemExit("runtime-verify-payload-invalid")
        payload_roots.add(payload["source"].split("/", 1)[0])
        for entry in payload["entries"]:
            old = expected.get(entry["path"])
            if old is not None and old != entry:
                raise SystemExit("runtime-verify-entry-conflict")
            expected[entry["path"]] = entry
            parent = os.path.dirname(entry["path"])
            while parent and parent != ".":
                expected.setdefault(parent, {"kind": "ancestor", "mode": None, "path": parent, "sha256": None})
                parent = os.path.dirname(parent)
    for root in sorted(payload_roots):
        root_path = path(root)
        try:
            root_info = os.lstat(root_path)
        except FileNotFoundError:
            raise SystemExit("runtime-verify-payload-missing")
        if stat.S_ISLNK(root_info.st_mode) or not stat.S_ISDIR(root_info.st_mode):
            raise SystemExit("runtime-verify-root-invalid")
        for current, dirs, files in os.walk(root_path, topdown=True, followlinks=False):
            dirs.sort()
            files.sort()
            current_rel = os.path.relpath(current, bundle).replace(os.sep, "/")
            if current_rel not in expected:
                raise SystemExit("runtime-verify-extra-entry")
            for name in dirs:
                candidate = os.path.join(current, name)
                rel = os.path.relpath(candidate, bundle).replace(os.sep, "/")
                info = os.lstat(candidate)
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                    raise SystemExit("runtime-verify-directory-invalid")
                if rel not in expected:
                    raise SystemExit("runtime-verify-extra-entry")
            for name in files:
                candidate = os.path.join(current, name)
                rel = os.path.relpath(candidate, bundle).replace(os.sep, "/")
                info = os.lstat(candidate)
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                    raise SystemExit("runtime-verify-file-invalid")
                if rel not in expected:
                    raise SystemExit("runtime-verify-extra-entry")
    for rel, entry in sorted(expected.items()):
        candidate = path(rel)
        try:
            info = os.lstat(candidate)
        except FileNotFoundError:
            raise SystemExit("runtime-verify-entry-missing")
        if entry["kind"] in ("directory", "ancestor"):
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                raise SystemExit("runtime-verify-directory-invalid")
            if entry["kind"] == "directory" and format(stat.S_IMODE(info.st_mode), "04o") != entry["mode"]:
                raise SystemExit("runtime-verify-mode-mismatch")
        elif entry["kind"] == "file":
            if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or
                    format(stat.S_IMODE(info.st_mode), "04o") != entry["mode"] or sha(candidate) != entry["sha256"]):
                raise SystemExit("runtime-verify-file-mismatch")
        else:
            raise SystemExit("runtime-verify-kind-invalid")

    def digest(candidate, rel):
        info = os.lstat(candidate)
        if stat.S_ISLNK(info.st_mode):
            raise SystemExit("runtime-verify-symlink")
        if stat.S_ISDIR(info.st_mode):
            rows = [f"d\t{stat.S_IMODE(info.st_mode):04o}\t{rel}\t-\n".encode()]
            for child in sorted(os.listdir(candidate)):
                rows += digest(os.path.join(candidate, child), rel + "/" + child)
            return rows
        if not stat.S_ISREG(info.st_mode):
            raise SystemExit("runtime-verify-special")
        return [f"f\t{stat.S_IMODE(info.st_mode):04o}\t{rel}\t{sha(candidate)}\n".encode()]

    result = []
    for payload in payloads:
        actual = hashlib.sha256(b"".join(digest(path(payload["source"]), payload["source"]))).hexdigest()
        if actual != payload["tree_sha256"]:
            raise SystemExit("runtime-verify-tree-mismatch")
        result.append({"source": payload["source"], "image": payload["image"], "tree_sha256": actual})
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if len(args) != 1:
        raise SystemExit("runtime-payload-command-invalid")
    cmd = args[0]
    if cmd == "inventory":
        inventory()
    elif cmd == "copy":
        copy()
    elif cmd == "verify-copy":
        verify_copy()
    else:
        raise SystemExit("runtime-payload-command-invalid")


if __name__ == "__main__":
    main()

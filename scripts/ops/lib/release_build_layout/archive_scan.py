#!/usr/bin/env python3
"""Host-only OCI image archive scanner and product expectation request builder."""

import gzip
import hashlib
import io
import json
import os
import posixpath
import re
import stat
import struct
import sys
import tarfile
import tempfile


def archive_scan():
    def canonical_host_path(value):
        # Reject aliases before reading any input or creating a verification result.
        # Normalizing here would hide a violation of the public path contract.
        if (not os.path.isabs(value) or
                any(ord(ch) < 32 or ord(ch) == 127 for ch in value) or
                os.path.normpath(value)!=value or os.path.realpath(value)!=value):
            raise SystemExit("host-path-not-canonical")
        return value

    archive = canonical_host_path(os.environ["RBL_ARCHIVE"])
    request_path = canonical_host_path(os.environ["RBL_REQUEST"])
    result_path = canonical_host_path(os.environ["RBL_RESULT"])
    image_id = os.environ["RBL_IMAGE_ID"]
    platform = os.environ["RBL_PLATFORM"]
    commit = os.environ["RBL_COMMIT"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id):
        raise SystemExit("image-id-invalid")
    if platform != "linux/amd64" or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise SystemExit("binding-invalid")
    for path in (archive, request_path):
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise SystemExit("input-not-regular")
    if os.path.lexists(result_path):
        raise SystemExit("result-already-exists")
    parent = os.path.dirname(result_path)
    if not os.path.isdir(parent) or os.path.islink(parent):
        raise SystemExit("result-parent-invalid")

    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate-json-key")
            result[key] = value
        return result

    def reject_constant(value):
        raise ValueError("non-finite-json-number")

    request_raw = open(request_path, "rb").read()
    request = json.loads(request_raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject_constant)
    if not isinstance(request, dict) or set(request) != {"format", "files", "nonempty_directories"} or request["format"] != "lagrange-image-files-v1" or not isinstance(request["files"], list) or not request["files"] or not isinstance(request["nonempty_directories"], list):
        raise SystemExit("request-schema-invalid")

    def canonical_path(value):
        if not isinstance(value, str) or not value or value.startswith("/") or "\\" in value or value.endswith("/") or "\x00" in value or posixpath.normpath(value) != value or value == "." or value.startswith("../") or "/../" in value or value.endswith("/..") or "/./" in value or value.endswith("/."):
            raise ValueError("image-path-invalid")
        parts = value.split("/")
        if any(not part or part in (".", "..") for part in parts):
            raise ValueError("image-path-invalid")
        return value

    files = {}
    for item in request["files"]:
        if not isinstance(item, dict) or set(item) != {"path", "sha256", "executable", "elf", "contains_hex"}:
            raise SystemExit("file-requirement-schema-invalid")
        path = canonical_path(item["path"])
        if path in files:
            raise SystemExit("duplicate-file-path")
        digest = item["sha256"]
        if digest is not None and (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise SystemExit("file-sha256-invalid")
        if type(item["executable"]) is not bool or type(item["elf"]) is not bool or not isinstance(item["contains_hex"], list):
            raise SystemExit("file-requirement-type-invalid")
        patterns = []
        for literal in item["contains_hex"]:
            if not isinstance(literal, str) or not literal or len(literal) % 2 or not re.fullmatch(r"[0-9a-f]+", literal):
                raise SystemExit("file-literal-invalid")
            patterns.append(bytes.fromhex(literal))
        files[path] = {"sha256": digest, "executable": item["executable"], "elf": item["elf"], "patterns": patterns}
    directories = []
    for item in request["nonempty_directories"]:
        path = canonical_path(item)
        if path in directories:
            raise SystemExit("duplicate-directory-path")
        directories.append(path)
    requested = list(files) + directories
    for file_path in files:
        if file_path in directories:
            raise SystemExit("file-directory-path-conflict")
        for other_file in files:
            if other_file != file_path and other_file.startswith(file_path + "/"):
                raise SystemExit("regular-file-parent-path-conflict")
        for directory_path in directories:
            if directory_path.startswith(file_path + "/"):
                raise SystemExit("regular-file-parent-path-conflict")

    def file_hash(path):
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    archive_info = os.stat(archive)
    archive_sha = file_hash(archive)

    def tar_name(raw, is_dir=False):
        if not isinstance(raw, str) or not raw or "\x00" in raw or "\\" in raw or raw.startswith("/") or raw.startswith("./") or "//" in raw:
            raise ValueError("tar-path-invalid")
        if is_dir:
            raw = raw.rstrip("/")
        if not raw or posixpath.normpath(raw) != raw or raw == "." or raw.startswith("../") or "/../" in raw or raw.endswith("/..") or "/./" in raw or raw.endswith("/."):
            raise ValueError("tar-path-invalid")
        return raw

    tmp = tempfile.TemporaryDirectory(prefix=".release-image-scan-", dir=parent)
    blobs = {}
    try:
        with tarfile.open(archive, mode="r|*") as outer:
            seen = set()
            for member in outer:
                name = tar_name(member.name, member.isdir())
                if name in seen:
                    raise SystemExit("archive-duplicate-entry")
                seen.add(name)
                if member.isdir():
                    continue
                if not member.isfile():
                    raise SystemExit("archive-special-entry")
                stream = outer.extractfile(member)
                if stream is None:
                    raise SystemExit("archive-member-unreadable")
                fd, path = tempfile.mkstemp(prefix="blob-", dir=tmp.name)
                size = 0
                with os.fdopen(fd, "wb") as handle:
                    while True:
                        chunk = stream.read(1024 * 1024)
                        if not chunk:
                            break
                        size += len(chunk)
                        handle.write(chunk)
                if size != member.size:
                    raise SystemExit("archive-member-size-mismatch")
                blobs[name] = {"path": path, "size": size, "sha256": file_hash(path)}

        def blob_path(digest):
            if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
                raise ValueError("descriptor-digest-invalid")
            name = "blobs/sha256/" + digest[7:]
            if name not in blobs:
                raise ValueError("descriptor-blob-missing")
            return blobs[name]

        def digest_blob(digest):
            item = blob_path(digest)
            # A digest-named member is not bound merely by its pathname.  This is
            # also the root binding for direct manifest/index archives, which have
            # no parent descriptor to perform this check.
            if item["sha256"] != digest[7:]:
                raise ValueError("digest-blob-binding-invalid")
            return item

        def descriptor(value):
            if not isinstance(value, dict) or not isinstance(value.get("digest"), str) or type(value.get("size")) is not int or value["size"] < 0:
                raise ValueError("descriptor-invalid")
            item = digest_blob(value["digest"])
            if item["size"] != value["size"]:
                raise ValueError("descriptor-binding-invalid")
            return item

        def read_item(item):
            with open(item["path"], "rb") as handle:
                return handle.read()

        def read_blob(digest):
            return read_item(digest_blob(digest))

        def load_json_blob(digest):
            return json.loads(read_blob(digest).decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject_constant)

        index_bytes = None
        index_object = None
        index_item = blobs.get("index.json")
        # Docker save's top-level index has no descriptor.  Treat it as a root
        # only after its actual bytes match the supplied image ID; otherwise it is
        # not an authority for the selected image.
        if index_item is not None and index_item["sha256"] == image_id[7:]:
            index_bytes = read_item(index_item)
            index_object = json.loads(index_bytes.decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject_constant)
        selected = []
        visited = set()

        def is_attestation(desc):
            annotations = desc.get("annotations") or {}
            return annotations.get("vnd.docker.reference.type") == "attestation-manifest"

        def walk_index(digest, obj, depth=0):
            if depth > 8 or digest in visited:
                raise ValueError("index-cycle-or-depth")
            visited.add(digest)
            if not isinstance(obj, dict) or obj.get("schemaVersion") != 2 or not isinstance(obj.get("manifests"), list) or not obj["manifests"]:
                raise ValueError("index-schema-invalid")
            candidates = []
            for desc in obj["manifests"]:
                item = descriptor(desc)
                if is_attestation(desc):
                    continue
                media = str(desc.get("mediaType", ""))
                if "image.index" in media:
                    child = load_json_blob(desc["digest"])
                    child_candidates = walk_index(desc["digest"], child, depth + 1)
                    candidates.extend(child_candidates)
                    continue
                if "image.manifest" not in media and "manifest" not in media:
                    continue
                p = desc.get("platform")
                if p is not None and (not isinstance(p, dict) or p.get("os") != "linux" or p.get("architecture") != "amd64"):
                    continue
                candidates.append(desc["digest"])
            if not candidates:
                raise ValueError("runnable-manifest-missing")
            return candidates

        def resolve_manifest(digest):
            value = load_json_blob(digest)
            if not isinstance(value, dict) or value.get("schemaVersion") != 2 or not isinstance(value.get("config"), dict) or not isinstance(value.get("layers"), list):
                raise ValueError("manifest-schema-invalid")
            config_desc = value["config"]
            descriptor(config_desc)
            layers = []
            for item in value["layers"]:
                if not isinstance(item, dict):
                    raise ValueError("layer-descriptor-invalid")
                layers.append(descriptor(item))
            config = load_json_blob(config_desc["digest"])
            if not isinstance(config, dict) or config.get("os") != "linux" or config.get("architecture") != "amd64":
                raise ValueError("config-platform-invalid")
            labels = ((config.get("config") or {}).get("Labels") or {})
            if not isinstance(labels, dict) or labels.get("org.opencontainers.image.revision") != commit:
                raise ValueError("config-revision-invalid")
            return digest, config_desc["digest"], layers

        config_root = False
        if index_object is not None and hashlib.sha256(index_bytes).hexdigest() == image_id[7:]:
            candidates = walk_index(image_id, index_object)
        elif "blobs/sha256/" + image_id[7:] in blobs:
            direct = load_json_blob(image_id)
            if isinstance(direct, dict) and "manifests" in direct:
                candidates = walk_index(image_id, direct)
            elif isinstance(direct, dict) and "config" in direct and "layers" in direct:
                candidates = [image_id]
            elif isinstance(direct, dict) and "rootfs" in direct and index_item is not None:
                # Docker's ImageID is the config hash, not the manifest hash.
                # Follow only index descriptors whose verified manifest names
                # that exact config; bind its ordered uncompressed layers below.
                config_root = True
                saved_index = json.loads(read_item(index_item).decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject_constant)
                candidates = []
                for digest in walk_index("sha256:" + index_item["sha256"], saved_index):
                    value = load_json_blob(digest)
                    if isinstance(value, dict) and isinstance(value.get("config"), dict) and value["config"].get("digest") == image_id:
                        candidates.append(digest)
            else:
                candidates = []
        else:
            candidates = []
        if len(set(candidates)) != 1:
            if candidates:
                raise SystemExit("multiple-runnable-manifests")
            raise SystemExit("image-root-not-bound")
        manifest_digest, config_digest, layer_blobs = resolve_manifest(candidates[0])
        if config_root:
            config = load_json_blob(config_digest)
            rootfs = config.get("rootfs")
            if (config_digest != image_id or not isinstance(rootfs, dict) or rootfs.get("type") != "layers" or
                    not isinstance(rootfs.get("diff_ids"), list) or len(rootfs["diff_ids"]) != len(layer_blobs) or
                    any(not isinstance(value, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", value) for value in rootfs["diff_ids"])):
                raise ValueError("descriptor-binding-invalid")
            for item, expected in zip(layer_blobs, rootfs["diff_ids"]):
                actual = hashlib.sha256()
                with open(item["path"], "rb") as handle:
                    compressed = handle.read(2) == b"\x1f\x8b"
                    handle.seek(0)
                    stream = gzip.GzipFile(fileobj=handle) if compressed else handle
                    try:
                        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                            actual.update(chunk)
                    finally:
                        if stream is not handle:
                            stream.close()
                if "sha256:" + actual.hexdigest() != expected:
                    raise ValueError("descriptor-binding-invalid")

        patterns = {literal for item in files.values() for literal in item["patterns"]}
        entries = {"": {"kind": "dir", "mode": 0o755}}

        def remove_tree(path, layer_entries):
            for key in list(entries):
                if key and (key == path or key.startswith(path + "/")):
                    del entries[key]
                    layer_entries.discard(key)

        def remove_lower_tree(path, lower_entries, layer_entries):
            # OCI whiteout semantics hide the lower filesystem.  Additions in the
            # same tar layer remain visible regardless of tar member ordering.
            for key in list(entries):
                if key and key in lower_entries and key not in layer_entries and (not path or key == path or key.startswith(path + "/")):
                    del entries[key]

        def ensure_parent(path, layer_entries):
            parent = posixpath.dirname(path)
            if not parent:
                return
            parts = parent.split("/")
            current = ""
            for part in parts:
                current = part if not current else current + "/" + part
                old = entries.get(current)
                if old is None:
                    entries[current] = {"kind": "dir", "mode": 0o755}
                elif old["kind"] != "dir":
                    raise ValueError("layer-parent-not-directory")
                # An upper-layer child makes its directory chain part of that
                # layer for whiteout/opaque precedence, even if the directory was
                # inherited rather than emitted as a separate tar member.
                layer_entries.add(current)

        def hardlink_target(name, raw_target):
            target = tar_name(raw_target)
            if target == name:
                raise SystemExit("layer-hardlink-self-target")
            current = ""
            for part in target.split("/")[:-1]:
                current = part if not current else current + "/" + part
                ancestor = entries.get(current)
                if ancestor is None:
                    raise SystemExit("layer-hardlink-target-missing")
                if ancestor["kind"] != "dir":
                    raise SystemExit("layer-hardlink-target-parent-not-directory")
            target_entry = entries.get(target)
            if target_entry is None:
                raise SystemExit("layer-hardlink-target-missing")
            if target_entry["kind"] != "file":
                raise SystemExit("layer-hardlink-target-not-regular")
            return target

        def apply_layer(item):
            lower_entries = set(entries)
            layer_entries = set()
            source = open(item["path"], "rb")
            stream = source
            if open(item["path"], "rb").read(2) == b"\x1f\x8b":
                source.seek(0)
                stream = gzip.GzipFile(fileobj=source)
            else:
                source.seek(0)
            layer_seen = set()
            with tarfile.open(fileobj=stream, mode="r|") as layer:
                for member in layer:
                    raw = member.name
                    # Python tarfile exposes the conventional root directory
                    # header as exactly ".".  It is the sole layer-only exception
                    # to tar_name: no non-directory dot entry or dot-prefixed
                    # descendant is accepted, and outer archive paths stay strict.
                    if raw == ".":
                        if not member.isdir():
                            raise SystemExit("layer-root-entry-not-directory")
                        name = ""
                    else:
                        name = tar_name(raw, member.isdir())
                    if name in layer_seen:
                        raise SystemExit("layer-duplicate-entry")
                    layer_seen.add(name)
                    base = posixpath.basename(name)
                    parent = posixpath.dirname(name)
                    if base == ".wh..wh..opq":
                        remove_lower_tree(parent, lower_entries, layer_entries)
                        continue
                    if base.startswith(".wh."):
                        target = posixpath.join(parent, base[4:]) if parent else base[4:]
                        if target in ("", ".", ".."):
                            raise SystemExit("whiteout-target-invalid")
                        remove_lower_tree(target, lower_entries, layer_entries)
                        continue
                    if name:
                        ensure_parent(name, layer_entries)
                    if member.isdir():
                        # A later directory entry updates that directory's metadata
                        # but does not hide lower descendants.  Only replacement of
                        # a non-directory ancestor removes its former tree.
                        existing = entries.get(name)
                        if existing is not None and existing["kind"] != "dir":
                            remove_tree(name, layer_entries)
                        entries[name] = {"kind": "dir", "mode": member.mode & 0o7777}
                        layer_entries.add(name)
                        continue
                    if member.islnk():
                        if member.size != 0:
                            raise SystemExit("layer-hardlink-body-invalid")
                        target = hardlink_target(name, member.linkname)
                        remove_tree(name, layer_entries)
                        # A hardlink is retained only as non-regular overlay state.
                        # Its target bytes are never copied into this entry, so it
                        # cannot satisfy a selected file or make a selected
                        # directory nonempty.
                        entries[name] = {"kind": "hardlink", "mode": member.mode & 0o7777, "target": target}
                        layer_entries.add(name)
                        continue
                    if member.issym():
                        remove_tree(name, layer_entries)
                        entries[name] = {"kind": "symlink", "mode": member.mode & 0o7777, "target": member.linkname}
                        layer_entries.add(name)
                        continue
                    if not member.isfile():
                        raise SystemExit("layer-special-entry")
                    stream_member = layer.extractfile(member)
                    if stream_member is None:
                        raise SystemExit("layer-file-unreadable")
                    digest = hashlib.sha256()
                    total = 0
                    prefix = b""
                    tail = b""
                    found = set()
                    first = True
                    while True:
                        chunk = stream_member.read(1024 * 1024)
                        if not chunk:
                            break
                        total += len(chunk)
                        digest.update(chunk)
                        if first:
                            prefix = chunk[:64]
                            first = False
                        joined = tail + chunk
                        for literal in patterns:
                            if literal in joined:
                                found.add(literal)
                        keep = max((len(x) for x in patterns), default=1) - 1
                        tail = joined[-keep:] if keep else b""
                    if total != member.size:
                        raise SystemExit("layer-file-size-mismatch")
                    remove_tree(name, layer_entries)
                    entries[name] = {"kind": "file", "mode": member.mode & 0o7777, "size": total, "sha256": digest.hexdigest(),
                                     "elf": (len(prefix) >= 20 and prefix[:4] == b"\x7fELF" and prefix[4] == 2 and prefix[5] == 1 and int.from_bytes(prefix[18:20], "little") == 62),
                                     "contains": found}
                    layer_entries.add(name)
            try:
                stream.close()
            except Exception:
                pass
            source.close()

        for item in layer_blobs:
            apply_layer(item)

        def selected_entry(path):
            # A selected image path is never permitted to resolve through a
            # symlink.  Base-image links elsewhere remain representable, but they
            # cannot satisfy a binary or payload requirement.
            current = ""
            for part in path.split("/")[:-1]:
                current = part if not current else current + "/" + part
                parent = entries.get(current)
                if parent is None:
                    raise SystemExit("selected-parent-missing")
                if parent["kind"] == "symlink":
                    raise SystemExit("selected-path-link")
                if parent["kind"] != "dir":
                    raise SystemExit("selected-parent-not-directory")
            entry = entries.get(path)
            if entry is None:
                raise SystemExit("selected-path-missing")
            if entry["kind"] == "symlink":
                raise SystemExit("selected-path-link")
            return entry

        output_files = {}
        for path, requirement in files.items():
            entry = selected_entry(path)
            if entry["kind"] != "file":
                raise SystemExit("selected-path-not-regular")
            if requirement["sha256"] is not None and requirement["sha256"] != entry["sha256"]:
                raise SystemExit("selected-file-hash-mismatch")
            if requirement["executable"] and not (entry["mode"] & 0o111):
                raise SystemExit("selected-file-not-executable")
            if requirement["elf"] and not entry["elf"]:
                raise SystemExit("selected-file-not-elf64-x86-64")
            if any(literal not in entry["contains"] for literal in requirement["patterns"]):
                raise SystemExit("selected-file-literal-missing")
            output_files[path] = {"sha256": entry["sha256"], "mode": format(entry["mode"], "04o"), "size": entry["size"], "elf": entry["elf"]}
        for path in directories:
            entry = selected_entry(path)
            if entry["kind"] != "dir":
                raise SystemExit("selected-directory-not-real")
            prefix = path + "/"
            if not any(value["kind"] == "file" and (key == path or key.startswith(prefix)) for key, value in entries.items()):
                raise SystemExit("selected-directory-empty")
        after = os.stat(archive)
        if (after.st_size, after.st_mtime_ns, after.st_ctime_ns) != (archive_info.st_size, archive_info.st_mtime_ns, archive_info.st_ctime_ns):
            raise SystemExit("archive-changed-during-read")
        result = {
            "format": "lagrange-image-files-result-v1", "image_id": image_id,
            "manifest_digest": manifest_digest, "config_digest": config_digest, "platform": platform,
            "source_commit": commit, "archive_sha256": archive_sha, "request_sha256": hashlib.sha256(request_raw).hexdigest(),
            "files": {key: output_files[key] for key in sorted(output_files)},
            "nonempty_directories": sorted(directories),
        }
        data = (json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        fd = os.open(result_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    finally:
        tmp.cleanup()


def product_request():
    service = os.environ["RBL_SERVICE"]
    commit = os.environ["RBL_COMMIT"]
    source_root = os.path.abspath(os.environ["RBL_SOURCE_ROOT"])
    layout = json.load(open(os.environ["RBL_LAYOUT"], encoding="utf-8"))
    bundle = os.path.abspath(os.environ["RBL_BUNDLE"]) if os.environ["RBL_BUNDLE"] else None
    runtime_inventory = json.loads(os.environ["RBL_RUNTIME_INVENTORY"])
    if (runtime_inventory.get("format") != os.environ["RBL_RUNTIME_FORMAT"] or
            runtime_inventory.get("dockerignore_sha256") != os.environ["RBL_DOCKERIGNORE_HASH"]):
        raise SystemExit("product-runtime-inventory-invalid")

    def canonical_image(value):
        if not isinstance(value, str) or not value.startswith("/") or value.endswith("/") or "\\" in value:
            raise SystemExit("product-image-path-invalid")
        rel = value[1:]
        if not rel or posixpath.normpath(rel) != rel or rel == "." or rel.startswith("../") or "/../" in rel or "/./" in rel:
            raise SystemExit("product-image-path-invalid")
        if any(part in ("", ".", "..") for part in rel.split("/")):
            raise SystemExit("product-image-path-invalid")
        return rel

    def source_rel(value):
        if not isinstance(value, str) or not value or value.startswith("/") or posixpath.normpath(value) != value or value == "." or value.startswith("../") or "/../" in value:
            raise SystemExit("product-source-path-invalid")
        return value

    def source_path(rel):
        rel = source_rel(rel)
        path = os.path.join(source_root, rel)
        if os.path.commonpath((source_root, os.path.abspath(path))) != source_root:
            raise SystemExit("product-source-escape")
        return path

    def sha256_file(path):
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def is_elf(path):
        with open(path, "rb") as handle:
            head = handle.read(20)
        return len(head) >= 20 and head[:4] == b"\x7fELF" and head[4] == 2 and head[5] == 1 and struct.unpack("<H", head[18:20])[0] == 62

    files = {}
    expected = {}
    directories = set()

    # These are the only source-payload modes changed by the frozen final-image
    # recipes.  Keep source inventory modes intact; this table describes only the
    # mode expected after the named Dockerfile instruction has run.
    runtime_mode_transforms = {
        ("db-role-bootstrap", "database", "deploy/db/migrate.sh", "/usr/local/bin/lagrange-migrate"): 0o755,
        ("db-role-bootstrap", "database", "deploy/db/bootstrap-roles.sh", "/usr/local/bin/lagrange-bootstrap-roles"): 0o755,
        ("db-role-bootstrap", "database", "deploy/db/daily-control.sh", "/usr/local/bin/lagrange-daily-control"): 0o755,
        ("db-migrate", "database", "deploy/db/migrate.sh", "/usr/local/bin/lagrange-migrate"): 0o755,
        ("db-migrate", "database", "deploy/db/bootstrap-roles.sh", "/usr/local/bin/lagrange-bootstrap-roles"): 0o755,
        ("db-migrate", "database", "deploy/db/daily-control.sh", "/usr/local/bin/lagrange-daily-control"): 0o755,
        ("paper-scheduler", "paper", "deploy/runtime/paper-runner-entrypoint", "/usr/local/bin/paper-runner"): 0o755,
    }
    runtime_mode_contracts = {
        "database": {
            "dockerfile": "deploy/db/Dockerfile",
            "instruction": "RUN chmod 0755 /usr/local/bin/lagrange-migrate /usr/local/bin/lagrange-bootstrap-roles /usr/local/bin/lagrange-daily-control",
            "destinations": ("/usr/local/bin/lagrange-migrate", "/usr/local/bin/lagrange-bootstrap-roles", "/usr/local/bin/lagrange-daily-control"),
        },
        "paper": {
            "dockerfile": "deploy/runtime/Dockerfile.paper-runner",
            "instruction": "RUN chmod 0755 /usr/local/bin/paper-runner /usr/local/bin/paper-runner-bin /usr/local/bin/owner-beta-paper-ops-native-bin",
            "destinations": ("/usr/local/bin/paper-runner", "/usr/local/bin/paper-runner-bin", "/usr/local/bin/owner-beta-paper-ops-native-bin"),
        },
    }

    def service_runtime_group(name):
        record = layout.get("services", {}).get(name)
        if not isinstance(record, dict):
            return None
        if record.get("kind") == "database":
            return "database"
        if record.get("kind") == "rust":
            recipe = layout.get("recipes", {}).get(record.get("recipe"))
            if isinstance(recipe, dict):
                return recipe.get("runtime_payload")
        return None

    for key, mode in runtime_mode_transforms.items():
        mode_service, group, source, image = key
        contract = runtime_mode_contracts.get(group)
        declared = layout.get("runtime_payloads", {}).get(group)
        if (mode != 0o755 or contract is None or image not in contract["destinations"] or
                service_runtime_group(mode_service) != group or not isinstance(declared, list) or
                {"source": source, "image": image} not in declared):
            raise SystemExit("product-image-mode-contract-drift")
    for group, contract in runtime_mode_contracts.items():
        dockerfile = source_path(contract["dockerfile"])
        try:
            info = os.lstat(dockerfile)
        except FileNotFoundError:
            raise SystemExit("product-image-mode-contract-drift")
        if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or
                os.path.realpath(dockerfile) != dockerfile):
            raise SystemExit("product-image-mode-contract-drift")
        try:
            with open(dockerfile, encoding="utf-8", newline="") as handle:
                lines = handle.read().split("\n")
        except UnicodeError:
            raise SystemExit("product-image-mode-contract-drift")
        instruction = contract["instruction"]
        related = [line for line in lines if ("chmod" in line or "--chmod" in line) and
                   any(destination in line for destination in contract["destinations"])]
        if lines.count(instruction) != 1 or related != [instruction]:
            raise SystemExit("product-image-mode-contract-drift")

    def runtime_image_mode(group, source, image, source_mode):
        return runtime_mode_transforms.get((service, group, source, image), source_mode)

    def add_file(image, digest, executable, elf, patterns, mode):
        image = canonical_image(image)
        item = {"path": image, "sha256": digest, "executable": bool(executable), "elf": bool(elf), "contains_hex": sorted(patterns)}
        old = files.get(image)
        if old is not None and old != item:
            raise SystemExit("product-selected-path-conflict")
        files[image] = item
        expected[image] = {"sha256": digest, "mode": (format(mode, "04o") if mode is not None else None)}

    def selected_source(entry):
        path = source_path(entry["path"])
        try:
            info = os.lstat(path)
        except FileNotFoundError:
            raise SystemExit("product-source-entry-missing")
        if format(stat.S_IMODE(info.st_mode), "04o") != entry["mode"]:
            raise SystemExit("product-source-mode-changed")
        if entry["kind"] == "directory":
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or entry["sha256"] is not None:
                raise SystemExit("product-source-directory-invalid")
        elif entry["kind"] == "file":
            if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or
                    sha256_file(path) != entry["sha256"]):
                raise SystemExit("product-source-file-invalid")
        else:
            raise SystemExit("product-source-kind-invalid")
        return path, info

    def add_source_entry(group, payload):
        if not isinstance(payload, dict) or set(payload) != {"entries", "image", "source", "tree_sha256"}:
            raise SystemExit("product-runtime-payload-invalid")
        source = source_rel(payload["source"])
        image = canonical_image(payload["image"])
        if group == "simulation" and (source != "deploy/runtime/owner-beta-simulation-entrypoint" or
                                      image != "usr/local/bin/owner-beta-simulation-entrypoint"):
            raise SystemExit("product-simulation-payload-identity-invalid")
        entries = payload["entries"]
        if not isinstance(entries, list) or not entries:
            raise SystemExit("product-runtime-payload-entries-invalid")
        root_entry = next((entry for entry in entries if entry.get("path") == source), None)
        if root_entry is None:
            raise SystemExit("product-runtime-payload-root-missing")
        if root_entry.get("kind") == "file":
            if len(entries) != 1:
                raise SystemExit("product-runtime-file-payload-invalid")
            path, info = selected_source(root_entry)
            source_mode = stat.S_IMODE(info.st_mode)
            image_mode = runtime_image_mode(group, root_entry["path"], "/" + image, source_mode)
            if group == "simulation":
                if source_mode != 0o755:
                    raise SystemExit("product-simulation-source-mode-invalid")
                image_mode = 0o755
            add_file("/" + image, root_entry["sha256"], bool(image_mode & 0o111),
                     is_elf(path), [], image_mode)
            return
        if root_entry.get("kind") != "directory":
            raise SystemExit("product-runtime-directory-payload-invalid")
        directories.add(image)
        for entry in entries:
            path, info = selected_source(entry)
            if entry["kind"] != "file":
                continue
            relative = posixpath.relpath(entry["path"], source)
            if relative == "." or relative.startswith("../"):
                raise SystemExit("product-runtime-entry-outside-payload")
            source_mode = stat.S_IMODE(info.st_mode)
            image_path = "/" + image + "/" + relative
            image_mode = runtime_image_mode(group, entry["path"], image_path, source_mode)
            add_file(image_path, entry["sha256"], bool(image_mode & 0o111),
                     is_elf(path), [], image_mode)

    def add_payloads(name):
        values = runtime_inventory.get("payload_groups", {}).get(name)
        declared = layout["runtime_payloads"].get(name)
        if not isinstance(values, list) or not isinstance(declared, list):
            raise SystemExit("product-runtime-payload-group-invalid")
        if ([{"source": item.get("source"), "image": item.get("image")} for item in values]
                != declared):
            raise SystemExit("product-runtime-payload-declaration-mismatch")
        for item in values:
            add_source_entry(name, item)

    record = layout["services"].get(service)
    if record is None:
        raise SystemExit("product-service-unknown")
    kind = record["kind"]
    if kind == "rust":
        recipe_id = record["recipe"]
        recipe = layout["recipes"].get(recipe_id)
        if recipe is None or not bundle:
            raise SystemExit("product-bundle-missing")
        release = os.path.join(bundle, ".release-build")
        for item in recipe["runtime_binaries"]:
            name = item["bin"]
            receipt_path = os.path.join(release, "producer", name, "artifact.json")
            receipt = json.load(open(receipt_path, encoding="utf-8"))
            if receipt.get("source_commit") != commit or receipt.get("bin") != name or receipt.get("binary_mode") != "0755":
                raise SystemExit("product-receipt-binding-invalid")
            patterns = []
            if recipe_id == "D5" and recipe.get("backtest_commit_literal") == item["image"]:
                patterns = [commit.encode("ascii").hex()]
            add_file(item["image"], receipt.get("binary_sha256"), True, True, patterns, 0o755)
        if recipe.get("runtime_payload"):
            add_payloads(recipe["runtime_payload"])
        if recipe_id == "D8":
            if (service != "owner-beta-simulation-runner" or recipe.get("bins") != ["owner-beta-simulation-runner"] or
                    recipe.get("runtime_payload") != "simulation"):
                raise SystemExit("product-d8-service-contract-invalid")
            name = "owner-beta-simulation-runner"
            request_path = os.path.join(release, "request.json")
            producer = os.path.join(release, "producer", name)
            artifact_path = os.path.join(producer, "artifact.json")
            complete_path = os.path.join(producer, "COMPLETE")
            for path in (request_path, artifact_path, complete_path):
                try:
                    info = os.lstat(path)
                except FileNotFoundError:
                    raise SystemExit("product-d8-receipt-missing")
                if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                    raise SystemExit("product-d8-receipt-file-invalid")
            request_record = json.load(open(request_path, encoding="utf-8", newline=""))
            artifact_raw = open(artifact_path, "rb").read()
            artifact = json.loads(artifact_raw.decode("utf-8"))
            complete_raw = open(complete_path, "rb").read()
            artifact_keys = {"binary_mode", "binary_sha256", "bin", "cache_key", "cargo_success", "compile_env",
                             "features", "format", "h_sha256", "host_triple", "input_sha256", "package",
                             "platform", "profile", "recipe_sha256", "source_commit"}
            expected_env = {
                "CARGO_BUILD_JOBS": "2", "CARGO_TARGET_DIR": "/cargo-target", "RUSTFLAGS": "<unset>",
                "LAGRANGE_CODE_COMMIT": commit,
                "R4_SIMULATION_BUILD_GIT_COMMIT": commit,
                "R4_SIMULATION_BUILD_TOOLCHAIN": "1.97.1",
                "R4_SIMULATION_BUILD_TARGET": "x86_64-unknown-linux-musl",
                "R4_SIMULATION_BUILD_PROFILE": "release",
                "R4_SIMULATION_BUILD_ORIGIN": "official-release-v1",
                "R4_SIMULATION_BUILD_SOURCE_INPUT_SHA256": request_record.get("input_sha256"),
                "R4_SIMULATION_BUILD_RECIPE_SHA256": request_record.get("recipe_sha256"),
            }
            expected_artifact = {
                "format": "lagrange-rust-artifact-v1", "source_commit": commit, "package": "job-queue",
                "bin": name, "platform": "linux/amd64", "host_triple": "x86_64-unknown-linux-musl",
                "profile": "release", "features": [], "compile_env": expected_env,
                "cache_key": request_record.get("cache_key"), "input_sha256": request_record.get("input_sha256"),
                "recipe_sha256": request_record.get("recipe_sha256"), "h_sha256": request_record.get("h_sha256"),
                "cargo_success": True, "binary_mode": "0755",
            }
            canonical = (json.dumps(artifact, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
            if (not isinstance(request_record, dict) or request_record.get("recipe") != "D8" or
                    request_record.get("source_commit") != commit or request_record.get("package") != "job-queue" or
                    request_record.get("bins") != [name] or request_record.get("compile_env") != expected_env or
                    set(artifact) != artifact_keys or artifact_raw != canonical or
                    any(artifact.get(key) != value for key, value in expected_artifact.items()) or
                    complete_raw != (hashlib.sha256(artifact_raw).hexdigest() + "\n").encode("ascii")):
                raise SystemExit("product-d8-receipt-binding-invalid")
            add_file("/usr/share/lagrange/owner-beta-simulation/artifact.json",
                     hashlib.sha256(artifact_raw).hexdigest(), False, False, [], 0o444)
            add_file("/usr/share/lagrange/owner-beta-simulation/COMPLETE",
                     hashlib.sha256(complete_raw).hexdigest(), False, False, [], 0o444)
    elif kind == "database":
        add_file("/usr/local/bin/sqlx", None, True, True, [], None)
        add_payloads("database")
    elif kind == "web":
        # Next's standalone copy is rooted at /app and retains the workspace
        # server path used by Compose. Generated output is intentionally bound by
        # presence/nonempty checks rather than pretending it has a source hash.
        add_file("/app/apps/web/server.js", None, False, False, [], None)
        directories.update(("app/apps/web/.next", "app/apps/web/.next/static"))
    else:
        raise SystemExit("product-service-kind-invalid")

    request = {"format": "lagrange-image-files-v1",
               "files": [files[key] for key in sorted(files)],
               "nonempty_directories": sorted(directories)}
    expected_value = {"format": "lagrange-product-image-expectations-v1",
                      "files": {key: expected[key] for key in sorted(expected)},
                      "nonempty_directories": sorted(directories)}

    def write_or_match(path, value):
        data = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        parent = os.path.dirname(path)
        if not os.path.isdir(parent) or os.path.islink(parent):
            raise SystemExit("product-request-parent-invalid")
        if os.path.lexists(path):
            info = os.lstat(path)
            if (not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or
                    stat.S_IMODE(info.st_mode) != 0o600 or info.st_uid != os.geteuid()):
                raise SystemExit("product-request-existing-unsafe")
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                opened = os.fstat(fd)
                if ((opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino) or
                        not stat.S_ISREG(opened.st_mode) or stat.S_IMODE(opened.st_mode) != 0o600 or
                        opened.st_uid != os.geteuid()):
                    raise SystemExit("product-request-existing-raced")
                with os.fdopen(fd, "rb", closefd=False) as handle:
                    current = handle.read()
                if current != data:
                    raise SystemExit("product-request-binding-changed")
            finally:
                os.close(fd)
            return
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())

    write_or_match(os.environ["RBL_REQUEST_PATH"], request)
    write_or_match(os.environ["RBL_EXPECTED_PATH"], expected_value)


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if len(args) != 1:
        raise SystemExit("archive-scan-command-invalid")
    cmd = args[0]
    if cmd == "archive-scan":
        archive_scan()
    elif cmd == "product-request":
        product_request()
    else:
        raise SystemExit("archive-scan-command-invalid")


if __name__ == "__main__":
    main()

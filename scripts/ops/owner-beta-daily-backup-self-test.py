#!/usr/bin/env python3
"""Disposable real-root file/archive fixtures; never opens a production path."""
from __future__ import annotations

import copy
import contextlib
import errno
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "daily_backup_files_tested", ROOT / "scripts/ops/lib/owner-beta-daily-backup-files.py")
files = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = files
spec.loader.exec_module(files)


class DailyBackupFilesTests(unittest.TestCase):
    def setUp(self):
        if os.geteuid() != 0 or sys.platform != "linux":
            self.fail("actual root Linux fixture required")
        self.directory = Path(tempfile.mkdtemp(prefix="lagrange-backup-files-", dir="/var/lib"))
        self.addCleanup(shutil.rmtree, self.directory)
        self.roots = []
        for name in files.CLASSES:
            path = self.directory / name
            path.mkdir(mode=0o750)
            owner = 10001 if name in {"raw", "curated", "base"} else 0
            os.chown(path, owner, 10001)
            self.roots.append(files.Root(name, str(path), owner, 10001, 0o750,
                                         "reader-floor" if name == "floor" else None))
        self.put("raw/source/manifest.jsonl", b'{"fixture":1}\n')
        self.put("raw/source/empty", b"")
        self.put("curated/data", b"curated\0fixture")
        self.put("daily/admitted/hash/manifest.json", b'{"fixture":"admitted"}', 10003)
        self.put("daily/producer-state/poll.lock", b"", 10002)
        self.put("config/config.json", b'{"fixture":"config"}')
        self.put("config/policy.json", b'{"fixture":"policy"}')
        self.put("floor/reader-floor", b"reader-v1")
        self.put("base/base.data", b"approved-base-fixture")
        self.limits = files.Limits(4 * 1024 * 1024, entries=200, manifest_bytes=65536)

    def put(self, name, content, uid=0):
        path = self.directory / name
        path.parent.mkdir(mode=0o750, parents=True, exist_ok=True)
        path.write_bytes(content)
        os.chmod(path, 0o640)
        os.chown(path, uid, 10001)
        return path

    def archive(self):
        stream = io.BytesIO()
        with files.Snapshot(self.roots, self.limits) as snapshot:
            snapshot.write(stream)
        return stream.getvalue()

    def changed_manifest(self, mutate, *, body=True):
        original = self.archive()
        offset = len(files.MAGIC)
        length = struct.unpack(">Q", original[offset:offset + 8])[0]
        value = files.validate_manifest(original[offset + 8:offset + 8 + length], self.limits)
        mutate(value)
        data = files.canonical(value)
        return files.MAGIC + struct.pack(">Q", len(data)) + data + (
            original[offset + 8 + length:] if body else b"")

    def database_fixture(self):
        # Byte-reference fixtures only, not actual admitted domain documents.
        def hash_bytes(data):
            return "sha256:" + hashlib.sha256(data).hexdigest()
        shutil.rmtree(self.directory / "daily/admitted/hash")
        admission, manifest = b'{"fixture":"admission"}', b'{"fixture":"manifest"}'
        bars, normalization = b'{"bar":1}\n', b'{"normalization":1}'
        observation = b"owner-beta-daily-source-observation-v1\n{}"
        admission_key, frontier_key = hash_bytes(admission), hash_bytes(observation)
        bodies = {
            "config/policy.json": b'{"fixture":"policy"}',
            "daily/admitted/" + admission_key[7:] + "/admission.json": admission,
            "daily/admitted/" + admission_key[7:] + "/manifest.json": manifest,
            "daily/admitted/" + admission_key[7:] + "/bars.ndjson": bars,
            "daily/admitted/" + admission_key[7:] + "/normalization.json": normalization,
            "daily/frontiers/" + frontier_key[7:] + "/observation.json": observation,
            "daily/frontiers/" + frontier_key[7:] + "/frontier.json": b'{"fixture":"record"}',
        }
        for name, body in bodies.items():
            path = self.put(name, body, 0 if name.startswith("config/") else 10003)
            path.chmod(0o440)
            if name.startswith("daily/"):
                os.chown(path.parent, 10003, 10001)
        database = {
            "schema": "lagrange-daily-backup-db-v1",
            "control": {"owner_user_id": "00000000-0000-4000-8000-000000000001",
                        "policy_sha256": hash_bytes(bodies["config/policy.json"]),
                        "activation_epoch": 1, "first_auto_session": "2026-08-29",
                        "trigger_version": "owner-beta-daily-trigger-v1", "enabled": False},
            "tables": [{"name": name, "row_count": 0, "sha256": hash_bytes(b"")}
                       for name in sorted(files.AUDIT_TABLES)],
            "run_count": 0,
            "admissions": [{"admission_sha256": admission_key,
                            "content_sha256": hash_bytes(b"content"),
                            "manifest_sha256": hash_bytes(manifest),
                            "parent_admission_sha256": None, "range_end": "2026-08-29",
                            "source_frontier_sha256": frontier_key,
                            "bars": {"file": "bars.ndjson", "sha256": hash_bytes(bars),
                                     "size_bytes": len(bars), "row_count": 1},
                            "normalization": {"file": "normalization.json",
                                              "sha256": hash_bytes(normalization),
                                              "size_bytes": len(normalization), "row_count": 1}}],
            "verified_frontiers": [frontier_key],
        }
        archive = self.archive()
        inventory, _ = files.verify_archive(io.BytesIO(archive), self.limits)
        return inventory, database

    def test_all_classes_bytes_modes_and_empty_files_round_trip(self):
        archive = self.archive()
        names = ("raw/source/manifest.jsonl", "raw/source/empty", "base/base.data")
        manifest, retained = files.verify_archive(io.BytesIO(archive), self.limits, names)
        self.assertEqual(manifest["classes"], list(files.CLASSES))
        self.assertEqual(retained, {name: (self.directory / name).read_bytes() for name in names})
        admission = next(e for e in manifest["entries"] if e["path"].endswith("hash/manifest.json"))
        self.assertEqual((admission["uid"], admission["gid"], admission["mode"]),
                         (10003, 10001, 0o640))

    def test_provisioned_service_owned_artifact_parent_is_bound_without_chown(self):
        parent = self.directory / "service-artifacts"
        parent.mkdir(mode=0o750)
        os.chown(parent, 14567, 10001)
        (self.directory / "base").rename(parent / "historical-price-beta-root")
        self.roots[-1] = files.Root("base", str(parent / "historical-price-beta-root"),
                                   10001, 10001, 0o750, parent=(14567, 10001, 0o750))
        with files.Snapshot(self.roots, self.limits) as snapshot:
            output = io.BytesIO()
            snapshot.write(output)
        self.assertEqual(parent.stat().st_uid, 14567)
        with self.assertRaises(files.SnapshotError):
            with files.Snapshot(self.roots, self.limits):
                os.chown(parent, 14568, 10001)

    def test_root_service_group_ancestor_round_trip_preserves_host_metadata(self):
        os.chown(self.directory, 0, 14567)
        os.chmod(self.directory, 0o750)
        before = self.directory.stat()
        archive = self.archive()
        _, retained = files.verify_archive(io.BytesIO(archive), self.limits, ("base/base.data",))
        self.assertEqual(retained, {"base/base.data": b"approved-base-fixture"})
        after = self.directory.stat()
        self.assertEqual((before.st_ino, before.st_uid, before.st_gid, before.st_mode),
                         (after.st_ino, after.st_uid, after.st_gid, after.st_mode))
        self.assertNotIn(str(self.directory).encode(), archive)

    def test_service_group_ancestor_and_exact_artifact_parent_are_separate_boundaries(self):
        os.chown(self.directory, 0, 14567)
        os.chmod(self.directory, 0o750)
        parent = self.directory / "service-artifacts"
        parent.mkdir(mode=0o750)
        os.chown(parent, 14568, 10001)
        (self.directory / "base").rename(parent / "historical-price-beta-root")
        self.roots[-1] = files.Root("base", str(parent / "historical-price-beta-root"),
                                   10001, 10001, 0o750, parent=(14568, 10001, 0o750))
        files.verify_archive(io.BytesIO(self.archive()), self.limits)
        os.chown(parent, 14569, 10001)
        with self.assertRaises(files.SnapshotError):
            self.archive()

    def test_service_group_ancestor_requires_root_owner(self):
        os.chown(self.directory, 14567, 14567)
        with self.assertRaises(files.SnapshotError):
            self.archive()

    def test_service_group_ancestor_rejects_write_and_special_permission_bits(self):
        os.chown(self.directory, 0, 14567)
        for mode in (0o770, 0o752, 0o1750, 0o2750, 0o4750):
            with self.subTest(mode=oct(mode)):
                os.chmod(self.directory, mode)
                with self.assertRaises(files.SnapshotError):
                    self.archive()
        os.chmod(self.directory, 0o750)

    def test_service_group_ancestor_rejects_access_and_default_acls(self):
        os.chown(self.directory, 0, 14567)
        os.chmod(self.directory, 0o750)
        acl = struct.pack("<I", 2) + b"".join(struct.pack("<HHI", tag, permission, uid)
            for tag, permission, uid in ((1, 7, 0xFFFFFFFF), (2, 5, 14568),
                                         (4, 5, 0xFFFFFFFF), (16, 5, 0xFFFFFFFF),
                                         (32, 0, 0xFFFFFFFF)))
        for name in ("system.posix_acl_access", "system.posix_acl_default"):
            with self.subTest(acl=name):
                os.setxattr(self.directory, name, acl)
                with self.assertRaises(files.SnapshotError):
                    self.archive()
                os.removexattr(self.directory, name)

    def test_service_group_ancestor_rejects_symlink_traversal(self):
        os.chown(self.directory, 0, 14567)
        saved = self.directory.with_name(self.directory.name + "-saved")
        self.directory.rename(saved)
        try:
            self.directory.symlink_to(saved, target_is_directory=True)
            with self.assertRaises((files.SnapshotError, OSError)):
                self.archive()
        finally:
            self.directory.unlink()
            saved.rename(self.directory)

    def test_service_group_ancestor_gid_change_is_rejected_at_scope_exit(self):
        os.chown(self.directory, 0, 14567)
        with self.assertRaises(files.SnapshotError):
            with files.Snapshot(self.roots, self.limits) as snapshot:
                snapshot.write(io.BytesIO())
                os.chown(self.directory, 0, 14568)

    def test_service_group_ancestor_does_not_admit_unknown_data_root_or_file_groups(self):
        os.chown(self.directory, 0, 14567)
        for path in (self.directory / "raw", self.directory / "raw/source/manifest.jsonl"):
            before = path.stat()
            with self.subTest(path=path.name):
                try:
                    os.chown(path, before.st_uid, 14567)
                    with self.assertRaises(files.SnapshotError):
                        self.archive()
                finally:
                    os.chown(path, before.st_uid, before.st_gid)

    def test_service_group_ancestor_name_replacement_is_rejected(self):
        os.chown(self.directory, 0, 14567)
        saved = self.directory.with_name(self.directory.name + "-saved")
        try:
            with self.assertRaises(files.SnapshotError):
                with files.Snapshot(self.roots, self.limits) as snapshot:
                    snapshot.write(io.BytesIO())
                    self.directory.rename(saved)
                    self.directory.mkdir(mode=0o700)
                    os.chown(self.directory, 0, 14567)
        finally:
            if saved.exists():
                self.directory.rmdir()
                saved.rename(self.directory)

    def test_host_paths_and_unselected_floor_sibling_are_absent(self):
        self.put("floor/not-selected-secret", b"NOT_FOR_BACKUP")
        archive = self.archive()
        self.assertNotIn(str(self.directory).encode(), archive)
        self.assertNotIn(b"NOT_FOR_BACKUP", archive)
        files.verify_archive(io.BytesIO(archive), self.limits)

    def test_isolated_restore_recreates_all_bytes_and_metadata_before_reinventory(self):
        restored = self.directory / "restored"
        restored.mkdir(mode=0o700)
        manifest = files.restore_archive(io.BytesIO(self.archive()), self.limits, str(restored))
        roots = [files.Root(name, str(restored / name),
                            next(e["uid"] for e in manifest["entries"] if e["path"] == name),
                            10001, 0o750) for name in files.CLASSES]
        with files.Snapshot(roots, self.limits) as snapshot:
            self.assertEqual(files.canonical(manifest), snapshot.manifest())
        self.assertEqual((restored / "raw/source/manifest.jsonl").read_bytes(), b'{"fixture":1}\n')
        self.assertEqual((restored / "raw/source/empty").stat().st_size, 0)
        self.assertFalse((restored / "floor/not-selected-secret").exists())

    def test_restore_rejects_existing_destination_and_corruption_without_overwrite(self):
        restored = self.directory / "restored"
        restored.mkdir(mode=0o700)
        sentinel = restored / "keep"
        sentinel.write_bytes(b"existing")
        with self.assertRaises(files.SnapshotError):
            files.restore_archive(io.BytesIO(self.archive()), self.limits, str(restored))
        self.assertEqual(sentinel.read_bytes(), b"existing")
        sentinel.unlink()
        corrupt = bytearray(self.archive())
        corrupt[-1] ^= 1
        with self.assertRaises(files.SnapshotError):
            files.restore_archive(io.BytesIO(corrupt), self.limits, str(restored))

    def test_leaf_symlink_is_rejected_without_reading_target(self):
        outside = self.put("floor/not-selected-secret", b"SENTINEL_SECRET")
        (self.directory / "raw/link").symlink_to(outside)
        with self.assertRaises(files.SnapshotError):
            self.archive()

    def test_directory_symlink_is_rejected(self):
        (self.directory / "raw/link").symlink_to(self.directory / "config", target_is_directory=True)
        with self.assertRaises(files.SnapshotError):
            self.archive()

    def test_duplicate_hard_link_is_rejected(self):
        os.link(self.directory / "config/config.json", self.directory / "raw/link")
        with self.assertRaises(files.SnapshotError):
            self.archive()

    def test_fifo_is_rejected_before_open(self):
        os.mkfifo(self.directory / "raw/fifo", 0o600)
        with self.assertRaises(files.SnapshotError):
            self.archive()

    def test_group_writable_object_is_rejected(self):
        os.chmod(self.directory / "raw/source/manifest.jsonl", 0o660)
        with self.assertRaises(files.SnapshotError):
            self.archive()

    def test_foreign_owner_is_rejected(self):
        os.chown(self.directory / "raw/source/manifest.jsonl", 10004, 10001)
        with self.assertRaises(files.SnapshotError):
            self.archive()

    def test_protected_ancestor_symlink_is_rejected(self):
        path = self.directory / "alias"
        path.symlink_to(self.directory / "raw", target_is_directory=True)
        self.roots[0] = files.Root("raw", str(path), 10001, 10001, 0o750)
        with self.assertRaises(OSError):
            self.archive()

    def test_same_size_rewrite_between_inventory_and_copy_is_rejected(self):
        with self.assertRaises(files.SnapshotError):
            with files.Snapshot(self.roots, self.limits) as snapshot:
                path = self.directory / "base/base.data"
                path.write_bytes(b"X" * path.stat().st_size)
                snapshot.write(io.BytesIO())

    def test_name_replacement_during_open_read_is_rejected(self):
        original = files.read_chunks
        target = self.directory / "raw/source/manifest.jsonl"
        expected = target.stat().st_ino
        injected = []
        def replace(fd, *args, **kwargs):
            if os.fstat(fd).st_ino == expected and not injected:
                replacement = self.put("raw/source/replacement", target.read_bytes())
                replacement.replace(target)
                injected.append(True)
            return original(fd, *args, **kwargs)
        with mock.patch.object(files, "read_chunks", side_effect=replace):
            with self.assertRaises(files.SnapshotError):
                self.archive()
        self.assertEqual(injected, [True])

    def test_final_file_addition_after_copy_is_rejected(self):
        with self.assertRaises(files.SnapshotError):
            with files.Snapshot(self.roots, self.limits) as snapshot:
                snapshot.write(io.BytesIO())
                self.put("raw/new-publication", b"new")

    def test_root_name_replacement_is_rejected_at_scope_exit(self):
        with self.assertRaises(files.SnapshotError):
            with files.Snapshot(self.roots, self.limits) as snapshot:
                snapshot.write(io.BytesIO())
                raw = self.directory / "raw"
                raw.rename(self.directory / "saved-raw")
                raw.mkdir(mode=0o750)
                os.chown(raw, 10001, 10001)

    def test_snapshot_budget_is_enforced_before_unbounded_data(self):
        self.limits = files.Limits(1, entries=200, manifest_bytes=65536)
        with self.assertRaises(files.SnapshotError):
            self.archive()

    def test_entry_budget_includes_directories(self):
        self.limits = files.Limits(4096, entries=6, manifest_bytes=65536)
        with self.assertRaises(files.SnapshotError):
            self.archive()

    def test_archive_body_corruption_is_rejected(self):
        archive = bytearray(self.archive())
        archive[-1] ^= 1
        with self.assertRaises(files.SnapshotError):
            files.verify_archive(io.BytesIO(archive), self.limits)

    def test_archive_truncation_and_trailing_bytes_are_rejected(self):
        archive = self.archive()
        for invalid in (archive[:3], archive[:-1], archive + b"extra"):
            with self.subTest(length=len(invalid)):
                with self.assertRaises(files.SnapshotError):
                    files.verify_archive(io.BytesIO(invalid), self.limits)

    def test_oversized_header_rejected_before_reading_body(self):
        header = files.MAGIC + struct.pack(">Q", self.limits.manifest_bytes + 1)
        with self.assertRaises(files.SnapshotError):
            files.verify_archive(io.BytesIO(header), self.limits)

    def test_duplicate_path_and_parent_escape_are_rejected(self):
        def duplicate(value):
            value["entries"].insert(2, copy.deepcopy(value["entries"][1]))
        def escape(value):
            value["entries"][1]["path"] = "raw/../outside"
        for mutate in (duplicate, escape):
            with self.subTest(mutation=mutate.__name__):
                with self.assertRaises(files.SnapshotError):
                    files.verify_archive(io.BytesIO(self.changed_manifest(mutate)), self.limits)

    def test_missing_class_and_noncanonical_header_are_rejected(self):
        def remove_base(value):
            value["entries"] = [e for e in value["entries"]
                                if e["path"] != "base" and not e["path"].startswith("base/")]
        archive = self.changed_manifest(remove_base, body=False)
        with self.assertRaises(files.SnapshotError):
            files.verify_archive(io.BytesIO(archive), self.limits)
        value = files.MAGIC + struct.pack(">Q", 3) + b"{ }"
        with self.assertRaises(files.SnapshotError):
            files.verify_archive(io.BytesIO(value), self.limits)

    def test_requested_missing_evidence_cannot_pass(self):
        with self.assertRaises(files.SnapshotError):
            files.verify_archive(io.BytesIO(self.archive()), self.limits,
                                 ("daily/admitted/missing/manifest.json",))

    def test_actual_named_user_acl_is_rejected(self):
        # Linux POSIX ACL version 2; owner, named user, owning group, mask, other.
        acl = struct.pack("<I", 2) + b"".join(struct.pack("<HHI", tag, permission, uid)
            for tag, permission, uid in ((1, 6, 0xFFFFFFFF), (2, 4, 10004),
                                         (4, 4, 0xFFFFFFFF), (16, 4, 0xFFFFFFFF),
                                         (32, 0, 0xFFFFFFFF)))
        os.setxattr(self.directory / "config/config.json", "system.posix_acl_access", acl)
        with self.assertRaises(files.SnapshotError):
            self.archive()

    def test_metadata_budget_includes_long_member_names(self):
        for index in range(8):
            self.put("raw/" + str(index) + "x" * 200, b"")
        self.limits = files.Limits(4096, entries=200, manifest_bytes=1024)
        with self.assertRaises(files.SnapshotError):
            self.archive()

    def test_short_writes_preserve_complete_archive(self):
        class Short(io.BytesIO):
            def write(self, value):
                return super().write(value[:7])
        stream = Short()
        with files.Snapshot(self.roots, self.limits) as snapshot:
            snapshot.write(stream)
        files.verify_archive(io.BytesIO(stream.getvalue()), self.limits)

    def test_zero_write_never_claims_a_completed_capture(self):
        with files.Snapshot(self.roots, self.limits) as snapshot:
            with self.assertRaises(files.SnapshotError):
                snapshot.write(mock.Mock(write=mock.Mock(return_value=0)))

    def test_unknown_acl_capability_is_rejected(self):
        with mock.patch.object(files.os, "getxattr", side_effect=OSError(errno.ENOTSUP, "fixture")):
            with self.assertRaises(files.SnapshotError):
                self.archive()

    def test_database_references_match_all_files_and_observation_identity(self):
        inventory, database = self.database_fixture()
        self.assertEqual(files.database_references(inventory, database),
                         {"extra_admissions": [], "extra_frontiers": []})
        key = database["verified_frontiers"][0]
        record = next(e for e in inventory["entries"] if
                      e["path"] == "daily/frontiers/" + key[7:] + "/frontier.json")
        self.assertNotEqual(record["sha256"], key)

    def test_database_missing_referenced_member_is_blocked(self):
        inventory, database = self.database_fixture()
        for name in ("admission.json", "manifest.json", "bars.ndjson", "normalization.json",
                     "observation.json", "frontier.json"):
            with self.subTest(member=name):
                changed = copy.deepcopy(inventory)
                changed["entries"] = [e for e in changed["entries"]
                                      if not e["path"].endswith("/" + name)]
                with self.assertRaises(files.SnapshotError):
                    files.database_references(changed, database)

    def test_database_digest_size_mode_and_descriptor_escape_are_blocked(self):
        inventory, database = self.database_fixture()
        for field, replacement in (("sha256", "sha256:" + "f" * 64), ("size_bytes", 999),
                                    ("file", "../../outside")):
            with self.subTest(field=field):
                changed = copy.deepcopy(database)
                changed["admissions"][0]["bars"][field] = replacement
                with self.assertRaises(files.SnapshotError):
                    files.database_references(inventory, changed)
        changed = copy.deepcopy(inventory)
        member = next(e for e in changed["entries"] if e["path"].endswith("/admission.json"))
        member["mode"] = 0o640
        with self.assertRaises(files.SnapshotError):
            files.database_references(changed, database)

    def test_database_unknown_leaf_requires_reverification_instead_of_admission(self):
        inventory, database = self.database_fixture()
        original = database["admissions"][0]["admission_sha256"][7:]
        other_bytes = b'{"fixture":"orphaned admission"}'
        other = hashlib.sha256(other_bytes).hexdigest()
        old = self.directory / "daily/admitted" / original
        new = self.directory / "daily/admitted" / other
        shutil.copytree(old, new)
        os.chown(new, 10003, 10001)
        for child in new.iterdir():
            os.chown(child, 10003, 10001)
        (new / "admission.json").write_bytes(other_bytes)
        archive = self.archive()
        inventory, _ = files.verify_archive(io.BytesIO(archive), self.limits)
        self.assertEqual(files.database_references(inventory, database),
                         {"extra_admissions": ["sha256:" + other], "extra_frontiers": []})

    def test_database_duplicate_date_and_parent_cycles_are_blocked(self):
        inventory, database = self.database_fixture()
        changed = copy.deepcopy(database)
        second = copy.deepcopy(changed["admissions"][0])
        second["admission_sha256"] = "sha256:" + "f" * 64
        changed["admissions"].append(second)
        with self.assertRaises(files.SnapshotError):
            files.database_references(inventory, changed)
        for parent in ("sha256:" + "e" * 64, database["admissions"][0]["admission_sha256"]):
            with self.subTest(parent=parent):
                changed = copy.deepcopy(database)
                changed["admissions"][0]["parent_admission_sha256"] = parent
                with self.assertRaises(files.SnapshotError):
                    files.database_references(inventory, changed)

    def test_database_policy_and_enabled_state_must_match_protected_snapshot(self):
        inventory, database = self.database_fixture()
        for field, replacement in (("policy_sha256", "sha256:" + "f" * 64),
                                    ("policy_sha256", None), ("enabled", True),
                                    ("owner_user_id", None), ("activation_epoch", True),
                                    ("activation_epoch", -1), ("trigger_version", "other"),
                                    ("first_auto_session", "2026-02-30"),
                                    ("first_auto_session", "2026-08-28")):
            with self.subTest(field=field):
                changed = copy.deepcopy(database)
                changed["control"][field] = replacement
                with self.assertRaises(files.SnapshotError):
                    files.database_references(inventory, changed)

    def test_database_omitted_table_fingerprint_is_not_full_audit(self):
        inventory, database = self.database_fixture()
        database["tables"].pop()
        with self.assertRaises(files.SnapshotError):
            files.database_references(inventory, database)

    def test_database_frontier_digest_checks_observation_bytes(self):
        inventory, database = self.database_fixture()
        changed = copy.deepcopy(inventory)
        observation = next(e for e in changed["entries"] if e["path"].endswith("/observation.json"))
        observation["sha256"] = "sha256:" + "f" * 64
        with self.assertRaises(files.SnapshotError):
            files.database_references(changed, database)


class BackupResumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Reuse only the closed inspection fixture; its test suite is not run.
        spec = importlib.util.spec_from_file_location(
            "daily_backup_runtime_fixture", ROOT / "scripts/ops/owner-beta-daily-runtime-self-test.py")
        cls.fixture = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.fixture)
        cls.runtime = cls.fixture.runtime

    def setUp(self):
        self.context = self.fixture.binding()
        fixture = self.fixture

        class Docker(fixture.FakeDocker):
            def call(self, args, timeout=15):
                result = super().call(args, timeout)
                if args[0] == "update":
                    value = next(v for v in self.values.values() if v["Id"] == args[-1])
                    value["HostConfig"]["RestartPolicy"]["Name"] = args[1].split("=", 1)[1]
                if args[0] == "start":
                    value = next(v for v in self.values.values() if v["Id"] == args[-1])
                    value["State"].update(Running=True, Status="running",
                                          StartedAt="2026-10-16T00:02:00Z")
                return result

        self.docker = Docker(self.context)
        self.before = self.runtime.verify_running(self.docker, self.context)
        self.runtime.drain(self.docker, self.context, self.before)
        self.docker.calls.clear()

    def resume(self):
        return self.runtime.resume_after_backup(self.docker, self.context, self.before)

    def test_verified_original_cohort_is_restarted_by_exact_id_only(self):
        result = self.resume()
        self.assertEqual(set(result), set(self.before))
        for service, entry in result.items():
            self.assertEqual(entry["generation"][:2], self.before[service]["generation"][:2])
            self.assertNotEqual(entry["generation"][2], self.before[service]["generation"][2])
        expected = [["update", "--restart=unless-stopped", self.before[s]["generation"][0]]
                    for s in self.runtime.SERVICES]
        expected += [["start", self.before[s]["generation"][0]] for s in self.runtime.SERVICES]
        self.assertEqual(self.docker.calls, expected)

    def test_partial_original_cohort_is_rejected_without_starting_anything(self):
        self.before.pop(self.runtime.SERVICES[1])
        with self.assertRaises(self.runtime.RuntimeErrorCode):
            self.resume()
        self.assertEqual(self.docker.calls, [])

    def test_prior_unhealthy_cohort_does_not_gain_resume_permission(self):
        self.before[self.runtime.SERVICES[2]]["value"]["State"]["Health"]["Status"] = "unhealthy"
        with self.assertRaises(self.runtime.RuntimeErrorCode):
            self.resume()
        self.assertEqual(self.docker.calls, [])

    def test_replaced_stopped_container_is_rejected_before_any_mutation(self):
        self.docker.values[self.runtime.SERVICES[1]]["Id"] = "f" * 64
        with self.assertRaises(self.runtime.RuntimeErrorCode):
            self.resume()
        self.assertEqual(self.docker.calls, [])

    def test_stopped_mount_or_uid_change_is_rejected_before_any_mutation(self):
        for field in ("mount", "uid"):
            with self.subTest(field=field):
                value = self.docker.values[self.runtime.SERVICES[2]]
                original = copy.deepcopy(value)
                if field == "mount":
                    value["Mounts"][0]["RW"] = True
                else:
                    value["Config"]["User"] = "0:0"
                with self.assertRaises(self.runtime.RuntimeErrorCode):
                    self.resume()
                self.assertEqual(self.docker.calls, [])
                self.docker.values[self.runtime.SERVICES[2]] = original

    def test_failed_drain_cannot_be_promoted_to_backup_resume(self):
        self.docker.values[self.runtime.SERVICES[0]]["State"]["ExitCode"] = 1
        with self.assertRaises(self.runtime.RuntimeErrorCode):
            self.resume()
        self.assertEqual(self.docker.calls, [])

    def test_restart_or_oom_during_resume_is_not_success(self):
        def mutate(args):
            if args[0] == "start":
                self.docker.values[self.runtime.SERVICES[1]]["RestartCount"] += 1
        self.docker.on_call = mutate
        with self.assertRaises(self.runtime.RuntimeErrorCode):
            self.resume()
        self.assertTrue(all(c[0] in {"update", "start"} for c in self.docker.calls))

    def test_health_deadline_is_bounded_and_never_accepts_starting_only(self):
        for value in self.docker.values.values():
            value["State"]["Health"]["Status"] = "starting"
        clock = [0.0]
        def advance(seconds):
            clock[0] += seconds
        with mock.patch.object(self.runtime.time, "monotonic", side_effect=lambda: clock[0]), \
                mock.patch.object(self.runtime.time, "sleep", side_effect=advance):
            with self.assertRaises(self.runtime.RuntimeErrorCode):
                self.runtime.resume_after_backup(self.docker, self.context, self.before, timeout=1)
        self.assertLessEqual(clock[0], 1)


class BackupControllerOrderingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "daily_backup_controller_tested", ROOT / "scripts/ops/lib/owner-beta-daily-backup.py")
        cls.backup = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.backup
        spec.loader.exec_module(cls.backup)

    def setUp(self):
        self.events, self.failure = [], None
        self.pending = {"extra_admissions": [], "extra_frontiers": []}
        self.database = {"admissions": []}
        self.operation = mock.Mock()
        self.operation.target.images = {"api-server": "sha256:" + "a" * 64}
        self.storage = mock.Mock()
        self.controller = self.backup.Controller(self.operation, mock.Mock(), {}, self.storage, "/unused")
        self.controller.quiesce = mock.Mock(side_effect=lambda: self.event("quiesce", ({}, True, "api")))
        self.controller.fail_off = mock.Mock(side_effect=lambda: self.event("off"))
        self.controller.audit = mock.Mock(side_effect=lambda: self.event("audit", self.database))
        self.operation.database.restore_reservations.side_effect = lambda *a: self.event("repair")
        self.operation.database.control.side_effect = lambda *a: self.event("db:" + a[-1])
        self.storage.publish.side_effect = lambda *a: self.event("publish")
        self.storage.prune.side_effect = lambda: self.event("prune", (1, 10))
        self.storage.metrics.side_effect = lambda *a: self.event("metrics")

        @contextlib.contextmanager
        def fence(*args):
            self.event("fence")
            yield
            self.event("fence-close")

        @contextlib.contextmanager
        def inventory():
            self.event("snapshot")
            yield types.SimpleNamespace(manifest=lambda: b"{}")
            self.event("snapshot-final")

        @contextlib.contextmanager
        def capture(*args):
            self.event("isolated-verify")
            try:
                yield ("private", "final", "name")
            finally:
                self.event("staging-close")

        self.controller.inventory = inventory
        self.storage.capture = capture
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.object(self.backup, "publication_fence", side_effect=fence))
        stack.enter_context(mock.patch.object(self.backup.files, "database_references",
                                             side_effect=lambda *a: copy.deepcopy(self.pending)))
        stack.enter_context(mock.patch.object(self.backup.ops, "verify_api", return_value="api"))
        stack.enter_context(mock.patch.object(self.backup.ops, "snapshot_equal", return_value=True))
        stack.enter_context(mock.patch.object(self.backup.runtime, "resume_after_backup",
                                             side_effect=lambda *a: self.event("resume", {})))
        stack.enter_context(mock.patch.object(self.backup.runtime, "verify_running", return_value={}))
        self.native = stack.enter_context(mock.patch.object(self.backup, "reverify_once"))

    def event(self, name, result=None):
        self.events.append(name)
        if name == self.failure:
            raise RuntimeError("INJECTED_BACKUP_FAILURE")
        return copy.deepcopy(result)

    def test_verified_snapshot_publishes_only_after_final_source_checks_then_enables_last(self):
        self.assertEqual(self.controller.backup(), "VERIFIED_AND_RESUMED")
        self.assertEqual(self.events, ["quiesce", "fence", "snapshot", "audit", "isolated-verify",
            "audit", "snapshot-final", "fence-close", "publish", "prune", "staging-close",
            "resume", "db:enable", "metrics"])

    def test_initially_disabled_backup_does_not_start_any_process(self):
        self.controller.quiesce.return_value = ({}, False, None)
        self.controller.quiesce.side_effect = None
        self.assertEqual(self.controller.backup(), "VERIFIED_DISABLED")
        self.assertNotIn("resume", self.events)
        self.assertNotIn("db:enable", self.events)

    def test_orphan_snapshot_can_be_backed_up_but_cannot_resume(self):
        for key in self.pending:
            with self.subTest(key=key):
                self.pending = {"extra_admissions": [], "extra_frontiers": []}
                self.pending[key] = ["sha256:" + "a" * 64]
                self.events.clear()
                self.assertEqual(self.controller.backup(), "VERIFIED_DISABLED")
                self.assertIn("publish", self.events)
                self.assertNotIn("resume", self.events)

    def test_capture_and_source_final_failures_never_publish_or_resume(self):
        for stage in ("quiesce", "audit", "isolated-verify", "snapshot-final", "fence-close"):
            with self.subTest(stage=stage):
                self.failure, self.events = stage, []
                with self.assertRaises(RuntimeError):
                    self.controller.backup()
                self.assertEqual(self.events[-1], "off")
                self.assertNotIn("publish", self.events)
                self.assertNotIn("resume", self.events)

    def test_database_change_between_capture_and_final_audit_keeps_off(self):
        self.controller.audit.side_effect = [{"admissions": []}, {"admissions": [], "changed": True}]
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            self.controller.backup()
        self.assertEqual(self.events[-1], "off")
        self.assertNotIn("publish", self.events)

    def test_retention_resume_enable_or_metrics_failure_never_leaves_an_accepted_on_state(self):
        for stage in ("prune", "resume", "db:enable", "metrics"):
            with self.subTest(stage=stage):
                self.failure, self.events = stage, []
                with self.assertRaises(RuntimeError):
                    self.controller.backup()
                self.assertEqual(self.events[-1], "off")

    def test_original_reservation_repair_and_two_snapshots_do_not_enable(self):
        self.assertEqual(self.controller.reconcile(), "RECONCILED_DISABLED")
        self.assertLess(self.events.index("repair"), self.events.index("audit"))
        self.assertEqual(self.events.count("snapshot-final"), 2)
        self.native.assert_not_called()
        self.assertNotIn("resume", self.events)
        self.assertNotIn("db:enable", self.events)

    def test_native_success_without_actual_reconciliation_remains_pending(self):
        self.pending["extra_admissions"] = ["sha256:" + "a" * 64]
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            self.controller.reconcile()
        self.native.assert_called_once()
        self.assertEqual(self.events[-1], "off")

    def test_original_orphan_identity_must_match_the_native_post_state(self):
        key = "sha256:" + "a" * 64
        self.pending["extra_admissions"] = [key]
        def native(*args):
            self.pending["extra_admissions"] = []
            self.database = {"admissions": [{"admission_sha256": key}]}
        self.native.side_effect = native
        self.assertEqual(self.controller.reconcile(), "RECONCILED_DISABLED")
        self.assertNotIn("db:enable", self.events)

    def test_native_cannot_substitute_a_new_identity(self):
        self.pending["extra_admissions"] = ["sha256:" + "a" * 64]
        def native(*args):
            self.pending["extra_admissions"] = []
            self.database = {"admissions": [{"admission_sha256": "sha256:" + "b" * 64}]}
        self.native.side_effect = native
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            self.controller.reconcile()
        self.assertEqual(self.events[-1], "off")

    def test_frontier_only_residue_cannot_trigger_a_new_candidate_admission(self):
        self.pending["extra_frontiers"] = ["sha256:" + "a" * 64]
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            self.controller.reconcile()
        self.native.assert_not_called()
        self.assertEqual(self.events[-1], "off")


class PreactivationBackupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        BackupControllerOrderingTests.setUpClass()
        cls.backup = BackupControllerOrderingTests.backup

    def setUp(self):
        self.config = json.loads((ROOT / "tests/fixtures/owner-beta-daily-install/config.json").read_bytes())
        self.config["first_auto_session"] = "2026-10-22"
        self.dates = ("2026-10-21", "2026-10-22")
        self.database = {
            "schema": "lagrange-daily-backup-db-v1",
            "control": {"owner_user_id": self.config["owner"],
                        "policy_sha256": self.config["policy_sha256"],
                        "activation_epoch": 0, "first_auto_session": self.dates[0],
                        "trigger_version": "owner-beta-daily-trigger-v1", "enabled": False},
            "tables": [{"name": name, "row_count": int(name == "owner_beta_daily_control"),
                        "sha256": "sha256:" + "a" * 64}
                       for name in sorted(files.AUDIT_TABLES)],
            "run_count": 0, "admissions": [], "verified_frontiers": [],
        }

    def test_plan_requires_explicit_date_and_stopped_source_pins(self):
        base = ["--operation", "preactivation-backup", "--mode", "plan", "--install-root", "/not-read"]
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.backup.main(base), 1)
        args = base + ["--expected-db-first-session", self.dates[0],
            "--expected-config-first-session", self.dates[1],
            "--stopped-worker-from-commit", "b" * 40]
        with mock.patch.object(self.backup.install, "require_root") as root, \
             mock.patch.object(self.backup.runtime, "Docker") as docker, \
             contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(self.backup.main(args), 0)
        self.assertIn("PREACTIVATION_BACKUP_PLAN", out.getvalue())
        root.assert_not_called()
        docker.assert_not_called()

    def test_stopped_legacy_cohort_is_observed_without_mutation_but_running_is_rejected(self):
        BackupResumeTests.setUpClass()
        fixture = BackupResumeTests.fixture
        binding = fixture.binding()
        docker = fixture.FakeDocker(binding)
        for value in docker.values.values():
            value["State"].update(Running=False, Restarting=False, Paused=False,
                                  OOMKilled=False, Error="", Status="exited", ExitCode=0)
            value["HostConfig"]["RestartPolicy"] = {"Name": "no", "MaximumRetryCount": 0}
        worker = docker.values["owner-beta-runner"]
        worker["Config"]["Env"] = [e for e in worker["Config"]["Env"]
                                     if not e.startswith("PRICE_BETA_DAILY_MODE=")]
        worker["Config"]["Env"].append("PRICE_BETA_DAILY_MODE=disabled")
        operation = types.SimpleNamespace(docker=docker, ownership=binding)
        cohort = self.backup.preactivation_stopped_cohort(operation)
        self.assertEqual(set(cohort), set(self.backup.runtime.SERVICES))
        worker["State"].update(Running=True, Status="running")
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            self.backup.preactivation_stopped_cohort(operation)
        self.assertFalse(any(args[0] in {"start", "stop", "kill", "update", "rm"}
                             for args in docker.calls))

    def test_dates_are_preserved_as_separate_binding(self):
        before = copy.deepcopy((self.database, self.config))
        result = self.backup.preactivation_date_binding(self.database, self.config, self.dates)
        self.assertEqual(result, {"schema": "lagrange-preactivation-date-binding-v1",
                                 "database_first_auto_session": self.dates[0],
                                 "configured_first_auto_session": self.dates[1]})
        self.assertEqual((self.database, self.config), before)
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            self.backup.bound_database(self.database, self.config)

    def test_activation_history_or_unrelated_mismatch_is_rejected(self):
        changes = [
            lambda d: d["control"].update(enabled=True),
            lambda d: d["control"].update(activation_epoch=1),
            lambda d: d["control"].update(activation_epoch=False),
            lambda d: d["control"].update(owner_user_id="00000000-0000-4000-8000-000000000002"),
            lambda d: d["control"].update(policy_sha256="sha256:" + "f" * 64),
            lambda d: d["control"].update(trigger_version="other"),
            lambda d: d["control"].update(first_auto_session="2026-10-20"),
            lambda d: d.update(run_count=1),
            lambda d: d.update(run_count=False),
            lambda d: d.update(admissions=[{}]),
            lambda d: d.update(verified_frontiers=["sha256:" + "a" * 64]),
            lambda d: d["tables"].pop(),
            lambda d: d["tables"].append(copy.deepcopy(d["tables"][0])),
            lambda d: next(t for t in d["tables"] if t["name"] ==
                           "owner_beta_daily_source_events").update(row_count=1),
        ]
        for change in changes:
            with self.subTest(change=changes.index(change)):
                value = copy.deepcopy(self.database)
                change(value)
                with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
                    self.backup.preactivation_date_binding(value, self.config, self.dates)
        for dates in (("2026-02-30", self.dates[1]), self.dates[::-1],
                      (self.dates[0], self.dates[0]), (self.dates[0], "2026-10-23")):
            with self.subTest(dates=dates), self.assertRaises(self.backup.runtime.RuntimeErrorCode):
                self.backup.preactivation_date_binding(self.database, self.config, dates)

    def test_capture_never_writes_control_or_resumes_and_rechecks_cohort(self):
        module, events = self.backup, []
        operation = mock.Mock()
        operation.target.values = {}
        operation.database.backup_audit.return_value = self.database
        storage = mock.Mock()
        storage.sets.return_value = [{"size": 100}]
        storage.values = {"MAX_TOTAL_BYTES": 1000}
        controller = module.PreactivationController(operation, mock.Mock(), self.config,
            storage, "/unused", expected_dates=self.dates)
        cohort = {"owner-beta-runner": ("a" * 64, "created", "started", 0)}
        @contextlib.contextmanager
        def inventory():
            yield types.SimpleNamespace(manifest=lambda: b"{}")
        @contextlib.contextmanager
        def capture(*args):
            events.append("verified")
            yield ("source", "final", "name")
        controller.inventory = inventory
        storage.capture = capture
        storage.publish.side_effect = lambda *args: events.append("published")
        with mock.patch.object(module, "preactivation_stopped_cohort", return_value=cohort) as observe, \
             mock.patch.object(module, "preactivation_schema"), \
             mock.patch.object(module, "publication_fence", return_value=contextlib.nullcontext()), \
             mock.patch.object(module.files, "database_references", return_value={
                 "extra_admissions": [], "extra_frontiers": []}):
            self.assertEqual(controller.backup(), "PREACTIVATION_VERIFIED_DISABLED")
            self.assertGreaterEqual(observe.call_count, 3)
        self.assertEqual(events, ["verified", "published"])
        operation.database.control.assert_not_called()
        operation.disable.assert_not_called()
        operation.cleanup_target.assert_not_called()
        storage.prune.assert_not_called()

    def test_capture_failure_preserves_primary_and_never_repairs_source(self):
        module = self.backup
        operation, storage = mock.Mock(), mock.Mock()
        operation.target.values = {}
        operation.database.backup_audit.return_value = self.database
        controller = module.PreactivationController(operation, mock.Mock(), self.config,
            storage, "/unused", expected_dates=self.dates)
        controller.inventory = mock.Mock(side_effect=RuntimeError("capture failed"))
        with mock.patch.object(module, "preactivation_stopped_cohort", return_value={}), \
             mock.patch.object(module, "preactivation_schema"), \
             mock.patch.object(module, "publication_fence", return_value=contextlib.nullcontext()):
            with self.assertRaisesRegex(RuntimeError, "capture failed"):
                controller.backup()
        storage.publish.assert_not_called()
        operation.database.control.assert_not_called()
        operation.cleanup_target.assert_not_called()

    def test_changed_cohort_prevents_publication(self):
        module = self.backup
        operation, storage = mock.Mock(), mock.Mock()
        operation.target.values = {}
        operation.database.backup_audit.return_value = self.database
        controller = module.PreactivationController(operation, mock.Mock(), self.config,
            storage, "/unused", expected_dates=self.dates)
        with mock.patch.object(module, "preactivation_stopped_cohort", side_effect=[{}, {"new": 1}]), \
             mock.patch.object(module, "preactivation_schema"), \
             mock.patch.object(module, "publication_fence", return_value=contextlib.nullcontext()):
            with self.assertRaises(module.runtime.RuntimeErrorCode):
                controller.backup()
        storage.publish.assert_not_called()
        operation.database.control.assert_not_called()


class PreactivationArchiveTests(unittest.TestCase):
    put = DailyBackupFilesTests.put

    @classmethod
    def setUpClass(cls):
        BackupControllerOrderingTests.setUpClass()
        cls.backup = BackupControllerOrderingTests.backup

    def setUp(self):
        DailyBackupFilesTests.setUp(self)
        PreactivationBackupTests.setUp(self)
        shutil.rmtree(self.directory / "daily/admitted/hash")
        config = self.backup.install.canonical(self.config)
        self.put("config/config.json", config).chmod(0o440)
        self.put("config/policy.json", (ROOT /
            "configs/evidence/owner-beta-daily-price-policy-v1.json").read_bytes()).chmod(0o440)
        output = self.directory / "checkpoints"
        output.mkdir(mode=0o700)
        key = self.directory / "fixture-key"
        key.write_text(os.urandom(32).hex())
        key.chmod(0o600)
        self.values = {"BACKUP_ROOT": str(output), "MAX_TOTAL_BYTES": 4 * 1024 * 1024,
                       "MIN_FREE_BYTES": 1024, "MIN_KEEP": 1, "RETENTION_DAYS": 3650,
                       "KEY_FILE": str(key)}
        self.binding = types.SimpleNamespace(config_sha256="sha256:" + hashlib.sha256(config).hexdigest())
        self.context = types.SimpleNamespace(commit=self.config["code_commit"])
        self.storage = self.backup.PreactivationStorage(self.values, mock.Mock(), self.context,
            self.binding, config=self.config, expected_dates=self.dates)
        def dump(path):
            path.write_bytes(b"complete disposable PostgreSQL dump fixture")
            path.chmod(0o600)
        def restore(path, directory):
            self.assertEqual(path.read_bytes(), b"complete disposable PostgreSQL dump fixture")
            return copy.deepcopy(self.database)
        self.storage.dump = dump
        self.storage.restore_database = mock.Mock(side_effect=restore)

    def capture(self):
        with contextlib.ExitStack() as staging:
            with files.Snapshot(self.roots, self.limits) as snapshot:
                source, final, name = staging.enter_context(self.storage.capture(snapshot, self.database))
            self.storage.publish(source, final, name)
        return final

    def test_real_encryption_archive_restore_keeps_both_dates_and_distinct_format(self):
        final = self.capture()
        self.assertTrue(final.name.startswith("backup-preactivation-"))
        self.assertEqual((final / "COMPLETE").read_bytes(),
                         self.backup.PREACTIVATION_FORMAT.encode() + b"\n")
        self.assertEqual(self.storage.verify(final), {"extra_admissions": [], "extra_frontiers": []})
        self.assertGreaterEqual(self.storage.restore_database.call_count, 2)
        state_path = self.directory / "decoded-state.json"
        self.storage.crypt(final / "state.json.enc", state_path, decrypt=True)
        state = json.loads(state_path.read_bytes())
        self.assertEqual(state["date_binding"]["database_first_auto_session"], self.dates[0])
        self.assertEqual(state["date_binding"]["configured_first_auto_session"], self.dates[1])
        self.assertEqual(state["database"]["control"]["first_auto_session"], self.dates[0])
        self.assertEqual(self.config["first_auto_session"], self.dates[1])
        self.assertTrue(self.storage.sets()[0]["preactivation"])
        self.assertFalse(self.storage.sets()[0]["daily"])
        normal = self.backup.Storage(self.values, mock.Mock(), self.context, self.binding)
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            normal.verify(final)

    def test_restored_config_date_drift_is_rejected(self):
        restored = self.directory / "restored-config"
        (restored / "config").mkdir(parents=True, mode=0o750)
        raw = self.backup.install.canonical(self.config)
        p = restored / "config/config.json"
        p.write_bytes(raw)
        os.chown(p, 0, 10001)
        p.chmod(0o440)
        state = self.storage.backup_state(self.database, "sha256:" + "a" * 64)
        self.storage.check_restored_binding(restored, state)
        changed = copy.deepcopy(self.config)
        changed["first_auto_session"] = "2026-10-23"
        p.write_bytes(self.backup.install.canonical(changed))
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            self.storage.check_restored_binding(restored, state)


class InactiveSimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        PreactivationBackupTests.setUpClass()
        cls.backup = PreactivationBackupTests.backup
        spec = importlib.util.spec_from_file_location("inactive_simulation_fixture",
            ROOT / "scripts/ops/test_owner_beta_simulation_backup.py")
        cls.fixture = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.fixture
        spec.loader.exec_module(cls.fixture)

    def setUp(self):
        PreactivationBackupTests.setUp(self)
        self.sim_binding, _ = self.fixture.evidence_fixture()
        self.config["code_commit"] = self.sim_binding.commit
        raw = self.backup.install.canonical(self.config)
        self.config_hash = "sha256:" + hashlib.sha256(raw).hexdigest()
        self.storage = object.__new__(self.backup.InactiveDailySimulationStorage)
        self.storage.daily_config = self.config
        self.storage.daily_config_sha256 = self.config_hash
        self.storage.expected_dates = self.dates
        self.storage.context = types.SimpleNamespace(commit=self.sim_binding.commit)
        self.storage.simulation_binding = self.sim_binding
        cfg = self.backup.simulation.release.validate_config(self.sim_binding.config_data, self.sim_binding.commit)
        self.regular = {"schema": "lagrange-simulation-backup-state-v1", "profile": "daily-simulation",
            "application_commit": self.sim_binding.commit, "tool_commit": "b" * 40,
            "tool_manifest_sha256": "sha256:" + "b" * 64, "manifest_sha256": cfg["manifest_sha256"],
            "config_sha256": self.sim_binding.config_sha256, "receipt_sha256": self.sim_binding.receipt_sha256,
            "database_sha256": "sha256:" + "c" * 64, "daily_database": self.database,
            "files_sha256": "sha256:" + "d" * 64}

    def test_state_keeps_full_simulation_identity_and_both_dates_distinct(self):
        state = self.storage.augment_simulation_state(self.regular)
        self.assertTrue(self.storage.check_simulation_state(state))
        self.assertEqual(state["database_sha256"], self.regular["database_sha256"])
        self.assertEqual(state["date_binding"]["database_first_auto_session"], self.dates[0])
        self.assertEqual(state["date_binding"]["configured_first_auto_session"], self.dates[1])
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            self.backup.validate_simulation_state(state, self.sim_binding, self.sim_binding.commit)
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            self.backup.bound_database(self.database, self.config)

    def test_state_rejects_history_activation_partial_and_wrong_identity(self):
        state = self.storage.augment_simulation_state(self.regular)
        for key, value in (("profile", "simulation"), ("daily_config_sha256", "sha256:" + "f" * 64),
                           ("config_sha256", "sha256:" + "e" * 64), ("receipt_sha256", "bad"),
                           ("date_binding", {}), ("unexpected", True)):
            with self.subTest(key=key):
                changed = copy.deepcopy(state);changed[key] = value
                with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
                    self.storage.check_simulation_state(changed)
        for field, value in (("enabled", True), ("activation_epoch", 1), ("first_auto_session", "2026-10-22")):
            changed = copy.deepcopy(state);changed["daily_database"]["control"][field] = value
            with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
                self.storage.check_simulation_state(changed)
        changed = copy.deepcopy(state);changed["daily_database"]["run_count"] = 1
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            self.storage.check_simulation_state(changed)

    def test_restored_config_preserves_its_original_bytes_and_date(self):
        state = self.storage.augment_simulation_state(self.regular)
        with tempfile.TemporaryDirectory(prefix="inactive-simulation-", dir="/var/lib") as td:
            root = Path(td);(root / "config").mkdir(mode=0o750)
            target = root / "config/config.json";target.write_bytes(self.backup.install.canonical(self.config))
            os.chown(target, 0, 10001);target.chmod(0o440)
            self.storage.check_restored_binding(root, state)
            target.write_bytes(self.backup.install.canonical(dict(self.config, first_auto_session="2026-10-23")))
            with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
                self.storage.check_restored_binding(root, state)

    def test_separate_tool_requires_all_other_controller_dependencies_to_match(self):
        b = self.backup
        package = types.SimpleNamespace(REQUIRED={"scripts/ops/lib/owner-beta-daily-backup.py",
            "scripts/ops/lib/owner-beta-simulation-operations.py", "scripts/ops/lib/owner-beta-daily-backup-files.py"},
            MAX_FILE=100)
        context = types.SimpleNamespace(release="/immutable/application")
        def read(path, **kwargs):
            self.assertNotEqual(Path(path).name, "owner-beta-daily-backup.py")
            return b"verified source"
        with mock.patch.object(b, "local", return_value=package), \
             mock.patch.object(b.install, "read_root_file", side_effect=read) as reader:
            b.inactive_simulation_tool(context, "/immutable/tool")
            self.assertEqual(reader.call_count, 4)
        def changed(path, **kwargs):
            return b"changed" if path.startswith("/immutable/tool/") else b"verified source"
        with mock.patch.object(b, "local", return_value=package), \
             mock.patch.object(b.install, "read_root_file", side_effect=changed):
            with self.assertRaisesRegex(b.runtime.RuntimeErrorCode, "TOOL_DEPENDENCY"):
                b.inactive_simulation_tool(context, "/immutable/tool")

    def test_explicit_plan_requires_date_and_worker_pins_without_execution(self):
        for action in ("inactive-simulation-backup", "inactive-simulation-verify"):
            args = ["--operation", action, "--mode", "plan", "--install-root", "/not-read"]
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.backup.main(args), 1)
            args += ["--expected-db-first-session", self.dates[0], "--expected-config-first-session", self.dates[1],
                     "--stopped-worker-from-commit", "b" * 40]
            with mock.patch.object(self.backup.runtime, "Docker") as docker, \
                 contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(self.backup.main(args), 0)
            docker.assert_not_called()
            self.assertIn("full R4 history", out.getvalue())

    def test_tool_allows_only_the_exact_pinned_host_compose_repair(self):
        b = self.backup
        name = "scripts/ops/lib/owner-beta-simulation-operations.py"
        package = types.SimpleNamespace(REQUIRED={name}, MAX_FILE=4096)
        context = types.SimpleNamespace(release="/immutable/application")
        original = b'prefix "--profile", "owner-beta-simulation", "create"] suffix'
        repaired = original.replace(b'"create"]', b'"up", "--no-start"]')
        pairs = {(hashlib.sha256(original).hexdigest(), hashlib.sha256(repaired).hexdigest())}
        for candidate, accepted in ((repaired, True), (repaired + b"changed", False),
                                    (repaired.replace(b"--no-start", b"--detach"), False)):
            with self.subTest(accepted=accepted), \
                 mock.patch.object(b, "local", return_value=package), \
                 mock.patch.object(b, "SIMULATION_HOST_CONTROLLER_COMPATIBILITY", pairs), \
                 mock.patch.object(b.install, "read_root_file", side_effect=(original, candidate)):
                if accepted:
                    b.inactive_simulation_tool(context, "/immutable/tool")
                else:
                    with self.assertRaisesRegex(b.runtime.RuntimeErrorCode, "TOOL_DEPENDENCY"):
                        b.inactive_simulation_tool(context, "/immutable/tool")

    def test_new_controller_requires_the_same_bytes_on_both_sides(self):
        b = self.backup
        name = "scripts/ops/lib/owner-beta-simulation-operations.py"
        actual = (ROOT / name).read_bytes()
        package = types.SimpleNamespace(REQUIRED={name}, MAX_FILE=len(actual) + 1)
        context = types.SimpleNamespace(release="/immutable/application")
        digest = hashlib.sha256(actual).hexdigest()
        self.assertFalse(any(digest in pair for pair in b.SIMULATION_HOST_CONTROLLER_COMPATIBILITY))
        with mock.patch.object(b, "local", return_value=package), \
                mock.patch.object(b.install, "read_root_file", side_effect=(actual, actual)):
            b.inactive_simulation_tool(context, "/immutable/tool")
        with mock.patch.object(b, "local", return_value=package), \
                mock.patch.object(b.install, "read_root_file", side_effect=(actual, actual + b"\n")):
            with self.assertRaisesRegex(b.runtime.RuntimeErrorCode, "TOOL_DEPENDENCY"):
                b.inactive_simulation_tool(context, "/immutable/tool")

    def exercise_capture(self, fail=False, journal_fail=False):
        b = self.backup
        binding = types.SimpleNamespace(config_sha256=self.config_hash)
        operation = types.SimpleNamespace(required=True, binding=self.sim_binding, source_release="/release",
            target_release="/release", install_root="/install", project="synthetic", values={})
        context = types.SimpleNamespace(release="/release", commit=self.sim_binding.commit,
            values={}, images={"api-server": "image"})
        database = mock.Mock();database.backup_audit.return_value = copy.deepcopy(self.database)
        storage = mock.Mock();storage.values = {"MAX_TOTAL_BYTES": 10000}
        storage.sets.side_effect = [[], [{"inactive_simulation": True, "size": 10}]]
        @contextlib.contextmanager
        def capture(*args):
            if fail:
                raise self.backup.runtime.RuntimeErrorCode("DAILY_BACKUP_FIXTURE_CAPTURE")
            yield Path("/source"), Path("/final"), "set"
        storage.capture_simulation.side_effect = capture
        snapshot = mock.Mock();snapshot.manifest.return_value = b'{}'
        worker = types.SimpleNamespace(running=False, generation=None)
        record = {"phase": "fencing", "api_generation": ["a" * 64, "created", "started", 0],
                  "worker_generation": None}
        prepared = dict(record, phase="prepared")
        journal, events = [], []
        def write(root, name, value, **kwargs):
            events.append(value["phase"])
            if journal_fail:
                raise b.runtime.RuntimeErrorCode("PREACTIVATION_FIXTURE_JOURNAL")
            journal.append(copy.deepcopy(value))
        def drain(*args):
            self.assertEqual(events, ["fencing"])
            events.append("drain")
            return prepared
        with contextlib.ExitStack() as stack:
            for owner, name, value in ((b, "inactive_simulation_tool", None),
                    (b, "simulation_daily_binding", (binding, self.config)),
                    (b.ops, "read_manifest", {"owner-beta-runner": "sha256:" + "a" * 64}),
                    (b, "preactivation_stopped_cohort", {}), (b, "InactiveDailySimulationStorage", storage),
                    (b, "inactive_simulation_capacity", (1, 10)),
                    (b.simulation, "simulation_audit", "sha256:" + "c" * 64),
                    (b.simulation.runtime, "capture", worker),
                    (b.simulation, "_capture_fencing", (record, worker)),
                    (b.simulation, "_handoff_stopped", None),
                    (b, "publication_fence", contextlib.nullcontext()),
                    (b, "simulation_snapshot", contextlib.nullcontext(snapshot)), (b, "roots", []),
                    (b.files, "database_references", {}), (b.simulation, "verify_fence", None),
                    (b.simulation, "verify_drained", None)):
                stack.enter_context(mock.patch.object(owner, name, return_value=value))
            prepare = stack.enter_context(mock.patch.object(b.simulation, "prepare_transition"))
            stack.enter_context(mock.patch.object(b.simulation, "_pending_write", side_effect=write))
            drainer = stack.enter_context(mock.patch.object(b.simulation, "_retry_fencing", side_effect=drain))
            def run():
                return b.inactive_simulation_run(operation, context, database, mock.Mock(), mock.Mock(),
                    {"BACKUP_ROOT": "/backup", "METRICS_FILE": "/backup/metrics", "DATA_ROOT": "/data"},
                    tool_commit="b" * 40, tool_hash=None, verifier_root=None,
                    action="inactive-simulation-backup", expected_dates=self.dates, stopped_worker_commit="b" * 40)
            if fail or journal_fail:
                with self.assertRaisesRegex(b.runtime.RuntimeErrorCode,
                                            "FIXTURE_JOURNAL" if journal_fail else "FIXTURE_CAPTURE"):
                    run()
            else:
                self.assertEqual(run(), "INACTIVE_SIMULATION_VERIFIED_DISABLED")
            prepare.assert_not_called()
            if journal_fail:
                drainer.assert_not_called()
                self.assertEqual(journal, [])
            else:
                self.assertEqual(events, ["fencing", "drain", "switched"])
                self.assertEqual(journal[-1], dict(prepared, phase="switched"))
        database.control.assert_not_called()
        if fail or journal_fail:
            storage.publish.assert_not_called()
        else:
            storage.publish.assert_called_once_with(Path("/source"), Path("/final"), "set")
        storage.prune.assert_not_called()

    def test_actual_capture_orchestration_never_changes_or_resumes_daily(self):
        self.exercise_capture()

    def test_capture_failure_keeps_services_off_without_publication_or_daily_repair(self):
        self.exercise_capture(fail=True)

    def test_missing_protected_journal_prevents_any_drain(self):
        self.exercise_capture(journal_fail=True)

    def test_distinct_format_publish_and_inventory_are_not_normal_daily_or_simulation(self):
        with tempfile.TemporaryDirectory(prefix="inactive-set-", dir="/var/lib") as td:
            self.storage.root = td
            source = Path(td) / "staged";source.mkdir(mode=0o700)
            for member in (*self.backup.MEMBERS, "metadata.json"):
                path = source / member;path.write_bytes(b"inventory fixture");path.chmod(0o600)
            name = "backup-inactive-simulation-20261029T020000Z-" + self.sim_binding.commit
            final = Path(td) / name
            self.storage.publish(source, final, name)
            self.assertEqual((final / "COMPLETE").read_bytes(), self.backup.INACTIVE_SIMULATION_FORMAT.encode()+b"\n")
            entry, = self.storage.sets()
            self.assertTrue(entry["inactive_simulation"])
            self.assertFalse(entry["daily"])
            self.assertFalse(entry["simulation"])
            self.assertEqual(os.readlink(Path(td) / "latest"), name)


class DailyBackupRoutingTests(unittest.TestCase):
    def setUp(self):
        if os.geteuid() != 0 or sys.platform != "linux":
            self.fail("actual root Linux fixture required")
        self.directory = Path(tempfile.mkdtemp(prefix="lagrange-backup-routing-", dir="/var/lib"))
        self.addCleanup(shutil.rmtree, self.directory)
        self.commit = "a" * 40
        self.install = self.directory / "install"
        self.release = self.install / "releases" / self.commit
        self.lib = self.release / "scripts/ops/lib"
        self.lib.mkdir(parents=True)
        shutil.copyfile(ROOT / "scripts/ops/compose-release.sh", self.lib.parent / "compose-release.sh")
        (self.lib.parent / "compose-release.sh").chmod(0o755)
        for name in ("dotenv.sh", "kis-read-compose.sh"):
            shutil.copyfile(ROOT / "scripts/ops/lib" / name, self.lib / name)
        (self.lib / "owner-beta-daily-backup.py").write_text(
            "import sys\nprint('FIXTURE_BACKUP_ARGS:' + '|'.join(sys.argv[1:]))\n")
        # The routing fixture isolates the shell dispatch; controller identity
        # and manifest rejection are exercised by the operations source tests.
        verifier = self.lib / "owner-beta-simulation-operations.py"
        verifier.write_text("import sys\nsys.exit(0 if sys.argv[1] == 'verify-backup-tool' else 1)\n")
        verifier.chmod(0o644)
        (self.install / "current").symlink_to("releases/" + self.commit)
        self.data = self.directory / "data"
        (self.data / "owner-beta-daily").mkdir(parents=True)
        self.config = self.directory / "backup.conf"
        values = {"BACKUP_ROOT": str(self.directory / "backups"), "DATA_ROOT": str(self.data),
                  "COMPOSE_FILE": str(self.release / "deploy/compose/compose.yml"),
                  "COMPOSE_ENV_FILE": str(self.release / "deploy/compose/.env"),
                  "COMPOSE_PROJECT": "fixture", "LAGRANGE_CODE_COMMIT": self.commit,
                  "KEY_FILE": str(self.directory / "key"), "LOCK_FILE": str(self.directory / "lock"),
                  "METRICS_FILE": str(self.directory / "metrics"), "MAX_TOTAL_BYTES": "1000000",
                  "MIN_FREE_BYTES": "1000", "RETENTION_DAYS": "7", "MIN_KEEP": "1",
                  "POSTGRES_SERVICE": "postgres", "POSTGRES_IMAGE": "fixture-controller-validates"}
        self.config.write_text("".join(key + "=" + value + "\n" for key, value in values.items()))
        self.config.chmod(0o600)
        self.environment = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8",
                            "PYTHONDONTWRITEBYTECODE": "1", "LAGRANGE_RELEASE_ROOT": str(self.install)}

    def invoke(self, path, *arguments):
        return subprocess.run(["/bin/bash", "--noprofile", "--norc", str(path), *arguments],
            env=self.environment, capture_output=True, timeout=10, check=False)

    def test_explicit_tool_dispatch_preserves_current_application_and_operation(self):
        commit = "b" * 40
        helper = self.install / "maintenance" / commit / "scripts/ops/lib/owner-beta-daily-backup.py"
        helper.parent.mkdir(parents=True)
        helper.write_text("import sys\nprint('FIXTURE_TOOL_ARGS:' + '|'.join(sys.argv[1:]))\n")
        helper.chmod(0o644)
        with self.config.open("a") as stream:
            stream.write("DAILY_BACKUP_TOOL_COMMIT=" + commit + "\n"
                         "DAILY_BACKUP_TOOL_MANIFEST=sha256:" + "c" * 64 + "\n")
        for flag, operation, mode in (("--check", "backup", "preflight"),
                                     ("--run", "backup", "apply"),
                                     ("--verify-latest", "verify", "apply")):
            result = self.invoke(ROOT / "scripts/ops/run-production-backup.sh",
                                 flag, "--config-file", str(self.config))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.decode().strip(), "FIXTURE_TOOL_ARGS:" + "|".join((
                "--operation", operation, "--mode", mode, "--install-root", str(self.install),
                "--application-release", str(self.release), "--config-file", str(self.config))))
        helper.chmod(0o666)
        result = self.invoke(ROOT / "scripts/ops/run-production-backup.sh",
                             "--run", "--config-file", str(self.config))
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(b"FIXTURE_", result.stdout)

    def test_partial_tool_configuration_cannot_fall_back_to_old_controller(self):
        with self.config.open("a") as stream:
            stream.write("DAILY_BACKUP_TOOL_COMMIT=" + "b" * 40 + "\n")
        result = self.invoke(ROOT / "scripts/ops/run-production-backup.sh",
                             "--run", "--config-file", str(self.config))
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(b"FIXTURE_", result.stdout)
        shutil.rmtree(self.data / "owner-beta-daily")
        result = self.invoke(ROOT / "scripts/ops/run-production-backup.sh",
                             "--run", "--config-file", str(self.config))
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(b"PRODUCTION_BACKUP_RUN: PASS", result.stdout)

    def test_existing_timer_modes_route_to_current_release_without_legacy_fallback(self):
        for flag, operation, mode in (("--check", "backup", "preflight"),
                                      ("--run", "backup", "apply"),
                                      ("--verify-latest", "verify", "apply")):
            with self.subTest(flag=flag):
                result = self.invoke(ROOT / "scripts/ops/run-production-backup.sh", flag,
                                     "--config-file", str(self.config))
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout.decode().strip(), "FIXTURE_BACKUP_ARGS:" +
                    "|".join(("--operation", operation, "--mode", mode, "--install-root", str(self.install),
                              "--config-file", str(self.config))))
                self.assertEqual(result.stderr, b"")

    def test_stale_config_or_missing_daily_helper_cannot_enter_legacy_backup(self):
        for failure in ("stale", "helper"):
            with self.subTest(failure=failure):
                if failure == "stale":
                    original = self.config.read_bytes()
                    self.config.write_bytes(original.replace(self.commit.encode(), b"b" * 40))
                else:
                    (self.lib / "owner-beta-daily-backup.py").unlink()
                result = self.invoke(ROOT / "scripts/ops/run-production-backup.sh", "--run",
                                     "--config-file", str(self.config))
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(b"PRODUCTION_BACKUP_CHECK: PASS", result.stdout)
                if failure == "stale":
                    self.config.write_bytes(original)

    def test_reader_floor_prevents_legacy_fallback_even_without_daily_directory(self):
        (self.data / "owner-beta-daily").rmdir()
        (self.install / ".owner-beta-daily-reader-floor").touch(mode=0o600)
        result = self.invoke(ROOT / "scripts/ops/run-production-backup.sh", "--check",
                             "--config-file", str(self.config))
        self.assertEqual(result.returncode, 0)
        self.assertIn(b"FIXTURE_BACKUP_ARGS", result.stdout)

    def test_simulation_only_floor_routes_to_real_controller_entrypoint(self):
        (self.data / "owner-beta-daily").rmdir()
        (self.install / ".owner-beta-simulation-reader-floor").touch(mode=0o600)
        result = self.invoke(ROOT / "scripts/ops/run-production-backup.sh", "--run",
                             "--config-file", str(self.config))
        self.assertEqual(result.returncode, 0)
        self.assertIn(b"FIXTURE_BACKUP_ARGS:--operation|backup|--mode|apply", result.stdout)
        self.assertNotIn(b"PRODUCTION_BACKUP_RUN: PASS", result.stdout)

    def test_daily_backup_rejects_other_scope_from_commit_and_mixed_operation(self):
        wrapper = self.lib.parent / "compose-release.sh"
        for arguments in (("--scope", "backfill", "--daily-backup"),
                          ("--daily-backup", "--daily-from-commit", self.commit),
                          ("--daily-backup", "--daily-enable"),
                          ("--backup-config", str(self.config)),
                          ("--daily-reconcile", "--refresh-intraday")):
            with self.subTest(arguments=arguments):
                result = self.invoke(wrapper, *arguments)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(b"FIXTURE_BACKUP_ARGS", result.stdout)


class DailyBackupRetentionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Import the controller without invoking any production entrypoint.
        BackupControllerOrderingTests.setUpClass()
        cls.backup = BackupControllerOrderingTests.backup

    def setUp(self):
        if os.geteuid() != 0 or sys.platform != "linux":
            self.fail("actual root Linux fixture required")
        self.directory = Path(tempfile.mkdtemp(prefix="lagrange-backup-retention-", dir="/var/lib"))
        self.addCleanup(shutil.rmtree, self.directory)
        self.values = {"BACKUP_ROOT": str(self.directory), "MAX_TOTAL_BYTES": 1048576,
                       "MIN_FREE_BYTES": 1024, "MIN_KEEP": 1, "RETENTION_DAYS": 1}
        self.storage = self.backup.Storage(self.values, mock.Mock(),
                                          types.SimpleNamespace(commit="a" * 40), mock.Mock())

    def make_set(self, day, *, daily):
        name = "backup-" + ("daily-" if daily else "") + f"200001{day:02d}T000000Z-" + "a" * 40
        path = self.directory / name
        path.mkdir(mode=0o700)
        names = {*self.backup.MEMBERS, "metadata.json", "COMPLETE"} if daily else {
            "postgres.dump.enc", "raw.tar.enc", "curated.tar.enc", "manifest.sha256",
            "metadata", "VERIFIED", "COMPLETE"}
        for name in names:
            (path / name).write_bytes(b"fixture-only")
            (path / name).chmod(0o600)
        (path / "COMPLETE").write_bytes((self.backup.FORMAT if daily else
            "LAGRANGE_PRODUCTION_BACKUP_V1").encode() + b"\n")
        if not daily:
            (path / "VERIFIED").write_bytes(b"2000-01-01T00:00:00Z\n")
        return path

    def test_retention_keeps_newest_verified_set_across_both_formats(self):
        old = self.make_set(1, daily=False)
        new = self.make_set(2, daily=True)
        (self.directory / "latest").symlink_to(new.name)
        count, total = self.storage.prune()
        self.assertEqual(count, 1)
        self.assertGreater(total, 0)
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())
        self.assertEqual((self.directory / "latest").resolve(), new)

    def test_minimum_keep_over_disk_cap_fails_without_deleting_retained_set(self):
        path = self.make_set(1, daily=True)
        self.values["MAX_TOTAL_BYTES"] = 1
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            self.storage.prune()
        self.assertTrue(path.exists())

    def test_unexpected_or_linked_members_are_never_pruned_recursively(self):
        old = self.make_set(1, daily=False)
        newest = self.make_set(2, daily=True)
        external = self.directory / "external-sentinel"
        external.write_bytes(b"keep")
        (old / "unexpected").symlink_to(external)
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            self.storage.prune()
        self.assertTrue(old.exists() and newest.exists())
        self.assertEqual(external.read_bytes(), b"keep")

    def test_unverified_legacy_set_blocks_deletion_and_is_preserved(self):
        old = self.make_set(1, daily=False)
        self.make_set(2, daily=True)
        (old / "VERIFIED").unlink()
        with self.assertRaises(self.backup.runtime.RuntimeErrorCode):
            self.storage.prune()
        self.assertTrue(old.exists())


class ReconcileSecretTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "daily_reconcile_secret_tested", ROOT / "scripts/ops/lib/owner-beta-daily-backup.py")
        cls.backup = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.backup
        spec.loader.exec_module(cls.backup)

    def setUp(self):
        if os.geteuid() != 0 or sys.platform != "linux":
            self.fail("actual root Linux fixture required")
        self.root = Path(tempfile.mkdtemp(prefix="lagrange-daily-secret-", dir="/var/lib"))
        self.addCleanup(shutil.rmtree, self.root)
        service = self.root / "owner-beta-daily-admitter"
        service.mkdir(mode=0o750)
        os.chown(service, 10003, 10003)
        self.secret = service / "db_daily_input_admitter_password"
        self.secret.write_bytes(b"synthetic-reconcile-secret")
        os.chown(self.secret, 10003, 10003)
        self.secret.chmod(0o440)
        self.binding = types.SimpleNamespace(secret_root=str(self.root), project="synthetic-reconcile",
            image_id="sha256:" + "a" * 64, commit="b" * 40,
            mounts=mock.Mock(side_effect=RuntimeError("TEST_NATIVE_BOUNDARY")))
        self.docker = mock.Mock()
        self.docker.object.return_value = {"Config": {"Env": []}}
        self.docker.call.return_value = ""

    def preflight(self):
        # Only Docker discovery is replaced. The production directory/file
        # reader and its real UID/GID/mode/link/ACL checks are unmodified.
        with mock.patch.object(self.backup.runtime, "image_owned"), \
                mock.patch.object(self.backup.ops, "internal_network", return_value={"Id": "c" * 64}):
            self.backup.reverify_once(self.docker, self.binding, {})

    def test_canonical_0440_serving_secret_passes_unmocked_preflight(self):
        with self.assertRaisesRegex(RuntimeError, "^TEST_NATIVE_BOUNDARY$"):
            self.preflight()
        self.binding.mounts.assert_called_once()
        self.assertTrue(all(call.args[0][0] == "ps" for call in self.docker.call.call_args_list))

    def test_secret_owner_mode_and_links_remain_rejected(self):
        for uid, gid, mode in ((10003, 10003, 0o400), (10003, 10003, 0o640),
                               (0, 10003, 0o440), (10003, 0, 0o440)):
            with self.subTest(uid=uid, gid=gid, mode=mode):
                os.chown(self.secret, uid, gid)
                self.secret.chmod(mode)
                with self.assertRaises(self.backup.install.DailyInstallError):
                    self.preflight()
                self.binding.mounts.assert_not_called()
        os.chown(self.secret, 10003, 10003)
        self.secret.chmod(0o440)
        other = self.root / "other"
        os.link(self.secret, other)
        with self.assertRaises(self.backup.install.DailyInstallError):
            self.preflight()
        self.secret.unlink()
        self.secret.symlink_to(other)
        with self.assertRaises(OSError):
            self.preflight()
        self.binding.mounts.assert_not_called()


class BackupToolPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "backup_tool_tested", ROOT / "scripts/ops/lib/production-backup-tool.py")
        cls.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool)

    def setUp(self):
        self.tool.files.require_root()
        self.directory = Path(tempfile.mkdtemp(prefix="lagrange-backup-tool-", dir="/var/lib"))
        self.addCleanup(shutil.rmtree, self.directory)
        self.commit, self.app = "a" * 40, "b" * 40
        self.members = {name: (b"fixed fixture " + name.encode(), 0o644)
                        for name in self.tool.REQUIRED}
        self.package = self.directory / "maintenance" / self.commit

    def publish(self):
        return self.tool.publish(self.members, self.commit, self.app, install_root=self.directory)

    def test_tool_publishes_separately_without_changing_application_or_current(self):
        release = self.directory / "releases" / self.app
        release.mkdir(parents=True)
        sentinel = release / "accepted"
        sentinel.write_bytes(b"accepted immutable application")
        (self.directory / "current").symlink_to("releases/" + self.app)
        before = (sentinel.read_bytes(), sentinel.stat().st_ino)
        pin = self.publish()
        self.assertEqual(self.tool.read_manifest(self.package, self.app,
            install_root=self.directory, expected_hash=pin), pin)
        self.assertEqual((sentinel.read_bytes(), sentinel.stat().st_ino), before)
        self.assertEqual(os.readlink(self.directory / "current"), "releases/" + self.app)

    def test_tool_refuses_existing_and_partial_destination_without_repair(self):
        pin = self.publish()
        with self.assertRaises(FileExistsError):
            self.publish()
        self.assertEqual(self.tool.read_manifest(self.package, self.app,
            install_root=self.directory), pin)
        manifest = self.package / self.tool.MANIFEST
        manifest.unlink()
        with self.assertRaises(FileExistsError):
            self.publish()
        self.assertFalse(manifest.exists())
        self.assertTrue((self.package / next(iter(self.members))).exists())

    def test_tool_rejects_wrong_application_commit_manifest_and_source_bytes(self):
        pin = self.publish()
        for app, expected in ((self.commit, pin), (self.app, "sha256:" + "0" * 64)):
            with self.subTest(app=app, expected=expected), self.assertRaises(ValueError):
                self.tool.read_manifest(self.package, app, install_root=self.directory,
                                        expected_hash=expected)
        (self.package / "deploy/db/daily-backup-verify.sh").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.tool.read_manifest(self.package, self.app, install_root=self.directory)

    def test_tool_rejects_symlink_hardlink_writable_source_and_missing_dependency(self):
        self.publish()
        target = self.package / "deploy/db/daily-backup-verify.sh"
        original = target.read_bytes()
        target.chmod(0o666)
        with self.assertRaises(self.tool.files.DailyInstallError):
            self.tool.read_manifest(self.package, self.app, install_root=self.directory)
        target.chmod(0o644)
        other = self.directory / "other"
        os.link(target, other)
        with self.assertRaises(self.tool.files.DailyInstallError):
            self.tool.read_manifest(self.package, self.app, install_root=self.directory)
        target.unlink()
        target.symlink_to(other)
        with self.assertRaises(OSError):
            self.tool.read_manifest(self.package, self.app, install_root=self.directory)
        target.unlink()
        with self.assertRaises(FileNotFoundError):
            self.tool.read_manifest(self.package, self.app, install_root=self.directory)
        self.assertEqual(other.read_bytes(), original)

    def test_tool_rejects_path_escape_and_incomplete_package_before_any_write(self):
        for member in ("../outside", "/absolute", "scripts/ops/../escape", "deploy/compose/.env"):
            with self.subTest(member=member), self.assertRaises(ValueError):
                self.tool.publish({**self.members, member: (b"unsafe", 0o644)},
                                  self.commit, self.app, install_root=self.directory)
            self.assertFalse(self.package.exists())
        self.members.pop("scripts/ops/lib/owner-beta-daily-backup.py")
        with self.assertRaises(ValueError):
            self.publish()
        self.assertFalse(self.package.exists())

    def test_tool_preflight_binds_application_and_config_without_docker(self):
        pin = self.publish()
        spec = importlib.util.spec_from_file_location(
            "tool_controller_tested", ROOT / "scripts/ops/lib/owner-beta-daily-backup.py")
        backup = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = backup
        spec.loader.exec_module(backup)
        release = str(self.directory / "releases" / self.app)
        binding = types.SimpleNamespace(data_root=str(self.directory / "data"))
        arguments = ["--operation", "backup", "--mode", "preflight",
                     "--install-root", str(self.directory), "--application-release", release]
        for config_pin, expected in ((pin, 0), ("sha256:" + "0" * 64, 1)):
            with self.subTest(config_pin=config_pin), contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.object(backup, "ROOT", str(self.package)))
                # Only application/read-only context dependencies are substituted.
                # Tool ancestry, member bytes and manifest validation remain real.
                current = stack.enter_context(mock.patch.object(backup.ops.policy, "validate_current_release"))
                manifest = stack.enter_context(mock.patch.object(backup.ops, "read_manifest", return_value={}))
                stack.enter_context(mock.patch.object(backup.ops, "project_binding", return_value=("fixture", "absent")))
                stack.enter_context(mock.patch.object(backup.ops, "read_context", return_value=({}, [])))
                stack.enter_context(mock.patch.object(backup.simulation, "_configured", return_value=False))
                stack.enter_context(mock.patch.object(backup.simulation, "_floor_present", return_value=False))
                stack.enter_context(mock.patch.object(backup.ops, "activation_binding",
                    return_value=(binding, {"raw_owner_uid": 10001})))
                stack.enter_context(mock.patch.object(backup.ops, "reject_ambient"))
                stack.enter_context(mock.patch.object(backup, "config_file", return_value={
                    "DAILY_BACKUP_TOOL_COMMIT": self.commit, "DAILY_BACKUP_TOOL_MANIFEST": config_pin,
                    "MAX_TOTAL_BYTES": 1000000}))
                stack.enter_context(mock.patch.object(backup, "paper_capture_release_lock", return_value=contextlib.nullcontext(7)))
                prefix = stack.enter_context(mock.patch.object(backup, "paper_backup_prefix", return_value=None))
                stack.enter_context(mock.patch.object(backup, "roots"))
                check = stack.enter_context(mock.patch.object(backup.install, "check_state"))
                docker = stack.enter_context(mock.patch.object(backup.runtime, "Docker"))
                stack.enter_context(mock.patch.object(backup.os, "umask"))
                stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
                self.assertEqual(backup.main(arguments), expected)
                current.assert_called_once_with(str(self.directory), release, self.app)
                manifest.assert_called_once_with(release, self.app)
                self.assertEqual(check.call_count, 1 if expected == 0 else 0)
                self.assertEqual(prefix.call_count, 1 if expected == 0 else 0)
                docker.assert_not_called()

    def test_git_package_reads_exact_commit_and_rejects_tracked_symlinks(self):
        repository = self.directory / "git"
        repository.mkdir()
        def git(*args):
            return subprocess.check_output(["/usr/bin/git", "-C", str(repository),
                "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", *args],
                stderr=subprocess.DEVNULL)
        git("init", "-q")
        for name, (data, mode) in self.members.items():
            path = repository / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(mode)
        (repository / "configs").mkdir()
        (repository / "configs/fixture.json").write_bytes(b"{}")
        git("add", ".")
        git("commit", "-qm", "fixed fixture")
        commit = git("rev-parse", "HEAD").decode().strip()
        path = repository / "deploy/db/daily-backup-verify.sh"
        path.write_bytes(b"uncommitted bytes must not enter installed package")
        captured = self.tool.read_git_package(repository, commit)
        self.assertEqual(captured[path.relative_to(repository).as_posix()],
                         self.members[path.relative_to(repository).as_posix()])
        path.unlink()
        path.symlink_to("/not-read-by-fixture")
        git("add", ".")
        git("commit", "-qm", "unsafe fixture")
        with self.assertRaises(ValueError):
            self.tool.read_git_package(repository, git("rev-parse", "HEAD").decode().strip())


class PaperCaptureRoutingComponentTests(unittest.TestCase):
    def test_borrowed_publication_fence_hands_off_only_same_admitter_fd(self):
        spec=importlib.util.spec_from_file_location("paper_lease_tested",ROOT/"scripts/ops/lib/owner-beta-daily-backup.py")
        backup=importlib.util.module_from_spec(spec);sys.modules[spec.name]=backup;spec.loader.exec_module(backup)
        binding=types.SimpleNamespace(data_root="/never-open")
        lease=backup._PublicationFence(binding,{})
        info=types.SimpleNamespace(st_size=0)
        calls=[]
        with mock.patch.object(backup.os,"open",side_effect=[41,42]), \
                mock.patch.object(backup.os,"stat",return_value=info), \
                mock.patch.object(backup.os,"close") as close, \
                mock.patch.object(backup.install,"file_info",return_value=info), \
                mock.patch.object(backup.install,"file_identity",return_value=(1,2)), \
                mock.patch.object(backup.fcntl,"flock",side_effect=lambda fd,mode:calls.append((fd,mode))), \
                mock.patch.object(backup,"reverify_once") as native:
            lease.retain("producer-state",11,10002);lease.retain("admitter-state",12,10003)
            with lease.borrowed():pass
            self.assertEqual(len(calls),2,"borrowing must not acquire duplicate locks")
            lease.reverify(object(),binding,{})
            self.assertEqual(calls[2:],[(42,backup.fcntl.LOCK_UN),(42,backup.fcntl.LOCK_EX|backup.fcntl.LOCK_NB)])
            native.assert_called_once()
            native.side_effect=RuntimeError("uncertain helper")
            with self.assertRaises(RuntimeError):lease.reverify(object(),binding,{})
            self.assertEqual(calls[-2:],[(42,backup.fcntl.LOCK_UN),(42,backup.fcntl.LOCK_EX|backup.fcntl.LOCK_NB)])
            lease.close()
            self.assertEqual(close.call_args_list,[mock.call(42),mock.call(41)])

    def test_handled_paper_result_never_enters_legacy_backup_or_docker(self):
        spec = importlib.util.spec_from_file_location("paper_capture_main_backup",
            ROOT / "scripts/ops/lib/owner-beta-daily-backup.py")
        backup = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = backup
        spec.loader.exec_module(backup)
        generation, caller_key = "11111111-1111-4111-8111-111111111111", "operator-case-1"
        selector = ["--paper-restart-generation", generation, "--paper-restart-key", caller_key]
        for mode, status, options in (("preflight", "PREFLIGHT", []), ("apply", "BACKUP_COMPLETE", []),
                ("apply", "BACKUP_COMPLETE", selector), ("apply", "BACKUP_RESTART_RECORDED", selector),
                ("apply", None, selector)):
            with self.subTest(mode=mode,status=status,options=options), contextlib.ExitStack() as stack:
                handled = []
                def current_release(*_args):
                    self.assertFalse(handled, "release validation must precede the Paper commit point")
                def paper_result(*_args, **_kwargs):
                    handled.append(status)
                    self.assertEqual(_kwargs.get("restart"), (generation, caller_key) if options else None)
                    return None if status is None else types.SimpleNamespace(status=status)
                stack.enter_context(mock.patch.object(backup, "ROOT", "/tmp/" + "a"*40))
                stack.enter_context(mock.patch.object(backup.install, "require_root"))
                stack.enter_context(mock.patch.object(backup.ops.policy, "validate_current_release", side_effect=current_release))
                stack.enter_context(mock.patch.object(backup.ops, "read_manifest", return_value={}))
                stack.enter_context(mock.patch.object(backup.ops, "project_binding", return_value=("fixture","absent")))
                stack.enter_context(mock.patch.object(backup.ops, "read_context", return_value=({},[])))
                stack.enter_context(mock.patch.object(backup.ops, "reject_ambient"))
                stack.enter_context(mock.patch.object(backup, "config_file", return_value={
                    "MAX_TOTAL_BYTES": 1000, "LOCK_FILE": "/never-open"}))
                stack.enter_context(mock.patch.object(backup, "paper_capture_release_lock", return_value=contextlib.nullcontext(7)))
                stack.enter_context(mock.patch.object(backup, "backup_lock", return_value=contextlib.nullcontext()))
                stack.enter_context(mock.patch.object(backup, "paper_backup_prefix",
                    side_effect=paper_result))
                stack.enter_context(mock.patch.object(backup.signal, "signal"))
                stack.enter_context(mock.patch.object(backup.os, "umask"))
                docker = stack.enter_context(mock.patch.object(backup.runtime, "Docker"))
                legacy = stack.enter_context(mock.patch.object(backup, "daily_backup_run"))
                simulation = stack.enter_context(mock.patch.object(backup, "simulation_backup_run"))
                output = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
                self.assertEqual(backup.main(["--operation","backup","--mode",mode,
                                              "--install-root","/never-open",*options]), int(status is None))
                if status is not None:
                    self.assertIn(status, output.getvalue())
                docker.assert_not_called()
                legacy.assert_not_called()
                simulation.assert_not_called()

    def test_restart_requires_complete_explicit_backup_apply_arguments(self):
        spec = importlib.util.spec_from_file_location("paper_restart_main_backup",
            ROOT / "scripts/ops/lib/owner-beta-daily-backup.py")
        backup = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = backup
        spec.loader.exec_module(backup)
        generation = "11111111-1111-4111-8111-111111111111"
        selector = ["--paper-restart-generation", generation, "--paper-restart-key", "manual-1"]
        for operation, mode, options in (
                ("backup", "apply", selector[:2]), ("backup", "apply", selector[2:]),
                ("backup", "apply", selector + selector[2:]), ("backup", "plan", selector),
                ("backup", "preflight", selector), ("verify", "apply", selector),
                ("reconcile", "apply", selector), ("inactive-simulation-backup", "apply", selector),
                ("backup", "apply", ["--paper-restart-generation", "invalid", *selector[2:]]),
                ("backup", "apply", [*selector[:2], "--paper-restart-key", "with whitespace"])):
            with self.subTest(operation=operation,mode=mode,options=options), \
                    mock.patch.object(backup.install, "require_root") as root, \
                    mock.patch.object(backup, "paper_capture_release_lock") as lock, \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(backup.main(["--operation", operation, "--mode", mode,
                                              "--install-root", "/never-open", *options]), 1)
                root.assert_not_called()
                lock.assert_not_called()

    def test_prefix_calls_actual_selected_module_and_preserves_failure(self):
        spec = importlib.util.spec_from_file_location("paper_capture_routing_backup",
            ROOT / "scripts/ops/lib/owner-beta-daily-backup.py")
        backup = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = backup
        spec.loader.exec_module(backup)
        context = object()
        selected = types.SimpleNamespace(run_locked=mock.Mock(return_value=None),
            __file__=str(ROOT / "scripts/ops/lib/owner-beta-paper-backup.py"))
        with mock.patch.dict(sys.modules, {"owner_beta_paper_backup": selected}), \
                mock.patch.object(backup, "local", side_effect=AssertionError("must not replace a loaded owner")):
            self.assertIsNone(backup.paper_backup_prefix(context, 8, "backup", 100))
            selected.run_locked.assert_called_once_with(context, 8, "backup", 100,
                                                        storage_values=None)
            failure = RuntimeError("component-unknown")
            selected.run_locked.side_effect = failure
            with self.assertRaises(RuntimeError) as raised:
                backup.paper_backup_prefix(context, 8, "verify", 100)
            self.assertIs(raised.exception, failure)


class PaperHistoryLockBindingTests(unittest.TestCase):
    """Daily activation_binding in backup gets main()'s held release lock only.

    A marker-less root may mint a Paper history proof only under the held
    release lock (design 4.6). The apply path holds it; preflight released it
    and therefore never passes a descriptor (it stays UNKNOWN, fail closed).
    """

    LOCK_FD = 7

    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "paper_history_lock_backup_" + self._testMethodName,
            ROOT / "scripts/ops/lib/owner-beta-daily-backup.py")
        self.backup = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = self.backup
        self.addCleanup(sys.modules.pop, spec.name, None)
        spec.loader.exec_module(self.backup)

    def main_stack(self, stack, *, sim_floor=False):
        backup = self.backup
        stack.enter_context(mock.patch.object(backup, "ROOT", "/tmp/" + "a" * 40))
        stack.enter_context(mock.patch.object(backup.install, "require_root"))
        stack.enter_context(mock.patch.object(backup.ops.policy, "validate_current_release"))
        stack.enter_context(mock.patch.object(backup.ops, "read_manifest", return_value={}))
        stack.enter_context(mock.patch.object(backup.ops, "project_binding", return_value=("fixture", "absent")))
        stack.enter_context(mock.patch.object(backup.ops, "read_context", return_value=({}, [])))
        stack.enter_context(mock.patch.object(backup.ops, "reject_ambient"))
        stack.enter_context(mock.patch.object(backup, "config_file", return_value={
            "MAX_TOTAL_BYTES": 1000, "LOCK_FILE": "/never-open"}))
        stack.enter_context(mock.patch.object(backup, "paper_capture_release_lock",
                                              return_value=contextlib.nullcontext(self.LOCK_FD)))
        stack.enter_context(mock.patch.object(backup, "backup_lock", return_value=contextlib.nullcontext()))
        stack.enter_context(mock.patch.object(backup, "paper_backup_prefix", return_value=None))
        stack.enter_context(mock.patch.object(backup.simulation, "_configured", return_value=sim_floor))
        stack.enter_context(mock.patch.object(backup.simulation, "_floor_present", return_value=sim_floor))
        stack.enter_context(mock.patch.object(backup.signal, "signal"))
        stack.enter_context(mock.patch.object(backup.os, "umask"))
        stack.enter_context(mock.patch.object(backup.runtime, "Docker"))
        stack.enter_context(mock.patch.object(backup.simulation.runtime, "Docker"))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))

    def test_apply_backup_passes_the_held_release_lock_to_daily_backup_run(self):
        with contextlib.ExitStack() as stack:
            self.main_stack(stack)
            stack.enter_context(mock.patch.object(
                self.backup.simulation, "inspect_transition",
                return_value=(types.SimpleNamespace(required=False), object())))
            run = stack.enter_context(mock.patch.object(self.backup, "daily_backup_run",
                                                        return_value="BACKUP_COMPLETE"))
            self.assertEqual(self.backup.main(["--operation", "backup", "--mode", "apply",
                                               "--install-root", "/never-open"]), 0)
        self.assertEqual(run.call_args.kwargs["lock_fd"], self.LOCK_FD)

    def test_apply_preactivation_passes_the_held_release_lock(self):
        with contextlib.ExitStack() as stack:
            self.main_stack(stack)
            run = stack.enter_context(mock.patch.object(self.backup, "preactivation_run",
                                                        return_value="PREACTIVATION_VERIFIED_DISABLED"))
            self.assertEqual(self.backup.main([
                "--operation", "preactivation-backup", "--mode", "apply", "--install-root", "/never-open",
                "--expected-db-first-session", "2026-12-01", "--expected-config-first-session", "2026-12-02",
                "--stopped-worker-from-commit", "b" * 40]), 0)
        self.assertEqual(run.call_args.kwargs["lock_fd"], self.LOCK_FD)

    def test_daily_backup_run_and_preactivation_forward_the_descriptor(self):
        backup = self.backup
        stop = RuntimeError("stop-after-binding")
        context = types.SimpleNamespace(release="/r/releases/" + "a" * 40, commit="a" * 40,
                                        images={"owner-beta-runner": "sha256:" + "1" * 64}, values={})
        args = types.SimpleNamespace(install_root="/r", operation="backup")
        with mock.patch.object(backup.ops, "activation_binding", side_effect=stop) as binding:
            with self.assertRaises(RuntimeError):
                backup.daily_backup_run(context, object(), object(), {}, args, "absent",
                                        project="fixture", verifier_root=None, lock_fd=self.LOCK_FD)
            self.assertEqual(binding.call_args.kwargs, {"lock_fd": self.LOCK_FD})
            # The default keeps the old, fail-closed lockless call shape.
            with self.assertRaises(RuntimeError):
                backup.daily_backup_run(context, object(), object(), {}, args, "absent",
                                        project="fixture", verifier_root=None)
            self.assertEqual(binding.call_args.kwargs, {"lock_fd": None})
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(backup.simulation, "_no_pending"))
            stack.enter_context(mock.patch.object(backup.simulation, "_floor_present", return_value=False))
            stack.enter_context(mock.patch.object(backup.simulation, "_configured", return_value=False))
            docker = stack.enter_context(mock.patch.object(backup.simulation.runtime, "Docker"))
            docker.return_value.service_ids.return_value = []
            stack.enter_context(mock.patch.object(backup.ops, "read_manifest", return_value={
                "owner-beta-runner": "sha256:" + "2" * 64}))
            binding = stack.enter_context(mock.patch.object(backup.ops, "activation_binding", side_effect=stop))
            with self.assertRaises(RuntimeError):
                backup.preactivation_run(context, object(), {}, operation="preactivation-backup",
                                         install_root="/r", expected_dates=("2026-12-01", "2026-12-02"),
                                         stopped_worker_commit="b" * 40, project="fixture",
                                         research_mode="absent", verifier_root=None, lock_fd=self.LOCK_FD)
            self.assertEqual(binding.call_args.kwargs, {"lock_fd": self.LOCK_FD})

    def test_preflight_never_passes_a_released_lock(self):
        with contextlib.ExitStack() as stack:
            self.main_stack(stack)
            binding = stack.enter_context(mock.patch.object(
                self.backup.ops, "activation_binding",
                side_effect=self.backup.runtime.RuntimeErrorCode("PAPER_RELEASE_HISTORY_UNKNOWN")))
            self.assertEqual(self.backup.main(["--operation", "backup", "--mode", "preflight",
                                               "--install-root", "/never-open"]), 1)
        self.assertNotIn("lock_fd", binding.call_args.kwargs)


class PaperPrefixContextTests(unittest.TestCase):
    """The real Paper prefix receives the context Paper itself re-reads.

    Production runs KIS_READ_COORDINATION_MODE=shared_required, so the
    "enable" context carries the intraday Compose overlay while the "disable"
    context Paper re-reads in _manifest_and_context carries none. Only the
    root-only descriptor steps before that comparison are substituted; the
    comparison itself and the backup -> prefix -> run_locked path stay real.
    """

    COMMIT = "a" * 40
    INSTALL = "/fixture-install"
    RELEASE = INSTALL + "/releases/" + COMMIT
    IMAGES = {"paper-scheduler": "sha256:" + "1" * 64}

    class Reached(BaseException):
        """Raised just after the context comparison; never caught as Exception."""

    def setUp(self):
        spec = importlib.util.spec_from_file_location(
            "paper_prefix_context_backup_" + self._testMethodName,
            ROOT / "scripts/ops/lib/owner-beta-daily-backup.py")
        self.backup = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = self.backup
        self.addCleanup(sys.modules.pop, spec.name, None)
        spec.loader.exec_module(self.backup)
        paper = sys.modules.get("owner_beta_paper_backup") or self.backup.local(
            "owner_beta_paper_backup", "owner-beta-paper-backup.py")
        self.paper_ops = paper._local("owner_beta_paper_backup_operations",
                                      "owner-beta-paper-operations.py")
        self.lock_fd = os.open(os.devnull, os.O_RDONLY)
        self.addCleanup(os.close, self.lock_fd)
        self.actions = []

    def read_context(self, release, commit, action, **_kwargs):
        self.assertEqual((release, commit), (self.RELEASE, self.COMMIT))
        self.actions.append(action)
        values = {"LAGRANGE_CODE_COMMIT": self.COMMIT, "POSTGRES_DB": "lagrange",
                  "LAGRANGE_RUNTIME_SECRET_DIR": "/fixture-secrets"}
        overlays = (["-f", release + "/deploy/compose/compose.intraday.yml"]
                    if action == "enable" else [])
        return values, overlays

    def main_stack(self, stack):
        backup, paper_ops = self.backup, self.paper_ops
        stack.enter_context(mock.patch.object(backup, "ROOT", self.RELEASE))
        stack.enter_context(mock.patch.object(backup.install, "require_root"))
        stack.enter_context(mock.patch.object(backup.ops.policy, "validate_current_release"))
        for module in (backup.ops, paper_ops.daily):
            # Two distinct loads of owner-beta-daily-operations.py: both read the
            # same protected .env, so both get the action-dependent selector.
            stack.enter_context(mock.patch.object(module, "read_manifest", return_value=dict(self.IMAGES)))
            stack.enter_context(mock.patch.object(module, "project_binding", return_value=("fixture", "absent")))
            stack.enter_context(mock.patch.object(module, "read_context", side_effect=self.read_context))
        stack.enter_context(mock.patch.object(backup.ops, "reject_ambient"))
        stack.enter_context(mock.patch.object(backup, "config_file", return_value={
            "MAX_TOTAL_BYTES": 1000, "LOCK_FILE": "/never-open"}))
        stack.enter_context(mock.patch.object(backup, "paper_capture_release_lock",
                                              return_value=contextlib.nullcontext(self.lock_fd)))
        stack.enter_context(mock.patch.object(backup, "backup_lock", return_value=contextlib.nullcontext()))
        stack.enter_context(mock.patch.object(backup.signal, "signal"))
        stack.enter_context(mock.patch.object(backup.os, "umask"))
        docker = stack.enter_context(mock.patch.object(backup.runtime, "Docker"))
        stack.enter_context(mock.patch.object(paper_ops, "_root"))
        stack.enter_context(mock.patch.object(paper_ops.journal, "_Tree", side_effect=lambda path:
            types.SimpleNamespace(names=[part for part in path.split("/") if part], fd=-1)))
        stack.enter_context(mock.patch.object(paper_ops.journal, "_check_lock", return_value=(1, 2)))
        opened = stack.enter_context(mock.patch.object(paper_ops, "_open_file", side_effect=self.Reached))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        return docker, opened

    def test_shared_required_enable_overlay_does_not_reach_paper_prefix(self):
        dates = ["--expected-db-first-session", "2026-12-01", "--expected-config-first-session", "2026-12-02",
                 "--stopped-worker-from-commit", "b" * 40]
        for operation, mode, extra in (("backup", "preflight", []), ("backup", "apply", []),
                                       ("verify", "apply", []),
                                       ("inactive-simulation-backup", "preflight", dates),
                                       ("inactive-simulation-backup", "apply", dates)):
            with self.subTest(operation=operation, mode=mode), contextlib.ExitStack() as stack:
                self.actions.clear()
                docker, opened = self.main_stack(stack)
                # Reached proves _manifest_and_context accepted the prefix context;
                # a PAPER_OPS_CONTEXT mismatch would instead return exit 1.
                with self.assertRaises(self.Reached):
                    self.backup.main(["--operation", operation, "--mode", mode,
                                      "--install-root", self.INSTALL, *extra])
                opened.assert_called_once()
                docker.assert_not_called()
                # Daily keeps its own enable context; Paper compares disable to disable.
                self.assertEqual(self.actions[0], "enable")
                self.assertEqual(self.actions[-2:], ["disable", "disable"])


class NightlyCombinedRetentionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        BackupControllerOrderingTests.setUpClass()
        cls.backup = BackupControllerOrderingTests.backup

    def setUp(self):
        if os.geteuid() != 0 or sys.platform != "linux":
            self.fail("actual root Linux fixture required")
        self.directory = Path(tempfile.mkdtemp(prefix="lagrange-nightly-retention-", dir="/var/lib"))
        self.addCleanup(shutil.rmtree, self.directory)
        self.commit = "a" * 40
        self.complete_bytes = self.backup.NIGHTLY_COMBINED_FORMAT.encode("ascii") + b"\n"
        self.values = {
            "BACKUP_ROOT": str(self.directory),
            "METRICS_FILE": str(self.directory / "backup.prom"),
            "MAX_TOTAL_BYTES": 1048576,
            "MIN_FREE_BYTES": 1024,
            "MIN_KEEP": 7,
            "RETENTION_DAYS": 14,
        }
        self.storage = object.__new__(self.backup.NightlyDailySimulationStorage)
        self.backup.Storage.__init__(
            self.storage, self.values, mock.Mock(),
            types.SimpleNamespace(commit=self.commit), mock.Mock(),
        )

    def set_names(self):
        return sorted(p.name for p in self.directory.iterdir() if p.name.startswith("backup-"))

    def make_set(self, days_ago, *, payload=b"nightly-fixture", prefix="backup-nightly-combined-",
                 complete=None, set_latest=True, omit_complete=False):
        dt = self.backup.datetime
        now = dt.datetime.now(dt.timezone.utc)
        stamp = (now - dt.timedelta(days=days_ago)).strftime("%Y%m%dT%H%M%SZ")
        name = f"{prefix}{stamp}-{self.commit}"
        path = self.directory / name
        path.mkdir(mode=0o700)
        total = 0
        for member in (*self.backup.MEMBERS, "metadata.json"):
            target = path / member
            target.write_bytes(payload)
            target.chmod(0o600)
            total += len(payload)
        if not omit_complete:
            marker = complete if complete is not None else self.complete_bytes
            target = path / "COMPLETE"
            target.write_bytes(marker)
            target.chmod(0o600)
            total += len(marker)
        if set_latest:
            latest = self.directory / "latest"
            if latest.is_symlink() or latest.exists():
                latest.unlink()
            latest.symlink_to(name)
        return name, total

    def make_staged(self, payload=b"nightly-fixture", *, parent_name=".simulation-capture-active"):
        staging = self.directory / parent_name
        staging.mkdir(mode=0o700, exist_ok=True)
        staged = staging / "set"
        staged.mkdir(mode=0o700)
        total = len(self.complete_bytes)
        for member in (*self.backup.MEMBERS, "metadata.json"):
            target = staged / member
            target.write_bytes(payload)
            target.chmod(0o600)
            total += len(payload)
        return staging, staged, total

    def test_age_and_size_rolling_prune_preserves_min_keep_and_latest(self):
        created = [self.make_set(age) for age in [20, 19, 18, 17, 6, 5, 4, 3, 2, 1]]
        names = [n for n, _ in created]
        unit = created[0][1]
        self.values["MAX_TOTAL_BYTES"] = unit * 20
        count, total = self.backup._nightly_combined_prune(self.storage)
        self.assertEqual((count, total), (7, unit * 7))
        self.assertEqual(self.set_names(), sorted(names[3:]))
        self.assertEqual(os.readlink(self.directory / "latest"), names[-1])

        staging, staged, staged_bytes = self.make_staged()
        self.assertEqual(staged_bytes, unit)
        self.values["MAX_TOTAL_BYTES"] = unit * 7
        self.assertEqual(self.backup._nightly_combined_pre_publish_capacity(self.storage, staged), unit)
        dt = self.backup.datetime
        new_stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        new_name = f"backup-nightly-combined-{new_stamp}-{self.commit}"
        self.storage.publish(staged, self.directory / new_name, new_name)
        shutil.rmtree(staging)
        count, total = self.backup._nightly_combined_prune(self.storage)
        self.assertEqual((count, total), (7, unit * 7))
        self.assertEqual(self.set_names(), sorted([*names[4:], new_name]))
        self.assertEqual(os.readlink(self.directory / "latest"), new_name)

        for child in list(self.directory.iterdir()):
            shutil.rmtree(child) if child.is_dir() and not child.is_symlink() else child.unlink()
        recent = [self.make_set(age) for age in [10, 9, 8, 7, 6, 5, 4, 3, 2, 1]]
        recent_names = [n for n, _ in recent]
        self.values["MAX_TOTAL_BYTES"] = unit * 8
        count, total = self.backup._nightly_combined_prune(self.storage)
        self.assertEqual((count, total), (8, unit * 8))
        self.assertEqual(self.set_names(), sorted(recent_names[2:]))
        self.assertEqual(os.readlink(self.directory / "latest"), recent_names[-1])

    def test_min_keep_exceeding_cap_fails_closed_before_publish_with_zero_deletions(self):
        created = [self.make_set(age) for age in [10, 9, 8, 7, 6, 5, 4, 3]]
        names = [n for n, _ in created]
        unit = created[0][1]
        marker = len(self.complete_bytes)

        self.values["MAX_TOTAL_BYTES"] = unit * 6 + marker
        with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "PREACTIVATION_RETENTION_LIMIT"):
            self.backup._nightly_combined_preflight_capacity(self.storage)
        with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "PREACTIVATION_RETENTION_LIMIT"):
            self.backup._nightly_combined_prepare_capacity(self.storage)
        self.assertEqual(self.set_names(), sorted(names))

        staging, staged, staged_bytes = self.make_staged(payload=b"X" * 200)
        self.values["MAX_TOTAL_BYTES"] = unit * 6 + staged_bytes - 1
        self.backup._nightly_combined_preflight_capacity(self.storage)
        self.backup._nightly_combined_prepare_capacity(self.storage)
        with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "PREACTIVATION_RETENTION_LIMIT"):
            self.backup._nightly_combined_pre_publish_capacity(self.storage, staged)
        self.assertEqual(self.set_names(), sorted(names))
        self.assertFalse((staged / "COMPLETE").exists())
        self.assertEqual(os.readlink(self.directory / "latest"), names[-1])
        shutil.rmtree(staging)

        self.values["MAX_TOTAL_BYTES"] = unit * 7 - 1
        with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_RETENTION_CAP"):
            self.backup._nightly_combined_prune(self.storage)
        self.assertEqual(self.set_names(), sorted(names))

    def test_pre_capture_low_free_space_reclaims_minimum_oldest_sets_or_fails_closed(self):
        created = [self.make_set(age) for age in [10, 9, 8, 7, 6, 5, 4, 3, 2, 1]]
        names = [n for n, _ in created]
        unit = created[0][1]
        needed = self.values["MIN_FREE_BYTES"] + len(self.complete_bytes)
        self.values["MAX_TOTAL_BYTES"] = unit * 20

        def on_disk():
            return sum(
                f.stat().st_size
                for d in self.directory.iterdir()
                if d.is_dir() and d.name.startswith("backup-")
                for f in d.iterdir()
            )

        initial = on_disk()
        base_free = needed - int(unit * 1.5)
        with mock.patch.object(
            self.backup.shutil, "disk_usage",
            side_effect=lambda _p: types.SimpleNamespace(free=base_free + (initial - on_disk())),
        ):
            self.backup._nightly_combined_preflight_capacity(self.storage)
            self.assertEqual(self.set_names(), sorted(names))
            self.backup._nightly_combined_prepare_capacity(self.storage)
        self.assertEqual(self.set_names(), sorted(names[2:]))
        self.assertEqual(os.readlink(self.directory / "latest"), names[-1])

        remaining_before = self.set_names()
        disk_before = on_disk()
        with mock.patch.object(
            self.backup.shutil, "disk_usage",
            side_effect=lambda _p: types.SimpleNamespace(free=needed - unit - 1 + (disk_before - on_disk())),
        ):
            with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_SPACE"):
                self.backup._nightly_combined_preflight_capacity(self.storage)
            with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_SPACE"):
                self.backup._nightly_combined_prepare_capacity(self.storage)
        self.assertEqual(self.set_names(), remaining_before)

    def test_safety_fences_real_root_reject_latest_tamper_verifier_incomplete_and_foreign(self):
        created = [self.make_set(age) for age in [20, 19, 6, 5, 4, 3, 2, 1]]
        names = [n for n, _ in created]
        before_sets = self.set_names()

        verifier = self.directory / ("daily-verifier-" + "a" * 32 + ".json")
        verifier.write_bytes(b"{}")
        verifier.chmod(0o600)
        with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_VERIFY_PENDING"):
            self.backup._nightly_combined_prune(self.storage)
        self.assertEqual(self.set_names(), before_sets)
        verifier.unlink()

        latest = self.directory / "latest"
        os.lchown(latest, 10001, 10001)
        with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_LATEST"):
            self.backup._nightly_combined_prune(self.storage)
        os.lchown(latest, 0, 0)
        self.assertEqual(self.set_names(), before_sets)

        complete_file = self.directory / names[0] / "COMPLETE"
        complete_file.unlink()
        with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_SET_MEMBERS"):
            self.backup._nightly_combined_prune(self.storage)
        self.assertEqual(self.set_names(), before_sets)
        complete_file.write_bytes(self.complete_bytes)
        complete_file.chmod(0o600)

        sentinel = self.directory / "external-sentinel"
        sentinel.write_bytes(b"keep")
        unexpected = self.directory / names[0] / "unexpected"
        unexpected.symlink_to(sentinel)
        with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_SET_MEMBERS"):
            self.backup._nightly_combined_prune(self.storage)
        self.assertEqual(self.set_names(), before_sets)
        self.assertEqual(sentinel.read_bytes(), b"keep")
        unexpected.unlink()
        sentinel.unlink()

        foreign_daily, _ = self.make_set(
            30, prefix="backup-daily-",
            complete=self.backup.FORMAT.encode("ascii") + b"\n", set_latest=False,
        )
        with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "PREACTIVATION_SEPARATE_ROOT"):
            self.backup._nightly_combined_prune(self.storage)
        self.assertTrue((self.directory / names[0]).exists())
        shutil.rmtree(self.directory / foreign_daily)

        foreign_paper = self.directory / ("backup-paper-20260101T000000Z-" + self.commit)
        foreign_paper.mkdir(mode=0o700)
        with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "PREACTIVATION_SEPARATE_ROOT"):
            self.backup._nightly_combined_prune(self.storage)
        self.assertTrue((self.directory / names[0]).exists())
        foreign_paper.rmdir()

        staging, staged, _ = self.make_staged()
        count, _ = self.backup._nightly_combined_prune(self.storage)
        self.assertEqual(count, 7)
        self.assertTrue(staging.exists() and staged.exists())
        shutil.rmtree(staging)

    def test_storage_prune_protects_latest_and_min_keep_cap_before_first_unlink(self):
        created = [self.make_set(age) for age in [20, 19, 18]]
        names = [n for n, _ in created]
        self.values["MIN_KEEP"] = 1
        latest = self.directory / "latest"
        latest.unlink()
        latest.symlink_to(names[0])
        with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_LATEST"):
            self.storage.prune()
        self.assertEqual(self.set_names(), sorted(names))
        latest.unlink()
        latest.symlink_to(names[-1])
        self.values["MIN_KEEP"] = 2
        self.values["MAX_TOTAL_BYTES"] = 1
        with self.assertRaisesRegex(self.backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_RETENTION_CAP"):
            self.storage.prune()
        self.assertEqual(self.set_names(), sorted(names))


if __name__ == "__main__":
    # Keep Paper codec/root fixtures in the existing hosted backup step.
    paper_spec = importlib.util.spec_from_file_location(
        "paper_backup_files_root_tested", ROOT / "scripts/ops/owner-beta-paper-backup-files-self-test.py")
    paper_tests = importlib.util.module_from_spec(paper_spec)
    sys.modules[paper_spec.name] = paper_tests
    paper_spec.loader.exec_module(paper_tests)
    PaperCombinedCodecTests = paper_tests.PaperCombinedCodecTests
    PaperCombinedArchiveRootTests = paper_tests.PaperCombinedArchiveRootTests
    PaperRawScopeCodecTests = paper_tests.CODEC_TESTS.PaperRawScopeCodecTests
    PaperRawSelectionWalkTests = paper_tests.CODEC_TESTS.PaperRawSelectionWalkTests
    reference_spec = importlib.util.spec_from_file_location(
        "paper_backup_references_root_tested", ROOT / "scripts/ops/owner-beta-paper-backup-references-self-test.py")
    reference_tests = importlib.util.module_from_spec(reference_spec)
    sys.modules[reference_spec.name] = reference_tests
    reference_spec.loader.exec_module(reference_tests)
    ProtectedReferenceRootTests = reference_tests.ProtectedReferenceRootTests
    selection_spec = importlib.util.spec_from_file_location(
        "paper_backup_selection_root_tested", ROOT / "scripts/ops/owner-beta-paper-backup-selection-self-test.py")
    selection_tests = importlib.util.module_from_spec(selection_spec)
    sys.modules[selection_spec.name] = selection_tests
    selection_spec.loader.exec_module(selection_tests)
    PaperBackupSelectionRootTests = selection_tests.PaperBackupSelectionRootTests
    SelectionConstructionTests = selection_tests.TESTS.SelectionConstructionTests
    capture_spec = importlib.util.spec_from_file_location(
        "paper_backup_capture_tested", ROOT / "scripts/ops/test_owner_beta_paper_backup.py")
    capture_tests = importlib.util.module_from_spec(capture_spec)
    sys.modules[capture_spec.name] = capture_tests
    capture_spec.loader.exec_module(capture_tests)
    PaperCaptureTests = capture_tests.PaperCaptureTests
    unittest.main(verbosity=2)

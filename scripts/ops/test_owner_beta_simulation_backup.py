#!/usr/bin/env python3
"""Synthetic evidence and archive regressions; no filesystem-policy/DB execution."""
import contextlib
import datetime
import hashlib
import importlib.util
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


ops = load("simulation_backup_operations_test", "scripts/ops/lib/owner-beta-simulation-operations.py")
files = load("simulation_backup_files_test", "scripts/ops/lib/owner-beta-daily-backup-files.py")
fixtures = load("simulation_backup_release_fixture", "scripts/ops/test_owner_beta_simulation_release.py")
daily_backup = load("simulation_daily_backup_test", "scripts/ops/lib/owner-beta-daily-backup.py")
backup_tool = load("simulation_backup_tool_test", "scripts/ops/lib/production-backup-tool.py")

SYNTHETIC_CANDIDATE = "1" * 64
SYNTHETIC_BARS = b"synthetic historical bars\n"
SYNTHETIC_UNSIGNED = {"candidate_content_sha256": "sha256:" + SYNTHETIC_CANDIDATE, "schema_version": 3}
SYNTHETIC_UNSIGNED_BYTES = json.dumps(SYNTHETIC_UNSIGNED, separators=(",", ":")).encode()
SYNTHETIC_MANIFEST_HASH = "sha256:" + hashlib.sha256(SYNTHETIC_UNSIGNED_BYTES).hexdigest()
SYNTHETIC_MANIFEST = json.dumps({**SYNTHETIC_UNSIGNED, "manifest_sha256": SYNTHETIC_MANIFEST_HASH},
                                separators=(",", ":")).encode() + b"\n"
SYNTHETIC_APPROVAL = {"candidate_content_sha256": "sha256:" + SYNTHETIC_CANDIDATE,
    "artifact_manifest_sha256": SYNTHETIC_MANIFEST_HASH,
    "bars_sha256": "sha256:" + hashlib.sha256(SYNTHETIC_BARS).hexdigest(),
    "bars_size_bytes": len(SYNTHETIC_BARS)}
SYNTHETIC_REGISTRY = json.dumps({"schema_id": "kis-historical-price-only-v3-approval-registry",
    "schema_version": 1, "approved_artifacts": [SYNTHETIC_APPROVAL]}, separators=(",", ":")).encode()


def evidence_fixture():
    data = fixtures.binding_fixture()
    binding = ops.runtime.Binding("synthetic", "/synthetic/releases/" + fixtures.COMMIT,
                                  fixtures.COMMIT, data["config_data"])
    return binding, {
        "simulation_config/config.json": data["config_data"],
        "simulation_receipt/artifact.json": data["receipt_data"],
        "simulation_receipt/COMPLETE": data["complete"],
        "simulation_manifest/.lagrange-release-manifest": data["manifest"],
        "simulation_floor/.owner-beta-simulation-reader-floor": ops.release.FLOOR_BYTES,
        "simulation_reader/owner-beta-simulation-reader-v1.json": ops.release.READER_BYTES,
        "simulation_approval/" + ops.APPROVAL_NAME: SYNTHETIC_REGISTRY,
    }


def archive(profile, evidence, *, metadata_override=None, extra_input=None):
    classes, magic, schema = files.profile_values(profile)
    content = dict(evidence)
    prefix = "simulation_input/" + SYNTHETIC_CANDIDATE
    content[prefix + "/bars.ndjson"] = SYNTHETIC_BARS
    content[prefix + "/manifest.json"] = SYNTHETIC_MANIFEST
    if extra_input:
        content.update(extra_input)
    metadata = {
        "simulation_config/config.json": (0, 10001, 0o440),
        "simulation_receipt/artifact.json": (0, 0, 0o444),
        "simulation_receipt/COMPLETE": (0, 0, 0o444),
        "simulation_manifest/.lagrange-release-manifest": (0, 0, 0o600),
        "simulation_floor/.owner-beta-simulation-reader-floor": (0, 0, 0o600),
        "simulation_reader/owner-beta-simulation-reader-v1.json": (0, 0, 0o644),
        "simulation_approval/" + ops.APPROVAL_NAME: (0, 0, 0o644),
        prefix + "/bars.ndjson": (10001, 10001, 0o600),
        prefix + "/manifest.json": (10001, 10001, 0o600),
    }
    if metadata_override:
        metadata.update(metadata_override)
    entries, payloads = [], []
    for name in classes:
        uid, gid, mode = ((0, 10001, 0o750) if name == "simulation_config" else
                          (10001, 10001, 0o750) if name == "simulation_input" else (0, 0, 0o755))
        entries.append({"path": name, "kind": "directory", "uid": uid, "gid": gid,
                        "mode": mode, "size": 0, "sha256": None})
        if name == "simulation_input":
            entries.append({"path": prefix, "kind": "directory", "uid": 10001, "gid": 10001,
                            "mode": 0o700, "size": 0, "sha256": None})
        for path in sorted(p for p in content if p.startswith(name + "/")):
            data = content[path]
            uid, gid, mode = metadata.get(path, (0, 0, 0o444))
            entries.append({"path": path, "kind": "file", "uid": uid, "gid": gid,
                            "mode": mode, "size": len(data),
                            "sha256": "sha256:" + hashlib.sha256(data).hexdigest()})
            payloads.append(data)
    header = files.canonical({"schema": schema, "classes": list(classes), "entries": entries})
    return magic + struct.pack(">Q", len(header)) + header + b"".join(payloads)


class BackupEvidenceTests(unittest.TestCase):
    def setUp(self):
        pin = "sha256:" + hashlib.sha256(SYNTHETIC_REGISTRY).hexdigest()
        patch_pin = mock.patch.object(ops, "APPROVAL_REGISTRY_SHA256", pin)
        patch_read = mock.patch.object(ops, "read_approval", return_value=(SYNTHETIC_REGISTRY, SYNTHETIC_APPROVAL))
        patch_pin.start()
        patch_read.start()
        self.addCleanup(patch_pin.stop)
        self.addCleanup(patch_read.stop)

    def test_valid_simulation_only_archive_binds_receipt_floor_and_release(self):
        binding, evidence = evidence_fixture()
        data = archive("simulation", evidence)
        result = ops.verify_simulation_archive(io.BytesIO(data), files.Limits(1000000), binding,
                                               profile="simulation")
        self.assertEqual(result["classes"], list(files.SIMULATION_CLASSES))
        self.assertNotIn("daily", result["classes"])

    def test_combined_archive_keeps_daily_and_exact_approved_simulation_tree(self):
        binding, evidence = evidence_fixture()
        data = archive("daily-simulation", evidence)
        result = ops.verify_simulation_archive(io.BytesIO(data), files.Limits(1000000), binding,
                                               profile="daily-simulation")
        self.assertEqual(result["classes"], list(files.DAILY_SIMULATION_CLASSES))
        self.assertIn("daily", result["classes"])
        self.assertIn("simulation_approval", result["classes"])

    def test_malformed_stale_or_partial_evidence_is_rejected(self):
        binding, evidence = evidence_fixture()
        for key in evidence:
            with self.subTest(key=key):
                changed = dict(evidence)
                changed[key] += b"stale"
                with self.assertRaises(Exception):
                    ops.verify_archived_evidence(changed, binding)
                changed = dict(evidence)
                del changed[key]
                with self.assertRaises(Exception):
                    ops.verify_archived_evidence(changed, binding)

    def test_bad_modes_and_truncated_archive_are_rejected(self):
        binding, evidence = evidence_fixture()
        bad = archive("simulation", evidence, metadata_override={"simulation_receipt/COMPLETE": (0, 0, 0o600)})
        with self.assertRaises(ops.OperationError):
            ops.verify_simulation_archive(io.BytesIO(bad), files.Limits(1000000), binding, profile="simulation")
        good = archive("simulation", evidence)
        with self.assertRaises(Exception):
            ops.verify_simulation_archive(io.BytesIO(good[:-1]), files.Limits(1000000), binding,
                                          profile="simulation")

    def test_unrelated_input_sibling_is_not_admitted_into_archive(self):
        binding, evidence = evidence_fixture()
        data = archive("simulation", evidence, extra_input={"simulation_input/unrelated": b"not approved"})
        with self.assertRaises(ops.OperationError):
            ops.verify_simulation_archive(io.BytesIO(data), files.Limits(1000000), binding,
                                          profile="simulation")

    def test_backup_state_rejects_partial_stale_and_wrong_pins(self):
        binding, _ = evidence_fixture()
        config = ops.release.validate_config(binding.config_data, binding.commit)
        state = {"schema": "lagrange-simulation-backup-state-v1", "profile": "simulation",
                 "application_commit": binding.commit, "tool_commit": "b2" * 20,
                 "tool_manifest_sha256": "sha256:" + "b" * 64,
                 "manifest_sha256": config["manifest_sha256"], "config_sha256": binding.config_sha256,
                 "receipt_sha256": binding.receipt_sha256, "database_sha256": "sha256:" + "c" * 64,
                 "daily_database": None, "files_sha256": "sha256:" + "d" * 64}
        self.assertFalse(daily_backup.validate_simulation_state(state, binding, binding.commit))
        for key, replacement in (("application_commit", "c3" * 20), ("config_sha256", "sha256:" + "f" * 64),
                                 ("receipt_sha256", "sha256:" + "e" * 64), ("tool_manifest_sha256", True),
                                 ("files_sha256", "bad")):
            with self.subTest(key=key):
                changed = dict(state)
                changed[key] = replacement
                with self.assertRaises(daily_backup.runtime.RuntimeErrorCode):
                    daily_backup.validate_simulation_state(changed, binding, binding.commit)
        changed = dict(state)
        del changed["receipt_sha256"]
        with self.assertRaises(daily_backup.runtime.RuntimeErrorCode):
            daily_backup.validate_simulation_state(changed, binding, binding.commit)

    def test_daily_format_remains_distinct_and_cannot_be_relabelled(self):
        binding, evidence = evidence_fixture()
        self.assertEqual(files.profile_values("daily"),
                         (files.CLASSES, files.MAGIC, "lagrange-daily-files-v1"))
        data = archive("simulation", evidence)
        with self.assertRaises(Exception):
            ops.verify_simulation_archive(io.BytesIO(data), files.Limits(1000000), binding,
                                          profile="daily-simulation")

    def test_actual_cli_dispatch_selects_simulation_or_unchanged_daily(self):
        release = "/synthetic/install/releases/" + fixtures.COMMIT
        values = {"LAGRANGE_CODE_COMMIT": fixtures.COMMIT}
        backup = {"LOCK_FILE": "/synthetic/backup.lock", "MAX_TOTAL_BYTES": "1000000"}
        database = object()
        for required in (True, False):
            with self.subTest(simulation=required), contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.object(daily_backup, "ROOT", release))
                stack.enter_context(mock.patch.object(daily_backup.install, "require_root"))
                stack.enter_context(mock.patch.object(daily_backup.os, "umask"))
                stack.enter_context(mock.patch.object(daily_backup.signal, "signal", return_value=None))
                stack.enter_context(mock.patch.object(daily_backup.ops.policy, "validate_current_release"))
                stack.enter_context(mock.patch.object(daily_backup.ops, "read_manifest", return_value={"db-migrate": "fixture"}))
                stack.enter_context(mock.patch.object(daily_backup.ops, "project_binding", return_value=("synthetic", "absent")))
                stack.enter_context(mock.patch.object(daily_backup.ops, "read_context", return_value=(values, [])))
                stack.enter_context(mock.patch.object(daily_backup.ops, "reject_ambient"))
                stack.enter_context(mock.patch.object(daily_backup, "config_file", return_value=backup))
                stack.enter_context(mock.patch.object(daily_backup.ops, "release_lock", return_value=contextlib.nullcontext()))
                release_fd = object()
                release_lock = stack.enter_context(mock.patch.object(daily_backup, "paper_capture_release_lock",
                    return_value=contextlib.nullcontext(release_fd)))
                paper_prefix = stack.enter_context(mock.patch.object(
                    daily_backup, "paper_backup_prefix", return_value=None
                ))
                stack.enter_context(mock.patch.object(daily_backup, "backup_lock", return_value=contextlib.nullcontext()))
                stack.enter_context(mock.patch.object(daily_backup.runtime, "Docker", return_value=object()))
                stack.enter_context(mock.patch.object(daily_backup.simulation.runtime, "Docker", return_value=object()))
                stack.enter_context(mock.patch.object(daily_backup.simulation, "inspect_transition",
                    return_value=(SimpleNamespace(required=required), database)))
                sim_run = stack.enter_context(mock.patch.object(daily_backup, "simulation_backup_run", return_value="SIMULATION_VERIFIED_DISABLED"))
                stack.enter_context(mock.patch.object(daily_backup.ops, "activation_binding",
                    return_value=(object(), {"raw_owner_uid": 10001})))
                stack.enter_context(mock.patch.object(daily_backup, "roots"))
                stack.enter_context(mock.patch.object(daily_backup.ops, "Operations", return_value=object()))
                stack.enter_context(mock.patch.object(daily_backup, "Storage"))
                controller = stack.enter_context(mock.patch.object(daily_backup, "Controller"))
                controller.return_value.backup.return_value = "VERIFIED_DISABLED"
                order = mock.Mock()
                order.attach_mock(paper_prefix, "paper")
                order.attach_mock(sim_run, "simulation")
                order.attach_mock(controller.return_value.backup, "daily")
                output = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                result = daily_backup.main(["--operation", "backup", "--mode", "apply", "--install-root", "/synthetic/install"])
                self.assertEqual(result, 0)
                release_lock.assert_called_once_with("/synthetic/install")
                paper_prefix.assert_called_once_with(mock.ANY, release_fd, "backup", 1000000,
                                                     storage_values=backup)
                self.assertEqual([call[0] for call in order.mock_calls],
                                 ["paper", "simulation" if required else "daily"])
                if required:
                    self.assertEqual(sim_run.call_args.kwargs["action"], "backup")
                    controller.return_value.backup.assert_not_called()
                    self.assertIn("SIMULATION_VERIFIED_DISABLED", output.getvalue())
                else:
                    sim_run.assert_not_called()
                    controller.return_value.backup.assert_called_once()
                order.reset_mock()
                paper_prefix.side_effect = daily_backup.runtime.RuntimeErrorCode("DAILY_BACKUP_SOURCE")
                result = daily_backup.main(["--operation", "backup", "--mode", "apply", "--install-root", "/synthetic/install"])
                self.assertEqual(result, 1)
                sim_run.assert_not_called()
                controller.return_value.backup.assert_not_called()
                self.assertEqual([call[0] for call in order.mock_calls], ["paper"])

                order.reset_mock()
                paper_prefix.side_effect = None
                paper_prefix.return_value = SimpleNamespace(status="PAPER_VERIFIED")
                result = daily_backup.main(["--operation", "backup", "--mode", "apply",
                                            "--install-root", "/synthetic/install"])
                self.assertEqual(result, 0)
                self.assertIn("DAILY_BACKUP: PAPER_VERIFIED\n", output.getvalue())
                self.assertEqual([call[0] for call in order.mock_calls], ["paper"])

                paper = mock.Mock()
                paper.inspect_presence.return_value = "REQUIRED"
                with mock.patch.object(daily_backup, "_paper_backup_module", return_value=paper):
                    for operation in ("inactive-simulation-backup", "inactive-simulation-verify"):
                        for phase in ("preflight", "apply"):
                            with self.subTest(operation=operation, phase=phase):
                                order.reset_mock()
                                paper.reset_mock()
                                with contextlib.redirect_stderr(io.StringIO()) as err:
                                    result = daily_backup.main([
                                        "--operation", operation, "--mode", phase,
                                        "--install-root", "/synthetic/install",
                                        "--expected-db-first-session", "2026-10-21",
                                        "--expected-config-first-session", "2026-10-22",
                                        "--stopped-worker-from-commit", fixtures.COMMIT])
                                self.assertEqual(result, 1)
                                self.assertIn("PREACTIVATION_PAPER_HISTORY", err.getvalue())
                                self.assertEqual(order.mock_calls, [])
                                paper.inspect_presence.assert_called_once_with(mock.ANY, release_fd)
                                paper.run_locked.assert_not_called()

    def test_inactive_simulation_preflight_checks_inactive_daily_and_both_date_pins(self):
        install = "/synthetic/install"
        release = install + "/releases/" + fixtures.COMMIT
        expected_db_date, expected_config_date = "2026-10-21", "2026-10-22"
        policy = "sha256:" + "a" * 64
        config = {"owner": "fixture-owner", "policy_sha256": policy, "first_auto_session": expected_config_date}
        control = {"enabled": False, "activation_epoch": 0, "owner_user_id": config["owner"],
                   "policy_sha256": policy, "trigger_version": "owner-beta-daily-trigger-v1",
                   "first_auto_session": expected_db_date}
        audit = {"schema": "lagrange-daily-backup-db-v1", "control": control,
                 "run_count": 0, "admissions": [], "verified_frontiers": [],
                 "tables": [{"name": name, "row_count": int(name == "owner_beta_daily_control"),
                             "sha256": policy} for name in sorted(daily_backup.files.AUDIT_TABLES)]}
        values = {"LAGRANGE_CODE_COMMIT": fixtures.COMMIT}

        with contextlib.ExitStack() as stack:
            def patch(obj, name, **kwargs):
                return stack.enter_context(mock.patch.object(obj, name, **kwargs))

            patch(daily_backup, "ROOT", new=release)
            patch(daily_backup.install, "require_root")
            patch(daily_backup.os, "umask")
            patch(daily_backup.ops.policy, "validate_current_release")
            patch(daily_backup.ops, "read_manifest", return_value={"db-migrate": "fixture"})
            patch(daily_backup.ops, "project_binding", return_value=("synthetic", "absent"))
            patch(daily_backup.ops, "read_context", return_value=(values, []))
            patch(daily_backup.ops, "reject_ambient")
            patch(daily_backup, "config_file", return_value={"MAX_TOTAL_BYTES": "1000000"})
            held = False

            @contextlib.contextmanager
            def release_lock(root):
                nonlocal held
                self.assertEqual(root, install)
                held = True
                try:
                    yield 17
                finally:
                    held = False

            patch(daily_backup, "paper_capture_release_lock", side_effect=release_lock)
            paper = patch(daily_backup, "_paper_backup_module").return_value
            paper.inspect_presence.return_value = "LEGACY_EMPTY"
            docker = patch(daily_backup.runtime, "Docker").return_value
            database = patch(daily_backup.ops, "Database")
            binding = patch(daily_backup, "simulation_daily_binding")
            storage = patch(daily_backup, "Storage").return_value
            capacity = patch(daily_backup, "inactive_simulation_capacity")
            patch(daily_backup.simulation, "_configured", return_value=True)
            patch(daily_backup.simulation, "_floor_present", return_value=True)
            patch(daily_backup.simulation.release, "reader_guard")
            for control_delta, config_delta, run_count in [({}, {}, 0), ({"enabled": True}, {}, 0),
                    ({"activation_epoch": 1}, {}, 0), ({"first_auto_session": "2026-10-20"}, {}, 0),
                    ({}, {"first_auto_session": "2026-10-23"}, 0), ({}, {}, 1)]:
                with self.subTest(control=control_delta, config=config_delta, run_count=run_count):
                    database.reset_mock()
                    capacity.reset_mock()
                    binding.return_value = object(), dict(config, **config_delta)

                    def audit_while_locked(observed_values):
                        self.assertTrue(held)
                        self.assertEqual(observed_values, values)
                        return dict(audit, control=dict(control, **control_delta), run_count=run_count)

                    database.return_value.backup_audit.side_effect = audit_while_locked
                    with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                        status = daily_backup.main([
                            "--operation", "inactive-simulation-backup", "--mode", "preflight",
                            "--install-root", install, "--expected-db-first-session", expected_db_date,
                            "--expected-config-first-session", expected_config_date,
                            "--stopped-worker-from-commit", fixtures.COMMIT])
                    if control_delta or config_delta or run_count:
                        self.assertEqual(status, 1)
                        self.assertIn("PREACTIVATION_DATABASE", err.getvalue())
                        self.assertEqual(out.getvalue(), "")
                        capacity.assert_not_called()
                    else:
                        self.assertEqual(status, 0, err.getvalue())
                        self.assertEqual(out.getvalue(), "DAILY_BACKUP: PREFLIGHT\n")
                        storage.require_no_verifier.assert_called_once_with()
                        capacity.assert_called_once_with(storage)
                    database.assert_called_once_with(docker, "synthetic", fixtures.COMMIT, "fixture")
                    database.return_value.backup_audit.assert_called_once_with(values)
                    database.return_value.control.assert_not_called()

    def test_inactive_simulation_capacity_measures_actual_sets_before_publication(self):
        install = daily_backup.install
        uid, gid = os.geteuid(), os.getegid()

        @contextlib.contextmanager
        def open_root(path):
            fd = os.open(path, daily_backup.files.DIRECTORY)
            try:
                yield fd
            finally:
                os.close(fd)

        child, directory_info, file_info = install.child_directory, install.directory_info, install.file_info
        original_stat = os.stat

        def stat_with_fixture_owner(path, *args, **kwargs):
            info = original_stat(path, *args, **kwargs)
            if path == "latest" and kwargs.get("dir_fd") is not None and kwargs.get("follow_symlinks") is False:
                return SimpleNamespace(st_mode=info.st_mode, st_uid=0)
            return info

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(install, "root_directory", side_effect=open_root), \
                mock.patch.object(install, "child_directory", side_effect=lambda parent, name, _uid, _gid, mode:
                                  child(parent, name, uid, gid, mode)), \
                mock.patch.object(install, "directory_info", side_effect=lambda fd, _uid, _gid, mode:
                                  directory_info(fd, uid, gid, mode)), \
                mock.patch.object(install, "file_info", side_effect=lambda fd, _uid, _gid, mode:
                                  file_info(fd, uid, gid, mode)), \
                mock.patch.object(install, "read_file", autospec=True) as read_file, \
                mock.patch.object(os, "stat", side_effect=stat_with_fixture_owner), \
                mock.patch.object(daily_backup.shutil, "disk_usage") as usage:
            def read(fd, name, _uid, _gid, mode):
                member = os.open(name, daily_backup.files.REGULAR, dir_fd=fd)
                try:
                    file_info(member, uid, gid, mode)
                    return os.read(member, 128)
                finally:
                    os.close(member)

            read_file.side_effect = read
            root = Path(tmp)
            storage = object.__new__(daily_backup.InactiveDailySimulationStorage)
            values = {"BACKUP_ROOT": str(root), "MIN_FREE_BYTES": 100, "MAX_TOTAL_BYTES": 4096}
            daily_backup.Storage.__init__(storage, values, None, SimpleNamespace(commit=fixtures.COMMIT), None)
            marker_size = len(storage.format.encode("ascii") + b"\n")
            usage.return_value = SimpleNamespace(free=100 + marker_size)

            def stage(name):
                source = root / name
                source.mkdir(mode=0o700)
                members = (*storage.members, "metadata.json")
                for member in members:
                    target = source / member
                    target.write_bytes(b"fixture")
                    target.chmod(0o600)
                return source, len(members) * len(b"fixture")

            old, old_size = stage("old")
            old_name = storage.prefix + "20261119T000000Z-" + fixtures.COMMIT
            storage.publish(old, root / old_name, old_name)
            new, new_size = stage("new")
            new_name = storage.prefix + "20261120T000000Z-" + fixtures.COMMIT
            total = old_size + new_size + 2 * marker_size
            daily_backup.inactive_simulation_capacity(storage)
            usage.return_value = SimpleNamespace(free=100 + marker_size - 1)
            with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_SPACE"):
                daily_backup.inactive_simulation_capacity(storage)
            usage.return_value = SimpleNamespace(free=100 + marker_size)
            values["MAX_TOTAL_BYTES"] = total - 1
            with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "PREACTIVATION_RETENTION_LIMIT"):
                daily_backup.inactive_simulation_capacity(storage, staged=new)
            self.assertFalse((new / "COMPLETE").exists())
            self.assertFalse((root / new_name).exists())
            self.assertEqual((root / "latest").readlink().name, old_name)
            values["MAX_TOTAL_BYTES"] = total
            self.assertEqual(daily_backup.inactive_simulation_capacity(storage, staged=new), (2, total))
            storage.publish(new, root / new_name, new_name)
            self.assertEqual(sum(entry["size"] for entry in storage.sets()), total)
            self.assertEqual((root / "latest").readlink().name, new_name)
            with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "PREACTIVATION_RETENTION_LIMIT"):
                daily_backup.inactive_simulation_capacity(storage)

    def test_capture_selects_simulation_only_or_combined_and_never_resumes(self):
        binding, _ = evidence_fixture()
        context = SimpleNamespace(release=binding.release, commit=binding.commit, images={}, values={})
        operation = SimpleNamespace(required=True, binding=binding, source_release=binding.release,
            target_release=binding.release, source_commit=binding.commit, target_commit=binding.commit,
            install_root="/synthetic/install", project="synthetic", source_images={"api-server": "fixture"},
            values={"LAGRANGE_RUNTIME_SECRET_DIR": "/synthetic/secrets"})
        backup = {"DATA_ROOT": "/synthetic/data"}
        for combined in (False, True):
            with self.subTest(combined=combined), contextlib.ExitStack() as stack:
                storage = mock.Mock()
                storage.limits = files.Limits(1000000)
                storage.capture_simulation.return_value = contextlib.nullcontext(("source", "final", "name"))
                storage.prune.return_value = (1, 1)
                stack.enter_context(mock.patch.object(daily_backup, "SimulationStorage", return_value=storage))
                stack.enter_context(mock.patch.object(daily_backup.simulation.runtime, "capture",
                    return_value=SimpleNamespace(running=False)))
                stack.enter_context(mock.patch.object(daily_backup.simulation, "prepare_transition",
                    return_value=(object(), SimpleNamespace(generation=None))))
                stack.enter_context(mock.patch.object(daily_backup.simulation.release, "reader_guard"))
                daily_binding = object() if combined else None
                daily_config = object() if combined else None
                stack.enter_context(mock.patch.object(daily_backup, "simulation_daily_binding", return_value=(daily_binding, daily_config)))
                stack.enter_context(mock.patch.object(daily_backup.ops, "project_binding", return_value=("synthetic", "absent")))
                daily_operation = stack.enter_context(mock.patch.object(daily_backup.ops, "Operations"))
                stack.enter_context(mock.patch.object(daily_backup.ops, "global_cohort"))
                stack.enter_context(mock.patch.object(daily_backup.runtime, "capture", return_value={}))
                stack.enter_context(mock.patch.object(daily_backup, "roots", return_value=()))
                stack.enter_context(mock.patch.object(daily_backup, "publication_fence", return_value=contextlib.nullcontext()))
                stack.enter_context(mock.patch.object(daily_backup, "raw_publication_fence", return_value=contextlib.nullcontext()))
                snapshot = mock.Mock()
                snapshot.manifest.return_value = b"{}"
                make_snapshot = stack.enter_context(mock.patch.object(daily_backup, "simulation_snapshot",
                    return_value=contextlib.nullcontext(snapshot)))
                stack.enter_context(mock.patch.object(daily_backup.simulation, "simulation_audit", return_value="sha256:" + "c" * 64))
                stack.enter_context(mock.patch.object(daily_backup, "bound_database"))
                stack.enter_context(mock.patch.object(daily_backup.files, "database_references"))
                stack.enter_context(mock.patch.object(daily_backup.simulation, "verify_drained"))
                stack.enter_context(mock.patch.object(daily_backup.simulation, "verify_fence"))
                database = mock.Mock()
                database.backup_audit.return_value = {"fixture": True}
                result = daily_backup.simulation_backup_run(operation, context, database, object(), object(), backup,
                    tool_commit=binding.commit, tool_hash=None, verifier_root=None, action="backup")
                self.assertEqual(result, "SIMULATION_VERIFIED_DISABLED")
                self.assertEqual(storage.capture_simulation.call_args.args[3],
                                 "daily-simulation" if combined else "simulation")
                self.assertEqual(make_snapshot.call_args.kwargs["daily_roots"], () if combined else None)
                storage.publish.assert_called_once_with("source", "final", "name", simulation_set=True)
                if combined:
                    daily_operation.return_value.disable.assert_called_once()
                    daily_operation.return_value.enable.assert_not_called()

    def test_maintenance_commit_and_application_commit_are_independent(self):
        app = "a1" * 20
        tool_commit = "b2" * 20
        tool_root = Path("/synthetic/install/maintenance") / tool_commit
        payloads = {name: ("synthetic:" + name).encode() for name in backup_tool.REQUIRED}
        members = {name: {"sha256": backup_tool.digest(data), "bytes": len(data), "mode": 0o644}
                   for name, data in payloads.items()}
        manifest = files.canonical({"schema": backup_tool.SCHEMA, "tool_commit": tool_commit,
                                    "application_commit": app, "members": members})
        payloads[backup_tool.MANIFEST] = manifest
        def read(path, **_kwargs):
            return payloads[str(Path(path).relative_to(tool_root))]
        with mock.patch.object(backup_tool.files, "read_root_file", side_effect=read):
            self.assertEqual(backup_tool.read_manifest(tool_root, app, install_root=Path("/synthetic/install"),
                                                       expected_hash=backup_tool.digest(manifest)),
                             backup_tool.digest(manifest))
            with self.assertRaises(ValueError):
                backup_tool.read_manifest(tool_root, "c3" * 20, install_root=Path("/synthetic/install"))
            with self.assertRaises(ValueError):
                backup_tool.read_manifest(tool_root, app, install_root=Path("/synthetic/install"),
                                          expected_hash="sha256:" + "0" * 64)


LEGACY_CANDIDATE = "2" * 64
LEGACY_BARS = b"synthetic preserved legacy bars\n"
LEGACY_UNSIGNED = {"candidate_content_sha256": "sha256:" + LEGACY_CANDIDATE,
                   "bars": {"sha256": "sha256:" + hashlib.sha256(LEGACY_BARS).hexdigest(),
                            "size_bytes": len(LEGACY_BARS)}, "schema_version": 2}
LEGACY_HASH = "sha256:" + hashlib.sha256(json.dumps(LEGACY_UNSIGNED, separators=(",", ":")).encode()).hexdigest()
LEGACY_MANIFEST = json.dumps({**LEGACY_UNSIGNED, "manifest_sha256": LEGACY_HASH},
                             separators=(",", ":")).encode() + b"\n"
LEGACY_RECORD = {"candidate_content_sha256": "sha256:" + LEGACY_CANDIDATE,
                 "artifact_manifest_sha256": LEGACY_HASH}
LEGACY_REGISTRY = json.dumps({"schema_id": "kis-historical-price-only-beta-approval-registry",
    "schema_version": 2, "approved_artifacts": [LEGACY_RECORD]}, separators=(",", ":")).encode()


def preserved_legacy_archive(*, unknown=False, changed_bars=False, missing_legacy=False, diverge_alias=False):
    binding, evidence = evidence_fixture()
    original = archive("daily-simulation", evidence)
    magic = files.DAILY_SIMULATION_MAGIC
    size = struct.unpack(">Q", original[len(magic):len(magic) + 8])[0]
    manifest = json.loads(original[len(magic) + 8:len(magic) + 8 + size])
    offset = len(magic) + 8 + size
    content = {}
    for entry in manifest["entries"]:
        if entry["kind"] == "file":
            content[entry["path"]] = original[offset:offset + entry["size"]]
            offset += entry["size"]
    legacy = "simulation_input/kis-historical-price-only-beta"
    for suffix in ("", "/v2", "/v2/candidate-sha256=" + LEGACY_CANDIDATE):
        manifest["entries"].append(dict(path=legacy + suffix, kind="directory", uid=10001,
                                       gid=10001, mode=0o700, size=0, sha256=None))
    prefix = legacy + "/v2/candidate-sha256=" + LEGACY_CANDIDATE
    for name, data in [("manifest.json", LEGACY_MANIFEST), ("bars.ndjson", LEGACY_BARS)]:
        if missing_legacy and name == "manifest.json":
            continue
        if changed_bars and name == "bars.ndjson":
            data += b"changed"
        content[prefix + "/" + name] = data
        manifest["entries"].append(dict(path=prefix + "/" + name, kind="file", uid=10001,
            gid=10001, mode=0o600, size=len(data), sha256="sha256:" + hashlib.sha256(data).hexdigest()))
    if unknown:
        path = "simulation_input/unapproved"
        content[path] = b"unapproved sibling"
        manifest["entries"].append(dict(path=path, kind="file", uid=10001, gid=10001, mode=0o600,
            size=len(content[path]), sha256="sha256:" + hashlib.sha256(content[path]).hexdigest()))
    # Combined capture retains exactly the same complete source tree in both aliases.
    for entry in list(manifest["entries"]):
        if entry["path"].startswith("simulation_input/"):
            target = "base/" + entry["path"].removeprefix("simulation_input/")
            copied = {**entry, "path": target}
            if entry["kind"] == "file":
                content[target] = content[entry["path"]]
                if diverge_alias and entry["path"] == prefix + "/bars.ndjson":
                    content[target] += b"different alias"
                    copied.update(size=len(content[target]),
                                  sha256="sha256:" + hashlib.sha256(content[target]).hexdigest())
            manifest["entries"].append(copied)
    manifest["entries"].sort(key=lambda entry: (manifest["classes"].index(entry["path"].split("/")[0]),
                                              tuple(entry["path"].split("/")[1:])))
    header = files.canonical(manifest)
    payload = b"".join(content[e["path"]] for e in manifest["entries"] if e["kind"] == "file")
    return binding, magic + struct.pack(">Q", len(header)) + header + payload


class PreservedLegacyHistoryTests(unittest.TestCase):
    def setUp(self):
        BackupEvidenceTests.setUp(self)
        patches = (
            mock.patch.object(daily_backup, "simulation", ops),
            mock.patch.object(daily_backup, "LEGACY_APPROVAL_SHA256",
                              "sha256:" + hashlib.sha256(LEGACY_REGISTRY).hexdigest()),
            mock.patch.object(daily_backup, "read_legacy_approval",
                              side_effect=lambda _: daily_backup.legacy_approved_record(LEGACY_REGISTRY)),
        )
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_inactive_capture_retains_existing_approved_legacy_with_v3(self):
        binding, data = preserved_legacy_archive()
        storage = object.__new__(daily_backup.InactiveDailySimulationStorage)
        storage.limits, storage.simulation_binding = files.Limits(1000000), binding
        result = storage.verify_archive(io.BytesIO(data), profile="daily-simulation")
        paths = {entry["path"] for entry in result["entries"]}
        self.assertIn("simulation_input/kis-historical-price-only-beta/v2/candidate-sha256=" +
                      LEGACY_CANDIDATE + "/bars.ndjson", paths)
        self.assertIn("base/" + SYNTHETIC_CANDIDATE + "/bars.ndjson", paths)

    def test_combined_nightly_archive_accepts_only_the_retained_approved_v2_tree(self):
        binding, data = preserved_legacy_archive()
        storage = object.__new__(daily_backup.NightlyDailySimulationStorage)
        storage.limits, storage.simulation_binding = files.Limits(1000000), binding
        result = storage.verify_archive(io.BytesIO(data), profile="daily-simulation")
        paths = {entry["path"] for entry in result["entries"]}
        self.assertIn("simulation_input/kis-historical-price-only-beta/v2/candidate-sha256=" +
                      LEGACY_CANDIDATE + "/bars.ndjson", paths)
        binding, data = preserved_legacy_archive(unknown=True)
        storage.simulation_binding = binding
        with self.assertRaisesRegex(Exception, "INACTIVE_BACKUP_LEGACY_TREE"):
            storage.verify_archive(io.BytesIO(data), profile="daily-simulation")

    def test_active_nightly_file_references_use_the_same_epoch_before_and_after_archive_round_trip(self):
        binding, evidence = evidence_fixture()
        policy = b"synthetic-nightly-policy"
        policy_sha = "sha256:" + hashlib.sha256(policy).hexdigest()
        evidence["config/policy.json"] = policy
        original_bundle = archive(
            "daily-simulation", evidence, metadata_override={"config/policy.json": (0, 10001, 0o440)}
        )
        storage = object.__new__(daily_backup.NightlyDailySimulationStorage)
        storage.limits, storage.simulation_binding = files.Limits(1000000), binding
        storage.nightly = (True, 4)
        original = {"schema": "lagrange-daily-backup-db-v1", "run_count": 0,
                    "admissions": [], "verified_frontiers": [], "tables": [
                        {"name": name, "row_count": int(name == "owner_beta_daily_control"), "sha256": policy_sha}
                        for name in files.AUDIT_TABLES],
                    "control": {"enabled": True, "activation_epoch": 4, "policy_sha256": policy_sha,
                                "owner_user_id": "00000000-0000-4000-8000-000000000001",
                                "first_auto_session": "2026-11-25",
                                "trigger_version": "owner-beta-daily-trigger-v1"}}
        manifest = storage.verify_archive(io.BytesIO(original_bundle), profile="daily-simulation")
        storage.verify_daily_archive_references(manifest, original)
        restored_original = json.loads(files.canonical(original))
        restored_manifest = storage.verify_archive(io.BytesIO(bytes(original_bundle)), profile="daily-simulation")
        storage.verify_daily_archive_references(restored_manifest, restored_original)
        with self.assertRaisesRegex(files.SnapshotError, "DAILY_BACKUP_DATABASE_ENABLED"):
            files.database_references(restored_manifest, restored_original)
        for wrong in ({"activation_epoch": 5}, {"enabled": False}):
            with self.subTest(wrong=wrong):
                changed = {**restored_original, "control": {**restored_original["control"], **wrong}}
                with self.assertRaisesRegex(daily_backup.files.SnapshotError, "DAILY_BACKUP_NIGHTLY_BINDING"):
                    storage.verify_daily_archive_references(restored_manifest, changed)
        isolated_after = daily_backup.isolated_daily_off_sql(storage.nightly)
        self.assertIn("enabled IS true AND activation_epoch=4", isolated_after)
        self.assertIn("NOT enabled AND activation_epoch=5", isolated_after)

    def test_normal_simulation_verifier_still_rejects_legacy_siblings(self):
        binding, data = preserved_legacy_archive()
        with self.assertRaises(ops.OperationError):
            ops.verify_simulation_archive(io.BytesIO(data), files.Limits(1000000), binding,
                                          profile="daily-simulation")

    def test_unknown_sibling_is_rejected_despite_valid_legacy_approval(self):
        binding, data = preserved_legacy_archive(unknown=True)
        with self.assertRaisesRegex(Exception, "INACTIVE_BACKUP_LEGACY_TREE"):
            daily_backup.verify_bound_combined_archive(io.BytesIO(data), files.Limits(1000000),
                                                            binding, profile="daily-simulation")

    def test_changed_legacy_bars_with_valid_archive_digests_are_rejected(self):
        binding, data = preserved_legacy_archive(changed_bars=True)
        with self.assertRaisesRegex(Exception, "INACTIVE_BACKUP_INPUT_BYTES"):
            daily_backup.verify_bound_combined_archive(io.BytesIO(data), files.Limits(1000000),
                                                            binding, profile="daily-simulation")

    def test_complete_input_aliases_cannot_disagree_or_omit_legacy_bytes(self):
        binding, data = preserved_legacy_archive(diverge_alias=True)
        with self.assertRaisesRegex(Exception, "INACTIVE_BACKUP_INPUT_ALIAS"):
            daily_backup.verify_bound_combined_archive(io.BytesIO(data), files.Limits(1000000),
                                                            binding, profile="daily-simulation")

    def test_missing_legacy_manifest_and_changed_registry_fail_closed(self):
        binding, data = preserved_legacy_archive(missing_legacy=True)
        with self.assertRaises(Exception):
            daily_backup.verify_bound_combined_archive(io.BytesIO(data), files.Limits(1000000),
                                                            binding, profile="daily-simulation")
        with self.assertRaisesRegex(Exception, "INACTIVE_BACKUP_LEGACY_APPROVAL"):
            daily_backup.legacy_approved_record(LEGACY_REGISTRY + b" ")

    def test_minimal_v3_archive_retains_its_existing_validation(self):
        binding, evidence = evidence_fixture()
        data = archive("daily-simulation", evidence)
        self.assertEqual(daily_backup.verify_bound_combined_archive(
            io.BytesIO(data), files.Limits(1000000), binding, profile="daily-simulation"),
            ops.verify_simulation_archive(io.BytesIO(data), files.Limits(1000000), binding,
                                           profile="daily-simulation"))


class InactiveVerificationHandoffTests(unittest.TestCase):
    def fixture(self, record=None):
        record = record if record is not None else {
            "phase": "switched", "source_commit": fixtures.COMMIT, "target_commit": fixtures.COMMIT}
        context, database, docker, sim_docker = object(), object(), object(), object()
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        read = stack.enter_context(mock.patch.object(daily_backup.simulation, "_handoff_read", return_value=record))
        inspect = stack.enter_context(mock.patch.object(daily_backup.simulation, "_handoff_context",
            return_value=(context, database, object())))
        stopped = stack.enter_context(mock.patch.object(daily_backup.simulation, "_handoff_stopped"))
        write = stack.enter_context(mock.patch.object(daily_backup.simulation, "_pending_write"))
        remove = stack.enter_context(mock.patch.object(daily_backup.simulation, "_pending_remove"))
        args = ("/synthetic", "/synthetic/releases/" + fixtures.COMMIT, fixtures.COMMIT, docker, sim_docker)
        return record, context, database, args, read, inspect, stopped, write, remove

    def test_exact_stopped_handoff_is_checked_before_and_after_readonly_verification(self):
        record, context, database, args, read, inspect, stopped, write, remove = self.fixture()
        with daily_backup.inactive_verification_context(*args) as actual:
            self.assertEqual(actual, (context, database))
            self.assertEqual(stopped.call_count, 1)
        inspect.assert_called_once_with(*args, record)
        self.assertEqual(stopped.call_count, 2)
        self.assertEqual(read.call_count, 2)
        write.assert_not_called()
        remove.assert_not_called()

    def test_missing_crosscommit_or_nonsettled_handoff_is_rejected(self):
        for record in (None, {"phase": "prepared", "source_commit": fixtures.COMMIT,
                             "target_commit": fixtures.COMMIT},
                       {"phase": "switched", "source_commit": "b" * 40,
                        "target_commit": fixtures.COMMIT}):
            with self.subTest(record=record), contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.object(daily_backup.simulation, "_handoff_read", return_value=record))
                inspect = stack.enter_context(mock.patch.object(daily_backup.simulation, "_handoff_context"))
                with self.assertRaisesRegex(Exception, "PREACTIVATION_HANDOFF"):
                    with daily_backup.inactive_verification_context("/synthetic", "/synthetic/releases/" +
                            fixtures.COMMIT, fixtures.COMMIT, object(), object()):
                        self.fail("unproved handoff admitted")
                inspect.assert_not_called()

    def test_existing_manifest_binding_and_start_pending_rejections_propagate(self):
        _, _, _, args, _, inspect, _, _, _ = self.fixture()
        inspect.side_effect = daily_backup.simulation.OperationError("SIMULATION_OPERATION_HANDOFF")
        with self.assertRaisesRegex(Exception, "SIMULATION_OPERATION_HANDOFF"):
            with daily_backup.inactive_verification_context(*args):
                self.fail("invalid pinned context admitted")

    def test_changed_stopped_generation_is_rejected_before_restore(self):
        _, _, _, args, _, _, stopped, _, _ = self.fixture()
        stopped.side_effect = daily_backup.simulation.OperationError("SIMULATION_OPERATION_GENERATION")
        with self.assertRaisesRegex(Exception, "SIMULATION_OPERATION_GENERATION"):
            with daily_backup.inactive_verification_context(*args):
                self.fail("changed generation admitted")

    def test_journal_change_during_verify_is_rejected_without_consuming_it(self):
        record, _, _, args, read, _, _, write, remove = self.fixture()
        read.side_effect = [record, dict(record, phase="api-starting")]
        with self.assertRaisesRegex(Exception, "PREACTIVATION_HANDOFF"):
            with daily_backup.inactive_verification_context(*args):
                pass
        write.assert_not_called()
        remove.assert_not_called()


class NightlyCombinedRollingPruneTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.uid, self.gid = os.geteuid(), os.getegid()
        self.latest_uid = 0
        self.free_bytes = 1024 * 1024
        self.complete_bytes = daily_backup.NIGHTLY_COMBINED_FORMAT.encode("ascii") + b"\n"
        self.values = {
            "BACKUP_ROOT": str(self.root),
            "METRICS_FILE": str(self.root / "backup.prom"),
            "MAX_TOTAL_BYTES": 100000,
            "MIN_FREE_BYTES": 1000,
            "RETENTION_DAYS": 14,
            "MIN_KEEP": 7,
        }
        self.storage = object.__new__(daily_backup.NightlyDailySimulationStorage)
        daily_backup.Storage.__init__(
            self.storage, self.values, None, SimpleNamespace(commit=fixtures.COMMIT), None
        )

        install = daily_backup.install
        child = install.child_directory
        dir_info = install.directory_info
        file_info = install.file_info
        original_stat = os.stat
        test_case = self

        @contextlib.contextmanager
        def open_root(path):
            fd = os.open(path, daily_backup.files.DIRECTORY)
            try:
                yield fd
            finally:
                os.close(fd)

        def read_file(fd, name, _uid=0, _gid=None, mode=None, maximum=install.CONFIG_LIMIT):
            member = os.open(name, daily_backup.files.REGULAR, dir_fd=fd)
            try:
                info = file_info(member, test_case.uid, test_case.gid, mode)
                if info.st_size > maximum:
                    install.reject("DAILY_INSTALL_SIZE")
                return os.read(member, maximum + 1)
            finally:
                os.close(member)

        def stat_with_fixture_owner(path, *args, **kwargs):
            info = original_stat(path, *args, **kwargs)
            if path == "latest" and kwargs.get("dir_fd") is not None and kwargs.get("follow_symlinks") is False:
                return SimpleNamespace(st_mode=info.st_mode, st_uid=test_case.latest_uid)
            return info

        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.object(install, "root_directory", side_effect=open_root))
        stack.enter_context(mock.patch.object(
            install, "child_directory",
            side_effect=lambda parent, name, _uid, _gid, mode: child(parent, name, self.uid, self.gid, mode),
        ))
        stack.enter_context(mock.patch.object(
            install, "directory_info",
            side_effect=lambda fd, _uid=0, _gid=None, mode=None: dir_info(fd, self.uid, self.gid, mode),
        ))
        stack.enter_context(mock.patch.object(
            install, "file_info",
            side_effect=lambda fd, _uid=0, _gid=None, mode=None: file_info(fd, self.uid, self.gid, mode),
        ))
        stack.enter_context(mock.patch.object(install, "read_file", side_effect=read_file))
        stack.enter_context(mock.patch.object(os, "stat", side_effect=stat_with_fixture_owner))
        self.usage_mock = stack.enter_context(mock.patch.object(
            daily_backup.shutil, "disk_usage",
            side_effect=lambda _path: SimpleNamespace(free=self.free_bytes),
        ))

    def set_names(self):
        return sorted(p.name for p in self.root.iterdir() if p.name.startswith("backup-"))

    def make_set(self, days_ago, *, payload=b"fixture-payload", prefix="backup-nightly-combined-",
                 complete=None, set_latest=True, omit_complete=False, hours_offset=0):
        now = datetime.datetime.now(datetime.timezone.utc)
        stamp = (now - datetime.timedelta(days=days_ago, hours=hours_offset)).strftime("%Y%m%dT%H%M%SZ")
        name = f"{prefix}{stamp}-{fixtures.COMMIT}"
        path = self.root / name
        path.mkdir(mode=0o700)
        total = 0
        for member in (*daily_backup.MEMBERS, "metadata.json"):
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
            latest = self.root / "latest"
            if latest.is_symlink() or latest.exists():
                latest.unlink()
            latest.symlink_to(name)
        return name, total

    def make_staged(self, payload=b"fixture-payload", *, parent_name=".simulation-capture-active"):
        staging = self.root / parent_name
        staging.mkdir(mode=0o700, exist_ok=True)
        staged = staging / "set"
        staged.mkdir(mode=0o700)
        total = len(self.complete_bytes)
        for member in (*daily_backup.MEMBERS, "metadata.json"):
            target = staged / member
            target.write_bytes(payload)
            target.chmod(0o600)
            total += len(payload)
        return staging, staged, total

    def test_age_over_retention_days_evicts_oldest_while_preserving_min_keep(self):
        ages = [20, 19, 18, 17, 6, 5, 4, 3, 2, 1]
        created = [self.make_set(age) for age in ages]
        names = [n for n, _ in created]
        unit = created[0][1]
        self.values["MAX_TOTAL_BYTES"] = unit * 20
        count, total = daily_backup._nightly_combined_prune(self.storage)
        self.assertEqual((count, total), (7, unit * 7))
        self.assertEqual(self.set_names(), sorted(names[3:]))
        self.assertEqual(os.readlink(self.root / "latest"), names[-1])

        shutil.rmtree(self.root)
        self.root.mkdir(mode=0o700)
        old_seven = [self.make_set(age)[0] for age in [25, 24, 23, 22, 21, 20, 19]]
        count, total = daily_backup._nightly_combined_prune(self.storage)
        self.assertEqual((count, total), (7, unit * 7))
        self.assertEqual(self.set_names(), sorted(old_seven))
        self.assertEqual(os.readlink(self.root / "latest"), old_seven[-1])

        shutil.rmtree(self.root)
        self.root.mkdir(mode=0o700)
        mixed = [self.make_set(age)[0] for age in [16, 10, 9, 8, 7, 6, 5, 4, 3]]
        count, total = daily_backup._nightly_combined_prune(self.storage)
        self.assertEqual((count, total), (8, unit * 8))
        self.assertEqual(self.set_names(), sorted(mixed[1:]))
        self.assertEqual(os.readlink(self.root / "latest"), mixed[-1])

    def test_total_over_cap_within_retention_days_evicts_oldest_first_preserving_min_keep(self):
        created = [self.make_set(age) for age in [10, 9, 8, 7, 6, 5, 4, 3, 2, 1]]
        names = [n for n, _ in created]
        unit = created[0][1]
        self.values["MAX_TOTAL_BYTES"] = unit * 8
        count, total = daily_backup._nightly_combined_prune(self.storage)
        self.assertEqual((count, total), (8, unit * 8))
        self.assertEqual(self.set_names(), sorted(names[2:]))
        self.assertEqual(os.readlink(self.root / "latest"), names[-1])

        self.values["MAX_TOTAL_BYTES"] = unit * 7
        count, total = daily_backup._nightly_combined_prune(self.storage)
        self.assertEqual((count, total), (7, unit * 7))
        self.assertEqual(self.set_names(), sorted(names[3:]))
        self.assertEqual(os.readlink(self.root / "latest"), names[-1])

    def test_newest_min_keep_exceeding_cap_fails_closed_before_publish_with_zero_deletions(self):
        created = [self.make_set(age) for age in [10, 9, 8, 7, 6, 5, 4, 3]]
        names = [n for n, _ in created]
        unit = created[0][1]
        marker = len(self.complete_bytes)

        self.values["MAX_TOTAL_BYTES"] = unit * 6 + marker
        self.free_bytes = self.values["MIN_FREE_BYTES"] - 10
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "PREACTIVATION_RETENTION_LIMIT"):
            daily_backup._nightly_combined_preflight_capacity(self.storage)
        self.assertEqual(self.set_names(), sorted(names))
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "PREACTIVATION_RETENTION_LIMIT"):
            daily_backup._nightly_combined_prepare_capacity(self.storage)
        self.assertEqual(self.set_names(), sorted(names))

        self.free_bytes = 1024 * 1024
        _, staged, staged_bytes = self.make_staged(payload=b"X" * 200)
        self.values["MAX_TOTAL_BYTES"] = unit * 6 + staged_bytes - 1
        daily_backup._nightly_combined_preflight_capacity(self.storage)
        daily_backup._nightly_combined_prepare_capacity(self.storage)
        self.assertEqual(self.set_names(), sorted(names))
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "PREACTIVATION_RETENTION_LIMIT"):
            daily_backup._nightly_combined_pre_publish_capacity(self.storage, staged)
        self.assertEqual(self.set_names(), sorted(names))
        self.assertFalse((staged / "COMPLETE").exists())
        self.assertEqual(os.readlink(self.root / "latest"), names[-1])

        self.values["MAX_TOTAL_BYTES"] = unit * 6 + staged_bytes
        self.assertEqual(daily_backup._nightly_combined_pre_publish_capacity(self.storage, staged), staged_bytes)

        self.values["MAX_TOTAL_BYTES"] = unit * 7 - 1
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_RETENTION_CAP"):
            daily_backup._nightly_combined_prune(self.storage)
        self.assertEqual(self.set_names(), sorted(names))

    def test_pre_capture_free_space_reclaims_minimum_oldest_above_min_keep_or_fails_closed(self):
        created = [self.make_set(age) for age in [10, 9, 8, 7, 6, 5, 4, 3, 2, 1]]
        names = [n for n, _ in created]
        unit = created[0][1]
        marker = len(self.complete_bytes)
        needed = self.values["MIN_FREE_BYTES"] + marker
        self.values["MAX_TOTAL_BYTES"] = unit * 20

        def current_on_disk():
            return sum(
                f.stat().st_size
                for d in self.root.iterdir()
                if d.is_dir() and d.name.startswith("backup-")
                for f in d.iterdir()
            )

        initial_disk = current_on_disk()
        deficit = int(unit * 1.5)
        base_free = needed - deficit
        self.usage_mock.side_effect = lambda _path: SimpleNamespace(
            free=base_free + (initial_disk - current_on_disk())
        )

        daily_backup._nightly_combined_preflight_capacity(self.storage)
        self.assertEqual(self.set_names(), sorted(names))

        daily_backup._nightly_combined_prepare_capacity(self.storage)
        self.assertEqual(self.set_names(), sorted(names[2:]))
        self.assertEqual(os.readlink(self.root / "latest"), names[-1])

        daily_backup._nightly_combined_prepare_capacity(self.storage)
        self.assertEqual(self.set_names(), sorted(names[2:]))

        remaining_before = self.set_names()
        disk_before = current_on_disk()
        self.usage_mock.side_effect = lambda _path: SimpleNamespace(
            free=needed - unit - 1 + (disk_before - current_on_disk())
        )
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_SPACE"):
            daily_backup._nightly_combined_preflight_capacity(self.storage)
        self.assertEqual(self.set_names(), remaining_before)
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_SPACE"):
            daily_backup._nightly_combined_prepare_capacity(self.storage)
        self.assertEqual(self.set_names(), remaining_before)

        self.usage_mock.side_effect = lambda _path: SimpleNamespace(free=needed - unit)
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_SPACE"):
            daily_backup._nightly_combined_prepare_capacity(self.storage)
        self.assertEqual(len(self.set_names()), 7)
        self.assertEqual(os.readlink(self.root / "latest"), names[-1])

    def test_safety_fences_protect_latest_staging_verifier_incomplete_tampered_and_foreign(self):
        (self.root / "latest").symlink_to("backup-nightly-combined-20260101T000000Z-" + fixtures.COMMIT)
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_LATEST"):
            daily_backup._nightly_combined_preflight_capacity(self.storage)
        (self.root / "latest").unlink()
        daily_backup._nightly_combined_preflight_capacity(self.storage)
        daily_backup._nightly_combined_prepare_capacity(self.storage)

        created = [self.make_set(age) for age in [20, 19, 6, 5, 4, 3, 2, 1]]
        names = [n for n, _ in created]

        staging, staged, _ = self.make_staged()
        daily_backup._nightly_combined_preflight_capacity(self.storage)
        daily_backup._nightly_combined_prepare_capacity(self.storage)
        daily_backup._nightly_combined_pre_publish_capacity(self.storage, staged)
        count, _ = daily_backup._nightly_combined_prune(self.storage)
        self.assertEqual(count, 7)
        self.assertTrue(staging.exists() and staged.exists())
        shutil.rmtree(staging)

        extra_old, _ = self.make_set(25, set_latest=False)
        before_sets = self.set_names()

        verifier = self.root / ("daily-verifier-" + "a" * 32 + ".json")
        verifier.write_bytes(b"{}")
        verifier.chmod(0o600)
        for fn in (
            lambda: daily_backup._nightly_combined_preflight_capacity(self.storage),
            lambda: daily_backup._nightly_combined_prepare_capacity(self.storage),
            lambda: daily_backup._nightly_combined_prune(self.storage),
        ):
            with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_VERIFY_PENDING"):
                fn()
        self.assertEqual(self.set_names(), before_sets)
        verifier.unlink()

        latest = self.root / "latest"
        latest.unlink()
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_LATEST"):
            daily_backup._nightly_combined_prune(self.storage)
        latest.symlink_to(extra_old)
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_LATEST"):
            daily_backup._nightly_combined_prune(self.storage)
        latest.unlink()
        latest.symlink_to(names[-1])
        self.latest_uid = 1000
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_LATEST"):
            daily_backup._nightly_combined_prune(self.storage)
        self.latest_uid = 0
        self.assertEqual(self.set_names(), before_sets)

        latest_entry = self.storage.sets()[-1]
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_LATEST"):
            daily_backup._delete_complete_set(
                self.storage, latest_entry,
                expected_complete=self.complete_bytes, protected_latest=names[-1],
            )
        self.assertTrue((self.root / names[-1]).exists())

        oldest_entry = self.storage.sets()[0]
        complete_file = self.root / oldest_entry["name"] / "COMPLETE"
        complete_file.write_bytes(b"TAMPERED\n")
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_SET_INCOMPLETE"):
            daily_backup._delete_complete_set(
                self.storage, oldest_entry,
                expected_complete=self.complete_bytes, protected_latest=names[-1],
            )
        self.assertTrue((self.root / oldest_entry["name"]).exists())
        complete_file.write_bytes(self.complete_bytes)

        added_member = self.root / oldest_entry["name"] / "stray"
        added_member.write_bytes(b"stray")
        added_member.chmod(0o600)
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_PRUNE_CHANGED"):
            daily_backup._delete_complete_set(
                self.storage, oldest_entry,
                expected_complete=self.complete_bytes, protected_latest=names[-1],
            )
        self.assertTrue((self.root / oldest_entry["name"]).exists())
        added_member.unlink()

        complete_file.unlink()
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_SET_MEMBERS"):
            daily_backup._nightly_combined_prune(self.storage)
        self.assertEqual(self.set_names(), before_sets)
        complete_file.write_bytes(self.complete_bytes)
        complete_file.chmod(0o600)

        sentinel = self.root / "external-sentinel"
        sentinel.write_bytes(b"keep")
        unexpected = self.root / extra_old / "unexpected"
        unexpected.symlink_to(sentinel)
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_SET_MEMBERS"):
            daily_backup._nightly_combined_prune(self.storage)
        self.assertEqual(self.set_names(), before_sets)
        self.assertEqual(sentinel.read_bytes(), b"keep")
        unexpected.unlink()
        sentinel.unlink()

        foreign_daily, _ = self.make_set(
            30, prefix="backup-daily-", complete=daily_backup.FORMAT.encode("ascii") + b"\n", set_latest=False
        )
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "PREACTIVATION_SEPARATE_ROOT"):
            daily_backup._nightly_combined_prune(self.storage)
        self.assertTrue((self.root / extra_old).exists())
        shutil.rmtree(self.root / foreign_daily)

        foreign_paper = self.root / ("backup-paper-20260101T000000Z-" + fixtures.COMMIT)
        foreign_paper.mkdir(mode=0o700)
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "PREACTIVATION_SEPARATE_ROOT"):
            daily_backup._nightly_combined_prune(self.storage)
        self.assertTrue((self.root / extra_old).exists())
        foreign_paper.rmdir()

        foreign_inactive, _ = self.make_set(
            30, prefix="backup-inactive-simulation-",
            complete=daily_backup.INACTIVE_SIMULATION_FORMAT.encode("ascii") + b"\n", set_latest=False
        )
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "PREACTIVATION_SEPARATE_ROOT"):
            daily_backup._nightly_combined_prune(self.storage)
        self.assertTrue((self.root / extra_old).exists())
        shutil.rmtree(self.root / foreign_inactive)

        self.values["MIN_KEEP"] = 1
        latest.unlink()
        latest.symlink_to(extra_old)
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_LATEST"):
            self.storage.prune()
        self.assertEqual(self.set_names(), before_sets)
        latest.unlink()
        latest.symlink_to(names[-1])
        self.values["MIN_KEEP"] = 7
        self.values["MAX_TOTAL_BYTES"] = 1
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_RETENTION_CAP"):
            self.storage.prune()
        self.assertEqual(self.set_names(), before_sets)

    def test_min_keep_one_and_lock_file_in_backup_root(self):
        lock_file = self.root / "backup-nightly.lock"
        lock_file.write_bytes(b"")
        lock_file.chmod(0o600)
        self.values["LOCK_FILE"] = str(lock_file)
        self.values["MIN_KEEP"] = 1

        created = [self.make_set(age) for age in [20, 19, 1]]
        names = [n for n, _ in created]
        unit = created[0][1]
        self.values["MAX_TOTAL_BYTES"] = unit

        daily_backup._nightly_combined_preflight_capacity(self.storage)
        daily_backup._nightly_combined_prepare_capacity(self.storage)
        staging, staged, staged_bytes = self.make_staged()
        self.assertEqual(daily_backup._nightly_combined_pre_publish_capacity(self.storage, staged), staged_bytes)
        shutil.rmtree(staging)

        count, total = daily_backup._nightly_combined_prune(self.storage)
        self.assertEqual((count, total), (1, unit))
        self.assertEqual(self.set_names(), [names[-1], "backup-nightly.lock"])
        self.assertEqual(os.readlink(self.root / "latest"), names[-1])

        lock_file.unlink()
        lock_file.symlink_to(self.root / "latest")
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "PREACTIVATION_SEPARATE_ROOT"):
            daily_backup._nightly_combined_preflight_capacity(self.storage)

    def test_inactive_simulation_backup_remains_strictly_non_pruning(self):
        storage = object.__new__(daily_backup.InactiveDailySimulationStorage)
        values = {
            "BACKUP_ROOT": str(self.root),
            "MAX_TOTAL_BYTES": 100000,
            "MIN_FREE_BYTES": 1000,
            "RETENTION_DAYS": 14,
            "MIN_KEEP": 7,
        }
        daily_backup.Storage.__init__(storage, values, None, SimpleNamespace(commit=fixtures.COMMIT), None)
        marker = daily_backup.INACTIVE_SIMULATION_FORMAT.encode("ascii") + b"\n"
        created = [
            self.make_set(age, prefix="backup-inactive-simulation-", complete=marker)
            for age in [30, 29, 28, 27, 26, 25, 24, 23, 22, 21]
        ]
        names = [n for n, _ in created]
        unit = created[0][1]
        values["MAX_TOTAL_BYTES"] = unit * 10
        with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "PREACTIVATION_RETENTION_LIMIT"):
            daily_backup.inactive_simulation_capacity(storage)
        self.assertEqual(self.set_names(), sorted(names))
        values["MAX_TOTAL_BYTES"] = unit * 12
        daily_backup.inactive_simulation_capacity(storage)
        _, staged, _ = self.make_staged()
        count, _total = daily_backup.inactive_simulation_capacity(storage, staged=staged)
        self.assertEqual(count, 11)
        self.assertEqual(self.set_names(), sorted(names))

        binding, _ = evidence_fixture()
        policy_sha = "sha256:" + "a" * 64
        dates = ("2026-10-21", "2026-10-22")
        daily_config = {
            "owner": "00000000-0000-4000-8000-000000000001",
            "policy_sha256": policy_sha,
            "first_auto_session": dates[1],
        }
        daily_db = {
            "schema": "lagrange-daily-backup-db-v1",
            "control": {
                "enabled": False, "activation_epoch": 0,
                "owner_user_id": daily_config["owner"], "policy_sha256": policy_sha,
                "first_auto_session": dates[0], "trigger_version": "owner-beta-daily-trigger-v1",
            },
            "run_count": 0, "admissions": [], "verified_frontiers": [],
            "tables": [{"name": n, "row_count": int(n == "owner_beta_daily_control"), "sha256": policy_sha}
                       for n in sorted(files.AUDIT_TABLES)],
        }
        operation = SimpleNamespace(
            required=True, binding=binding, source_release="/release", target_release="/release",
            install_root="/install", project="synthetic", values={},
        )
        context = SimpleNamespace(release="/release", commit=binding.commit, values={}, images={"api-server": "img"})
        database = mock.Mock()
        database.backup_audit.return_value = daily_db
        mock_storage = mock.Mock()
        mock_storage.limits = files.Limits(100000)
        mock_storage.capture_simulation.return_value = contextlib.nullcontext((Path("/src"), Path("/dst"), "set"))
        worker = SimpleNamespace(running=False, generation=None)
        record = {"phase": "fencing", "api_generation": ["a" * 64, "c", "s", 0], "worker_generation": None}
        snapshot = mock.Mock()
        snapshot.manifest.return_value = b"{}"
        with contextlib.ExitStack() as stack:
            for owner, attr, value in (
                (daily_backup, "inactive_simulation_tool", None),
                (daily_backup, "simulation_daily_binding", (SimpleNamespace(config_sha256=policy_sha), daily_config)),
                (daily_backup.ops, "read_manifest", {"owner-beta-runner": "sha256:" + "a" * 64}),
                (daily_backup, "preactivation_stopped_cohort", {}),
                (daily_backup, "InactiveDailySimulationStorage", mock_storage),
                (daily_backup.simulation, "simulation_audit", "sha256:" + "c" * 64),
                (daily_backup.simulation.runtime, "capture", worker),
                (daily_backup.simulation, "_capture_fencing", (record, worker)),
                (daily_backup.simulation, "_pending_write", None),
                (daily_backup.simulation, "_retry_fencing", dict(record, phase="prepared")),
                (daily_backup.simulation, "_handoff_stopped", None),
                (daily_backup, "publication_fence", contextlib.nullcontext()),
                (daily_backup, "simulation_snapshot", contextlib.nullcontext(snapshot)),
                (daily_backup, "roots", []),
                (daily_backup.files, "database_references", {}),
                (daily_backup.simulation, "verify_fence", None),
                (daily_backup.simulation, "verify_drained", None),
            ):
                stack.enter_context(mock.patch.object(owner, attr, return_value=value))
            cap = stack.enter_context(mock.patch.object(daily_backup, "inactive_simulation_capacity", return_value=(11, 1100)))
            prep = stack.enter_context(mock.patch.object(daily_backup, "_nightly_combined_prepare_capacity"))
            prepub = stack.enter_context(mock.patch.object(daily_backup, "_nightly_combined_pre_publish_capacity"))
            prune = stack.enter_context(mock.patch.object(daily_backup, "_nightly_combined_prune"))
            result = daily_backup.inactive_simulation_run(
                operation, context, database, mock.Mock(), mock.Mock(),
                {"BACKUP_ROOT": str(self.root), "METRICS_FILE": str(self.root / "backup.prom"), "DATA_ROOT": "/data"},
                tool_commit=binding.commit, tool_hash=None, verifier_root=None,
                action="inactive-simulation-backup", expected_dates=dates,
                stopped_worker_commit=binding.commit, nightly=None,
            )
            self.assertEqual(result, "INACTIVE_SIMULATION_VERIFIED_DISABLED")
            self.assertEqual(cap.call_count, 2)
            prep.assert_not_called()
            prepub.assert_not_called()
            prune.assert_not_called()
            mock_storage.prune.assert_not_called()
            mock_storage.publish.assert_called_once()
            mock_storage.metrics.assert_called_once_with(11, 1100, mock.ANY)

    def test_nightly_combined_orchestration_order_and_failure_never_publishes_or_prunes(self):
        binding, _ = evidence_fixture()
        policy_sha = "sha256:" + "a" * 64
        expected_date = "2026-11-25"
        daily_config = {
            "owner": "00000000-0000-4000-8000-000000000001",
            "policy_sha256": policy_sha,
            "first_auto_session": expected_date,
        }
        daily_db = {
            "schema": "lagrange-daily-backup-db-v1",
            "control": {
                "enabled": True,
                "activation_epoch": 4,
                "owner_user_id": daily_config["owner"],
                "policy_sha256": policy_sha,
                "first_auto_session": expected_date,
                "trigger_version": "owner-beta-daily-trigger-v1",
            },
            "run_count": 0,
            "admissions": [],
            "verified_frontiers": [],
            "tables": [],
        }
        daily_binding = SimpleNamespace(config_sha256=policy_sha)
        operation = SimpleNamespace(
            required=True, binding=binding, source_release="/release", target_release="/release",
            install_root="/install", project="synthetic", values={},
        )
        context = SimpleNamespace(
            release="/release", commit=binding.commit, values={}, images={"api-server": "image"},
        )
        backup_cfg = {
            "BACKUP_ROOT": str(self.root),
            "METRICS_FILE": str(self.root / "backup.prom"),
            "DATA_ROOT": "/data",
            "MAX_TOTAL_BYTES": 100000,
            "MIN_FREE_BYTES": 1000,
            "RETENTION_DAYS": 14,
            "MIN_KEEP": 7,
        }

        for scenario in ("success", "capture_fail", "pre_publish_fail"):
            with self.subTest(scenario=scenario), contextlib.ExitStack() as stack:
                events = []
                database = mock.Mock()
                database.nightly_state.return_value = (True, 4)
                database.backup_audit.return_value = daily_db
                storage = mock.Mock()
                storage.values = backup_cfg
                storage.limits = files.Limits(100000)

                @contextlib.contextmanager
                def capture_sim(*_args):
                    events.append("capture")
                    if scenario == "capture_fail":
                        raise daily_backup.runtime.RuntimeErrorCode("DAILY_BACKUP_FIXTURE_CAPTURE")
                    try:
                        yield Path("/staged/set"), Path("/root/final"), "backup-nightly-combined-set"
                    finally:
                        events.append("staging_exit")

                storage.capture_simulation.side_effect = capture_sim
                storage.publish.side_effect = lambda *_a: events.append("publish")
                storage.metrics.side_effect = lambda count, total, _dur: events.append(("metrics", count, total))

                worker = SimpleNamespace(running=False, generation=None)
                record = {
                    "phase": "fencing",
                    "api_generation": ["a" * 64, "created", "started", 0],
                    "worker_generation": None,
                }
                prepared = dict(record, phase="prepared")
                snapshot = mock.Mock()
                snapshot.manifest.return_value = b"{}"

                def prepare_cap(arg):
                    self.assertIs(arg, storage)
                    events.append("prepare_capacity")

                def pre_publish_cap(arg, src):
                    self.assertIs(arg, storage)
                    self.assertEqual(src, Path("/staged/set"))
                    events.append("pre_publish_capacity")
                    if scenario == "pre_publish_fail":
                        raise daily_backup.runtime.RuntimeErrorCode("PREACTIVATION_RETENTION_LIMIT")
                    return 512

                def do_prune(arg):
                    self.assertIs(arg, storage)
                    events.append("prune")
                    return (7, 3584)

                def capture_fence(*_args):
                    events.append("fence")
                    return record, worker

                for owner, attr, value in (
                    (daily_backup, "inactive_simulation_tool", None),
                    (daily_backup, "simulation_daily_binding", (daily_binding, daily_config)),
                    (daily_backup.ops, "read_manifest", {"owner-beta-runner": "sha256:" + "a" * 64}),
                    (daily_backup, "preactivation_stopped_cohort",
                     {s: ("a" * 64, "c", "s", 0) for s in daily_backup.runtime.SERVICES}),
                    (daily_backup.runtime, "unchanged", {}),
                    (daily_backup.runtime, "verify_policy", None),
                    (daily_backup, "NightlyDailySimulationStorage", storage),
                    (daily_backup.simulation, "simulation_audit", "sha256:" + "c" * 64),
                    (daily_backup.simulation.runtime, "capture", worker),
                    (daily_backup.simulation, "_pending_write", None),
                    (daily_backup.simulation, "_retry_fencing", prepared),
                    (daily_backup.simulation, "_handoff_stopped", None),
                    (daily_backup, "publication_fence", contextlib.nullcontext()),
                    (daily_backup, "simulation_snapshot", contextlib.nullcontext(snapshot)),
                    (daily_backup, "roots", []),
                    (daily_backup.simulation, "verify_fence", None),
                    (daily_backup.simulation, "verify_drained", None),
                ):
                    stack.enter_context(mock.patch.object(owner, attr, return_value=value))
                stack.enter_context(mock.patch.object(daily_backup.simulation, "_capture_fencing", side_effect=capture_fence))
                stack.enter_context(mock.patch.object(daily_backup, "_nightly_combined_prepare_capacity", side_effect=prepare_cap))
                stack.enter_context(mock.patch.object(daily_backup, "_nightly_combined_pre_publish_capacity", side_effect=pre_publish_cap))
                stack.enter_context(mock.patch.object(daily_backup, "_nightly_combined_prune", side_effect=do_prune))

                def run():
                    return daily_backup.inactive_simulation_run(
                        operation, context, database, mock.Mock(), mock.Mock(), backup_cfg,
                        tool_commit=binding.commit, tool_hash=None, verifier_root=None,
                        action="nightly-combined-backup", expected_dates=(expected_date, expected_date),
                        stopped_worker_commit=binding.commit, nightly=(True, 4),
                    )

                if scenario == "success":
                    self.assertEqual(run(), "NIGHTLY_COMBINED_VERIFIED_SOURCE_UNCHANGED")
                    self.assertEqual(events, [
                        "prepare_capacity", "fence", "capture", "pre_publish_capacity",
                        "publish", "staging_exit", "prune", ("metrics", 7, 3584),
                    ])
                elif scenario == "capture_fail":
                    with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "DAILY_BACKUP_FIXTURE_CAPTURE"):
                        run()
                    self.assertEqual(events, ["prepare_capacity", "fence", "capture"])
                    storage.publish.assert_not_called()
                    storage.metrics.assert_not_called()
                else:
                    with self.assertRaisesRegex(daily_backup.runtime.RuntimeErrorCode, "PREACTIVATION_RETENTION_LIMIT"):
                        run()
                    self.assertEqual(events, [
                        "prepare_capacity", "fence", "capture", "pre_publish_capacity", "staging_exit",
                    ])
                    storage.publish.assert_not_called()
                    storage.metrics.assert_not_called()

    def test_nightly_combined_preflight_calls_readonly_preflight_capacity_only(self):
        install_root = "/synthetic/install"
        release = install_root + "/releases/" + fixtures.COMMIT
        expected_date = "2026-11-25"
        values = {"LAGRANGE_CODE_COMMIT": fixtures.COMMIT}
        backup_cfg = {
            "MAX_TOTAL_BYTES": 100000,
            "MIN_FREE_BYTES": 1000,
            "RETENTION_DAYS": 14,
            "MIN_KEEP": 7,
            "DAILY_BACKUP_TOOL_COMMIT": fixtures.COMMIT,
            "DAILY_BACKUP_TOOL_MANIFEST": "sha256:" + "d" * 64,
        }
        with contextlib.ExitStack() as stack:
            def patch(obj, name, **kwargs):
                return stack.enter_context(mock.patch.object(obj, name, **kwargs))

            patch(daily_backup, "ROOT", new=release)
            patch(daily_backup.install, "require_root")
            patch(daily_backup.os, "umask")
            patch(daily_backup.ops.policy, "validate_current_release")
            tool = mock.Mock()
            tool.read_manifest.return_value = "sha256:" + "d" * 64
            patch(daily_backup, "local", return_value=tool)
            patch(daily_backup.ops, "read_manifest", return_value={"db-migrate": "fixture"})
            patch(daily_backup.ops, "project_binding", return_value=("synthetic", "absent"))
            patch(daily_backup.ops, "read_context", return_value=(values, []))
            patch(daily_backup.ops, "reject_ambient")
            patch(daily_backup, "config_file", return_value=backup_cfg)
            patch(daily_backup, "paper_capture_release_lock", return_value=contextlib.nullcontext(17))
            paper = patch(daily_backup, "_paper_backup_module").return_value
            paper.inspect_nightly_paper.return_value = "LEGACY_EMPTY"
            patch(daily_backup.runtime, "Docker")
            database = patch(daily_backup.ops, "Database").return_value
            database.nightly_state.return_value = (True, 4)
            patch(daily_backup, "simulation_daily_binding", return_value=(object(), {}))
            storage = patch(daily_backup, "Storage").return_value
            preflight_cap = patch(daily_backup, "_nightly_combined_preflight_capacity")
            prepare_cap = patch(daily_backup, "_nightly_combined_prepare_capacity")
            prune_cap = patch(daily_backup, "_nightly_combined_prune")
            patch(daily_backup.simulation, "_configured", return_value=True)
            patch(daily_backup.simulation, "_floor_present", return_value=True)
            patch(daily_backup.simulation.release, "reader_guard")
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                status = daily_backup.main([
                    "--operation", "nightly-combined-backup", "--mode", "preflight",
                    "--install-root", install_root, "--application-release", release,
                    "--expected-db-first-session", expected_date,
                    "--expected-config-first-session", expected_date,
                    "--stopped-worker-from-commit", fixtures.COMMIT,
                ])
            self.assertEqual(status, 0, err.getvalue())
            self.assertEqual(out.getvalue(), "DAILY_BACKUP: PREFLIGHT\n")
            preflight_cap.assert_called_once_with(storage)
            prepare_cap.assert_not_called()
            prune_cap.assert_not_called()


if __name__ == "__main__":
    unittest.main()

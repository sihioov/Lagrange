#!/usr/bin/env python3
"""Nonprivileged decision tests. None constitutes genuine fixture evidence."""
import importlib.util
import ast
import inspect
import contextlib
import fcntl
import io
import json
import tempfile
import types
import os
import pathlib
import select
import struct
import subprocess
import sys
import textwrap
import time
import unittest
from unittest import mock

sys.dont_write_bytecode = True
PATH = pathlib.Path(__file__).with_name("owner-beta-paper-genuine-fixture.py")
SPEC = importlib.util.spec_from_file_location("genuine_fixture_unit", PATH)
fixture = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = fixture
SPEC.loader.exec_module(fixture)
faults = fixture.faults


class BackupRestartJournalTests(unittest.TestCase):
    @contextlib.contextmanager
    def journal_lock(self):
        parent = pathlib.Path(tempfile.gettempdir()).resolve()
        parent_info = parent.stat()

        class JournalStat:
            def __init__(self, source):
                self.source = source
                self.st_uid = self.st_gid = 0
                self.st_mode = source.st_mode
                if (source.st_dev, source.st_ino) == (parent_info.st_dev, parent_info.st_ino):
                    self.st_mode &= ~0o022

            def __getattr__(self, name):
                return getattr(self.source, name)

        class JournalOS:
            def fstat(self, fd):
                return JournalStat(os.fstat(fd))

            def stat(self, *args, **kwargs):
                return JournalStat(os.stat(*args, **kwargs))

            def geteuid(self):
                return 0

            def __getattr__(self, name):
                return getattr(os, name)

        # Adapt only privileged ownership and the sticky tempfile ancestor. All
        # locks, descriptors, link counts, renames and journal checks are real.
        journal = fixture.ops.journal
        with tempfile.TemporaryDirectory(dir=parent) as root, mock.patch.object(journal, "os", JournalOS()):
            fd = os.open(pathlib.Path(root, journal.LOCK_NAME), os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
            try:
                os.fchmod(fd, 0o600)
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                yield pathlib.Path(root), fd
            finally:
                os.close(fd)

    @staticmethod
    def fixture_runner(root, fd, *, original_custody_uncertain=False):
        owner = types.SimpleNamespace(root=root, lock_fd=fd, account="33333333-3333-4333-8333-333333333333",
            context=object(), observer=types.SimpleNamespace(), extractions=contextlib.nullcontext(),
            setup=mock.Mock(), configure=mock.Mock(), cleanup={},
            original_custody_uncertain=original_custody_uncertain,
            dispose=mock.Mock(side_effect=lambda release: release()))
        return fixture.FixtureRunner(None, "a" * 40, b"manifest", mock.Mock(), None), owner

    def test_independent_linked_advance_invalidates_old_floor_open_and_strict_exit(self):
        journal = fixture.ops.journal
        with self.journal_lock() as (root, fd):
            baseline = len(os.listdir("/proc/self/fd"))
            with self.assertRaisesRegex(journal.JournalError, "^JOURNAL_FILE$"):
                with journal.open_journal(str(root), fd, bootstrap=True) as retained:
                    retained.advance_floor(1)
                    floor_fd = retained._floor_fd
                    with journal.open_journal(str(root), fd) as successor:
                        successor.advance_floor(3)
                    self.assertEqual(os.fstat(floor_fd).st_nlink, 0)
                    with self.assertRaisesRegex(journal.JournalError, "^JOURNAL_FILE$"):
                        retained.open("11111111-1111-4111-8111-111111111111")
            self.assertEqual(len(os.listdir("/proc/self/fd")), baseline)
            with journal.open_journal(str(root), fd) as reopened:
                self.assertEqual(reopened.epoch_floor, 3)
            self.assertEqual(len(os.listdir("/proc/self/fd")), baseline)

    def test_fixture_cleanup_reports_stale_floor_without_masking_primary_failure(self):
        journal = fixture.ops.journal
        with self.journal_lock() as (root, fd):
            baseline = len(os.listdir("/proc/self/fd"))
            runner, owner = self.fixture_runner(root, fd, original_custody_uncertain=True)
            primary = fixture.FixtureError("FIXTURE_DEADLINE")
            with mock.patch.object(fixture, "FixtureOwner", return_value=owner), \
                    self.assertRaises(fixture.FixtureError) as error:
                with runner.fixture_case("BACKUP"):
                    with journal.open_journal(str(root), fd) as writer:
                        writer.advance_floor(1)
                    raise primary
            self.assertIs(error.exception, primary)
            self.assertEqual(error.exception.__cause__.code, "JOURNAL_FILE")
            self.assertEqual(runner.cleanups, [])
            self.assertEqual(len(os.listdir("/proc/self/fd")), baseline)

    def test_fixture_releases_original_custody_and_reopens_both_generations(self):
        class Interrupted(Exception):
            pass

        journal = fixture.ops.journal
        for interrupted in (False, True):
            with self.subTest(interrupted=interrupted), self.journal_lock() as (root, fd):
                runner, owner = self.fixture_runner(root, fd)
                baseline = len(os.listdir("/proc/self/fd"))
                expected = self.assertRaises(Interrupted) if interrupted else contextlib.nullcontext()
                with mock.patch.object(fixture, "FixtureOwner", return_value=owner), expected:
                    with runner.fixture_case("BACKUP", case=fixture.BACKUP_RESTART_CASE) as resources:
                        _, _, original, action, _, close_custody = resources
                        store = original._journal
                        store.advance_floor(1)
                        predecessor, head = original.generation, original._last
                        successor = "22222222-2222-4222-8222-222222222222"
                        intent = fixture.canonical(dict(original._intent, generation=successor,
                            request_key=successor + ":begin", predecessor_generation=predecessor,
                            expected_epoch=1, local_epoch_floor=1))
                        close_custody()
                        self.assertTrue(store._closed and original._closed and action._closed)
                        self.assertEqual(len(os.listdir("/proc/self/fd")), baseline)
                        with journal.open_journal(str(root), fd) as writer:
                            with self.assertRaisesRegex(journal.JournalError, "^JOURNAL_CONFLICT$"):
                                writer.bind_caller("fixture:" + predecessor, intent)
                            with contextlib.closing(writer.bind_caller("fixture-restart:" + predecessor, intent)):
                                writer.advance_floor(3)
                        with journal.open_journal(str(root), fd) as reader:
                            self.assertEqual(reader.epoch_floor, 3)
                            with contextlib.closing(reader.open(predecessor)) as retained:
                                self.assertEqual(retained.revalidate(), "INTENT")
                                self.assertEqual(retained._last, head)
                                with self.assertRaisesRegex(journal.JournalError, "^JOURNAL_BUSY$"):
                                    reader.open(successor)
                            with contextlib.closing(reader.open(successor)) as current:
                                self.assertEqual(current._intent["predecessor_generation"], predecessor)
                                self.assertTrue(current._bound)
                                if interrupted:
                                    raise Interrupted
                owner.dispose.assert_called_once()
                self.assertEqual(runner.cleanups, [{"case": fixture.BACKUP_RESTART_CASE}])
                self.assertEqual(len(os.listdir("/proc/self/fd")), baseline)


class FixtureDecisionTests(unittest.TestCase):
    def test_database_start_uses_the_pinned_postgres18_volume_parent(self):
        class ReadyProbe(Exception):
            pass
        with tempfile.TemporaryDirectory() as root:
            owner = object.__new__(fixture.FixtureOwner)
            owner.root = pathlib.Path(root)
            owner.project = "paper-operations-fixture-unit"
            owner.network = owner.pg = owner.observer = None
            owner.network_sent = owner.pg_sent = False
            owner.deadline = mock.Mock()
            owner.deadline.seconds.return_value = 90
            owner.output = mock.Mock(side_effect=["a" * 64, "b" * 64])
            with mock.patch.object(fixture.os, "chown"), \
                    mock.patch.object(fixture, "PgObserver") as observer:
                observer.return_value.sql.side_effect = ReadyProbe
                with self.assertRaises(ReadyProbe):
                    owner._setup_database(pathlib.Path(root), "unlogged-fixture-password")
            launch = owner.output.call_args_list[1].args[0]
            self.assertIn("type=bind,source=" + root + "/pgdata,target=/var/lib/postgresql", launch)
            self.assertNotIn("type=bind,source=" + root + "/pgdata,target=/var/lib/postgresql/data", launch)
            self.assertEqual(launch[launch.index(fixture.ops.POSTGRES_IMAGE)], fixture.ops.POSTGRES_IMAGE)

    def test_database_setup_does_not_migrate_the_socket_only_init_server(self):
        class ReadyProbe(Exception):
            pass
        with tempfile.TemporaryDirectory() as root:
            owner = object.__new__(fixture.FixtureOwner)
            owner.root, owner.project = pathlib.Path(root), "paper-operations-fixture-unit"
            owner.network = owner.pg = owner.observer = None
            owner.network_sent = owner.pg_sent = False
            owner.deadline = mock.Mock()
            owner.deadline.seconds.return_value = 90
            owner.output = mock.Mock(side_effect=["a" * 64, "b" * 64])
            with mock.patch.object(fixture.os, "chown"), \
                    mock.patch.object(fixture.time, "sleep"), \
                    mock.patch.object(fixture, "PgObserver") as observer:
                observer.return_value.sql.side_effect = [b"lagrange:lagrange", b"", ReadyProbe]
                with self.assertRaises(ReadyProbe):
                    owner._setup_database(pathlib.Path(root), "unlogged-fixture-password")
            statements = [call.args[0] for call in observer.return_value.sql.call_args_list]
            self.assertEqual(statements[1], "SHOW listen_addresses;")
            self.assertFalse(any("CREATE ROLE" in statement for statement in statements))

    def test_context_guard_keeps_the_actual_closed_operations_code(self):
        with mock.patch.object(fixture.ops, "_root"):
            with self.assertRaises(fixture.ops.PaperOperationsError) as caught:
                with fixture.ops.open_context(object(), -1):
                    self.fail("invalid Context entered")
        result = fixture._fixture_failure_diagnostic(caught.exception)
        self.assertEqual(result["code"], "PAPER_OPS_CONTEXT")
        self.assertEqual(fixture._fixture_failure_diagnostic(
            fixture.ops.PaperOperationsError("PAPER_OPS_PRIVATE_SENTINEL_NOT_A_REAL_CODE"))["code"], "UNKNOWN")

    def test_failure_chain_keeps_validated_native_error_without_original_ids(self):
        call = object.__new__(fixture.ops._NativeInvocation)
        call.verb, call._exit = "inspect", 3
        raw = dict(zip(fixture.ops.RESULT_FIELDS, (
            fixture.ops.RESULT_SCHEMA, "inspect", "BLOCKED", None, None, None,
            None, "READER_INCOMPATIBLE"), strict=True))
        call._stdout = json.dumps(raw, separators=(",", ":")).encode()
        namespace = {"ops": fixture.ops}
        exec(compile("def observed_call(self):\n try:\n  ops._require(False, 'PAPER_OPS_RESULT')\n except Exception:\n  ops._require(False, 'PAPER_OPS_UNRESOLVED')\n",
                     fixture.ops.__file__, "exec"), namespace)
        try:
            namespace["observed_call"](call)
        except fixture.ops.PaperOperationsError as error:
            result = fixture._fixture_failure_details(error)
        self.assertFalse(result["truncated"])
        self.assertEqual([r["code"] for r in result["causes"]],
                         ["PAPER_OPS_UNRESOLVED", "PAPER_OPS_RESULT"])
        self.assertEqual(result["causes"][0]["dependency_module"], "PAPER_OPS")
        self.assertGreater(result["causes"][0]["dependency_line"], 0)
        self.assertEqual(result["causes"][0]["innermost"],
                         {"file": pathlib.Path(fixture.ops.__file__).name,
                          "line": result["causes"][0]["innermost"]["line"]})
        self.assertEqual(result["causes"][0]["native"],
                         [{"verb": "inspect", "outcome": "BLOCKED", "error_code": "READER_INCOMPATIBLE"}])
        self.assertNotIn(b"artifact_sha256", fixture.canonical(result))
        self.assertNotIn(b"generation", fixture.canonical(result))

    @staticmethod
    def _readback_frame(module, *, status="ABSENT", kind="RECONCILE", value_type=dict,
                        self_override=None):
        def invocation(verb, outcome, error_code, exit_status):
            call = object.__new__(module._NativeInvocation)
            call.verb, call._exit = verb, exit_status
            generation = "33333333-3333-4333-8333-333333333333" if verb != "readback" else None
            payload = dict(zip(module.RESULT_FIELDS, (
                module.RESULT_SCHEMAS[verb], verb, outcome, None, generation,
                7 if verb == "readback" else None, "sha256:" + "a" * 64 if verb == "readback" else None,
                error_code)))
            call._stdout = json.dumps(payload, separators=(",", ":")).encode("ascii")
            return call

        verb = {"RECONCILE": "reconcile", "TRANSITION": "off"}.get(kind, "reconcile")
        original = invocation(verb, "BLOCKED", "WRITER_UNKNOWN", 3)
        read = invocation("readback", "REPLAY", "NONE", 0)
        off_commit = object.__new__(module._OffCommit)
        off_commit.call = original
        value = {"status": status, "current_state": "OFF", "current_epoch": 8,
                 "account_id": "ACCOUNT_PRIVATE_SENTINEL", "request_sha256": "REQUEST_PRIVATE_SENTINEL",
                 "result_canonical": "RESULT_PRIVATE_SENTINEL"}
        local = {"self": off_commit if self_override is None else self_override,
                 "request": {"kind": kind}, "current_state": "DRAINING", "current_epoch": 7,
                 "read": read, "value": value_type(value) if value_type is not dict else value}
        frame = types.SimpleNamespace(f_code=vars(module._OffCommit)["readback"].__code__,
                                      f_globals=vars(module), f_locals=local)
        return types.SimpleNamespace(tb_frame=frame, tb_lineno=frame.f_code.co_firstlineno + 43,
                                     tb_next=None)

    def test_off_commit_readback_diagnostic_reports_closed_facts_and_redacts_values(self):
        result = fixture._fixture_dependency_details(self._readback_frame(fixture.ops))
        self.assertEqual(result["off_commit_readback"], {
            "status": "ABSENT", "verb": "reconcile", "state_match": False, "epoch_match": False})
        self.assertEqual(result["native"], [
            {"verb": "reconcile", "outcome": "BLOCKED", "error_code": "WRITER_UNKNOWN"},
            {"verb": "readback", "outcome": "REPLAY", "error_code": "NONE"}])
        rendered = fixture.canonical(result)
        for secret in (b"ACCOUNT_PRIVATE_SENTINEL", b"REQUEST_PRIVATE_SENTINEL", b"RESULT_PRIVATE_SENTINEL",
                       b"33333333-3333-4333-8333-333333333333"):
            self.assertNotIn(secret, rendered)

    def test_off_commit_readback_diagnostic_accepts_the_backup_module_copy(self):
        backup = fixture.driver._paper_backup()
        module = backup._local("owner_beta_paper_backup_operations", "owner-beta-paper-operations.py")
        details = fixture._fixture_dependency_details(self._readback_frame(module, status="UNPROVEN", kind="TRANSITION"))
        self.assertEqual(details["dependency_module"], "PAPER_OPS")
        self.assertEqual(details["off_commit_readback"], {
            "status": "UNPROVEN", "verb": "off", "state_match": False, "epoch_match": False})
        self.assertEqual(details["native"][0]["verb"], "off")

    def test_off_commit_readback_diagnostic_rejects_foreign_types_and_statuses(self):
        for status in ("COMMITTED", "ABSENT", "UNPROVEN", "RESET"):
            with self.subTest(status=status):
                details = fixture._fixture_dependency_details(self._readback_frame(fixture.ops, status=status))
                self.assertEqual(details["off_commit_readback"]["status"], status)
        alien = self._readback_frame(fixture.ops)
        alien_code = compile("def readback():\n return None\n", fixture.ops.__file__, "exec").co_consts[0]
        alien.tb_frame = types.SimpleNamespace(f_code=alien_code, f_globals=vars(fixture.ops),
                                               f_locals=alien.tb_frame.f_locals)
        self.assertNotIn("off_commit_readback", fixture._fixture_dependency_details(alien))
        impostor = self._readback_frame(fixture.ops, self_override=mock.Mock(spec=fixture.ops._OffCommit))
        self.assertNotIn("off_commit_readback", fixture._fixture_dependency_details(impostor))
        wrong_value = self._readback_frame(fixture.ops, value_type=mock.Mock)
        self.assertNotIn("off_commit_readback", fixture._fixture_dependency_details(wrong_value))
        unknown = fixture._fixture_dependency_details(
            self._readback_frame(fixture.ops, status="PRIVATE_STATUS_SENTINEL"))
        self.assertEqual(unknown["off_commit_readback"]["status"], "UNKNOWN")
        self.assertNotIn(b"PRIVATE_STATUS_SENTINEL", fixture.canonical(unknown))
        no_call = self._readback_frame(fixture.ops)
        no_call.tb_frame.f_locals["self"].call = mock.Mock()
        details = fixture._fixture_dependency_details(no_call)
        self.assertEqual(details["native"], [
            {"verb": "readback", "outcome": "REPLAY", "error_code": "NONE"}])

    def test_failure_chain_is_bounded_and_never_emits_free_text(self):
        secret = "PRIVATE_CHAIN_SENTINEL_NEVER_LOG"
        errors = [fixture.ops.PaperOperationsError("PAPER_OPS_CONTEXT") for _ in range(10)]
        for first, second in zip(errors, errors[1:]):
            first.__context__ = second
        errors[-1].__context__ = Exception(secret)
        result = fixture._fixture_failure_details(errors[0])
        self.assertTrue(result["truncated"])
        self.assertEqual(len(result["causes"]), 8)
        self.assertNotIn(secret.encode(), fixture.canonical(result))
        unknown = fixture._fixture_failure_details(Exception(secret))
        self.assertEqual(unknown["causes"][0]["code"], "UNKNOWN")
        self.assertEqual(unknown["causes"][0]["native"], [])
        self.assertNotIn(secret.encode(), fixture.canonical(unknown))

    def _caught(self, call):
        try:
            call()
        except Exception as error:
            return error
        self.fail("expected an exception")

    def _innermost(self, error):
        return fixture._fixture_dependency_details(error.__traceback__)["innermost"]

    def test_innermost_frame_names_raise_line_inside_the_fixture_module(self):
        namespace = {}
        exec(compile("def boom():\n raise ValueError('x')\n", fixture.__file__, "exec"), namespace)
        error = self._caught(namespace["boom"])
        self.assertEqual(self._innermost(error),
                         {"file": "owner-beta-paper-genuine-fixture.py", "line": 2})

    def test_innermost_frame_skips_the_require_helper_and_names_its_caller(self):
        error = self._caught(lambda: fixture.Deadline(1))
        result = self._innermost(error)
        self.assertEqual(result["file"], "owner-beta-paper-genuine-fixture.py")
        init_line = fixture.Deadline.__init__.__code__.co_firstlineno
        self.assertEqual(result["line"], init_line + 1)
        namespace = {"fixture": fixture}
        exec(compile("def caller():\n fixture.require(False, 'FIXTURE_SOURCE')\n", fixture.__file__, "exec"),
             namespace)
        self.assertEqual(self._innermost(self._caught(namespace["caller"])),
                         {"file": "owner-beta-paper-genuine-fixture.py", "line": 2})

    def test_audit_stream_position_reports_identifiers_and_classes_only(self):
        def position(**values):
            return fixture._audit_stream_position(types.SimpleNamespace(f_locals=values))

        secret = "SECRET-KEY-VALUE"
        base = dict(state="tables", tag="row", g="paper", t="orders")
        for values, key, order in (
                (dict(key="b" + secret, previous="a" + secret), "TEXT", "ASCENDING"),
                (dict(key=secret, previous=secret), "TEXT", "EQUAL"),
                (dict(key="a" + secret, previous="b" + secret), "TEXT", "DESCENDING"),
                (dict(key=secret, previous=None), "TEXT", "FIRST"),
                (dict(key=None, previous=secret), "NULL", "UNKNOWN"),
                (dict(previous=secret), "ABSENT", "UNKNOWN"),
                (dict(key=7, previous=secret), "NOT_TEXT", "UNKNOWN"),
                (dict(key="tab\there", previous=None), "NOT_PRINTABLE_ASCII", "FIRST"),
                (dict(key="\ud55c\uae00", previous="a"), "NOT_PRINTABLE_ASCII", "ASCENDING")):
            with self.subTest(values=sorted(values)):
                result = position(**base, **values)
                self.assertEqual(result, {"state": "tables", "tag": "row", "group": "paper",
                                          "table": "orders", "key": key, "order": order})
                self.assertNotIn(secret, json.dumps(result))
        # Anything that is not a plain source identifier is not echoed.
        self.assertEqual(position(state="x y", tag=3, g="A", t="t" * 64, key="k", previous=None),
                         {"state": "UNKNOWN", "tag": "UNKNOWN", "group": "UNKNOWN",
                          "table": "UNKNOWN", "key": "TEXT", "order": "FIRST"})

    def test_innermost_frame_is_none_without_any_fixture_tree_frame(self):
        # This test file lives in the same tree, so its own frames are cut off.
        namespace = {}
        with tempfile.TemporaryDirectory() as root:
            exec(compile("def boom():\n raise ValueError('x')\n",
                         os.path.join(root, "elsewhere.py"), "exec"), namespace)
        for call in (namespace["boom"], lambda: json.loads("{")):
            traceback = self._caught(call).__traceback__
            while traceback.tb_frame.f_code.co_filename == __file__:
                traceback = traceback.tb_next
            self.assertIsNone(fixture._fixture_dependency_details(traceback)["innermost"])
        outside = fixture._fixture_dependency_details(None)
        self.assertIsNone(outside["innermost"])

    def test_innermost_frame_names_a_library_module_and_never_a_path(self):
        error = self._caught(lambda: fixture.ops.journal._json(b"{", 10))
        result = self._innermost(error)
        self.assertEqual(result["file"], pathlib.Path(fixture.ops.journal.__file__).name)
        self.assertEqual(set(result), {"file", "line"})
        self.assertTrue(0 < result["line"] <= 1_000_000)
        self.assertNotIn(b"/", fixture.canonical(fixture._fixture_failure_details(error)))

    def test_failure_details_follow_both_the_cause_and_the_context(self):
        # fixture_case re-raises the primary "from" a cleanup error. The primary's own context
        # is the first error and must stay visible next to the explicit cause.
        try:
            try:
                try:
                    raise fixture.FixtureError("FIXTURE_SOURCE")
                except fixture.FixtureError:
                    raise fixture.FixtureError("FIXTURE_GIT")
            except fixture.FixtureError as primary:
                raise primary from fixture.FixtureError("FIXTURE_BACKEND_ALIVE")
        except fixture.FixtureError as error:
            details = fixture._fixture_failure_details(error)
        self.assertEqual([cause["code"] for cause in details["causes"]],
                         ["FIXTURE_GIT", "FIXTURE_BACKEND_ALIVE", "FIXTURE_SOURCE"])
        self.assertIs(details["truncated"], False)

    def test_failure_details_keep_the_first_error_replaced_by_a_cleanup_reraise(self):
        # The same shape as fixture_case: the primary has its own context, and re-raising it
        # "from" a cleanup error replaces that context.
        try:
            primary = None
            try:
                try:
                    raise fixture.FixtureError("FIXTURE_SOURCE")
                except fixture.FixtureError:
                    raise fixture.FixtureError("FIXTURE_GIT")
            except fixture.FixtureError as error:
                primary = error
            try:
                raise fixture.FixtureError("FIXTURE_BACKEND_ALIVE")
            except fixture.FixtureError as cleanup_error:
                first = primary.__context__
                primary.fixture_first_context = first
                raise primary.with_traceback(primary.__traceback__) from cleanup_error
        except fixture.FixtureError as error:
            self.assertIsNot(error.__context__, first)
            details = fixture._fixture_failure_details(error)
        self.assertEqual([cause["code"] for cause in details["causes"]],
                         ["FIXTURE_GIT", "FIXTURE_BACKEND_ALIVE", "FIXTURE_SOURCE"])
        source = inspect.getsource(fixture.FixtureRunner.fixture_case)
        self.assertIn("primary.fixture_first_context = first", source)

    def test_dependency_vocabulary_is_frozen_to_trusted_literal_codes(self):
        tree = ast.parse(pathlib.Path(fixture.ops.__file__).read_text())
        codes = {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)
                 and type(node.value) is str and node.value.startswith("PAPER_OPS_")
                 and node.value.replace("_", "").isalnum()}
        self.assertTrue(codes <= fixture._CLOSED_DEPENDENCY_CODES)
        self.assertGreater(len(codes), 100)
        self.assertNotIn("PAPER_OPS_PRIVATE_SENTINEL_NOT_A_REAL_CODE", fixture._CLOSED_DEPENDENCY_CODES)

    def test_unvalidated_native_bytes_expose_only_closed_fields_and_lengths(self):
        secret = "PRIVATE_NATIVE_SENTINEL_NEVER_LOG"
        call = object.__new__(fixture.ops._NativeInvocation)
        call.verb, call._exit = "inspect", 3
        call._stdout = json.dumps({"outcome": "BLOCKED", "error_code": secret,
                                  "schema": fixture.ops.RESULT_SCHEMA, "extra": secret}).encode()
        namespace = {"ops": fixture.ops}
        exec(compile("def observed_call(self):\n ops._require(False, 'PAPER_OPS_RESULT')\n",
                     fixture.ops.__file__, "exec"), namespace)
        try:
            namespace["observed_call"](call)
        except fixture.ops.PaperOperationsError as error:
            result = fixture._fixture_failure_details(error)
        self.assertEqual(result["causes"][0]["native"], [])
        raw = result["causes"][0]["unvalidated_output"][0]
        self.assertEqual(raw["observed_outcome"], "BLOCKED")
        self.assertEqual(raw["observed_error_code"], "UNKNOWN")
        self.assertEqual(raw["stdout_bytes"], len(call._stdout))
        self.assertNotIn(secret.encode(), fixture.canonical(result))

    def test_fresh_daemon_missing_database_image_keeps_closed_failure_context(self):
        sentinel = b"PRIVATE_DOCKER_STDERR_MUST_NOT_PRINT"
        deadline = fixture.Deadline(time.monotonic_ns() + 900_000_000_000)
        failed = subprocess.CompletedProcess([], 1, b"", sentinel)
        with mock.patch.object(fixture.os, "geteuid", return_value=0), \
                mock.patch.object(fixture.subprocess, "run", return_value=failed) as command:
            docker = fixture.FixtureDocker(deadline)
            with self.assertRaises(fixture.ops.runtime.RuntimeErrorCode) as caught:
                fixture.ops._database_image_id(docker)
        self.assertEqual(command.call_args.args[0][-3:],
                         ["image", "inspect", fixture.ops.POSTGRES_IMAGE])
        result = fixture._fixture_failure_diagnostic(caught.exception)
        self.assertEqual(result["kind"], "RuntimeErrorCode")
        self.assertEqual(result["code"], "DAILY_RUNTIME_DOCKER")
        self.assertNotIn(sentinel.decode(), json.dumps(result))
        for kind in (fixture.ops.runtime.RuntimeErrorCode, fixture.ops.PaperOperationsError):
            hidden = fixture._fixture_failure_diagnostic(kind(sentinel.decode()))
            self.assertEqual(hidden["code"], "UNKNOWN")
            self.assertNotIn(sentinel.decode(), json.dumps(hidden))

    def test_capture_driver_accepts_only_exact_downstream_boundary_after_consumption(self):
        # The old incomplete-archive guard no longer exists on the valid path.
        # This hosted fixture's concrete scope is actual held RR audit/dump.
        for broken_dump in (False, True):
            owner = mock.MagicMock()
            owner.__enter__.return_value = owner
            owner._snapshot = "in-memory-export-only"
            owner.exporter.backend = {"pid": 44}
            owner.description = {"groups": [{}] * 9}
            owner.spools = {"audit.stream": (5, (), 30, "sha256:" + "a" * 64),
                            "postgres.dump": (6, (), 50, "sha256:" + "b" * 64)}
            owner.ops._hash_fd.return_value = (50, "sha256:" + "b" * 64)
            def released():
                owner._snapshot = None
            def closed(*_args):
                released()
                owner._closed = True
            owner.release_capture_clients.side_effect = released
            owner.__exit__.side_effect = closed
            owner.maximum, owner._closed = 1000, False
            owner._snapshot = "in-memory-export-only"
            owner._resources_closed.return_value = True
            paper = types.SimpleNamespace(open_snapshot=mock.Mock(return_value=owner))
            with mock.patch.object(fixture.driver, "_paper_backup", return_value=paper), \
                    mock.patch.object(fixture.driver.os, "pread", return_value=b"BAD!!" if broken_dump else b"PGDMP"):
                if not broken_dump:
                    receipt = fixture.driver.run_capture_prefix(object(), object())
                    self.assertFalse(receipt["archive_acceptance"])
                    self.assertEqual(receipt["scope"], "HELD_SOURCE_RR_AUDIT_AND_DUMP")
                    owner.revalidate.assert_called_once()
                else:
                    with self.assertRaises(fixture.ops.PaperOperationsError):
                        fixture.driver.run_capture_prefix(object(), object())
            owner._dump.assert_called_once()
            owner.capture.assert_not_called()
            owner.__exit__.assert_called_once()

    def test_real_phase_observer_preserves_function_result_and_callable_identity(self):
        calls = []
        def actual(value):
            calls.append(value)
            return value + 1
        original = actual
        observed = []
        with faults.ProductionPhases({"actual": actual},
                lambda phase, event, frame, value: observed.append((phase, event, value)),
                time.monotonic_ns() + 1_000_000_000):
            self.assertEqual(actual(8), 9)
        self.assertIs(actual, original)
        self.assertEqual(calls, [8])
        self.assertEqual([(p, e) for p, e, _ in observed if e in {"call", "return"}],
                         [("actual", "call"), ("actual", "return")])
        self.assertIsNone(sys.getprofile())

    def test_phase_cancellation_cannot_return_success_and_releases_profile(self):
        body = []
        def actual():
            body.append("ran")
        def cancel(_phase, event, _frame, _value):
            if event == "call":
                raise KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt):
            with faults.ProductionPhases({"actual": actual}, cancel, time.monotonic_ns() + 1_000_000_000):
                actual()
        self.assertEqual(body, [])
        self.assertIsNone(sys.getprofile())

    def test_archive_pre_intake_cancel_is_call_entry_only(self):
        evidence = object.__new__(fixture.driver.ArchiveAcceptance)
        evidence.fired, evidence.kind = False, "pre-intake-cancel"
        body = []
        def invoke():
            body.append("entered")
        def observe(phase, event, frame, result):
            evidence.inject(phase, event, None, None, frame, result)
        with self.assertRaises(KeyboardInterrupt):
            with faults.ProductionPhases({"invoke": invoke}, observe, time.monotonic_ns() + 1_000_000_000):
                invoke()
        self.assertEqual(body, [])
        self.assertTrue(evidence.fired)
        self.assertIn("intake-cancel", fixture.driver.ArchiveAcceptance.FAULTS)
        self.assertIn("pre-intake-cancel", fixture.driver.ArchiveAcceptance.FAULTS)

    def test_actual_intake_is_connected_only_to_private_fault_consumer(self):
        self.assertIn('intake-cancel', fixture.driver.ArchiveAcceptance.FAULTS)
        self.assertIn('self.archive_fault(owner, values, kind)', inspect.getsource(fixture.FixtureRunner.archive_acceptance))
        source = inspect.getsource(fixture.driver.ArchiveAcceptance.__enter__)
        self.assertIn('attached=production_ops._NativeInvocation._read_attached', source)
        self.assertNotIn('ARCHIVE_INTAKE_CANCEL', inspect.getsource(fixture.run))

    def test_cancelled_unimported_helper_is_unresolved_even_when_exited(self):
        call = types.SimpleNamespace(_closed=False, _child=None, _cid="owned-id",
            _context=types.SimpleNamespace(docker=types.SimpleNamespace(
                object=mock.Mock(return_value={"State": {"Running": False, "Status": "exited"}}))),
            _inspect_and_validate=mock.Mock(), _imported=False, _preserve=False)
        with self.assertRaises(fixture.ops.PaperOperationsError):
            fixture.ops._NativeInvocation.close(call)
        self.assertTrue(call._preserve)
        self.assertFalse(call._closed)
        call._inspect_and_validate.assert_called_once_with(started=True)

    def test_fsync_fault_is_actual_bad_descriptor_error_and_restores_same_open_file(self):
        evidence = object.__new__(fixture.driver.ArchiveAcceptance)
        evidence.kind, evidence.fired, evidence.saved_fd = "publish-fsync", False, None
        def publish(fd):
            os.fsync(fd)
        def observe(_phase, event, frame, function):
            evidence.publication_fault(event, frame, function)
        with tempfile.TemporaryFile() as stream:
            stream.write(b"synthetic-publisher-bytes");stream.flush()
            identity = (os.fstat(stream.fileno()).st_dev, os.fstat(stream.fileno()).st_ino)
            with self.assertRaises(OSError) as caught:
                with faults.ProductionPhases({"publish": publish}, observe, time.monotonic_ns() + 1_000_000_000):
                    publish(stream.fileno())
            self.assertEqual(caught.exception.errno, 9)
            self.assertTrue(evidence.fired)
            self.assertIsNone(evidence.saved_fd)
            self.assertEqual((os.fstat(stream.fileno()).st_dev, os.fstat(stream.fileno()).st_ino), identity)

    def test_real_retained_byte_and_inode_faults_restore_only_the_original(self):
        for kind in ("ciphertext", "missing-member", "changed-member"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as temporary:
                path = pathlib.Path(temporary) / "payload"
                path.write_bytes(b"synthetic-owned-original")
                descriptor = os.open(path, os.O_RDONLY)
                try:
                    inode = path.stat().st_ino
                    original = types.SimpleNamespace(path=str(path), fd=descriptor, size=path.stat().st_size,
                                                     revalidate=mock.Mock())
                    with mock.patch.object(faults.os, "fchown"):
                        effect = faults.RetainedMemberFault(original, kind)
                    if kind == "ciphertext":
                        self.assertNotEqual(path.read_bytes(), b"synthetic-owned-original")
                    elif kind == "missing-member":
                        self.assertFalse(path.exists())
                    else:
                        self.assertNotEqual(path.stat().st_ino, inode)
                        self.assertEqual(path.read_bytes(), b"synthetic-owned-original")
                    effect.close()
                    self.assertEqual(path.stat().st_ino, inode)
                    self.assertEqual(path.read_bytes(), b"synthetic-owned-original")
                finally:
                    os.close(descriptor)

    def test_stored_set_fault_consumes_retained_descriptor_not_a_forged_original(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = pathlib.Path(temporary) / "postgres.dump.enc"
            path.write_bytes(b"encrypted-fixture")
            descriptor = os.open(path, os.O_RDONLY)
            try:
                retained = types.SimpleNamespace(path=path.parent,
                    files={path.name: (descriptor, (), path.stat().st_size, "unused")}, revalidate=mock.Mock())
                effect = faults.RetainedMemberFault(retained, "ciphertext", member=path.name)
                retained.revalidate.assert_called_once_with()
                self.assertNotEqual(path.read_bytes(), b"encrypted-fixture")
                effect.close()
                self.assertEqual(path.read_bytes(), b"encrypted-fixture")
            finally:
                os.close(descriptor)

    def test_source_witness_detects_identity_change_and_refuses_symlink_member(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            path = root / "original"
            path.write_bytes(b"synthetic")
            before = fixture.private_tree_witness(root)
            path.rename(root / "saved")
            path.write_bytes(b"synthetic")
            (root / "saved").unlink()
            self.assertNotEqual(fixture.private_tree_witness(root), before)
            path.unlink()
            path.symlink_to("/never-read")
            with self.assertRaises(fixture.FixtureError):
                fixture.private_tree_witness(root)

    def test_hosted_ten_cases_do_not_depend_on_private_material_upload(self):
        source = inspect.getsource(fixture.run)
        tree = ast.parse(source)
        calls = [node.func.attr for node in ast.walk(tree)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                 and isinstance(node.func.value, ast.Name) and node.func.value.id == "runner"]
        self.assertEqual(calls.count("positive"), 2)
        self.assertEqual(calls.count("restore_negative"), 1)
        self.assertEqual(calls.count("fault"), 1)  # existing seven-element loop
        self.assertNotIn("archive_acceptance", calls)
        self.assertEqual(set(fixture._FIXTURE_DIAGNOSTIC_FAULT_CASES),
                         {"installation", "floor", "stage", "result-delete", "result-replace", "attach-cancel", "cleanup"})

    def test_archive_profile_binds_actual_backup_operations_module(self):
        context = fixture.ops.daily.Context("/var/lib/lagrange-paper-operations-fixture-unit/releases/" + "a" * 40,
            "a" * 40, {}, {}, [])
        owner = types.SimpleNamespace(root=pathlib.Path("/var/lib/lagrange-paper-operations-fixture-unit"),
            context=context, deadline=types.SimpleNamespace(value=time.monotonic_ns() + 1_000_000_000))
        evidence = fixture.driver.ArchiveAcceptance(owner, faults)
        production, _context = evidence.paper._application_context(context)
        with evidence:
            self.assertIn(id(production.open_context.__code__), evidence.profile.codes)
            self.assertIn(id(production._ArchiveCustody.seal_snapshot.__code__), evidence.profile.codes)
            self.assertNotIn(id(fixture.ops.open_context.__code__), evidence.profile.codes)

    def test_fixture_cleanup_retries_actual_archive_owner_before_other_originals(self):
        owner = object.__new__(fixture.FixtureOwner)
        owner.cancel_event = mock.Mock()
        context = mock.Mock()
        owner.contexts = [context]
        archive = types.SimpleNamespace(closed=False,
            owner=types.SimpleNamespace(close=mock.Mock(side_effect=RuntimeError("component-unresolved"))))
        attempt = types.SimpleNamespace(archive=archive)
        with mock.patch.dict(fixture.ops._STOP_ATTEMPTS, {context: {object(): attempt}}, clear=True):
            with self.assertRaises(RuntimeError):
                owner.resolve_helpers()
        archive.owner.close.assert_called_once()
        self.assertFalse(archive.closed)

    def test_cleanup_preserves_primary_failure_and_does_not_claim_cleanup_success(self):
        primary = fixture.FixtureError("FIXTURE_FLOOR")
        disposal = fixture.FixtureError("FIXTURE_BACKEND_DISPOSAL_UNPROVEN")
        owner = types.SimpleNamespace(extractions=contextlib.nullcontext(),
            setup=mock.Mock(side_effect=primary), dispose=mock.Mock(side_effect=disposal))
        runner = fixture.FixtureRunner(pathlib.Path("/component"), "a" * 40, b"", mock.Mock(), None)
        with mock.patch.object(fixture, "FixtureOwner", return_value=owner):
            with self.assertRaises(fixture.FixtureError) as result:
                with runner.fixture_case("STOP"):
                    self.fail("failed setup must not yield")
        self.assertIs(result.exception, primary)
        self.assertIs(result.exception.__cause__, disposal)
        self.assertEqual(runner.cleanups, [])
        owner.dispose.assert_called_once()

    def test_cleanup_does_not_retry_prepared_work_or_observer_query_errors_as_backend_liveness(self):
        for code in ("FIXTURE_PREPARED_WORK", "FIXTURE_SQL_UNKNOWN", "FIXTURE_BACKEND_IDENTITY"):
            with self.subTest(code=code):
                owner = fixture.FixtureOwner.__new__(fixture.FixtureOwner)
                owner.tracees, owner.blockers, owner.contexts, owner.threads = [], [], [], []
                owner.cancel_event = mock.Mock()
                owner.helpers, owner.helper_bindings, owner.cleanup = {}, {}, {}
                owner.output = mock.Mock(return_value="")
                owner.deadline = types.SimpleNamespace(seconds=lambda *a, **k: 10)
                error = fixture.FixtureError(code)
                owner.observer = types.SimpleNamespace(absent=mock.Mock(side_effect=error))
                with mock.patch.object(fixture.time, "sleep") as sleep, \
                        mock.patch.object(fixture.time, "monotonic", side_effect=[0, 11]):
                    with self.assertRaises(fixture.FixtureError) as result:
                        owner.resolve_helpers()
                self.assertIs(result.exception, error)
                self.assertEqual(owner.observer.absent.call_count, 1)
                sleep.assert_not_called()
                self.assertNotIn("backends", owner.cleanup)

    def test_backend_liveness_still_requires_actual_second_absence(self):
        owner = fixture.FixtureOwner.__new__(fixture.FixtureOwner)
        owner.tracees, owner.blockers, owner.contexts, owner.threads = [], [], [], []
        owner.cancel_event = mock.Mock()
        owner.helpers, owner.helper_bindings, owner.cleanup = {}, {}, {}
        owner.output = mock.Mock(return_value="")
        owner.deadline = types.SimpleNamespace(seconds=lambda *a, **k: 10)
        owner.observer = types.SimpleNamespace(absent=mock.Mock(
            side_effect=[fixture.FixtureError("FIXTURE_BACKEND_ALIVE"), None]))
        with mock.patch.object(fixture.time, "sleep"):
            owner.resolve_helpers()
        self.assertEqual(owner.observer.absent.call_count, 2)
        self.assertEqual(owner.cleanup["backends"], "ABSENT_PREPARED_ZERO")

    def test_maintenance_counters_reject_null_and_extra_fields(self):
        observer = fixture.PgObserver(types.SimpleNamespace())
        good = dict.fromkeys(("reconcile_sql", "off_sql", "reconcile_function", "off_function",
                              "observations", "off_events"), 1)
        for value in ({**good, "off_function": None}, {**good, "off_function": True},
                      {**good, "caller_verified": True}):
            with self.subTest(value=value), mock.patch.object(observer, "json", return_value=value):
                with self.assertRaises(fixture.FixtureError):
                    observer.maintenance_snapshot()
        with mock.patch.object(observer, "json", return_value=good):
            self.assertEqual(observer.maintenance_snapshot(), good)

    def test_stop_writer_unknown_create_never_erases_custody(self):
        owner = object.__new__(fixture.FixtureOwner)
        owner.stop_writer, owner.stop_writer_sent = None, True
        owner.command = mock.Mock()
        with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_UNKNOWN_IDENTITY"):
            owner.dispose_stop_writer()
        owner.command.assert_not_called()
        self.assertTrue(owner.stop_writer_sent)

    def test_stop_writer_replaced_generation_is_not_stopped_or_removed(self):
        owner = object.__new__(fixture.FixtureOwner)
        cid, image = "a"*64, "sha256:"+"b"*64
        owner.stop_writer, owner.stop_writer_sent = (cid, {"old": True}, None), True
        owner.context = types.SimpleNamespace(images={"paper-scheduler": image})
        owner.project = "owned"
        owner.docker = mock.Mock()
        owner.docker.object.return_value = {"Image": image, "Config": {"Labels": {
            "com.docker.compose.project": "owned", "com.docker.compose.service": "paper-fixture-db-writer"}}}
        owner.command = mock.Mock()
        with mock.patch.object(fixture.ops, "_container_generation", return_value={"replacement": True}):
            with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_UNKNOWN_IDENTITY"):
                owner.dispose_stop_writer()
        owner.command.assert_not_called()
        self.assertEqual(owner.stop_writer[0], cid)

    def test_stop_writer_cleanup_reaps_before_remove_and_observes_backend_absence(self):
        owner = object.__new__(fixture.FixtureOwner)
        cid, image = "a"*64, "sha256:"+"b"*64
        child = mock.Mock()
        generation = {"captured": True}
        owner.stop_writer, owner.stop_writer_sent = (cid, generation, child), True
        owner.context = types.SimpleNamespace(images={"paper-scheduler": image})
        owner.project = "owned"
        value = {"Image": image, "State": {"Running": False, "ExitCode": 143},
                 "HostConfig": {"Init": True}, "Config": {"Labels": {
            "com.docker.compose.project": "owned", "com.docker.compose.service": "paper-fixture-db-writer"}}}
        owner.docker, owner.observer, owner.deadline = mock.Mock(), mock.Mock(), mock.Mock()
        owner.docker.object.return_value = value
        owner.deadline.seconds.return_value = 1
        owner.stop_writer_backend = (4242, "2026-01-01 00:00:00.000000+00")
        events = []
        child.wait.side_effect = lambda **kw: events.append("reap")
        owner.observer.absent.side_effect = lambda **kw: events.append("backend-absent")
        owner.command = mock.Mock(side_effect=lambda *a, **kw: events.append(a[0][0]))
        owner.output = mock.Mock(return_value="")
        out = io.StringIO()
        with mock.patch.object(fixture.ops, "_container_generation", return_value=generation), \
                mock.patch.object(fixture.ops, "_terminal_container"), \
                contextlib.redirect_stdout(out):
            owner.dispose_stop_writer()
        self.assertEqual(out.getvalue(),
                         'PAPER_FIXTURE_STOP_WRITER={"exit":143,"init":true,"running":false}\n')
        owner.observer.sql.assert_not_called()
        self.assertEqual(events, ["reap", "backend-absent", "rm"])
        self.assertIsNone(owner.stop_writer)
        self.assertFalse(owner.stop_writer_sent)
        self.assertIsNone(owner.stop_writer_backend)

    def _running_stop_writer_owner(self, events):
        owner = object.__new__(fixture.FixtureOwner)
        cid, image = "a"*64, "sha256:"+"b"*64
        child = mock.Mock()
        generation = {"captured": True}
        owner.stop_writer, owner.stop_writer_sent = (cid, generation, child), True
        owner.context = types.SimpleNamespace(images={"paper-scheduler": image})
        owner.project = "owned"
        value = {"Image": image, "State": {"Running": True, "ExitCode": 0},
                 "HostConfig": {"Init": True}, "Config": {"Labels": {
            "com.docker.compose.project": "owned", "com.docker.compose.service": "paper-fixture-db-writer"}}}
        owner.docker, owner.observer, owner.deadline = mock.Mock(), mock.Mock(), mock.Mock()
        owner.docker.object.return_value = value
        owner.deadline.seconds.return_value = 1
        owner.stop_writer_backend = (4242, "2026-01-01 00:00:00.000000+00")
        child.wait.side_effect = lambda **kw: events.append("reap")
        owner.observer.absent.side_effect = lambda **kw: events.append("backend-absent")
        owner.command = mock.Mock(side_effect=lambda *a, **kw: events.append(a[0][0]))
        owner.output = mock.Mock(return_value="")
        return owner, cid, generation

    def test_stop_writer_cleanup_ends_its_own_session_only_when_it_had_to_stop_the_writer(self):
        events = []
        owner, cid, generation = self._running_stop_writer_owner(events)
        answers = [b"1", b"0"]
        def sql(*a, **kw):
            events.append("terminate")
            return answers.pop(0)
        owner.observer.sql = mock.Mock(side_effect=sql)
        out = io.StringIO()
        with mock.patch.object(fixture.ops, "_container_generation", return_value=generation), \
                mock.patch.object(fixture.ops, "_terminal_container"), \
                mock.patch.object(fixture.time, "sleep"), contextlib.redirect_stdout(out):
            owner.dispose_stop_writer()
        self.assertEqual(events, ["stop", "reap", "terminate", "terminate", "backend-absent", "rm"])
        self.assertEqual(owner.observer.sql.call_count, 2)
        for call in owner.observer.sql.call_args_list:
            for part in ("pg_terminate_backend(pid)", "pid=4242",
                         "backend_start='2026-01-01 00:00:00.000000+00'::timestamptz", "usename='app'"):
                self.assertIn(part, call.args[0])
            self.assertIs(call.kwargs.get("cleanup"), True)
        self.assertEqual(out.getvalue(),
                         'PAPER_FIXTURE_STOP_WRITER={"exit":0,"init":true,"running":true}\n')
        self.assertIsNone(owner.stop_writer)
        self.assertIs(owner.stop_writer_sent, False)
        self.assertIsNone(owner.stop_writer_backend)

    def test_stop_writer_cleanup_fails_closed_when_its_session_does_not_end(self):
        events = []
        owner, cid, generation = self._running_stop_writer_owner(events)
        owner.observer.sql = mock.Mock(return_value=b"1")
        with mock.patch.object(fixture.ops, "_container_generation", return_value=generation), \
                mock.patch.object(fixture.ops, "_terminal_container"), \
                mock.patch.object(fixture.time, "sleep"), \
                mock.patch.object(fixture.time, "monotonic", side_effect=[0, 0.5, 2]), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_BACKEND_ALIVE"):
                owner.dispose_stop_writer()
        self.assertNotIn("rm", events)
        owner.observer.absent.assert_not_called()
        self.assertEqual(owner.stop_writer[0], cid)
        self.assertIs(owner.stop_writer_sent, True)

    def test_stop_writer_session_identity_is_validated_before_any_sql(self):
        for backend in (("4242", "2026-01-01 00:00:00+00"), (True, "2026-01-01 00:00:00+00"),
                        (4242, "x'; SELECT 1; --"), (4242, None)):
            with self.subTest(backend=backend):
                owner = object.__new__(fixture.FixtureOwner)
                owner.observer, owner.deadline = mock.Mock(), mock.Mock()
                owner.stop_writer_backend = backend
                with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_BACKEND_IDENTITY"):
                    owner._terminate_stop_writer_backend()
                owner.observer.sql.assert_not_called()
        owner = object.__new__(fixture.FixtureOwner)
        owner.observer, owner.deadline = mock.Mock(), mock.Mock()
        owner.stop_writer_backend = None
        self.assertIsNone(owner._terminate_stop_writer_backend())
        owner.observer.sql.assert_not_called()

    def observe_p3(self, owner):
        owner.extractions = fixture.P3ExtractionCustody(owner)
        owner.extractions.__enter__()
        self.addCleanup(owner.extractions.__exit__, None, None, None)
        return owner.extractions

    def test_deadline_preserves_real_cleanup_reserve(self):
        now = time.monotonic_ns()
        with self.assertRaises(fixture.FixtureError):
            fixture.Deadline(now + 119_000_000_000)
        deadline = fixture.Deadline(now + 180_000_000_000)
        self.assertGreater(deadline.seconds(100), 50)
        self.assertLessEqual(deadline.seconds(100), 60)
        self.assertEqual(deadline.seconds(10, cleanup=True), 10)

    def test_counter_missing_is_unknown_not_zero(self):
        known = {"sql": 1, "function": 1, "events": 1, "receipts": 1,
                 "oid": 42000, "catalog": 4, "prepared": 0}
        self.assertEqual(fixture.counter_values(known), known)
        for key in known:
            wrong = dict(known)
            wrong.pop(key)
            with self.subTest(key=key), self.assertRaises(fixture.FixtureError):
                fixture.counter_values(wrong)
        for key, value in (("sql", None), ("function", True), ("prepared", 1), ("catalog", 0)):
            with self.subTest(key=key), self.assertRaises(fixture.FixtureError):
                fixture.counter_values({**known, key: value})

    def test_duplicate_delta_and_reset_are_distinct(self):
        known = {"sql": 1, "function": 1, "events": 1, "receipts": 1,
                 "oid": 42000, "catalog": 4, "prepared": 0}
        self.assertEqual(fixture.counter_delta(known, dict(known)),
                         {"sql": 0, "function": 0, "events": 0, "receipts": 0})
        for after in ({**known, "sql": 0}, {**known, "oid": 42}):
            with self.assertRaises(fixture.FixtureError):
                fixture.counter_delta(known, after)

    def test_seed_uses_existing_contract_and_daily_fixture_literals(self):
        root = fixture.ROOT / "tests/integration/migration-contract/tests"
        policy = fixture.existing_json_macro(root / "migration_contract.rs", "daily_0060_policy")
        contract = fixture.existing_json_macro(root / "paper_0067.rs", "financial_contract")
        self.assertEqual(len(policy["instruments"]), 11)
        self.assertEqual(contract["cost_profile_id"], "KRX_ETF_DEFAULT")
        self.assertEqual(contract["cost_profile_version"], 1)
        self.assertEqual(contract["contract_sha256"],
                         "sha256:18cde9fa7f15e19c9ec272abb780d06ae4be672068ed3f9208c39dc2297ab8d0")

    def test_observer_decodes_entry_and_exit_from_kernel_phase_not_parity(self):
        record = bytearray(80)
        record[0] = 1
        struct.pack_into("<I", record, 4, 0xC000003E)
        struct.pack_into("<Q", record, 24, 74)
        struct.pack_into("<6Q", record, 32, 9, 0, 0, 0, 0, 0)
        self.assertEqual(faults.syscall_record(bytes(record)), ("entry", 74, (9, 0, 0, 0, 0, 0)))
        record[0] = 2
        struct.pack_into("<q", record, 24, 0)
        record[32] = 0
        self.assertEqual(faults.syscall_record(bytes(record[:33])), ("exit", 0, False))
        struct.pack_into("<I", record, 4, 0)
        with self.assertRaises(faults.FaultError):
            faults.syscall_record(bytes(record))

    def test_observer_constructor_cannot_select_self_or_short_cid(self):
        for cid, pid in (("short", 123), ("a" * 64, os.getpid()), ("a" * 64, 1)):
            with self.assertRaises(faults.FaultError):
                faults.FaultObserver(cid, pid, 1, (1, 2), time.monotonic_ns() + 1_000_000_000)

    def test_detach_bookkeeping_never_sends_ptrace_kill(self):
        observer = faults.FaultObserver("a" * 64, os.getpid() + 100000, 1, (1, 2),
                                       time.monotonic_ns() + 1_000_000_000)
        observer.tids = {101, 102}
        observer.stopped = {101, 102}
        with mock.patch.object(observer, "_stop_all"), mock.patch.object(observer, "_ptrace") as ptrace:
            observer.close()
        self.assertTrue(observer.closed)
        self.assertEqual(observer.tids, set())
        self.assertEqual({call.args[0] for call in ptrace.call_args_list}, {observer.DETACH})

    def test_detach_failure_is_not_a_closed_observer(self):
        observer = faults.FaultObserver("a" * 64, os.getpid() + 100000, 1, (1, 2),
                                       time.monotonic_ns() + 1_000_000_000)
        observer.tids = {101}
        observer.stopped = {101}
        with mock.patch.object(observer, "_stop_all"), \
                mock.patch.object(observer, "_ptrace", side_effect=faults.FaultError("FAULT_PTRACE_1")), \
                mock.patch.object(pathlib.Path, "exists", return_value=True):
            with self.assertRaises(faults.FaultError):
                observer.close()
        self.assertFalse(observer.closed)
        self.assertEqual(observer.tids, {101})

    def test_result_fsync_token_requires_actual_content_hash(self):
        value = {"schema": "owner-beta-paper-action-v1", "action": "BEGIN_OPERATION", "outcome": "OK",
                 "control_epoch": 1, "account_id": "11111111-1111-4111-8111-111111111111",
                 "data": {"generation": "22222222-2222-4222-8222-222222222222",
                          "operation_event_id": "33333333-3333-4333-8333-333333333333",
                          "intent_sha256": "sha256:" + "a" * 64, "fenced_epoch": 1}}
        data = fixture.canonical(value)
        digest = fixture.ops._digest(data)
        self.assertEqual(faults.result_identity(data, digest[7:] + ".json"), (value, digest))
        with self.assertRaises(faults.FaultError):
            faults.result_identity(data, "f" * 64 + ".json")

    def test_fsync_result_parser_rejects_partial_or_wrong_epoch(self):
        for value in ({"schema": "owner-beta-paper-action-v1", "action": "BEGIN_OPERATION", "outcome": "OK"},
                      {"schema": "owner-beta-paper-action-v1", "action": "BEGIN_OPERATION", "outcome": "OK",
                       "control_epoch": True, "account_id": None, "data": {}}):
            data = fixture.canonical(value)
            with self.assertRaises(faults.FaultError):
                faults.result_identity(data, fixture.ops._digest(data)[7:] + ".json")

    def test_resume_detaches_and_holds_original_fd_until_supervisor_proof(self):
        observer = faults.FaultObserver("a" * 64, os.getpid() + 100000, 1, (1, 2),
                                       time.monotonic_ns() + 1_000_000_000)
        with tempfile.TemporaryFile() as original:
            fd = os.dup(original.fileno())
            observer.tids = observer.stopped = {101, 102}
            observer.token = types.SimpleNamespace(fd=fd)
            with mock.patch.object(observer, "_ptrace") as ptrace:
                observer.resume()
                self.assertEqual([c.args[0] for c in ptrace.call_args_list],
                                 [observer.DETACH, observer.DETACH])
                self.assertIsNone(observer.token)
                os.fstat(fd)
                with self.assertRaises(faults.FaultError):
                    observer.release_results()
                observer.close()
                os.fstat(fd)
                observer.release_results()
            with self.assertRaises(OSError):
                os.fstat(fd)

    def test_manifest_handoff_requires_exact_real_thirteen_rows(self):
        commit = "a" * 40
        rows = ["image|%s|lagrange-station-%s:%s|sha256:%064x|%s" %
                (service, service, commit, index + 1, commit)
                for index, service in enumerate(fixture.ops.daily.policy.MANIFEST_V3_SERVICES)]
        lines = ["LAGRANGE_RELEASE_MANIFEST_V3", "commit|" + commit, *rows]
        fixture.validate_v3_bytes(("\n".join(lines) + "\n").encode(), commit)
        invalid = [lines[:-1], [*lines, "image|postgres|postgres:latest|sha256:" + "f" * 64 + "|" + commit],
                   ["LAGRANGE_RELEASE_MANIFEST_V2", *lines[1:]],
                   [*lines[:2], rows[1], *rows[1:]],
                   [*lines[:-1], lines[-1].replace("sha256:", "sha512:")]]
        for candidate in invalid:
            with self.subTest(candidate=candidate[0]), self.assertRaises(fixture.FixtureError):
                fixture.validate_v3_bytes(("\n".join(candidate) + "\n").encode(), commit)

    def test_statistics_waits_for_backend_and_real_publication(self):
        observer = fixture.PgObserver(types.SimpleNamespace(deadline=types.SimpleNamespace(seconds=lambda cap: 1)))
        known = {"sql": 1, "function": 1, "events": 1, "receipts": 1,
                 "oid": 42000, "catalog": 4, "prepared": 0}
        with mock.patch.object(observer, "absent", side_effect=[fixture.FixtureError("FIXTURE_BACKEND_ALIVE"),
                                                               None, None]), \
                mock.patch.object(observer, "snapshot", side_effect=[{**known, "function": 0}, known]), \
                mock.patch.object(fixture.time, "sleep"):
            self.assertEqual(observer.settle({"sql": 1, "function": 1, "events": 1, "receipts": 1}), known)

    def test_statistics_excess_or_missing_never_becomes_zero_success(self):
        observer = fixture.PgObserver(types.SimpleNamespace(deadline=types.SimpleNamespace(seconds=lambda cap: 0)))
        with mock.patch.object(observer, "absent"), \
                mock.patch.object(observer, "snapshot", side_effect=fixture.FixtureError("FIXTURE_COUNTER_UNKNOWN")):
            with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_STATS_UNPROVEN"):
                observer.settle({"sql": 0})
        with mock.patch.object(observer, "absent"), mock.patch.object(observer, "snapshot", return_value={"sql": 2}):
            with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_EXCESS_CALLS"):
                observer.settle({"sql": 1})

    def test_unknown_create_retains_lock_inputs_and_custody(self):
        owner = fixture.FixtureOwner.__new__(fixture.FixtureOwner)
        owner.stop_writer, owner.stop_writer_sent = None, False
        owner.network_sent, owner.network = True, None
        owner.pg_sent, owner.pg = False, None
        with tempfile.TemporaryDirectory() as root:
            secret = pathlib.Path(root, "secret")
            secret.write_bytes(b"unit-only-sentinel")
            fd = os.open(secret, os.O_RDONLY)
            try:
                with mock.patch.object(owner, "resolve_helpers") as resolve:
                    close = mock.Mock()
                    with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_NETWORK_CREATE_UNKNOWN"):
                        owner.dispose(close)
                    close.assert_not_called()
                    resolve.assert_not_called()
                    self.assertEqual(secret.read_bytes(), b"unit-only-sentinel")
                    os.fstat(fd)
            finally:
                os.close(fd)

    def test_disposition_failure_does_not_close_originals(self):
        owner = fixture.FixtureOwner.__new__(fixture.FixtureOwner)
        owner.stop_writer, owner.stop_writer_sent = None, False
        owner.network_sent = owner.pg_sent = False
        close = mock.Mock()
        with mock.patch.object(owner, "resolve_helpers", side_effect=fixture.FixtureError("FIXTURE_BACKEND_ALIVE")):
            with self.assertRaises(fixture.FixtureError):
                owner.dispose(close)
        close.assert_not_called()

    def test_disposal_erases_only_after_proof_and_keeps_lock_until_last(self):
        owner = fixture.FixtureOwner.__new__(fixture.FixtureOwner)
        owner.stop_writer, owner.stop_writer_sent = None, False
        owner.network_sent = owner.pg_sent = False
        owner.network = owner.pg = owner.observer = None
        owner.contexts = []
        owner.cleanup = {"containers": "PENDING", "inputs": "RETAINED"}
        self.observe_p3(owner)
        with tempfile.TemporaryDirectory() as parent:
            owner.root = pathlib.Path(parent, "owned")
            owner.root.mkdir()
            owner.root_id = faults.directory_identity(owner.root)
            owner.lock_fd = os.open(owner.root / "lock", os.O_CREAT | os.O_RDWR, 0o600)
            fd = owner.lock_fd
            called = []
            def custody():
                self.assertEqual(called, ["PROVED"])
                self.assertTrue(owner.root.exists())
                os.fstat(fd)
                called.append("CUSTODY_CLOSED")
            with mock.patch.object(owner, "resolve_helpers", side_effect=lambda: called.append("PROVED")):
                owner.dispose(custody)
            self.assertEqual(called, ["PROVED", "CUSTODY_CLOSED"])
            self.assertFalse(owner.root.exists())
            self.assertEqual(owner.cleanup["inputs"], "REMOVED_AFTER_DISPOSITION")
            with self.assertRaises(OSError):
                os.fstat(fd)

    def test_cleanup_rejects_foreign_nonce_before_stop_or_remove(self):
        owner = fixture.FixtureOwner.__new__(fixture.FixtureOwner)
        owner.stop_writer, owner.stop_writer_sent = None, False
        owner.tracees, owner.blockers, owner.contexts, owner.threads = [], [], [], []
        owner.cancel_event = mock.Mock()
        owner.root = pathlib.Path("/unit-private-root")
        cid = "a" * 64
        owner.helpers = {cid: "b" * 32}
        owner.docker = mock.Mock()
        owner.docker.object.return_value = {"Id": cid, "Config": {"Labels": {fixture.ops.CONTAINER_LABEL: "c" * 32}}}
        with mock.patch.object(owner, "output", side_effect=["", cid]), mock.patch.object(owner, "command") as command:
            with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_FOREIGN_CLEANUP"):
                owner.resolve_helpers()
        command.assert_not_called()

    def test_failed_namespace_entry_closes_owned_descriptor_without_mount(self):
        policy = fixture.PrivatePolicy(pathlib.Path("/unit-source"))
        policy.libc = mock.Mock()
        policy.libc.unshare.return_value = -1
        with tempfile.TemporaryFile() as resource:
            fd = os.dup(resource.fileno())
            with mock.patch.object(fixture.os, "geteuid", return_value=0), \
                    mock.patch.object(fixture.os, "open", return_value=fd), \
                    mock.patch.object(fixture.threading, "active_count", return_value=1):
                with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_UNSHARE"):
                    policy.__enter__()
            with self.assertRaises(OSError):
                os.fstat(fd)
            policy.libc.mount.assert_not_called()
            policy.libc.setns.assert_not_called()

    def test_unavailable_cli_is_not_run_and_has_no_pass_receipt(self):
        output = io.StringIO()
        with mock.patch.object(fixture.os, "geteuid", return_value=12345), \
                mock.patch.object(fixture, "run") as run, contextlib.redirect_stdout(output):
            self.assertEqual(fixture.main([]), 77)
        run.assert_not_called()
        self.assertEqual(output.getvalue(), "PAPER_GENUINE_FIXTURE_NOT_RUN:HOSTED_ROOT_PG_FIXTURE_REQUIRED\n")

    def test_restore_unknown_function_statistic_is_preserved(self):
        owner = types.SimpleNamespace(docker=mock.Mock(), network="a" * 64)
        owner.docker.object.return_value = {"Containers": {}}
        observer = fixture.PgObserver(owner)
        actual = {"sql": 0, "function": None, "events": 0, "receipts": 0,
                  "oid": 42000, "catalog": 4, "prepared": 0}
        with mock.patch.object(observer, "_statistics", return_value=actual):
            counts = observer.rejection_counts()
            self.assertEqual(counts["function"], "UNKNOWN")
            self.assertEqual(counts["sql"], 0)
            with self.assertRaises(fixture.FixtureError):
                observer.snapshot()
        self.assertIsNone(actual["function"])

    def test_restore_rejection_counter_cannot_hide_a_helper(self):
        owner = types.SimpleNamespace(docker=mock.Mock(), network="a" * 64)
        owner.docker.object.side_effect = [{"Containers": {"b" * 64: {}}},
                                          {"Config": {"Labels": {fixture.ops.CONTAINER_LABEL: "c" * 32}}}]
        observer = fixture.PgObserver(owner)
        with mock.patch.object(observer, "_statistics", return_value={
                "sql": 0, "function": None, "events": 0, "receipts": 0,
                "oid": 42000, "catalog": 4, "prepared": 0}):
            with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_RESTORE_HELPER_CREATED"):
                observer.rejection_counts()

    def test_cancel_owned_client_kills_and_reaps_child_without_helper_claim(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        try:
            deadline = fixture.Deadline(time.monotonic_ns() + 180_000_000_000)
            fixture.cancel_owned_attach(child, deadline)
            self.assertIsNotNone(child.poll())
            self.assertLess(child.returncode, 0)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)

    def test_deadline_alarm_reserves_cleanup_and_restores_previous_handler(self):
        deadline = fixture.Deadline(time.monotonic_ns() + 180_000_000_000)
        with mock.patch.object(fixture.signal, "getitimer", return_value=(0.0, 0.0)), \
                mock.patch.object(fixture.signal, "signal", return_value="previous") as handler, \
                mock.patch.object(fixture.signal, "setitimer") as timer:
            with fixture.bounded_run(deadline):
                action_seconds = timer.call_args.args[1]
                self.assertGreater(action_seconds, 50)
                self.assertLessEqual(action_seconds, 60)
                deadline.cleanup_phase()
                self.assertGreater(timer.call_args.args[1], 170)
            self.assertEqual(timer.call_args.args[1], 0)
            self.assertEqual(handler.call_args.args, (fixture.signal.SIGALRM, "previous"))
            self.assertFalse(deadline.alarm_installed)

    def test_unknown_network_removal_keeps_original_fds_and_inputs(self):
        owner = fixture.FixtureOwner.__new__(fixture.FixtureOwner)
        owner.stop_writer, owner.stop_writer_sent = None, False
        owner.network_sent, owner.pg_sent = True, False
        owner.network, owner.pg = "a" * 64, None
        owner.project = "paper-operations-fixture-unit"
        owner.contexts = []
        owner.cleanup = {"containers": "PENDING", "inputs": "RETAINED"}
        self.observe_p3(owner)
        owner.docker = mock.Mock()
        owner.docker.object.return_value = {"Id": owner.network, "Internal": True,
            "Labels": {"com.docker.compose.project": owner.project,
                       "com.docker.compose.network": "owner-beta-db"}}
        with tempfile.TemporaryDirectory() as root:
            owner.root = pathlib.Path(root)
            owner.root_id = faults.directory_identity(root)
            owner.lock_fd = os.open(owner.root / "lock", os.O_CREAT | os.O_RDWR, 0o600)
            close = mock.Mock()
            try:
                with mock.patch.object(owner, "resolve_helpers"), \
                        mock.patch.object(owner, "command", side_effect=fixture.FixtureError("FIXTURE_DOCKER_COMMAND")):
                    with self.assertRaises(fixture.FixtureError):
                        owner.dispose(close)
                close.assert_not_called()
                self.assertTrue(owner.root.exists())
                os.fstat(owner.lock_fd)
                self.assertEqual(owner.cleanup["inputs"], "RETAINED")
            finally:
                os.close(owner.lock_fd)

    def test_configure_hands_the_real_app_returned_id_to_public_configure(self):
        returned = "abcdef01-2345-4234-8234-0123456789ab"
        owner = fixture.FixtureOwner.__new__(fixture.FixtureOwner)
        owner.stop_writer, owner.stop_writer_sent = None, False
        owner.release = fixture.ROOT
        owner.observer = mock.Mock()
        owner.observer.json.side_effect = [returned, {"outcome": "OK", "control_epoch": 0,
                                                     "account_id": "12345678-1234-4234-8234-123456789abc",
                                                     "data": {"state": "OFF"}}]
        owner.configure()
        insert, configure = owner.observer.json.call_args_list
        self.assertEqual(insert.kwargs, {"role": "app"})
        columns = insert.args[0].split("INSERT INTO user_strategy_configs(", 1)[1].split(")", 1)[0].split(",")
        self.assertEqual(columns, ["owner_user_id", "strategy_id", "strategy_version", "config_json", "daily_enabled"])
        self.assertIn("RETURNING to_json(id)", insert.args[0])
        self.assertIn("SET LOCAL app.actor_user_id=", insert.args[0])
        self.assertEqual(configure.kwargs, {"role": "migration_owner"})
        self.assertIn("configure_owner_beta_paper_v1('" + returned + "'", configure.args[0])
        self.assertNotIn(returned, insert.args[0])
        self.assertEqual(owner.account, "12345678-1234-4234-8234-123456789abc")

    def test_invalid_app_returned_config_id_never_reaches_configure(self):
        for returned in (None, 1, True, {}, b"abcdef01-2345-4234-8234-0123456789ab",
                         "00000000-0000-0000-0000-000000000000",
                         "ABCDEF01-2345-4234-8234-0123456789AB",
                         " abcdef01-2345-4234-8234-0123456789ab", "';DROP TABLE users;--"):
            with self.subTest(returned=returned):
                owner = fixture.FixtureOwner.__new__(fixture.FixtureOwner)
                owner.stop_writer, owner.stop_writer_sent = None, False
                owner.release = fixture.ROOT
                owner.observer = mock.Mock()
                owner.observer.json.return_value = returned
                with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_CONFIG_ID"):
                    owner.configure()
                self.assertEqual(owner.observer.json.call_count, 1)
                self.assertEqual(owner.observer.json.call_args.kwargs, {"role": "app"})
                self.assertFalse(hasattr(owner, "account"))

    @contextlib.contextmanager
    def p3_resources(self, results):
        """Fake command observations only; no Root/Docker authority is created."""
        owner = fixture.FixtureOwner.__new__(fixture.FixtureOwner)
        owner.stop_writer, owner.stop_writer_sent = None, False
        commit = "a" * 40
        owner.manifest = ("LAGRANGE_RELEASE_MANIFEST_V3\ncommit|" + commit + "\n" + "".join(
            "image|%s|lagrange-station-%s:%s|sha256:%064x|%s\n" % (service, service, commit, i + 1, commit)
            for i, service in enumerate(fixture.ops.daily.policy.MANIFEST_V3_SERVICES))).encode()
        image, cid = "sha256:" + format(3, "064x"), "b" * 64
        generation = {"Id": cid, "Created": "2026-11-06T18:00:00.000000001Z", "Image": image,
                      "RestartCount": 0, "Config": {"Image": image},
                      "State": {"Status": "created", "Running": False, "Pid": 0}}
        owner.network_sent = owner.pg_sent = False
        owner.network = owner.pg = owner.observer = None
        owner.contexts = []
        owner.cleanup = {"containers": "PENDING", "backends": "NOT_STARTED", "inputs": "RETAINED",
                         "extractions": "NOT_STARTED"}
        owner.docker = mock.Mock()
        owner.docker.object.return_value = generation
        owner.output = mock.Mock(return_value=cid)
        owner.command = mock.Mock()
        real_run = subprocess.run
        commands = types.SimpleNamespace(run=mock.Mock(side_effect=results),
                                         PIPE=subprocess.PIPE, DEVNULL=subprocess.DEVNULL)
        with tempfile.TemporaryDirectory() as parent:
            owner.root = pathlib.Path(parent, "owned")
            owner.root.mkdir()
            owner.root_id = faults.directory_identity(owner.root)
            owner.lock_fd = os.open(owner.root / "lock", os.O_CREAT | os.O_RDWR, 0o600)
            (owner.root / "secret").write_bytes(b"unit-only-custody")
            try:
                with mock.patch.object(fixture.ops.release, "subprocess", commands):
                    with fixture.P3ExtractionCustody(owner) as custody:
                        owner.extractions = custody
                        with mock.patch.object(owner, "resolve_helpers"):
                            yield owner, custody, commands, image, cid, generation
                    self.assertIs(fixture.ops.release.subprocess, commands)
                self.assertIs(subprocess.run, real_run)
            finally:
                if owner.lock_fd is not None:
                    os.close(owner.lock_fd)

    def test_pending_p3_create_is_recorded_before_delegate_and_blocks_erasure(self):
        def interrupted(*args, **kwargs):
            self.assertEqual(custody.records[0]["state"], "CREATE_PENDING")
            self.assertEqual(owner.cleanup["extractions"], "UNKNOWN")
            raise fixture.FixtureError("FIXTURE_DEADLINE")
        with self.p3_resources(interrupted) as (owner, custody, commands, image, cid, generation):
            with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_DEADLINE"):
                fixture.ops.release._extract_image_elf(image, "/usr/local/bin/api-server")
            close = mock.Mock()
            with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_P3_CREATE_UNKNOWN"):
                owner.dispose(close)
            close.assert_not_called()
            owner.output.assert_not_called()
            owner.command.assert_not_called()
            self.assertTrue((owner.root / "secret").is_file())
            os.fstat(owner.lock_fd)
            self.assertEqual(owner.cleanup["extractions"], "UNKNOWN")
            self.assertNotEqual(owner.cleanup["containers"], "REMOVED")

    def test_failed_real_p3_extractors_keep_captured_generation_and_cleanup_unknown(self):
        for kind in ("elf", "provenance"):
            with self.subTest(kind=kind):
                results = [subprocess.CompletedProcess([], 0, b"b" * 64 + b"\n"),
                           subprocess.CompletedProcess([], 1, b""), subprocess.CompletedProcess([], 1)]
                with self.p3_resources(results) as (owner, custody, commands, image, cid, generation):
                    with self.assertRaises(fixture.ops.release.PaperReleaseError) as error:
                        if kind == "elf":
                            fixture.ops.release._extract_image_elf(image, "/usr/local/bin/api-server")
                        else:
                            fixture.ops.release._extract_image_provenance(image, ("api-server",))
                    self.assertEqual(error.exception.code, "PAPER_RELEASE_IMAGE_CLEANUP")
                    record = custody.records[0]
                    self.assertEqual((record["cid"], record["created"], record["image"]),
                                     (cid, generation["Created"], image))
                    close = mock.Mock()
                    with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_P3_CLEANUP_UNKNOWN"):
                        owner.dispose(close)
                    close.assert_not_called()
                    owner.command.assert_not_called()
                    os.fstat(owner.lock_fd)
                    self.assertTrue((owner.root / "secret").exists())
                    self.assertEqual(owner.cleanup["extractions"], "UNKNOWN")
                    self.assertNotEqual(owner.cleanup["containers"], "REMOVED")

    def test_captured_p3_cid_can_discharge_only_after_actual_terminal_absence_observation(self):
        results = [subprocess.CompletedProcess([], 0, b"b" * 64 + b"\n"),
                   subprocess.CompletedProcess([], 1, b""), subprocess.CompletedProcess([], 1)]
        with self.p3_resources(results) as (owner, custody, commands, image, cid, generation):
            with self.assertRaises(fixture.ops.release.PaperReleaseError):
                fixture.ops.release._extract_image_elf(image, "/usr/local/bin/api-server")
            with self.assertRaises(fixture.FixtureError):
                owner.dispose(mock.Mock())
            self.assertNotEqual(owner.cleanup["containers"], "REMOVED")
            owner.output.return_value = ""  # Explicit later fake actual-ID absence observation.
            fd = owner.lock_fd
            close = mock.Mock()
            owner.dispose(close)
            close.assert_called_once_with()
            self.assertEqual(owner.cleanup["extractions"], "ABSENT")
            self.assertFalse(owner.root.exists())
            with self.assertRaises(OSError):
                os.fstat(fd)
            owner.command.assert_not_called()  # Never delete by image/name or guess a missing CID.
            self.assertTrue(all(call.args[0][4] == "id=" + cid for call in owner.output.call_args_list))

    def test_p3_facade_preserves_exact_arguments_result_and_shared_subprocess(self):
        created = subprocess.CompletedProcess([], 0, b"b" * 64 + b"\n")
        removed = subprocess.CompletedProcess([], 0)
        with self.p3_resources([created, removed]) as (owner, custody, commands, image, cid, generation):
            argv, env = ["docker", "create", image], {"LANG": "C"}
            kwargs = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE,
                      "stderr": subprocess.DEVNULL, "check": False, "env": env}
            self.assertIs(custody.run(argv, **kwargs), created)
            call = commands.run.call_args
            self.assertIs(call.args[0], argv)
            self.assertIs(call.kwargs["env"], env)
            self.assertEqual(call.kwargs, kwargs)
            owner.output.return_value = ""
            self.assertIs(custody.run(["docker", "rm", "-f", cid], check=False), removed)
            custody.reconcile()
            self.assertEqual(owner.cleanup["extractions"], "ABSENT")
            self.assertIs(fixture.ops._PaperContext.__init__.__globals__["release"], fixture.ops.release)
            for name in ("extract", "extract_receipts"):
                function = inspect.signature(fixture.ops.release._actual_elfs).parameters[name].default
                self.assertIs(function.__globals__["subprocess"], custody)
            self.assertIs(fixture.subprocess, subprocess)

    def test_bad_p3_cid_cannot_be_reconstructed_from_image_or_native_labels(self):
        result = subprocess.CompletedProcess([], 0, b"not-a-container-id\n")
        with self.p3_resources([result]) as (owner, custody, commands, image, cid, generation):
            self.assertIs(custody.run(["docker", "create", image]), result)
            with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_P3_CREATE_UNKNOWN"):
                owner.dispose(mock.Mock())
            owner.output.assert_not_called()
            owner.docker.object.assert_not_called()
            owner.command.assert_not_called()
            os.fstat(owner.lock_fd)
            self.assertEqual(owner.cleanup["extractions"], "UNKNOWN")

    def test_p3_generation_change_blocks_cleanup_even_after_successful_rm_result(self):
        results = [subprocess.CompletedProcess([], 0, b"b" * 64 + b"\n"), subprocess.CompletedProcess([], 0)]
        with self.p3_resources(results) as (owner, custody, commands, image, cid, generation):
            custody.run(["docker", "create", image])
            owner.docker.object.return_value = {**generation, "Created": "2026-11-06T18:01:00Z"}
            custody.run(["docker", "rm", "-f", cid])
            with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_P3_IDENTITY_UNKNOWN"):
                owner.dispose(mock.Mock())
            self.assertNotEqual(owner.cleanup["containers"], "REMOVED")
            self.assertEqual(owner.cleanup["extractions"], "UNKNOWN")
            os.fstat(owner.lock_fd)

    def test_failed_p3_generation_capture_cannot_turn_absence_into_owned_proof(self):
        result = subprocess.CompletedProcess([], 0, b"b" * 64 + b"\n")
        with self.p3_resources([result]) as (owner, custody, commands, image, cid, generation):
            owner.docker.object.return_value = {**generation, "Image": "sha256:" + "f" * 64}
            custody.run(["docker", "create", image])
            owner.output.return_value = ""
            with self.assertRaisesRegex(fixture.FixtureError, "FIXTURE_P3_CREATE_UNKNOWN"):
                owner.dispose(mock.Mock())
            owner.output.assert_not_called()
            self.assertEqual(owner.cleanup["extractions"], "UNKNOWN")
            os.fstat(owner.lock_fd)

    def test_small_owned_attach_child_is_reaped_without_database_claim(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL)
        try:
            fixture.ops._NativeInvocation._reap_child(child)
            self.assertIsNotNone(child.poll())
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
            child.stdout.close()

    def test_backup_cleanup_diagnostic_keeps_selected_nested_failure_and_redacts(self):
        backup = fixture.driver._paper_backup()
        owner = object.__new__(backup._HeldPaperSnapshot)
        original_docker = object()
        owner.context = types.SimpleNamespace(docker=original_docker)
        owner.ops = types.SimpleNamespace(_StopDocker=mock.Mock(return_value=object()))
        owner._custody = types.SimpleNamespace(deadline=object())
        owner._closed = owner._selection_taken = owner._poisoned = False
        owner.selected = None
        dump = owner.local_dump = mock.Mock()
        dump.close.side_effect = TimeoutError("DISCARDED_DUMP_PRIVATE_SENTINEL")
        package = owner.package = object.__new__(backup._ArchivePackage)
        package.owner = owner
        package.closed = False
        package.call = mock.Mock()
        package.call.close.side_effect = OSError(5, "RETAINED_CHILD_PRIVATE_SENTINEL")
        package.guest = mock.Mock()
        package.guest.close.side_effect = TimeoutError("DISCARDED_GUEST_PRIVATE_SENTINEL")
        package.process = None
        client = mock.Mock()
        client.close.side_effect = PermissionError(13, "DISCARDED_CLIENT_PRIVATE_SENTINEL")
        owner.clients = [client]

        with self.assertRaisesRegex(backup.PaperBackupError, "PAPER_BACKUP_CLEANUP_UNKNOWN") as raised:
            try:
                owner.close()
            except backup.PaperBackupError as error:
                details = fixture._fixture_failure_details(error)
                raise

        self.assertIsNone(raised.exception.__cause__)
        self.assertIsNone(raised.exception.__context__)
        self.assertTrue(owner._poisoned)
        self.assertFalse(owner._closed)
        self.assertIs(owner.context.docker, original_docker)
        for resource in (dump, package.call, package.guest, client):
            resource.close.assert_called_once_with()
        first, second, retained = details["causes"]
        self.assertEqual(first["cleanup_scope"], "SOURCE_SNAPSHOT")
        self.assertEqual(second["cleanup_scope"], "ARCHIVE_PACKAGE")
        self.assertEqual((retained["kind"], retained["errno"]), ("OSError", 5))
        self.assertNotIn(b"PRIVATE_SENTINEL", fixture.canonical(details))

    def test_backup_cleanup_diagnostic_ignores_foreign_frame_and_missing_failure(self):
        backup = fixture.driver._paper_backup()
        failure = OSError(5, "FOREIGN_PRIVATE_SENTINEL")
        try:
            raise backup.PaperBackupError("PAPER_BACKUP_CLEANUP_UNKNOWN")
        except backup.PaperBackupError as error:
            foreign = fixture._fixture_failure_details(error)
        self.assertEqual(len(foreign["causes"]), 1)
        self.assertNotIn("cleanup_scope", foreign["causes"][0])

        package = object.__new__(backup._ArchivePackage)
        package.owner = types.SimpleNamespace(_poisoned=False)
        package.closed = False
        package.call = package.guest = None
        package.process = object()
        try:
            package.close()
        except backup.PaperBackupError as error:
            owned = fixture._fixture_failure_details(error)
        else:
            self.fail("a retained archive process must block cleanup")
        self.assertEqual(len(owned["causes"]), 1)
        self.assertEqual(owned["causes"][0]["cleanup_scope"], "ARCHIVE_PACKAGE")
        self.assertNotIn(b"FOREIGN_PRIVATE_SENTINEL", fixture.canonical(owned))

    def test_main_emits_closed_error_diagnostic_after_generic_marker(self):
        output = io.StringIO()
        args = ["--source-root", "/fixture/source", "--commit", "a" * 40,
                "--manifest-file", "/fixture/manifest", "--deadline-monotonic-ns", "1"]
        def fail_at_existing_guard(*_args):
            fixture.Deadline(time.monotonic_ns() + 1)
        with (mock.patch.object(fixture.os, "geteuid", return_value=0),
              mock.patch.object(fixture, "run", side_effect=fail_at_existing_guard),
              contextlib.redirect_stdout(output)):
            status = fixture.main(args)
        self.assertEqual(status, 1)
        lines = output.getvalue().splitlines()
        self.assertEqual(lines[0], "PAPER_GENUINE_FIXTURE_FAILED:OWNED_CASE_UNPROVEN")
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[2].startswith("PAPER_GENUINE_FIXTURE_DETAILS="))
        records = [line for line in lines if line.startswith("PAPER_GENUINE_FIXTURE_DIAGNOSTIC=")]
        self.assertEqual(len(records), 1, "the generic marker currently discards the closed failure context")
        value = json.loads(records[0].split("=", 1)[1])
        self.assertEqual(set(value), {"kind", "code", "line", "caller_line", "case", "errno"})
        self.assertEqual((value["kind"], value["code"], value["case"], value["errno"]),
                         ("FixtureError", "FIXTURE_CLEANUP_RESERVE", "UNKNOWN", 0))
        self.assertEqual(records[0].split("=", 1)[1], fixture.canonical(value).decode())
        self.assertGreater(value["line"], 0)
        self.assertGreater(value["caller_line"], 0)
        require_line = fixture.require.__code__.co_firstlineno
        deadline_line = fixture.Deadline.__init__.__code__.co_firstlineno
        self.assertLessEqual(require_line, value["line"])
        self.assertLessEqual(value["line"], require_line + 3)
        self.assertLessEqual(deadline_line, value["caller_line"])
        self.assertLessEqual(value["caller_line"], deadline_line + 10)

        with contextlib.redirect_stdout(output := io.StringIO()), \
             mock.patch.object(fixture.os, "geteuid", return_value=1000):
            status = fixture.main(args)
        self.assertEqual(status, 77)
        self.assertEqual(output.getvalue(),
                         "PAPER_GENUINE_FIXTURE_NOT_RUN:HOSTED_ROOT_PG_FIXTURE_REQUIRED\n")

        with contextlib.redirect_stdout(output := io.StringIO()), \
             mock.patch.object(fixture.os, "geteuid", return_value=0), \
             mock.patch.object(fixture, "run", side_effect=fixture.FixtureNotRun("private reason")):
            status = fixture.main(args)
        self.assertEqual(status, 77)
        self.assertEqual(output.getvalue(),
                         "PAPER_GENUINE_FIXTURE_NOT_RUN:HOSTED_ROOT_PG_FIXTURE_REQUIRED\n")

        result = {"status": "PASS", "marker": "existing-success-json"}
        with contextlib.redirect_stdout(output := io.StringIO()), \
             mock.patch.object(fixture.os, "geteuid", return_value=0), \
             mock.patch.object(fixture, "run", return_value=result) as run_mock:
            status = fixture.main(args)
        self.assertEqual(status, 0)
        self.assertEqual(output.getvalue(), fixture.canonical(result).decode() + "\n")
        run_mock.assert_called_once_with("/fixture/source", "a" * 40,
                                         "/fixture/manifest", 1)

    def test_failure_projection_is_closed_and_private(self):
        import ast

        tree = ast.parse(PATH.read_text())
        source_codes = set()
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "require" and len(node.args) >= 2
                    and isinstance(node.args[1], ast.Constant)
                    and type(node.args[1].value) is str
                    and node.args[1].value.startswith("FIXTURE_")):
                source_codes.add(node.args[1].value)
            if (isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)
                    and isinstance(node.exc.func, ast.Name) and node.exc.func.id == "FixtureError"
                    and node.exc.args and isinstance(node.exc.args[0], ast.Constant)
                    and type(node.exc.args[0].value) is str
                    and node.exc.args[0].value.startswith("FIXTURE_")):
                source_codes.add(node.exc.args[0].value)
        source_codes.discard("FIXTURE_SQL_")
        self.assertEqual(fixture._CLOSED_FIXTURE_CODES, frozenset(source_codes))
        self.assertEqual(len(source_codes), 151)
        self.assertNotIn("FIXTURE_SQL_", fixture._CLOSED_FIXTURE_CODES)
        self.assertNotIn("FIXTURE_SQL_57014", fixture._CLOSED_FIXTURE_CODES)

        secret = "DIAGNOSTIC-SECRET-SENTINEL-7f319"
        expected_keys = {"kind", "code", "line", "caller_line", "case", "errno"}
        def check_closed(error, *, kind=None, code="UNKNOWN", errno=0):
            projected = fixture._fixture_failure_diagnostic(error)
            self.assertEqual(set(projected), expected_keys)
            self.assertEqual(projected["code"], code)
            self.assertEqual(projected["errno"], errno)
            if kind is not None:
                self.assertEqual(projected["kind"], kind)
            self.assertEqual(type(projected["kind"]), str)
            self.assertEqual(type(projected["case"]), str)
            for key in ("line", "caller_line", "errno"):
                self.assertEqual(type(projected[key]), int)
                self.assertGreaterEqual(projected[key], 0)
                self.assertLessEqual(projected[key], 1_000_000)
            encoded = fixture.canonical(projected)
            self.assertNotIn(secret.encode(), encoded)
            return projected, encoded

        free_text = fixture.FixtureError(secret)
        free_text.case = secret
        free_text.code = secret
        free_text.command = secret
        free_text.__cause__ = free_text
        free_text.__context__ = free_text
        check_closed(free_text, kind="FixtureError")
        output = io.StringIO()
        def raise_secret(*_args):
            raise fixture.FixtureError(secret)
        with (mock.patch.object(fixture.os, "geteuid", return_value=0),
              mock.patch.object(fixture, "run", side_effect=raise_secret),
              contextlib.redirect_stdout(output)):
            self.assertEqual(fixture.main(["--source-root", "/fixture", "--commit", "c" * 40,
                                           "--manifest-file", "/manifest",
                                           "--deadline-monotonic-ns", "1"]), 1)
        self.assertNotIn(secret, output.getvalue())
        self.assertEqual(len(output.getvalue().splitlines()), 3)
        for args in ((), ("FIXTURE_DEADLINE", "extra"), ("FIXTURE_SQL_",),
                     ("FIXTURE_SQL_57014",), ("FIXTURE_OWNED_CASE_UNPROVEN",),
                     (type("DiagnosticString", (str,), {})("FIXTURE_DEADLINE"),)):
            malformed = fixture.FixtureError()
            malformed.args = args
            check_closed(malformed, kind="FixtureError")
        malformed = fixture.FixtureError()
        malformed.args = (["FIXTURE_DEADLINE"],)
        check_closed(malformed, kind="FixtureError")

        class PoisonFixtureError(fixture.FixtureError):
            def __getattribute__(self, _name):
                raise AssertionError(secret)
            def __str__(self):
                raise AssertionError(secret)
            def __repr__(self):
                raise AssertionError(secret)

        unknown = fixture._unknown_fixture_diagnostic()
        poisoned = PoisonFixtureError(secret)
        self.assertEqual(fixture._fixture_failure_diagnostic(poisoned), unknown)
        self.assertEqual(fixture._fixture_failure_diagnostic(object()), unknown)
        self.assertEqual(fixture._fixture_failure_diagnostic(True), unknown)
        self.assertEqual(fixture._fixture_failure_diagnostic(RuntimeError(secret)), unknown)
        self.assertEqual(fixture._fixture_failure_diagnostic(Exception(secret))["kind"], "UnexpectedError")

        for raw_errno, expected_errno in ((13, 13), (-1, 0), (4096, 0), (True, 0), (secret, 0)):
            error = OSError()
            error.errno = raw_errno
            check_closed(error, kind="OSError", errno=expected_errno)
        error = OSError(secret)
        foreign = {}
        try:
            exec(compile("raise OSError(13, '" + secret + "')", "foreign-diagnostic-frame.py", "exec"),
                 foreign)
        except OSError as caught:
            error = caught
        positions, encoded = check_closed(error, kind="OSError", errno=13)
        self.assertEqual((positions["line"], positions["caller_line"], positions["case"]),
                         (0, 0, "UNKNOWN"))
        self.assertNotIn(b"foreign-diagnostic-frame.py", encoded)

        def deep_failure(depth):
            if depth:
                return deep_failure(depth - 1)
            raise ValueError(secret)
        try:
            deep_failure(70)
        except ValueError as caught:
            positions, encoded = check_closed(caught, kind="ValueError")
        self.assertEqual((positions["line"], positions["caller_line"], positions["case"]),
                         (0, 0, "UNKNOWN"))
        self.assertNotIn(secret.encode(), encoded)

    def test_case_projection_requires_current_runner_method_frame(self):
        args = ["--source-root", "/fixture/source", "--commit", "b" * 40,
                "--manifest-file", "/fixture/manifest", "--deadline-monotonic-ns", "1"]

        @contextlib.contextmanager
        def stop_before_resources(*_args, **_kwargs):
            raise fixture.FixtureError("FIXTURE_DEADLINE")
            yield None

        def run_case(method, argument=None):
            runner = object.__new__(fixture.FixtureRunner)
            with mock.patch.object(fixture.FixtureRunner, "fixture_case", new=stop_before_resources):
                if method == "positive":
                    runner.positive(argument)
                elif method == "fault":
                    runner.fault(argument)
                else:
                    runner.restore_negative()

        def invoke_main(method, argument=None):
            output = io.StringIO()
            with (mock.patch.object(fixture.os, "geteuid", return_value=0),
                  mock.patch.object(fixture, "run", side_effect=lambda *_args: run_case(method, argument)),
                  contextlib.redirect_stdout(output)):
                status = fixture.main(args)
            self.assertEqual(status, 1)
            self.assertEqual(output.getvalue().splitlines()[0],
                             "PAPER_GENUINE_FIXTURE_FAILED:OWNED_CASE_UNPROVEN")
            record = [line for line in output.getvalue().splitlines()
                      if line.startswith("PAPER_GENUINE_FIXTURE_DIAGNOSTIC=")]
            self.assertEqual(len(record), 1)
            return json.loads(record[0].split("=", 1)[1])

        for purpose in ("STOP", "BACKUP"):
            with self.subTest(purpose=purpose):
                value = invoke_main("positive", purpose)
                self.assertEqual((value["kind"], value["code"], value["case"]),
                                 ("FixtureError", "FIXTURE_DEADLINE", purpose))
        with self.subTest(purpose="restore"):
            value = invoke_main("restore")
            self.assertEqual(value["case"], "RESTORE_UNVERIFIED_ARCHIVE_REJECTED")
        fault_cases = {"installation": "INSTALLATION", "floor": "FLOOR", "stage": "STAGE",
                       "result-delete": "RESULT_DELETE", "result-replace": "RESULT_REPLACE",
                       "attach-cancel": "ATTACH_CANCEL", "cleanup": "CLEANUP"}
        self.assertEqual(fixture._FIXTURE_DIAGNOSTIC_FAULT_CASES, fault_cases)
        for kind, expected in fault_cases.items():
            with self.subTest(kind=kind):
                value = invoke_main("fault", kind)
                self.assertEqual(value["case"], expected)
        for method, argument in (("positive", "OTHER"), ("fault", "cleanup-secret")):
            with self.subTest(method=method, argument=argument):
                self.assertEqual(invoke_main(method, argument)["case"], "UNKNOWN")

        def outside_runner(*_args):
            raise fixture.FixtureError("FIXTURE_DEADLINE")
        output = io.StringIO()
        with (mock.patch.object(fixture.os, "geteuid", return_value=0),
              mock.patch.object(fixture, "run", side_effect=outside_runner),
              contextlib.redirect_stdout(output)):
            self.assertEqual(fixture.main(args), 1)
        record = [line for line in output.getvalue().splitlines()
                  if line.startswith("PAPER_GENUINE_FIXTURE_DIAGNOSTIC=")]
        self.assertEqual(json.loads(record[0].split("=", 1)[1])["case"], "UNKNOWN")


class PrePaperInstallDecisionTests(unittest.TestCase):
    """Decision tests for the pre-Paper installation case; none is hosted evidence."""
    COMMIT = "c" * 40
    SERVICES = fixture.ops.daily.policy.MANIFEST_V3_SERVICES

    def manifest(self, images, commit=None):
        commit = commit or self.COMMIT
        return ("LAGRANGE_RELEASE_MANIFEST_V3\ncommit|" + commit + "\n" + "".join(
            "image|" + s + "|lagrange-station-" + s + ":" + commit + "|" + images[s] + "|" + commit + "\n"
            for s in self.SERVICES)).encode()

    def real_images(self):
        return {s: "sha256:" + "%064x" % (index + 1) for index, s in enumerate(self.SERVICES)}

    def subset_images(self):
        images = self.real_images()
        for service in self.SERVICES:
            if service not in ("api-server", "paper-scheduler"):
                images[service] = "sha256:" + "a" * 64
        return images

    def test_run_adds_the_case_once_after_the_ten_lifecycle_cases(self):
        tree = ast.parse(inspect.getsource(fixture.run))
        calls = [(node.lineno, node.func.attr) for node in ast.walk(tree)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                 and isinstance(node.func.value, ast.Name) and node.func.value.id == "runner"]
        names = [name for _line, name in sorted(calls)]
        self.assertEqual(names, ["positive", "positive", "restore_negative", "fault", "pre_paper_install",
                                 "backup_restart", "off_consent_backup"])

    def test_only_the_exact_lifecycle_subset_is_not_run(self):
        self.assertFalse(fixture.lifecycle_subset_manifest(self.manifest(self.real_images())))
        self.assertTrue(fixture.lifecycle_subset_manifest(self.manifest(self.subset_images())))
        for real in ("db-migrate", "web"):
            images = self.subset_images()
            images[real] = "sha256:" + "b" * 64
            with self.subTest(real=real), self.assertRaises(fixture.FixtureError) as caught:
                fixture.lifecycle_subset_manifest(self.manifest(images))
            self.assertEqual(caught.exception.args, ("FIXTURE_MANIFEST_V3",))
        runner = object.__new__(fixture.FixtureRunner)
        runner.manifest, runner.results = self.manifest(self.subset_images()), []
        with mock.patch.object(fixture, "FixtureOwner", side_effect=AssertionError("no resources")):
            runner.pre_paper_install()
        self.assertEqual(runner.results, [{"case": "PRE_PAPER_INSTALL", "status": "NOT_RUN",
                                           "reason": "LIFECYCLE_SUBSET_PLACEHOLDER_IMAGES"}])

    def test_backup_restart_skips_missing_migration_image_before_creating_resources(self):
        runner = fixture.FixtureRunner(None, self.COMMIT, self.manifest(self.subset_images()), None, None)
        with mock.patch.object(runner, "fixture_case", side_effect=AssertionError("no resources")):
            runner.backup_restart()
        self.assertEqual(runner.results, [{"case": "BACKUP_RESTART", "status": "NOT_RUN",
                                           "reason": "LIFECYCLE_SUBSET_PLACEHOLDER_IMAGES"}])

    def test_backup_restart_pass_is_appended_after_original_custody_cleanup(self):
        runner = fixture.FixtureRunner(None, self.COMMIT, self.manifest(self.real_images()), None, None)
        args = (object(), 9, object(), object(), object(), mock.Mock())
        result = {"case": "BACKUP_RESTART", "status": "PASS", "linked_begin": 1}

        @contextlib.contextmanager
        def fixture_case(purpose, *, case):
            self.assertEqual((purpose, case), ("BACKUP", "BACKUP_RESTART"))
            yield args
            self.assertEqual(runner.results, [])

        with mock.patch.object(runner, "fixture_case", side_effect=fixture_case), \
                mock.patch.object(runner, "_backup_restart_steps", return_value=result) as steps:
            runner.backup_restart()
        steps.assert_called_once_with(*args)
        self.assertEqual(runner.results, [result])

    def test_guard_argv_is_the_deploy_activation_argv(self):
        root = "/var/lib/lagrange-paper-operations-fixture-unit"
        script = str(fixture.ROOT / "scripts/ops/lib/owner-beta-paper-release.py")
        base = ["/usr/bin/python3", script, "reader-guard", "--install-root", root,
                "--target-release", root + "/releases/" + self.COMMIT, "--commit", self.COMMIT]
        self.assertEqual(fixture.guard_argv(root, self.COMMIT, 9),
                         [*base, "--history-inventory", "--lock-fd", "9"])
        self.assertEqual(fixture.guard_argv(root, self.COMMIT), base)
        for fd in (2, "9", True):
            with self.subTest(fd=fd), self.assertRaises(fixture.FixtureError):
                fixture.guard_argv(root, self.COMMIT, fd)
        self.assertEqual(fixture.deploy_check_argv(root, self.COMMIT),
                         ["/bin/bash", str(fixture.ROOT / "scripts/ops/deploy-production-release.sh"),
                          "--check", "--commit", self.COMMIT, "--install-root", root])

    def test_backup_inventory_argv_is_the_production_backup_adapter(self):
        argv = fixture.backup_inventory_argv("/r", "/r/releases/" + self.COMMIT, self.COMMIT, 7)
        self.assertEqual(argv[:5], ["/usr/bin/python3", "-I", "-S", "-B", "-c"])
        self.assertEqual(argv[6:], [str(fixture.ROOT / "scripts/ops/lib/owner-beta-paper-backup.py"),
                                    "/r", "/r/releases/" + self.COMMIT, self.COMMIT, "7"])
        program = argv[5]
        compile(program, "<backup-adapter>", "exec")
        self.assertIn("module.inspect_locked_install(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]))",
                      program)
        text = (fixture.ROOT / "scripts/ops/run-production-backup.sh").read_text()
        for broken in (text.replace("paper_result=$(", "paper_result=$( "), text + "\n" + text):
            with self.assertRaises(fixture.FixtureError):
                fixture.backup_inventory_argv("/r", "/r/x", self.COMMIT, 7, text=broken)
        with self.assertRaises(fixture.FixtureError):
            fixture.backup_inventory_argv("/r", "/r/x", self.COMMIT, 2)

    def test_release_inputs_argv_is_the_apply_invocation(self):
        source, root = "d" * 40, "/var/lib/lagrange-paper-operations-fixture-unit"
        argv = fixture.release_inputs_argv(root, self.COMMIT, source, root + "/i", root + "/i/o", daily=False)
        self.assertEqual(argv, ["/usr/bin/python3", "-I", "-B", str(fixture.ROOT / "scripts/ops/simulation-release-inputs.py"),
                                "--apply", "--commit", self.COMMIT,
                                "--manifest", root + "/releases/" + self.COMMIT + "/.lagrange-release-manifest",
                                "--receipt", root + "/i/artifact.json", "--complete", root + "/i/COMPLETE",
                                "--previous-release", root + "/releases/" + source, "--output-dir", root + "/i/o"])
        self.assertEqual(fixture.release_inputs_argv(root, self.COMMIT, source, root + "/i", root + "/i/o",
                                                     daily=True), [*argv, "--daily"])

    def test_deploy_apply_uses_the_pinned_checkout_and_complete_simulation_inputs(self):
        root = pathlib.Path("/var/lib/lagrange-paper-operations-fixture-unit")
        inputs, source = root / "release-inputs", pathlib.Path("/pinned-source")
        output = inputs / "simulation"
        argv = fixture.deploy_apply_argv(source, root, self.COMMIT, inputs, output)
        self.assertEqual(argv, [
            "/bin/bash", str(source / "scripts/ops/deploy-production-release.sh"), "--apply",
            "--commit", self.COMMIT, "--install-root", str(root),
            "--env-source", str(inputs / "release.env"),
            "--release-manifest", str(inputs / ".lagrange-release-manifest"),
            "--simulation-config-source", str(output / "simulation-config.json"),
            "--simulation-receipt-source", str(output / "simulation-artifact.json"),
            "--simulation-complete-source", str(output / "simulation-COMPLETE")])

    def test_apply_requires_the_production_transition_refusal(self):
        refusal = b"SIMULATION_OPERATION_REJECTED\ndeploy-production-release: simulation transition failed\n"
        result = fixture.subprocess.CompletedProcess([], 1, b"", refusal)
        fixture.require_apply_transition_refusal(result)
        for exit_code, stdout, stderr in (
            (0, b"", refusal),
            (1, b"PRODUCTION_RELEASE_APPLY: PASS\n", refusal),
            (1, b"", b"deploy-production-release: Paper history preflight failed before publication\n"),
            (1, b"", b"deploy-production-release: simulation transition failed\n"),
            (1, b"", refusal + b"unexpected diagnostic\n"),
        ):
            with self.subTest(exit_code=exit_code, stdout=stdout, stderr=stderr), \
                    self.assertRaisesRegex(fixture.FixtureError, "^FIXTURE_PRE_PAPER_APPLY_TRANSITION$"):
                fixture.require_apply_transition_refusal(
                    fixture.subprocess.CompletedProcess([], exit_code, stdout, stderr))

    def test_previous_release_configs_are_valid_for_s_only(self):
        simulation = fixture.load("paper_genuine_fixture_simulation_release",
                                  fixture.ROOT / "scripts/ops/lib/owner-beta-simulation-release.py")
        source, images = fixture.pre_paper_source_commit(self.COMMIT), self.real_images()
        configs = fixture.previous_release_configs(simulation, source, self.manifest(images, source), images)
        install = fixture.ops.daily.install
        self.assertEqual(set(configs), {".owner-beta-simulation", ".owner-beta-daily"})
        config = simulation.validate_config(configs[".owner-beta-simulation"], source)
        self.assertEqual(config["image_id"], images[simulation.BIN])
        self.assertEqual(install.validate_config(configs[".owner-beta-daily"], source)["code_commit"], source)
        with self.assertRaises(simulation.SimulationInstallError):
            simulation.validate_config(configs[".owner-beta-simulation"], self.COMMIT)
        with self.assertRaises(install.DailyInstallError):
            install.validate_config(configs[".owner-beta-daily"], self.COMMIT)

    def test_release_inputs_run_while_s_is_current_then_installer_publishes_target(self):
        source = inspect.getsource(fixture.FixtureRunner._pre_paper_steps)
        order = [source.index(text) for text in (
            'os.symlink("releases/" + source_commit, root / "current")',
            'faults.append("PAPER_OBJECT_WITHOUT_ROW_UNKNOWN")', "ops.release._extract_image_member(",
            "previous_release_configs(", "for with_daily in (False, True):", "release_inputs_argv(",
            'command_witness("release-inputs-daily"', "SIMULATION_INPUTS_PREVIOUS_NOT_CURRENT",
            'shutil.rmtree(root / "releases" / source_commit / directory)', "self._pre_paper_apply(",
            'pre_paper_publication_witness(target, commit, outputs[False]',
            "history_receipt_value(apply_receipt_bytes, expected)",
            "self._pre_paper_apply_with_source_api(",
            "history_receipt_value(switched_receipt_bytes, expected)", "shutil.rmtree(inputs)",
            'backup.stdout == b"LEGACY_EMPTY\\n"',
            'return {"case": PRE_PAPER_CASE')]
        self.assertEqual(order, sorted(order))
        self.assertIn("run_owned(release_inputs_argv(", source)
        self.assertIn("daily=with_daily), env=PRE_PAPER_ENV", source)
        self.assertIn('"apply": "PUBLISHED_TRANSITION_REFUSED"', source)
        positive = inspect.getsource(fixture.FixtureRunner._pre_paper_apply_with_source_api)
        self.assertIn("owner.start_pre_paper_source_api(", positive)
        self.assertIn('"apply_with_source_api": "SWITCHED_OFF"', positive)
        self.assertIn('"simulation_start": "NOT_RUN"', positive)
        self.assertIn('"simulation_start_reason": "PRIVATE_INVESTOR_V3_BYTES_NOT_AVAILABLE_IN_GITHUB"', positive)
        for code in ("FIXTURE_PRE_PAPER_RELEASE_INPUTS", "FIXTURE_PRE_PAPER_APPLY_PUBLICATION",
                     "FIXTURE_PRE_PAPER_APPLY_TRANSITION", "FIXTURE_PRE_PAPER_APPLY_SUCCESS",
                     "FIXTURE_PRE_PAPER_HANDOFF", "FIXTURE_PRE_PAPER_SOURCE_API",
                     "FIXTURE_PRE_PAPER_SOURCE_API_CLEANUP"):
            self.assertIn(code, fixture._CLOSED_FIXTURE_CODES)

    def test_source_api_health_and_generation_are_observed_from_the_exact_container(self):
        operations = fixture.load("paper_genuine_fixture_simulation_operations",
                                   fixture.ROOT / "scripts/ops/lib/owner-beta-simulation-operations.py")
        generation = operations.ApiGeneration("8" * 64, "created", "started", 0)
        cid, image = generation.identity, "sha256:" + "3" * 64
        docker = types.SimpleNamespace(object=mock.Mock(return_value={
            "Id": cid, "Image": image,
            "State": {"Running": True, "Health": {"Status": "healthy"}},
        }))
        deadline = types.SimpleNamespace(seconds=mock.Mock(side_effect=lambda value, **_kw: value))
        simulation_ops = types.SimpleNamespace(OperationError=operations.OperationError,
            _api_ids=mock.Mock(return_value=[cid]),
            _api_observe=mock.Mock(return_value=(generation, True, "unless-stopped")))
        self.assertEqual(fixture.wait_for_pre_paper_api_ready(docker, deadline, simulation_ops,
            "fixture-project", self.COMMIT, image, cid, generation), generation)
        simulation_ops._api_observe.return_value = (
            operations.ApiGeneration(cid, "changed", "started", 1), True, "unless-stopped")
        with self.assertRaisesRegex(fixture.FixtureError, "^FIXTURE_PRE_PAPER_SOURCE_API$"):
            fixture.wait_for_pre_paper_api_ready(docker, deadline, simulation_ops,
                "fixture-project", self.COMMIT, image, cid, generation)

    def test_source_api_disposal_removes_only_the_captured_container_generation(self):
        operations = fixture.load("paper_genuine_fixture_simulation_operations",
                                   fixture.ROOT / "scripts/ops/lib/owner-beta-simulation-operations.py")
        cid, image, source = "8" * 64, "sha256:" + "3" * 64, fixture.pre_paper_source_commit(self.COMMIT)
        nonce, project, network_name = "a" * 32, "fixture-project", "fixture-project_owner-beta-db"
        generation = operations.ApiGeneration(cid, "created", "started", 0)
        labels = {"com.docker.compose.project": project, "com.docker.compose.service": "api-server",
            "com.docker.compose.oneoff": "False", fixture.REVISION_LABEL: source,
            "io.lagrange.paper-fixture.source-api": nonce}
        network = {"Id": "network-id", "Name": network_name, "Internal": True,
            "Labels": {"com.docker.compose.project": project,
                       "com.docker.compose.network": "owner-beta-db"}}
        value = {"Id": cid, "Image": image, "Created": generation.created, "RestartCount": 0,
            "Path": "/usr/local/bin/api-server", "Args": [],
            "Config": {"Labels": labels, "User": "10001:10001",
                       "Entrypoint": ["/usr/local/bin/api-server"], "Cmd": None},
            "HostConfig": {"PortBindings": None, "PublishAllPorts": False},
            "State": {"Running": False, "Status": "exited", "StartedAt": generation.started},
            "NetworkSettings": {"Networks": {network_name: {"NetworkID": "network-id"}}}}

        def owner_for(container):
            owner = object.__new__(fixture.FixtureOwner)
            owner.source_api_disposed = False
            owner.source_api_nonce, owner.source_api_image, owner.source_api_commit = nonce, image, source
            owner.source_api_cid, owner.source_api_generation = cid, generation
            owner.project, owner.network = project, "network-id"
            owner.cleanup = {}
            owner.deadline = types.SimpleNamespace(seconds=mock.Mock(side_effect=lambda seconds, **_kw: seconds))
            owner.output = mock.Mock(side_effect=[cid, ""])
            owner.command = mock.Mock()
            owner.docker = types.SimpleNamespace(object=mock.Mock(side_effect=lambda kind, _identity, *_args:
                network if kind == "network" else container))
            return owner

        owner = owner_for(value)
        fixture.FixtureOwner.dispose_source_api(owner)
        self.assertEqual(owner.cleanup["source_api"], "REMOVED")
        owner.command.assert_called_once_with(["rm", cid], cleanup=True)
        self.assertTrue(owner.source_api_disposed)

        for bad in ({**value, "Image": "sha256:" + "4" * 64},
                    {**value, "State": {"Running": False, "Status": "exited", "StartedAt": "changed"}}):
            candidate = owner_for(bad)
            with self.subTest(image=bad.get("Image"), state=bad.get("State")), \
                    self.assertRaisesRegex(fixture.FixtureError,
                                           "^FIXTURE_PRE_PAPER_SOURCE_API_CLEANUP$"):
                fixture.FixtureOwner.dispose_source_api(candidate)
            candidate.command.assert_not_called()

    def test_pre_paper_role_passwords_use_the_disposable_database_superuser(self):
        image = "sha256:" + "1" * 64
        network = {"Id": "network-id", "Name": "fixture-project_owner-beta-db", "Internal": True,
                   "Labels": {"com.docker.compose.project": "fixture-project",
                              "com.docker.compose.network": "owner-beta-db"}}
        container = {"Id": "postgres-id", "Image": image, "Created": "created", "RestartCount": 0,
                     "Config": {"Image": fixture.ops.POSTGRES_IMAGE, "Labels": {
                         "com.docker.compose.project": "fixture-project", "com.docker.compose.service": "postgres"}},
                     "State": {"Running": True, "StartedAt": "started"},
                     "NetworkSettings": {"Networks": {"db": {"NetworkID": "network-id",
                                                                  "Aliases": ["postgres"]}}}}
        docker = types.SimpleNamespace(object=mock.Mock(side_effect=lambda kind, _identity, *_args:
            network if kind == "network" else container))
        owner = types.SimpleNamespace(network="network-id", pg="postgres-id", pg_image=image,
            project="fixture-project", docker=docker, deadline=types.SimpleNamespace(seconds=mock.Mock()))
        owner.command = mock.Mock(return_value=subprocess.CompletedProcess([], 0, b"", b""))
        observer = fixture.PgObserver(owner)
        passwords = fixture.pre_paper_api_role_passwords(observer)
        argv, sql_bytes = owner.command.call_args.args[:2]
        sql = sql_bytes.decode("ascii")
        self.assertIn("psql", argv)
        self.assertEqual(argv[argv.index("-U") + 1], "lagrange")
        self.assertEqual(set(passwords), {"app", "admin", "audit_writer"})
        for role, password in passwords.items():
            self.assertIn("ALTER ROLE " + role + " PASSWORD '" + password + "';", sql)
        self.assertNotIn("migration_owner PASSWORD", sql)

    def test_source_api_apply_reuses_refused_publication_and_checks_the_stopped_generation(self):
        source_commit = fixture.pre_paper_source_commit(self.COMMIT)
        manifest = self.manifest(self.real_images())
        source_image, target_image = "sha256:" + "3" * 64, "sha256:" + "4" * 64
        operations = fixture.load("paper_genuine_fixture_simulation_operations",
                                   fixture.ROOT / "scripts/ops/lib/owner-beta-simulation-operations.py")
        simulation = fixture.load("paper_genuine_fixture_simulation_release",
                                   fixture.ROOT / "scripts/ops/lib/owner-beta-simulation-release.py")

        for mismatch in (False, True):
            with self.subTest(mismatch=mismatch), tempfile.TemporaryDirectory() as temporary:
                base = pathlib.Path(temporary)
                root = base / "root"
                releases = root / "releases"
                target = releases / self.COMMIT
                source = releases / source_commit
                root.mkdir(mode=0o700)
                releases.mkdir()
                target.mkdir()
                source.mkdir()
                inputs = base / "inputs"
                inputs.mkdir()
                simulation_inputs = base / "simulation-inputs"
                simulation_inputs.mkdir()
                sidecars = (b"config", b"artifact", b"complete")
                for name, value in zip(fixture.RELEASE_INPUT_FILES, sidecars):
                    (simulation_inputs / name).write_bytes(value)

                owner = object.__new__(fixture.FixtureOwner)
                owner.root, owner.project = root, "fixture-project"
                owner.source = base / "source"
                owner.deadline = types.SimpleNamespace(seconds=mock.Mock(side_effect=lambda value, **_kw: value))
                owner.lock_fd = os.open(root / fixture.ops.LOCK_NAME, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
                fcntl.flock(owner.lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                owner.root_id = fixture.faults.directory_identity(root)
                owner._release_env = fixture.FixtureOwner._release_env.__get__(owner)
                env = owner._release_env(self.COMMIT)
                (inputs / "release.env").write_bytes(env)
                (inputs / fixture.ops.release.MANIFEST_NAME).write_bytes(manifest)
                (target / ".lagrange-release").write_bytes((self.COMMIT + "\n").encode())
                (target / fixture.ops.release.MANIFEST_NAME).write_bytes(manifest)
                (target / "deploy/compose").mkdir(parents=True)
                (target / "deploy/compose/.env").write_bytes(env)
                config = target / str(pathlib.Path(simulation.CONFIG_DIRECTORY) / simulation.CONFIG_NAME)
                config.parent.mkdir(parents=True)
                config.write_bytes(sidecars[0])
                receipt = target / ".owner-beta-simulation-receipt"
                receipt.mkdir()
                (receipt / "artifact.json").write_bytes(sidecars[1])
                (receipt / "COMPLETE").write_bytes(sidecars[2])
                current = root / "current"
                current.symlink_to("releases/" + source_commit)
                witness = fixture.pre_paper_publication_witness(target, self.COMMIT,
                    simulation_inputs, env, manifest)
                generation = operations.ApiGeneration("8" * 64, "created", "started", 0)
                owner.start_pre_paper_source_api = mock.Mock(return_value=generation)
                owner.docker = types.SimpleNamespace(object=mock.Mock(return_value={
                    "State": {"Running": False, "Status": "exited", "ExitCode": 0}}))
                owner.observer = types.SimpleNamespace(sql=mock.Mock(side_effect=[b"65:65:t", b"0"]))
                runner = object.__new__(fixture.FixtureRunner)
                runner.source, runner.commit, runner.manifest = owner.source, self.COMMIT, manifest
                runner.deadline = owner.deadline
                target_binding, pins = object(), {"image": "target-binding"}
                handoff = {"phase": "switched", "project": owner.project, "source_commit": source_commit,
                    "target_commit": self.COMMIT, "source_manifest": "source-manifest",
                    "target_manifest": "target-manifest", "source_api_image": source_image,
                    "target_api_image": target_image, "source_binding": None, "target_binding": pins,
                    "api_generation": [generation.identity, generation.created, generation.started,
                                       generation.restarts if not mismatch else generation.restarts + 1],
                    "worker_generation": None, "worker_running": False, "worker_policy": None,
                    "target_api_generation": None}

                def installer(_argv, **_kwargs):
                    self.assertTrue((inputs / "release.env").is_file())
                    self.assertEqual((inputs / fixture.ops.release.MANIFEST_NAME).read_bytes(), manifest)
                    new_target = releases / self.COMMIT
                    new_target.mkdir()
                    temp_link = root / ".current.test"
                    temp_link.symlink_to("releases/" + self.COMMIT)
                    os.replace(temp_link, current)
                    pending = root / operations.HANDOFF_PENDING
                    fd = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    try:
                        os.fchmod(fd, 0o600)
                        os.write(fd, operations.daily.install.canonical(handoff))
                    finally:
                        os.close(fd)
                    expected = ("PRODUCTION_RELEASE_APPLY: PASS commit=" + self.COMMIT + " release=" +
                                str(new_target) + " manifest=installed-v2\n").encode()
                    return subprocess.CompletedProcess([], 0, expected, b"")

                patches = (
                    mock.patch.object(fixture, "run_owned", side_effect=installer),
                    mock.patch.object(fixture, "command_witness"),
                    mock.patch.object(fixture, "write_new", side_effect=AssertionError("reuse staged inputs")),
                    mock.patch.object(fixture, "require_pre_paper_root"),
                    mock.patch.object(fixture.ops.daily, "read_context",
                                      return_value=({"OWNER_BETA_PAPER_MODE": "disabled"}, {})),
                    mock.patch.object(operations, "_handoff_read", return_value=handoff),
                    mock.patch.object(operations, "binding_from_release", return_value=target_binding),
                    mock.patch.object(operations, "_binding_pins", return_value=pins),
                    mock.patch.object(operations, "_manifest_digest",
                                      side_effect=["source-manifest", "target-manifest"]),
                    mock.patch.object(operations, "verify_fence"),
                    mock.patch.object(operations, "_api_ids", return_value=[generation.identity]),
                )
                try:
                    with contextlib.ExitStack() as stack:
                        for patcher in patches:
                            stack.enter_context(patcher)
                        if mismatch:
                            with self.assertRaisesRegex(fixture.FixtureError, "^FIXTURE_PRE_PAPER_HANDOFF$"):
                                runner._pre_paper_apply_with_source_api(owner, source_commit, source_image,
                                    target_image, inputs, simulation_inputs, {}, witness["identity"], witness)
                        else:
                            result = runner._pre_paper_apply_with_source_api(owner, source_commit, source_image,
                                target_image, inputs, simulation_inputs, {}, witness["identity"], witness)
                            self.assertEqual(result["apply_with_source_api"], "SWITCHED_OFF")
                            self.assertEqual(result["source_api"]["stopped_exit_code"], 0)
                            self.assertEqual(result["handoff"]["phase"], "switched")
                            self.assertEqual(os.readlink(current), "releases/" + self.COMMIT)
                            held = inputs / "refused-published-target"
                            self.assertEqual(fixture.faults.directory_identity(held), witness["identity"])
                            self.assertEqual(fixture.pre_paper_publication_witness(held, self.COMMIT,
                                simulation_inputs, env, manifest), witness)
                finally:
                    os.close(owner.lock_fd)

    def test_source_commit_manifest_and_relabel_are_config_only(self):
        source = fixture.pre_paper_source_commit(self.COMMIT)
        self.assertRegex(source, r"^[0-9a-f]{40}$")
        self.assertNotEqual(source, self.COMMIT)
        self.assertEqual(source, fixture.pre_paper_source_commit(self.COMMIT))
        images = self.real_images()
        data = fixture.pre_paper_manifest(source, images)
        self.assertEqual(data, self.manifest(images, source))
        self.assertEqual(fixture.manifest_images(data), images)
        with self.assertRaises(fixture.FixtureError):
            fixture.pre_paper_manifest(source, {k: v for k, v in images.items() if k != "web"})
        reference = "lagrange-station-db-migrate:" + self.COMMIT
        self.assertEqual(fixture.relabel_dockerfile(reference, source),
                         ("FROM " + reference + "\nLABEL org.opencontainers.image.revision=" + source
                          + "\n").encode())
        for bad in ("sha256:" + "a" * 64, "lagrange-station-db-migrate:latest", reference + "\nRUN id"):
            with self.subTest(bad=bad), self.assertRaises(fixture.FixtureError):
                fixture.relabel_dockerfile(bad, source)

    def test_migration_lineage_is_the_sql_digest_grammar(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory)
            for version in (1, 2, 3):
                (path / ("%04d_m.up.sql" % version)).write_bytes(b"select %d;\n" % version)
                (path / ("%04d_m.down.sql" % version)).write_bytes(b"down\n")
            text = ",".join("%d:%s" % (v, fixture.hashlib.sha384(b"select %d;\n" % v).hexdigest())
                            for v in (1, 2))
            self.assertEqual(fixture.migration_lineage(path, 2),
                             fixture.hashlib.sha256(text.encode()).hexdigest())
            (path / "0002_m.up.sql").unlink()
            with self.assertRaises(fixture.FixtureError):
                fixture.migration_lineage(path, 3)

    def receipt_expected(self):
        return {
            "schema": "owner-beta-paper-history-inventory-receipt-v1", "outcome": "LEGACY_OFF",
            "inventory": "ABSENT", "state": "PRE_PAPER", "install_root": "/var/lib/root",
            "install_root_identity": [1, 2], "release_lock_identity": [1, 3],
            "source_commit": "d" * 40, "target_commit": self.COMMIT,
            "source_manifest_sha256": "sha256:" + "1" * 64, "target_manifest_sha256": "sha256:" + "2" * 64,
            "inventory_sql_sha256": "sha256:" + "3" * 64, "migration_max": 65,
            "migration_lineage_sha256": "4" * 64,
            "database": {"container_id": "5" * 64, "created": "2026-11-17T00:00:00.1Z",
                         "started_at": "2026-11-17T00:00:01.2Z", "restart_count": 0,
                         "image_id": "sha256:" + "6" * 64, "network_id": "7" * 64, "database": "lagrange"},
            "p4_index_sha256": None,
            "local": {"paper_dir": False, "reader_floor": False, "lifecycle": "EMPTY_SKELETON",
                      "source_binding": False, "target_binding": False, "evidence_root": "ABSENT",
                      "source_paper_mode": "disabled", "target_paper_mode": "disabled"},
            "boot_id": "8" * 8 + "-0000-4000-8000-" + "9" * 12}

    @staticmethod
    def encoded(value):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode() + b"\n"

    def test_receipt_must_be_the_exact_canonical_section_five_record(self):
        expected = self.receipt_expected()
        value = {**expected, "observed_at": "2026-11-17T01:02:03.123456Z"}
        self.assertEqual(fixture.history_receipt_value(self.encoded(value), expected), value)

        def mutated(change):
            copy = json.loads(json.dumps(value))
            change(copy)
            return self.encoded(copy)
        bad = {
            "extra_key": mutated(lambda v: v.update(extra=1)),
            "missing_key": mutated(lambda v: v.pop("p4_index_sha256")),
            "state": mutated(lambda v: v.update(state="PAPER_SCHEMA")),
            "outcome": mutated(lambda v: v.update(outcome="PAPER_READER_REQUIRED")),
            "bool_for_zero": mutated(lambda v: v["database"].update(restart_count=False)),
            "local": mutated(lambda v: v["local"].update(lifecycle="ABSENT")),
            "local_extra": mutated(lambda v: v["local"].update(other=False)),
            "observed_at": mutated(lambda v: v.update(observed_at="2026-11-17T01:02:03Z")),
            "identity_tuple": mutated(lambda v: v.update(install_root_identity=[1, 2, 3])),
            "no_newline": self.encoded(value)[:-1],
            "two_newlines": self.encoded(value) + b"\n",
            "not_canonical": json.dumps(value, sort_keys=True).encode() + b"\n",
            "oversize": mutated(lambda v: v.update(install_root="/" + "x" * 4096)),
        }
        for name, data in bad.items():
            with self.subTest(name=name), self.assertRaises(fixture.FixtureError) as caught:
                fixture.history_receipt_value(data, expected)
            self.assertEqual(caught.exception.args, ("FIXTURE_PRE_PAPER_RECEIPT",))
        incomplete = dict(expected)
        incomplete.pop("boot_id")
        with self.assertRaises(fixture.FixtureError):
            fixture.history_receipt_value(self.encoded(value), incomplete)

    def test_receipt_name_is_microsecond_commit_and_random_suffix(self):
        good = "20261117T010203.456789Z-" + self.COMMIT + "-a1b2c3d4.json"
        self.assertTrue(fixture.history_receipt_name_valid(good, self.COMMIT))
        for bad in ("20261117T010203Z-" + self.COMMIT + ".json",
                    "20261117T010203.456789Z-" + self.COMMIT + ".json",
                    "20261117T010203.456789Z-" + self.COMMIT + "-A1B2C3D4.json",
                    "20261117T010203.456789Z-" + self.COMMIT + "-a1b2c3d.json",
                    "20261117T010203.456789Z-" + self.COMMIT + "-a1b2c3d45.json",
                    "20261117T010203.45678Z-" + self.COMMIT + "-a1b2c3d4.json",
                    "20261117T010203.456789Z-" + "0" * 40 + "-a1b2c3d4.json",
                    good + ".tmp", "x" + good):
            with self.subTest(name=bad):
                self.assertFalse(fixture.history_receipt_name_valid(bad, self.COMMIT))

    def test_receipt_directory_absent_is_empty_and_non_root_is_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(fixture.history_receipts(directory, self.COMMIT), {})
            receipts = pathlib.Path(directory) / ".lagrange-paper-history-receipts"
            receipts.mkdir(mode=0o700)
            if os.geteuid() != 0:
                with self.assertRaises(fixture.FixtureError):
                    fixture.history_receipts(directory, self.COMMIT)
            receipts.chmod(0o755)
            with self.assertRaises(fixture.FixtureError):
                fixture.history_receipts(directory, self.COMMIT)

    def test_pre_paper_root_admits_only_the_empty_lifecycle_skeleton(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            with self.assertRaises(fixture.FixtureError):
                fixture.require_pre_paper_root(root)
            store = root / ".owner-beta-paper-lifecycle"
            for name in ("anchors", "queries", "selections", "staging"):
                (store / name).mkdir(parents=True)
            (root / ".owner-beta-daily-reader-floor").write_bytes(b"{}")
            (root / ".lagrange-paper-history-receipts").mkdir()
            fixture.require_pre_paper_root(root)
            for marker in (".owner-beta-paper", ".owner-beta-paper-reader-floor", ".owner-beta-paper-x"):
                (root / marker).write_bytes(b"")
                with self.subTest(marker=marker), self.assertRaises(fixture.FixtureError):
                    fixture.require_pre_paper_root(root)
                (root / marker).unlink()
            (store / "staging" / "member").write_bytes(b"")
            with self.assertRaises(fixture.FixtureError):
                fixture.require_pre_paper_root(root)
            (store / "staging" / "member").unlink()
            (store / "extra").mkdir()
            with self.assertRaises(fixture.FixtureError):
                fixture.require_pre_paper_root(root)

    def test_owned_command_kills_its_whole_session_on_timeout(self):
        with tempfile.TemporaryDirectory() as directory:
            pid_file = pathlib.Path(directory) / "pid"
            with self.assertRaises(fixture.FixtureError) as caught:
                fixture.run_owned(["/bin/sh", "-c", 'sleep 30 & echo $! > "$0"; wait', str(pid_file)],
                                  env={"PATH": "/usr/bin:/bin"}, timeout=1)
            self.assertEqual(caught.exception.args, ("FIXTURE_PRE_PAPER_COMMAND_TIMEOUT",))
            grandchild = int(pid_file.read_text())
            until = time.monotonic() + 5
            while time.monotonic() < until:
                try:
                    state = pathlib.Path("/proc/%d/stat" % grandchild).read_text().rsplit(")", 1)[1].split()[0]
                except FileNotFoundError:
                    break
                if state in ("Z", "X"):
                    break
                time.sleep(0.05)
            else:
                self.fail("grandchild survived the session kill")
            read, write = os.pipe()
            # A hosted runner hands the child a descriptor above 9, which dash cannot name in
            # `>&N`; keep that shape here so /bin/sh semantics are always covered.
            high = fcntl.fcntl(write, fcntl.F_DUPFD_CLOEXEC, 20)
            os.close(write)
            write = high
            try:
                result = fixture.run_owned(["/bin/sh", "-c", 'printf ok >"/dev/fd/$0"; echo out; echo err >&2; exit 3',
                                            str(write)], env={"PATH": "/usr/bin:/bin"}, timeout=10,
                                           pass_fds=(write,))
                os.close(write)
                write = None
                self.assertEqual((result.returncode, result.stdout, result.stderr), (3, b"out\n", b"err\n"))
                self.assertEqual(os.read(read, 16), b"ok")
            finally:
                os.close(read)
                if write is not None:
                    os.close(write)

    def test_released_lock_is_retaken_on_the_same_open_description(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            lock = root / fixture.ops.LOCK_NAME
            fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_CLOEXEC, 0o600)
            other = os.open(lock, os.O_RDWR | os.O_CLOEXEC)
            try:
                fixture.fcntl.flock(fd, fixture.fcntl.LOCK_EX | fixture.fcntl.LOCK_NB)
                owner = types.SimpleNamespace(lock_fd=fd, root=root)
                with fixture.released_release_lock(owner):
                    fixture.fcntl.flock(other, fixture.fcntl.LOCK_EX | fixture.fcntl.LOCK_NB)
                    fixture.fcntl.flock(other, fixture.fcntl.LOCK_UN)
                with self.assertRaises(BlockingIOError):
                    fixture.fcntl.flock(other, fixture.fcntl.LOCK_EX | fixture.fcntl.LOCK_NB)
                with self.assertRaises(fixture.FixtureError) as caught:
                    with fixture.released_release_lock(owner):
                        fixture.fcntl.flock(other, fixture.fcntl.LOCK_EX | fixture.fcntl.LOCK_NB)
                self.assertEqual(caught.exception.args, ("FIXTURE_PRE_PAPER_LOCK",))
            finally:
                os.close(other)
                os.close(fd)

    def test_setup_database_applies_only_the_selected_range(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "migrations").mkdir()
            for version in range(1, 77):
                (root / "migrations" / ("%04d_m.up.sql" % version)).write_bytes(b"select %d;\n" % version)

            def owner():
                value = object.__new__(fixture.FixtureOwner)
                value.root, value.project = root / "owner", "paper-operations-fixture-unit"
                value.root.mkdir(exist_ok=True)
                if (value.root / "pgdata").exists():
                    (value.root / "pgdata").rmdir()
                value.network = value.pg = value.observer = None
                value.network_sent = value.pg_sent = False
                value.deadline = mock.Mock()
                value.deadline.seconds.return_value = 90
                value.output = mock.Mock(side_effect=["a" * 64, "b" * 64])
                return value

            class Database:
                def __init__(self, _owner):
                    self.inserted, self.extensions = [], 0

                def sql(self, text, role="lagrange", cap=30, cleanup=False):
                    if text == "CREATE EXTENSION pg_stat_statements;":
                        self.extensions += 1
                        self.assertion = list(self.inserted)
                    if text == "SELECT current_user||':'||session_user;":
                        return (role + ":" + role).encode()
                    if text == "SHOW listen_addresses;":
                        return b"*"
                    found = fixture.re.search(r"VALUES\((\d+),'fixture'", text)
                    if found:
                        self.inserted.append(int(found[1]))
                    return b""
            for stop, versions in ((66, list(range(1, 66))), (77, list(range(1, 77)))):
                value = owner()
                with self.subTest(stop=stop), mock.patch.object(fixture.os, "chown"), \
                        mock.patch.object(fixture, "PgObserver", Database):
                    value._setup_database(root, "unlogged-fixture-password", migration_stop=stop)
                    self.assertEqual(value.observer.inserted, versions)
                    # Statistics only after the full schema; the pre-Paper case never creates them.
                    self.assertEqual(value.observer.extensions, int(stop == 77))
                    if stop == 77:
                        self.assertEqual(value.observer.assertion, versions)
                    if stop == 66:
                        start = 66
                        for tip in (69, 70, 71, 72, 73, 74, 75, 76):
                            value._apply_migrations(root, range(start, tip + 1))
                            self.assertEqual(value.observer.inserted, list(range(1, tip + 1)))
                            start = tip + 1
                        self.assertEqual(value.observer.extensions, 0)
            for stop in (65, 67, 69, 73, 74, 75, 76):
                value = owner()
                with self.subTest(stop=stop), self.assertRaises(fixture.FixtureError):
                    value._setup_database(root, "unlogged-fixture-password", migration_stop=stop)
                value.output.assert_not_called()

    def test_setup_signature_keeps_callback_first_and_rejects_mixed_modes(self):
        parameters = inspect.signature(fixture.FixtureOwner.setup).parameters
        self.assertEqual([name for name, item in parameters.items() if item.kind is item.KEYWORD_ONLY],
                         ["_prepare_release", "migration_stop"])
        self.assertEqual(parameters["migration_stop"].default, 77)
        owner = object.__new__(fixture.FixtureOwner)
        for kwargs in ({"migration_stop": 67}, {"migration_stop": 66, "_prepare_release": lambda *_: None}):
            with self.subTest(kwargs=kwargs), self.assertRaises(fixture.FixtureError):
                owner.setup(pathlib.Path("/nonexistent"), **kwargs)

    def test_cleanup_removes_only_owned_one_shots_and_derived_images(self):
        owner = types.SimpleNamespace(project="paper-operations-fixture-unit", docker=mock.Mock(),
                                      command=mock.Mock(), output=mock.Mock())
        cid = "f" * 64
        record = {"Id": cid, "Image": "sha256:" + "1" * 64, "State": {"Running": True},
                  "Config": {"Labels": {"io.lagrange.daily-control-project": owner.project,
                                        "io.lagrange.daily-control": "e" * 32}}}
        owner.docker.object.return_value = record
        owner.output.side_effect = [cid, ""]
        fixture.dispose_daily_control_oneshots(owner, {"sha256:" + "1" * 64})
        self.assertEqual([c.args[0][:2] for c in owner.command.call_args_list],
                         [["kill", "--signal=TERM"], ["wait", cid], ["rm", cid]])
        owner.command.reset_mock()
        owner.output.side_effect = [cid]
        with self.assertRaises(fixture.FixtureError) as caught:
            fixture.dispose_daily_control_oneshots(owner, {"sha256:" + "2" * 64})
        self.assertEqual(caught.exception.args, ("FIXTURE_FOREIGN_CLEANUP",))
        owner.command.assert_not_called()
        derived = {"sha256:" + "3" * 64: "sha256:" + "4" * 64}
        owner.output.side_effect = ["sha256:" + "4" * 64 + "\nsha256:" + "3" * 64, "sha256:" + "3" * 64]
        fixture.remove_relabelled_images(owner, derived)
        owner.command.assert_called_once_with(["image", "rm", "sha256:" + "4" * 64], cleanup=True)
        owner.output.side_effect = ["sha256:" + "4" * 64, "sha256:" + "4" * 64]
        with self.assertRaises(fixture.FixtureError) as caught:
            fixture.remove_relabelled_images(owner, derived)
        self.assertEqual(caught.exception.args, ("FIXTURE_PRE_PAPER_IMAGE_CLEANUP",))

    def test_failure_keeps_primary_and_still_disposes_every_resource(self):
        events = []

        class Owner:
            def __init__(self, *_args):
                self.cleanup = {"containers": "REMOVED", "source_api": "REMOVED"}
                self.extractions = contextlib.nullcontext()

            def dispose_source_api(self):
                events.append("source-api")

            def dispose(self, close_custody):
                events.append("dispose")
                close_custody()
        runner = object.__new__(fixture.FixtureRunner)
        runner.source, runner.commit = pathlib.Path("/source"), self.COMMIT
        runner.manifest, runner.results, runner.cleanups = self.manifest(self.real_images()), [], []
        runner.deadline = mock.Mock()
        primary = fixture.FixtureError("FIXTURE_PRE_PAPER_GUARD")

        def steps(_owner, derived):
            derived["sha256:" + "1" * 64] = "sha256:" + "9" * 64
            raise primary
        with mock.patch.object(fixture, "FixtureOwner", Owner), \
                mock.patch.object(runner, "_pre_paper_steps", side_effect=steps), \
                mock.patch.object(fixture, "dispose_daily_control_oneshots",
                                  side_effect=lambda _o, allowed: events.append(("oneshots", sorted(allowed)))), \
                mock.patch.object(fixture, "remove_relabelled_images",
                                  side_effect=lambda _o, derived: events.append(("images", dict(derived)))):
            with self.assertRaises(fixture.FixtureError) as caught:
                runner.pre_paper_install()
        self.assertIs(caught.exception, primary)
        self.assertEqual(events, [("oneshots", sorted({"sha256:" + "9" * 64, "sha256:" + "%064x" % 2})),
                                  "source-api",
                                  ("images", {"sha256:" + "1" * 64: "sha256:" + "9" * 64}), "dispose"])
        self.assertEqual(runner.results, [])
        self.assertEqual(runner.cleanups, [{"case": "PRE_PAPER_INSTALL", "containers": "REMOVED",
                                            "source_api": "REMOVED",
                                            "relabelled_images": "REMOVED"}])
        events.clear()
        with mock.patch.object(fixture, "FixtureOwner", Owner), \
                mock.patch.object(runner, "_pre_paper_steps", side_effect=steps), \
                mock.patch.object(fixture, "dispose_daily_control_oneshots",
                                  side_effect=fixture.FixtureError("FIXTURE_FOREIGN_CLEANUP")), \
                mock.patch.object(fixture, "remove_relabelled_images") as images:
            with self.assertRaises(fixture.FixtureError) as caught:
                runner.pre_paper_install()
        self.assertIs(caught.exception, primary)
        self.assertEqual(caught.exception.__cause__.args, ("FIXTURE_FOREIGN_CLEANUP",))
        images.assert_not_called()
        self.assertEqual(events, ["dispose"])

    def test_failure_diagnostic_names_the_pre_paper_case(self):
        args = ["--source-root", "/fixture/source", "--commit", self.COMMIT,
                "--manifest-file", "/fixture/manifest", "--deadline-monotonic-ns", "1"]

        def diagnostic(run):
            output = io.StringIO()
            with (mock.patch.object(fixture.os, "geteuid", return_value=0),
                  mock.patch.object(fixture, "run", side_effect=lambda *_args: run()),
                  contextlib.redirect_stdout(output)):
                self.assertEqual(fixture.main(args), 1)
            record = [line for line in output.getvalue().splitlines()
                      if line.startswith("PAPER_GENUINE_FIXTURE_DIAGNOSTIC=")]
            return json.loads(record[0].split("=", 1)[1])
        runner = object.__new__(fixture.FixtureRunner)
        runner.manifest = self.manifest(self.real_images())
        with mock.patch.object(fixture, "lifecycle_subset_manifest",
                               side_effect=fixture.FixtureError("FIXTURE_DEADLINE")):
            value = diagnostic(runner.pre_paper_install)
        self.assertEqual((value["code"], value["case"]), ("FIXTURE_DEADLINE", "PRE_PAPER_INSTALL"))
        runner.commit, runner.policy_root = self.COMMIT, pathlib.Path("/policy")
        owner = mock.Mock()
        owner.root = pathlib.Path("/var/lib/lagrange-paper-operations-fixture-unit")
        owner.setup.side_effect = fixture.FixtureError("FIXTURE_PRE_PAPER_DATABASE")
        value = diagnostic(lambda: runner._pre_paper_steps(owner, {}))
        self.assertEqual((value["code"], value["case"]), ("FIXTURE_PRE_PAPER_DATABASE", "PRE_PAPER_INSTALL"))


class DevCodeOverlayTests(unittest.TestCase):
    """Decision tests only: the overlay relaxes one input check and never reads as a pass."""
    COMMIT = "c" * 40
    MANIFEST = "/fixture/outside-the-build-namespace/release-manifest"
    ARGS = ["--source-root", "/fixture/source", "--commit", "c" * 40,
            "--manifest-file", "/fixture/manifest", "--deadline-monotonic-ns", "1"]

    def validate(self, source, *, flag=None, head=None, status=b"", commit=None, git_status=0):
        calls = []
        def git(argv, **_kwargs):
            calls.append(argv)
            if argv[-2:] == ["rev-parse", "HEAD"]:
                output = ((head or self.COMMIT) + "\n").encode()
            else:
                self.assertEqual(argv[-3:], ["status", "--porcelain", "--untracked-files=normal"])
                output = status
            return subprocess.CompletedProcess(argv, git_status, output, b"")
        kwargs = {} if flag is None else {"dev_code_overlay": flag}
        with mock.patch.object(fixture.subprocess, "run", side_effect=git), \
                self.assertRaises(fixture.FixtureError) as caught:
            fixture.validated_inputs(str(source), commit or self.COMMIT, self.MANIFEST,
                                     time.monotonic_ns() + 300_000_000_000, **kwargs)
        return caught.exception.args[0], calls

    def test_flag_accepts_a_foreign_source_root_that_is_refused_without_it(self):
        with tempfile.TemporaryDirectory(prefix="dev-overlay-source-") as directory:
            foreign = pathlib.Path(directory).resolve()
            self.assertNotEqual(foreign, fixture.ROOT)
            for flag in (None, False, 1, "true"):
                with self.subTest(flag=flag):
                    self.assertEqual(self.validate(foreign, flag=flag), ("FIXTURE_SOURCE", []))
            # The next check after the source is the manifest namespace, so reaching it shows
            # that only the code-root equality was relaxed and git ran in the foreign root.
            code, calls = self.validate(foreign, flag=True)
            self.assertEqual(code, "FIXTURE_MANIFEST_NAMESPACE")
            self.assertEqual(len(calls), 2)
            for argv in calls:
                self.assertEqual(argv[argv.index("-C") + 1], str(foreign))
                self.assertIn("safe.directory=" + str(foreign), argv)
        for flag in (None, True):
            with self.subTest(code_root=True, flag=flag):
                self.assertEqual(self.validate(fixture.ROOT, flag=flag)[0],
                                 "FIXTURE_MANIFEST_NAMESPACE")

    def test_flag_keeps_commit_head_clean_tree_and_git_checks(self):
        with tempfile.TemporaryDirectory(prefix="dev-overlay-source-") as directory:
            foreign = pathlib.Path(directory)
            cases = {
                "dirty tracked file": ({"status": b" M scripts/ops/x.py\n"}, "FIXTURE_CANDIDATE_NOT_CLEAN"),
                "untracked file": ({"status": b"?? new.py\n"}, "FIXTURE_CANDIDATE_NOT_CLEAN"),
                "other HEAD": ({"head": "d" * 40}, "FIXTURE_CANDIDATE_NOT_CLEAN"),
                "git failure": ({"git_status": 128}, "FIXTURE_GIT"),
                "short commit": ({"commit": "c" * 39}, "FIXTURE_SOURCE"),
                "uppercase commit": ({"commit": "C" * 40}, "FIXTURE_SOURCE"),
                "zero commit": ({"commit": "0" * 40}, "FIXTURE_SOURCE"),
            }
            for name, (changes, expected) in cases.items():
                with self.subTest(case=name):
                    self.assertEqual(self.validate(foreign, flag=True, **changes)[0], expected)
            missing = pathlib.Path(directory) / "absent"
            with self.assertRaises(FileNotFoundError):
                fixture.validated_inputs(str(missing), self.COMMIT, self.MANIFEST,
                                         time.monotonic_ns() + 300_000_000_000,
                                         dev_code_overlay=True)

    def test_run_passes_the_flag_only_to_input_validation(self):
        for kwargs, expected in (({}, False), ({"dev_code_overlay": True}, True)):
            with self.subTest(kwargs=kwargs), \
                    mock.patch.object(fixture.os, "geteuid", return_value=0), \
                    mock.patch.object(fixture.os, "getegid", return_value=0), \
                    mock.patch.object(fixture.pathlib.Path, "is_file", return_value=True), \
                    mock.patch.object(fixture.pathlib.Path, "exists", return_value=True), \
                    mock.patch.object(fixture, "validated_inputs",
                                      side_effect=fixture.FixtureError("STOP")) as validated, \
                    self.assertRaises(fixture.FixtureError):
                fixture.run("/fixture/source", self.COMMIT, "/fixture/manifest", 1, **kwargs)
            validated.assert_called_once_with("/fixture/source", self.COMMIT, "/fixture/manifest", 1,
                                              dev_code_overlay=expected)

    def test_success_result_is_never_genuine_with_the_flag(self):
        runner = types.SimpleNamespace(results=[{"case": "STOP", "status": "PASS"}],
                                       cleanups=[{"containers": "REMOVED"}])
        genuine = fixture.success_result(self.COMMIT, b"manifest\n", runner)
        self.assertEqual(genuine, {"status": "PASS", "commit": self.COMMIT,
                                   "manifest_sha256": fixture.ops._digest(b"manifest\n"),
                                   "cases": runner.results, "cleanup": runner.cleanups,
                                   "runtime": "GENUINE_SELECTED_IMAGE", "production": "CLOSED",
                                   "enable": False})
        dev = fixture.success_result(self.COMMIT, b"manifest\n", runner, dev_code_overlay=True)
        self.assertEqual(dev, {**genuine, "status": "DEV_PASS", "runtime": "DEV_CODE_OVERLAY"})
        self.assertEqual(fixture.success_result(self.COMMIT, b"manifest\n", runner,
                                                dev_code_overlay=1), genuine)

    def test_main_prints_the_mode_line_first_and_forwards_the_flag(self):
        mode = "PAPER_GENUINE_FIXTURE_MODE=DEV_CODE_OVERLAY"
        result = {"status": "DEV_PASS", "runtime": "DEV_CODE_OVERLAY"}
        with contextlib.redirect_stdout(output := io.StringIO()), \
                mock.patch.object(fixture.os, "geteuid", return_value=0), \
                mock.patch.object(fixture, "run", return_value=result) as run_mock:
            self.assertEqual(fixture.main([*self.ARGS, "--dev-code-overlay"]), 0)
        self.assertEqual(output.getvalue().splitlines(), [mode, fixture.canonical(result).decode()])
        run_mock.assert_called_once_with("/fixture/source", self.COMMIT, "/fixture/manifest", 1,
                                         dev_code_overlay=True)

        with contextlib.redirect_stdout(output := io.StringIO()), \
                mock.patch.object(fixture.os, "geteuid", return_value=1000), \
                mock.patch.object(fixture, "run") as run_mock:
            self.assertEqual(fixture.main([*self.ARGS, "--dev-code-overlay"]), 77)
        run_mock.assert_not_called()
        self.assertEqual(output.getvalue().splitlines(),
                         [mode, "PAPER_GENUINE_FIXTURE_NOT_RUN:HOSTED_ROOT_PG_FIXTURE_REQUIRED"])

        with contextlib.redirect_stdout(output := io.StringIO()), \
                mock.patch.object(fixture.os, "geteuid", return_value=0), \
                mock.patch.object(fixture, "run", side_effect=fixture.FixtureError("FIXTURE_SOURCE")):
            self.assertEqual(fixture.main(["--dev-code-overlay", *self.ARGS]), 1)
        lines = output.getvalue().splitlines()
        self.assertEqual(lines[:2], [mode, "PAPER_GENUINE_FIXTURE_FAILED:OWNED_CASE_UNPROVEN"])
        self.assertEqual(len(lines), 4)

        # Without the flag no mode line appears and run keeps its four positional inputs.
        with contextlib.redirect_stdout(output := io.StringIO()), \
                mock.patch.object(fixture.os, "geteuid", return_value=0), \
                mock.patch.object(fixture, "run", return_value={"status": "PASS"}) as run_mock:
            self.assertEqual(fixture.main(self.ARGS), 0)
        self.assertEqual(output.getvalue(), fixture.canonical({"status": "PASS"}).decode() + "\n")
        run_mock.assert_called_once_with("/fixture/source", self.COMMIT, "/fixture/manifest", 1)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()), \
                mock.patch.object(fixture.os, "geteuid", return_value=0), \
                self.assertRaises(SystemExit):
            fixture.main([*self.ARGS, "--dev-code-overlay=yes"])


class IntakeDecisionTests(unittest.TestCase):
    @staticmethod
    def packet(kind=20, *, seq=7, port=81, flags=2, inode=101, peer=202, attrs=None):
        if kind == 3:
            body = struct.pack('=i', 0)
        else:
            body = struct.pack('=BBBBIII', 1, 1, 1, 0, inode, 99, 10)
            body += struct.pack('=HHI', 8, 2, peer) if attrs is None else attrs
        return struct.pack('=IHHII', len(body)+16, kind, flags, seq, port) + body

    def new_intake(self):
        package = mock.Mock()
        acceptance = types.SimpleNamespace(faults=faults, paper=fixture.driver._paper_backup(),
            owner=mock.Mock(), fired=True, records={package: {'calls': {'begin': 1}, 'zero_dispatch': True}})
        intake = fixture.driver.IntakeCancellation(acceptance, package)
        intake.call = types.SimpleNamespace(_imported=False, _closed=False, _preserve=True,
            _context=mock.Mock(docker=mock.Mock()), _cid='a'*64)
        intake.helper = ({'Id': 'a'*64}, {'pid': 10, 'start_ticks': 30}, (), (), {101})
        intake.backend = (42, 700, {'pid': 20, 'start_ticks': 40})
        intake.correlated = intake.disposed = intake.clients_absent = True
        package.completed_destination, package.owner._poisoned = None, True
        package.ops._proc_cgroups.return_value = {}
        intake.bound = mock.Mock(return_value=1)
        return intake

    def test_linux_diag_request_matches_local_uapi(self):
        data = faults.unix_diag_request(7)
        self.assertEqual(struct.unpack_from('=IHHII', data), (40, 20, 0x301, 7, 0))
        self.assertEqual(struct.unpack_from('=BBHIIIII', data, 16),
                         (1, 0, 0, 0xffffffff, 0, 4, 0xffffffff, 0xffffffff))

    def test_linux_diag_stream_peer_and_done(self):
        rows, done = faults.unix_diag_packet(self.packet() + self.packet(3), 7, 81)
        self.assertEqual(rows, {101: 202})
        self.assertTrue(done)
        rows, done = faults.unix_diag_packet(self.packet(), 7, 81)
        self.assertFalse(done)

    def test_linux_diag_rejects_header_errors_and_incomplete_lengths(self):
        packets = [b'', self.packet(seq=8), self.packet(port=82), self.packet(flags=0x12),
            self.packet(kind=2), self.packet()[:-1], self.packet(3)+self.packet(),
            self.packet()+self.packet(), self.packet()+b'x', self.packet(inode=0)]
        for packet in packets:
            with self.subTest(packet=packet[:16]), self.assertRaises(faults.FaultError):
                faults.unix_diag_packet(packet, 7, 81)

    def test_linux_diag_rejects_duplicate_unknown_truncated_peer_attributes(self):
        for attrs in (struct.pack('=HH', 3, 2), struct.pack('=HH', 8, 2),
                struct.pack('=HHI', 8, 2, 4)*2, struct.pack('=HHI', 8, 8, 4),
                struct.pack('=HH', 4, 0x8002), struct.pack('=HH', 4, 2)):
            with self.subTest(attrs=attrs), self.assertRaises(faults.FaultError):
                faults.unix_diag_packet(self.packet(attrs=attrs), 7, 81)

    def test_peer_join_rejects_zero_multiple_and_duplicate_ownership(self):
        row, process = {'pid': 5, 'start_us': 91}, {'pid': 200, 'start_ticks': 50}
        self.assertEqual(faults.unique_unix_backend({101: 202}, [(row, process, {202})]),
                         (101, 202, row, process))
        for peers, candidates in (({}, []), ({101: 202}, []),
                ({101: 202}, [(row, process, {203})]),
                ({101: 202}, [(row, process, {202})]*2),
                ({101: 202, 102: 202}, [(row, process, {202})]),
                ({101: 202, 102: 999}, [(row, process, {202})])):
            with self.subTest(peers=peers), self.assertRaises(faults.FaultError):
                faults.unique_unix_backend(peers, candidates)

    def test_expired_probe_never_opens_namespace_or_spawns(self):
        with mock.patch.object(faults.os, 'open') as opened:
            with self.assertRaises(faults.FaultError):
                faults.unix_peers(2, 5, 'a'*64, time.monotonic_ns()-1)
            opened.assert_not_called()

    def test_probe_child_uses_retained_fd_and_strict_kernel_dump(self):
        info = types.SimpleNamespace(st_dev=4, st_ino=5)
        channel = mock.MagicMock()
        channel.getsockname.return_value = (81, 0)
        library = mock.Mock()
        library.setns.return_value = 0
        for sender, flags, good in (((0, 0), 0, True), ((55, 0), 0, False), ((0, 0), 32, False)):
            channel.recvmsg.return_value = (self.packet(seq=1)+self.packet(3, seq=1), [], flags, sender)
            with mock.patch.object(faults.ctypes, 'CDLL', return_value=library), \
                    mock.patch.object(faults.os, 'fstat', return_value=info), \
                    mock.patch.object(faults.os, 'stat', return_value=info), \
                    mock.patch.object(faults.os, 'close') as close, \
                    mock.patch.object(faults.socket, 'socket') as create:
                create.return_value.__enter__.return_value = channel
                if good:
                    value = faults._unix_probe_child(90, (4, 5), [101], time.monotonic_ns()+1_000_000_000)
                    self.assertEqual(json.loads(value), {'101': 202})
                else:
                    with self.assertRaises(faults.FaultError):
                        faults._unix_probe_child(90, (4, 5), [101], time.monotonic_ns()+1_000_000_000)
                close.assert_called_once_with(90)
                create.assert_called_once_with(faults.socket.AF_NETLINK, faults.socket.SOCK_RAW, 4)

    def test_inherited_work_and_cleanup_deadlines_are_not_renewed(self):
        intake = self.new_intake()
        intake.deadline.end = 900
        intake.deadline.work_remaining.return_value = 0.5
        intake.deadline.remaining.return_value = 0.75
        intake.acceptance.owner.deadline.value = 1000
        intake.acceptance.owner.deadline.seconds.return_value = 1
        bound = fixture.driver.IntakeCancellation.bound
        self.assertEqual(bound(intake, 2), 0.5)
        self.assertEqual(bound(intake, 2, cleanup=True), 0.75)
        self.assertEqual((intake.deadline.end, intake.acceptance.owner.deadline.value), (900, 1000))
        intake.deadline.work_remaining.side_effect = fixture.ops.PaperOperationsError('PAPER_OPS_ARCHIVE_TIMEOUT')
        with self.assertRaises(fixture.ops.PaperOperationsError):
            bound(intake, 2)

    def test_backend_resolves_pid_namespace_generation_parent_and_cgroup(self):
        intake = self.new_intake()
        guest = intake.package.guest
        guest.process = {'pid': 100, 'cgroup': '/owned', 'executable': {'inode': 9}}
        intake.blocker = types.SimpleNamespace(backend={'pid': 10, 'start_us': 1})
        intake.probe = types.SimpleNamespace(backend={'pid': 11, 'start_us': 2})
        rows = [{'pid': 10, 'start_us': 1}, {'pid': 11, 'start_us': 2},
            {'pid': 42, 'start_us': 3, 'active': True, 'audit': True, 'locked': True, 'age_ms': 25}]
        process = {'pid': 200, 'parent': 100, 'start_ticks': 10, 'executable': {'inode': 9}}
        intake.package.ops._proc_cgroups.return_value = {200: '/owned'}
        intake.package.ops._process_record.return_value = process
        with mock.patch.object(pathlib.Path, 'read_text', return_value='NSpid:\t200 42\n'), \
                mock.patch.object(faults, 'namespace_identity', return_value=(4, 5)), \
                mock.patch.object(faults, 'unix_socket_inodes', return_value={202}):
            self.assertEqual(intake.backend_candidates(rows), [(rows[-1], process, {202})])
            for key, bad in (('audit', False), ('locked', False), ('active', False), ('age_ms', 5000)):
                changed = dict(rows[-1], **{key: bad})
                with self.subTest(key=key), self.assertRaises(fixture.ops.PaperOperationsError):
                    intake.backend_candidates(rows[:-1]+[changed])
            process['parent'] = 999
            with self.assertRaises(fixture.ops.PaperOperationsError):
                intake.backend_candidates(rows)
            process['parent'] = 100
            intake.package.ops._process_record.side_effect = [process, dict(process, start_ticks=11)]
            with self.assertRaises(fixture.ops.PaperOperationsError):
                intake.backend_candidates(rows)

    def test_backend_rejects_unowned_extra_client_even_with_same_role(self):
        intake = self.new_intake()
        intake.blocker = types.SimpleNamespace(backend={'pid': 10, 'start_us': 1})
        intake.probe = types.SimpleNamespace(backend={'pid': 11, 'start_us': 2})
        rows = [{'pid': 10, 'start_us': 1}, {'pid': 11, 'start_us': 2},
                {'pid': 42, 'start_us': 3}, {'pid': 43, 'start_us': 4}]
        with self.assertRaises(fixture.ops.PaperOperationsError):
            intake.backend_candidates(rows)
        # PID alone cannot waive a client with a different backend_start.
        with self.assertRaises(fixture.ops.PaperOperationsError):
            intake.backend_candidates([{'pid': 10, 'start_us': 90}, rows[1], rows[2]])

    def test_final_gate_requires_every_disposition_and_poisoned_custody(self):
        for field in ('correlated', 'disposed', 'clients_absent'):
            intake = self.new_intake()
            setattr(intake, field, False)
            self.assertFalse(intake.proven(), field)
        for field, value in (('_imported', True), ('_closed', True), ('_preserve', False)):
            intake = self.new_intake()
            setattr(intake.call, field, value)
            self.assertFalse(intake.proven(), field)
        intake = self.new_intake()
        intake.package.owner._poisoned = False
        self.assertFalse(intake.proven())
        intake.package.owner._poisoned = True
        intake.acceptance.records[intake.package]['calls']['begin'] = 2
        self.assertFalse(intake.proven())

    def test_final_gate_rechecks_retained_processes_and_terminal_container(self):
        intake = self.new_intake()
        with mock.patch.object(faults, 'start_ticks', side_effect=FileNotFoundError):
            self.assertTrue(intake.proven())
        with mock.patch.object(faults, 'start_ticks', return_value=30):
            self.assertFalse(intake.proven())
        with mock.patch.object(faults, 'start_ticks', side_effect=FileNotFoundError):
            intake.package.ops._proc_cgroups.return_value = {10: '/docker/' + 'a'*64}
            self.assertFalse(intake.proven())
            intake.package.ops._proc_cgroups.return_value = {}
            intake.package.ops._terminal_container.side_effect = RuntimeError('changed')
            self.assertFalse(intake.proven())

    def test_independent_disposition_rejects_live_generation_and_unowned_backend(self):
        intake = self.new_intake()
        intake.blocker = types.SimpleNamespace(backend={'pid': 10, 'start_us': 1})
        intake.probe = types.SimpleNamespace(backend={'pid': 11, 'start_us': 2})
        clients = [{'pid': 10, 'start_us': 1}, {'pid': 11, 'start_us': 2}]
        intake.activity = mock.Mock(return_value=clients)
        intake.query = mock.Mock(return_value=0)
        with mock.patch.object(faults, 'start_ticks', side_effect=FileNotFoundError):
            intake.prove_disposition()
            intake.activity.return_value = clients+[{'pid': 90, 'start_us': 91}]
            with self.assertRaises(fixture.ops.PaperOperationsError):
                intake.prove_disposition()
            intake.activity.return_value = clients
            intake.query.return_value = 1
            with self.assertRaises(fixture.ops.PaperOperationsError):
                intake.prove_disposition()
        # A retained live PID cannot pass on empty backend rows or terminal CID alone.
        intake.query.return_value = 0
        with mock.patch.object(faults, 'start_ticks', return_value=30), \
                mock.patch.object(fixture.driver.time, 'monotonic', side_effect=[0, 3]):
            with self.assertRaises(fixture.ops.PaperOperationsError):
                intake.prove_disposition()

    def test_client_disposition_does_not_skip_second_client_on_failure(self):
        intake = self.new_intake()
        intake.blocker, intake.probe = mock.Mock(absent=False), mock.Mock(absent=False)
        intake.blocker.close.side_effect = RuntimeError('unproven')
        with self.assertRaises(RuntimeError):
            intake.close_clients()
        intake.probe.close.assert_called_once()
        self.assertFalse(intake.clients_absent)

    def test_observer_kills_only_after_peer_join_and_checks_before_release(self):
        for scenario in ('owned', 'unknown-peer', 'generation-race'):
            intake = self.new_intake()
            sequence = []
            call = intake.call
            call._created, call._child = 'creation', mock.Mock()
            call._child.poll.return_value = None
            call._archive_observed_container = mock.Mock()
            intake.binding = binding = (object(), b'original')
            intake.inputs = mock.Mock(return_value=binding)
            helper = intake.helper
            intake.helper_identity = mock.Mock(return_value=helper)
            if scenario == 'generation-race':
                intake.helper_identity.side_effect = [helper, (helper[0], dict(helper[1], start_ticks=31), (), (), {101})]
            intake.blocker = types.SimpleNamespace(backend={'pid': 10, 'start_us': 1})
            intake.probe = types.SimpleNamespace(backend={'pid': 11, 'start_us': 2})
            row = dict(pid=42, start_us=70, locked=True, age_ms=1)
            intake.activity = mock.Mock(return_value=[row])
            intake.backend_candidates = mock.Mock(return_value=[(row, helper[1], {202})])
            live = {'Created': 'creation', 'State': {'Running': True, 'Pid': 10}}
            exited = {'State': {'Running': False}}
            call._context.docker.object.side_effect = [live, exited, exited]
            intake.no_dispatch = mock.Mock(side_effect=lambda: sequence.append('no-dispatch'))
            intake.prove_disposition = mock.Mock(side_effect=lambda: sequence.append('absent'))
            intake.close_clients = mock.Mock(side_effect=lambda: sequence.append('close-clients'))
            intake.package.owner._cleanup_docker.side_effect = lambda _: sequence.append('kill')
            # Reset gates: construction's values must never stand in for observation.
            intake.correlated = intake.disposed = False
            intake.acceptance.fired = False
            with mock.patch.object(faults, 'unix_peers', return_value={101: 999 if scenario == 'unknown-peer' else 202}):
                if scenario == 'owned':
                    intake.observe(call, types.SimpleNamespace(f_locals={'child': call._child}))
                    self.assertEqual(sequence, ['no-dispatch', 'kill', 'absent', 'no-dispatch', 'close-clients'])
                    self.assertTrue(intake.correlated and intake.disposed and intake.acceptance.fired)
                else:
                    with self.assertRaises((faults.FaultError, fixture.ops.PaperOperationsError)):
                        intake.observe(call, types.SimpleNamespace(f_locals={'child': call._child}))
                    self.assertFalse(intake.correlated or intake.disposed or intake.acceptance.fired)
                    self.assertEqual(sequence[-1], 'close-clients')

    def test_zero_dispatch_rejects_durable_or_in_memory_dispatch_and_sql_effect(self):
        intake = self.new_intake()
        intake.binding = ('original',)
        intake.inputs = mock.Mock(return_value=intake.binding)
        intake.query = mock.Mock(return_value=0)
        with tempfile.TemporaryDirectory() as root:
            descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                action = types.SimpleNamespace(_dispatch_bytes=None, _output_fd=descriptor)
                intake.package.destination.actions = [action]
                intake.package.destination.operation.generation = '00000000-0000-0000-0000-000000000001'
                intake.no_dispatch()
                pathlib.Path(root, 'dispatch.json').write_bytes(b'uncertain')
                with self.assertRaises(fixture.ops.PaperOperationsError):
                    intake.no_dispatch()
                pathlib.Path(root, 'dispatch.json').unlink()
                action._dispatch_bytes = b'uncertain'
                with self.assertRaises(fixture.ops.PaperOperationsError):
                    intake.no_dispatch()
                action._dispatch_bytes = None
                intake.query.return_value = 1
                with self.assertRaises(fixture.ops.PaperOperationsError):
                    intake.no_dispatch()
            finally:
                os.close(descriptor)

    def test_fixture_disposal_revokes_registries_without_certifying_production_close(self):
        intake = self.new_intake()
        package, call, owner = intake.package, intake.call, intake.package.owner
        owner._closed, package.guest.absent = False, True
        owner._cleanup_docker.return_value = ''
        package.destination.imports, package.destination.actions, package.destination.stages = [], [], []
        package.destination.lock_fd = None
        package.custody = package.snapshot = None
        package.originals, package.ciphertexts, package.directories = [], {}, []
        owner.audit, owner.secret_sources, owner.spools, owner.sources = None, None, {}, []
        run = mock.Mock(live=call._context)
        intake.p = types.SimpleNamespace(_PACKAGES={package}, _OWNERS={owner._custody: owner},
            _SPACES={call._context: owner.space}, _RUNS={run})
        with mock.patch.object(faults, 'start_ticks', side_effect=FileNotFoundError):
            intake.dispose_retained_fixture()
        self.assertFalse(call._imported or call._closed or owner._closed)
        self.assertTrue(owner._poisoned and call._preserve)
        self.assertTrue(intake.fixture_handles_closed)
        owner._custody.close.assert_not_called()
        self.assertFalse(intake.fixture_disposed)
        self.assertFalse(intake.p._PACKAGES or intake.p._SPACES or intake.p._OWNERS or intake.p._RUNS)
        owner.space.selection._remove_tree.assert_not_called()
        intake.remove_fixture_trees()
        owner.space.root_tree.revalidate.assert_called_once()
        owner.space.selection._remove_tree.assert_called_once()
        self.assertTrue(intake.fixture_disposed)

    def test_fixture_disposal_rejects_cid_uncertainty_before_closing_originals(self):
        intake = self.new_intake()
        intake.package.owner._closed = False
        intake.package.guest.absent = True
        intake.package.owner._cleanup_docker.return_value = 'still-present'
        with self.assertRaises(fixture.ops.PaperOperationsError):
            intake.dispose_retained_fixture()
        intake.package.destination.operation.close.assert_not_called()
        intake.package.tree.close.assert_not_called()
        self.assertFalse(intake.fixture_handles_closed)

    def test_consumer_reports_unknown_until_intake_and_disposition_proven(self):
        for proven in (False, True):
            runner = object.__new__(fixture.FixtureRunner)
            runner.results = []
            owner = mock.Mock()
            counts = dict(sql=0, function=0, events=0, receipts=0, oid=1, catalog=1, prepared=0)
            owner.observer.snapshot.return_value = counts
            owner.observer.settle.return_value = counts
            owner.observer.archive_source_witness.return_value = {'same': True}
            observed = mock.MagicMock(fired=True, publications=[], snapshots=[])
            observed.intake.proven.return_value = proven
            paper = mock.Mock()
            paper.run_locked.side_effect = KeyboardInterrupt()
            with mock.patch.object(fixture.driver, 'ArchiveAcceptance', return_value=observed), \
                    mock.patch.object(fixture.driver, '_paper_backup', return_value=paper), \
                    mock.patch.object(fixture, 'complete_sets_witness', return_value={'sets': {}, 'latest': None}):
                runner.archive_fault(owner, {'BACKUP_ROOT': 'private', 'MAX_TOTAL_BYTES': 10}, 'intake-cancel')
            self.assertEqual(runner.results[0]['status'], 'PASS' if proven else 'UNKNOWN')
            self.assertEqual(runner.results[0]['case'], 'ARCHIVE_INTAKE_CANCEL')
            self.assertEqual(paper.run_locked.call_count, 1)


class StatisticsQuerySourceTests(unittest.TestCase):
    def test_function_oid_is_cast_to_an_integer(self):
        # json_build_object renders a bare oid as a JSON string. counter_values accepts integers
        # only, so with the bare oid every statistics round ended in FIXTURE_COUNTER_UNKNOWN.
        source = pathlib.Path(PATH).read_text()
        self.assertNotIn("::regprocedure::oid,", source)
        self.assertIn("'oid','public.begin_owner_beta_paper_operation_v1(bigint,jsonb,text)'"
                      "::regprocedure::oid::bigint,", source)


class ReceiptQuerySourceTests(unittest.TestCase):
    def test_missing_receipt_is_json_null_not_an_empty_line(self):
        # A fault case refuses begin before any operation row exists. The receipt query then
        # selected SQL NULL, psql printed an empty line, and the fixture failed to parse it
        # (FIXTURE_SQL_SHAPE) instead of seeing "no receipt".
        observer = object.__new__(fixture.PgObserver)
        queries = []
        observer.sql = lambda text, **kwargs: queries.append(text) or b"null"
        self.assertIsNone(observer.receipt("11111111-1111-1111-1111-111111111111"))
        self.assertEqual(len(queries), 1)
        self.assertIn("SELECT COALESCE((SELECT json_build_object(", queries[0])
        self.assertTrue(queries[0].endswith("'::uuid),'null'::json);"))


class BackendCorrelationSourceTests(unittest.TestCase):
    def test_backend_address_is_compared_without_the_netmask(self):
        # pg_stat_activity.client_addr is inet. A text cast appends the netmask length ("/32"),
        # which never equals the bare address Docker reports for the helper container, so the
        # watcher could not recognise the native backend and never released its row lock.
        source = pathlib.Path(PATH).read_text()
        self.assertNotIn("client_addr::text", source)
        self.assertIn("'addr',host(client_addr),'port',client_port", source)


class StopWriterSourceTests(unittest.TestCase):
    def test_stop_writer_runs_under_the_docker_init_process(self):
        # The controller requests termination with one TERM to the container and never
        # escalates. psql as PID 1 of the container has no TERM handler, so the kernel drops
        # that signal and the writer outlives the 90 s stop attempt. Every installed writer
        # service runs with init: true; the fixture's writer must as well.
        source = pathlib.Path(PATH).read_text()
        self.assertIn('self.output(["create", "--init", "--interactive", "--name", '
                      'self.project + "-stop-writer",', source)


@unittest.skipUnless(os.geteuid() == 0 and sys.platform == "linux", "hosted Root startup check")
class RootFixtureStartupTests(unittest.TestCase):
    def _assert_real_native_create_policy(self, owner, source, commit):
        # Create-only transport proof; this base image has no candidate ELF.
        bases = fixture.re.findall(r"^FROM (alpine:[^\s]+@sha256:[0-9a-f]{64})$",
                                  (source / "crates/api-server/Dockerfile").read_text(), fixture.re.M)
        self.assertEqual(len(bases), 1)
        owner.command(["pull", bases[0]], cap=60)
        image = owner.docker.object("image", bases[0])
        self.assertIn("alpine@" + bases[0].split("@", 1)[1], image["RepoDigests"])
        image_env = fixture.ops._image_environment(image["Config"], commit)
        context = types.SimpleNamespace(revalidate=lambda: None, network_id=owner.network,
            image=image["Id"], commit=commit, image_environment=image_env, docker=owner.docker)
        call = fixture.ops._NativeInvocation(fixture.ops._INVOCATION_TOKEN, context, "inspect", None)
        args = call._create_args()
        args[-2:-2] = ["--label", "org.opencontainers.image.revision=" + commit]
        cid = owner.output(args)
        self.assertRegex(cid, r"^[0-9a-f]{64}$")
        original = owner.docker.object("container", cid)
        try:
            call._cid, call._created = cid, original["Created"]
            # No patches: real CLI env merging, image/host policy, network and
            # container identity guards all consume the original inspect record.
            call._inspect_and_validate(started=False)
        finally:
            current = owner.docker.object("container", cid)
            fixture.ops._validate_container_identity(current, cid, call._nonce,
                original["Created"], image["Id"], commit)
            self.assertFalse(current["State"]["Running"])
            self.assertEqual(current["State"]["Status"], "created")
            owner.command(["rm", cid])
            self.assertEqual(owner.output(["ps", "-aq", "--no-trunc", "--filter", "id=" + cid]), "")

    def _assert_real_native_process_environment(self, owner, source, commit):
        # Observe the real container process environment under the production create args.
        # The runtime adds HOME=/root for uid 0; the native allowlist (protected.rs
        # env_entries_are_clean) accepts exactly this set.
        bases = fixture.re.findall(r"^FROM (alpine:[^\s]+@sha256:[0-9a-f]{64})$",
                                  (source / "crates/api-server/Dockerfile").read_text(), fixture.re.M)
        self.assertEqual(len(bases), 1)
        owner.command(["pull", bases[0]], cap=60)
        image = owner.docker.object("image", bases[0])
        image_env = fixture.ops._image_environment(image["Config"], commit)
        context = types.SimpleNamespace(revalidate=lambda: None, network_id=owner.network,
            image=image["Id"], commit=commit, image_environment=image_env, docker=owner.docker)
        call = fixture.ops._NativeInvocation(fixture.ops._INVOCATION_TOKEN, context, "inspect", None)
        args = call._create_args()
        args[-2:-2] = ["--label", "org.opencontainers.image.revision=" + commit]
        args[args.index("--entrypoint") + 1] = "/usr/bin/env"
        del args[-1]
        cid = owner.output(args)
        self.assertRegex(cid, r"^[0-9a-f]{64}$")
        try:
            printed = owner.output(["start", "--attach", cid])
        finally:
            owner.command(["rm", cid])
            self.assertEqual(owner.output(["ps", "-aq", "--no-trunc", "--filter", "id=" + cid]), "")
        pairs = [line.split("=", 1) for line in printed.splitlines() if line]
        keys = sorted(pair[0] for pair in pairs)
        home = next((pair[1] for pair in pairs if pair[0] == "HOME" and len(pair) == 2), None)
        print("PAPER_FIXTURE_OBSERVED_NATIVE_ENV=" + json.dumps(
            {"home": home, "keys": keys}, sort_keys=True, separators=(",", ":")), flush=True)
        self.assertEqual(keys, sorted([*fixture.ops.NATIVE_ENV, "HOME"]),
                         "observed env keys: %r" % (keys,))
        self.assertEqual(home, "/root")

    def _observe_native_container_preconditions(self, owner, source, commit, password):
        # What the native guards read inside the real container, observed under the production
        # create args with the three inspect mounts. The assertions mirror check_dir and
        # check_file_mode in protected.rs and allowed_caps in archive_sandbox.rs. When one of
        # those rules changes, change its mirror here in the same commit.
        bases = fixture.re.findall(r"^FROM (alpine:[^\s]+@sha256:[0-9a-f]{64})$",
                                  (source / "crates/api-server/Dockerfile").read_text(), fixture.re.M)
        self.assertEqual(len(bases), 1)
        owner.command(["pull", bases[0]], cap=60)
        image = owner.docker.object("image", bases[0])
        image_env = fixture.ops._image_environment(image["Config"], commit)
        context = types.SimpleNamespace(revalidate=lambda: None, network_id=owner.network,
            image=image["Id"], commit=commit, image_environment=image_env, docker=owner.docker)
        private, output = fixture.ops.PRIVATE, fixture.ops.OUTPUT_ALIAS
        directories = ["/", "/run", private, output, "/run/secrets"]
        files = [private + "/request.json", private + "/database.json",
                 "/run/secrets/db_migration_owner_password"]
        extra = ["/usr", "/usr/local", "/usr/local/bin"]
        stage = pathlib.Path(tempfile.mkdtemp(prefix="owner-beta-paper-observe-", dir="/run"))
        secret = pathlib.Path(tempfile.mkdtemp(prefix="owner-beta-paper-observe-secret-", dir="/run"))
        pgpass = pathlib.Path(tempfile.mkdtemp(prefix="owner-beta-paper-observe-pgpass-", dir="/run"))
        try:
            # Same shape as _inspect_generation_null and _prepare_inspect: a 0700 stage with two
            # 0400 files and an output directory, and a 0700 secret stage with one 0400 file.
            stage.chmod(0o700)
            secret.chmod(0o700)
            fixture.write_new(stage / "request.json", b"{}", 0o400)
            fixture.write_new(stage / "database.json", b"{}", 0o400)
            (stage / "output").mkdir(mode=0o700)
            fixture.write_new(secret / "db_migration_owner_password", b"observation-only", 0o400)
            call = fixture.ops._NativeInvocation(fixture.ops._INVOCATION_TOKEN, context, "inspect", None)
            call._mounts = ((str(stage), private, True), (str(secret), "/run/secrets", True),
                            (str(stage / "output"), output, False))

            def run(entrypoint, *arguments):
                args = call._create_args()
                args[-2:-2] = ["--label", "org.opencontainers.image.revision=" + commit]
                args[args.index("--entrypoint") + 1] = entrypoint
                args[-1:] = list(arguments)
                cid = owner.output(args)
                self.assertRegex(cid, r"^[0-9a-f]{64}$")
                try:
                    result = owner.command(["start", "--attach", cid], allow_failure=True)
                    return result.returncode, result.stdout.decode("ascii", "replace")
                finally:
                    owner.command(["rm", cid])
                    self.assertEqual(
                        owner.output(["ps", "-aq", "--no-trunc", "--filter", "id=" + cid]), "")

            stat_exit, stat_text = run("/bin/stat", "-c", "%n|%h|%u|%g|%a|%F",
                                       *directories, *files, *extra)
            observed = {}
            for line in stat_text.splitlines():
                parts = line.split("|")
                if len(parts) == 6:
                    observed[parts[0]] = {"links": int(parts[1]), "uid": int(parts[2]),
                                          "gid": int(parts[3]), "mode": parts[4], "type": parts[5]}
            status_exit, status_text = run("/bin/cat", "/proc/self/status")
            wanted = ("Uid", "Gid", "Groups", "CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb",
                      "NoNewPrivs", "Seccomp", "Seccomp_filters")
            process = {}
            for line in status_text.splitlines():
                key, _, value = line.partition(":")
                if key in wanted:
                    process[key] = " ".join(value.split())
            driver = owner.output(["info", "--format", "{{.Driver}}"])
            security = json.loads(owner.output(["info", "--format", "{{json .SecurityOptions}}"]))

            # The native connects as migration_owner over TCP on the internal network. Every other
            # fixture SQL call uses the server's Unix socket, so this login is otherwise unproven.
            pgpass.chmod(0o700)
            os.chown(pgpass, 999, 999)
            fixture.write_new(pgpass / "pgpass",
                ("postgres:5432:lagrange:migration_owner:" + password + "\n").encode(),
                0o400, 999, 999)
            sql = ("BEGIN; SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY; "
                   "SELECT public.inspect_owner_beta_paper_operation_v1(NULL::uuid,NULL::uuid,1); "
                   "COMMIT;")
            login = owner.command(["run", "--rm", "--network", owner.network, "--user", "999:999",
                "--read-only", "--cap-drop", "ALL", "--env", "PGPASSFILE=/run/observe/pgpass",
                "--mount", "type=bind,source=" + str(pgpass) + ",target=/run/observe,readonly",
                "--entrypoint", "psql", fixture.ops.POSTGRES_IMAGE, "-X", "-q", "-A", "-t",
                "-v", "ON_ERROR_STOP=1", "-v", "VERBOSITY=sqlstate",
                "-d", "host=postgres port=5432 dbname=lagrange user=migration_owner sslmode=prefer",
                "-c", sql], cap=60, allow_failure=True)
            page_keys = data_keys = None
            pages = [line for line in login.stdout.decode("utf-8", "replace").splitlines()
                     if line.startswith("{")]
            if login.returncode == 0 and len(pages) == 1:
                page = json.loads(pages[0])
                page_keys = sorted(page)
                if isinstance(page.get("data"), dict):
                    data_keys = sorted(page["data"])
            # Five-character tokens only (SQLSTATE, ERROR, FATAL); never the message text.
            tokens = sorted(set(fixture.re.findall(
                r"\b[0-9A-Z]{5}\b", login.stderr.decode("ascii", "replace"))))
            # The fixture later proves native calls through function and statement statistics.
            # Observe that one call of a SECURITY DEFINER PL function by a backend that has
            # exited is visible to a new session at once.
            published = owner.observer.json(
                "SELECT pg_stat_clear_snapshot(); SELECT json_build_object("
                "'function',pg_stat_get_function_calls("
                "'public.inspect_owner_beta_paper_operation_v1(uuid,uuid,integer)'::regprocedure::oid),"
                "'sql',(SELECT COALESCE(sum(calls),0)::bigint FROM public.pg_stat_statements "
                "WHERE toplevel AND regexp_replace(lower(query),'[[:space:]]','','g') "
                "LIKE 'selectpublic.inspect_owner_beta_paper_operation_v1(%'));")
            print("PAPER_FIXTURE_OBSERVED_FUNCTION_STATS=" + json.dumps(
                {key: published.get(key) if type(published.get(key)) is int else None
                 for key in ("function", "sql")}, sort_keys=True, separators=(",", ":")),
                flush=True)

            # In the lifecycle run the same statistic stays absent after a successful call by
            # the native. Observe whether the way the native calls matters: a named prepared
            # statement inside a transaction with two SET LOCAL statements, and a client that
            # dies without sending Terminate. Observation only.
            def function_calls():
                return owner.observer.json(
                    "SELECT pg_stat_clear_snapshot(); SELECT COALESCE(pg_stat_get_function_calls("
                    "'public.inspect_owner_beta_paper_operation_v1(uuid,uuid,integer)'"
                    "::regprocedure::oid),-1);")

            def client(script):
                # psql runs under a shell so that it is not PID 1 and can be killed from inside.
                return owner.command(["run", "--rm", "--interactive", "--network", owner.network,
                    "--user", "999:999", "--read-only", "--cap-drop", "ALL",
                    "--env", "PGPASSFILE=/run/observe/pgpass",
                    "--mount", "type=bind,source=" + str(pgpass) + ",target=/run/observe,readonly",
                    "--entrypoint", "/bin/sh", fixture.ops.POSTGRES_IMAGE, "-c",
                    "psql -X -q -A -t -v ON_ERROR_STOP=1 -v VERBOSITY=sqlstate -d "
                    "'host=postgres port=5432 dbname=lagrange user=migration_owner sslmode=prefer'"],
                    script.encode(), cap=60, allow_failure=True).returncode

            call = "SELECT public.inspect_owner_beta_paper_operation_v1(NULL::uuid,NULL::uuid,"
            by_caller = {"before": function_calls()}
            # The function insists on a REPEATABLE READ READ ONLY transaction.
            opening = "BEGIN;\nSET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;\n"
            exits = [client(opening + "SET LOCAL lock_timeout = '5s';\n"
                            "SET LOCAL statement_timeout = '15s';\n"
                            + call + "$1::integer) \\parse observe_s1\n"
                            "\\bind_named observe_s1 1 \\g\nCOMMIT;\n")]
            by_caller["named_prepared"] = function_calls()
            exits.append(client(opening + call + "1);\nCOMMIT;\n\\! kill -9 $PPID\n"))
            by_caller["killed_client"] = function_calls()
            print("PAPER_FIXTURE_OBSERVED_FUNCTION_STATS_BY_CALLER=" + json.dumps(
                {"calls": by_caller, "exits": exits}, sort_keys=True, separators=(",", ":")),
                flush=True)

            print("PAPER_FIXTURE_OBSERVED_NATIVE_PATHS=" + json.dumps(
                {"driver": driver, "paths": observed, "security": security, "stat_exit": stat_exit},
                sort_keys=True, separators=(",", ":")), flush=True)
            print("PAPER_FIXTURE_OBSERVED_NATIVE_PROCESS=" + json.dumps(
                {"cat_exit": status_exit, "status": process},
                sort_keys=True, separators=(",", ":")), flush=True)
            print("PAPER_FIXTURE_OBSERVED_DB_TCP=" + json.dumps(
                {"data_keys": data_keys, "exit": login.returncode, "page_keys": page_keys,
                 "tokens": tokens}, sort_keys=True, separators=(",", ":")), flush=True)

            self.assertEqual(stat_exit, 0)
            self.assertEqual(sorted(observed), sorted([*directories, *files, *extra]))
            rejected = []
            for path in directories:
                entry = observed[path]
                mode = int(entry["mode"], 8)
                # check_dir: uid 0, gid 0, at least two links, no group or other write, and
                # exactly 0700 for the operation directory and its output directory.
                # check_image_dir: the image's own `/` and `/run` are overlay directories merged
                # from several layers and may report one link.
                minimum = 1 if path in ("/", "/run") else 2
                if (entry["type"] != "directory" or entry["uid"] != 0 or entry["gid"] != 0
                        or entry["links"] < minimum or mode & 0o022
                        or (path in (private, output) and mode != 0o700)):
                    rejected.append(path)
            for path in files:
                entry = observed[path]
                # check_file_mode: regular, uid 0, gid 0, exactly 0400, one link.
                if (not entry["type"].startswith("regular") or entry["uid"] != 0
                        or entry["gid"] != 0 or entry["links"] != 1
                        or int(entry["mode"], 8) != 0o400):
                    rejected.append(path)
            self.assertEqual(rejected, [],
                             "paths the native directory or file guard rejects: %r" % (rejected,))
            self.assertEqual(status_exit, 0)
            zero = "0" * 16
            # allowed_caps(None): inheritable and ambient empty, effective equal to permitted. The
            # inspect create args add no capability, so that set is empty here.
            self.assertEqual((process.get("CapInh"), process.get("CapAmb")), (zero, zero))
            self.assertEqual((process.get("CapPrm"), process.get("CapEff")), (zero, zero))
            self.assertEqual((process.get("Uid"), process.get("Gid")), ("0 0 0 0", "0 0 0 0"))
            self.assertEqual(process.get("NoNewPrivs"), "1")
            self.assertEqual(login.returncode, 0, "psql exit; tokens %r" % (tokens,))
            self.assertIsNotNone(page_keys)
        finally:
            for path in (stage, secret, pgpass):
                fixture.shutil.rmtree(path, ignore_errors=True)

    def _observe_statistics_round(self, owner):
        # One settle round is absent() plus the statistics query. Each SQL call is a docker exec
        # wrapped in four docker inspects, so the real duration on this runner calibrates the
        # 10 s settle cap and the stop-attempt timing windows. Observation only.
        rounds, value = [], {}
        for _ in range(3):
            started = time.monotonic_ns()
            owner.observer.absent()
            value = owner.observer._statistics()
            rounds.append((time.monotonic_ns() - started) // 1_000_000)
        typed = {key: value.get(key) if type(value.get(key)) is int else None
                 for key in ("sql", "function", "events", "receipts", "catalog", "prepared")}
        # counter_values accepts integers only. Every counter is one from the start, except the
        # call count of a function that was never called. A bare oid is rendered as a JSON string,
        # which made every statistics round fail, so the query casts it.
        self.assertEqual([key for key in ("sql", "events", "receipts", "oid", "catalog", "prepared")
                          if type(value.get(key)) is not int], [])
        self.assertGreater(value["oid"], 0)
        print("PAPER_FIXTURE_OBSERVED_STATS_ROUND=" + json.dumps(
            {"backends": len(owner.observer.backends), "rounds_ms": rounds, "values": typed},
            sort_keys=True, separators=(",", ":")), flush=True)

    def _observe_host_units(self):
        # The stop attempt enumerates every systemd service and timer on the host through
        # _HostStopObserver.units_now. Run that real code against this runner's systemd.
        observer = fixture.ops._HostStopObserver
        stub = types.SimpleNamespace(
            deadline=types.SimpleNamespace(remaining=lambda cap=15: cap),
            roots=("/nonexistent-lagrange-fixture-root",), unit_files={}, collector_locks=set())
        stub.command = lambda argv, payload=None, cap=15: observer.command(stub, argv, payload, cap)
        stub.systemctl = lambda *args: observer.systemctl(stub, *args)
        names = templates = None
        try:
            listed = set()
            for verb in ("list-unit-files", "list-units"):
                text = stub.systemctl(verb, "--all", "--no-legend", "--plain", "--type=service,timer")
                listed.update(row.split()[0] for row in text.splitlines() if row.split())
            names = len(listed)
            templates = sum(1 for name in listed if "@." in name)
        except fixture.ops.PaperOperationsError:
            pass
        started = time.monotonic_ns()
        try:
            result, selected = "OK", len(observer.units_now(stub))
        except fixture.ops.PaperOperationsError as error:
            code = error.args[0] if error.args else None
            result = code if type(code) is str and fixture.re.fullmatch("[A-Z0-9_]{1,64}", code) else "UNKNOWN"
            selected = None
        print("PAPER_FIXTURE_OBSERVED_HOST_UNITS=" + json.dumps(
            {"elapsed_ms": (time.monotonic_ns() - started) // 1_000_000, "names": names,
             "result": result, "selected": selected, "templates": templates},
            sort_keys=True, separators=(",", ":")), flush=True)
        # No unit on a hosted runner belongs to this installation, so the enumeration must
        # complete and select nothing.
        self.assertEqual((result, selected), ("OK", 0))

    def _observe_other_launch_sources(self):
        # The stop attempt also reads the host's cron and at locations through
        # _HostStopObserver.other_launch_sources. Run that real code on this runner and print a
        # typed inventory of what it has to accept: entry kinds and counts, never entry names.
        observer = fixture.ops._HostStopObserver
        stub = types.SimpleNamespace(
            deadline=types.SimpleNamespace(remaining=lambda cap=15: cap),
            roots=("/nonexistent-lagrange-fixture-root",))
        stub._launch_member = lambda path: observer._launch_member(stub, path)
        try:
            result = "OK"
            observer.other_launch_sources(stub)
        except fixture.ops.PaperOperationsError as error:
            code = error.args[0] if error.args else None
            result = code if type(code) is str and fixture.re.fullmatch("[A-Z0-9_]{1,64}", code) else "UNKNOWN"
        except OSError:
            result = "OSERROR"
        inventory = {}
        for selected in ("/etc/crontab", "/etc/cron.d", "/etc/cron.hourly", "/etc/cron.daily",
                         "/etc/cron.weekly", "/etc/cron.monthly", "/var/spool/cron/crontabs",
                         "/var/spool/cron/atjobs", "/var/spool/at"):
            root = pathlib.Path(selected)
            try:
                info = root.lstat()
            except FileNotFoundError:
                inventory[selected] = "absent"
                continue
            mode = info.st_mode
            row = {"kind": "symlink" if fixture.stat.S_ISLNK(mode) else
                   "directory" if fixture.stat.S_ISDIR(mode) else "file"}
            try:
                paths = sorted(root.iterdir()) if fixture.stat.S_ISDIR(mode) else [root]
            except OSError:
                row["entries"] = "unreadable"
                paths = []
            for path in paths:
                item = path.lstat()
                kind = ("regular" if fixture.stat.S_ISREG(item.st_mode) else
                        "symlink" if fixture.stat.S_ISLNK(item.st_mode) else
                        "directory" if fixture.stat.S_ISDIR(item.st_mode) else "other")
                row[kind] = row.get(kind, 0) + 1
                if fixture.stat.S_ISREG(item.st_mode) and item.st_nlink != 1:
                    row["multi_link"] = row.get("multi_link", 0) + 1
                if item.st_size > 65_536:
                    row["large"] = row.get("large", 0) + 1
            inventory[selected] = row
        print("PAPER_FIXTURE_OBSERVED_CRON_SOURCES=" + json.dumps(
            {"inventory": inventory, "result": result}, sort_keys=True, separators=(",", ":")),
            flush=True)
        # Nothing on a hosted runner launches this installation, and its cron locations include
        # a linked entry, so the enumeration must complete.
        self.assertEqual(result, "OK")

    def _observe_database_image_mounts(self, owner):
        # The Paper backup creates psql clients and a verification guest from the database image
        # and requires the mounts Docker reports for them to be exactly the binds it asked for.
        # Observe what Docker reports for such a container: the volumes the image declares, the
        # mounts with and without a tmpfs over the declared path, and whether a writable bind
        # below that tmpfs is usable by the container user. The backup's policies rely on the
        # result, so it is asserted.
        backup = fixture.driver._paper_backup()
        self.assertTrue(backup._VOLUME_COVER.endswith("mode=000"))
        image = owner.docker.object("image", fixture.ops.POSTGRES_IMAGE)
        declared = sorted(name for name in ((image.get("Config") or {}).get("Volumes") or {})
                          if type(name) is str and fixture.re.fullmatch("/[A-Za-z0-9/_.-]{1,64}", name))
        cover = backup._IMAGE_VOLUME
        known = {"/run/pgpass", cover, cover + "/verify", *declared}
        base = ["--network", "none", "--read-only", "--user", "999:999", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges", "--restart", "no", "--log-driver", "none"]
        work = pathlib.Path(tempfile.mkdtemp(prefix="owner-beta-paper-observe-mounts-", dir="/run"))
        try:
            work.chmod(0o700)
            os.chown(work, 999, 999)
            (work / "data").mkdir(mode=0o700)
            os.chown(work / "data", 999, 999)
            fixture.write_new(work / "pgpass", b"", mode=0o400, uid=999, gid=999)

            def created(extra):
                cid = owner.output(["create", *base, *extra,
                    "--mount", "type=bind,source=" + str(work / "pgpass") + ",target=/run/pgpass,readonly",
                    "--entrypoint", "/usr/lib/postgresql/18/bin/psql", fixture.ops.POSTGRES_IMAGE,
                    "--version"])
                try:
                    value = owner.docker.object("container", cid)
                    tmpfs = (value.get("HostConfig") or {}).get("Tmpfs")
                    return {
                        "mounts": sorted(
                            [str(mount.get("Type")),
                             mount.get("Destination") if mount.get("Destination") in known else "OTHER",
                             mount.get("RW") is True, str(mount.get("Driver") or ""),
                             bool(fixture.re.fullmatch("[0-9a-f]{64}", str(mount.get("Name") or "")))]
                            for mount in value.get("Mounts") or [] if type(mount) is dict),
                        "tmpfs": ({key: text for key, text in tmpfs.items()
                                   if key in known and type(text) is str and len(text) <= 80}
                                  if type(tmpfs) is dict else None)}
                finally:
                    owner.command(["rm", "--volumes", cid])

            def nested(mode):
                # A writable bind below the covered path, like the guest's data directory.
                return owner.command(["run", "--rm", *base,
                    "--tmpfs", cover + ":" + backup._VOLUME_COVER[:-len("mode=000")] + "mode=" + mode,
                    "--mount", "type=bind,source=" + str(work / "data") + ",target=" + cover + "/verify",
                    "--entrypoint", "/bin/bash", fixture.ops.POSTGRES_IMAGE, "-c",
                    "touch " + cover + "/verify/probe && rm " + cover + "/verify/probe"],
                    cap=60, allow_failure=True).returncode

            volumes = len(owner.output(["volume", "ls", "--quiet"]).split())
            observed = {
                "declared": declared,
                "plain": created([]),
                "covered": created(["--tmpfs", cover + ":" + backup._VOLUME_COVER]),
                "nested_exit": {mode: nested(mode) for mode in ("000", "0711", "0755")}}
            observed["volumes_left"] = len(owner.output(["volume", "ls", "--quiet"]).split()) - volumes
            print("PAPER_FIXTURE_OBSERVED_DATABASE_IMAGE_MOUNTS=" + json.dumps(
                observed, sort_keys=True, separators=(",", ":")), flush=True)
            # The backup's container policies rely on each of these.
            self.assertEqual(observed["declared"], [cover])
            self.assertEqual(observed["plain"]["mounts"], [["bind", "/run/pgpass", False, "", False],
                                                           ["volume", cover, True, "local", True]])
            self.assertEqual(observed["covered"], {"mounts": [["bind", "/run/pgpass", False, "", False]],
                                                   "tmpfs": {cover: backup._VOLUME_COVER}})
            self.assertEqual(observed["nested_exit"]["000"], 1)
            self.assertEqual(observed["nested_exit"]["0711"], 0)
            self.assertTrue(backup._GUEST_VOLUME_COVER.endswith("mode=0711"))
            self.assertEqual(observed["volumes_left"], 0)
        finally:
            fixture.shutil.rmtree(work, ignore_errors=True)

    def _assert_audit_stream_decodes(self, owner, source):
        # The archive audit is one SQL script whose output the backup decodes record by record.
        # Run this checkout's script against the migrated database and decode it with the real
        # decoder, so that every catalog and table key is proven unique and ordered on the real
        # schema. Found this way: the trigger key was cut to 63 bytes and two foreign keys of one
        # table met under one key.
        backup = fixture.driver._paper_backup()
        audit = backup._local("owner_beta_paper_backup_audit", "owner-beta-paper-audit.py")
        script = (source / "deploy/db/owner-beta-paper-audit.sql").read_text()
        data = owner.observer.sql(
            "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n" + script + "\nROLLBACK;",
            role="migration_owner", cap=60)
        result, position, groups = "OK", None, None
        try:
            groups = len(audit.decode(io.BytesIO(data + b"\n"))["groups"])
        except audit.AuditError as error:
            code = error.args[0] if error.args else None
            result = code if type(code) is str and fixture.re.fullmatch("[A-Z0-9_]{1,64}", code) else "UNKNOWN"
            traceback = error.__traceback__
            while traceback is not None:
                if traceback.tb_frame.f_code.co_name == "decode":
                    position = fixture._audit_stream_position(traceback.tb_frame)
                traceback = traceback.tb_next
        # Counts, one closed code and source identifiers only; never a record.
        print("PAPER_FIXTURE_OBSERVED_AUDIT_STREAM=" + json.dumps(
            {"groups": groups, "position": position, "records": data.count(b"\n") + 1,
             "result": result}, sort_keys=True, separators=(",", ":")), flush=True)
        self.assertEqual(result, "OK")

    def _assert_module_dump_holds_every_row(self, owner, password):
        # The backup's dump runs the command backup.paper_dump_argv builds: the image's pg_dump in
        # the database container as the administrator over the local socket, with a snapshot a
        # migration_owner session exported and holds. Prove on the migrated database that its
        # archive holds every row of every public table under that snapshot, including a row
        # under actor-scoped row security that a migration_owner dump omits. Table names and
        # counts only; never row contents.
        backup = fixture.driver._paper_backup()
        work = pathlib.Path(tempfile.mkdtemp(prefix="owner-beta-paper-observe-dump-", dir="/run"))
        probe_user, probe_account = str(fixture.uuid.uuid4()), str(fixture.uuid.uuid4())
        inserted = False

        def rows_per_table(data):
            # Data rows per `COPY public.<table> (...) FROM stdin;` block of a plain dump.
            counts, table = {}, None
            for line in data.split(b"\n"):
                if table is None:
                    started = fixture.re.match(rb"COPY public\.([a-z0-9_]{1,63}) \(", line)
                    if started:
                        table = started[1].decode("ascii")
                        counts[table] = 0
                elif line == b"\\.":
                    table = None
                else:
                    counts[table] += 1
            return counts

        def observe_local_exec():
            # What the next stage relies on about a docker exec into the database container, observed
            # and printed, not asserted: the in-container process's cgroup and parent, whether it
            # outlives a killed host-side docker exec, exit status pass-through, and the session
            # fields of a local administrator connection. Booleans, integers and closed strings only.
            def stat_fields(pid):
                # Fields from 3 on of /proc/<pid>/stat, parsed after the last ')'.
                text = pathlib.Path("/proc/%d/stat" % pid).read_text()
                return text[text.rindex(")") + 2:].split()

            observed = {}
            main_pid = owner.docker.object("container", owner.pg)["State"]["Pid"]
            main_parent = int(stat_fields(main_pid)[1]) if type(main_pid) is int and main_pid > 0 else None
            sleeper = subprocess.Popen(
                owner.argv(["exec", "--user", "999:999", owner.pg, "/usr/bin/sleep", "20"]),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env=fixture.ops._docker_client_environment())
            inner = inner_start = None
            try:
                found, until = [], time.monotonic() + 10
                while not found and time.monotonic() < until:
                    for entry in pathlib.Path("/proc").iterdir():
                        if not entry.name.isdigit():
                            continue
                        try:
                            if ((entry / "comm").read_bytes() == b"sleep\n"
                                    and (entry / "cmdline").read_bytes() == b"/usr/bin/sleep\x0020\x00"):
                                found.append(int(entry.name))
                        except OSError:
                            continue
                    if not found:
                        time.sleep(0.1)
                observed["sleep_found"] = len(found) == 1
                if len(found) == 1:
                    inner = found[0]
                    try:
                        cgroup = pathlib.Path("/proc/%d/cgroup" % inner).read_text()
                        fields = stat_fields(inner)
                        inner_start = fields[19]
                        observed["sleep_in_container_cgroup"] = owner.pg in cgroup
                        observed["sleep_parent_is_container_parent"] = (
                            main_parent is not None and int(fields[1]) == main_parent)
                    except OSError:
                        inner = None
                sleeper.kill()
                sleeper.wait()
                time.sleep(1)
                if inner is not None:
                    try:
                        observed["sleep_survives_exec_kill"] = stat_fields(inner)[19] == inner_start
                    except OSError:
                        observed["sleep_survives_exec_kill"] = False
            finally:
                if sleeper.poll() is None:
                    sleeper.kill()
                sleeper.wait()
                if inner is not None:
                    gone, until = False, time.monotonic() + 10
                    while not gone and time.monotonic() < until:
                        try:
                            if stat_fields(inner)[19] != inner_start or stat_fields(inner)[0] == "Z":
                                gone = True
                            else:
                                os.kill(inner, fixture.signal.SIGKILL)
                                time.sleep(0.1)
                        except (OSError, IndexError):
                            gone = True
                    self.assertTrue(gone, "the in-container sleep process remains")

            observed["exit_status_7"] = owner.command(
                ["exec", owner.pg, "/bin/sh", "-c", "exit 7"], allow_failure=True).returncode
            observed["exit_status_timeout"] = owner.command(
                ["exec", owner.pg, "/usr/bin/timeout", "1s", "/usr/bin/sleep", "5"],
                allow_failure=True).returncode

            application = "lagrange_paper_dump_" + fixture.uuid.uuid4().hex
            session = subprocess.Popen(
                owner.argv(["exec", "--user", "999:999", "--env", "PGAPPNAME=" + application, owner.pg,
                            "psql", "-X", "-qAt", "-U", "lagrange", "-d", "lagrange",
                            "-c", "SELECT pg_sleep(5)"]),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env=fixture.ops._docker_client_environment())
            try:
                seen, until = {}, time.monotonic() + 4
                while time.monotonic() < until:
                    seen = owner.observer.json(
                        "SELECT json_build_object('rows',count(*),"
                        "'addr_null',bool_and(client_addr IS NULL),'port',min(client_port)) "
                        "FROM pg_stat_activity WHERE application_name='" + application + "';")
                    if type(seen) is dict and seen.get("rows"):
                        break
                seen = seen if type(seen) is dict else {}
                observed["session_client_addr_null"] = (
                    seen.get("addr_null") if type(seen.get("addr_null")) is bool else None)
                observed["session_client_port"] = (
                    seen.get("port") if type(seen.get("port")) is int else None)
                observed["session_exactly_one"] = seen.get("rows") == 1
            finally:
                try:
                    session.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    session.kill()
                    session.wait()
            return observed

        try:
            work.chmod(0o700)
            os.chown(work, 999, 999)
            fixture.write_new(work / "pgpass",
                ("postgres:5432:lagrange:migration_owner:" + password + "\n").encode(), 0o400, 999, 999)
            # The migrated database holds no tenant rows yet. Add one user with one account, as
            # the migration-contract audit test does, so that a table under actor-scoped row
            # security has a row. They are added before the snapshot is exported and removed
            # again below.
            inserted = True
            owner.observer.sql(
                "INSERT INTO users(id,issuer,subject,email) VALUES('" + probe_user +
                "','dump.invalid','probe','probe@dump.invalid');"
                "INSERT INTO accounts(id,owner_user_id,account_type,name,currency,status,initial_cash,"
                "cost_profile_id,cost_profile_version) VALUES('" + probe_account + "','" + probe_user +
                "','PAPER','probe','KRW','ACTIVE',1,'KRX_ETF_DEFAULT',1);")
            tables = owner.observer.sql(
                "SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='public' AND c.relkind='r' ORDER BY 1;").decode("ascii").split("\n")
            tables = [name for name in tables if name]
            self.assertTrue(tables, "no public table")
            self.assertTrue(all(fixture.re.fullmatch("[a-z0-9_]{1,63}", name) for name in tables),
                            "public table name outside [a-z0-9_]{1,63}")

            exporter = subprocess.Popen(
                owner.argv(["exec", "--interactive", "--user", "999:999", owner.pg, "psql", "-X",
                            "-qAt", "-U", "migration_owner", "-d", "lagrange", "-v", "ON_ERROR_STOP=1"]),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                env=fixture.ops._docker_client_environment())
            try:
                exporter.stdin.write(b"BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n"
                                     b"SELECT pg_export_snapshot();\n")
                exporter.stdin.flush()
                line, until = b"", time.monotonic() + 20
                while not line.endswith(b"\n") and time.monotonic() < until and len(line) < 80:
                    if select.select([exporter.stdout], [], [], 0.5)[0]:
                        chunk = os.read(exporter.stdout.fileno(), 1)
                        if not chunk:
                            break
                        line += chunk
                token = line.strip().decode("ascii", "replace")
                self.assertRegex(token, r"^[0-9A-Fa-f-]{3,64}$", "no exported snapshot")

                # Reference: every public table counted by the administrator under the snapshot.
                reference = owner.observer.json(
                    "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n"
                    "SET TRANSACTION SNAPSHOT '" + token + "';\n"
                    "SELECT json_object_agg(t,n) FROM (" + " UNION ALL ".join(
                        "SELECT '" + name + "' AS t,count(*) AS n FROM public.\"" + name + "\""
                        for name in tables) + ") s;\nROLLBACK;", cap=60)
                self.assertIsInstance(reference, dict)
                self.assertTrue(all(type(name) is str and type(count) is int
                                    for name, count in reference.items()), "reference shape")

                # The module's dump, exactly as the backup builds it.
                argv = backup.paper_dump_argv(owner.pg, "lagrange", "lagrange", token,
                                              "lagrange_paper_dump_" + fixture.uuid.uuid4().hex)
                result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True,
                                        env=fixture.ops._docker_client_environment(), timeout=120)
                exporter_alive = exporter.poll() is None
                archive, dump_exit = result.stdout, result.returncode
                archived = None
                if dump_exit == 0 and archive.startswith(b"PGDMP"):
                    restored = owner.command(["exec", "--interactive", "--user", "999:999", owner.pg,
                                              "pg_restore", "--data-only", "--file=-"],
                                             payload=archive, cap=120)
                    archived = rows_per_table(restored.stdout)

                # Discriminating observation: a data-only dump taken as migration_owner with row
                # security enabled, from a client container over TCP.
                owner_dump = owner.command(
                    ["run", "--rm", "--network", owner.network, "--user", "999:999",
                     "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                     "--tmpfs", backup._IMAGE_VOLUME + ":" + backup._VOLUME_COVER,
                     "--env", "PGPASSFILE=/run/pgpass", "--env", "PGSERVICEFILE=/dev/null",
                     "--mount", "type=bind,source=" + str(work / "pgpass") + ",target=/run/pgpass,readonly",
                     "--entrypoint", "/usr/lib/postgresql/18/bin/pg_dump", fixture.ops.POSTGRES_IMAGE,
                     "--format=plain", "--data-only", "--no-password", "--enable-row-security",
                     "--host=postgres", "--username=migration_owner", "--dbname=lagrange"],
                    cap=90, allow_failure=True)
                owner_rows = rows_per_table(owner_dump.stdout)
            finally:
                try:
                    exporter.stdin.write(b"ROLLBACK;\n\\q\n")
                    exporter.stdin.flush()
                    exporter.stdin.close()
                except OSError:
                    pass
                try:
                    exporter.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    exporter.kill()
                    exporter.wait(timeout=15)
                exporter.stdout.close()
        finally:
            try:
                if inserted:
                    owner.observer.sql("DELETE FROM accounts WHERE id='" + probe_account + "';"
                                       "DELETE FROM users WHERE id='" + probe_user + "';")
            finally:
                fixture.shutil.rmtree(work, ignore_errors=True)

        local = observe_local_exec()
        print("PAPER_FIXTURE_OBSERVED_LOCAL_EXEC=" + json.dumps(
            local, sort_keys=True, separators=(",", ":")), flush=True)

        names = sorted(set(reference) | set(archived or {}))
        print("PAPER_FIXTURE_OBSERVED_MODULE_DUMP=" + json.dumps(
            {"exit": dump_exit, "bytes": len(archive), "tables": len(names),
             "reference_rows": sum(reference.values()),
             "archive_rows": sum(archived.values()) if archived is not None else None,
             "accounts": [reference.get("accounts", 0),
                          archived.get("accounts", 0) if archived is not None else None,
                          owner_rows.get("accounts", 0)]},
            sort_keys=True, separators=(",", ":")), flush=True)

        self.assertEqual(dump_exit, 0, "module dump exit %d, %d bytes" % (dump_exit, len(archive)))
        self.assertTrue(archive.startswith(b"PGDMP"), "module dump %d bytes, no PGDMP" % len(archive))
        self.assertIsNotNone(archived)
        self.assertEqual(sorted(name for name in reference if reference[name]),
                         sorted(name for name in archived if archived[name]),
                         "tables with rows: reference vs archive")
        self.assertEqual({name: [reference.get(name, 0), archived.get(name, 0)] for name in names
                          if reference.get(name, 0) != archived.get(name, 0)}, {},
                         "row counts [reference, archive]")
        self.assertGreaterEqual(reference.get("accounts", 0), 1, "reference accounts rows")
        self.assertGreaterEqual(archived.get("accounts", 0), 1, "archive accounts rows")
        self.assertTrue(exporter_alive, "the snapshot exporter ended during the dump")
        # The check can fail: the migration_owner dump succeeds and omits the probe account.
        self.assertEqual(owner_dump.returncode, 0, "migration_owner dump exit")
        self.assertEqual(owner_rows.get("accounts", 0), 0,
                         "migration_owner dump accounts rows (exit %d)" % owner_dump.returncode)

    def test_root_handoff_namespace_and_pinned_database_image(self):
        # Real owned DB setup is included; synthetic manifest IDs grant no image authority.
        commit = subprocess.check_output(
            ["git", "-c", "safe.directory=" + str(fixture.ROOT), "-C", str(fixture.ROOT),
             "rev-parse", "HEAD"], text=True).strip()
        raw = ("LAGRANGE_RELEASE_MANIFEST_V3\ncommit|" + commit + "\n" + "".join(
            "image|" + service + "|lagrange-station-" + service + ":" + commit +
            "|sha256:" + "a" * 64 + "|" + commit + "\n"
            for service in fixture.ops.daily.policy.MANIFEST_V3_SERVICES)).encode()
        state = pathlib.Path(tempfile.mkdtemp(prefix="lagrange-paper-fixture-build-", dir="/var/tmp"))
        policy_root = pathlib.Path(tempfile.mkdtemp(prefix="lagrange-paper-startup-", dir="/var/tmp"))
        state.chmod(0o700)
        policy_root.chmod(0o700)
        policy = fixture.PrivatePolicy(policy_root)
        namespace = os.stat("/proc/self/ns/mnt").st_ino
        try:
            fixture.write_new(state / "release-manifest", raw)
            source, captured, deadline = fixture.validated_inputs(
                str(fixture.ROOT), commit, str(state / "release-manifest"),
                time.monotonic_ns() + 300_000_000_000)
            self.assertEqual((source, captured), (fixture.ROOT, raw))
            with policy:
                self.assertNotEqual(os.stat("/proc/self/ns/mnt").st_ino, namespace)
                identity = fixture.ops._database_image_id(fixture.FixtureDocker(deadline))
                self.assertRegex(identity, r"^sha256:[0-9a-f]{64}$")
                owner = fixture.FixtureOwner(source, commit, captured, deadline)
                owner.pg_image = identity
                with owner.extractions:
                    try:
                        fixture.write_new(owner.root / "postgres-secret",
                            fixture.uuid.uuid4().hex.encode(), 0o400, 999, 999)
                        password = fixture.uuid.uuid4().hex
                        owner._setup_database(source, password)
                        self.assertEqual(int(owner.observer.sql("SHOW server_version_num;")) // 10000, 18)
                        self.assertEqual(owner.observer.sql("SHOW data_directory;"),
                                         b"/var/lib/postgresql/18/docker")
                        self._assert_real_native_create_policy(owner, source, commit)
                        self._assert_real_native_process_environment(owner, source, commit)
                        self._observe_native_container_preconditions(
                            owner, source, commit, password)
                        self._observe_statistics_round(owner)
                        self._observe_host_units()
                        self._observe_other_launch_sources()
                        self._observe_database_image_mounts(owner)
                        self._assert_audit_stream_decodes(owner, source)
                        self._assert_module_dump_holds_every_row(owner, password)
                        # Exercise the production network guard with actual
                        # created/exited Docker records before the long build.
                        # The pinned DB image grants no candidate/native authority;
                        # unrelated native image/mount validators are out of scope.
                        name = owner.project + "-network-probe"
                        cid = owner.output(["create", "--name", name, "--network", owner.network,
                            "--label", "com.docker.compose.project=" + owner.project,
                            "--user", "0:0", "--read-only", "--cap-drop", "ALL",
                            "--entrypoint", "/bin/true", "--mount", "type=bind,source=" +
                            str(owner.root / "pgdata") + ",target=/var/lib/postgresql,readonly",
                            fixture.ops.POSTGRES_IMAGE])
                        self.assertRegex(cid, r"^[0-9a-f]{64}$")
                        original = owner.docker.object("container", cid)
                        try:
                            context = types.SimpleNamespace(revalidate=lambda: None,
                                network_id=owner.network, image=identity, commit=commit,
                                image_environment={}, docker=owner.docker)
                            call = fixture.ops._NativeInvocation(
                                fixture.ops._INVOCATION_TOKEN, context, "inspect", None)
                            call._cid, call._nonce, call._created = cid, "probe", original["Created"]
                            with mock.patch.object(fixture.ops, "_validate_container_identity"), \
                                 mock.patch.object(fixture.ops, "_validate_runtime_policy"), \
                                 mock.patch.object(fixture.ops, "_validate_mount_records"), \
                                 mock.patch.object(fixture.ops, "_image_environment", return_value={}):
                                self.assertEqual(original["HostConfig"]["NetworkMode"], owner.network)
                                call._inspect_and_validate(started=False)
                                owner.command(["start", "--attach", cid])
                                call._exit = 0
                                call._inspect_and_validate(started=True)
                        finally:
                            current = owner.docker.object("container", cid)
                            self.assertEqual((current["Id"], current["Image"], current["Created"]),
                                (cid, identity, original["Created"]))
                            self.assertEqual(current["Config"]["Labels"]["com.docker.compose.project"],
                                             owner.project)
                            self.assertFalse(current["State"]["Running"])
                            self.assertIn(current["State"]["Status"], ("created", "exited"))
                            owner.command(["rm", cid])
                            self.assertEqual(owner.output(["ps", "-aq", "--no-trunc", "--filter", "id=" + cid]), "")
                    finally:
                        deadline.cleanup_phase()
                        owner.dispose(lambda: None)
                self.assertEqual(owner.cleanup["containers"], "REMOVED")
                self.assertEqual(owner.cleanup["backends"], "ABSENT_PREPARED_ZERO")
                self.assertEqual(owner.cleanup["inputs"], "REMOVED_AFTER_DISPOSITION")
                self.assertFalse(owner.root.exists())
            self.assertEqual(os.stat("/proc/self/ns/mnt").st_ino, namespace)
        finally:
            # Uncertain namespace custody keeps its source; it is never a success.
            if not policy.bound and not policy.entered:
                fixture.shutil.rmtree(policy_root)
                fixture.shutil.rmtree(state)


class DevTimingTests(unittest.TestCase):
    def tearDown(self):
        fixture._uninstall_dev_timing()

    def test_timed_wrapper_accumulates_and_preserves_behaviour(self):
        store = {}
        def add(left, right=0):
            return left + right
        wrapped = fixture._timed(lambda args: "k", store)(add)
        self.assertEqual(wrapped(1, right=2), 3)
        self.assertEqual(wrapped(5), 5)
        self.assertIs(wrapped.__wrapped__, add)
        self.assertEqual(store["k"]["count"], 2)
        self.assertGreaterEqual(store["k"]["total_ms"], store["k"]["max_ms"])

    def test_timed_wrapper_records_and_propagates_exceptions(self):
        store = {}
        class Boom(Exception):
            pass
        def fail():
            raise Boom
        with self.assertRaises(Boom):
            fixture._timed(lambda args: "k", store)(fail)()
        self.assertEqual(store["k"]["count"], 1)

    def test_install_is_idempotent_and_uninstall_restores_originals(self):
        before = {(cls_name, name): vars(cls).get(name)
                  for cls_name, names in fixture._DEV_TIMING_TARGETS
                  for cls in [getattr(fixture.ops, cls_name, None)] if cls is not None
                  for name in names}
        report = fixture._install_dev_timing()
        self.assertIs(fixture._install_dev_timing(), report)
        result = report()
        self.assertEqual(result["calls"], {})
        self.assertEqual(result["missing"], sorted(result["missing"]))
        self.assertTrue(all(isinstance(item, str) for item in result["missing"]))
        wrapped = 0
        for (cls_name, name), original in before.items():
            current = vars(getattr(fixture.ops, cls_name))[name]
            if isinstance(original, fixture.types.FunctionType):
                wrapped += 1
                self.assertIs(current.__wrapped__, original)
                self.assertFalse(hasattr(original, "__wrapped__"))
        self.assertGreater(wrapped, 0)
        fixture._uninstall_dev_timing()
        for (cls_name, name), original in before.items():
            self.assertIs(vars(getattr(fixture.ops, cls_name))[name], original)

    def test_native_key_uses_verb_and_falls_back_to_unknown(self):
        cls = getattr(fixture.ops, "_NativeInvocation", None)
        if cls is None or not isinstance(vars(cls).get("close"), fixture.types.FunctionType):
            self.skipTest("_NativeInvocation.close is not present")
        report = fixture._install_dev_timing()
        for verb in ("off-commit", "BAD VERB", None):
            holder = object.__new__(cls)
            holder.verb = verb
            try:
                cls.close(holder)
            except Exception:
                pass
        keys = sorted(report()["calls"])
        self.assertEqual(keys, ["_NativeInvocation.close[off-commit]", "_NativeInvocation.close[unknown]"])
        self.assertEqual(report()["calls"]["_NativeInvocation.close[unknown]"]["count"], 2)

    def test_genuine_path_installs_nothing_and_prints_once(self):
        source = inspect.getsource(fixture.run)
        self.assertIn("_install_dev_timing() if dev_code_overlay is True else None", source)
        self.assertEqual(source.count("_install_dev_timing"), 1)
        self.assertEqual(inspect.getsource(fixture).count("PAPER_FIXTURE_DEV_TIMING="), 1)


if __name__ == "__main__":
    unittest.main()

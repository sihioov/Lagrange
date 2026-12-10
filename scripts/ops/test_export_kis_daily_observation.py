import contextlib
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPT = Path(__file__).with_name("export-kis-daily-observation.py")
spec = importlib.util.spec_from_file_location("export_observation", SCRIPT)
export = importlib.util.module_from_spec(spec)
spec.loader.exec_module(export)

fixture_spec = importlib.util.spec_from_file_location(
    "observation_fixture", SCRIPT.with_name("test_verify_kis_daily_observations.py")
)
fixture = importlib.util.module_from_spec(fixture_spec)
fixture_spec.loader.exec_module(fixture)
trigger = export.module("kis-daily-timer-trigger")


class ProductionObservation:
    def __init__(self, parent, session, index, action):
        self.fixture = obs = fixture.Observation(parent, session, index)
        self.receipt = obs.receipt
        r = obs.receipt
        r["action_supply"] = action
        self.action = json.dumps(dict(outcome="ALREADY_COVERED", start=None, end=None,
                                      batch_id=None, reserved_wire_gets=0, raw_only=True, admitted=False))
        self.state = {key: r[key] for key in ("service_unit", "boot_id", "invocation_id", "action_supply", "start_us")}
        self.state.update(trigger_us=r["start_us"], trigger_mono=1234, exit_us=r["completed_us"] + 100_000)
        self.raw = dict(target_date=session, batch_id=obs.eod_id, calendar_batch_id=obs.calendar_id,
                        calendar_claim_preexisting=False, reused_existing_source=False)
        # A present-day regular capture has the 7 exact KSD query classes per
        # ETF. Only metadata for these ancillary responses belongs in the export.
        obs.eod["files"] = [f for f in obs.eod["files"] if f["kind"] != "corporate_actions"]
        for symbol in fixture.SYMBOLS:
            for label, (endpoint, tr_id, extra) in export.ACTIONS.items():
                obs.eod["files"].append(fixture.raw_file(
                    f"corporate-actions-{label}-{symbol}-page-01.json", "corporate_actions",
                    export.PREFIX + "ksdinfo/" + endpoint, tr_id,
                    dict(CTS="", F_DT=obs.target, T_DT=obs.target, SHT_CD=symbol, **extra),
                    b'{"rt_cd":"0","output1":[]}'))
        obs.seal()

    def read(self, name, limit):
        obs = self.fixture
        if name == obs.eod_dir + "/" + obs.calendar_name:
            return obs.members[obs.calendar_path]
        data = obs.members[name]
        if len(data) > limit:
            raise ValueError("fixture bound")
        return data

    def rows(self, relay=None):
        r, s = self.receipt, self.state
        pairs = [
            (s["start_us"] + 1000, f"KIS_DAILY_TIMER_TRIGGER revision={fixture.RELEASE} "
             f"realtime_us={s['trigger_us']} monotonic_us={s['trigger_mono']}"),
            (r["precheck_us"], f"KIS_DAILY_RAW_CHECK: date={r['session']} source_present=no publication=false ready=false"),
            (r["raw_us"], relay or ("KIS_DAILY_RAW_CHILD " + json.dumps(self.raw))),
            (r["raw_us"] + 100, "EOD_RAW_COMMITTED date=" + r["session"]),
        ]
        if r["action_supply"]:
            pairs.append((r["raw_us"] + 200, self.action))
        pairs.append((r["completed_us"], f"KIS_DAILY_CAPTURE_COMPLETED date={r['session']} "
                      f"action_supply={int(r['action_supply'])} calendar_sha256={r['calendar_sha256']}"))
        return [{"__REALTIME_TIMESTAMP": str(t), "MESSAGE": m, "_UID": "0", "_TRANSPORT": "stdout",
                 "_SYSTEMD_UNIT": r["service_unit"], "_BOOT_ID": r["boot_id"],
                 "_SYSTEMD_INVOCATION_ID": r["invocation_id"]} for t, m in pairs]

    def journal(self, rows=None):
        return export.journal_evidence(self.receipt["session"], fixture.RELEASE, self.state,
                                       self.rows() if rows is None else rows)

    def run_progress(self, parent, observed=True):
        state = parent / "state.tsv"
        state.write_text("LAGRANGE_EOD_RAW_STATE_V1\tfixture\n")
        record = dict(self.raw, status="event", event="raw_committed", phase="raw_capture",
                      ready=False, publication=False, curated=False, db=False, unexpected=fixture.SENTINEL)
        args = [sys.executable, "-I", "-B", str(SCRIPT.with_name("lib")/"backfill-progress.py"),
                "--raw-source", str(state), "fixture", self.fixture.session, self.fixture.session]
        result = subprocess.run(args, input=json.dumps(record) + "\n", env={
            "LAGRANGE_KIS_DAILY_OBSERVATION": "1" if observed else ""}, text=True,
            capture_output=True, check=True)
        return result.stdout


@contextlib.contextmanager
def private_test_parent(path, *, directory, exact):
    # Production's descriptor opener rejects /tmp. The fixture changes only
    # this ownership boundary and executes the actual publication below it.
    assert directory and exact == (0, 0, 0o700)
    fd = os.open(path, os.O_DIRECTORY)
    try:
        yield fd
    finally:
        os.close(fd)


class ExportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.stage = self.root / "stage"
        self.source.mkdir(mode=0o700)
        self.stage.mkdir(mode=0o700)

    def obs(self):
        return ProductionObservation(self.source, fixture.SESSIONS[0], 0, False)

    def test_four_producer_journals_to_guest_cli(self):
        args = [sys.executable, "-I", "-B", str(fixture.SCRIPT), "--release-commit", fixture.RELEASE,
                "--entitlement-sha256", fixture.digest(fixture.ENTITLEMENT.encode()),
                "--calendar-dir", str(fixture.CALENDAR), "--start-session", fixture.SESSIONS[0],
                "--calendar-sha256", fixture.digest((fixture.CALENDAR/"calendar.json").read_bytes())]
        for index, session in enumerate(fixture.SESSIONS):
            obs = ProductionObservation(self.source, session, index, False)
            child_lines = obs.run_progress(self.root)
            self.assertNotIn(fixture.SENTINEL, child_lines)
            relay, status = child_lines.splitlines()
            self.assertEqual(status, "EOD_RAW_COMMITTED date=" + session)
            rows = obs.rows(relay)
            if index == 3:
                # Journald can ingest child, commit and completion in one tick.
                for row in rows[2:]:
                    row["__REALTIME_TIMESTAMP"] = str(obs.receipt["raw_us"])
                # The genuine recovery reader resolves this form via the
                # symbol-bearing request and its independent reference quote.
                bar = next(f for f in obs.fixture.eod["files"] if f["kind"] == "bars")
                path = obs.fixture.eod_dir + "/" + bar["file_name"]
                body = json.loads(obs.fixture.members[path])
                body["output1"].pop("stck_shrn_iscd")
                body["output2"][0]["stck_bsop_date"] = session
                obs.fixture.members[path] = wire = fixture.wire(body)
                bar.update(content_hash=fixture.digest(wire), size_bytes=len(wire))
                obs.fixture.seal()
            receipt, action = obs.journal(rows)
            export.validate_outcome(self.root, 10001, session, action)
            receipt["entitlement_sha256"] = fixture.digest(fixture.ENTITLEMENT.encode())
            export.validate_calendar((fixture.CALENDAR/"calendar.json").read_bytes(), receipt)
            bundle = export.originals(receipt, obs.read)
            self.assertEqual(bundle, obs.fixture.members)
            self.assertEqual(len(bundle), 27)
            receipt["files"] = {path: fixture.digest(body) for path, body in bundle.items()}
            receipt_wire = export.protected.canonical(receipt)
            bundle["receipt.json"] = receipt_wire
            out = self.stage/session
            previous = os.umask(0o077)
            try:
                with mock.patch.object(export.protected, "opened", private_test_parent):
                    export.publish(out, bundle)
                    with self.assertRaises(export.protected.Rejected):
                        export.publish(out, bundle)
            finally:
                os.umask(previous)
            self.assertTrue(all(p.stat().st_mode & 0o777 == (0o700 if p.is_dir() else 0o600) for p in out.rglob("*")))
            args.extend(["--observation", str(out), fixture.digest(receipt_wire)])
        result = subprocess.run(args, text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(fixture.SENTINEL, result.stdout + result.stderr)

    def test_manual_and_old_relay_have_no_identity(self):
        obs = self.obs()
        self.assertEqual(obs.run_progress(self.root, observed=False), "EOD_RAW_COMMITTED date=" + obs.fixture.session + "\n")
        for rows in [obs.rows()[1:], [r for r in obs.rows() if not r["MESSAGE"].startswith("KIS_DAILY_RAW_CHILD")]]:
            with self.assertRaises(export.protected.Rejected):
                obs.journal(rows)

    def test_start_job_supplies_both_marker_clocks(self):
        obs = self.obs()
        s = obs.state
        name = s["service_unit"].removesuffix(".service")
        path = "/org/freedesktop/systemd1/unit/" + name.replace("-", "_2d") + "_2e"
        job = "/org/freedesktop/systemd1/job/11"
        activation = [["trigger_unit", name + ".timer"],
                      ["trigger_timer_realtime_usec", str(s["trigger_us"])],
                      ["trigger_timer_monotonic_usec", str(s["trigger_mono"])]]
        props = {
            (path + "service", "Unit"): {"InvocationID": list(bytes.fromhex(s["invocation_id"])), "Job": [11, job]},
            (job, "Job"): {"JobType": "start", "Unit": [s["service_unit"], path + "service"],
                           "ActivationDetails": activation},
            (path + "timer", "Timer"): {"LastTriggerUSec": s["trigger_us"], "LastTriggerUSecMonotonic": s["trigger_mono"]},
        }

        def read(path, interface, *names):
            return [props[path, interface][key] for key in names]

        with mock.patch.object(trigger, "properties", read):
            self.assertEqual(trigger.start_job_trigger(fixture.RELEASE, s["invocation_id"]),
                             (11, s["trigger_us"], s["trigger_mono"]))
            with self.assertRaises(ValueError):
                trigger.start_job_trigger(fixture.RELEASE, "f" * 32)
            for label, details in [
                ("manual start", []),
                ("different timer", [["trigger_unit", "other.timer"], *activation[1:]]),
                ("stale realtime", [activation[0], [activation[1][0], str(s["trigger_us"] - 86_400_000_000)], activation[2]]),
                ("stale monotonic", [*activation[:2], [activation[2][0], "1"]]),
            ]:
                with self.subTest(label), mock.patch.dict(props[job, "Job"], ActivationDetails=details), self.assertRaises(ValueError):
                    trigger.start_job_trigger(fixture.RELEASE, s["invocation_id"])
            with mock.patch.dict(props[job, "Job"], Unit=["other.service", path + "service"]), self.assertRaises(ValueError):
                trigger.start_job_trigger(fixture.RELEASE, s["invocation_id"])

    def test_old_marker_is_rejected_for_a_new_invocation(self):
        obs = self.obs()
        rows = obs.rows()
        previous = obs.state["trigger_us"] - 86_400_000_000
        rows[0]["MESSAGE"] = rows[0]["MESSAGE"].replace(str(obs.state["trigger_us"]), str(previous))
        with self.assertRaises(export.protected.Rejected):
            obs.journal(rows)

    def test_configured_action_requires_observed_execute_outcome(self):
        obs = ProductionObservation(self.source, fixture.SESSIONS[0], 0, True)
        _, action = obs.journal()
        export.validate_outcome(self.root, 10001, obs.fixture.session, action)
        with self.assertRaises(export.protected.Rejected):
            obs.journal([r for r in obs.rows() if r["MESSAGE"] != obs.action])
        with self.assertRaises(export.protected.Rejected):
            export.validate_outcome(self.root, 10001, obs.fixture.session,
                                    [obs.action.replace("ALREADY_COVERED", "UNKNOWN")])

    def test_completion_marker_can_reach_journald_after_service_exit(self):
        obs = self.obs()
        rows = obs.rows()
        received = obs.state["exit_us"] + 100_000
        rows[-1]["__REALTIME_TIMESTAMP"] = str(received)
        self.assertEqual(obs.journal(rows)[0]["completed_us"], received)
        rows[-1]["__REALTIME_TIMESTAMP"] = str(obs.state["exit_us"] + export.JOURNAL_DRAIN_US + 1)
        with self.assertRaises(export.protected.Rejected):
            obs.journal(rows)

    def test_journal_rejects_duplicates_wrong_identity_preexisting_and_late(self):
        obs = self.obs()
        rows = obs.rows()
        cases = [rows + [rows[-1]], [*rows[:1], dict(rows[1], _SYSTEMD_UNIT="unexpected.service"), *rows[2:]],
                 [*rows[:1], dict(rows[1], MESSAGE=rows[1]["MESSAGE"].replace("present=no", "present=yes")), *rows[2:]],
                 [dict(rows[0], MESSAGE=rows[0]["MESSAGE"].replace("monotonic_us=1234", "monotonic_us=3")), *rows[1:]]]
        for field in ("calendar_claim_preexisting", "reused_existing_source"):
            raw = dict(obs.raw, **{field: True})
            cases.append([*rows[:2], dict(rows[2], MESSAGE="KIS_DAILY_RAW_CHILD " + json.dumps(raw)), *rows[3:]])
        for invalid in cases:
            with self.assertRaises(export.protected.Rejected):
                obs.journal(invalid)
        obs.state["start_us"] += 60_000_001
        with self.assertRaises(export.protected.Rejected):
            obs.journal()

    def test_does_not_trust_files_by_date_or_a_partial_or_unlicensed_batch(self):
        obs = self.obs()
        receipt = copy.copy(obs.receipt)
        for change in ({"entitlement_sha256": "sha256:" + "f"*64},
                       {"precheck_us": receipt["precheck_us"] + 3_000_000},
                       {"batch_id": receipt["calendar_batch_id"]}):
            with self.assertRaises(export.protected.Rejected):
                export.originals(dict(receipt, **change), obs.read)
        obs.fixture.seal(extra_manifest_line=True)
        with self.assertRaises(export.protected.Rejected):
            export.originals(receipt, obs.read)
        obs.fixture.seal(metadata_mismatch=True)
        with self.assertRaises(export.protected.Rejected):
            export.originals(receipt, obs.read)
        obs.fixture.eod["files"].pop(1)
        obs.fixture.seal()
        with self.assertRaises(export.protected.Rejected):
            export.originals(receipt, obs.read)

    def test_rejects_bad_calendar_link_or_raw_hash(self):
        obs = self.obs()
        copied = obs.fixture.eod["files"][0]["copied_from"]
        copied["batch_id"] = obs.fixture.eod_id
        obs.fixture.seal()
        with self.assertRaises(export.protected.Rejected):
            export.originals(obs.receipt, obs.read)
        copied["batch_id"] = obs.fixture.calendar_id
        obs.fixture.seal()
        obs.fixture.members[obs.fixture.calendar_path] += b"x"
        with self.assertRaises(export.protected.Rejected):
            export.originals(obs.receipt, obs.read)

    def test_rejects_secret_in_metadata_even_when_the_ancillary_body_is_excluded(self):
        obs = self.obs()
        action = obs.fixture.eod["files"][-1]
        action["request"]["headers"][1][1] = fixture.SENTINEL
        obs.fixture.seal()
        with self.assertRaises(export.protected.Rejected):
            export.originals(obs.receipt, obs.read)

    def test_current_action_metadata_requires_scoped_complete_chains(self):
        obs = self.obs()
        last = obs.fixture.eod["files"][-1]
        for name, val in (("response_continuation", "M"), ("file_name", "corporate-actions-dividend-page-01.json")):
            original = copy.deepcopy(last)
            last[name] = val
            obs.fixture.seal()
            with self.assertRaises(export.protected.Rejected):
                export.originals(obs.receipt, obs.read)
            last.clear()
            last.update(original)
        obs.fixture.eod["files"].pop()
        obs.fixture.seal()
        with self.assertRaises(export.protected.Rejected):
            export.originals(obs.receipt, obs.read)

    def test_config_entitlement_and_calendar_must_match(self):
        obs = self.obs()
        fields = f"LAGRANGE_DATA_DIR={self.root}\nRESEARCH_ENTITLEMENT_REFERENCE={fixture.ENTITLEMENT}\n".encode()
        h = obs.receipt["entitlement_sha256"]
        export.validate_config(fields, self.root, h)
        for altered in [fields + fields, fields.replace(b"fixture:", b"other:"), fields.replace(b"DATA_DIR=", b"DATA_DIR=/other")]:
            with self.assertRaises(export.protected.Rejected):
                export.validate_config(altered, self.root, h)
        wire = (fixture.CALENDAR/"calendar.json").read_bytes()
        for receipt in [dict(obs.receipt, calendar_sha256="sha256:" + "f"*64), dict(obs.receipt, session="2026-08-22")]:
            with self.assertRaises(export.protected.Rejected):
                export.validate_calendar(wire, receipt)


if __name__ == "__main__":
    unittest.main()

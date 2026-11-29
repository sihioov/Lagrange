import copy
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid


SCRIPT = Path(__file__).with_name("verify-kis-daily-observations.py")
CALENDAR = SCRIPT.resolve().parents[2] / "data/calendars/xkrx"
SESSIONS = ("2026-08-20", "2026-08-21", "2026-08-24", "2026-08-25")
RELEASE = "a" * 40
ENTITLEMENT = "fixture:owner-licensed"
SENTINEL = "fixture provider body must stay private"
SYMBOLS = ("069500", "102110", "229200", "143850", "133690", "195930", "192090",
           "148070", "114260", "153130", "132030")
QUOTATIONS = "/uapi/domestic-stock/v1/quotations/"


def wire(value):
    return json.dumps(value, separators=(",", ":")).encode()


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def raw_file(name, kind, endpoint, tr_id, query, body):
    return {
        "kind": kind, "file_name": name, "content_hash": digest(body), "size_bytes": len(body),
        "request": {
            "endpoint": endpoint, "query": list(query.items()), "mode": "credentialed",
            "headers": [["authorization", "[REDACTED]"], ["appkey", "[REDACTED]"],
                        ["appsecret", "[REDACTED]"], ["tr_id", tr_id], ["tr_cont", ""]],
        },
    }


class Observation:
    """Portable fixture matching native Rust Raw records and the host receipt schema."""

    def __init__(self, parent, session, index):
        self.directory = parent / session
        self.directory.mkdir(mode=0o700)
        self.session = session
        self.target = session.replace("-", "")
        self.eod_id = str(uuid.UUID(int=100 + index))
        self.calendar_id = str(uuid.UUID(int=200 + index))
        self.eod_dir = f"raw/provider=kis/market=kr/date={session}/batch={self.eod_id}"
        self.calendar_dir = f"raw/provider=kis-calendar/market=kr/date={session}/batch={self.calendar_id}"
        self.calendar_name = "calendar-page-01.json"
        self.calendar_path = f"{self.calendar_dir}/{self.calendar_name}"
        self.members = {}
        self.calendar = self.batch("kis-calendar", self.calendar_id, f"{session}T07:30:06Z")
        self.eod = self.batch("kis", self.eod_id, f"{session}T07:30:11Z")
        calendar_body = wire({"rt_cd": "0", "msg1": SENTINEL,
                              "output": [{"bass_dt": self.target, "opnd_yn": "Y"}]})
        calendar_file = raw_file(self.calendar_name, "calendar", QUOTATIONS + "chk-holiday",
                                 "CTCA0903R", {"BASS_DT": self.target, "CTX_AREA_FK": "",
                                               "CTX_AREA_NK": ""}, calendar_body)
        calendar_file["response_continuation"] = "M"
        self.members[self.calendar_path] = calendar_body
        self.calendar["files"].append(calendar_file)
        self.eod["files"].append(dict(calendar_file, copied_from={
            "provider": "kis-calendar", "market": "kr", "batch_id": self.calendar_id,
            "file_name": self.calendar_name, "content_hash": calendar_file["content_hash"],
            "retrieved_at": self.calendar["retrieved_at"],
        }))
        for symbol in SYMBOLS:
            bars_name = f"daily-bars-{symbol}-page-01.json"
            reference_name = f"reference-{symbol}-page-01.json"
            bar = wire({"rt_cd": "0", "msg1": SENTINEL, "output1": {"stck_shrn_iscd": symbol},
                        "output2": [{"stck_bsop_date": self.target, "stck_oprc": "110",
                                     "stck_hgpr": "120", "stck_lwpr": "95", "stck_clpr": "101",
                                     "acml_vol": "2000", "acml_tr_pbmn": "220000"}]})
            reference = wire({"rt_cd": "0", "msg1": SENTINEL, "output": {"stck_shrn_iscd": symbol}})
            query = {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": symbol}
            bar_query = dict(query, FID_INPUT_DATE_1=self.target, FID_INPUT_DATE_2=self.target,
                             FID_PERIOD_DIV_CODE="D", FID_ORG_ADJ_PRC="1")
            self.eod["files"].append(raw_file(bars_name, "bars", QUOTATIONS + "inquire-daily-itemchartprice",
                                              "FHKST03010100", bar_query, bar))
            self.eod["files"].append(raw_file(reference_name, "reference", QUOTATIONS + "inquire-price",
                                              "FHKST01010100", query, reference))
            self.members[f"{self.eod_dir}/{bars_name}"] = bar
            self.members[f"{self.eod_dir}/{reference_name}"] = reference
        # Production metadata keeps ancillary action records; the handoff contains
        # only the selected prices and independent calendar original.
        action_body = wire({"rt_cd": "0", "output1": []})
        self.eod["files"].append(raw_file(
            "corporate-actions-dividend-069500-page-01.json", "corporate_actions",
            "/uapi/domestic-stock/v1/ksdinfo/dividend", "HHKDB669102C0",
            {"CTS": "", "F_DT": self.target, "T_DT": self.target, "SHT_CD": "069500",
             "GB1": "0"}, action_body,
        ))
        start = datetime.fromisoformat(f"{session}T07:30:00+00:00")
        epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
        start_us = (start - epoch) // timedelta(microseconds=1)
        self.receipt = {
            "schema": "kis-daily-shared-observation-v1", "session": session,
            "release_commit": RELEASE, "entitlement_sha256": digest(ENTITLEMENT.encode()),
            "calendar_sha256": digest((CALENDAR / "calendar.json").read_bytes()),
            "service_unit": f"lagrange-kis-daily-{RELEASE[:7]}.service",
            "boot_id": "b" * 32, "invocation_id": f"{index + 1:032x}", "start_us": start_us,
            "precheck_us": start_us + 6_999_000, "raw_us": start_us + 300_000_000,
            "completed_us": start_us + 330_000_000, "batch_id": self.eod_id,
            "calendar_batch_id": self.calendar_id, "source_present": False,
            "reused_existing_source": False, "calendar_claim_preexisting": False,
            "action_supply": True,
        }
        self.seal()

    def batch(self, provider, identity, retrieved_at):
        return {
            "batch_id": identity, "provider": provider, "market": "kr", "date": self.session,
            "retrieved_at": retrieved_at, "mode": "credentialed", "entitlement_reference": ENTITLEMENT,
            "files": [],
        }

    def seal(self, *, metadata_mismatch=False, extra_manifest_line=False):
        for batch, directory in ((self.eod, self.eod_dir), (self.calendar, self.calendar_dir)):
            scope = f"provider={batch['provider']}/market=kr"
            manifest = wire(batch) + b"\n"
            if batch is self.eod and extra_manifest_line:
                manifest *= 2
            self.members[f"raw/manifests/{scope}/manifest.jsonl"] = manifest
            metadata = copy.deepcopy(batch)
            if batch is self.eod and metadata_mismatch:
                metadata["files"].reverse()
            self.members[f"{directory}/batch.json"] = json.dumps(metadata, indent=2).encode()
        for relative, body in self.members.items():
            path = self.directory / relative
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            path.write_bytes(body)
            path.chmod(0o600)
        self.receipt["files"] = {relative: digest(body) for relative, body in self.members.items()}
        self.repin_receipt()

    def repin_receipt(self):
        encoded = wire(self.receipt)
        path = self.directory / "receipt.json"
        path.write_bytes(encoded)
        path.chmod(0o600)
        self.pin = digest(encoded)

    def replace_body(self, directory, batch, filename, transform):
        path = f"{directory}/{filename}"
        body = json.loads(self.members[path])
        transform(body)
        encoded = wire(body)
        self.members[path] = encoded
        entry = next(entry for entry in batch["files"] if entry["file_name"] == filename)
        entry.update(content_hash=digest(encoded), size_bytes=len(encoded))
        return entry

    def reidentify_eod(self, identity):
        previous = self.eod_dir
        self.eod_id = identity
        self.eod_dir = f"raw/provider=kis/market=kr/date={self.session}/batch={identity}"
        self.receipt["batch_id"] = identity
        self.eod["batch_id"] = identity
        for path in list(self.members):
            if path.startswith(previous + "/"):
                (self.directory / path).unlink()
                self.members[path.replace(previous, self.eod_dir)] = self.members.pop(path)
        (self.directory / previous).rmdir()
        self.seal()


class VerifyObservationsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.observations = [Observation(self.root, session, idx) for idx, session in enumerate(SESSIONS)]

    def invoke(self, observations=None, *, anchor=SESSIONS[0], calendar=None, calendar_pin=None):
        if observations is None:
            observations = self.observations
        args = [
            sys.executable, "-I", "-B", str(SCRIPT), "--release-commit", RELEASE,
            "--entitlement-sha256", digest(ENTITLEMENT.encode()), "--calendar-dir", str(calendar or CALENDAR),
            "--calendar-sha256", calendar_pin or digest((CALENDAR / "calendar.json").read_bytes()),
            "--start-session", anchor,
        ]
        for observation in observations:
            args.extend(["--observation", str(observation.directory), observation.pin])
        return subprocess.run(args, capture_output=True, text=True, timeout=10, check=False)

    def assert_rejected(self, result, code):
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, f"KIS_DAILY_OBSERVATIONS: FAILED {code}\n")
        self.assertNotIn(SENTINEL, result.stderr)
        self.assertNotIn(ENTITLEMENT, result.stderr)

    def test_pending_partial_and_four_verified_across_weekend(self):
        for count, state in enumerate(("PENDING", "PARTIAL", "PARTIAL", "PARTIAL", "VERIFIED")):
            with self.subTest(count=count):
                result = self.invoke(self.observations[:count])
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, "")
                self.assertNotIn(SENTINEL, result.stdout)
                self.assertNotIn(ENTITLEMENT, result.stdout)
                summary = json.loads(result.stdout)
                self.assertEqual(summary["status"], state)
                self.assertEqual(summary["required_count"], 4)
                self.assertEqual(summary["verified_count"], count)
                self.assertEqual(summary["scheduled_sessions"], list(SESSIONS))
                self.assertEqual(summary["verified_sessions"], list(SESSIONS[:count]))

    def test_rejects_unscheduled_or_nonconsecutive_days(self):
        self.assert_rejected(self.invoke([self.observations[0], self.observations[2]]), "UNEXPECTED_SESSION")
        self.assert_rejected(self.invoke([], anchor="2026-08-22"), "CALENDAR_COHORT_NOT_COVERED")
        self.assert_rejected(self.invoke([], anchor="2026-08-26"), "CALENDAR_COHORT_NOT_COVERED")

    def test_rejects_replayed_receipt_invocation_and_cross_provider_batch(self):
        first, second, *_ = self.observations
        self.assert_rejected(self.invoke([first, first]), "REPLAYED_RECEIPT")
        original = second.receipt["invocation_id"]
        second.receipt["invocation_id"] = first.receipt["invocation_id"]
        second.repin_receipt()
        self.assert_rejected(self.invoke(), "REPLAYED_INVOCATION")
        second.receipt["invocation_id"] = original
        second.reidentify_eod(first.calendar_id)
        self.assert_rejected(self.invoke(), "REPLAYED_BATCH")

    def test_rejects_mixed_release_entitlement_calendar_and_capture_mode(self):
        for key in ("release_commit", "entitlement_sha256", "calendar_sha256"):
            with self.subTest(key=key):
                day = self.observations[1]
                original = day.receipt[key]
                day.receipt[key] = "c" * len(original)
                day.repin_receipt()
                self.assert_rejected(self.invoke(), "COHORT_PIN_MISMATCH")
                day.receipt[key] = original
                day.repin_receipt()
        day.receipt["action_supply"] = False
        day.repin_receipt()
        self.assert_rejected(self.invoke(), "MIXED_CAPTURE_MODE")

    def test_rejects_wrong_pins_and_validates_scheduler_manifest(self):
        self.assert_rejected(self.invoke(calendar_pin="sha256:" + "b" * 64), "CALENDAR_PIN_MISMATCH")
        day = self.observations[0]
        pin = day.pin
        day.pin = "sha256:" + "b" * 64
        self.assert_rejected(self.invoke(), "RECEIPT_PIN_MISMATCH")
        day.pin = pin
        local = self.root / "calendar"
        local.mkdir()
        for item in CALENDAR.iterdir():
            (local / item.name).write_bytes(item.read_bytes())
        (local / "manifest.json").write_text("{}")
        self.assert_rejected(self.invoke(calendar=local), "CALENDAR_MANIFEST_MISMATCH")

    def test_rejects_tampered_and_missing_original(self):
        day = self.observations[0]
        path = day.directory / day.calendar_path
        path.write_bytes(b"tampered")
        self.assert_rejected(self.invoke(), "BUNDLE_MEMBER_PIN_MISMATCH")
        path.unlink()
        self.assert_rejected(self.invoke(), "MISSING_BUNDLE_MEMBER")

    def test_rejects_unpinned_material_and_symlink(self):
        day = self.observations[0]
        unrelated = day.directory / "unrelated"
        unrelated.write_text(SENTINEL)
        self.assert_rejected(self.invoke(), "UNEXPECTED_BUNDLE_MEMBER")
        unrelated.unlink()
        path = day.directory / day.calendar_path
        backup = self.root / "original"
        path.rename(backup)
        path.symlink_to(backup)
        self.assert_rejected(self.invoke(), "INVALID_EVIDENCE")

    def test_rejects_insecure_bundle_root(self):
        self.observations[0].directory.chmod(0o755)
        self.assert_rejected(self.invoke(), "BUNDLE_DIRECTORY_NOT_PRIVATE")

    def test_rejects_inconsistent_batch_metadata_and_manifest_line(self):
        day = self.observations[0]
        day.seal(metadata_mismatch=True)
        self.assert_rejected(self.invoke(), "BATCH_METADATA_MISMATCH")
        day.seal(extra_manifest_line=True)
        self.assert_rejected(self.invoke(), "INVALID_MANIFEST_EXCERPT")

    def test_rejects_nonfresh_or_outside_invocation_time(self):
        day = self.observations[0]
        for key in ("source_present", "reused_existing_source", "calendar_claim_preexisting"):
            day.receipt[key] = True
            day.repin_receipt()
            self.assert_rejected(self.invoke(), "CAPTURE_NOT_FRESH")
            day.receipt[key] = False
        day.repin_receipt()
        day.eod["retrieved_at"] = f"{day.session}T07:30:05Z"
        day.seal()
        self.assert_rejected(self.invoke(), "BATCH_OUTSIDE_EXECUTION")
        day.receipt["start_us"] += 60_000_001
        day.receipt["precheck_us"] += 60_000_001
        day.repin_receipt()
        self.assert_rejected(self.invoke(), "INVALID_EXECUTION_TIMELINE")

    def test_rejects_repin_of_wrong_requested_etf(self):
        day = self.observations[0]
        entry = next(entry for entry in day.eod["files"] if entry["kind"] == "bars")
        entry["request"]["query"] = [
            (key, "000020" if key == "FID_INPUT_ISCD" else value)
            for key, value in entry["request"]["query"]
        ]
        day.seal()
        self.assert_rejected(self.invoke(), "REQUEST_CONTRACT_MISMATCH")

    def test_rejects_repin_of_missing_target_bar_or_wrong_reference(self):
        day = self.observations[0]
        day.replace_body(day.eod_dir, day.eod, "daily-bars-069500-page-01.json",
                         lambda body: body["output2"][0].update(stck_bsop_date="20260819"))
        day.seal()
        self.assert_rejected(self.invoke(), "TARGET_DAILY_BAR_MISSING")
        day.replace_body(day.eod_dir, day.eod, "daily-bars-069500-page-01.json",
                         lambda body: body["output2"][0].update(stck_bsop_date=day.target))
        day.replace_body(day.eod_dir, day.eod, "reference-069500-page-01.json",
                         lambda body: body["output"].update(stck_shrn_iscd="000020"))
        day.seal()
        self.assert_rejected(self.invoke(), "REFERENCE_IDENTITY_MISMATCH")

    def test_rejects_closed_kis_calendar_and_unlinked_copy(self):
        day = self.observations[0]
        original = day.replace_body(day.calendar_dir, day.calendar, day.calendar_name,
                                    lambda body: body["output"][0].update(opnd_yn="N"))
        copy_entry = next(entry for entry in day.eod["files"] if entry["kind"] == "calendar")
        day.seal()
        self.assert_rejected(self.invoke(), "CALENDAR_COPY_PROVENANCE_MISMATCH")
        copy_entry.update(content_hash=original["content_hash"], size_bytes=original["size_bytes"])
        copy_entry["copied_from"]["content_hash"] = original["content_hash"]
        day.seal()
        self.assert_rejected(self.invoke(), "KIS_TARGET_NOT_OPEN")


if __name__ == "__main__":
    unittest.main()

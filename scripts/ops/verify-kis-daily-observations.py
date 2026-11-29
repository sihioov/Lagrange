#!/usr/bin/env python3
"""Verify a four-session cohort of private KIS Daily Raw capture evidence offline."""

import argparse
from contextlib import contextmanager
from datetime import datetime, time, timedelta, timezone
import importlib.util
import json
from math import isfinite
import os
from pathlib import Path
import re
import stat
import sys
import uuid


# Load the repository validators without installing packages or writing bytecode.
sys.dont_write_bytecode = True
OPS = Path(__file__).resolve().parent


def ops_helper(name, filename):
    spec = importlib.util.spec_from_file_location(name, OPS / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


raw = ops_helper("kis_calendar_coverage", "kis-calendar-coverage.py")
xkrx = ops_helper("xkrx_calendar_bootstrap", "xkrx-calendar-bootstrap.py")

SCHEMA = "kis-daily-shared-observation-v1"
RECEIPT_FIELDS = {
    "schema", "session", "release_commit", "entitlement_sha256", "calendar_sha256", "service_unit",
    "boot_id", "invocation_id", "start_us", "precheck_us", "raw_us", "completed_us",
    "batch_id", "calendar_batch_id", "source_present", "reused_existing_source",
    "calendar_claim_preexisting", "action_supply", "files",
}
BATCH_FIELDS = {"batch_id", "provider", "market", "date", "retrieved_at", "mode",
                "entitlement_reference", "files"}
FILE_FIELDS = {"kind", "file_name", "content_hash", "size_bytes", "request"}
ETF11 = frozenset({
    "069500", "102110", "114260", "132030", "133690", "143850", "148070", "153130",
    "192090", "195930", "229200",
})
PRICE_REQUESTS = {
    "bars": ("daily-bars", "inquire-daily-itemchartprice", "FHKST03010100"),
    "reference": ("reference", "inquire-price", "FHKST01010100"),
}
CALENDAR_LEAF = "calendar-page-01.json"
QUOTATIONS = "/uapi/domestic-stock/v1/quotations/"
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
SESSION_COUNT = 4


class VerificationError(Exception):
    pass


def require(condition, code):
    if not condition:
        raise VerificationError(code)


def exact_record(record, fields, code):
    require(isinstance(record, dict) and record.keys() == fields, code)
    return record


def exact_hex(value, size):
    return (isinstance(value, str) and re.fullmatch(f"[0-9a-f]{{{size}}}", value)
            and value != "0" * size)


def is_hash(value):
    return isinstance(value, str) and value.startswith("sha256:") and exact_hex(value[7:], 64)


def batch_id(value):
    require(isinstance(value, str) and len(value) == 36, "INVALID_BATCH_ID")
    parsed = uuid.UUID(value)
    require(parsed.int and str(parsed) == value, "INVALID_BATCH_ID")
    return value


@contextmanager
def open_directory(value, *, private=False):
    path = Path(value)
    require(path.is_absolute() and len(path.parts) > 1 and str(path) == value
            and path.anchor == "/", "INVALID_DIRECTORY")
    root_fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        with raw.open_at(root_fd, path.parts[1:], directory=True) as fd:
            info = os.fstat(fd)
            if private:
                require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700,
                        "BUNDLE_DIRECTORY_NOT_PRIVATE")
            yield fd
    finally:
        os.close(root_fd)


def directory_members(fd, parts, expected):
    with raw.open_at(fd, parts, directory=True) as directory_fd:
        with os.scandir(directory_fd) as directory:
            names = set()
            for entry in directory:
                require(entry.name in expected, "UNEXPECTED_BUNDLE_MEMBER")
                names.add(entry.name)
    require(names == expected, "MISSING_BUNDLE_MEMBER")


def verify_tree(bundle_fd, paths):
    # Refuse unrelated material in the private handoff along with unpinned files.
    directories = {(): {"receipt.json"}}
    for name in paths:
        parts = tuple(name.split("/"))
        for index, part in enumerate(parts):
            directories.setdefault(parts[:index], set()).add(part)
    for parts, expected in directories.items():
        directory_members(bundle_fd, parts, expected)


def scheduled_sessions(directory, pinned_sha, anchor):
    with open_directory(directory) as fd:
        artifact_bytes = raw.read_at(fd, (xkrx.ARTIFACT_NAME,), 16 * 1024 * 1024)
        require(raw.digest(artifact_bytes) == pinned_sha, "CALENDAR_PIN_MISMATCH")
        manifest = raw.decode(raw.read_at(fd, (xkrx.MANIFEST_NAME,), 64 * 1024))
        override_bytes = raw.read_at(fd, (xkrx.OVERRIDE_LEDGER_NAME,), 64 * 1024)
    require(override_bytes == xkrx.override_ledger_bytes(), "CALENDAR_OVERRIDE_MISMATCH")
    artifact = raw.decode(artifact_bytes)
    start = raw.iso_date(artifact["range"]["start"])
    end = raw.iso_date(artifact["range"]["end"])
    xkrx.validate_artifact(artifact, start, end)
    require(manifest == xkrx.build_manifest(artifact, artifact_bytes), "CALENDAR_MANIFEST_MISMATCH")
    sessions = [entry["date"] for entry in artifact["sessions"] if entry["date"] >= anchor]
    require(len(sessions) >= SESSION_COUNT and sessions[0] == anchor, "CALENDAR_COHORT_NOT_COVERED")
    return sessions[:SESSION_COUNT]


def validate_receipt(receipt, session, release, entitlement, calendar_sha, now):
    exact_record(receipt, RECEIPT_FIELDS, "INVALID_RECEIPT_SCHEMA")
    require(receipt["schema"] == SCHEMA, "INVALID_RECEIPT_SCHEMA")
    require(receipt["session"] == session, "UNEXPECTED_SESSION")
    require(receipt["release_commit"] == release and receipt["entitlement_sha256"] == entitlement
            and receipt["calendar_sha256"] == calendar_sha, "COHORT_PIN_MISMATCH")
    require(receipt["service_unit"] == f"lagrange-kis-daily-{release[:7]}.service"
            and exact_hex(receipt["boot_id"], 32) and exact_hex(receipt["invocation_id"], 32),
            "INVALID_EXECUTION_IDENTITY")
    require(receipt["source_present"] is False and receipt["reused_existing_source"] is False
            and receipt["calendar_claim_preexisting"] is False
            and type(receipt["action_supply"]) is bool, "CAPTURE_NOT_FRESH")
    clock = [receipt[field] for field in ("start_us", "precheck_us", "raw_us", "completed_us")]
    require(all(type(value) is int and value > 0 for value in clock)
            and clock == sorted(clock) and clock[0] < clock[-1],
            "INVALID_EXECUTION_TIMELINE")
    start, precheck, raw_commit, completed = [
        (EPOCH + timedelta(microseconds=value)).astimezone(raw.KST) for value in clock
    ]
    require(time(16, 30) <= start.time() <= time(16, 31)
            and start.date().isoformat() == completed.date().isoformat() == session
            and completed <= now, "INVALID_EXECUTION_TIMELINE")
    return precheck, raw_commit


def batch_paths(provider, session, identity):
    scope = f"provider={provider}/market=kr"
    return f"raw/{scope}/date={session}/batch={identity}", f"raw/manifests/{scope}/manifest.jsonl"


def read_pinned(bundle_fd, files, path, limit):
    wire = raw.read_at(bundle_fd, path.split("/"), limit)
    require(raw.digest(wire) == files[path], "BUNDLE_MEMBER_PIN_MISMATCH")
    return wire


def load_batch(bundle_fd, pins, provider, session, identity, entitlement, precheck, raw_commit):
    directory, manifest_path = batch_paths(provider, session, identity)
    manifest = read_pinned(bundle_fd, pins, manifest_path, raw.BATCH_LIMIT + 1)
    require(manifest.endswith(b"\n") and manifest.count(b"\n") == 1, "INVALID_MANIFEST_EXCERPT")
    record = exact_record(raw.decode(manifest), BATCH_FIELDS, "INVALID_MANIFEST_RECORD")
    metadata = read_pinned(bundle_fd, pins, f"{directory}/batch.json", raw.BATCH_LIMIT)
    require(raw.metadata_fingerprint(raw.decode(metadata)) == raw.metadata_fingerprint(record),
            "BATCH_METADATA_MISMATCH")
    require(record["provider"] == provider and record["market"] == "kr"
            and record["date"] == session and record["batch_id"] == identity
            and record["mode"] == "credentialed", "INVALID_BATCH_IDENTITY")
    reference = record["entitlement_reference"]
    require(isinstance(reference, str) and reference.strip()
            and raw.digest(reference.encode("utf-8")) == entitlement, "BATCH_ENTITLEMENT_MISMATCH")
    timestamp = record["retrieved_at"]
    require(isinstance(timestamp, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", timestamp
    ), "INVALID_BATCH_RETRIEVAL")
    retrieved = datetime.fromisoformat(timestamp[:-1] + "+00:00")
    # Raw serializes whole seconds; the journal records UTC microseconds.
    require(precheck.replace(microsecond=0) <= retrieved <= raw_commit, "BATCH_OUTSIDE_EXECUTION")
    return record, retrieved


def file_entries(batch):
    entries = batch["files"]
    require(isinstance(entries, list) and 0 < len(entries) <= 11 * 7 * 10 + 23,
            "INVALID_BATCH_FILES")
    indexed = {}
    for entry in entries:
        require(isinstance(entry, dict) and FILE_FIELDS <= entry.keys()
                and entry.keys() <= FILE_FIELDS | {"copied_from", "response_continuation"},
                "INVALID_FILE_METADATA")
        name = entry["file_name"]
        require(raw.safe_leaf(name) and name != "batch.json" and name not in indexed
                and is_hash(entry["content_hash"]) and type(entry["size_bytes"]) is int
                and entry["size_bytes"] > 0, "INVALID_FILE_METADATA")
        marker = entry.get("response_continuation")
        require(marker is None or isinstance(marker, str) and re.fullmatch(r"[A-Za-z0-9]{0,8}", marker),
                "INVALID_FILE_METADATA")
        indexed[name] = entry
    return indexed


def validate_request(entry, endpoint, tr_id, query):
    request = exact_record(entry["request"], {"endpoint", "mode", "query", "headers"},
                           "INVALID_REQUEST_METADATA")
    require(request["endpoint"] == endpoint and request["mode"] == "credentialed"
            and raw.exact_pairs(request["query"]) == query
            and raw.exact_pairs(request["headers"]) == dict(raw.HEADERS, tr_id=tr_id),
            "REQUEST_CONTRACT_MISMATCH")


def read_provider_body(bundle_fd, pins, directory, entry):
    path = f"{directory}/{entry['file_name']}"
    body = read_pinned(bundle_fd, pins, path, raw.BODY_LIMIT)
    require(len(body) == entry["size_bytes"] and pins[path] == entry["content_hash"],
            "RAW_FILE_METADATA_MISMATCH")
    document = raw.decode(body)
    require(isinstance(document, dict) and document.get("rt_cd") == "0", "INVALID_PROVIDER_BODY")
    return document


def valid_price_number(value):
    if type(value) in (int, float):
        return isfinite(value)
    return (isinstance(value, str) and len(value) <= 128
            and re.fullmatch(r"-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?", value)
            and isfinite(float(value)))


def validate_bar(document, symbol, session):
    summary, rows = document.get("output1"), document.get("output2")
    require(isinstance(summary, dict) and summary.get("stck_shrn_iscd", symbol) == symbol
            and isinstance(rows, list) and 0 < len(rows) <= 100, "INVALID_DAILY_BAR")
    observed = set()
    for row in rows:
        require(isinstance(row, dict), "INVALID_DAILY_BAR")
        value = row.get("stck_bsop_date")
        require(isinstance(value, str), "INVALID_DAILY_BAR")
        day = (raw.row_date(value) if len(value) == 8 else raw.iso_date(value)).isoformat()
        require(day not in observed, "DUPLICATE_DAILY_BAR")
        observed.add(day)
        fields = ["stck_oprc", "stck_hgpr", "stck_lwpr", "stck_clpr", "acml_vol"]
        if "acml_tr_pbmn" in row:
            fields.append("acml_tr_pbmn")
        require(all(valid_price_number(row.get(field)) for field in fields), "INVALID_DAILY_BAR")
    require(session in observed, "TARGET_DAILY_BAR_MISSING")


def validate_prices(bundle_fd, pins, directory, entries, session, prices):
    target = session.replace("-", "")
    for name, (kind, symbol, endpoint, tr_id) in prices.items():
        entry = entries[name]
        require(entry["kind"] == kind and "copied_from" not in entry, "PRICE_ORIGINAL_REQUIRED")
        query = {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": symbol}
        if kind == "bars":
            query.update(FID_INPUT_DATE_1=target, FID_INPUT_DATE_2=target,
                         FID_PERIOD_DIV_CODE="D", FID_ORG_ADJ_PRC="1")
        validate_request(entry, QUOTATIONS + endpoint, tr_id, query)
        body = read_provider_body(bundle_fd, pins, directory, entry)
        if kind == "bars":
            validate_bar(body, symbol, session)
        else:
            output = body.get("output")
            require(isinstance(output, dict) and output.get("stck_shrn_iscd") == symbol,
                    "REFERENCE_IDENTITY_MISMATCH")


def validate_calendar(bundle_fd, pins, directory, batch, original, copy, session):
    require(original["kind"] == "calendar" and "copied_from" not in original,
            "CALENDAR_ORIGINAL_REQUIRED")
    expected_copy = dict(original, copied_from={
        "provider": "kis-calendar", "market": "kr", "batch_id": batch["batch_id"],
        "file_name": CALENDAR_LEAF, "content_hash": original["content_hash"],
        "retrieved_at": batch["retrieved_at"],
    })
    require(copy == expected_copy, "CALENDAR_COPY_PROVENANCE_MISMATCH")
    validate_request(original, raw.ENDPOINT, "CTCA0903R", {
        "BASS_DT": session.replace("-", ""), "CTX_AREA_FK": "", "CTX_AREA_NK": "",
    })
    body = read_provider_body(bundle_fd, pins, directory, original)
    rows = body.get("output")
    if isinstance(rows, dict):
        rows = [rows]
    require(isinstance(rows, list) and 0 < len(rows) <= raw.MAX_DAYS, "INVALID_CALENDAR_BODY")
    days = {}
    for row in rows:
        require(isinstance(row, dict), "INVALID_CALENDAR_BODY")
        day = raw.row_date(row.get("bass_dt")).isoformat()
        opened = row.get("opnd_yn")
        require(day not in days and opened in ("Y", "N"), "INVALID_CALENDAR_BODY")
        days[day] = opened
    require(days.get(session) == "Y", "KIS_TARGET_NOT_OPEN")


def verify_bundle(bundle_dir, receipt_sha, session, release, entitlement, calendar_sha, now):
    with open_directory(bundle_dir, private=True) as fd:
        receipt_bytes = raw.read_at(fd, ("receipt.json",), 64 * 1024)
        require(raw.digest(receipt_bytes) == receipt_sha, "RECEIPT_PIN_MISMATCH")
        receipt = raw.decode(receipt_bytes)
        precheck, raw_commit = validate_receipt(receipt, session, release, entitlement, calendar_sha, now)
        eod_id, calendar_id = batch_id(receipt["batch_id"]), batch_id(receipt["calendar_batch_id"])
        require(eod_id != calendar_id, "REPLAYED_BATCH")
        prices = {
            f"{label}-{symbol}-page-01.json": (kind, symbol, endpoint, tr_id)
            for kind, (label, endpoint, tr_id) in PRICE_REQUESTS.items()
            for symbol in sorted(ETF11)
        }
        eod_directory, eod_manifest = batch_paths("kis", session, eod_id)
        calendar_directory, calendar_manifest = batch_paths("kis-calendar", session, calendar_id)
        expected = {
            eod_manifest, calendar_manifest, f"{eod_directory}/batch.json",
            f"{calendar_directory}/batch.json", f"{calendar_directory}/{CALENDAR_LEAF}",
            *(f"{eod_directory}/{name}" for name in prices),
        }
        pins = exact_record(receipt["files"], expected, "BUNDLE_MEMBER_SET_MISMATCH")
        require(all(is_hash(value) for value in pins.values()), "INVALID_MEMBER_PIN")
        verify_tree(fd, expected)
        eod, eod_time = load_batch(fd, pins, "kis", session, eod_id, entitlement, precheck, raw_commit)
        calendar, calendar_time = load_batch(fd, pins, "kis-calendar", session, calendar_id,
                                            entitlement, precheck, raw_commit)
        require(calendar_time <= eod_time, "INVALID_BATCH_ORDER")
        entries = file_entries(eod)
        originals = file_entries(calendar)
        require(set(originals) == {CALENDAR_LEAF}
                and set(prices) | {CALENDAR_LEAF} <= entries.keys()
                and all(entry["kind"] == "corporate_actions" for name, entry in entries.items()
                        if name not in prices and name != CALENDAR_LEAF),
                "ETF11_OR_CALENDAR_COVERAGE_MISMATCH")
        validate_prices(fd, pins, eod_directory, entries, session, prices)
        validate_calendar(fd, pins, calendar_directory, calendar, originals[CALENDAR_LEAF],
                          entries[CALENDAR_LEAF], session)
    return receipt


def verify(args):
    require(exact_hex(args.release_commit, 40) and is_hash(args.entitlement_sha256)
            and is_hash(args.calendar_sha256), "INVALID_COHORT_PIN")
    raw.iso_date(args.start_session)
    require(len(args.observation) <= SESSION_COUNT
            and all(is_hash(pin) for _, pin in args.observation), "INVALID_OBSERVATION_PINS")
    receipt_pins = {pin for _, pin in args.observation}
    require(len(receipt_pins) == len(args.observation), "REPLAYED_RECEIPT")

    sessions = scheduled_sessions(args.calendar_dir, args.calendar_sha256, args.start_session)
    now = datetime.now(timezone.utc)
    receipts = [
        verify_bundle(directory, pin, session, args.release_commit, args.entitlement_sha256,
                      args.calendar_sha256, now)
        for (directory, pin), session in zip(args.observation, sessions)
    ]
    invocations = {receipt["invocation_id"] for receipt in receipts}
    batches = {receipt[field] for receipt in receipts for field in ("batch_id", "calendar_batch_id")}
    require(len(invocations) == len(receipts), "REPLAYED_INVOCATION")
    require(len(batches) == 2 * len(receipts), "REPLAYED_BATCH")
    require(len({receipt["action_supply"] for receipt in receipts}) <= 1, "MIXED_CAPTURE_MODE")

    count = len(receipts)
    status = ("PENDING", "PARTIAL", "PARTIAL", "PARTIAL", "VERIFIED")[count]
    return {
        "schema": SCHEMA,
        "status": status,
        "scheduled_sessions": sessions,
        "verified_sessions": sessions[:count],
        "verified_count": count,
        "required_count": SESSION_COUNT,
        "release_commit": args.release_commit,
        "entitlement_sha256": args.entitlement_sha256,
        "calendar_sha256": args.calendar_sha256,
        "receipt_sha256": [pin for _, pin in args.observation],
        "evidence": "offline_etf11_raw_and_daily_execution",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--release-commit", required=True, help="Trusted capture release commit")
    parser.add_argument("--entitlement-sha256", required=True, help="Trusted entitlement reference hash")
    parser.add_argument("--calendar-dir", required=True, help="Absolute path to the scheduler calendar")
    parser.add_argument("--calendar-sha256", required=True, help="Trusted hash of calendar.json")
    parser.add_argument("--start-session", required=True, help="First expected XKRX session")
    parser.add_argument("--observation", nargs=2, action="append", default=[],
                        metavar=("BUNDLE_DIR", "RECEIPT_SHA256"),
                        help="Private directory and independent receipt pin, in session order")
    args = parser.parse_args(argv)
    try:
        summary = verify(args)
    except (VerificationError, raw.InventoryError) as error:
        print(f"KIS_DAILY_OBSERVATIONS: FAILED {error}", file=sys.stderr)
        return 1
    except (OSError, KeyError, TypeError, ValueError, ArithmeticError, RecursionError, xkrx.BootstrapError):
        print("KIS_DAILY_OBSERVATIONS: FAILED INVALID_EVIDENCE", file=sys.stderr)
        return 1
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

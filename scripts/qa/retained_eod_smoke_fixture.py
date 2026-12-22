"""Synthetic wire fixtures and publication assertions for the retained EOD smoke."""

import io
import json
import runpy
import tarfile
import tempfile
import uuid
from pathlib import Path, PurePosixPath
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[2]
PLAN = runpy.run_path(str(ROOT / "scripts/ops/lib/owner-beta-daily-wholeflow-fixture.py"))
SYMBOLS, ACTIONS = PLAN["SYMBOLS"], PLAN["ACTIONS"]
canonical, digest = PLAN["canonical"], PLAN["digest"]

TARGET = "2026-09-16"
GAP = "2026-09-15"
ENTITLEMENT = "fixture-only:synthetic-retained-eod-smoke"
CALENDAR_FILE = "calendar-page-01.json"
CALENDAR_VERSION = "kis-chk-holiday-v1:schema-1"
NORMALIZED = {"bars.json": "EOD", "reference.json": "REFERENCE",
              "calendar.json": "CALENDAR", "corporate-actions.json": "CORPORATE_ACTIONS"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def batch_id(provider, day=TARGET):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"retained-eod-smoke/{provider}/{day}"))


def canonical_id(provider, normalizer, source):
    return str(uuid.uuid5(uuid.NAMESPACE_URL,
                          f"provider={provider}\nnormalizer={normalizer}\nsource_batch={source}"))


EOD_ID = canonical_id("kis-normalized", "kis-wire-to-canonical-v2", batch_id("kis"))
CALENDAR_ID = canonical_id("kis-calendar-normalized", "kis-calendar-wire-to-canonical-v1",
                           batch_id("kis-calendar"))


def batch_path(entry):
    return (f"provider={entry['provider']}/market=kr/date={entry['date']}"
            f"/batch={entry['batch_id']}")


def manifest_path(provider):
    return f"manifests/provider={provider}/market=kr/manifest.jsonl"


def file_entry(kind, name, endpoint, tr_id, query, content):
    result = {
        "kind": kind,
        "file_name": name,
        "content_hash": digest(content),
        "size_bytes": len(content),
        "request": {
            "endpoint": f"/uapi/domestic-stock/v1/{endpoint}",
            "query": query,
            "headers": [["authorization", "[REDACTED]"], ["appkey", "[REDACTED]"],
                        ["appsecret", "[REDACTED]"], ["tr_id", tr_id], ["tr_cont", ""]],
            "mode": "credentialed",
        },
    }
    if kind == "corporate_actions":
        result["response_continuation"] = "E"
    return result, content


def write_batch(raw, provider, day, retrieved_at, files):
    entry = {"provider": provider, "market": "kr", "date": day, "batch_id": batch_id(provider, day),
             "retrieved_at": retrieved_at, "mode": "credentialed",
             "entitlement_reference": ENTITLEMENT, "files": [metadata for metadata, _ in files]}
    path = raw / batch_path(entry)
    path.mkdir(parents=True)
    for metadata, content in files:
        (path / metadata["file_name"]).write_bytes(content)
    record = canonical(entry)
    (path / "batch.json").write_bytes(record)
    manifest = raw / manifest_path(provider)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    (manifest.parent / "commit.lock").touch()
    with manifest.open("ab") as stream:
        stream.write(record + b"\n")
    return entry


def eod_files(day):
    compact = day.replace("-", "")
    for symbol in SYMBOLS:
        symbol_query = [["FID_COND_MRKT_DIV_CODE", "J"], ["FID_INPUT_ISCD", symbol]]
        yield file_entry(
            "bars", f"bars-{symbol}-page-01.json", "quotations/inquire-daily-itemchartprice",
            "FHKST03010100", symbol_query + [
                ["FID_INPUT_DATE_1", compact], ["FID_INPUT_DATE_2", compact],
                ["FID_PERIOD_DIV_CODE", "D"], ["FID_ORG_ADJ_PRC", "1"],
            ], canonical({"rt_cd": "0", "output1": {"stck_shrn_iscd": symbol,
                                                   "hts_kor_isnm": f"Synthetic {symbol}"},
                          "output2": [{"stck_bsop_date": compact,
                                       "stck_oprc": "100", "stck_hgpr": "102", "stck_lwpr": "99",
                                       "stck_clpr": "101", "acml_vol": "1300",
                                       "acml_tr_pbmn": "131300"}]}),
        )
        yield file_entry(
            "reference", f"reference-{symbol}-page-01.json", "quotations/inquire-price",
            "FHKST01010100", symbol_query,
            canonical({"rt_cd": "0", "output": {"stck_shrn_iscd": symbol}}),
        )
        for label, path, tr_id, extras in ACTIONS:
            rows = []
            # The fixture retains the date gap that global normalization would hit.
            if day == GAP and label == "dividend" and symbol == "069500":
                rows = [{"sht_cd": symbol, "record_date": compact, "divi_kind": "",
                         "face_val": "1000", "per_sto_divi_amt": "10", "divi_rate": "1",
                         "stk_divi_rate": "0", "divi_pay_dt": "", "stk_div_pay_dt": "",
                         "odd_pay_dt": "", "stk_kind": "주식", "high_divi_gb": ""}]
            yield file_entry(
                "corporate_actions", f"corporate-actions-{label}-{symbol}-page-01.json",
                f"ksdinfo/{path}", tr_id,
                [["CTS", ""], ["F_DT", compact], ["T_DT", compact], ["SHT_CD", symbol], *extras],
                canonical({"rt_cd": "0", "output1": rows}),
            )


def seed(raw):
    raw.mkdir()
    for day in (GAP, TARGET):
        compact = day.replace("-", "")
        calendar, body = file_entry(
            "calendar", CALENDAR_FILE, "quotations/chk-holiday", "CTCA0903R",
            [["BASS_DT", compact], ["CTX_AREA_FK", ""], ["CTX_AREA_NK", ""]],
            canonical({"rt_cd": "0", "output": [{"bass_dt": compact, "opnd_yn": "Y"}]}),
        )
        original = write_batch(raw, "kis-calendar", day, f"{day}T07:00:00Z", [(calendar, body)])
        copy = dict(calendar, copied_from={
            "provider": original["provider"], "market": "kr", "batch_id": original["batch_id"],
            "file_name": CALENDAR_FILE, "content_hash": calendar["content_hash"],
            "retrieved_at": original["retrieved_at"],
        })
        write_batch(raw, "kis", day, f"{day}T08:00:00Z", [*eod_files(day), (copy, body)])


class Member(NamedTuple):
    uid: int
    gid: int
    mode: int
    content: bytes | None


def read_archive(data):
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            require(not path.is_absolute() and ".." not in path.parts,
                    "unexpected Raw audit archive path")
            require(member.isdir() or member.isfile(), "unexpected Raw audit archive entry")
            name = path.as_posix()
            require(name not in files, "duplicate Raw audit archive entry")
            content = archive.extractfile(member).read() if member.isfile() else None
            files[name] = Member(member.uid, member.gid, member.mode, content)
    return files


def wire_tree(files):
    roots = tuple(f"{prefix}provider={provider}" for prefix in ("", "manifests/")
                  for provider in ("kis", "kis-calendar"))
    return {path: member for path, member in files.items()
            if path in roots or path.startswith(tuple(root + "/" for root in roots))}


def read_batch(files, provider, day, expected_id):
    lines = files[manifest_path(provider)].content.splitlines()
    rows = [json.loads(line) for line in lines]
    entry, = [row for row in rows if row["date"] == day]
    require(entry["batch_id"] == expected_id and entry["provider"] == provider
            and entry["market"] == "kr" and entry["mode"] == "credentialed"
            and entry["entitlement_reference"] == ENTITLEMENT, "manifest identity differs")
    prefix = batch_path(entry)
    require(json.loads(files[f"{prefix}/batch.json"].content) == entry, "batch metadata differs")
    contents = {}
    for metadata in entry["files"]:
        name = metadata["file_name"]
        content = files[f"{prefix}/{name}"].content
        require(name not in contents and digest(content) == metadata["content_hash"]
                and len(content) == metadata["size_bytes"], "committed file identity differs")
        contents[name] = content
    return entry, contents


def audit_wire(files):
    wire = wire_tree(files)
    require(all((file.uid, file.gid) == (10001, 10001) and file.mode & 0o022 == 0
                for file in wire.values()), "wire Raw owner or mode differs")
    for day in (GAP, TARGET):
        calendar, original = read_batch(wire, "kis-calendar", day, batch_id("kis-calendar", day))
        eod, payloads = read_batch(wire, "kis", day, batch_id("kis", day))
        copied_file, = [file for file in eod["files"] if file["kind"] == "calendar"]
        require(payloads[CALENDAR_FILE] == original[CALENDAR_FILE], "copied wire bytes differ")
        require(copied_file["request"] == calendar["files"][0]["request"]
                and copied_file["copied_from"]["batch_id"] == calendar["batch_id"]
                and copied_file["copied_from"]["retrieved_at"] == calendar["retrieved_at"],
                "copied wire lineage differs")
        counts = {kind: sum(file["kind"] == kind for file in eod["files"])
                  for kind in ("bars", "reference", "corporate_actions", "calendar")}
        require(counts == {"bars": 11, "reference": 11, "corporate_actions": 77, "calendar": 1}
                and len(payloads) == 100, "retained wire coverage differs")
        dividend = json.loads(payloads["corporate-actions-dividend-069500-page-01.json"])
        require(bool(dividend["output1"]) == (day == GAP), "earlier dividend fixture differs")


def audit_publication(files, evidence):
    calendar, original = read_batch(files, "kis-calendar-normalized", TARGET, CALENDAR_ID)
    eod, payloads = read_batch(files, "kis-normalized", TARGET, EOD_ID)
    for entry in (calendar, eod):
        require(len(files[manifest_path(entry["provider"])].content.splitlines()) == 1,
                "unexpected normalized manifest row")
    require(set(payloads) == set(NORMALIZED) and set(original) == {"calendar.json"}
            and payloads["calendar.json"] == original["calendar.json"],
            "normalized file set or copied calendar bytes differ")
    calendar_metadata, = [file for file in eod["files"] if file["kind"] == "calendar"]
    calendar_hash = digest(original["calendar.json"])
    require(calendar_metadata["copied_from"] == {
        "provider": calendar["provider"], "market": "kr", "batch_id": CALENDAR_ID,
        "file_name": "calendar.json", "content_hash": calendar_hash,
        "retrieved_at": f"{TARGET}T07:00:00Z",
    }, "canonical calendar copy reference differs")
    calendar_doc = json.loads(original["calendar.json"])
    lineage = calendar_doc["_lineage"]
    _, wire_calendar = read_batch(files, "kis-calendar", TARGET, batch_id("kis-calendar"))
    require(lineage["upstream_provider"] == "kis-calendar"
            and lineage["upstream_batch_id"] == batch_id("kis-calendar")
            and lineage["upstream_files"] == [{
                "kind": "calendar", "file_name": CALENDAR_FILE,
                "content_hash": digest(wire_calendar[CALENDAR_FILE]),
            }], "canonical calendar wire lineage differs")
    rows = evidence["batches"]
    eod_rows = [row for row in rows if row["source_batch_id"] == EOD_ID]
    calendar_rows = [row for row in rows if row["source_batch_id"] == CALENDAR_ID]
    require(len(rows) == 5 and len(eod_rows) == 4 and len(calendar_rows) == 1
            and {row["source_file_name"]: row["kind"] for row in eod_rows} == NORMALIZED,
            "database publication file set or earlier gap differs")
    for row in eod_rows:
        name = row["source_file_name"]
        at = f"{TARGET}T{'07' if name == 'calendar.json' else '08'}:00:00+00:00"
        require(row["batch_date"] == TARGET and row["fetch_mode"] == "credentialed"
                and row["storage_path"] == f"/data/raw/{batch_path(eod)}/{name}"
                and row["bytes_size"] == len(payloads[name])
                and row["content_sha256"] == digest(payloads[name]).removeprefix("sha256:")
                and row["retrieved_at"] == at, "database publication row differs")
    calendar_row, = calendar_rows
    require(calendar_row["batch_date"] == TARGET and calendar_row["fetch_mode"] == "credentialed"
            and calendar_row["kind"] == "CALENDAR"
            and calendar_row["source_file_name"] == "calendar.json"
            and calendar_row["storage_path"] == f"/data/raw/{batch_path(calendar)}/calendar.json"
            and calendar_row["bytes_size"] == len(original["calendar.json"])
            and calendar_row["content_sha256"] == calendar_hash.removeprefix("sha256:")
            and calendar_row["retrieved_at"] == f"{TARGET}T07:00:00+00:00",
            "database calendar publication row differs")
    expected_calendar = {
        "exchange": "KRX", "session_date": TARGET, "session_type": "TRADING",
        "timezone": "Asia/Seoul", "source": "kis", "source_version": CALENDAR_VERSION,
        "content_sha256": calendar_hash.removeprefix("sha256:"), "source_batch_id": CALENDAR_ID,
        "retrieved_at": f"{TARGET}T07:00:00+00:00",
    }
    for table in ("history", "projection"):
        row, = evidence[table]
        require(all(row[key] == value for key, value in expected_calendar.items()),
                f"database calendar {table} lineage differs")


def self_test():
    with tempfile.TemporaryDirectory(prefix="retained-eod-fixture-") as temp:
        raw = Path(temp) / "raw"
        seed(raw)
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as archive:
            def owned(member):
                member.uid = member.gid = 10001
                member.mode = 0o750 if member.isdir() else 0o440
                return member
            archive.add(raw, arcname=".", filter=owned)
        files = read_archive(buffer.getvalue())
        audit_wire(files)
        entry, _ = read_batch(files, "kis", TARGET, batch_id("kis"))
        name = f"{batch_path(entry)}/{CALENDAR_FILE}"
        files[name] = files[name]._replace(content=b"changed")
        try:
            audit_wire(files)
        except RuntimeError as error:
            require(str(error) == "committed file identity differs", "tamper reason differs")
        else:
            raise RuntimeError("wire audit accepted a changed copied calendar")
    print("RETAINED_EOD_SMOKE: fixture self-test PASS")

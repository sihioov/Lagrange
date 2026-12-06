#!/usr/bin/env python3
"""Prepare a synthetic ETF11 historical base and its pins for a benchmark build."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import uuid


MARKET_DATA = Path("crates/market-data/src")
REGISTRY = Path("configs/evidence/kis-historical-price-only-v3-approved-artifacts.json")
CALENDAR = Path("data/calendars/xkrx/calendar.json")
FIXTURE_ID = "lagrange-daily-replay-benchmark-v3"


def canonical(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def fixture_bytes(label):
    return f"{FIXTURE_ID}:{label}".encode("ascii")


def source_identity(kind):
    return {
        "batch_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{FIXTURE_ID}:{kind}")),
        "batch_json_sha256": digest(fixture_bytes(f"{kind}:batch")),
        "manifest_line_sha256": digest(fixture_bytes(f"{kind}:manifest")),
    }


def synthetic_bars(record, calendar):
    sessions = [row["date"] for row in calendar["sessions"]
                if record["range_start"] <= row["date"] <= record["range_end"]]
    if (sessions != sorted(set(sessions)) or len(sessions) != record["session_count"]
            or sessions[0] != record["range_start"] or sessions[-1] != record["range_end"]):
        raise ValueError("Historical calendar does not match the V3 grid")
    bars = bytearray()
    for instrument_index, instrument in enumerate(record["instruments"]):
        for session_index, session in enumerate(sessions):
            price = 10_000 + 2_000 * instrument_index + session_index
            volume = 100_000 + 13 * session_index + 11 * instrument_index
            open_price, high, low, close = [str(price + spread) for spread in (0, 7, -3, 4)]
            row = {
                "instrument_id": instrument,
                "session_date": session,
                "raw_open": open_price,
                "raw_high": high,
                "raw_low": low,
                "raw_close": close,
                "raw_volume": volume,
                "raw_trading_value": str((price + 4) * volume),
                "adjusted_open": open_price,
                "adjusted_high": high,
                "adjusted_low": low,
                "adjusted_close": close,
            }
            bars.extend(canonical(row) + b"\n")
    return bytes(bars)


def synthetic_manifest(record):
    # V3 hashes the unsigned struct in declaration order, without a newline.
    manifest = {
        "schema_id": record["artifact_schema_id"],
        "schema_version": record["artifact_schema_version"],
        "contract": record["contract"],
        "materializer_version": record["materializer_version"],
        "candidate_content_sha256": record["candidate_content_sha256"],
        "audience": record["audience"],
        "vendor_snapshot": record["vendor_snapshot"],
        "strict_pit": record["strict_pit"],
        "capability": record["capability"],
        "materialization_status": record["materialization_status"],
        "registration_status": record["registration_status"],
        "publication_status": record["publication_status"],
        "range_start": record["range_start"],
        "range_end": record["range_end"],
        "instruments": record["instruments"],
        "instrument_count": record["instrument_count"],
        "session_count": record["session_count"],
        "row_count": record["bar_count"],
        "price_scale": 4,
        "factor_scale": 8,
        "price_source": record["price_source"],
        "action_source": record["action_source"],
        "bars": {
            "relative_path": record["bars_relative_path"],
            "schema_id": "historical-price-only-bars",
            "schema_version": 1,
            "sha256": record["bars_sha256"],
            "size_bytes": record["bars_size_bytes"],
            "row_count": record["bars_row_count"],
        },
    }
    manifest["manifest_sha256"] = digest(canonical(manifest))
    return manifest


def local_file(source_copy, relative):
    path = source_copy / relative
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError(f"Expected a private source file at {relative}")
    return path


def verify_paths(source_copy, historical_root):
    scratch = source_copy.parent
    if (not source_copy.is_absolute() or source_copy.resolve(strict=True) != source_copy
            or not source_copy.is_dir() or scratch != historical_root.parent
            or stat.S_IMODE(scratch.stat().st_mode) != 0o700
            or scratch.stat().st_uid != os.geteuid()
            or any((part / ".git").is_file() or (part / ".git/HEAD").is_file()
                   for part in (source_copy, *source_copy.parents))):
        raise ValueError("Use a disposable source copy and historical root under one private directory")
    if (source_copy == historical_root or historical_root.resolve() != historical_root
            or (historical_root.exists() and
                (not historical_root.is_dir() or any(historical_root.iterdir())))):
        raise ValueError("Historical root must be a separate new or empty directory")


def patched_source(source_copy, relative, expected, synthetic):
    path = local_file(source_copy, MARKET_DATA / relative)
    contents = path.read_text(encoding="utf-8")
    for old, new in zip(expected, synthetic, strict=True):
        if old not in contents or old == new:
            raise ValueError(f"Cannot substitute fixture pin in {relative}")
        contents = contents.replace(old, new)
    return path, contents


def prepare(source_copy, historical_root):
    verify_paths(source_copy, historical_root)
    registry_path = local_file(source_copy, REGISTRY)
    registry = json.loads(registry_path.read_bytes())
    approved, = registry["approved_artifacts"]
    record = dict(approved)
    calendar = json.loads(local_file(source_copy, CALENDAR).read_bytes())
    bars = synthetic_bars(record, calendar)
    # Provenance commitments are synthetic identifiers. Only the artifact and its
    # calendar grid are inputs to this benchmark, so no historical Raw is needed.
    price = source_identity("price")
    price.update(bars_sha256=digest(fixture_bytes("normalized-bars")),
                 capture_contract_commit=hashlib.sha1(fixture_bytes("capture-contract")).hexdigest())
    action = source_identity("action")
    action["cash_dividend_rows_sha256"] = digest(fixture_bytes("cash-rows"))
    record.update(
        price_source={**approved["price_source"], **price},
        action_source={**approved["action_source"], **action},
        candidate_content_sha256=digest(fixture_bytes("candidate") + bars),
        stage5_manifest_sha256=price["manifest_line_sha256"],
        action_manifest_sha256=action["manifest_line_sha256"],
        bars_sha256=digest(bars),
        bars_size_bytes=len(bars),
    )
    manifest = synthetic_manifest(record)
    record["artifact_manifest_sha256"] = manifest["manifest_sha256"]

    approval_pins = ("artifact_manifest_sha256", "candidate_content_sha256", "bars_sha256")
    source_pins = ("bars_sha256", "cash_dividend_rows_sha256")
    old_source = approved["price_source"] | approved["action_source"]
    new_source = price | action
    source_changes = [
        patched_source(source_copy, "historical_price_only_approval.rs",
                       [*(approved[key] for key in approval_pins),
                        *(old_source[key] for key in source_pins),
                        f"{approved['bars_size_bytes']:_}"],
                       [*(record[key] for key in approval_pins),
                        *(new_source[key] for key in source_pins),
                        f"{record['bars_size_bytes']:_}"]),
        patched_source(source_copy, "historical_price_only_v3_artifact.rs",
                       [old_source[key] for key in source_pins],
                       [new_source[key] for key in source_pins]),
        patched_source(source_copy, "range_to_canonical_v3_price.rs",
                       [approved["price_source"][key] for key in price if key != "bars_sha256"],
                       [value for key, value in price.items() if key != "bars_sha256"]),
        patched_source(source_copy, "range_to_canonical_v3.rs",
                       [approved["action_source"][key] for key in action if key != "cash_dividend_rows_sha256"],
                       [value for key, value in action.items() if key != "cash_dividend_rows_sha256"]),
    ]
    registry["approved_artifacts"] = [record]
    registry_bytes = canonical(registry) + b"\n"

    historical_root.mkdir(mode=0o700, exist_ok=True)
    historical_root.chmod(0o700)
    candidate = historical_root / record["candidate_content_sha256"].removeprefix("sha256:")
    candidate.mkdir(mode=0o700)
    for name, content in (("manifest.json", canonical(manifest) + b"\n"), ("bars.ndjson", bars)):
        path = candidate / name
        path.touch(mode=0o600, exist_ok=False)
        path.write_bytes(content)
    for path, contents in source_changes:
        path.write_text(contents, encoding="utf-8")
    registry_path.write_bytes(registry_bytes)
    return {**record, "approval_registry_sha256": digest(registry_bytes)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-copy", type=Path, required=True)
    parser.add_argument("--historical-root", type=Path, required=True)
    args = parser.parse_args()
    print(canonical(prepare(args.source_copy, args.historical_root)).decode("ascii"))


if __name__ == "__main__":
    main()

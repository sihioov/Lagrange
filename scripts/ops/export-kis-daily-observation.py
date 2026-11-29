#!/usr/bin/env python3
"""Export one completed regular KIS service invocation to a private staging directory."""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

sys.dont_write_bytecode = True


def module(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name("lib") / (name + ".py"))
    result = importlib.util.module_from_spec(spec)
    sys.modules[name] = result
    spec.loader.exec_module(result)
    return result


protected = module("owner-beta-paper-evidence")
policy = module("service-status-policy")
require, decode, digest = protected.require, protected.decode, protected.digest
SCHEMA = "kis-daily-shared-observation-v1"
ETF11 = {"069500", "102110", "229200", "143850", "133690", "195930", "192090",
         "148070", "114260", "153130", "132030"}
CALENDAR = "calendar-page-01.json"
PREFIX = "/uapi/domestic-stock/v1/"
ACTIONS = {
    "paidin-subscription": ("paidin-capin", "HHKDB669100C0", {"GB1": "1"}),
    "paidin-record": ("paidin-capin", "HHKDB669100C0", {"GB1": "2"}),
    "bonus": ("bonus-issue", "HHKDB669101C0", {}),
    "dividend": ("dividend", "HHKDB669102C0", {"GB1": "0", "HIGH_GB": ""}),
    "merger-split": ("merger-split", "HHKDB669104C0", {}),
    "reverse-split": ("rev-split", "HHKDB669105C0", {"MARKET_GB": "0"}),
    "capital-decrease": ("cap-dcrs", "HHKDB669106C0", {}),
}
MANIFEST_LIMIT, METADATA_LIMIT, WIRE_LIMIT = 8 << 20, 256 << 10, 128 << 10
JOURNAL_DRAIN_US = 30_000_000
CLOCK_ID = re.compile(r"[0-9a-f]{32}")


def us(value):
    return int(value.timestamp()) * 1_000_000 + value.microsecond


def run(*argv):
    result = subprocess.run(argv, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "TZ": "UTC"},
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            timeout=20, check=True)
    require(len(result.stdout) <= 8 << 20)
    return result.stdout


def show(unit, names):
    raw = run("/usr/bin/systemctl", "show", "--no-pager", "--property=" + ",".join(names), unit)
    pairs = [row.split("=", 1) for row in raw.decode("ascii").splitlines()]
    require(all(len(row) == 2 for row in pairs) and len(pairs) == len(names))
    values = dict(pairs)
    require(set(values) == set(names) and values["LoadState"] == "loaded"
            and values["FragmentPath"] == "/etc/systemd/system/" + unit
            and values["DropInPaths"] == "" and values["NeedDaemonReload"] == "no")
    return values


def timestamp(unit, interface, key):
    # D-Bus returns the original integer microseconds; systemctl's formatted
    # realtime timestamps discard precision on some systemd versions.
    path = "/org/freedesktop/systemd1/unit/" + unit.replace("-", "_2d").replace(".", "_2e")
    raw = run("/usr/bin/busctl", "--system", "get-property", "org.freedesktop.systemd1",
              path, "org.freedesktop.systemd1." + interface, key)
    require(re.fullmatch(rb"t [1-9][0-9]{0,18}\n", raw))
    return int(raw[2:])


def service_state(commit):
    base = "lagrange-kis-daily-" + commit[:7]
    timer, service = base + ".timer", base + ".service"
    release = "/opt/lagrange/releases/" + commit
    policy.validate_current_release("/opt/lagrange", release, commit)
    policy.validate_daily_unit_files("/etc/systemd/system", release, commit)
    systemd = Path("/etc/systemd/system")
    unit_file = protected.read_file(systemd/service, 64 << 10).decode("ascii")
    flags = policy.daily_runner_flags(unit_file, release + "/scripts/ops/kis-daily-production.sh")
    require("--raw-source" in flags)
    calendar_dirs = re.findall(r"^Environment=LAGRANGE_XKRX_CALENDAR_DIR=(/[^\s]+)$", unit_file, re.M)
    env_files = re.findall(r"^Environment=LAGRANGE_ENV_FILE=(/[^\s]+)$", unit_file, re.M)
    require(len(calendar_dirs) == len(env_files) == 1)
    timer_file = protected.read_file(systemd/timer, 64 << 10).decode("ascii").splitlines()
    for key, setting in (("OnCalendar", "*-*-* 16:30:00 Asia/Seoul"), ("Persistent", "true"),
                         ("AccuracySec", "1min"), ("RandomizedDelaySec", "0"), ("Unit", service)):
        require([x for x in timer_file if x.startswith(key + "=")] == [key + "=" + setting])
    common = ("LoadState", "ActiveState", "FragmentPath", "DropInPaths", "NeedDaemonReload")
    t = show(timer, (*common, "UnitFileState", "Unit"))
    s = show(service, (*common, "InvocationID", "Result", "ExecMainCode", "ExecMainStatus", "TriggeredBy"))
    require((t["ActiveState"], t["UnitFileState"], t["Unit"]) == ("active", "enabled", service))
    require((s["ActiveState"], s["Result"], s["ExecMainCode"], s["ExecMainStatus"], s["TriggeredBy"])
            == ("inactive", "success", "1", "0", timer))
    invocation = s["InvocationID"]
    require(CLOCK_ID.fullmatch(invocation) and int(invocation, 16))
    boot = uuid.UUID(Path("/proc/sys/kernel/random/boot_id").read_text().strip()).hex
    return dict(service_unit=service, invocation_id=invocation, boot_id=boot,
                action_supply="--action-supply" in flags, calendar_dir=calendar_dirs[0], env_file=env_files[0],
                start_us=timestamp(service, "Service", "ExecMainStartTimestamp"),
                exit_us=timestamp(service, "Service", "ExecMainExitTimestamp"),
                trigger_us=timestamp(timer, "Timer", "LastTriggerUSec"),
                trigger_mono=timestamp(timer, "Timer", "LastTriggerUSecMonotonic"))


def journal_rows(state):
    fields = ("_BOOT_ID", "_SYSTEMD_UNIT", "_SYSTEMD_INVOCATION_ID", "_UID", "_TRANSPORT", "MESSAGE")
    data = run("/usr/bin/journalctl", "--no-pager", "--quiet", "--output=json", "--lines=513",
               "--output-fields=" + ",".join(fields), "_BOOT_ID=" + state["boot_id"],
               "_SYSTEMD_INVOCATION_ID=" + state["invocation_id"], "_UID=0", "_TRANSPORT=stdout",
               "_SYSTEMD_UNIT=" + state["service_unit"])
    rows = data.splitlines()
    require(0 < len(rows) <= 512)
    return [decode(row, 65536, False) for row in rows]


def journal_evidence(session, commit, state, rows):
    due = us(dt.datetime.combine(dt.date.fromisoformat(session), dt.time(16, 30), protected.KST))
    require(due <= state["trigger_us"] <= state["start_us"] <= due + 60_000_000
            and state["start_us"] < state["exit_us"] < due + 27_000_000_000)
    matched = []
    messages = ["KIS_DAILY_TIMER_TRIGGER ", "KIS_DAILY_RAW_CHECK:", "KIS_DAILY_RAW_CHILD ",
                "EOD_RAW_COMMITTED ", "KIS_DAILY_CAPTURE_COMPLETED "]
    for row in rows:
        require((row["_SYSTEMD_UNIT"], row["_SYSTEMD_INVOCATION_ID"], row["_BOOT_ID"],
                 row["_UID"], row["_TRANSPORT"]) == (state["service_unit"], state["invocation_id"],
                 state["boot_id"], "0", "stdout"))
        message = row["MESSAGE"]
        if isinstance(message, str):
            for index, prefix in enumerate(messages):
                if message.startswith(prefix):
                    require(re.fullmatch(r"[1-9][0-9]{0,18}", row["__REALTIME_TIMESTAMP"]))
                    matched.append((index, int(row["__REALTIME_TIMESTAMP"]), message))
    require([m[0] for m in matched] == list(range(5)))
    times = [m[1] for m in matched]
    # Journal timestamps measure receipt of stdout. The final write may be
    # consumed after systemd reaps this exact successful invocation.
    require(times == sorted(times) and state["start_us"] <= times[0]
            and times[-1] <= state["exit_us"] + JOURNAL_DRAIN_US
            and times[-1] < due + 27_000_000_000)
    require(matched[0][2] == (f"KIS_DAILY_TIMER_TRIGGER revision={commit} realtime_us={state['trigger_us']} "
                             f"monotonic_us={state['trigger_mono']}"))
    require(matched[1][2] == f"KIS_DAILY_RAW_CHECK: date={session} source_present=no publication=false ready=false")
    require(matched[3][2] == f"EOD_RAW_COMMITTED date={session}")
    complete = re.fullmatch(f"KIS_DAILY_CAPTURE_COMPLETED date={session} action_supply={int(state['action_supply'])} "
                            r"calendar_sha256=(sha256:[0-9a-f]{64})", matched[4][2])
    require(complete and state["start_us"] < times[-1])
    raw = decode(matched[2][2][len(messages[2]):].encode("ascii"), 1024, False)
    protected.validate(raw, protected.SCHEMA["$defs"]["raw"])
    require(raw["target_date"] == session and raw["batch_id"] != raw["calendar_batch_id"]
            and raw["calendar_claim_preexisting"] is False and raw["reused_existing_source"] is False)
    if state["action_supply"]:
        # Only an actual successful execute outcome between Raw and wrapper
        # completion qualifies. Validate the durable claim separately at source.
        action = [r["MESSAGE"] for r in rows if isinstance(r["MESSAGE"], str)
                  and r["MESSAGE"].startswith("{") and times[3] <= int(r["__REALTIME_TIMESTAMP"]) <= times[4]]
        require(len(action) == 1)
    else:
        action = []
    return dict(schema=SCHEMA, session=session, release_commit=commit, source_present=False,
                precheck_us=times[1], raw_us=times[2], completed_us=times[4], calendar_sha256=complete[1],
                **{k: state[k] for k in ("service_unit", "boot_id", "invocation_id", "start_us", "action_supply")},
                **{k: v for k, v in raw.items() if k != "target_date"}), action


def pairs(value):
    require(isinstance(value, list) and all(isinstance(p, list) and len(p) == 2
            and all(isinstance(s, str) for s in p) for p in value))
    parsed = dict(value)
    require(len(parsed) == len(value))
    return parsed


def request_contract(f, day):
    kind, name = f["kind"], f["file_name"]
    page = 1
    if kind == "calendar":
        require(name == CALENDAR)
        endpoint, tr_id = "quotations/chk-holiday", "CTCA0903R"
        query = dict(BASS_DT=day, CTX_AREA_FK="", CTX_AREA_NK="")
    elif kind in ("bars", "reference"):
        m = re.fullmatch(r"(daily-bars|reference)-([0-9]{6})-page-01\.json", name)
        require(m and m[2] in ETF11 and m[1] == ("daily-bars" if kind == "bars" else "reference"))
        query = dict(FID_COND_MRKT_DIV_CODE="J", FID_INPUT_ISCD=m[2])
        if kind == "bars":
            endpoint, tr_id = "quotations/inquire-daily-itemchartprice", "FHKST03010100"
            query.update(FID_INPUT_DATE_1=day, FID_INPUT_DATE_2=day, FID_PERIOD_DIV_CODE="D", FID_ORG_ADJ_PRC="1")
        else:
            endpoint, tr_id = "quotations/inquire-price", "FHKST01010100"
    else:
        require(kind == "corporate_actions")
        m = re.fullmatch(r"corporate-actions-([a-z-]+)-([0-9]{6})-page-(0[1-9]|10)\.json", name)
        require(m and m[1] in ACTIONS and m[2] in ETF11)
        suffix, tr_id, extra = ACTIONS[m[1]]
        page = int(m[3])
        endpoint = "ksdinfo/" + suffix
        query = dict(CTS="", F_DT=day, T_DT=day, SHT_CD=m[2], **extra)
    request = f["request"]
    require(set(request) == {"endpoint", "query", "headers", "mode"} and request["mode"] == "credentialed"
            and request["endpoint"] == PREFIX + endpoint and pairs(request["query"]) == query
            and pairs(request["headers"]) == dict(authorization="[REDACTED]", appkey="[REDACTED]",
                                                  appsecret="[REDACTED]", tr_id=tr_id, tr_cont="N" if page > 1 else ""))


def wire_identity(f, body, day):
    require(len(body) == f["size_bytes"] and digest(body) == f["content_hash"])
    def invalid_constant(_):
        raise ValueError("invalid provider JSON")
    # Raw JSON may contain fractional numeric values. The event decoder's
    # integer-only rule belongs to evidence records.
    v = json.loads(body.decode("utf-8"), object_pairs_hook=protected.pairs, parse_constant=invalid_constant)
    require(v["rt_cd"] == "0")
    symbol = pairs(f["request"]["query"]).get("FID_INPUT_ISCD")
    if f["kind"] == "calendar":
        rows = v["output"] if isinstance(v["output"], list) else [v["output"]]
        require([r["opnd_yn"] for r in rows if r["bass_dt"] == day] == ["Y"])
    elif f["kind"] == "bars":
        require(isinstance(v["output1"], dict) and v["output1"].get("stck_shrn_iscd", symbol) == symbol
                and isinstance(v["output2"], list) and sum(r.get("stck_bsop_date") in
                    (day, f"{day[:4]}-{day[4:6]}-{day[6:]}") for r in v["output2"]) == 1)
    else:
        require(v["output"]["stck_shrn_iscd"] == symbol)


def originals(receipt, read):
    session = receipt["session"]
    day = session.replace("-", "")
    bundle = {}
    calendar, copied, calendar_wire = None, None, None
    for provider, id_key in (("kis-calendar", "calendar_batch_id"), ("kis", "batch_id")):
        bid = receipt[id_key]
        manifest = f"raw/manifests/provider={provider}/market=kr/manifest.jsonl"
        wire = read(manifest, MANIFEST_LIMIT)
        require(wire.endswith(b"\n") and wire.count(b"\n") <= 16_384)
        selected = []
        for line in wire[:-1].split(b"\n"):
            record = decode(line, METADATA_LIMIT, False)
            if record["batch_id"] == bid:
                selected.append((line, record))
        require(len(selected) == 1)
        line, batch = selected[0]
        base = f"raw/provider={provider}/market=kr/date={session}/batch={bid}/"
        meta = read(base + "batch.json", METADATA_LIMIT)
        require(decode(meta, METADATA_LIMIT, False) == batch)
        require(set(batch) == {"batch_id", "date", "mode", "retrieved_at", "files", "provider", "market", "entitlement_reference"}
                and (batch["provider"], batch["market"], batch["date"], batch["mode"]) == (provider, "kr", session, "credentialed")
                and digest(batch["entitlement_reference"].encode("utf-8")) == receipt["entitlement_sha256"])
        require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", batch["retrieved_at"]))
        retrieved = us(dt.datetime.fromisoformat(batch["retrieved_at"].replace("Z", "+00:00")))
        require(receipt["precheck_us"] // 1_000_000 * 1_000_000 <= retrieved <= receipt["raw_us"])
        bundle[manifest], bundle[base + "batch.json"] = line + b"\n", meta
        markers = {}
        for f in batch["files"]:
            require({"kind", "file_name", "size_bytes", "content_hash", "request"} <= set(f)
                    <= {"kind", "file_name", "size_bytes", "content_hash", "request", "response_continuation", "copied_from"})
            name = f["file_name"]
            require(name not in markers and type(f["size_bytes"]) is int and f["size_bytes"] > 0
                    and re.fullmatch(r"sha256:[0-9a-f]{64}", f["content_hash"])
                    and re.fullmatch(r"[A-Za-z0-9]{0,8}", f.get("response_continuation", "")))
            markers[name] = f.get("response_continuation", "")
            request_contract(f, day)
            if provider == "kis-calendar":
                require(f["kind"] == "calendar" and len(batch["files"]) == 1)
                calendar = f
                copied = dict(provider=provider, market="kr", batch_id=bid, retrieved_at=batch["retrieved_at"],
                              file_name=name, content_hash=f["content_hash"])
            elif f["kind"] == "calendar":
                require(copied and f == dict(calendar, copied_from=copied) and copied["retrieved_at"] <= batch["retrieved_at"])
                require(read(base + name, WIRE_LIMIT) == calendar_wire)
                continue
            require("copied_from" not in f)
            if f["kind"] != "corporate_actions":
                body = read(base + name, WIRE_LIMIT)
                wire_identity(f, body, day)
                bundle[base + name] = body
                if provider == "kis-calendar":
                    calendar_wire = body
        if provider == "kis":
            expected = {f"{kind}-{symbol}-page-01.json" for symbol in ETF11 for kind in ("daily-bars", "reference")}
            require(expected | {CALENDAR} <= markers.keys())
            for symbol in ETF11:
                for label in ACTIONS:
                    prefix = f"corporate-actions-{label}-{symbol}-page-"
                    # Every native class begins at 01. Each nonterminal M
                    # accounts for exactly one further page in the same chain.
                    previous = "M"
                    for page in range(1, 11):
                        name = f"{prefix}{page:02}.json"
                        require((previous == "M") == (name in markers))
                        previous = markers.get(name, "")
                    require(previous != "M")
    require(len(bundle) == 27)
    return bundle


def validate_outcome(data_root, uid, session, action):
    if action:
        result = protected.action_result({"data_root": str(data_root), "raw_owner_uid": uid}, action[0], session)
        require(result["outcome"] in ("ALREADY_COVERED", "VERIFIED_PRIOR_CAPTURE", "RAW_CAPTURE_INDEPENDENTLY_VERIFIED")
                and (result["batch_id"] is None) == (result["outcome"] == "ALREADY_COVERED"))
        if result["outcome"] == "ALREADY_COVERED":
            require(result["reserved_wire_gets"] == 0 and result["start"] is None and result["end"] is None)


def validate_calendar(wire, receipt):
    require(digest(wire) == receipt["calendar_sha256"])
    calendar = decode(wire, 16 << 20, False)
    require(calendar["exchange"] == "KRX" and calendar["timezone"] == "Asia/Seoul"
            and sum(s["date"] == receipt["session"] for s in calendar["sessions"]) == 1
            and all(s["date"] != receipt["session"] for s in calendar["non_sessions"]))


def validate_config(wire, data_root, entitlement_hash):
    # Literal dotenv contract validated by the wrapper. Extract just these two
    # nonsecret settings, never evaluate or forward the environment.
    lines = wire.splitlines()
    roots = [line.removeprefix(b"LAGRANGE_DATA_DIR=") for line in lines if line.startswith(b"LAGRANGE_DATA_DIR=")]
    rights = [line.removeprefix(b"RESEARCH_ENTITLEMENT_REFERENCE=") for line in lines
              if line.startswith(b"RESEARCH_ENTITLEMENT_REFERENCE=")]
    require(roots == [os.fsencode(data_root)] and len(rights) == 1 and rights[0] and digest(rights[0]) == entitlement_hash)


def publish(output, bundle):
    require(output.is_absolute() and output.name not in ("", ".", ".."))
    with protected.opened(output.parent, directory=True, exact=(0, 0, 0o700)) as parent:
        fcntl.flock(parent, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(not os.path.lexists(output))
        stage = Path(tempfile.mkdtemp(prefix=".kis-observation-", dir=output.parent))
        try:
            for name, body in bundle.items():
                dest = stage / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as stream:
                    stream.write(body)
                    stream.flush()
                    os.fsync(stream.fileno())
            for folder, _, _ in os.walk(stage, topdown=False):
                fd = os.open(folder, os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            os.rename(stage, output)
            os.fsync(parent)
        finally:
            if stage.exists():
                shutil.rmtree(stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True)
    parser.add_argument("--release-commit", required=True)
    parser.add_argument("--entitlement-sha256", required=True)
    parser.add_argument("--data-root", required=True, type=Path)
    parser.add_argument("--raw-owner-uid", type=int, choices=(10001, 10002), default=10001)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    require(os.geteuid() == 0 and args.data_root.is_absolute() and args.output.is_absolute())
    os.umask(0o077)
    require(re.fullmatch("[0-9a-f]{40}", args.release_commit) and re.fullmatch("sha256:[0-9a-f]{64}", args.entitlement_sha256)
            and dt.date.fromisoformat(args.session).isoformat() == args.session)
    state = service_state(args.release_commit)
    validate_config(protected.read_file(state["env_file"], 256 << 10), args.data_root, args.entitlement_sha256)
    receipt, action = journal_evidence(args.session, args.release_commit, state, journal_rows(state))
    validate_calendar(protected.read_file(Path(state["calendar_dir"]) / "calendar.json", 16 << 20), receipt)
    receipt["entitlement_sha256"] = args.entitlement_sha256
    owners = (0, args.raw_owner_uid)
    with contextlib.ExitStack() as locks:
        for provider in ("kis", "kis-calendar"):
            path = args.data_root / "raw/manifests" / ("provider=" + provider) / "market=kr/commit.lock"
            fd = locks.enter_context(protected.opened(path, owners=owners))
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        bundle = originals(receipt, lambda path, limit: protected.read_file(args.data_root/path, limit, owners=owners))
    validate_outcome(args.data_root, args.raw_owner_uid, args.session, action)
    require(state == service_state(args.release_commit))
    receipt["files"] = {name: digest(wire) for name, wire in bundle.items()}
    bundle["receipt.json"] = protected.canonical(receipt)
    publish(args.output, bundle)
    print("KIS_DAILY_OBSERVATION_EXPORTED receipt_sha256=" + digest(bundle["receipt.json"]))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError, OSError, subprocess.SubprocessError,
            protected.Rejected, policy.PolicyError):
        raise SystemExit("KIS_DAILY_OBSERVATION_REJECTED") from None

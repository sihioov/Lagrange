#!/usr/bin/env python3
"""Host-only drained-readers attestation validator for release-build-layout.sh."""

import calendar
import datetime
import hashlib
import json
import os
import re
import stat
import time


def pairs(items):
    value = {}
    for key, item in items:
        if key in value:
            raise ValueError("duplicate-json-key")
        value[key] = item
    return value


def reject_constant(value):
    raise ValueError("non-finite-json-number")


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def parse_time(value, label):
    if not isinstance(value, str):
        raise ValueError(label + "-type")
    match = re.fullmatch(
        r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})(?:\.([0-9]{1,9}))?Z",
        value,
    )
    if not match:
        raise ValueError(label + "-syntax")
    try:
        stamp = datetime.datetime.strptime(match.group(1), "%Y-%m-%dT%H:%M:%S")
    except ValueError as error:
        raise ValueError(label + "-syntax") from error
    fraction = (match.group(2) or "").ljust(9, "0")
    return calendar.timegm(stamp.timetuple()) * 1000000000 + int(fraction or "0")


def main():
    path = os.environ["RBL_DRAINED_ATTESTATION_PATH"]
    commit = os.environ["RBL_DRAINED_ATTESTATION_COMMIT"]
    if (not path.startswith("/") or path.startswith("//") or "\x00" in path or
            os.path.normpath(path) != path or os.path.realpath(path) != path):
        raise SystemExit("drained-readers-attestation-path-invalid")
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or set(commit) == {"0"}:
        raise SystemExit("drained-readers-attestation-commit-invalid")

    def read_private_file():
        before = os.lstat(path)
        if (stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode) or
                before.st_uid != os.geteuid() or stat.S_IMODE(before.st_mode) != 0o600):
            raise ValueError("drained-readers-attestation-file-unsafe")
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        try:
            opened = os.fstat(fd)
            if ((opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino) or
                    not stat.S_ISREG(opened.st_mode) or opened.st_uid != os.geteuid() or
                    stat.S_IMODE(opened.st_mode) != 0o600):
                raise ValueError("drained-readers-attestation-file-raced")
            with os.fdopen(fd, "rb", closefd=False) as handle:
                raw = handle.read(65536 + 1)
            after = os.fstat(fd)
            if len(raw) > 65536:
                raise ValueError("drained-readers-attestation-file-too-large")
            if ((before.st_size, before.st_mtime_ns, before.st_ctime_ns) !=
                    (after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
                raise ValueError("drained-readers-attestation-file-changed")
            return raw
        finally:
            os.close(fd)

    raw = read_private_file()
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs,
                           parse_constant=reject_constant)
    except (UnicodeError, json.JSONDecodeError, ValueError) as error:
        raise SystemExit("drained-readers-attestation-json-invalid") from error
    if raw != canonical(value):
        raise SystemExit("drained-readers-attestation-not-canonical")
    required = {"containers", "expires_at_utc", "format", "observed_at_utc",
                "project", "scope", "target_commit"}
    disabled_daily = isinstance(value, dict) and value.get("format") == \
        "lagrange-build-drained-readers-attestation-v2"
    if disabled_daily:
        required.add("disabled_daily")
    if not isinstance(value, dict) or set(value) != required:
        raise SystemExit("drained-readers-attestation-schema")
    if (value["format"] not in ("lagrange-build-drained-readers-attestation-v1",
                                "lagrange-build-drained-readers-attestation-v2") or
            value["scope"] != "image-build-only" or value["project"] != "lagrange-station" or
            value["target_commit"] != commit):
        raise SystemExit("drained-readers-attestation-binding")

    now_ns = time.time_ns()
    observed_ns = parse_time(value["observed_at_utc"], "drained-readers-observed")
    expires_ns = parse_time(value["expires_at_utc"], "drained-readers-expiry")
    if (observed_ns > now_ns or expires_ns <= now_ns or expires_ns <= observed_ns or
            expires_ns - observed_ns > 12 * 60 * 60 * 1000000000):
        raise SystemExit("drained-readers-attestation-expired")

    expected_names = sorted(("lagrange-station-owner-equity-v2-runner-1",
                             "lagrange-station-research-worker-1"))
    if disabled_daily:
        # This is an operator attestation, not a DB query or an activation grant.
        # The publisher must observe the exact installed release's daily control
        # OFF and zero running jobs, then bind that protected observation's hash.
        # The actual stopped container is checked at every build checkpoint below.
        daily = value["disabled_daily"]
        if (not isinstance(daily, dict) or set(daily) != {
                "enabled", "running_jobs", "activation_epoch", "owner_user_id",
                "policy_sha256", "source_release", "control_observation_sha256"} or
                daily["enabled"] is not False or type(daily["running_jobs"]) is not int or
                daily["running_jobs"] != 0 or type(daily["activation_epoch"]) is not int or
                not 0 <= daily["activation_epoch"] <= 2**63 - 1 or
                not isinstance(daily["owner_user_id"], str) or not re.fullmatch(
                    r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", daily["owner_user_id"]) or
                daily["owner_user_id"] == "00000000-0000-0000-0000-000000000000"):
            raise SystemExit("drained-readers-disabled-daily-invalid")
        for field, width in (("policy_sha256", 64), ("source_release", 40),
                             ("control_observation_sha256", 64)):
            if (not isinstance(daily[field], str) or not re.fullmatch(
                    r"[0-9a-f]{" + str(width) + r"}", daily[field]) or set(daily[field]) == {"0"}):
                raise SystemExit("drained-readers-disabled-daily-binding")
        expected_names = sorted(expected_names + ["lagrange-station-owner-beta-runner-1"])
    container_keys = {"container_id", "container_name", "dead", "exit_code",
                      "finished_at_utc", "health_status", "image_id", "oom_killed",
                      "paused", "restarting", "restart_count", "running",
                      "started_at_utc", "status"}
    containers = value["containers"]
    if not isinstance(containers, list) or [
            item.get("container_name") if isinstance(item, dict) else None
            for item in containers] != expected_names:
        raise SystemExit("drained-readers-attestation-container-names")
    for item in containers:
        if not isinstance(item, dict) or set(item) != container_keys:
            raise SystemExit("drained-readers-attestation-container-schema")
        name = item["container_name"]
        if (not re.fullmatch(r"[0-9a-f]{64}", item["container_id"]) or
                not re.fullmatch(r"sha256:[0-9a-f]{64}", item["image_id"]) or
                item["health_status"] not in ("healthy", "unhealthy", "starting", "absent") or
                type(item["restart_count"]) is not int or item["restart_count"] < 0 or
                type(item["exit_code"]) is not int or
                item["exit_code"] != (2 if name == "lagrange-station-research-worker-1" else 0) or
                item["status"] != "exited" or
                any(type(item[field]) is not bool or item[field] for field in
                    ("dead", "oom_killed", "paused", "restarting", "running"))):
            raise SystemExit("drained-readers-attestation-stopped-state")
        started_ns = parse_time(item["started_at_utc"], "drained-readers-started")
        finished_ns = parse_time(item["finished_at_utc"], "drained-readers-finished")
        if started_ns > finished_ns or finished_ns > observed_ns:
            raise SystemExit("drained-readers-attestation-lifecycle")

    binding = {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "fields": value}
    print(json.dumps(binding, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()

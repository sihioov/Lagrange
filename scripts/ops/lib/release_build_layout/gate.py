#!/usr/bin/env python3
"""Host-only build health and safety gate for release-build-layout.sh."""

import calendar
import datetime
import hashlib
import json
import os
import posixpath
import re
import runpy
import selectors
import stat
import subprocess
import tempfile
import time

drained_names = sorted((
    "lagrange-station-owner-equity-v2-runner-1",
    "lagrange-station-research-worker-1",
))
full_container_inventory = {
    "lagrange-station-postgres-1", "lagrange-station-reverse-proxy-1",
    "lagrange-station-api-server-1", "lagrange-station-web-1",
    "lagrange-station-research-worker-1", "lagrange-station-recommendation-runner-1",
    "lagrange-station-candidate-runner-1", "lagrange-station-owner-beta-runner-1",
    "lagrange-station-owner-equity-v2-runner-1", "lagrange-station-nt-backtest-worker-1-1",
    "lagrange-station-nt-backtest-worker-2-1",
}
docker_format = '{{.Id}}{{printf "\t"}}{{.State.Running}}{{printf "\t"}}{{.State.Restarting}}{{printf "\t"}}{{.State.OOMKilled}}{{printf "\t"}}{{if .State.Health}}{{.State.Health.Status}}{{else}}absent{{end}}{{printf "\t"}}{{.RestartCount}}{{printf "\t"}}{{if index .Config.Labels "com.docker.compose.project"}}{{index .Config.Labels "com.docker.compose.project"}}{{else}}absent{{end}}{{printf "\t"}}{{.Image}}{{printf "\t"}}{{.State.ExitCode}}{{printf "\t"}}{{.State.Status}}{{printf "\t"}}{{.State.Paused}}{{printf "\t"}}{{.State.Dead}}{{printf "\t"}}{{.State.StartedAt}}{{printf "\t"}}{{.State.FinishedAt}}'


class GateFailure(Exception):
    pass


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


def owned_directory(path):
    info = os.lstat(path)
    if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or
            info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700):
        raise ValueError("private-directory-unsafe")


def owned_regular(path, limit):
    if (not path.startswith("/") or path.startswith("//") or os.path.normpath(path) != path or
            os.path.realpath(path) != path or "\x00" in path):
        raise ValueError("private-path-invalid")
    before = os.lstat(path)
    if (stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode) or
            before.st_uid != os.geteuid() or stat.S_IMODE(before.st_mode) != 0o600):
        raise ValueError("private-file-unsafe")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        opened = os.fstat(fd)
        if ((opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino) or
                not stat.S_ISREG(opened.st_mode) or opened.st_uid != os.geteuid() or
                stat.S_IMODE(opened.st_mode) != 0o600):
            raise ValueError("private-file-raced")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            raw = handle.read(limit + 1)
        after = os.fstat(fd)
        if len(raw) > limit:
            raise ValueError("private-file-too-large")
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError("private-file-changed")
        return raw
    finally:
        os.close(fd)


def valid_list(raw, kind):
    if not raw or re.search(r"\s", raw) or raw.startswith(",") or raw.endswith(",") or ",," in raw:
        raise ValueError("invalid-" + kind + "-list")
    values = raw.split(",")
    if not 1 <= len(values) <= 16 or len(values) != len(set(values)):
        raise ValueError("invalid-" + kind + "-list-count")
    pattern = (r"[A-Za-z0-9][A-Za-z0-9_.:@-]*\.service" if kind == "unit"
               else r"[A-Za-z0-9][A-Za-z0-9_.-]*")
    if any(not re.fullmatch(pattern, item) for item in values):
        raise ValueError("invalid-" + kind + "-name")
    if kind == "container" and "lagrange-station-research-worker-1" not in values:
        raise ValueError("research-worker-container-missing")
    return values


def normalized_boot(value):
    if not isinstance(value, str):
        raise ValueError("boot-id-type")
    value = value.replace("-", "").lower()
    if not re.fullmatch(r"[0-9a-f]{32}", value):
        raise ValueError("boot-id-invalid")
    return value


def decimal(value, positive=False):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+", value):
        raise ValueError("decimal-invalid")
    result = int(value)
    if positive and result <= 0:
        raise ValueError("decimal-not-positive")
    return result


def timestamp(text):
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", text):
        raise ValueError("timestamp-invalid")
    return int(datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc).timestamp())


def docker_timestamp(text):
    if not isinstance(text, str):
        raise ValueError("docker-timestamp-invalid")
    match = re.fullmatch(r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})(?:\.([0-9]{1,9}))?Z", text)
    if not match:
        raise ValueError("docker-timestamp-invalid")
    try:
        value = datetime.datetime.strptime(match.group(1), "%Y-%m-%dT%H:%M:%S")
    except ValueError as error:
        raise ValueError("docker-timestamp-invalid") from error
    fraction = (match.group(2) or "").ljust(9, "0")
    seconds = calendar.timegm(value.timetuple())
    return seconds * 1000000000 + int(fraction or "0")


def utc_text(microseconds):
    # Query exactly the interval that parse_range validates, including the
    # fractional first and last seconds. Avoid a floating-point round trip.
    seconds, fraction = divmod(microseconds, 1000000)
    return datetime.datetime.fromtimestamp(seconds, datetime.timezone.utc).replace(
        microsecond=fraction).strftime("%Y-%m-%d %H:%M:%S.%f UTC")


def secure_exception(path, now_ns):
    if not path:
        return None
    raw = owned_regular(path, 65536)
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject_constant)
    if raw != canonical(value):
        raise ValueError("research-exception-not-canonical")
    fixed = {"format": "lagrange-build-research-exception-v1", "scope": "image-build-only",
             "container_name": "lagrange-station-research-worker-1", "known_error_code": "PRICE_CURATION_FAILED"}
    keys = set(fixed) | {"container_id", "image_id", "observed_at_utc", "expires_at_utc", "initial_restart_count", "known_exit_code"}
    if not isinstance(value, dict) or set(value) != keys or any(value.get(key) != item for key, item in fixed.items()):
        raise ValueError("research-exception-contract")
    if (not isinstance(value["container_id"], str) or not re.fullmatch(r"[0-9a-f]{64}", value["container_id"]) or
            not isinstance(value["image_id"], str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", value["image_id"])):
        raise ValueError("research-exception-identity")
    if type(value["initial_restart_count"]) is not int or value["initial_restart_count"] < 0:
        raise ValueError("research-exception-count")
    if type(value["known_exit_code"]) is not int or value["known_exit_code"] != 2:
        raise ValueError("research-exception-exit")
    observed = timestamp(value["observed_at_utc"])
    expires = timestamp(value["expires_at_utc"])
    if not observed * 1000000000 <= now_ns < expires * 1000000000 or expires > observed + 86400:
        raise ValueError("research-exception-expired")
    binding = {"path": path, "sha256": hashlib.sha256(raw).hexdigest(), "fields": value}
    return {"binding": binding, "observed_ns": observed * 1000000000, "expires_ns": expires * 1000000000}


def command_empty():
    return {
        "exit": None, "timeout": False, "limit": False, "stdout_eof": False, "stderr_eof": False,
        "child_reaped": False, "complete": False, "stop_requested": False, "failure": "not-run",
        "elapsed_ns": 0, "stdout_bytes": 0, "stderr_bytes": 0, "line_count": 0,
        "record_count": 0, "max_line_bytes": 0, "partial_final_line_bytes": 0,
        "stdout": b"", "stderr": b"",
    }


def command_evidence(result):
    return {
        "exit": result["exit"], "timeout": result["timeout"], "limit": result["limit"],
        "stdout_eof": result["stdout_eof"], "stderr_eof": result["stderr_eof"],
        "child_reaped": result["child_reaped"], "complete": result["complete"],
        "stop_requested": result["stop_requested"], "failure": result["failure"],
        "elapsed_ns": result["elapsed_ns"], "stdout_bytes": result["stdout_bytes"],
        "stderr_bytes": result["stderr_bytes"], "line_count": result["line_count"],
        "record_count": result["record_count"], "max_line_bytes": result["max_line_bytes"],
        "partial_final_line_bytes": result["partial_final_line_bytes"],
        "stdout_sha256": hashlib.sha256(result["stdout"]).hexdigest(),
        "stderr_sha256": hashlib.sha256(result["stderr"]).hexdigest(),
    }


def run_bounded(argv, stdout_limit=65536, stderr_limit=65536, deadline_seconds=10,
                line_limit=None, record_limit=None):
    result = command_empty()
    result["failure"] = None
    started = time.monotonic_ns()
    deadline = started + deadline_seconds * 1000000000
    child = None
    selector = selectors.DefaultSelector()
    streams = {}
    chunks = {"stdout": bytearray(), "stderr": bytearray()}
    line_bytes = 0
    line_nonblank = False

    def remaining():
        return max(0.0, (deadline - time.monotonic_ns()) / 1000000000)

    def set_failure(reason):
        if result["failure"] is None:
            result["failure"] = reason

    def consume_stdout(data):
        nonlocal line_bytes, line_nonblank
        if line_limit is None:
            return
        parts = data.split(b"\n")
        for index, part in enumerate(parts):
            ended = index < len(parts) - 1
            line_bytes += len(part) + int(ended)
            line_nonblank = line_nonblank or bool(part.strip())
            result["max_line_bytes"] = max(result["max_line_bytes"], line_bytes)
            result["partial_final_line_bytes"] = line_bytes
            if line_bytes >= line_limit:
                result["limit"] = True
                set_failure("line-byte-limit")
                return
            if ended:
                result["line_count"] += 1
                if line_nonblank:
                    result["record_count"] += 1
                    if record_limit is not None and result["record_count"] >= record_limit:
                        result["limit"] = True
                        set_failure("record-limit")
                        return
                line_bytes = 0
                line_nonblank = False
                result["partial_final_line_bytes"] = 0

    try:
        child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 env={**os.environ, "LC_ALL": "C"})
        for name, stream in (("stdout", child.stdout), ("stderr", child.stderr)):
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ, name)
            streams[name] = stream
        while selector.get_map() and result["failure"] is None:
            if time.monotonic_ns() >= deadline:
                result["timeout"] = True
                set_failure("deadline")
                break
            events = selector.select(remaining())
            if not events:
                if time.monotonic_ns() >= deadline:
                    result["timeout"] = True
                    set_failure("deadline")
                continue
            for key, _ in events:
                name = key.data
                allowance = (stdout_limit if name == "stdout" else stderr_limit) - len(chunks[name])
                if allowance <= 0:
                    result["limit"] = True
                    set_failure(name + "-byte-limit")
                    break
                try:
                    data = os.read(key.fd, min(65536, allowance))
                except BlockingIOError:
                    continue
                except OSError:
                    set_failure("capture-io")
                    break
                if not data:
                    result[name + "_eof"] = True
                    selector.unregister(key.fileobj)
                    key.fileobj.close()
                    continue
                chunks[name].extend(data)
                if len(chunks[name]) >= (stdout_limit if name == "stdout" else stderr_limit):
                    result["limit"] = True
                    set_failure(name + "-byte-limit")
                    break
                if name == "stdout":
                    consume_stdout(data)
                    if result["failure"] is not None:
                        break
        if result["failure"] is None:
            if not result["stdout_eof"] or not result["stderr_eof"]:
                set_failure("incomplete-stream")
            elif line_limit is not None and line_bytes:
                set_failure("partial-final-record")
            else:
                remain = remaining()
                if remain <= 0:
                    result["timeout"] = True
                    set_failure("deadline")
                else:
                    try:
                        child.wait(timeout=remain)
                    except subprocess.TimeoutExpired:
                        result["timeout"] = True
                        set_failure("deadline")
    except OSError:
        set_failure("capture-spawn-or-io")
    finally:
        if child is not None and child.poll() is None:
            result["stop_requested"] = True
            try:
                child.kill()
                child.wait(timeout=remaining())
            except (OSError, subprocess.TimeoutExpired):
                pass
        for stream in streams.values():
            try:
                stream.close()
            except OSError:
                pass
        selector.close()
        if child is not None:
            result["exit"] = child.returncode
            result["child_reaped"] = child.returncode is not None
        if not result["child_reaped"]:
            set_failure("termination-unproven")
        result["elapsed_ns"] = time.monotonic_ns() - started
        if result["elapsed_ns"] >= deadline_seconds * 1000000000:
            result["timeout"] = True
            set_failure("deadline")
        result["stdout"] = bytes(chunks["stdout"])
        result["stderr"] = bytes(chunks["stderr"])
        result["stdout_bytes"] = len(result["stdout"])
        result["stderr_bytes"] = len(result["stderr"])
        result["complete"] = (result["failure"] is None and result["stdout_eof"] and
                              result["stderr_eof"] and result["child_reaped"] and
                              not result["timeout"] and not result["limit"])
    return result


def command_ok(result):
    return result["complete"] and result["exit"] == 0 and result["stderr_bytes"] == 0


def systemd_show(manager, name, properties):
    command = ["systemctl"] + (["--user"] if manager == "user" else []) + ["show", name, "--property=" + ",".join(properties)]
    result = run_bounded(command)
    if not command_ok(result):
        raise ValueError("systemd-command-invalid")
    values = {}
    try:
        lines = result["stdout"].decode("utf-8").splitlines()
    except UnicodeDecodeError:
        raise ValueError("systemd-output-encoding")
    for line in lines:
        if "=" not in line:
            raise ValueError("systemd-output-line")
        key, value = line.split("=", 1)
        if key in values or key not in properties:
            raise ValueError("systemd-output-keys")
        values[key] = value
    if set(values) != set(properties):
        raise ValueError("systemd-output-property-set")
    return values, command_evidence(result)


def in_build_cgroup(expected):
    if (not isinstance(expected, str) or expected == "/" or not expected.startswith("/") or
            expected.startswith("//") or posixpath.normpath(expected) != expected or
            "/../" in expected or expected.endswith("/..")):
        raise ValueError("build-cgroup-invalid")
    found = False
    for raw in open("/proc/self/cgroup", encoding="ascii"):
        fields = raw.rstrip("\n").rsplit(":", 1)
        if len(fields) != 2:
            raise ValueError("build-cgroup-row")
        observed = fields[1]
        if not observed.startswith("/") or posixpath.normpath(observed) != observed:
            raise ValueError("build-cgroup-row")
        if observed == expected or observed.startswith(expected + "/"):
            found = True
    return found


def parse_probe(raw, boot):
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("probe-encoding")
    if not text.endswith("\n") or text.count("\n") != 1:
        raise ValueError("probe-count")
    value = json.loads(text, object_pairs_hook=pairs, parse_constant=reject_constant)
    required = {"__REALTIME_TIMESTAMP", "__CURSOR", "_BOOT_ID", "_TRANSPORT", "MESSAGE"}
    if not isinstance(value, dict) or not required.issubset(value):
        raise ValueError("probe-fields")
    if (not isinstance(value["__REALTIME_TIMESTAMP"], str) or
            not re.fullmatch(r"[0-9]+", value["__REALTIME_TIMESTAMP"]) or
            int(value["__REALTIME_TIMESTAMP"]) <= 0 or
            not isinstance(value["__CURSOR"], str) or not value["__CURSOR"] or
            normalized_boot(value["_BOOT_ID"]) != boot or value["_TRANSPORT"] != "kernel" or
            not isinstance(value["MESSAGE"], str)):
        raise ValueError("probe-contract")


def parse_range(raw, boot, since_us, until_us, capture_count):
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("range-encoding")
    if text and not text.endswith("\n"):
        raise ValueError("range-partial-final-record")
    count = 0
    oom = 0
    pattern = re.compile(r"out of memory|oom[-_ ]?kill|killed process", re.I)
    for raw_line in text.splitlines(keepends=True):
        if not raw_line.endswith("\n") or not raw_line.strip():
            raise ValueError("range-jsonl-line")
        value = json.loads(raw_line, object_pairs_hook=pairs, parse_constant=reject_constant)
        required = {"__REALTIME_TIMESTAMP", "__CURSOR", "_BOOT_ID", "_TRANSPORT", "MESSAGE"}
        if not isinstance(value, dict) or not required.issubset(value):
            raise ValueError("range-fields")
        stamp = value["__REALTIME_TIMESTAMP"]
        if (not isinstance(stamp, str) or not re.fullmatch(r"[0-9]+", stamp) or int(stamp) <= 0 or
                not isinstance(value["__CURSOR"], str) or not value["__CURSOR"] or
                normalized_boot(value["_BOOT_ID"]) != boot or value["_TRANSPORT"] != "kernel" or
                not isinstance(value["MESSAGE"], str)):
            raise ValueError("range-contract")
        point = int(stamp)
        if point < since_us or point > until_us:
            raise ValueError("range-outside-window")
        count += 1
        if count >= 100000:
            raise ValueError("range-record-limit")
        if pattern.search(value["MESSAGE"]):
            oom += 1
    if count != capture_count:
        raise ValueError("range-capture-count-mismatch")
    return count, oom


def parse_container(raw, name, exception, drained, now_ns):
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("container-encoding")
    if not text.endswith("\n") or text.count("\n") != 1:
        raise ValueError("container-line")
    fields = text[:-1].split("\t")
    if len(fields) != 14:
        raise ValueError("container-columns")
    ident, running, restarting, oom, health, restarts, project, image_id, exit_code, status, paused, dead, started, finished = fields
    if (not re.fullmatch(r"[0-9a-f]{64}", ident) or running not in ("true", "false") or
            restarting not in ("true", "false") or oom not in ("true", "false") or
            not re.fullmatch(r"[0-9]+", restarts) or project != "lagrange-station" or
            not re.fullmatch(r"sha256:[0-9a-f]{64}", image_id) or not re.fullmatch(r"[0-9]+", exit_code)):
        raise ValueError("container-fields")
    restart_count = int(restarts)
    is_research = (exception is not None and name == "lagrange-station-research-worker-1")
    if is_research:
        grant = exception["binding"]["fields"]
        interval = 30 * 1000000000
        elapsed = now_ns - exception["observed_ns"]
        if elapsed < 0:
            raise ValueError("research-time")
        restart_limit = grant["initial_restart_count"] + (elapsed + interval - 1) // interval + 2
        if (ident != grant["container_id"] or image_id != grant["image_id"] or running != "true" or
                oom != "false" or health not in ("healthy", "unhealthy", "starting") or
                (restarting == "true" and exit_code != "2") or
                (restarting == "false" and exit_code not in ("0", "2")) or
                not grant["initial_restart_count"] <= restart_count <= restart_limit):
            raise ValueError("research-container-invalid")
        return {
            "id": ident, "running": running, "restarting": restarting, "oom_killed": oom,
            "health_status": health, "restart_count": restart_count, "project": project,
            "image_id": image_id, "exit_code": int(exit_code), "monitored_at_unix_ns": now_ns,
            "monitored_at_utc": datetime.datetime.fromtimestamp(now_ns // 1000000000, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "restart_limit": restart_limit,
        }
    drained_spec = drained["by_name"].get(name) if drained is not None else None
    if drained_spec is not None:
        if status != "exited" or paused != "false" or dead != "false":
            raise ValueError("drained-readers-state-invalid")
        started_ns = docker_timestamp(started)
        finished_ns = docker_timestamp(finished)
        if (running != "false" or restarting != "false" or
                dead != "false" or oom != "false" or health not in ("healthy", "unhealthy", "starting", "absent") or
                started_ns > finished_ns or finished_ns > drained["observed_ns"]):
            raise ValueError("drained-readers-state-invalid")
        expected = {
            "id": drained_spec["container_id"], "running": "false", "restarting": "false",
            "oom_killed": "false", "health_status": drained_spec["health_status"],
            "restart_count": drained_spec["restart_count"], "project": drained["project"],
            "image_id": drained_spec["image_id"], "exit_code": drained_spec["exit_code"],
            "status": "exited", "paused": "false", "dead": "false",
            "started_at_utc": drained_spec["started_at_utc"],
            "finished_at_utc": drained_spec["finished_at_utc"],
        }
        observed = {
            "id": ident, "running": running, "restarting": restarting, "oom_killed": oom,
            "health_status": health, "restart_count": restart_count, "project": project,
            "image_id": image_id, "exit_code": int(exit_code), "status": status,
            "paused": paused, "dead": dead, "started_at_utc": started,
            "finished_at_utc": finished,
        }
        if observed != expected:
            raise ValueError("drained-readers-state-invalid")
        return observed
    if (running, restarting, oom, health, exit_code) != ("true", "false", "false", "healthy", "0"):
        raise ValueError("container-health-invalid")
    return {
        "id": ident, "running": running, "restarting": restarting, "oom_killed": oom,
        "health_status": health, "restart_count": restart_count, "project": project,
        "image_id": image_id, "exit_code": 0,
    }


def state_sample_valid(sample, exception):
    required = {"id", "running", "restarting", "oom_killed", "health_status", "restart_count", "project",
                "image_id", "exit_code", "monitored_at_unix_ns", "monitored_at_utc", "restart_limit"}
    if not isinstance(sample, dict) or set(sample) != required:
        raise ValueError("research-state-schema")
    grant = exception["binding"]["fields"]
    if sample["id"] != grant["container_id"] or sample["image_id"] != grant["image_id"]:
        raise ValueError("research-state-identity")
    if (sample["running"] != "true" or sample["oom_killed"] != "false" or
            sample["health_status"] not in ("healthy", "unhealthy", "starting") or
            sample["restarting"] not in ("true", "false") or
            sample["project"] != "lagrange-station" or
            type(sample["restart_count"]) is not int or type(sample["restart_limit"]) is not int or
            type(sample["exit_code"]) is not int or type(sample["monitored_at_unix_ns"]) is not int or
            not isinstance(sample["monitored_at_utc"], str) or
            sample["monitored_at_unix_ns"] < exception["observed_ns"] or
            sample["monitored_at_unix_ns"] >= exception["expires_ns"]):
        raise ValueError("research-state-fields")
    expected_utc = datetime.datetime.fromtimestamp(
        sample["monitored_at_unix_ns"] // 1000000000, datetime.timezone.utc
    ).strftime("%Y-%m-%dT%H:%M:%SZ")
    if sample["monitored_at_utc"] != expected_utc:
        raise ValueError("research-state-time")
    if ((sample["restarting"] == "true" and sample["exit_code"] != 2) or
            (sample["restarting"] == "false" and sample["exit_code"] not in (0, 2))):
        raise ValueError("research-state-exit")
    interval = 30 * 1000000000
    limit = grant["initial_restart_count"] + ((sample["monitored_at_unix_ns"] - exception["observed_ns"]) + interval - 1) // interval + 2
    if sample["restart_limit"] != limit or not grant["initial_restart_count"] <= sample["restart_count"] <= limit:
        raise ValueError("research-state-restart")


def next_state(old, boot, since_us, since, unit_selected, container_selected, exception, drained):
    base = {"format": "lagrange-build-gate-state-v2", "boot_id": boot, "journal_since": since,
            "journal_since_us": since_us, "units": unit_selected, "containers": container_selected}
    research_name = "lagrange-station-research-worker-1"
    drained_state_names = set(drained["by_name"]) if drained is not None else set()
    if old is None:
        if exception is not None:
            base["research_exception"] = {
                "binding": exception["binding"], "first_observation": container_selected[research_name],
                "latest_observation": container_selected[research_name],
            }
        if drained is not None:
            base["drained_readers_attestation"] = {
                "binding": drained["binding"],
                "first_observation": {name: container_selected[name] for name in drained_state_names},
                "latest_observation": {name: container_selected[name] for name in drained_state_names},
            }
        return base
    has_exception = exception is not None
    has_drained = drained is not None
    old_has_exception = "research_exception" in old
    old_has_drained = "drained_readers_attestation" in old
    if old_has_exception and not has_exception:
        raise ValueError("research-exception-removed")
    if has_exception and not old_has_exception:
        raise ValueError("research-exception-added")
    if old_has_drained and not has_drained:
        raise ValueError("drained-readers-attestation-removed")
    if has_drained and not old_has_drained:
        raise ValueError("drained-readers-attestation-added")
    base_keys = set(base)
    optional = (
        ({"research_exception"} if has_exception else set()) |
        ({"drained_readers_attestation"} if has_drained else set())
    )
    if set(old) != (base_keys | optional):
        raise ValueError("gate-state-schema")
    if (old.get("format") != "lagrange-build-gate-state-v2" or old["boot_id"] != boot or
            old["journal_since_us"] != since_us or old["journal_since"] != since):
        raise ValueError("gate-origin-changed")
    if old["units"] != unit_selected or set(old["containers"]) != set(container_selected):
        raise ValueError("gate-identity-changed")
    if not has_exception and not has_drained:
        if old["containers"] != container_selected:
            raise ValueError("container-identity-changed")
        return old
    if has_exception:
        prior = old["research_exception"]
        if not isinstance(prior, dict) or set(prior) != {"binding", "first_observation", "latest_observation"}:
            raise ValueError("research-exception-state")
        if prior["binding"] != exception["binding"]:
            raise ValueError("research-exception-binding-changed")
        first = prior["first_observation"]
        latest = prior["latest_observation"]
        current = container_selected[research_name]
        if old["containers"].get(research_name) != first:
            raise ValueError("research-exception-origin-changed")
        for sample in (first, latest, current):
            state_sample_valid(sample, exception)
        for name, value in container_selected.items():
            if name != research_name and old["containers"].get(name) != value:
                raise ValueError("container-identity-changed")
        if (current["monitored_at_unix_ns"] < latest["monitored_at_unix_ns"] or
                current["restart_count"] < latest["restart_count"]):
            raise ValueError("research-restart-or-time-decreased")
    if has_drained:
        prior = old["drained_readers_attestation"]
        if (not isinstance(prior, dict) or
                set(prior) != {"binding", "first_observation", "latest_observation"}):
            raise ValueError("drained-readers-state-schema")
        if prior["binding"] != drained["binding"]:
            raise ValueError("drained-readers-attestation-binding-changed")
        first = prior["first_observation"]
        latest = prior["latest_observation"]
        if (not isinstance(first, dict) or not isinstance(latest, dict) or
                set(first) != drained_state_names or set(latest) != drained_state_names):
            raise ValueError("drained-readers-state-schema")
        for name in drained_state_names:
            if (old["containers"].get(name) != first[name] or
                    first[name] != latest[name] or container_selected.get(name) != first[name]):
                raise ValueError("drained-readers-state-changed")
        for name, value in container_selected.items():
            if name not in drained_state_names and old["containers"].get(name) != value:
                raise ValueError("container-identity-changed")
    next_value = json.loads(json.dumps(old, sort_keys=True, separators=(",", ":")))
    if has_exception:
        next_value["research_exception"]["latest_observation"] = container_selected[research_name]
    if has_drained:
        next_value["drained_readers_attestation"]["latest_observation"] = {
            name: container_selected[name] for name in drained_state_names
        }
    return next_value


def main():
    state_root = os.path.abspath(os.environ["RBL_GATE_STATE"])
    label = os.environ["RBL_GATE_LABEL"]
    previous = int(os.environ["RBL_GATE_PREVIOUS"])
    gate_dir = os.path.join(state_root, "gates")
    records_path = os.path.join(gate_dir, "gates.jsonl")
    state_path = os.path.join(gate_dir, "gate-state.json")

    def load_resource_policy():
        source_root = os.path.abspath(os.environ.get("RELEASE_BUILD_LAYOUT_SOURCE_ROOT", ""))
        if (not source_root.startswith("/") or os.path.realpath(source_root) != source_root):
            raise ValueError("resource-policy-source-invalid")
        path = os.path.join(source_root, "scripts/ops/lib/build-resource-policy.py")
        if os.path.realpath(path) != path:
            raise ValueError("resource-policy-path-invalid")
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise ValueError("resource-policy-file-invalid")
        expected = os.environ.get("RELEASE_BUILD_LAYOUT_RESOURCE_POLICY_SHA256", "")
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError("resource-policy-hash-invalid")
        with open(path, "rb") as handle:
            raw = handle.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024 or hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("resource-policy-hash-mismatch")
        namespace = runpy.run_path(path, run_name="lagrange_build_resource_policy")
        if (not callable(namespace.get("parse_observation")) or
                not callable(namespace.get("read_observation")) or
                not callable(namespace.get("failure_reason"))):
            raise ValueError("resource-policy-api-invalid")
        with open(path, "rb") as handle:
            raw_after = handle.read(256 * 1024 + 1)
            if len(raw_after) > 256 * 1024 or hashlib.sha256(raw_after).hexdigest() != expected:
                raise ValueError("resource-policy-changed")
        return namespace, expected

    def current_drained_binding():
        status = os.environ.get("RBL_GATE_DRAINED_STATUS", "absent")
        if status == "absent":
            return None
        if status != "valid":
            raise ValueError("drained-readers-attestation-invalid")
        raw = os.environ.get("RBL_GATE_DRAINED_BINDING", "")
        value = json.loads(raw, object_pairs_hook=pairs, parse_constant=reject_constant)
        if not isinstance(value, dict) or set(value) != {"fields", "path", "sha256"}:
            raise ValueError("drained-readers-attestation-binding")
        if (not isinstance(value["path"], str) or not isinstance(value["sha256"], str) or
                not re.fullmatch(r"[0-9a-f]{64}", value["sha256"]) or
                not isinstance(value["fields"], dict)):
            raise ValueError("drained-readers-attestation-binding")
        return value

    def prepare_drained(binding):
        if binding is None:
            return None
        fields = binding["fields"]
        return {
            "binding": binding, "project": fields["project"],
            "observed_ns": docker_timestamp(fields["observed_at_utc"]),
            "by_name": {item["container_name"]: item for item in fields["containers"]},
        }

    def load_run_record():
        run_path = os.path.join(state_root, "run.json")
        raw = owned_regular(run_path, 1024 * 1024)
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject_constant)
        if (raw != canonical(value) or not isinstance(value, dict) or
                value.get("format") != "lagrange-build-layout-run-v1" or
                not isinstance(value.get("gate_inputs"), dict)):
            raise ValueError("run-record-invalid")
        return value

    def load_run_attestation():
        return load_run_record()["gate_inputs"].get("drained_readers_attestation")

    def load_hosted_policy(run_record):
        source_root = os.path.abspath(os.environ.get("RELEASE_BUILD_LAYOUT_SOURCE_ROOT", ""))
        path = os.path.join(source_root, "scripts/ops/lib/hosted-release-build-policy.py")
        expected = run_record.get("hosted_policy_sha256")
        if (run_record.get("execution_mode") != "hosted" or
                run_record.get("cache_namespace") != "product" or
                not re.fullmatch(r"[0-9a-f]{64}", str(expected)) or
                expected != os.environ.get("RBL_GATE_HOSTED_POLICY_SHA256") or
                os.path.realpath(path) != path):
            raise ValueError("hosted-policy-binding-invalid")
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise ValueError("hosted-policy-file-invalid")
        with open(path, "rb") as handle:
            raw = handle.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024 or hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError("hosted-policy-hash-mismatch")
        namespace = runpy.run_path(path, run_name="lagrange_hosted_release_build_policy")
        required = ("validate_runner_identity", "parse_os_release", "reject_production_cohorts",
                    "validate_systemd_inventory", "parse_docker_container_inventory")
        if any(not callable(namespace.get(name)) for name in required):
            raise ValueError("hosted-policy-api-invalid")
        with open(path, "rb") as handle:
            raw_after = handle.read(256 * 1024 + 1)
        if len(raw_after) > 256 * 1024 or hashlib.sha256(raw_after).hexdigest() != expected:
            raise ValueError("hosted-policy-changed")
        return namespace, expected

    def hosted_identity(policy):
        fields = {name: os.environ.get(name, "") for name in (
            "GITHUB_ACTIONS", "GITHUB_REPOSITORY", "GITHUB_REF", "GITHUB_EVENT_NAME",
            "GITHUB_WORKFLOW_REF", "GITHUB_JOB", "GITHUB_SHA", "GITHUB_WORKSPACE",
            "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "RUNNER_OS", "RUNNER_ARCH",
            "RUNNER_ENVIRONMENT", "SUDO_USER", "SUDO_UID")}
        with open("/etc/os-release", encoding="ascii") as handle:
            os_release = policy["parse_os_release"](handle.read())
        source_root = os.environ.get("RELEASE_BUILD_LAYOUT_SOURCE_ROOT", "")
        source_info = os.stat(source_root, follow_symlinks=False)
        runner_uid = int(os.environ.get("SUDO_UID", "0"))
        remote = run_bounded(["git", "-c", "safe.directory=" + source_root, "-C", source_root,
                              "remote", "get-url", "origin"])
        if not command_ok(remote):
            raise ValueError("hosted-runner-source-invalid")
        remote_url = remote["stdout"].decode("utf-8").strip()
        identity = policy["validate_runner_identity"](
            fields=fields, os_release=os_release, machine=os.uname().machine,
            commit=os.environ.get("RELEASE_BUILD_LAYOUT_COMMIT", ""), source_root=source_root,
            source_owner_uid=source_info.st_uid, runner_uid=runner_uid, remote_url=remote_url)
        return identity

    empty_command = command_evidence(command_empty())
    evidence = {
        "mem_available_kib": "unknown", "swap_free_kib": "unknown",
        "memory_psi_some_avg10": "unknown", "memory_psi_full_avg10": "unknown",
        "resource_policy_sha256": "unknown",
        "process_scan": empty_command,
        "build_unit": {"manager": "unknown", "selected": {}, "command": empty_command},
        "units": {}, "containers": {},
        "journal": {
            "status": "unknown", "boot_id": "unknown", "since": "unknown", "since_us": "unknown",
            "until": "unknown", "count": "unknown", "oom_count": "unknown",
            "probe": empty_command, "range": empty_command,
        },
    }

    def hosted_cohort_inventory(policy):
        installed = run_bounded(["systemctl", "list-unit-files", "--type=service",
                                 "--no-legend", "--no-pager", "systemd-journald.service","lagrange*"])
        loaded = run_bounded(["systemctl", "list-units", "--all", "--type=service",
                              "--no-legend", "--no-pager", "systemd-journald.service","lagrange*"])
        containers = run_bounded(["docker", "ps", "--all", "--format", "{{.Names}}"])
        evidence["hosted_isolation"] = {
            "installed_units": command_evidence(installed),
            "loaded_units": command_evidence(loaded),
            "containers": command_evidence(containers),
            "production_root_present": os.path.lexists("/opt/lagrange")}
        if not command_ok(installed) or not command_ok(loaded) or not command_ok(containers):
            raise ValueError("hosted-cohort-inventory-failed")
        installed_units, loaded_units = policy["validate_systemd_inventory"](
            installed["stdout"], loaded["stdout"])
        policy["reject_production_cohorts"](
            systemd_units=installed_units + loaded_units,
            containers=policy["parse_docker_container_inventory"](containers["stdout"]),
            production_root_present=os.path.lexists("/opt/lagrange"))

    def append_record(value):
        data = canonical(value)
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(records_path, flags, 0o600)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or
                    stat.S_IMODE(info.st_mode) != 0o600):
                raise ValueError("gate-record-unsafe")
            offset = 0
            while offset < len(data):
                wrote = os.write(fd, data[offset:])
                if wrote <= 0:
                    raise OSError("gate-record-short-write")
                offset += wrote
            os.fsync(fd)
        finally:
            os.close(fd)

    def fail(reason):
        value = {
            "format": "lagrange-build-gate-record-v2", "label": label,
            "previous_exit": previous, "status": "FAIL", "reason": reason,
            "time_unix_ns": time.time_ns(), "evidence": evidence,
        }
        append_record(value)
        raise GateFailure()

    def record_pass():
        value = {
            "format": "lagrange-build-gate-record-v2", "label": label,
            "previous_exit": previous, "status": "PASS",
            "reason": ("image-build-only-drained-readers" if "drained_readers_attestation" in evidence else
                       ("image-build-only-known-incident" if "research_exception" in evidence else "healthy")),
            "time_unix_ns": time.time_ns(), "evidence": evidence,
        }
        append_record(value)

    def load_state():
        if not os.path.lexists(state_path):
            return None
        raw = owned_regular(state_path, 1024 * 1024)
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=reject_constant)
        if raw != canonical(value):
            raise ValueError("gate-state-not-canonical")
        return value

    def write_state(value):
        data = canonical(value)
        fd, temporary = tempfile.mkstemp(prefix=".gate-state-", dir=gate_dir)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, state_path)
        except BaseException:
            try:
                os.close(fd)
            except OSError:
                pass
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise

    try:
        owned_directory(gate_dir)
        if previous != 0:
            fail("previous-step-failed")
        try:
            run_record = load_run_record()
        except (OSError, ValueError, UnicodeError, json.JSONDecodeError):
            fail("run-record-invalid")
        namespace = run_record.get("cache_namespace")
        execution_mode = run_record.get("execution_mode", "production")
        if (namespace != os.environ.get("RBL_GATE_NAMESPACE") or
                execution_mode != os.environ.get("RBL_GATE_EXECUTION_MODE", "production")):
            fail("gate-namespace-changed")
        hosted = (execution_mode == "hosted")
        if hosted:
            unit = ""
            manager = "hosted-runner"
            units = []
            containers = []
        else:
            unit = os.environ.get("RELEASE_BUILD_SYSTEMD_UNIT", "")
            manager = os.environ.get("RELEASE_BUILD_SYSTEMD_MANAGER", "system")
            if manager not in ("system", "user") or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:@-]*\.service", unit):
                fail("systemd-binding-invalid")
            units = valid_list(os.environ.get("RELEASE_BUILD_HEALTH_UNITS", ""), "unit")
            containers = valid_list(os.environ.get("RELEASE_BUILD_HEALTH_CONTAINERS", ""), "container")
        try:
            drained_binding = current_drained_binding()
            run_drained_binding = load_run_attestation()
        except (OSError, ValueError, UnicodeError, json.JSONDecodeError):
            fail("drained-readers-attestation-invalid")
        if drained_binding is None and run_drained_binding is not None:
            fail("drained-readers-attestation-removed")
        if drained_binding is not None and run_drained_binding is None:
            fail("drained-readers-attestation-added")
        if drained_binding is not None and drained_binding != run_drained_binding:
            evidence["drained_readers_attestation"] = drained_binding
            fail("drained-readers-attestation-binding-changed")
        try:
            drained = prepare_drained(drained_binding)
        except (KeyError, TypeError, ValueError):
            fail("drained-readers-attestation-invalid")
        if drained is not None:
            evidence["drained_readers_attestation"] = drained["binding"]
            if (set(containers) != full_container_inventory or len(containers) != 11 or
                    any(name not in containers for name in drained_names)):
                fail("drained-readers-container-inventory-invalid")
        if hosted and (drained is not None or os.environ.get("RELEASE_BUILD_RESEARCH_EXCEPTION", "")):
            fail("hosted-build-attestation-forbidden")
        now_ns = time.time_ns()
        try:
            exception = secure_exception(os.environ.get("RELEASE_BUILD_RESEARCH_EXCEPTION", ""), now_ns)
        except (OSError, ValueError, UnicodeError, json.JSONDecodeError, OverflowError):
            fail("research-exception-invalid")
        if exception is not None:
            evidence["research_exception"] = exception["binding"]
        if exception is not None and drained is not None:
            fail("drained-readers-attestation-mutually-exclusive")
        try:
            resource_policy, resource_policy_hash = load_resource_policy()
            evidence["resource_policy_sha256"] = resource_policy_hash
            observation = resource_policy["read_observation"]()
            resource_reason = resource_policy["failure_reason"](observation)
        except Exception:
            fail("resource-observation-invalid")
        evidence["mem_available_kib"] = observation["MemAvailable"]
        evidence["swap_free_kib"] = observation["SwapFree"]
        evidence["memory_psi_some_avg10"] = observation["memory_psi_some_avg10"]
        evidence["memory_psi_full_avg10"] = observation["memory_psi_full_avg10"]
        if resource_reason is not None:
            fail(resource_reason)
        process = run_bounded(["ps", "-eo", "comm="])
        evidence["process_scan"] = command_evidence(process)
        if not command_ok(process):
            fail("process-scan-failed")
        try:
            process_names = [item.strip() for item in process["stdout"].decode("utf-8").splitlines() if item.strip()]
        except UnicodeDecodeError:
            fail("process-scan-failed")
        if any(item in ("cargo", "rustc", "rustdoc") for item in process_names):
            fail("compiler-process-active")
        if hosted:
            try:
                hosted_policy, hosted_policy_hash = load_hosted_policy(run_record)
                evidence["hosted_runner"] = hosted_identity(hosted_policy)
                hosted_cohort_inventory(hosted_policy)
                evidence["hosted_isolation"]["policy_sha256"] = hosted_policy_hash
            except (OSError, ValueError, KeyError, TypeError, UnicodeError, json.JSONDecodeError):
                fail("hosted-runner-or-isolation-invalid")
            evidence["build_unit"] = {"manager": "github-hosted-runner", "selected": {"mode": "foreground"}, "command": empty_command}
            unit_selected = {}
        else:
            build_properties = ["LoadState", "ActiveState", "SubState", "ExecMainStatus", "MainPID", "ControlGroup", "Nice", "IOSchedulingClass", "IOSchedulingPriority"]
            build, build_command = systemd_show(manager, unit, build_properties)
            evidence["build_unit"] = {"manager": manager, "selected": build, "command": build_command}
            if (build["LoadState"], build["ActiveState"], build["SubState"], build["ExecMainStatus"]) != ("loaded", "active", "running", "0"):
                fail("build-service-not-running")
            decimal(build["MainPID"], positive=True)
            nice = decimal(build["Nice"])
            io_priority = decimal(build["IOSchedulingPriority"])
            if not 1 <= nice <= 19:
                fail("build-service-priority-invalid")
            if build["IOSchedulingClass"] in ("idle", "3"):
                pass
            elif build["IOSchedulingClass"] in ("best-effort", "2") and 5 <= io_priority <= 7:
                pass
            else:
                fail("build-service-priority-invalid")
            if not in_build_cgroup(build["ControlGroup"]):
                fail("apply-not-running-inside-build-service")
            unit_selected = {}
            for name in units:
                selected, command = systemd_show("system", name, ["LoadState", "ActiveState", "SubState", "ExecMainStatus", "MainPID", "NRestarts"])
                evidence["units"][name] = {"selected": selected, "command": command, "manager": "system"}
                if ((selected["LoadState"], selected["ActiveState"], selected["SubState"], selected["ExecMainStatus"]) !=
                        ("loaded", "active", "running", "0")):
                    fail("systemd-health-invalid")
                decimal(selected["MainPID"], positive=True)
                decimal(selected["NRestarts"])
                unit_selected[name] = selected
        boot = normalized_boot(open("/proc/sys/kernel/random/boot_id", encoding="ascii").read().strip())
        try:
            old = load_state()
        except (OSError, ValueError, UnicodeError, json.JSONDecodeError):
            fail("gate-identity-changed")
        if old is not None:
            if not isinstance(old, dict):
                fail("gate-state-invalid")
            since_us = old.get("journal_since_us")
            since = old.get("journal_since")
            if type(since_us) is not int or since_us < 0 or since != utc_text(since_us):
                fail("gate-origin-changed")
            if old.get("boot_id") != boot:
                fail("gate-origin-changed")
        else:
            since_us = now_ns // 1000 - 1800 * 1000000
            since = utc_text(since_us)
        until_us = now_ns // 1000
        until = utc_text(until_us)
        evidence["journal"].update({"boot_id": boot, "since": since, "since_us": since_us, "until": until})
        probe = run_bounded(["journalctl", "-k", "-b", "--no-pager", "-o", "json", "-n", "1"])
        evidence["journal"]["probe"] = command_evidence(probe)
        if not command_ok(probe):
            evidence["journal"]["status"] = "FAIL"
            fail("kernel-journal-unestablished")
        try:
            parse_probe(probe["stdout"], boot)
        except (ValueError, UnicodeError, json.JSONDecodeError):
            evidence["journal"]["status"] = "FAIL"
            fail("kernel-journal-unestablished")
        scan = run_bounded(["journalctl", "-k", "-b", "--no-pager", "-o", "json", "--since", since, "--until", until, "--no-tail"],
                           stdout_limit=64 * 1024 * 1024, stderr_limit=64 * 1024, deadline_seconds=10,
                           line_limit=1024 * 1024, record_limit=100000)
        evidence["journal"]["range"] = command_evidence(scan)
        if not command_ok(scan):
            evidence["journal"]["status"] = "FAIL"
            fail("journal-range-invalid")
        try:
            journal_count, oom_count = parse_range(scan["stdout"], boot, since_us, until_us, scan["record_count"])
        except (ValueError, UnicodeError, json.JSONDecodeError):
            evidence["journal"]["status"] = "FAIL"
            fail("journal-range-invalid")
        evidence["journal"]["count"] = journal_count
        evidence["journal"]["oom_count"] = oom_count
        if oom_count:
            evidence["journal"]["status"] = "FAIL"
            fail("kernel-oom-observed")
        evidence["journal"]["status"] = "PASS"
        container_selected = {}
        if not hosted:
            for name in containers:
                inspected = run_bounded(["docker", "inspect", "--type", "container", "--format", docker_format, name])
                evidence["containers"][name] = {"command": command_evidence(inspected), "selected": None}
                if not command_ok(inspected):
                    fail("container-inspect-failed")
                try:
                    selected = parse_container(inspected["stdout"], name, exception, drained, now_ns)
                except (ValueError, UnicodeError):
                    fail("drained-readers-state-invalid" if drained is not None and name in drained_names else
                         "container-health-invalid")
                evidence["containers"][name]["selected"] = selected
                container_selected[name] = selected
        try:
            next_value = next_state(old, boot, since_us, since, unit_selected, container_selected, exception, drained)
        except ValueError as error:
            state_reason = {
                "research-exception-removed": "research-exception-removed",
                "research-exception-added": "research-exception-added",
                "research-exception-binding-changed": "research-exception-binding-changed",
                "research-restart-or-time-decreased": "research-restart-or-time-decreased",
                "drained-readers-attestation-removed": "drained-readers-attestation-removed",
                "drained-readers-attestation-added": "drained-readers-attestation-added",
                "drained-readers-attestation-binding-changed": "drained-readers-attestation-binding-changed",
                "drained-readers-state-changed": "drained-readers-state-changed",
                "drained-readers-state-schema": "drained-readers-state-schema",
            }.get(str(error), "gate-identity-changed")
            fail(state_reason)
        write_state(next_value)
        record_pass()
    except GateFailure:
        raise SystemExit(1)
    except (OSError, ValueError, KeyError, TypeError, UnicodeError, json.JSONDecodeError, OverflowError):
        try:
            fail("observation-invalid")
        except GateFailure:
            raise SystemExit(1)


if __name__ == "__main__":
    main()

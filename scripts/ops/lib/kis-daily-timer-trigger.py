"""Read the timer activation attached to one running KIS oneshot start job."""
import json
import re
import subprocess
import sys


SYSTEMD = "org.freedesktop.systemd1"
ROOT = "/org/freedesktop/systemd1"


def properties(path, interface, *names):
    raw = subprocess.run(
        ["/usr/bin/busctl", "--system", "--json=short", "--timeout=2s", "get-property",
         SYSTEMD, path, SYSTEMD + "." + interface, *names],
        env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"}, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=3,
    ).stdout
    return [json.loads(line)["data"] for line in raw.splitlines()]


def start_job_trigger(commit, invocation):
    if not re.fullmatch("[0-9a-f]{40}", commit) or not re.fullmatch("[0-9a-f]{32}", invocation) or invocation == "0" * 32:
        raise ValueError("invalid identity")
    name = "lagrange-kis-daily-" + commit[:7]
    path = ROOT + "/unit/" + name.replace("-", "_2d") + "_2e"
    service = path + "service"
    identity = properties(service, "Unit", "InvocationID", "Job")
    invocation_bytes, (job_id, job) = identity
    if invocation_bytes != list(bytes.fromhex(invocation)) or not job_id or job != f"{ROOT}/job/{job_id}":
        raise ValueError("no matching job")
    job_type, unit, details = properties(job, "Job", "JobType", "Unit", "ActivationDetails")
    if job_type != "start" or unit != [name + ".service", service]:
        raise ValueError("wrong start job")
    realtime, monotonic = properties(path + "timer", "Timer", "LastTriggerUSec", "LastTriggerUSecMonotonic")
    expected = [
        ["trigger_unit", name + ".timer"],
        ["trigger_timer_realtime_usec", str(realtime)],
        ["trigger_timer_monotonic_usec", str(monotonic)],
    ]
    if not all(type(t) is int and 0 < t < 10**19 for t in (realtime, monotonic)):
        raise ValueError("missing timer clocks")
    if sorted(details) != sorted(expected):
        raise ValueError("no matching timer activation")
    if properties(service, "Unit", "InvocationID", "Job") != identity:
        raise ValueError("job changed")
    return job_id, realtime, monotonic


if __name__ == "__main__":
    try:
        commit, invocation = sys.argv[1:]
        _, realtime, monotonic = start_job_trigger(commit, invocation)
    except (ValueError, TypeError, KeyError, OverflowError, OSError, subprocess.SubprocessError):
        raise SystemExit("KIS_DAILY_TIMER_TRIGGER_UNPROVEN") from None
    print(f"KIS_DAILY_TIMER_TRIGGER revision={commit} realtime_us={realtime} monotonic_us={monotonic}")

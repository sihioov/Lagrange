#!/usr/bin/env python3
"""Read-only retained publisher identity checks for a full same-release resume."""
from __future__ import annotations

import argparse
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

SYSTEMD_DIR = "/etc/systemd/system"
SYSTEMCTL = "/usr/bin/systemctl"
SYSTEMD_ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/root", "LANG": "C.UTF-8"}


class ResumeStateError(RuntimeError):
    """The retained timer pin and the PostgreSQL network binding disagree."""


def _load_runtime():
    path = Path(__file__).resolve().with_name("owner-beta-daily-runtime.py")
    spec = importlib.util.spec_from_file_location("retained_eod_daily_runtime", path)
    if spec is None or spec.loader is None:
        raise ResumeStateError("runtime")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


runtime = _load_runtime()


def _load_service_status_policy():
    path = Path(__file__).resolve().with_name("service-status-policy.py")
    spec = importlib.util.spec_from_file_location("retained_eod_service_status_policy", path)
    if spec is None or spec.loader is None:
        raise ResumeStateError("policy")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


service_status_policy = _load_service_status_policy()


def _need(condition: bool, code: str) -> None:
    if not condition:
        raise ResumeStateError(code)


def _systemctl_show(unit: str, properties: tuple[str, ...], run=subprocess.run) -> dict[str, str]:
    try:
        result = run([SYSTEMCTL, "show", "--no-pager", "--property=" + ",".join(properties), unit],
                     env=SYSTEMD_ENV, stdin=subprocess.DEVNULL, capture_output=True,
                     timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise ResumeStateError("systemd") from None
    _need(result.returncode == 0 and len(result.stdout) <= 2048, "systemd")
    try:
        output = result.stdout.decode("ascii", errors="strict")
    except UnicodeError:
        raise ResumeStateError("systemd") from None
    values: dict[str, str] = {}
    for line in output.splitlines():
        key, sep, value = line.partition("=")
        _need(sep and key in properties and key not in values and
              not any(ord(char) < 32 for char in value), "systemd")
        values[key] = value
    _need(set(values) == set(properties), "systemd")
    return values


def retained_unit_state(commit: str, release_root: str, *, systemd_dir: str = SYSTEMD_DIR,
                        install_root: str = "/opt/lagrange", test_owner: tuple[int, int] | None = None,
                        query=_systemctl_show, startup_check=None) -> tuple[bool, bool, bool]:
    """Return (unit present, exact immutable retained pin, timer enabled)."""
    _need(re.fullmatch(r"[0-9a-f]{40}", commit or "") is not None and commit != "0" * 40,
          "identity")
    _need(runtime.absolute(release_root), "identity")
    service_name = "lagrange-kis-daily-" + commit[:7] + ".service"
    timer_name = "lagrange-kis-daily-" + commit[:7] + ".timer"
    service_path = os.path.join(systemd_dir, service_name)
    try:
        service_present = service_status_policy.optional_trusted_file_exists(
            service_path, parent_mode=None, file_mode=0o644, test_owner=test_owner,
        )
    except service_status_policy.PolicyError:
        raise ResumeStateError("unit_file") from None
    if not service_present:
        return False, False, False
    try:
        service_bytes = service_status_policy.read_trusted_file(
            service_path, expected_mode=0o644, max_bytes=64 * 1024, test_owner=test_owner,
        )
        flags = service_status_policy.daily_runner_flags(
            service_bytes.decode("utf-8", "strict"),
            os.path.join(release_root, "scripts/ops/kis-daily-production.sh"),
        )
    except (service_status_policy.PolicyError, UnicodeError, OSError):
        raise ResumeStateError("unit_binding") from None
    pinned = "--publish-retained-eod" in flags
    if not pinned:
        return True, False, False
    try:
        service_status_policy.validate_daily_unit_files(
            systemd_dir, release_root, commit, test_owner=test_owner,
        )
    except (service_status_policy.PolicyError, OSError):
        raise ResumeStateError("unit_binding") from None
    if startup_check is None:
        startup_check = service_status_policy.validate_startup_policy
    try:
        mode, _ = startup_check(
            service_status_policy.POLICY_PATH, service_status_policy.HISTORY_PATH,
            install_root, release_root, systemd_dir, commit, test_owner=test_owner,
        )
    except service_status_policy.PolicyError:
        raise ResumeStateError("unit_binding") from None
    if mode == "absent":
        service_state = query(service_name, ("LoadState", "FragmentPath", "DropInPaths"))
        _need(service_state["LoadState"] == "loaded" and
              service_state["FragmentPath"] == service_path and
              service_state["DropInPaths"] == "", "unit_binding")
    timer_state = query(timer_name, ("LoadState", "ActiveState", "FragmentPath", "DropInPaths",
                                    "UnitFileState", "Unit"))
    timer_path = os.path.join(systemd_dir, timer_name)
    _need(timer_state["LoadState"] == "loaded" and timer_state["FragmentPath"] == timer_path and
          timer_state["ActiveState"] in {"active", "inactive", "failed"} and
          timer_state["DropInPaths"] == "" and timer_state["UnitFileState"] in {"enabled", "disabled"} and
          timer_state["Unit"] == service_name, "timer_binding")
    return True, True, timer_state["UnitFileState"] == "enabled" or timer_state["ActiveState"] == "active"


def publisher_postgres_endpoint(docker, project: str) -> bool:
    """Check only this verified project's internal publisher network and PostgreSQL."""
    _need(isinstance(project, str) and runtime.PROJECT.fullmatch(project), "identity")
    try:
        ids = docker.call(["network", "ls", "--no-trunc", "--filter",
                           "label=com.docker.compose.project=" + project,
                           "--filter", "name=" + project + "_research-publication-db",
                           "--format", "{{.ID}}"], timeout=15).splitlines()
    except Exception:
        raise ResumeStateError("docker") from None
    _need(len(ids) <= 1 and all(runtime.CONTAINER.fullmatch(identity) for identity in ids), "network")
    if not ids:
        return False
    identity = ids[0]
    try:
        network = docker.object("network", identity, timeout=15)
    except Exception:
        raise ResumeStateError("network") from None
    labels = network.get("Labels")
    _need(network.get("Id") == identity and isinstance(labels, dict) and
          labels.get("com.docker.compose.project") == project and
          network.get("Name") == project + "_research-publication-db" and
          network.get("Internal") is True and network.get("Driver") == "bridge" and
          labels.get("com.docker.compose.network") == "research-publication-db",
          "network")
    members = network.get("Containers") or {}
    _need(isinstance(members, dict), "network")
    postgres = 0
    for container_id in members:
        _need(runtime.CONTAINER.fullmatch(container_id), "network")
        try:
            container = docker.object("container", container_id, timeout=15)
        except Exception:
            raise ResumeStateError("network") from None
        container_labels = (container.get("Config") or {}).get("Labels") or {}
        if container_labels.get("com.docker.compose.service") != "postgres":
            continue
        endpoints = (container.get("NetworkSettings") or {}).get("Networks") or {}
        attached = [endpoint for endpoint in endpoints.values()
                    if isinstance(endpoint, dict) and endpoint.get("NetworkID") == identity]
        state = container.get("State") or {}
        _need(container_labels.get("com.docker.compose.project") == project and
              container_labels.get("com.docker.compose.oneoff") == "False" and
              len(attached) == 1 and "postgres" in (attached[0].get("Aliases") or []) and
              state.get("Running") is True and state.get("Status") == "running" and
              not any(state.get(key) for key in ("Restarting", "Paused", "OOMKilled", "Dead", "Error")),
              "postgres_endpoint")
        postgres += 1
    _need(postgres <= 1, "postgres_endpoint")
    return postgres == 1


def decide_overlay(*, explicit: bool, full_resume: bool, api_only: bool, unit_pinned: bool,
                   timer_enabled: bool, postgres_project: str | None, compose_project: str) -> str:
    _need(type(explicit) is bool and type(full_resume) is bool and type(api_only) is bool and
          type(unit_pinned) is bool and type(timer_enabled) is bool and
          isinstance(compose_project, str) and runtime.PROJECT.fullmatch(compose_project), "identity")
    _need(postgres_project is None or
          (isinstance(postgres_project, str) and runtime.PROJECT.fullmatch(postgres_project)), "identity")
    if explicit:
        _need(not api_only, "option_conflict")
        return "PRESERVE"
    if api_only or not full_resume:
        return "BASE"
    if postgres_project is not None and postgres_project != compose_project:
        raise ResumeStateError("project_mismatch")
    if postgres_project == compose_project:
        _need(unit_pinned, "unit_missing")
        return "PRESERVE"
    _need(not timer_enabled, "endpoint_missing")
    return "BASE"


def decide_handoff_overlay(*, source_commit: str, target_commit: str, unit_pinned: bool,
                           timer_enabled: bool, postgres_endpoint: bool, compose_project: str) -> str:
    _need(re.fullmatch(r"[0-9a-f]{40}", source_commit or "") is not None and
          re.fullmatch(r"[0-9a-f]{40}", target_commit or "") is not None and
          type(unit_pinned) is bool and type(timer_enabled) is bool and
          type(postgres_endpoint) is bool and isinstance(compose_project, str) and
          runtime.PROJECT.fullmatch(compose_project), "identity")
    if source_commit == target_commit:
        return decide_overlay(
            explicit=False, full_resume=True, api_only=False, unit_pinned=unit_pinned,
            timer_enabled=timer_enabled,
            postgres_project=compose_project if postgres_endpoint else None,
            compose_project=compose_project,
        )
    if postgres_endpoint:
        _need(unit_pinned, "unit_missing")
    if unit_pinned:
        _need(not timer_enabled, "cross_release_timer_enabled")
    return "BASE"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--install-root", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--release-root", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--target-commit", required=True)
    parser.add_argument("--project", required=True)
    args = parser.parse_args(argv)
    try:
        _need(runtime.absolute(args.install_root) and
              re.fullmatch(r"[0-9a-f]{40}", args.source_commit or "") is not None and
              args.target_commit == args.commit and
              args.release_root == args.install_root + "/releases/" + args.target_commit,
              "handoff_identity")
        unit_commit = args.target_commit
        unit_release = args.release_root
        startup_check = None
        if args.source_commit != args.target_commit:
            unit_commit = args.source_commit
            unit_release = args.install_root + "/releases/" + unit_commit
            startup_check = lambda *_args, **_kwargs: ("absent", None)
        _, pinned, timer_enabled = retained_unit_state(
            unit_commit, unit_release, install_root=args.install_root, startup_check=startup_check,
        )
        try:
            docker = runtime.Docker()
        except Exception:
            raise ResumeStateError("docker") from None
        postgres_endpoint = publisher_postgres_endpoint(docker, args.project)
        decision = decide_handoff_overlay(
            source_commit=args.source_commit, target_commit=args.target_commit,
            unit_pinned=pinned, timer_enabled=timer_enabled, postgres_endpoint=postgres_endpoint,
            compose_project=args.project,
        )
        print("RETAINED_EOD_RESUME: " + decision)
        return 0
    except ResumeStateError:
        print("RETAINED_EOD_RESUME: FAILED", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Closed policy receipt and immutable-release checks for service status."""

from __future__ import annotations

import argparse
import errno
import grp
import hashlib
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable


INSTALL_ROOT = "/opt/lagrange"
PRIVATE_ROOT = "/var/lib/lagrange/service-status"
PUBLIC_ROOT = PRIVATE_ROOT + "/public"
POLICY_PATH = PRIVATE_ROOT + "/policy.json"
HISTORY_PATH = PRIVATE_ROOT + "/history.json"
LOCK_PATH = "/run/lagrange-service-status/collector.lock"
SYSTEMD_ROOT = "/etc/systemd/system"
NIGHTLY_SERVICE = "lagrange-production-backup.service"
NIGHTLY_TIMER = "lagrange-production-backup.timer"
NIGHTLY_DROP_IN = "50-nightly-simulation.conf"
NIGHTLY_TEMPLATE = "lagrange-production-backup.nightly-simulation.conf.in"
NIGHTLY_CONFIG_PARENT = "/etc/lagrange"
NIGHTLY_CONFIG = NIGHTLY_CONFIG_PARENT + "/nightly-simulation-backup.json"
NIGHTLY_PINS_ROOT = NIGHTLY_CONFIG_PARENT + "/release-manifests"
NIGHTLY_CREDENTIAL = "nightly-simulation-rollout.json"
NIGHTLY_STATE_PARENT = Path("/var/lib/lagrange/backup-state")
MAX_POLICY_BYTES = 16 * 1024
MANIFEST_V2_FORMAT = "LAGRANGE_RELEASE_MANIFEST_V2"
MANIFEST_V2_SERVICES = (
    "db-role-bootstrap", "db-migrate", "api-server", "web", "research-worker",
    "recommendation-runner", "candidate-runner", "owner-beta-runner",
    "owner-equity-v2-runner", "nt-backtest-worker-1", "nt-backtest-worker-2",
    "paper-scheduler",
)
MANIFEST_V3_FORMAT = "LAGRANGE_RELEASE_MANIFEST_V3"
MANIFEST_V3_SERVICES = (*MANIFEST_V2_SERVICES, "owner-beta-simulation-runner")
MANIFEST_FORMAT = MANIFEST_V3_FORMAT
MANIFEST_SERVICES = MANIFEST_V3_SERVICES
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
PROJECT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class PolicyError(Exception):
    """An error carrying only a stable, non-sensitive code."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def fail(code: str) -> None:
    raise PolicyError(code)


def manifest_services_for_format(format: str) -> tuple[str, ...]:
    """Return one exact supported manifest service order; reject all others."""
    if format == MANIFEST_V2_FORMAT:
        return MANIFEST_V2_SERVICES
    if format == MANIFEST_V3_FORMAT:
        return MANIFEST_V3_SERVICES
    fail("POLICY_MISMATCH")


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            fail("POLICY_INVALID")
        result[key] = value
    return result


def _reject_constant(_: str) -> None:
    fail("POLICY_INVALID")


def strict_json_loads(data: bytes, maximum: int = MAX_POLICY_BYTES) -> Any:
    if len(data) > maximum:
        fail("POLICY_INVALID")
    try:
        text = data.decode("utf-8", "strict")
        return json.loads(text, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
    except PolicyError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError):
        fail("POLICY_INVALID")


def timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z", value
    ):
        fail("POLICY_INVALID")
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00").astimezone(timezone.utc)
    except ValueError:
        fail("POLICY_INVALID")


def format_time(value: datetime) -> str:
    value = value.astimezone(timezone.utc)
    if value.microsecond:
        fraction = f"{value.microsecond:06d}".rstrip("0")
        return value.strftime("%Y-%m-%dT%H:%M:%S") + "." + fraction + "Z"
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def validate_policy(value: Any) -> dict[str, Any]:
    expected = {
        "schema_version", "profile", "release_commit", "compose_project", "owner_access",
        "quote_transport", "window_source", "research_mode", "policy_installed_at",
        "job_lease_seconds",
    }
    if not isinstance(value, dict) or set(value) != expected:
        fail("POLICY_INVALID")
    mode = value["research_mode"]
    if mode not in ("daily", "daemon"):
        fail("POLICY_INVALID")
    if value["schema_version"] != "service-status.policy.v1":
        fail("POLICY_INVALID")
    if value["profile"] != ("owner_daily" if mode == "daily" else "owner_daemon"):
        fail("POLICY_INVALID")
    if not isinstance(value["release_commit"], str) or not COMMIT_RE.fullmatch(value["release_commit"]):
        fail("POLICY_INVALID")
    if not isinstance(value["compose_project"], str) or not PROJECT_RE.fullmatch(value["compose_project"]):
        fail("POLICY_INVALID")
    if value["owner_access"] != "owner_only" or value["quote_transport"] != "market_ws" or value["window_source"] != "operational_v1":
        fail("POLICY_INVALID")
    timestamp(value["policy_installed_at"])
    leases = value["job_lease_seconds"]
    lease_keys = {
        "owner_equity_v2", "owner_beta_price_recommendation", "candidate_compute",
        "recommendation", "backtest",
    }
    if not isinstance(leases, dict) or set(leases) != lease_keys:
        fail("POLICY_INVALID")
    for lease in leases.values():
        if isinstance(lease, bool) or not isinstance(lease, int) or not 1 <= lease <= 3600:
            fail("POLICY_INVALID")
    return value


def _path_chain_safe(path: str, test_owner: tuple[int, int] | None = None) -> None:
    if not os.path.isabs(path) or os.path.normpath(path) != path or path.endswith("/"):
        fail("POLICY_INVALID")
    owner = test_owner or (0, 0)
    current = "/"
    for part in Path(path).parts[1:-1]:
        current = os.path.join(current, part)
        try:
            info = os.lstat(current)
        except OSError:
            fail("POLICY_INVALID")
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            fail("POLICY_INVALID")
        if test_owner is not None and current == "/tmp":
            continue
        if (info.st_uid, info.st_gid) != owner or info.st_mode & 0o022:
            fail("POLICY_INVALID")


def _trusted_parent(
    fd: int, path: str, owner: tuple[int, int], *,
    test_owner: tuple[int, int] | None, nightly_config_tree: bool,
) -> bool:
    info = os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode):
        return False
    if test_owner is not None and path == "/tmp":
        return True
    if (info.st_uid, info.st_gid) == owner and not info.st_mode & 0o022:
        return True
    if (not nightly_config_tree or path != NIGHTLY_CONFIG_PARENT or info.st_uid != owner[0]
            or stat.S_IMODE(info.st_mode) != 0o750):
        return False
    # provision-linux.sh creates this one fixed directory as
    # root:lagrange 0750. Trust the installed group, never an env override.
    try:
        service_gid = grp.getgrnam("lagrange").gr_gid
    except (KeyError, OSError):
        return False
    if info.st_gid != service_gid:
        return False
    for attribute in ("system.posix_acl_access", "system.posix_acl_default"):
        try:
            os.getxattr(fd, attribute)
        except OSError as error:
            if error.errno in {errno.ENODATA, errno.ENOTSUP, errno.EOPNOTSUPP}:
                continue
        return False
    return True


def _open_parent_directory(
    path: str,
    *,
    test_owner: tuple[int, int] | None = None,
    required_mode: int | None = None,
    expected_parent_owner: tuple[int, int] | None = None,
    nightly_config_tree: bool = False,
) -> int:
    """Walk an absolute parent with directory FDs and O_NOFOLLOW at each step."""
    parent = os.path.dirname(path)
    if not os.path.isabs(path) or os.path.normpath(path) != path or path.endswith("/"):
        fail("POLICY_INVALID")
    parts = Path(parent).parts[1:]
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open("/", flags)
    except OSError:
        fail("POLICY_INVALID")
    current = ""
    try:
        for part in parts:
            current += "/" + part
            try:
                child = os.open(part, flags, dir_fd=fd)
            except OSError:
                fail("POLICY_INVALID")
            current_owner = test_owner or (expected_parent_owner if current == parent else None) or (0, 0)
            if not _trusted_parent(child, current, current_owner, test_owner=test_owner,
                                   nightly_config_tree=nightly_config_tree):
                os.close(child)
                fail("POLICY_INVALID")
            os.close(fd)
            fd = child
        final = os.fstat(fd)
        if required_mode is not None and stat.S_IMODE(final.st_mode) != required_mode:
            fail("POLICY_INVALID")
        return fd
    except Exception:
        os.close(fd)
        raise


def open_trusted_directory(
    path: str,
    *,
    expected_uid: int,
    expected_gid: int,
    expected_mode: int,
    test_owner: tuple[int, int] | None = None,
) -> int:
    """Open a fixed directory through no-follow directory FDs at every level."""
    if not os.path.isabs(path) or os.path.normpath(path) != path or path == "/":
        fail("POLICY_INVALID")
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open("/", flags)
    except OSError:
        fail("POLICY_INVALID")
    current = ""
    seam_owner = test_owner or (expected_uid, expected_gid)
    try:
        for part in Path(path).parts[1:]:
            current += "/" + part
            try:
                child = os.open(part, flags, dir_fd=fd)
            except OSError:
                fail("POLICY_INVALID")
            info = os.fstat(child)
            if not stat.S_ISDIR(info.st_mode):
                os.close(child)
                fail("POLICY_INVALID")
            if current == path:
                if (info.st_uid, info.st_gid) != seam_owner or stat.S_IMODE(info.st_mode) != expected_mode:
                    os.close(child)
                    fail("POLICY_INVALID")
            elif not (test_owner is not None and current == "/tmp") and (
                (info.st_uid, info.st_gid) != (test_owner or (0, 0)) or info.st_mode & 0o022
            ):
                os.close(child)
                fail("POLICY_INVALID")
            os.close(fd)
            fd = child
        return fd
    except Exception:
        os.close(fd)
        raise


def optional_trusted_file_exists(
    path: str,
    *,
    parent_mode: int | None,
    test_owner: tuple[int, int] | None = None,
    file_mode: int | None = None,
    nightly_config_tree: bool = False,
) -> bool:
    """Check optional trusted metadata without opening or reading the file."""
    if not os.path.isabs(path) or os.path.normpath(path) != path or path.endswith("/"):
        fail("POLICY_INVALID")
    parent = os.path.dirname(path)
    parts = Path(parent).parts[1:]
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open("/", flags)
    except OSError:
        fail("POLICY_INVALID")
    current = ""
    try:
        for part in parts:
            current += "/" + part
            try:
                child = os.open(part, flags, dir_fd=fd)
            except FileNotFoundError:
                return False
            except OSError:
                fail("POLICY_INVALID")
            if not _trusted_parent(child, current, test_owner or (0, 0), test_owner=test_owner,
                                   nightly_config_tree=nightly_config_tree):
                os.close(child)
                fail("POLICY_INVALID")
            os.close(fd)
            fd = child
        if parent_mode is not None and stat.S_IMODE(os.fstat(fd).st_mode) != parent_mode:
            fail("POLICY_INVALID")
        try:
            info = os.stat(os.path.basename(path), dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            return False
        except OSError:
            fail("POLICY_INVALID")
        if stat.S_ISLNK(info.st_mode) or (file_mode is not None and (
            not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or
            (info.st_uid, info.st_gid) != (test_owner or (0, 0)) or
            stat.S_IMODE(info.st_mode) != file_mode or not 0 < info.st_size <= 32 * 1024
        )):
            fail("POLICY_INVALID")
        return True
    finally:
        os.close(fd)


def read_trusted_file(
    path: str,
    *,
    expected_uid: int = 0,
    expected_gid: int = 0,
    expected_mode: int = 0o600,
    max_bytes: int = MAX_POLICY_BYTES,
    test_owner: tuple[int, int] | None = None,
    parent_mode: int | None = None,
    nightly_config_tree: bool = False,
) -> bytes:
    """Read one private regular file with no-follow and link-count checks."""
    owner = test_owner or (expected_uid, expected_gid)
    if not os.path.isabs(path) or os.path.normpath(path) != path or path.endswith("/"):
        fail("POLICY_INVALID")
    name = os.path.basename(path)
    dirfd = _open_parent_directory(path, test_owner=test_owner, required_mode=parent_mode,
                                   nightly_config_tree=nightly_config_tree)
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(name, flags, dir_fd=dirfd)
    except FileNotFoundError:
        os.close(dirfd)
        fail("POLICY_MISSING")
    except OSError:
        os.close(dirfd)
        fail("POLICY_INVALID")
    try:
        before = os.fstat(fd)
        if (
            not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or
            (before.st_uid, before.st_gid) != owner or stat.S_IMODE(before.st_mode) != expected_mode or
            before.st_size < 0 or before.st_size > max_bytes
        ):
            fail("POLICY_INVALID")
        chunks: list[bytes] = []
        remaining = max_bytes + 1
        while remaining:
            part = os.read(fd, min(remaining, 8192))
            if not part:
                break
            chunks.append(part)
            remaining -= len(part)
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
        ):
            fail("POLICY_INVALID")
        data = b"".join(chunks)
        if len(data) > max_bytes or len(data) != before.st_size:
            fail("POLICY_INVALID")
        try:
            named = os.stat(name, dir_fd=dirfd, follow_symlinks=False)
        except OSError:
            fail("POLICY_INVALID")
        if (named.st_dev, named.st_ino) != (before.st_dev, before.st_ino):
            fail("POLICY_INVALID")
        return data
    finally:
        os.close(fd)
        os.close(dirfd)


def atomic_write(
    path: str,
    data: bytes,
    *,
    expected_uid: int,
    expected_gid: int,
    mode: int,
    max_bytes: int,
    parent_mode: int = 0o700,
    test_owner: tuple[int, int] | None = None,
    write_hook: Callable[[int, bytes], int] | None = None,
) -> None:
    """Atomically replace a named file using its already-open parent directory."""
    if len(data) > max_bytes:
        fail("POLICY_INVALID")
    parent, name = os.path.split(path)
    if not name or name in (".", ".."):
        fail("POLICY_INVALID")
    owner = test_owner or (expected_uid, expected_gid)
    full_path = os.path.join(parent, name)
    try:
        dirfd = _open_parent_directory(
            full_path, test_owner=test_owner, required_mode=parent_mode,
            expected_parent_owner=(expected_uid, expected_gid),
        )
    except PolicyError:
        fail("POLICY_INVALID")
    temp_name = "." + name + ".tmp." + str(os.getpid()) + "." + hashlib.sha256(os.urandom(32)).hexdigest()[:16]
    fd = -1
    try:
        dstat = os.fstat(dirfd)
        if not stat.S_ISDIR(dstat.st_mode) or (dstat.st_uid, dstat.st_gid) != owner or stat.S_IMODE(dstat.st_mode) != parent_mode:
            fail("POLICY_INVALID")
        try:
            target = os.stat(name, dir_fd=dirfd, follow_symlinks=False)
        except FileNotFoundError:
            target = None
        if target is not None and (
            not stat.S_ISREG(target.st_mode) or target.st_nlink != 1 or
            (target.st_uid, target.st_gid) != owner or stat.S_IMODE(target.st_mode) != mode or
            target.st_size > max_bytes
        ):
            fail("POLICY_INVALID")
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(temp_name, flags, 0o600, dir_fd=dirfd)
        if os.fstat(fd).st_dev != dstat.st_dev:
            fail("POLICY_INVALID")
        created = os.fstat(fd)
        if (created.st_uid, created.st_gid) != owner:
            if not (test_owner is not None and owner == (os.geteuid(), os.getegid())):
                os.fchown(fd, owner[0], owner[1])
        os.fchmod(fd, mode)
        view = memoryview(data)
        while view:
            written = write_hook(fd, bytes(view)) if write_hook else os.write(fd, view)
            if written <= 0 or written > len(view):
                fail("POLICY_INVALID")
            view = view[written:]
        os.fsync(fd)
        check = os.fstat(fd)
        if (
            not stat.S_ISREG(check.st_mode) or check.st_nlink != 1 or
            (check.st_uid, check.st_gid) != owner or stat.S_IMODE(check.st_mode) != mode or check.st_size != len(data)
        ):
            fail("POLICY_INVALID")
        os.replace(temp_name, name, src_dir_fd=dirfd, dst_dir_fd=dirfd)
        os.fsync(dirfd)
    except PolicyError:
        raise
    except OSError:
        fail("POLICY_INVALID")
    finally:
        if fd >= 0:
            os.close(fd)
        try:
            os.unlink(temp_name, dir_fd=dirfd)
        except FileNotFoundError:
            pass
        os.close(dirfd)


def validate_manifest(path: str, commit: str, *, test_owner: tuple[int, int] | None = None) -> str:
    if not COMMIT_RE.fullmatch(commit) or commit == "0" * 40:
        fail("POLICY_MISMATCH")
    data = read_trusted_file(path, expected_mode=0o600, max_bytes=64 * 1024, test_owner=test_owner)
    try:
        text = data.decode("ascii", "strict")
    except UnicodeDecodeError:
        fail("POLICY_MISMATCH")
    if not text.endswith("\n") or "\r" in text or "\x00" in text:
        fail("POLICY_MISMATCH")
    lines = text[:-1].split("\n")
    services = manifest_services_for_format(lines[0]) if lines else ()
    if len(lines) != len(services) + 2 or lines[1] != "commit|" + commit:
        fail("POLICY_MISMATCH")
    for index, service in enumerate(services, start=2):
        fields = lines[index].split("|")
        if len(fields) != 5 or fields[0] != "image" or fields[1] != service:
            fail("POLICY_MISMATCH")
        expected_ref = f"lagrange-station-{service}:{commit}"
        if fields[2] != expected_ref or not re.fullmatch(r"sha256:[0-9a-f]{64}", fields[3]) or fields[4] != commit:
            fail("POLICY_MISMATCH")
    return hashlib.sha256(data).hexdigest()


def validate_current_release(install_root: str, release_root: str, commit: str, *, test_owner: tuple[int, int] | None = None) -> str:
    """Check current -> exact immutable release and its canonical image manifest."""
    if not COMMIT_RE.fullmatch(commit) or commit == "0" * 40:
        fail("POLICY_MISMATCH")
    expected = os.path.join(install_root, "releases", commit)
    if release_root != expected or os.path.basename(release_root) != commit:
        fail("POLICY_MISMATCH")
    for path in (install_root, os.path.join(install_root, "releases"), release_root):
        try:
            info = os.lstat(path)
        except OSError:
            fail("POLICY_MISMATCH")
        if (
            not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode) or
            (info.st_uid, info.st_gid) != (test_owner or (0, 0)) or info.st_mode & 0o022
        ):
            fail("POLICY_MISMATCH")
    link = os.path.join(install_root, "current")
    try:
        info = os.lstat(link)
        target = os.readlink(link)
    except OSError:
        fail("POLICY_MISMATCH")
    if (
        not stat.S_ISLNK(info.st_mode) or
        (info.st_uid, info.st_gid) != (test_owner or (0, 0)) or
        target != "releases/" + commit
    ):
        fail("POLICY_MISMATCH")
    manifest_hash = validate_manifest(os.path.join(release_root, ".lagrange-release-manifest"), commit, test_owner=test_owner)
    return manifest_hash


def render_nightly_override(template: str, commit: str, credential: Path | None, writable: str) -> bytes:
    replacements = {
        "@APPLICATION_COMMIT@": commit,
        "@CREDENTIAL@": "" if credential is None else f"LoadCredential={NIGHTLY_CREDENTIAL}:{credential}",
        "@WRITABLE_BACKUP_PATHS@": writable,
    }
    for marker, replacement in replacements.items():
        if marker not in template:
            fail("POLICY_MISMATCH")
        template = template.replace(marker, replacement)
    if "@" in template:
        fail("POLICY_MISMATCH")
    return template.encode("ascii")


def _nightly_path(value: Any) -> Path:
    if not isinstance(value, str) or not re.fullmatch(r"/[A-Za-z0-9_./-]+", value) or (
        os.path.normpath(value) != value or "//" in value
    ):
        fail("POLICY_MISMATCH")
    return Path(value)


def validate_nightly_unit_files(
    install_root: str,
    systemd_root: str,
    commit: str,
    config_file: str,
    pins_root: str,
    *,
    test_owner: tuple[int, int] | None = None,
) -> str:
    """Bind the canonical drop-in to current release bytes and the protected scheduler pins."""
    release = os.path.join(install_root, "releases", commit)
    validate_current_release(install_root, release, commit, test_owner=test_owner)
    release_units = Path(release) / "deploy/systemd"
    systemd = Path(systemd_root)

    def read(path: Path | str, mode: int, maximum: int = 32 * 1024, *, parent_mode=None,
             nightly_config_tree=False) -> bytes:
        return read_trusted_file(str(path), expected_mode=mode, max_bytes=maximum,
                                 test_owner=test_owner, parent_mode=parent_mode, nightly_config_tree=nightly_config_tree)

    config = strict_json_loads(read(config_file, 0o600, nightly_config_tree=True), 32 * 1024)
    fields = {"schema", "application_commit", "tool_commit", "config_file", "config_sha256",
              "expected_db_first_session", "expected_config_first_session"}
    if not isinstance(config, dict) or config.get("application_commit") != commit:
        fail("POLICY_MISMATCH")
    combined = config.get("schema") == "lagrange-nightly-simulation-backup-v2"
    if combined:
        if config.keys() != fields | {"backup_profile"} or config["backup_profile"] != "daily-simulation":
            fail("POLICY_MISMATCH")
    elif config.keys() != fields or config["schema"] != "lagrange-nightly-simulation-backup-v1":
        fail("POLICY_MISMATCH")
    dates = (config["expected_db_first_session"], config["expected_config_first_session"])
    if any(not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value)
           for value in dates):
        fail("POLICY_MISMATCH")
    old_date, new_date = (date.fromisoformat(value) for value in dates)
    tool, checksum = config["tool_commit"], config["config_sha256"]
    if not isinstance(tool, str) or not COMMIT_RE.fullmatch(tool) or tool == "0" * 40 or not (
        old_date == new_date if combined else old_date < new_date
    ):
        fail("POLICY_MISMATCH")
    pin = _nightly_path(config["config_file"])
    pins = Path(pins_root)
    if pins not in pin.parents or pin.suffix != ".conf":
        fail("POLICY_MISMATCH")
    raw = read(pin, 0o600, nightly_config_tree=True)
    if checksum != "sha256:" + hashlib.sha256(raw).hexdigest():
        fail("POLICY_MISMATCH")
    maintenance = {}
    for line in raw.decode("ascii").splitlines():
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator or key in maintenance or not value:
            fail("POLICY_MISMATCH")
        maintenance[key] = value
    backup = _nightly_path(maintenance.get("BACKUP_ROOT"))
    lock = _nightly_path(maintenance.get("LOCK_FILE"))
    metrics = _nightly_path(maintenance.get("METRICS_FILE"))
    if (Path("/srv/backups") not in backup.parents or backup not in metrics.parents or
        maintenance.get("DATA_ROOT") != "/var/lib/lagrange/data" or
        maintenance.get("LAGRANGE_CODE_COMMIT") != commit or
        maintenance.get("DAILY_BACKUP_TOOL_COMMIT") != tool or not
        re.fullmatch(r"sha256:[0-9a-f]{64}", maintenance.get("DAILY_BACKUP_TOOL_MANIFEST", "")) or
        not (backup in lock.parents or NIGHTLY_STATE_PARENT in lock.parents) or
        NIGHTLY_STATE_PARENT / "nightly-simulation" in lock.parents):
        fail("POLICY_MISMATCH")
    for unit in (NIGHTLY_SERVICE, NIGHTLY_TIMER):
        if read(systemd / unit, 0o644) != read(release_units / unit, 0o644):
            fail("POLICY_MISMATCH")
    credential = pins / "nightly-simulation" / commit / NIGHTLY_CREDENTIAL
    if not optional_trusted_file_exists(str(credential), parent_mode=0o700, file_mode=0o400,
                                        test_owner=test_owner, nightly_config_tree=True):
        credential = None
    writable = " ".join(str(path) for path in sorted({backup, lock.parent}))
    expected = render_nightly_override(read(release_units / NIGHTLY_TEMPLATE, 0o644).decode("ascii"),
                                       commit, credential, writable)
    if read(systemd / (NIGHTLY_SERVICE + ".d") / NIGHTLY_DROP_IN, 0o644, parent_mode=0o755) != expected:
        fail("POLICY_MISMATCH")
    commands = [line.removeprefix("ExecStart=") for line in expected.decode("ascii").splitlines()
                if line.startswith("ExecStart=") and line != "ExecStart="]
    command = (f"/usr/bin/python3 -I -S -B {INSTALL_ROOT}/releases/{commit}"
               f"/scripts/ops/nightly-simulation-backup.py --config-file {NIGHTLY_CONFIG} --apply")
    if commands != [command]:
        fail("POLICY_MISMATCH")
    return command


def daily_runner_flags(service_text: str, wrapper: str) -> tuple[str, ...]:
    """Recognize only the commands rendered by the daily installer."""
    starts = [line for line in service_text.splitlines()
              if re.match(r"^\s*ExecStart\s*=", line)]
    allowed = {
        f"ExecStart={wrapper} --execute": (),
        f"ExecStart={wrapper} --raw-source --execute": ("--raw-source",),
        f"ExecStart={wrapper} --raw-source --action-supply --execute":
            ("--raw-source", "--action-supply"),
        f"ExecStart={wrapper} --raw-source --action-supply --publish-retained-eod --execute":
            ("--raw-source", "--action-supply", "--publish-retained-eod"),
    }
    if len(starts) != 1 or starts[0] not in allowed:
        fail("POLICY_MISMATCH")
    return allowed[starts[0]]


def validate_daily_unit_files(
    systemd_root: str,
    release_root: str,
    commit: str,
    *,
    test_owner: tuple[int, int] | None = None,
) -> tuple[str, str]:
    """Return full service/timer hashes only after exact commit and target checks."""
    if not COMMIT_RE.fullmatch(commit):
        fail("POLICY_MISMATCH")
    short = commit[:7]
    service_name = f"lagrange-kis-daily-{short}.service"
    timer_name = f"lagrange-kis-daily-{short}.timer"
    service_path = os.path.join(systemd_root, service_name)
    timer_path = os.path.join(systemd_root, timer_name)
    service = read_trusted_file(service_path, expected_mode=0o644, max_bytes=64 * 1024, test_owner=test_owner)
    timer = read_trusted_file(timer_path, expected_mode=0o644, max_bytes=64 * 1024, test_owner=test_owner)
    try:
        service_text = service.decode("utf-8", "strict")
        timer_text = timer.decode("utf-8", "strict")
    except UnicodeDecodeError:
        fail("POLICY_MISMATCH")
    wrapper = os.path.join(release_root, "scripts/ops/kis-daily-production.sh")
    daily_runner_flags(service_text, wrapper)
    required_service = (
        f"Environment=LAGRANGE_CODE_COMMIT={commit}",
        "ConditionFileIsExecutable=" + wrapper,
    )
    if any(service_text.count(line) != 1 for line in required_service):
        fail("POLICY_MISMATCH")
    if timer_text.count(f"Unit={service_name}") != 1:
        fail("POLICY_MISMATCH")
    # The existing installer renders the rest of the unit from the immutable
    # release plus trusted installation inputs. Its --check mode is read-only.
    checker = os.path.join(release_root, "scripts/ops/install-kis-daily.sh")
    if not os.path.isfile(checker) or os.path.islink(checker) or not os.access(checker, os.X_OK):
        fail("POLICY_MISMATCH")
    return hashlib.sha256(service).hexdigest(), hashlib.sha256(timer).hexdigest()


def validate_startup_binding(
    policy_path: str,
    install_root: str,
    release_root: str,
    commit: str,
    *,
    test_owner: tuple[int, int] | None = None,
) -> str:
    """Return absent/daily/daemon, rejecting a present stale or unsafe receipt."""
    try:
        exists = optional_trusted_file_exists(policy_path, parent_mode=0o700, test_owner=test_owner)
    except PolicyError:
        fail("POLICY_MISMATCH")
    if not exists:
        return "absent"
    value = strict_json_loads(read_trusted_file(policy_path, test_owner=test_owner, parent_mode=0o700))
    policy = validate_policy(value)
    if policy["release_commit"] != commit:
        fail("POLICY_MISMATCH")
    validate_current_release(install_root, release_root, commit, test_owner=test_owner)
    return policy["research_mode"]


def validate_startup_policy(
    policy_path: str,
    history_path: str,
    install_root: str,
    release_root: str,
    systemd_root: str,
    commit: str,
    *,
    test_owner: tuple[int, int] | None = None,
    runner: Callable[..., Any] | None = None,
) -> tuple[str, str | None]:
    """Validate the receipt, immutable binding, daily units, and timer before release startup."""
    mode = validate_startup_binding(policy_path, install_root, release_root, commit, test_owner=test_owner)
    if mode == "absent":
        return mode, None
    try:
        policy = validate_policy(strict_json_loads(read_trusted_file(policy_path, test_owner=test_owner, parent_mode=0o700)))
        manifest_hash = validate_current_release(install_root, release_root, commit, test_owner=test_owner)
        history_data = read_trusted_file(history_path, test_owner=test_owner, parent_mode=0o700)
        history_value = strict_json_loads(history_data, 64 * 1024)
        collector_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "collect-service-status.py")
        spec = importlib.util.spec_from_file_location("service_status_startup_collector", collector_path)
        if spec is None or spec.loader is None:
            fail("POLICY_MISMATCH")
        collector = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = collector
        spec.loader.exec_module(collector)
        history = collector.validate_history(history_value, policy, manifest_hash)
        service_hash, timer_hash = validate_daily_unit_files(
            systemd_root, release_root, commit, test_owner=test_owner
        )
        binding = history["binding"]
        if binding["daily_service_sha256"] != service_hash or binding["daily_timer_sha256"] != timer_hash:
            fail("POLICY_MISMATCH")
        if runner is None:
            def runner(argv: tuple[str, ...], *, deadline: float) -> Any:
                return collector.run_fixed_command(argv, deadline=deadline)
        paths = collector.CollectorPaths(systemd_root=systemd_root, test_owner=test_owner)
        timer_name = f"lagrange-kis-daily-{commit[:7]}.timer"
        service_name = f"lagrange-kis-daily-{commit[:7]}.service"
        outputs: dict[str, dict[str, str]] = {}
        for unit in (timer_name, service_name):
            result = collector.call_runner(
                runner, collector.systemctl_argv(paths, unit), time.monotonic() + 2.0
            )
            if result.result != "ok":
                fail("POLICY_MISMATCH")
            properties = (
                collector.SYSTEMD_TIMER_PROPERTIES
                if unit.endswith(".timer")
                else collector.SYSTEMD_SERVICE_PROPERTIES
            )
            outputs[unit] = collector._parse_key_values(result.stdout, properties)
        timer = outputs[timer_name]
        service = outputs[service_name]
        timer_path = os.path.join(systemd_root, timer_name)
        service_path = os.path.join(systemd_root, service_name)
        if (
            timer.get("LoadState") != "loaded" or timer.get("FragmentPath") != timer_path or
            timer.get("DropInPaths", "").strip() or timer.get("Unit") != service_name or
            service.get("LoadState") != "loaded" or service.get("FragmentPath") != service_path or
            service.get("DropInPaths", "").strip()
        ):
            fail("POLICY_MISMATCH")
        return mode, policy["compose_project"]
    except PolicyError:
        raise
    except Exception:
        fail("POLICY_MISMATCH")


def validate_daemon_timer_gate(
    systemd_root: str,
    commit: str,
    *,
    test_owner: tuple[int, int] | None = None,
    runner: Callable[..., Any] | None = None,
) -> None:
    """Reject a full daemon release start while its exact daily timer is active/enabled."""
    if not COMMIT_RE.fullmatch(commit):
        fail("POLICY_MISMATCH")
    collector_path = os.path.join(os.path.dirname(__file__), "..", "collect-service-status.py")
    spec = importlib.util.spec_from_file_location("service_status_daemon_gate_collector", collector_path)
    if spec is None or spec.loader is None:
        fail("POLICY_MISMATCH")
    collector = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = collector
    spec.loader.exec_module(collector)
    if runner is None:
        def runner(argv: tuple[str, ...], *, deadline: float) -> Any:
            return collector.run_fixed_command(argv, deadline=deadline)
    timer_name = f"lagrange-kis-daily-{commit[:7]}.timer"
    service_name = timer_name[:-6] + ".service"
    paths = collector.CollectorPaths(systemd_root=systemd_root, test_owner=test_owner)
    result = collector.call_runner(
        runner, collector.systemctl_argv(paths, timer_name), time.monotonic() + 2.0
    )
    if result.result != "ok":
        fail("POLICY_MISMATCH")
    try:
        timer = collector._parse_key_values(result.stdout, collector.SYSTEMD_TIMER_PROPERTIES)
        if (
            timer.get("LoadState") != "loaded" or
            timer.get("FragmentPath") != os.path.join(systemd_root, timer_name) or
            timer.get("DropInPaths", "").strip() or timer.get("Unit") != service_name
        ):
            fail("POLICY_MISMATCH")
        active = collector._normalize_active(timer.get("ActiveState", ""))
        enabled = collector._normalize_enabled(timer.get("UnitFileState", ""))
    except (KeyError, collector.CollectError):
        fail("POLICY_MISMATCH")
    if active != "inactive" or enabled != "disabled":
        fail("DAEMON_MODE_CONFLICT")


def _main() -> int:
    parser = argparse.ArgumentParser(add_help=True)
    sub = parser.add_subparsers(dest="command", required=True)
    startup = sub.add_parser("startup")
    startup.add_argument("--policy-path", default=POLICY_PATH)
    startup.add_argument("--history-path", default=HISTORY_PATH)
    startup.add_argument("--install-root", default=INSTALL_ROOT)
    startup.add_argument("--systemd-root", default=SYSTEMD_ROOT)
    startup.add_argument("--release-root", required=True)
    startup.add_argument("--commit", required=True)
    daemon_gate = sub.add_parser("daemon-gate")
    daemon_gate.add_argument("--systemd-root", default=SYSTEMD_ROOT)
    daemon_gate.add_argument("--commit", required=True)
    args = parser.parse_args()
    try:
        if os.geteuid() != 0:
            fail("POLICY_MISMATCH")
        if args.command == "daemon-gate":
            validate_daemon_timer_gate(args.systemd_root, args.commit)
            print("DAEMON_MODE_GATE: PASS")
            return 0
        mode, project = validate_startup_policy(
            args.policy_path, args.history_path, args.install_root, args.release_root,
            args.systemd_root, args.commit,
        )
    except PolicyError as error:
        print(error.code, file=sys.stderr)
        return 1
    print(mode if project is None else mode + "|" + project)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())

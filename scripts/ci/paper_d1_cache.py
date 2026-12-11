"""Move the single public compiler cache file across the hosted Paper job boundary."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import stat
import sys


CACHE_NAME = "cache.bin"
CACHE_LIMIT = 512 * 1024 * 1024
FIXTURE_OWNER = 0
RESULTS = {b"hit\n", b"miss\n", b"invalid\n", b"unavailable\n"}


@contextmanager
def directory(path: Path | str, owner: int | None = None, *, parent: int | None = None):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        info = os.fstat(fd)
        if owner is not None and (info.st_uid != owner or stat.S_IMODE(info.st_mode) != 0o700):
            raise ValueError("unsafe cache directory")
        yield fd
    finally:
        os.close(fd)


@contextmanager
def regular_file(parent: int, name: str, owner: int, limit: int):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != owner
            or not 0 < info.st_size <= limit
        ):
            raise ValueError("unsafe cache file")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            yield stream, info
            after = os.fstat(fd)
            if (info.st_size, info.st_ctime_ns, info.st_mtime_ns) != (
                after.st_size, after.st_ctime_ns, after.st_mtime_ns
            ):
                raise ValueError("cache file changed during transfer")
    finally:
        os.close(fd)


def read_cache(parent: int, owner: int, destination=None) -> str:
    digest = hashlib.sha256()
    with regular_file(parent, CACHE_NAME, owner, CACHE_LIMIT) as (source, info):
        remaining = info.st_size
        while remaining:
            chunk = source.read(min(remaining, 1024 * 1024))
            if not chunk:
                raise ValueError("short cache read")
            remaining -= len(chunk)
            digest.update(chunk)
            if destination is not None:
                destination.write(chunk)
    return digest.hexdigest()


def copy_cache(source: int, destination: int, source_owner: int, destination_owner: int) -> str:
    if os.listdir(destination):
        raise ValueError("cache destination must be empty")
    pending = ".cache.bin.partial"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(pending, flags, 0o600, dir_fd=destination)
    try:
        with os.fdopen(fd, "wb") as stream:
            digest = read_cache(source, source_owner, stream)
            if destination_owner != os.geteuid():
                os.fchown(fd, destination_owner, -1)
        os.replace(pending, CACHE_NAME, src_dir_fd=destination, dst_dir_fd=destination)
    except (ValueError, OSError):
        os.unlink(pending, dir_fd=destination)
        raise
    return digest


@contextmanager
def fixture_result_dir(temporary: Path, nonce: str):
    with directory(temporary) as temp:
        with directory(f"lagrange-paper-fixture-build-{nonce}", FIXTURE_OWNER, parent=temp) as state:
            with directory("paper-d1-cache", FIXTURE_OWNER, parent=state) as result:
                yield result


def result_status(result: int) -> str:
    with regular_file(result, "result", FIXTURE_OWNER, max(map(len, RESULTS))) as (stream, info):
        value = stream.read(info.st_size)
        if value not in RESULTS:
            raise ValueError("unknown cache result")
        return value.decode("ascii").rstrip("\n")


def stage_import(temporary: Path, nonce: str, cache_dir: Path, owner: int) -> None:
    with directory(cache_dir, owner) as source, directory(temporary) as temp:
        if os.listdir(source) != [CACHE_NAME]:
            raise ValueError("unexpected cache inputs")
        staging = f"lagrange-paper-d1-cache-{nonce}"
        os.mkdir(staging, 0o700, dir_fd=temp)
        with directory(staging, FIXTURE_OWNER, parent=temp) as destination:
            copy_cache(source, destination, owner, FIXTURE_OWNER)


def export_cache(temporary: Path, nonce: str, cache_dir: Path, owner: int) -> str:
    with fixture_result_dir(temporary, nonce) as source, directory(cache_dir, owner) as destination:
        if set(os.listdir(source)) != {"result", CACHE_NAME} or result_status(source) != "miss":
            raise ValueError("no new public compiler cache")
        return copy_cache(source, destination, FIXTURE_OWNER, owner)


def verify_cache(cache_dir: Path, expected_sha: str) -> None:
    owner = os.geteuid()
    with directory(cache_dir, owner) as cache:
        if os.listdir(cache) != [CACHE_NAME] or read_cache(cache, owner) != expected_sha:
            raise ValueError("cache handoff does not match its producer")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("stage", "result", "export", "verify"))
    parser.add_argument("--nonce")
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--owner", type=int)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    try:
        if args.operation == "verify":
            if args.cache_dir is None or not re.fullmatch(r"[0-9a-f]{64}", args.sha256 or ""):
                raise ValueError("invalid cache handoff")
            verify_cache(args.cache_dir, args.sha256)
            return 0
        if os.geteuid() != FIXTURE_OWNER or not re.fullmatch(r"[0-9a-f]{32}", args.nonce or ""):
            raise ValueError("invalid fixture cache boundary")
        temporary = Path("/var/tmp")
        if args.operation == "result":
            with fixture_result_dir(temporary, args.nonce) as result:
                print(result_status(result))
            return 0
        if args.cache_dir is None or args.owner is None or args.owner <= 0:
            raise ValueError("invalid runner cache boundary")
        if args.operation == "stage":
            stage_import(temporary, args.nonce, args.cache_dir, args.owner)
        else:
            print(export_cache(temporary, args.nonce, args.cache_dir, args.owner))
        return 0
    except (OSError, ValueError):
        if args.operation == "result":
            print("unavailable")
            return 0
        print("PAPER_D1_CACHE_TRANSFER=UNAVAILABLE", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
